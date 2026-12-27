"""ADR-059.2-RB — contrato de rollback gobernado sobre PostgreSQL real.

Certifica con migración ``088_profile_rollbacks`` en una base scratch:

1. El rollback válido restaura un antepasado promovido, mueve el puntero activo,
   conserva intacto el historial de versiones e inserta un evento append-only
   con actor, motivo, fecha y relación entre versiones.
2. Se rechazan origen desactualizado, versión activa, versión no antepasada,
   ``parameter_hash`` manipulado y actor/motivo vacíos.
3. Un rollback no crea versiones ni modifica propuestas/experimentos.
"""

from __future__ import annotations

import asyncio
import sys
from uuid import uuid4

import psycopg
import pytest
from _profile_pg_helpers import admin_url, require_or_skip, scratch_database
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bolsa_infrastructure.database.migrations import migrate_to
from bolsa_infrastructure.database.repositories.technical_analysis_repository import (
    SqlAlchemyTechnicalAnalysisRepository,
    profile_parameter_hash,
)

_REQUIRED_ENV = "ADR059_2_RB_PG_REQUIRED"

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture(scope="module", autouse=True)
def _require_scratch_database() -> None:
    try:
        with psycopg.connect(admin_url(), autocommit=True) as conn:
            row = conn.execute(
                "SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user"
            ).fetchone()
        if not row or not row[0]:
            raise RuntimeError("el usuario de BD no puede crear bases scratch (rolcreatedb)")
    except Exception as exc:  # noqa: BLE001
        require_or_skip(
            exc,
            required_env=_REQUIRED_ENV,
            what="rollback gobernado ADR-059.2-RB sobre BD scratch",
        )


def _async_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def _version_snapshot(url: str) -> list[tuple[object, ...]]:
    with psycopg.connect(url, autocommit=True) as conn:
        return list(
            conn.execute(
                "SELECT id, version, parent_version_id, engine_version, indicator_pack, "
                " bullish_min_pct, bearish_max_pct, parameters::text, parameter_hash, "
                " source_proposal_id, source_hypothesis_id, source_experiment_id, "
                " source_corpus_id, evaluation_snapshot::text, activation_reason, created_at "
                "FROM analysis_engine_profile_versions ORDER BY version"
            ).fetchall()
        )


def _active_pointer(url: str) -> tuple[object, ...] | None:
    with psycopg.connect(url, autocommit=True) as conn:
        row = conn.execute(
            "SELECT active_version_id, bullish_min_pct, bearish_max_pct "
            "FROM analysis_engine_profile WHERE id = 'active'"
        ).fetchone()
    return None if row is None else tuple(row)


def _rollback_events(url: str) -> list[tuple[object, ...]]:
    with psycopg.connect(url, autocommit=True) as conn:
        return list(
            conn.execute(
                "SELECT id, from_version_id, to_version_id, from_version_number, "
                " to_version_number, relation, target_parameter_hash, actor, reason, created_at "
                "FROM analysis_profile_rollbacks ORDER BY created_at, id"
            ).fetchall()
        )


def _current_revision(url: str) -> str:
    with psycopg.connect(url, autocommit=True) as conn:
        row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
    return "" if row is None else str(row[0])


def test_migration_088_is_head_and_idempotent() -> None:
    with scratch_database("bolsa_rb_088") as url:
        migrate_to("head", database_url=url)
        assert _current_revision(url) == "088_profile_rollbacks"
        with psycopg.connect(url, autocommit=True) as conn:
            exists = conn.execute(
                "SELECT to_regclass('public.analysis_profile_rollbacks') IS NOT NULL"
            ).fetchone()
        assert exists is not None and exists[0] is True
        migrate_to("head", database_url=url)
        assert _current_revision(url) == "088_profile_rollbacks"
        assert _rollback_events(url) == []


def test_rb_rollback_restores_ancestor_and_persists_audit_event() -> None:
    with scratch_database("bolsa_rb_ok") as url:
        migrate_to("head", database_url=url)
        asyncio.run(_rollback_success_scenario(url))


async def _rollback_success_scenario(url: str) -> None:
    engine = create_async_engine(_async_url(url))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            repo = SqlAlchemyTechnicalAnalysisRepository(session)
            base = await repo.active_profile()
            assert base is not None
            version2, _ = await repo.create_profile_version(
                engine_version="analysis_engine_v2",
                indicator_pack="analysis_pack_v2",
                bullish_min_pct=55.0,
                bearish_max_pct=45.0,
                parameters={"source": "rb-test"},
                source_proposal_id=f"prop-{uuid4().hex[:8]}",
                activation_reason="human_ack",
            )
            version3, _ = await repo.create_profile_version(
                engine_version="analysis_engine_v2",
                indicator_pack="analysis_pack_v2",
                bullish_min_pct=50.0,
                bearish_max_pct=50.0,
                parameters={"source": "rb-test"},
                source_proposal_id=f"prop-{uuid4().hex[:8]}",
                activation_reason="human_ack",
            )
            await session.commit()
        versions_before = _version_snapshot(url)
        assert len(versions_before) == 3

        async with factory() as session:
            repo = SqlAlchemyTechnicalAnalysisRepository(session)
            restored, event = await repo.rollback_profile_version(
                from_version_id=version3.id,
                target_version_id=base.id,
                actor="auditor-rb",
                reason="restaurar version base estable",
            )
            assert restored.id == base.id
            assert event.from_version_id == version3.id
            assert event.to_version_id == base.id
            assert event.from_version_number == 3
            assert event.to_version_number == 1
            assert event.relation == "ancestor_restore"
            assert event.target_parameter_hash == base.parameter_hash
            assert event.actor == "auditor-rb"
            assert event.reason == "restaurar version base estable"
            await session.commit()

        assert _active_pointer(url) == (
            base.id,
            float(base.bullish_min_pct),
            float(base.bearish_max_pct),
        )
        assert _version_snapshot(url) == versions_before
        events = _rollback_events(url)
        assert len(events) == 1
        (
            event_id,
            from_id,
            to_id,
            from_number,
            to_number,
            relation,
            target_hash,
            actor,
            reason,
            created_at,
        ) = events[0]
        assert str(event_id) == str(event.id)
        assert str(from_id) == str(version3.id)
        assert str(to_id) == str(base.id)
        assert int(from_number) == 3
        assert int(to_number) == 1
        assert relation == "ancestor_restore"
        assert target_hash == base.parameter_hash
        assert actor == "auditor-rb"
        assert reason == "restaurar version base estable"
        assert created_at is not None
    finally:
        await engine.dispose()


def test_rb_rollback_rejects_non_ancestor_tampering_and_stale_origin() -> None:
    with scratch_database("bolsa_rb_neg") as url:
        migrate_to("head", database_url=url)
        asyncio.run(_rollback_negative_scenario(url))


async def _rollback_negative_scenario(url: str) -> None:
    engine = create_async_engine(_async_url(url))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            repo = SqlAlchemyTechnicalAnalysisRepository(session)
            base = await repo.active_profile()
            assert base is not None
            # Rama no activa: versión 2 insertada manualmente como hija de base.
            branch_id = f"branch_{uuid4().hex[:10]}"
            branch_hash = profile_parameter_hash(
                engine_version="analysis_engine_v2",
                indicator_pack="analysis_pack_v2",
                bullish_min_pct=60.0,
                bearish_max_pct=40.0,
                parameters={"branch": True},
            )
            await session.execute(
                text(
                    "INSERT INTO analysis_engine_profile_versions "
                    "(id, version, parent_version_id, engine_version, indicator_pack, "
                    " bullish_min_pct, bearish_max_pct, parameters, parameter_hash, "
                    " activation_reason) "
                    "VALUES (:id, 2, :parent, 'analysis_engine_v2', 'analysis_pack_v2', "
                    " 60.0, 40.0, CAST(:params AS jsonb), :hash, 'branch_test')"
                ),
                {
                    "id": branch_id,
                    "parent": base.id,
                    "params": '{"branch": true}',
                    "hash": branch_hash,
                },
            )
            await session.flush()
            version3, _ = await repo.create_profile_version(
                engine_version="analysis_engine_v2",
                indicator_pack="analysis_pack_v2",
                bullish_min_pct=50.0,
                bearish_max_pct=50.0,
                parameters={"source": "rb-negative"},
                source_proposal_id=f"prop-{uuid4().hex[:8]}",
                activation_reason="human_ack",
            )
            assert version3.version == 3
            assert version3.parent_version_id == base.id
            await session.commit()

        versions_before = _version_snapshot(url)
        active_before = _active_pointer(url)

        async with factory() as session:
            repo = SqlAlchemyTechnicalAnalysisRepository(session)
            with pytest.raises(ValueError, match="origen"):
                await repo.rollback_profile_version(
                    from_version_id=base.id,
                    target_version_id=version3.id,
                    actor="auditor",
                    reason="origen desactualizado",
                )
            with pytest.raises(ValueError, match="ya es la versión activa"):
                await repo.rollback_profile_version(
                    from_version_id=version3.id,
                    target_version_id=version3.id,
                    actor="auditor",
                    reason="misma version",
                )
            with pytest.raises(ValueError, match="promovida anteriormente"):
                await repo.rollback_profile_version(
                    from_version_id=version3.id,
                    target_version_id=branch_id,
                    actor="auditor",
                    reason="rama no activa",
                )
            with pytest.raises(ValueError, match="actor"):
                await repo.rollback_profile_version(
                    from_version_id=version3.id,
                    target_version_id=base.id,
                    actor=" ",
                    reason="sin actor",
                )
            with pytest.raises(ValueError, match="motivo"):
                await repo.rollback_profile_version(
                    from_version_id=version3.id,
                    target_version_id=base.id,
                    actor="auditor",
                    reason="",
                )
            with pytest.raises(KeyError):
                await repo.rollback_profile_version(
                    from_version_id=version3.id,
                    target_version_id="pv-missing",
                    actor="auditor",
                    reason="destino inexistente",
                )
            await session.rollback()

        assert _active_pointer(url) == active_before
        assert _version_snapshot(url) == versions_before
        assert _rollback_events(url) == []

        # Manipular el parameter_hash de la versión destino debe abortar.
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(
                "UPDATE analysis_engine_profile_versions SET parameter_hash = %s WHERE id = %s",
                ("0" * 64, base.id),
            )
        tampered = _version_snapshot(url)
        async with factory() as session:
            repo = SqlAlchemyTechnicalAnalysisRepository(session)
            with pytest.raises(ValueError, match="integridad"):
                await repo.rollback_profile_version(
                    from_version_id=version3.id,
                    target_version_id=base.id,
                    actor="auditor",
                    reason="hash manipulada",
                )
            await session.rollback()
        assert _active_pointer(url) == active_before
        assert _version_snapshot(url) == tampered
        assert _rollback_events(url) == []
    finally:
        await engine.dispose()

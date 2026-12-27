"""086 — versionado inmutable del perfil sobre PostgreSQL scratch.

Certifica:
1. La migración siembra la versión base desde el perfil activo previo (o 60/40).
2. Re-ejecutar la migración no duplica versiones ni mueve el puntero.
3. El repositorio crea versiones hijas inmutables y el rollback a abuelo conserva
   intacto el historial.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest
from _profile_pg_helpers import admin_url, require_or_skip, scratch_database
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bolsa_infrastructure.database.migrations import migrate_to
from bolsa_infrastructure.database.repositories.technical_analysis_repository import (
    SqlAlchemyTechnicalAnalysisRepository,
    profile_parameter_hash,
)

_REQUIRED_ENV = "ANALYSIS_PROFILE_PG_REQUIRED"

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
            what="migración 086 del versionado de perfil sobre BD scratch",
        )


def _async_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def _seed_legacy_profile(url: str, *, bullish: float, bearish: float) -> None:
    now = datetime.now(UTC)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO analysis_engine_profile "
            "(id, bullish_min_pct, bearish_max_pct, previous, updated_at) "
            "VALUES ('active', %s, %s, NULL, %s)",
            (bullish, bearish, now),
        )


def _rows(url: str) -> list[tuple[object, ...]]:
    with psycopg.connect(url, autocommit=True) as conn:
        return conn.execute(
            "SELECT id, version, parent_version_id, bullish_min_pct, bearish_max_pct, "
            " parameter_hash, source_proposal_id, activation_reason "
            "FROM analysis_engine_profile_versions ORDER BY version"
        ).fetchall()


def _active_pointer(url: str) -> tuple[object, ...] | None:
    with psycopg.connect(url, autocommit=True) as conn:
        row = conn.execute(
            "SELECT active_version_id, bullish_min_pct, bearish_max_pct "
            "FROM analysis_engine_profile WHERE id = 'active'"
        ).fetchone()
    return None if row is None else tuple(row)


def test_086_seeds_from_legacy_profile_and_is_idempotent() -> None:
    with scratch_database("bolsa_086_seed") as url:
        migrate_to("085_analysis_outcome_feed", database_url=url)
        _seed_legacy_profile(url, bullish=55.0, bearish=45.0)

        migrate_to("head", database_url=url)

        rows = _rows(url)
        assert len(rows) == 1
        seed = rows[0]
        assert seed[1] == 1
        assert seed[2] is None
        assert float(seed[3]) == 55.0
        assert float(seed[4]) == 45.0
        assert seed[7] == "base_seed"
        assert seed[5] == profile_parameter_hash(
            engine_version="analysis_engine_v2",
            indicator_pack="analysis_pack_v2",
            bullish_min_pct=55.0,
            bearish_max_pct=45.0,
            parameters={},
        )
        pointer = _active_pointer(url)
        assert pointer is not None
        assert pointer[0] == seed[0]

        # Re-ejecutar el runner hasta head no duplica ni mueve el puntero.
        migrate_to("head", database_url=url)
        assert _rows(url) == rows
        assert _active_pointer(url) == pointer


def test_086_seeds_defaults_when_no_active_profile_exists() -> None:
    with scratch_database("bolsa_086_default") as url:
        migrate_to("085_analysis_outcome_feed", database_url=url)
        migrate_to("head", database_url=url)
        rows = _rows(url)
        assert len(rows) == 1
        assert float(rows[0][3]) == 60.0
        assert float(rows[0][4]) == 40.0
        pointer = _active_pointer(url)
        assert pointer is not None
        assert pointer[0] == rows[0][0]


def test_repository_ack_versions_and_grandparent_rollback_keep_history() -> None:
    with scratch_database("bolsa_086_repo") as url:
        migrate_to("head", database_url=url)
        asyncio.run(_repository_scenario(url))


async def _repository_scenario(url: str) -> None:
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
                parameters={"source": "test"},
                source_proposal_id=f"prop-{uuid4().hex[:8]}",
                activation_reason="human_ack",
            )
            assert version2.parent_version_id == base.id
            assert version2.version == 2
            version3, _ = await repo.create_profile_version(
                engine_version="analysis_engine_v2",
                indicator_pack="analysis_pack_v2",
                bullish_min_pct=50.0,
                bearish_max_pct=50.0,
                parameters={"source": "test"},
                source_proposal_id=f"prop-{uuid4().hex[:8]}",
                activation_reason="human_ack",
            )
            assert version3.parent_version_id == version2.id
            assert version3.version == 3
            snapshot = [
                (
                    row.id,
                    row.version,
                    row.parent_version_id,
                    row.parameter_hash,
                    row.bullish_min_pct,
                    row.bearish_max_pct,
                )
                for row in await repo.list_profile_versions()
            ]
            with pytest.raises(ValueError):
                await repo.rollback_profile_version(
                    from_version_id=version3.id,
                    target_version_id=version3.id,
                    actor="pg-test",
                    reason="target activo",
                )
            restored, event = await repo.rollback_profile_version(
                from_version_id=version3.id,
                target_version_id=base.id,
                actor="pg-test",
                reason="rollback a base",
            )
            assert restored.id == base.id
            assert event.from_version_id == version3.id
            assert event.to_version_id == base.id
            active = await repo.active_profile()
            assert active is not None and active.id == base.id
            current_snapshot = [
                (
                    row.id,
                    row.version,
                    row.parent_version_id,
                    row.parameter_hash,
                    row.bullish_min_pct,
                    row.bearish_max_pct,
                )
                for row in await repo.list_profile_versions()
            ]
            assert current_snapshot == snapshot
            await session.commit()
    finally:
        await engine.dispose()

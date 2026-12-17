"""A-01 — integración PostgreSQL aislada de identidad transversal AUTO.

Certifica contra PostgreSQL real (read-only en la auditoría; siembra sintética
con limpieza estricta):

* dos instrumentos con el MISMO ticker ``BBVA`` se resuelven por ``instrumentId``
  canónico sin fusionarse; resolver por ticker es ambiguo y falla cerrado;
* la auditoría de identidad en modo BD detecta referencias huérfanas y casing
  incoherente, conserva la cadena canónica cuando las referencias son limpias,
  mapea ``ResearchTrialRow.hypothesis_id`` como ``hypothesisId`` (sin falso
  positivo trials→proposals), carga ``fills`` desde ``sim_fill_finance_context``
  y carga ``bindings`` desde ``auto_evidence_bindings`` como capa ``measured``;
* la cadena completa de las 14 capas (dos BBVA con el mismo ticker) pasa la
  auditoría y la CLI ``--db`` con ``overall=PASS``, mientras un binding cruzado
  entre instrumentos distintos falla cerrado.

GOBIERNO DE HONESTIDAD: exige una base dedicada declarada explícitamente en
``AUTO_AUDIT_PG_DATABASE_URL`` (familia ``bolsa_v1_audit*``); nunca usa ``.env``,
``DATABASE_URL`` ni ``bolsa_v1``. Sin variable queda ``NOT_RUN`` (skip); con
``AUTO_AUDIT_PG_REQUIRED=1`` el skip es FALLO DURO. Nunca abre el bridge LIVE.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import sys
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from tests._audit_pg_isolation import isolated_audit_pg_url

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))


@pytest_asyncio.fixture
async def audit_identity_pg_factory() -> async_sessionmaker[AsyncSession]:
    """Factoría sobre la base aislada explícita (migrada a head antes de sembrar)."""
    from bolsa_infrastructure.database.migrations import migrate_to

    url = isolated_audit_pg_url()
    await asyncio.to_thread(migrate_to, "head", database_url=url)
    engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


def _filter_snapshot(snapshot: dict[str, Any], allowed_ids: set[str]) -> dict[str, Any]:
    filtered: dict[str, Any] = {}
    for layer, rows in snapshot.items():
        if layer == "layerStatus" and isinstance(rows, dict):
            # El estado declarado de cada capa viaja con el snapshot filtrado.
            filtered[layer] = dict(rows)
            continue
        if not isinstance(rows, list):
            continue
        filtered[layer] = [
            row
            for row in rows
            if str(row.get("instrumentId") or "") in allowed_ids
        ]
    return filtered


@pytest.mark.asyncio
async def test_pg_same_ticker_canonical_orphan_and_casing_audit(
    audit_identity_pg_factory: async_sessionmaker[AsyncSession],
) -> None:
    from bolsa_application.auto_identity_audit import audit_auto_identity
    from bolsa_infrastructure.database.models.tables import (
        DecisionJournalEntryRow,
        InstrumentRow,
        InstrumentSectorObservationRow,
        OhlcvBarRow,
    )
    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        InstrumentResolutionError,
        resolve_canonical_instruments,
    )

    token = uuid.uuid4().hex[:10]
    id_es = f"inst-wave1-{token}-es"
    id_mx = f"inst-wave1-{token}-mx"
    id_orphan = f"inst-wave1-{token}-orphan"
    allowed = {id_es, id_mx, id_orphan, id_es.upper()}
    now = datetime.now(UTC)
    bar_ts = datetime(2026, 1, 2, 17, 30, tzinfo=UTC)

    async with audit_identity_pg_factory() as session:
        for instrument_id, currency in ((id_es, "EUR"), (id_mx, "MXN")):
            session.add(
                InstrumentRow(
                    id=instrument_id,
                    symbol="BBVA",
                    yahoo_symbol=f"BBVA.W1-{token}-{currency}",
                    isin=None,
                    name="SYNTHETIC-PG-A01",
                    exchange="BMAD" if currency == "EUR" else "BMV",
                    country="ES" if currency == "EUR" else "MX",
                    currency=currency,
                    type="stock",
                    is_active=True,
                    sector="FINANCIALS",
                    profile_snapshot={},
                    created_at=now,
                    updated_at=now,
                )
            )
        await session.flush()
        for offset, instrument_id in enumerate((id_es, id_mx)):
            session.add(
                OhlcvBarRow(
                    id=f"bar-wave1-{token}-{offset}",
                    instrument_id=instrument_id,
                    timeframe="1d",
                    timestamp=bar_ts,
                    open=10,
                    high=11,
                    low=9,
                    close=10.5,
                    volume=1_000_000,
                    adj_close=None,
                    source="yahoo",
                    created_at=now,
                )
            )
            session.add(
                InstrumentSectorObservationRow(
                    id=f"sector-wave1-{token}-{offset}",
                    instrument_id=instrument_id,
                    as_of=date(2026, 1, 2),
                    sector="FINANCIALS",
                    source="synthetic",
                    source_reference="wave1-pg-test",
                    source_version="synthetic-v1",
                    retrieved_at=now,
                    created_at=now,
                )
            )
        session.add_all(
            [
                DecisionJournalEntryRow(
                    id=f"journal-wave1-{token}-es",
                    decision_id=f"dec-wave1-{token}-es",
                    instrument_id=id_es,
                    event_type="HOLD",
                    actor="wave1-test",
                    payload={},
                    created_at=now,
                    dedupe_key=None,
                ),
                DecisionJournalEntryRow(
                    id=f"journal-wave1-{token}-mx",
                    decision_id=f"dec-wave1-{token}-mx",
                    instrument_id=id_mx,
                    event_type="HOLD",
                    actor="wave1-test",
                    payload={},
                    created_at=now,
                    dedupe_key=None,
                ),
            ]
        )
        await session.commit()

    script_module = importlib.import_module("auto_identity_audit")
    try:
        # Resolución canónica real contra PG: dos BBVA por ID no se fusionan.
        async with audit_identity_pg_factory() as session:
            resolved = await resolve_canonical_instruments(
                session, [id_es, id_mx.upper()]
            )
            assert resolved["INST-WAVE1-" + token.upper() + "-ES"].instrument_id == id_es
            assert resolved["INST-WAVE1-" + token.upper() + "-MX"].instrument_id == id_mx
            with pytest.raises(InstrumentResolutionError, match="pit_instrument_ambiguous:BBVA"):
                await resolve_canonical_instruments(session, ["BBVA"])

        # Snapshot DB real filtrado a los instrumentos sintéticos sembrados.
        snapshot = await script_module._load_db_snapshot()
        clean = _filter_snapshot(snapshot, {id_es, id_mx})
        clean_result = audit_auto_identity(clean)
        # La capa bindings ya es durable y medida; el snapshot filtrado es coherente.
        assert clean_result["issues"] == []
        assert clean_result["instrumentCount"] == 2
        assert clean_result["tickerCollisions"]["BBVA"] == [id_es, id_mx]
        assert clean_result["layerCounts"]["ohlcv"] >= 2
        assert clean_result["layerCounts"]["sectorObservations"] >= 2
        assert clean_result["layerCounts"]["journal"] >= 2
        assert clean["layerStatus"]["bindings"] == "measured"
        statuses = {check["id"]: check["status"] for check in clean_result["checks"]}
        assert statuses["AUTO-ID-01"] == "PASS"
        assert statuses["AUTO-ID-02"] == "PASS"
        assert statuses["AUTO-ID-03"] == "PASS"

        # Referencias huérfanas y casing incoherente sembradas en capa journal (sin FK).
        async with audit_identity_pg_factory() as session:
            session.add_all(
                [
                    DecisionJournalEntryRow(
                        id=f"journal-wave1-{token}-orphan",
                        decision_id=f"dec-wave1-{token}-orphan",
                        instrument_id=id_orphan,
                        event_type="HOLD",
                        actor="wave1-test",
                        payload={},
                        created_at=now,
                        dedupe_key=None,
                    ),
                    DecisionJournalEntryRow(
                        id=f"journal-wave1-{token}-casing",
                        decision_id=f"dec-wave1-{token}-casing",
                        instrument_id=id_es.upper(),
                        event_type="HOLD",
                        actor="wave1-test",
                        payload={},
                        created_at=now,
                        dedupe_key=None,
                    ),
                ]
            )
            await session.commit()
        snapshot = await script_module._load_db_snapshot()
        dirty = _filter_snapshot(snapshot, allowed)
        dirty_result = audit_auto_identity(dirty)
        joined = " ".join(dirty_result["issues"])
        assert "identity_instrument_orphan" in joined
        assert "identity_instrument_casing" in joined
    finally:
        async with audit_identity_pg_factory() as session:
            await session.execute(
                delete(DecisionJournalEntryRow).where(
                    DecisionJournalEntryRow.id.like(f"journal-wave1-{token}-%")
                )
            )
            await session.execute(
                delete(InstrumentRow).where(InstrumentRow.id.in_([id_es, id_mx, id_orphan]))
            )
            await session.commit()
        # Verificación de limpieza: no debe quedar ningún instrumento sintético.
        async with audit_identity_pg_factory() as session:
            remaining = (
                await session.execute(
                    select(InstrumentRow.id).where(
                        InstrumentRow.id.in_([id_es, id_mx, id_orphan])
                    )
                )
            ).all()
            assert remaining == []


@pytest.mark.asyncio
async def test_audit_pg_readonly_session_verifies_destination_and_readonly() -> None:
    """La sesión de auditoría verifica destino efectivo y ``transaction_read_only``."""
    from sqlalchemy import text
    from sqlalchemy.engine import make_url

    from bolsa_infrastructure.database.audit_pg import with_audit_readonly_session

    expected = (make_url(isolated_audit_pg_url()).database or "").strip()

    async def _probe(session: AsyncSession) -> dict[str, str]:
        actual = (await session.execute(text("SELECT current_database()"))).scalar_one()
        readonly = (await session.execute(text("SHOW transaction_read_only"))).scalar_one()
        return {"database": str(actual).strip(), "readonly": str(readonly).strip().lower()}

    observed = await with_audit_readonly_session(_probe)
    assert observed == {"database": expected, "readonly": "on"}


@pytest.mark.asyncio
async def test_pg_db_audit_maps_trial_hypothesis_real_fills_and_readonly_cli(
    audit_identity_pg_factory: async_sessionmaker[AsyncSession],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Trials con ``hypothesis_id`` real, fills desde BD y CLI ``--db`` read-only."""
    from decimal import Decimal

    from bolsa_application.auto_identity_audit import audit_auto_identity
    from bolsa_infrastructure.database.models.tables import (
        HypothesisRow,
        InstrumentRow,
        OhlcvBarRow,
        ResearchTrialRow,
        SimFillFinanceContextRow,
    )

    token = uuid.uuid4().hex[:10]
    instrument_id = f"inst-wave1-a01-{token}"
    hypothesis_id = f"hyp-wave1-{token}"
    trial_id = f"trial-wave1-{token}"
    fill_id = f"fill-wave1-{token}"
    now = datetime.now(UTC)
    bar_ts = datetime(2026, 1, 2, 17, 30, tzinfo=UTC)
    script_module = importlib.import_module("auto_identity_audit")
    isolated_audit_pg_url()
    # Prueba adversarial de aislamiento: DATABASE_URL apunta a la base operativa
    # y la auditoría debe ignorarla por completo y usar solo AUTO_AUDIT_PG_DATABASE_URL.
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1"
    )

    async with audit_identity_pg_factory() as session:
        session.add(
            InstrumentRow(
                id=instrument_id,
                symbol="A01P",
                yahoo_symbol=f"A01P.W1-{token}",
                isin=None,
                name="SYNTHETIC-PG-A01-MAP",
                exchange="BMAD",
                country="ES",
                currency="EUR",
                type="stock",
                is_active=True,
                sector="FINANCIALS",
                profile_snapshot={},
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            HypothesisRow(
                id=hypothesis_id,
                kind="hypothesis",
                statement="A-01 mapping hypothesis",
                falsifiers=[],
                status="open",
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            OhlcvBarRow(
                id=f"bar-wave1-a01-{token}",
                instrument_id=instrument_id,
                timeframe="1d",
                timestamp=bar_ts,
                open=10,
                high=11,
                low=9,
                close=10.5,
                volume=1_000_000,
                adj_close=None,
                source="yahoo",
                created_at=now,
            )
        )
        await session.flush()
        session.add(
            ResearchTrialRow(
                id=trial_id,
                instrument_id=instrument_id,
                hypothesis_id=hypothesis_id,
                params={},
                is_metrics={},
                k_contribution=1,
                proposed_by="wave1-test",
                created_at=now,
            )
        )
        session.add(
            SimFillFinanceContextRow(
                execution_id=fill_id,
                instrument_id=instrument_id,
                side="buy",
                quantity=Decimal("1"),
                price=Decimal("10"),
                venue="simulated",
                cycle_id=f"cycle-wave1-{token}",
                strategy_version_id=None,
                created_at=now,
            )
        )
        await session.commit()

    try:
        snapshot = await script_module._load_db_snapshot()
        filtered = _filter_snapshot(snapshot, {instrument_id})
        assert filtered["trials"] == [
            {
                "trialId": trial_id,
                "instrumentId": instrument_id,
                "hypothesisId": hypothesis_id,
            }
        ]
        assert not any("proposalId" in row for row in filtered["trials"])
        assert any(row.get("fillId") == fill_id for row in filtered["fills"])
        result = audit_auto_identity(filtered)
        joined = " ".join(result["issues"])
        # hypothesis_id real (FK hypotheses) no se contrasta contra proposals.
        assert "identity_reference_missing:trials.proposalId" not in joined
        assert "identity_layer_unavailable:bindings" not in joined
        assert filtered["layerStatus"]["bindings"] == "measured"
        assert result["issues"] == []
        assert result["layerCounts"]["fills"] >= 1

        # Implementación async invocada con await (sin anidar event loops) en read-only.
        code = await script_module.run_audit(script_module._parse_args(["--db"]))
        captured = capsys.readouterr()
        assert code == 0
        report = json.loads(captured.out)["report"]
        assert report["overall"] == "PASS"
        assert report["inputs"]["mode"] == "db_readonly"
        report_issues = " ".join(str(item) for item in report.get("issues", []))
        assert "identity_layer_unavailable:bindings" not in report_issues
        assert "identity_reference_missing:trials.proposalId" not in report_issues
        assert report["issues"] == []
    finally:
        async with audit_identity_pg_factory() as session:
            await session.execute(
                delete(SimFillFinanceContextRow).where(
                    SimFillFinanceContextRow.execution_id == fill_id
                )
            )
            await session.execute(
                delete(ResearchTrialRow).where(ResearchTrialRow.id == trial_id)
            )
            await session.execute(
                delete(HypothesisRow).where(HypothesisRow.id == hypothesis_id)
            )
            await session.execute(
                delete(OhlcvBarRow).where(
                    OhlcvBarRow.id == f"bar-wave1-a01-{token}"
                )
            )
            await session.execute(
                delete(InstrumentRow).where(InstrumentRow.id == instrument_id)
            )
            await session.commit()


@pytest.mark.asyncio
async def test_pg_full_identity_chain_14_layers_measured_and_cross_binding_fails_closed(
    audit_identity_pg_factory: async_sessionmaker[AsyncSession],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Cadena completa de 14 capas (dos BBVA) ⇒ overall=PASS; binding cruzado ⇒ FAIL."""
    from bolsa_application.auto_identity_audit import (
        AUTO_IDENTITY_LAYERS,
        audit_auto_identity,
    )
    from bolsa_infrastructure.database.models.tables import AutoEvidenceBindingRow
    from tests._a01_full_chain_seed import (
        cleanup_full_identity_chain,
        seed_full_identity_chain,
    )

    token = uuid.uuid4().hex[:10]
    script_module = importlib.import_module("auto_identity_audit")
    isolated_audit_pg_url()
    try:
        async with audit_identity_pg_factory() as session:
            summary = await seed_full_identity_chain(session, token=token)
            await session.commit()

        id_es, id_mx = summary["instruments"]
        snapshot = await script_module._load_db_snapshot()
        filtered = _filter_snapshot(snapshot, {id_es, id_mx})
        assert filtered["layerStatus"] == {
            layer: "measured" for layer in AUTO_IDENTITY_LAYERS
        }
        result = audit_auto_identity(filtered)
        assert result["issues"] == []
        assert result["instrumentCount"] == 2
        assert result["tickerCollisions"]["BBVA"] == [id_es, id_mx]
        assert result["layerCounts"] == {layer: 2 for layer in AUTO_IDENTITY_LAYERS}
        statuses = {check["id"]: check["status"] for check in result["checks"]}
        assert statuses == {
            "AUTO-ID-01": "PASS",
            "AUTO-ID-02": "PASS",
            "AUTO-ID-03": "PASS",
        }

        # CLI completa sobre la base aislada con las 14 capas sembradas: PASS real.
        code = await script_module.run_audit(script_module._parse_args(["--db"]))
        captured = capsys.readouterr()
        assert code == 0
        report = json.loads(captured.out)["report"]
        assert report["overall"] == "PASS"
        assert report["issues"] == []
        assert report["inputs"]["mode"] == "db_readonly"

        # Binding con instrumento y evidencia de instrumentos distintos: FK válidas,
        # pero la auditoría de identidad debe fallar cerrada en AUTO-ID-03.
        async with audit_identity_pg_factory() as session:
            session.add(
                AutoEvidenceBindingRow(
                    binding_id=f"{summary['prefix']}bind-cross",
                    instrument_id=id_es,
                    evidence_id=f"{summary['prefix']}ev-mx",
                    strategy_definition_id=None,
                    source="synthetic-a01",
                    created_at=datetime.now(UTC),
                )
            )
            await session.commit()

        snapshot2 = await script_module._load_db_snapshot()
        filtered2 = _filter_snapshot(snapshot2, {id_es, id_mx})
        broken = audit_auto_identity(filtered2)
        broken_statuses = {check["id"]: check["status"] for check in broken["checks"]}
        assert broken_statuses["AUTO-ID-03"] == "FAIL"
        joined = " ".join(broken["issues"])
        expected = (
            "identity_cross_layer_instrument_mismatch:bindings.evidenceId"
            f"->evidences:a01-{token}-ev-mx:{id_es}!={id_mx}"
        )
        assert expected in joined
    finally:
        async with audit_identity_pg_factory() as session:
            await cleanup_full_identity_chain(session, token=token)
            await session.commit()
        async with audit_identity_pg_factory() as session:
            remaining = (
                await session.execute(
                    select(AutoEvidenceBindingRow.binding_id).where(
                        AutoEvidenceBindingRow.binding_id.like(f"a01-{token}-%")
                    )
                )
            ).all()
            assert remaining == []


@pytest.mark.asyncio
async def test_pg_evidences_without_bindings_fails_closed(
    audit_identity_pg_factory: async_sessionmaker[AsyncSession],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Eliminar bindings conservando evidencias ⇒ AUTO-ID-03 FAIL y exit 2."""
    from bolsa_application.auto_identity_audit import audit_auto_identity
    from bolsa_infrastructure.database.models.tables import (
        AutoEvidenceBindingRow,
        ResearchEvidenceRow,
    )
    from tests._a01_full_chain_seed import (
        cleanup_full_identity_chain,
        seed_full_identity_chain,
    )

    token = uuid.uuid4().hex[:10]
    script_module = importlib.import_module("auto_identity_audit")
    isolated_audit_pg_url()
    try:
        async with audit_identity_pg_factory() as session:
            summary = await seed_full_identity_chain(session, token=token)
            await session.commit()

        id_es, id_mx = summary["instruments"]
        prefix = summary["prefix"]
        async with audit_identity_pg_factory() as session:
            await session.execute(
                delete(AutoEvidenceBindingRow).where(
                    AutoEvidenceBindingRow.binding_id.like(f"{prefix}%")
                )
            )
            await session.commit()

        async with audit_identity_pg_factory() as session:
            evidence_rows = (
                await session.execute(
                    select(ResearchEvidenceRow.id).where(
                        ResearchEvidenceRow.id.like(f"{prefix}%")
                    )
                )
            ).all()
            assert len(evidence_rows) == 2

        snapshot = await script_module._load_db_snapshot()
        filtered = _filter_snapshot(snapshot, {id_es, id_mx})
        assert filtered["layerStatus"]["bindings"] == "measured"
        assert filtered["bindings"] == []
        result = audit_auto_identity(filtered)
        statuses = {check["id"]: check["status"] for check in result["checks"]}
        assert statuses["AUTO-ID-03"] == "FAIL"
        issues = " ".join(result["issues"])
        assert "identity_evidence_unbound:" in issues
        assert f"{prefix}ev-es" in issues
        assert f"{prefix}ev-mx" in issues

        code = await script_module.run_audit(script_module._parse_args(["--db"]))
        captured = capsys.readouterr()
        assert code == 2
        report = json.loads(captured.out)["report"]
        assert report["overall"] == "FAIL"
        report_issues = " ".join(str(item) for item in report.get("issues", []))
        assert "identity_evidence_unbound:" in report_issues
    finally:
        async with audit_identity_pg_factory() as session:
            await cleanup_full_identity_chain(session, token=token)
            await session.commit()


@pytest.mark.asyncio
async def test_pg_research_evidence_repository_inserts_durable_binding(
    audit_identity_pg_factory: async_sessionmaker[AsyncSession],
) -> None:
    """El repositorio real produce un binding atómico evidencia→instrumento."""
    from bolsa_infrastructure.database.models.tables import (
        AutoEvidenceBindingRow,
        InstrumentRow,
        ResearchEvidenceRow,
    )
    from bolsa_infrastructure.database.repositories.research_evidence_repository import (
        SqlAlchemyResearchEvidenceRepository,
    )

    token = uuid.uuid4().hex[:10]
    prefix = f"a01-{token}-"
    instrument_id = f"{prefix}inst-prod"
    evidence_id = f"{prefix}ev-prod"
    now = datetime.now(UTC)
    try:
        async with audit_identity_pg_factory() as session:
            session.add(
                InstrumentRow(
                    id=instrument_id,
                    symbol="A01PROD",
                    yahoo_symbol=f"A01PROD.{token}",
                    isin=None,
                    name="SYNTHETIC-PG-A01-PRODUCER",
                    exchange="BMAD",
                    country="ES",
                    currency="EUR",
                    type="stock",
                    is_active=True,
                    sector="FINANCIALS",
                    profile_snapshot={},
                    created_at=now,
                    updated_at=now,
                )
            )
            await session.flush()
            repo = SqlAlchemyResearchEvidenceRepository(session)
            evidence = await repo.insert_evidence(
                instrument_id=instrument_id,
                level="L1",
                source="synthetic-a01",
                evidence_weight=1.0,
                summary={},
                evidence_id=evidence_id,
            )
            assert evidence.id == evidence_id
            await session.commit()

        async with audit_identity_pg_factory() as session:
            bindings = (
                await session.execute(
                    select(AutoEvidenceBindingRow).where(
                        AutoEvidenceBindingRow.evidence_id == evidence_id
                    )
                )
            ).scalars().all()
            evidence_row = (
                await session.execute(
                    select(ResearchEvidenceRow).where(
                        ResearchEvidenceRow.id == evidence_id
                    )
                )
            ).scalar_one()
            assert len(bindings) == 1
            assert bindings[0].instrument_id == instrument_id
            assert bindings[0].source == "research_evidence_repository"
            assert bindings[0].created_at == evidence_row.created_at
    finally:
        async with audit_identity_pg_factory() as session:
            await session.execute(
                delete(AutoEvidenceBindingRow).where(
                    AutoEvidenceBindingRow.evidence_id == evidence_id
                )
            )
            await session.execute(
                delete(ResearchEvidenceRow).where(ResearchEvidenceRow.id == evidence_id)
            )
            await session.execute(
                delete(InstrumentRow).where(InstrumentRow.id == instrument_id)
            )
            await session.commit()


@pytest.mark.asyncio
async def test_migration_081_backfills_missing_bindings_idempotently(
    audit_identity_pg_factory: async_sessionmaker[AsyncSession],
) -> None:
    """081 crea bindings para evidencias existentes sin duplicar en re-ejecución."""
    from decimal import Decimal

    from bolsa_infrastructure.database.migrations import downgrade_to, migrate_to
    from bolsa_infrastructure.database.models.tables import (
        AutoEvidenceBindingRow,
        InstrumentRow,
        ResearchEvidenceRow,
    )

    token = uuid.uuid4().hex[:10]
    prefix = f"a01-{token}-"
    instrument_id = f"{prefix}inst-backfill"
    evidence_id = f"{prefix}ev-backfill"
    now = datetime.now(UTC)
    url = isolated_audit_pg_url()
    try:
        async with audit_identity_pg_factory() as session:
            session.add(
                InstrumentRow(
                    id=instrument_id,
                    symbol="A01BACK",
                    yahoo_symbol=f"A01BACK.{token}",
                    isin=None,
                    name="SYNTHETIC-PG-A01-BACKFILL",
                    exchange="BMAD",
                    country="ES",
                    currency="EUR",
                    type="stock",
                    is_active=True,
                    sector="FINANCIALS",
                    profile_snapshot={},
                    created_at=now,
                    updated_at=now,
                )
            )
            await session.flush()
            session.add(
                ResearchEvidenceRow(
                    id=evidence_id,
                    instrument_id=instrument_id,
                    trial_id=None,
                    hypothesis_id=None,
                    edge_report_id=None,
                    level="L1",
                    source="synthetic-a01",
                    evidence_weight=Decimal("1"),
                    summary={},
                    math_version=None,
                    created_at=now,
                )
            )
            await session.commit()

        for _ in range(2):
            await asyncio.to_thread(
                downgrade_to, "080_auto_evidence_bindings", database_url=url
            )
            await asyncio.to_thread(migrate_to, "head", database_url=url)
            async with audit_identity_pg_factory() as session:
                bindings = (
                    await session.execute(
                        select(AutoEvidenceBindingRow).where(
                            AutoEvidenceBindingRow.evidence_id == evidence_id
                        )
                    )
                ).scalars().all()
                assert len(bindings) == 1
                assert bindings[0].binding_id == f"a01-backfill-{evidence_id}"
                assert bindings[0].instrument_id == instrument_id
                assert bindings[0].source == "a01_backfill_081"
    finally:
        await asyncio.to_thread(migrate_to, "head", database_url=url)
        async with audit_identity_pg_factory() as session:
            await session.execute(
                delete(AutoEvidenceBindingRow).where(
                    AutoEvidenceBindingRow.evidence_id == evidence_id
                )
            )
            await session.execute(
                delete(ResearchEvidenceRow).where(ResearchEvidenceRow.id == evidence_id)
            )
            await session.execute(
                delete(InstrumentRow).where(InstrumentRow.id == instrument_id)
            )
            await session.commit()

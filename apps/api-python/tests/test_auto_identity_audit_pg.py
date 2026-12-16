"""A-01 — integración PostgreSQL aislada de identidad transversal AUTO.

Certifica contra PostgreSQL real (read-only en la auditoría; siembra sintética
con limpieza estricta):

* dos instrumentos con el MISMO ticker ``BBVA`` se resuelven por ``instrumentId``
  canónico sin fusionarse; resolver por ticker es ambiguo y falla cerrado;
* la auditoría de identidad en modo BD detecta referencias huérfanas y casing
  incoherente, y conserva la cadena canónica cuando las referencias son limpias.

GOBIERNO DE HONESTIDAD: sin PostgreSQL real hace ``pytest.skip``; con
``AUTO_IDENTITY_CHAIN_PG_REQUIRED=1`` el skip es FALLO DURO (mismo gate que las
suites existentes de identidad PG). Nunca abre el bridge LIVE.
"""

from __future__ import annotations

import asyncio
import importlib
import sys
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.test_auto_identity_chain_battery_pg import (  # noqa: F401
    identity_pg_factory,
)

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))


def _filter_snapshot(snapshot: dict[str, Any], allowed_ids: set[str]) -> dict[str, Any]:
    filtered: dict[str, Any] = {}
    for layer, rows in snapshot.items():
        if not isinstance(rows, list):
            continue
        if layer == "instruments":
            filtered[layer] = [
                row
                for row in rows
                if str(row.get("instrumentId") or "") in allowed_ids
            ]
        else:
            filtered[layer] = [
                row
                for row in rows
                if str(row.get("instrumentId") or "") in allowed_ids
            ]
    return filtered


@pytest.mark.asyncio
async def test_pg_same_ticker_canonical_orphan_and_casing_audit(
    identity_pg_factory: async_sessionmaker[AsyncSession],  # noqa: F811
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

    async with identity_pg_factory() as session:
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
        async with identity_pg_factory() as session:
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
        assert clean_result["issues"] == []
        assert clean_result["instrumentCount"] == 2
        assert clean_result["tickerCollisions"]["BBVA"] == [id_es, id_mx]
        assert clean_result["layerCounts"]["ohlcv"] >= 2
        assert clean_result["layerCounts"]["sectorObservations"] >= 2
        assert clean_result["layerCounts"]["journal"] >= 2

        # Referencias huérfanas y casing incoherente sembradas en capa journal (sin FK).
        async with identity_pg_factory() as session:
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
        async with identity_pg_factory() as session:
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
        async with identity_pg_factory() as session:
            remaining = (
                await session.execute(
                    select(InstrumentRow.id).where(
                        InstrumentRow.id.in_([id_es, id_mx, id_orphan])
                    )
                )
            ).all()
            assert remaining == []

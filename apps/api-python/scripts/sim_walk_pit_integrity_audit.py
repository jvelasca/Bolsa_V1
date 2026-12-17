#!/usr/bin/env python3
"""Auditoría PIT de integridad de solo lectura — Gate 0 DÍA-D (Sim Walk).

Uso::

    uv run --no-sync python apps/api-python/scripts/sim_walk_pit_integrity_audit.py \\
        --t0 2026-01-20 --value-symbol OR --out pit-or.json
    uv run --no-sync python apps/api-python/scripts/sim_walk_pit_integrity_audit.py \\
        --t0 2026-01-20 --estudio --out pit-estudio.json
    uv run --no-sync python apps/api-python/scripts/sim_walk_pit_integrity_audit.py \\
        --t0 2026-01-20 --universe OR,SAN.MC --out pit.json

Solo lee ``ohlcv_bars``, ``instrument_sector_observations`` e ``instruments``:
no ejecuta migraciones ni escribe en base de datos. Devuelve ``0`` únicamente
si el informe queda en ``PASS``; cualquier hueco o incertidumbre devuelve ``2``.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _dia_d_sim_audit_common as audit_common  # noqa: E402

logger = logging.getLogger("sim_walk_pit_integrity_audit")
_FUTURE_BAR_LOOKAHEAD_DAYS = 31


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Auditoría PIT de solo lectura (sector, ADV20, divisa, identidad)"
    )
    parser.add_argument("--t0", type=str, required=True, help="Fecha de corte YYYY-MM-DD")
    audit_common.add_universe_arguments(parser, required=True)
    parser.add_argument("--out", type=Path, default=None, help="Ruta del informe JSON")
    return parser.parse_args(argv)


def _universe_source(args: argparse.Namespace) -> str | None:
    mode = audit_common.universe_mode_from_args(args)
    if mode == "value":
        return "argument:--value-symbol"
    if mode == "estudio":
        return f"lista:{audit_common.ESTUDIO_LIST_ID}"
    if mode == "explicit":
        return "argument:--universe"
    return None


def _to_float(value: object) -> float:
    return float(cast(Any, value))


def _bar_row_to_dict(
    instrument_id: object,
    ts: object,
    open_: object,
    high: object,
    low: object,
    close: object,
    volume: object,
) -> dict[str, Any]:
    day = (
        ts.astimezone(UTC).date().isoformat()
        if isinstance(ts, datetime)
        else str(ts)[:10]
    )
    return {
        "instrumentId": str(instrument_id),
        "timestamp": f"{day}T00:00:00Z",
        "open": _to_float(open_),
        "high": _to_float(high),
        "low": _to_float(low),
        "close": _to_float(close),
        "volume": _to_float(volume or 0),
    }


async def _audit(args: argparse.Namespace) -> dict[str, Any]:
    from sqlalchemy import select

    from bolsa_application.dia_d_sim_pit_audit import build_pit_integrity_report
    from bolsa_application.dia_d_sim_pit_preflight import PitPreflightInstrument
    from bolsa_infrastructure.database.models.tables import InstrumentRow, OhlcvBarRow
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        SqlAlchemyInstrumentSectorObservationRepository,
    )

    t0 = audit_common.parse_t0(args.t0)
    code = audit_common.collect_code_metadata()
    mode_fallback = audit_common.universe_mode_from_args(args)
    source_fallback = _universe_source(args)
    engine, factory = audit_common.create_readonly_database()
    try:
        async with factory() as session:
            try:
                selection = await audit_common.resolve_universe_identifiers(session, args)
            except audit_common.UniverseResolutionError as exc:
                return build_pit_integrity_report(
                    t0=t0,
                    instruments=[],
                    observations_as_of={},
                    observation_history=[],
                    bars_by_symbol={},
                    future_bars_by_symbol={},
                    identity_error=str(exc),
                    universe_mode=mode_fallback,
                    universe_source=source_fallback,
                    code=code,
                )
            resolved_list, identity_error = await audit_common.resolve_universe_instruments(
                session,
                list(selection["symbols"]),
            )
            resolved = {item.key: item for item in resolved_list}
            canonical_ids = sorted({item.instrument_id for item in resolved_list})
            logical_by_canonical = {
                item.instrument_id: key for key, item in resolved.items()
            }
            observations_as_of_payload: dict[str, dict[str, Any]] = {}
            history_payload: list[dict[str, Any]] = []
            current_sector_by_instrument: dict[str, Any] = {}
            bars_by_symbol: dict[str, list[dict[str, Any]]] = {key: [] for key in resolved}
            future_bars_by_symbol: dict[str, list[dict[str, Any]]] = {
                key: [] for key in resolved
            }
            if canonical_ids:
                repo = SqlAlchemyInstrumentSectorObservationRepository(session)
                observations = await repo.latest_as_of(canonical_ids, as_of=t0)
                for instrument_id, obs in observations.items():
                    observations_as_of_payload[instrument_id] = {
                        "sector": obs.sector,
                        "asOf": obs.as_of,
                        "source": obs.source,
                        "sourceReference": obs.source_reference,
                        "sourceVersion": obs.source_version,
                        "retrievedAt": obs.retrieved_at,
                    }
                history = await repo.list_for_instruments(canonical_ids)
                for obs in history:
                    history_payload.append(
                        {
                            "instrumentId": obs.instrument_id,
                            "asOf": obs.as_of,
                            "sector": obs.sector,
                            "source": obs.source,
                            "sourceReference": obs.source_reference,
                            "sourceVersion": obs.source_version,
                            "retrievedAt": obs.retrieved_at,
                        }
                    )
                current_rows = (
                    await session.execute(
                        select(InstrumentRow.id, InstrumentRow.sector).where(
                            InstrumentRow.id.in_(canonical_ids)
                        )
                    )
                ).all()
                for instrument_id, sector in current_rows:
                    current_sector_by_instrument[str(instrument_id)] = sector
                t0_dt = datetime.fromisoformat(t0).replace(tzinfo=UTC)
                end = t0_dt + timedelta(days=1)
                future_end = t0_dt + timedelta(days=1 + _FUTURE_BAR_LOOKAHEAD_DAYS)
                base_columns = (
                    OhlcvBarRow.instrument_id,
                    OhlcvBarRow.timestamp,
                    OhlcvBarRow.open,
                    OhlcvBarRow.high,
                    OhlcvBarRow.low,
                    OhlcvBarRow.close,
                    OhlcvBarRow.volume,
                )
                bar_rows = (
                    await session.execute(
                        select(*base_columns)
                        .where(
                            OhlcvBarRow.instrument_id.in_(canonical_ids),
                            OhlcvBarRow.timeframe == "1d",
                            OhlcvBarRow.timestamp < end,
                        )
                        .order_by(OhlcvBarRow.timestamp.asc())
                    )
                ).all()
                for row in bar_rows:
                    payload = _bar_row_to_dict(*row)
                    logical = logical_by_canonical.get(payload["instrumentId"])
                    if logical is not None:
                        bars_by_symbol.setdefault(logical, []).append(payload)
                future_rows = (
                    await session.execute(
                        select(*base_columns)
                        .where(
                            OhlcvBarRow.instrument_id.in_(canonical_ids),
                            OhlcvBarRow.timeframe == "1d",
                            OhlcvBarRow.timestamp >= end,
                            OhlcvBarRow.timestamp < future_end,
                        )
                        .order_by(OhlcvBarRow.timestamp.asc())
                    )
                ).all()
                for row in future_rows:
                    payload = _bar_row_to_dict(*row)
                    logical = logical_by_canonical.get(payload["instrumentId"])
                    if logical is not None:
                        future_bars_by_symbol.setdefault(logical, []).append(payload)
            instruments = [
                PitPreflightInstrument(
                    key=key,
                    instrument_id=item.instrument_id,
                    symbol=item.symbol,
                    currency=item.currency,
                )
                for key, item in sorted(resolved.items())
            ]
            return build_pit_integrity_report(
                t0=t0,
                instruments=instruments,
                observations_as_of=observations_as_of_payload,
                observation_history=history_payload,
                bars_by_symbol=bars_by_symbol,
                future_bars_by_symbol=future_bars_by_symbol,
                identity_error=identity_error,
                current_sector_by_instrument=current_sector_by_instrument,
                universe_mode=str(selection["mode"]),
                universe_source=str(selection["source"]),
                code=code,
            )
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _parse_args(argv)
    try:
        report = audit_common.run_async(_audit(args))
        return audit_common.emit_report(report, args.out)
    except Exception as exc:  # noqa: BLE001 — CLI: mensaje claro, código 2
        logger.exception("sim walk pit integrity audit failed")
        print(f"blocked: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

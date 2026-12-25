#!/usr/bin/env python3
"""Auditoría de causalidad e invariancia del futuro — Gate 0 DÍA-D (Sim Walk).

Modos (excluyentes)::

    # Pack hermético: ejecuta baseline y mutaciones de futuro en memoria
    uv run --no-sync python apps/api-python/scripts/sim_walk_causality_audit.py \\
        --pack pack.json --decision-day 2026-01-20 --out causalidad-pack.json

    # Run persistido: checks estáticos + invariancia de helpers PIT
    uv run --no-sync python apps/api-python/scripts/sim_walk_causality_audit.py \\
        --run-id <run> --out causalidad-run.json

    # Universo + t0: invariancia de helpers PIT (motor queda NOT_RUN sin --pack)
    uv run --no-sync python apps/api-python/scripts/sim_walk_causality_audit.py \\
        --t0 2026-01-20 --value-symbol OR --out causalidad-or.json

Solo lectura sobre base de datos: no ejecuta migraciones ni escribe. Devuelve
``0`` solo si el informe queda en ``PASS`` (lo que exige modo ``--pack`` y todas
las comprobaciones en ``PASS``); en el resto devuelve ``2``.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _dia_d_sim_audit_common as audit_common  # noqa: E402

logger = logging.getLogger("sim_walk_causality_audit")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Auditoría de causalidad e invariancia del futuro (solo lectura)"
    )
    parser.add_argument("--pack", type=Path, default=None, help="Pack JSON hermético")
    parser.add_argument("--decision-day", type=str, default=None, help="Día D (YYYY-MM-DD) para prefijo")
    parser.add_argument("--run-id", type=str, default=None, help="Run de dia_d_sim_runs a auditar")
    parser.add_argument("--t0", type=str, default=None, help="Fecha de corte YYYY-MM-DD")
    audit_common.add_universe_arguments(parser, required=False)
    parser.add_argument("--out", type=Path, default=None, help="Ruta del informe JSON")
    args = parser.parse_args(argv)
    errors = validate_causality_args(args)
    if errors:
        parser.error("; ".join(errors))
    return args


def validate_causality_args(args: argparse.Namespace) -> list[str]:
    """Valida combinaciones de modo; devuelve lista de errores (vacía si válido)."""
    errors: list[str] = []
    mode = audit_common.universe_mode_from_args(args)
    if args.pack is not None:
        if args.run_id is not None:
            errors.append("--pack es excluyente con --run-id")
        if mode is not None:
            errors.append("--pack es excluyente con --value-symbol/--estudio/--universe")
        if args.t0 is not None:
            errors.append("--pack no acepta --t0 (el pack ya incluye t0/t1)")
        return errors
    if args.decision_day is not None:
        errors.append("--decision-day solo aplica con --pack")
    if args.run_id is not None:
        if mode is not None:
            errors.append("--run-id es excluyente con --value-symbol/--estudio/--universe")
        if args.t0 is not None:
            errors.append("--run-id no se combina con --t0")
        return errors
    if args.t0 is None:
        errors.append("se requiere --t0 en modo universo (o usar --pack/--run-id)")
    if mode is None:
        errors.append(
            "se requiere uno de --value-symbol, --estudio o --universe (o usar --pack/--run-id)"
        )
    return errors


def _make_sector_selector() -> Callable[..., Mapping[str, Any]]:
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        latest_sector_observations,
    )

    def _select(rows: Any, *, as_of: str) -> dict[str, dict[str, Any]]:
        selected = latest_sector_observations(rows, as_of=as_of)
        return {
            instrument_id: {
                "asOf": obs.as_of,
                "sector": obs.sector,
                "source": obs.source,
            }
            for instrument_id, obs in selected.items()
        }

    return _select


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


async def _fetch_bars_le_t0(
    session: Any,
    canonical_ids: list[str],
    t0: str,
) -> dict[str, list[dict[str, Any]]]:
    from sqlalchemy import select

    from bolsa_infrastructure.database.models.tables import OhlcvBarRow

    if not canonical_ids:
        return {}
    end = datetime.fromisoformat(t0).replace(tzinfo=UTC) + timedelta(days=1)
    rows = (
        await session.execute(
            select(
                OhlcvBarRow.instrument_id,
                OhlcvBarRow.timestamp,
                OhlcvBarRow.open,
                OhlcvBarRow.high,
                OhlcvBarRow.low,
                OhlcvBarRow.close,
                OhlcvBarRow.volume,
            )
            .where(
                OhlcvBarRow.instrument_id.in_(canonical_ids),
                OhlcvBarRow.timeframe == "1d",
                OhlcvBarRow.timestamp < end,
            )
            .order_by(OhlcvBarRow.timestamp.asc())
        )
    ).all()
    by_id: dict[str, list[dict[str, Any]]] = {iid: [] for iid in canonical_ids}
    for row in rows:
        payload = _bar_row_to_dict(*row)
        by_id.setdefault(payload["instrumentId"], []).append(payload)
    return by_id


async def _fetch_sector_rows(
    session: Any,
    canonical_ids: list[str],
) -> list[tuple[Any, ...]]:
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        SqlAlchemyInstrumentSectorObservationRepository,
    )

    if not canonical_ids:
        return []
    observations = await SqlAlchemyInstrumentSectorObservationRepository(
        session
    ).list_for_instruments(canonical_ids)
    return [
        (
            obs.instrument_id,
            obs.as_of,
            obs.sector,
            obs.source,
            obs.source_reference,
            obs.source_version,
            obs.retrieved_at,
        )
        for obs in observations
    ]


def _normalize_universe(raw: Any) -> list[str]:
    if not isinstance(raw, (list, tuple)):
        return []
    return [str(item).strip().upper() for item in raw if str(item or "").strip()]


def _as_mapping(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    return {}


def _run_universe(result: Mapping[str, Any], payload: Mapping[str, Any]) -> list[str]:
    inputs = _as_mapping(result.get("inputs"))
    symbols = _normalize_universe(inputs.get("universe"))
    if not symbols:
        symbols = _normalize_universe(result.get("universe"))
    if not symbols:
        symbols = _normalize_universe(payload.get("universe"))
    return symbols


def _run_t0(result: Mapping[str, Any], payload: Mapping[str, Any]) -> str:
    inputs = _as_mapping(result.get("inputs"))
    raw = inputs.get("t0") or payload.get("t0") or ""
    return str(raw).strip()[:10]


def _currencies_from_run(
    result: Mapping[str, Any],
    payload: Mapping[str, Any],
) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for source in (payload, result):
        context = source.get("bindingContext")
        if not isinstance(context, Mapping):
            continue
        for key, value in context.items():
            if not isinstance(value, Mapping):
                continue
            currency = value.get("currency") or value.get("liquidityCurrency")
            out[str(key).strip().upper()] = (
                str(currency).strip().upper()
                if isinstance(currency, str) and currency.strip()
                else None
            )
    return out


async def _audit(args: argparse.Namespace) -> dict[str, Any]:
    from sqlalchemy import select

    from bolsa_application.dia_d_sim_causality_audit import (
        build_db_causality_report,
        build_pack_causality_report,
    )
    from bolsa_infrastructure.database.models.tables import DiaDSimRunRow

    code = audit_common.collect_code_metadata()
    if args.pack is not None:
        pack = audit_common.load_json_file(Path(args.pack))
        if not isinstance(pack, Mapping):
            raise ValueError("pack debe ser un objeto JSON")
        return build_pack_causality_report(
            pack,
            decision_day=args.decision_day,
            sector_selector=_make_sector_selector(),
            code=code,
        )

    engine, factory = audit_common.create_readonly_database()
    try:
        async with factory() as session:
            if args.run_id is not None:
                run_row = (
                    await session.execute(
                        select(
                            DiaDSimRunRow.id,
                            DiaDSimRunRow.payload,
                            DiaDSimRunRow.result,
                        ).where(DiaDSimRunRow.id == str(args.run_id))
                    )
                ).first()
                if run_row is None:
                    return build_db_causality_report(
                        run_id=str(args.run_id),
                        run_present=False,
                        code=code,
                        universe_mode="run",
                        universe_source=f"dia_d_sim_runs:{args.run_id}",
                    )
                payload = dict(run_row[1] or {})
                result = dict(run_row[2] or {})
                symbols = _run_universe(result, payload)
                t0 = _run_t0(result, payload)
                resolved_list, identity_error = await audit_common.resolve_universe_instruments(
                    session,
                    symbols,
                )
                if identity_error is not None:
                    return build_db_causality_report(
                        run_id=str(args.run_id),
                        run_present=True,
                        result=result,
                        payload=payload,
                        t0=t0 or None,
                        universe=symbols,
                        universe_mode="run",
                        universe_source=f"dia_d_sim_runs:{args.run_id}",
                        identity_error=identity_error,
                        code=code,
                    )
                canonical_ids = [item.instrument_id for item in resolved_list]
                bars_by_symbol: dict[str, list[dict[str, Any]]] | None = None
                sector_rows: list[tuple[Any, ...]] | None = None
                t0_valid = False
                try:
                    if t0:
                        datetime.strptime(t0, "%Y-%m-%d")
                        t0_valid = True
                except ValueError:
                    t0_valid = False
                if t0_valid:
                    bars_by_id = await _fetch_bars_le_t0(session, canonical_ids, t0)
                    bars_by_symbol = {
                        item.key: bars_by_id.get(item.instrument_id, [])
                        for item in resolved_list
                    }
                    sector_rows = await _fetch_sector_rows(session, canonical_ids)
                currencies = _currencies_from_run(result, payload)
                for item in resolved_list:
                    if item.currency and item.key.upper() not in currencies:
                        currencies[item.key.upper()] = item.currency
                return build_db_causality_report(
                    run_id=str(args.run_id),
                    run_present=True,
                    result=result,
                    payload=payload,
                    t0=t0 or None,
                    universe=symbols,
                    universe_mode="run",
                    universe_source=f"dia_d_sim_runs:{args.run_id}",
                    bars_by_symbol=bars_by_symbol,
                    currency_by_symbol=currencies,
                    sector_rows=sector_rows,
                    sector_selector=_make_sector_selector(),
                    code=code,
                )

            t0 = audit_common.parse_t0(args.t0)
            mode_fallback = audit_common.universe_mode_from_args(args)
            source_fallback = (
                "argument:--value-symbol"
                if mode_fallback == "value"
                else (
                    f"lista:{audit_common.ESTUDIO_LIST_ID}"
                    if mode_fallback == "estudio"
                    else "argument:--universe"
                )
            )
            try:
                selection = await audit_common.resolve_universe_identifiers(session, args)
            except audit_common.UniverseResolutionError as exc:
                return build_db_causality_report(
                    run_id=None,
                    t0=t0,
                    universe=[],
                    universe_mode=mode_fallback,
                    universe_source=source_fallback,
                    identity_error=str(exc),
                    sector_selector=_make_sector_selector(),
                    code=code,
                )
            identifiers = list(selection["symbols"])
            resolved_list, identity_error = await audit_common.resolve_universe_instruments(
                session,
                identifiers,
            )
            if identity_error is not None:
                return build_db_causality_report(
                    run_id=None,
                    t0=t0,
                    universe=identifiers,
                    universe_mode=str(selection["mode"]),
                    universe_source=str(selection["source"]),
                    identity_error=identity_error,
                    sector_selector=_make_sector_selector(),
                    code=code,
                )
            canonical_ids = [item.instrument_id for item in resolved_list]
            bars_by_id = await _fetch_bars_le_t0(session, canonical_ids, t0)
            bars_by_symbol = {
                item.key: bars_by_id.get(item.instrument_id, [])
                for item in resolved_list
            }
            sector_rows = await _fetch_sector_rows(session, canonical_ids)
            currencies = {
                item.key.upper(): item.currency for item in resolved_list
            }
            return build_db_causality_report(
                run_id=None,
                t0=t0,
                universe=identifiers,
                universe_mode=str(selection["mode"]),
                universe_source=str(selection["source"]),
                bars_by_symbol=bars_by_symbol,
                currency_by_symbol=currencies,
                sector_rows=sector_rows,
                sector_selector=_make_sector_selector(),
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
        logger.exception("sim walk causality audit failed")
        print(f"blocked: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

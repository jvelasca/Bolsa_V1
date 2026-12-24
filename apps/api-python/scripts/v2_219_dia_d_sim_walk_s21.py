#!/usr/bin/env python3
"""V2.219 · Sim Walk S2.1 headless (PIT + métricas de reparto + decision-diff).

Lanza ``run_mode_a`` con ``FrozenExecutableSimSignalProvider``, escribe el
artefacto JSON (schema ``dia-d-sim-walk-v5``). API async = S3; UI = S4.

Modos
-----
* ``--demo`` — barras sintéticas + SMA corto; no necesita BD.
* ``--input-json`` — pack hermético:
  ``{policy, t0, t1, universe, barsBySymbol, executables, fills?, sectors?}``.
* ``--account-id`` — lee OHLCV / fills / policy de Postgres; executables desde
  ``--executables-json`` (mapa instrumento → executable) o ``--preset``.

Uso::

    uv run --no-sync python apps/api-python/scripts/v2_219_dia_d_sim_walk_s21.py \\
        --demo --out operability_runs/sim-walk/demo-s21.json

    uv run --no-sync python apps/api-python/scripts/v2_219_dia_d_sim_walk_s21.py \\
        --input-json path/to/pack.json --out out.json --contrast

Códigos: ``0`` ok; ``2`` bloqueado (sin datos / BD); ``1`` uso incorrecto.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DOTENV = _REPO_ROOT / ".env"
_BUMP = "2.11.253-beta"

logger = logging.getLogger("v2_219_dia_d_sim_walk_s21")


def _day_bounds(day: str) -> tuple[datetime, datetime]:
    start = datetime.fromisoformat(f"{day}T00:00:00+00:00")
    return start, start + timedelta(days=1)


def _short_sma_executable(instrument_id: str = "SIM") -> dict[str, Any]:
    return {
        "id": f"preset:sma_crossover:{instrument_id}",
        "version": 1,
        "presetKey": "sma_crossover",
        "universe": {"instrumentIds": [instrument_id]},
        "indicatorSpecs": [
            {"definitionId": "sma", "parameters": {"period": 2}},
            {"definitionId": "sma", "parameters": {"period": 4}},
        ],
        "entries": {
            "operator": "all",
            "rules": [
                {
                    "type": "indicator_cross",
                    "leftSpec": {"definitionId": "sma", "parameters": {"period": 2}},
                    "rightSpec": {"definitionId": "sma", "parameters": {"period": 4}},
                    "direction": "bullish",
                    "signalKind": "entry_long",
                }
            ],
        },
        "exits": {
            "operator": "all",
            "rules": [
                {
                    "type": "indicator_cross",
                    "leftSpec": {"definitionId": "sma", "parameters": {"period": 2}},
                    "rightSpec": {"definitionId": "sma", "parameters": {"period": 4}},
                    "direction": "bearish",
                    "signalKind": "exit",
                }
            ],
        },
    }


def _default_policy() -> dict[str, Any]:
    return {
        "enabled": True,
        "buyNotionalMin": 10,
        "buyNotionalMax": 100_000,
        "maxRiskPerTradePct": 5.0,
        "maxPositionPct": 50,
        "maxSingleNamePct": 50,
        "maxSectorExposurePct": 100,
        "maxOpenPositions": 10,
        "minNamesTarget": 1,
        "riskBudgetPct": 6.0,
    }


def _demo_pack() -> dict[str, Any]:
    """Pack sintético: serie plana + salto alcista el penúltimo día."""
    symbol = "SIM"
    days = [f"2026-01-{i:02d}" for i in range(2, 12)]
    bars: list[dict[str, Any]] = []
    for i, day in enumerate(days):
        close = 10.0 if i < len(days) - 2 else 20.0
        if i == len(days) - 1:
            close = 19.0  # día post-cruce
        bars.append(
            {
                "timestamp": f"{day}T00:00:00Z",
                "open": close,
                "high": close,
                "low": close,
                "close": close,
                "volume": 1000.0,
            }
        )
    return {
        "policy": _default_policy(),
        "t0": days[0],
        "t1": days[-1],
        "universe": [symbol],
        "barsBySymbol": {symbol: bars},
        "executables": {symbol: _short_sma_executable(symbol)},
        "sectors": {symbol: "tech"},
        "fills": [],
        "initialCapital": 100_000.0,
        "slippageBps": 5.0,
    }


def _artifact_to_dict(artifact: Any) -> dict[str, Any]:
    inputs = artifact.inputs
    return {
        "schemaVersion": artifact.schema_version,
        "honestyLabel": artifact.honesty_label,
        "inputHash": artifact.input_hash,
        "truncated": artifact.truncated,
        "requestedTradingDays": artifact.requested_trading_days,
        "usedTradingDays": artifact.used_trading_days,
        "portfolioFeedback": artifact.portfolio_feedback,
        "inputs": {
            "mode": inputs.mode,
            "t0": inputs.t0,
            "t1": inputs.t1,
            "universe": list(inputs.universe),
            "initialCapital": inputs.initial_capital,
            "slippageBps": inputs.slippage_bps,
            "seed": inputs.seed,
            "codeVersion": inputs.code_version,
            "maxTradingDays": inputs.max_trading_days,
            "policy": dict(inputs.policy),
        },
        "dailyCurve": [dict(row) for row in artifact.daily_curve],
        "metrics": dict(artifact.metrics) if artifact.metrics else None,
        "contrast": (
            [dict(row) for row in artifact.contrast] if artifact.contrast else None
        ),
        "decisionContrast": (
            dict(artifact.decision_contrast) if artifact.decision_contrast else None
        ),
        "signalEvalStats": (
            dict(artifact.signal_eval_stats)
            if getattr(artifact, "signal_eval_stats", None)
            else None
        ),
        "aborted": bool(getattr(artifact, "aborted", False)),
        "notes": list(artifact.notes),
        "bump": _BUMP,
    }


def _bindings_from_executables(
    executables: dict[str, Any],
    *,
    sectors: dict[str, str] | None = None,
) -> dict[str, Any]:
    from bolsa_application.dia_d_sim_signal_provider import FrozenExecutableBinding

    out: dict[str, Any] = {}
    for symbol, raw in executables.items():
        if not isinstance(raw, dict):
            continue
        out[str(symbol)] = FrozenExecutableBinding(
            executable=raw,
            strategy_definition_id=str(raw.get("id") or symbol),
            strategy_version=str(raw.get("version") or "1"),
            strategy_preset_key=str(raw.get("presetKey") or "") or None,
            sector=(sectors or {}).get(str(symbol)),
            liquidity_notional=1_000_000.0,
            edge=0.6,
        )
    return out


def _run_pack(
    pack: dict[str, Any],
    *,
    contrast: bool,
    max_trading_days: int | None,
    calendar_manifest: Any,
) -> dict[str, Any]:
    from bolsa_application.dia_d_sim_signal_provider import (
        FrozenExecutableSimSignalProvider,
    )
    from bolsa_application.dia_d_sim_walk import make_sim_run_inputs, run_mode_a

    universe = tuple(str(s) for s in (pack.get("universe") or ()))
    bars = pack.get("barsBySymbol") or {}
    executables = pack.get("executables") or {}
    sectors = {str(k): str(v) for k, v in (pack.get("sectors") or {}).items()}
    fills = pack.get("fills") or []
    if not universe or not bars or not executables:
        raise RuntimeError("pack incompleto: requiere universe, barsBySymbol y executables")

    bindings = _bindings_from_executables(executables, sectors=sectors)
    provider = FrozenExecutableSimSignalProvider(
        bindings=bindings,
        execution_bars_by_symbol=bars,
    )
    inputs = make_sim_run_inputs(
        policy=dict(pack.get("policy") or _default_policy()),
        mode="A",
        t0=str(pack["t0"]),
        t1=str(pack["t1"]),
        universe=universe,
        initial_capital=float(pack.get("initialCapital") or 100_000.0),
        slippage_bps=float(pack.get("slippageBps") or 5.0),
        code_version=_BUMP,
        max_trading_days=(
            int(max_trading_days)
            if max_trading_days is not None
            else int(pack.get("maxTradingDays") or 260)
        ),
    )
    artifact = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=provider,
        real_fills=fills if contrast else None,
        compute_contrast=bool(contrast and fills),
        sector_by_symbol=sectors or None,
        calendar_manifest=calendar_manifest,
        allow_legacy_calendar=False,
    )
    return _artifact_to_dict(artifact)


async def _load_pack_from_db(
    *,
    account_id: str,
    t0: str,
    t1: str,
    universe: list[str],
    executables: dict[str, Any],
    preset: str | None,
) -> dict[str, Any]:
    from dotenv import load_dotenv
    from sqlalchemy import select

    load_dotenv(_DOTENV, override=False)
    from bolsa_infrastructure.config import get_settings
    from bolsa_infrastructure.database.migrations import ensure_migrated
    from bolsa_infrastructure.database.models.tables import (
        InstrumentRow,
        OhlcvBarRow,
        SimFillFinanceContextRow,
    )
    from bolsa_infrastructure.database.session import create_engine, create_session_factory

    get_settings.cache_clear()
    settings = get_settings()
    await asyncio.to_thread(ensure_migrated)
    engine = create_engine(settings)
    factory = create_session_factory(engine)

    # Lookback para warmup de indicadores (PIT: el bucle clampa ≤ D).
    start, _ = _day_bounds(t0)
    bar_start = start - timedelta(days=200)
    _, end = _day_bounds(t1)

    async with factory() as session:
        watch = [s.strip().upper() for s in universe if s.strip()]
        if not watch:
            raise RuntimeError("universe vacío: pasa --universe SYM1,SYM2")

        bar_rows = (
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
                    OhlcvBarRow.instrument_id.in_(watch),
                    OhlcvBarRow.timeframe == "1d",
                    OhlcvBarRow.timestamp >= bar_start,
                    OhlcvBarRow.timestamp < end,
                )
                .order_by(OhlcvBarRow.timestamp.asc())
            )
        ).all()
        bars_by_symbol: dict[str, list[dict[str, Any]]] = {s: [] for s in watch}
        for instrument_id, ts, open_, high, low, close, volume in bar_rows:
            day = (
                ts.astimezone(UTC).date().isoformat()
                if isinstance(ts, datetime)
                else str(ts)[:10]
            )
            bars_by_symbol.setdefault(str(instrument_id), []).append(
                {
                    "timestamp": f"{day}T00:00:00Z",
                    "open": float(open_),
                    "high": float(high),
                    "low": float(low),
                    "close": float(close),
                    "volume": float(volume or 0),
                }
            )

        fill_rows = (
            await session.execute(
                select(
                    SimFillFinanceContextRow.created_at,
                    SimFillFinanceContextRow.instrument_id,
                    SimFillFinanceContextRow.side,
                    SimFillFinanceContextRow.quantity,
                    SimFillFinanceContextRow.price,
                    SimFillFinanceContextRow.cycle_id,
                )
                .where(
                    SimFillFinanceContextRow.account_id == account_id,
                    SimFillFinanceContextRow.created_at >= start,
                    SimFillFinanceContextRow.created_at < end,
                )
                .order_by(SimFillFinanceContextRow.created_at.asc())
            )
        ).all()
        fills: list[dict[str, Any]] = []
        for at, instrument_id, side, quantity, price, cycle_id in fill_rows:
            day = (
                at.astimezone(UTC).date().isoformat()
                if isinstance(at, datetime)
                else str(at)[:10]
            )
            fills.append(
                {
                    "day": day,
                    "instrumentId": str(instrument_id),
                    "side": str(side).lower(),
                    "quantity": float(quantity),
                    "price": float(price),
                    "cycleId": str(cycle_id) if cycle_id else None,
                }
            )

        from bolsa_application.portfolio_auto_policy import (
            PostgresPortfolioAutoPolicyStore,
        )

        policy = (
            await PostgresPortfolioAutoPolicyStore(session, autocommit=False).load(
                account_id
            )
        ).to_dict()

        sector_rows = (
            await session.execute(
                select(InstrumentRow.id, InstrumentRow.sector).where(
                    InstrumentRow.id.in_(watch)
                )
            )
        ).all()
        sectors = {
            str(iid): str(sector)
            for iid, sector in sector_rows
            if sector is not None and str(sector).strip()
        }

    resolved_execs = dict(executables)
    if not resolved_execs:
        from bolsa_analytics.signals.preset_catalog import strategy_definition_from_preset

        key = (preset or "sma_crossover").strip()
        for symbol in watch:
            resolved_execs[symbol] = strategy_definition_from_preset(key, [symbol])

    return {
        "policy": policy,
        "t0": t0,
        "t1": t1,
        "universe": watch,
        "barsBySymbol": bars_by_symbol,
        "executables": resolved_execs,
        "sectors": sectors,
        "fills": fills,
        "initialCapital": 100_000.0,
        "slippageBps": 5.0,
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sim Walk S2.1 headless runner")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="Pack sintético sin BD")
    mode.add_argument("--input-json", type=Path, help="Pack JSON hermético")
    mode.add_argument("--account-id", type=str, help="Carga OHLCV/fills/policy desde BD")
    parser.add_argument("--t0", type=str, help="Inicio YYYY-MM-DD (modo account)")
    parser.add_argument("--t1", type=str, help="Fin YYYY-MM-DD (modo account)")
    parser.add_argument("--universe", type=str, help="SYM1,SYM2 (modo account)")
    parser.add_argument(
        "--executables-json",
        type=Path,
        help="Mapa instrumento→executable (modo account)",
    )
    parser.add_argument(
        "--preset",
        type=str,
        default="sma_crossover",
        help="Preset si no hay executables-json (modo account)",
    )
    parser.add_argument("--contrast", action="store_true", help="Activa contraste C + decisionContrast")
    parser.add_argument("--max-trading-days", type=int, default=None)
    parser.add_argument(
        "--calendar-manifest",
        type=Path,
        default=None,
        help="Manifiesto versionado de calendario (si falta usa MARKET_CALENDAR_MANIFESTS_DIR)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=_REPO_ROOT / "operability_runs" / "sim-walk" / "s21-latest.json",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _parse_args(argv)
    try:
        if args.demo:
            pack = _demo_pack()
        elif args.input_json is not None:
            pack = json.loads(args.input_json.read_text(encoding="utf-8"))
            if not isinstance(pack, dict):
                raise RuntimeError("input-json debe ser un objeto")
        else:
            if not args.t0 or not args.t1 or not args.universe:
                print("--account-id requiere --t0 --t1 --universe", file=sys.stderr)
                return 1
            executables: dict[str, Any] = {}
            if args.executables_json is not None:
                raw = json.loads(args.executables_json.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise RuntimeError("executables-json debe ser un objeto")
                executables = raw
            pack = asyncio.run(
                _load_pack_from_db(
                    account_id=str(args.account_id),
                    t0=str(args.t0),
                    t1=str(args.t1),
                    universe=[s.strip() for s in str(args.universe).split(",")],
                    executables=executables,
                    preset=args.preset,
                )
            )
        if args.calendar_manifest is not None:
            from bolsa_market.market_calendar import load_calendar_manifest_file

            calendar_manifest = load_calendar_manifest_file(args.calendar_manifest)
        else:
            from dotenv import load_dotenv

            load_dotenv(_DOTENV, override=False)
            from bolsa_infrastructure.config import get_settings
            from bolsa_infrastructure.market_calendar_catalog import (
                resolve_runtime_calendar_manifest_default,
            )

            get_settings.cache_clear()
            calendar_manifest = resolve_runtime_calendar_manifest_default()
        artifact = _run_pack(
            pack,
            contrast=bool(args.contrast),
            max_trading_days=args.max_trading_days,
            calendar_manifest=calendar_manifest,
        )
    except Exception as exc:  # noqa: BLE001 — CLI: mensaje claro, código 2
        logger.exception("sim walk s2.1 failed")
        print(f"blocked: {exc}", file=sys.stderr)
        return 2

    out_path: Path = args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "ok": True,
                "out": str(out_path),
                "schemaVersion": artifact.get("schemaVersion"),
                "tradingDays": (artifact.get("metrics") or {}).get("tradingDays"),
                "netReturnPct": (artifact.get("metrics") or {}).get("netReturnPct"),
                "decisionContrast": artifact.get("decisionContrast") is not None,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

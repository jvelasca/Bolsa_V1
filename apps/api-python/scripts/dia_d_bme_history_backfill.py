#!/usr/bin/env python3
"""Backfill reproducible de barras diarias para calentar el embudo DÍA-D.

El preflight exige 60 sesiones válidas de calentamiento antes de ``t0``.
Los 33 valores BME de ESTUDIO tienen OHLCV desde 2021-10-27, insuficiente
para certificar ``2021-12-21``; este script completa el histórico previo
(por defecto 2021-01-01..2021-10-26) con el use case oficial
``BackfillInstrumentDailyBars`` (Yahoo, sanity checks y consolidación) y
registra la evidencia de barras añadidas por instrumento.

Uso::

    python apps/api-python/scripts/dia_d_bme_history_backfill.py --apply
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _dia_d_sim_audit_common as audit_common  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DOTENV = _REPO_ROOT / ".env"
DEFAULT_OUT = (
    _REPO_ROOT
    / "docs"
    / "engineering"
    / "evidence"
    / "dia-d-estudio-2026-12-19"
    / "ohlcv-warmup-bme-2026-12-21.json"
)
BME_TICKERS = (
    "ACX",
    "AENA",
    "ALM",
    "AMS",
    "ANA",
    "BBVA",
    "BKT",
    "CABK",
    "CAF",
    "CLNX",
    "COL",
    "ELE",
    "ENG",
    "FDR",
    "FER",
    "GRF",
    "IAG",
    "IBE",
    "IDR",
    "ITX",
    "LOG",
    "MAP",
    "MEL",
    "NTGY",
    "PHM",
    "RED",
    "REP",
    "ROVI",
    "SAB",
    "SCYR",
    "TEF",
    "UNI",
    "VIS",
)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Backfill OHLCV de calentamiento BME")
    parser.add_argument("--from-date", default="2021-01-01")
    parser.add_argument("--to-date", default="2021-10-26")
    parser.add_argument(
        "--tickers",
        default=",".join(BME_TICKERS),
        help="Lista separada por comas",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Escribe en BD (sin --apply no modifica; solo plan)",
    )
    return parser.parse_args(argv)


async def main() -> None:
    args = _parse_args()
    tickers = [t.strip().upper() for t in str(args.tickers).split(",") if t.strip()]
    unknown = sorted(set(tickers) - set(BME_TICKERS))
    if unknown:
        raise SystemExit(f"tickers desconocidos: {','.join(unknown)}")
    from_date = date.fromisoformat(args.from_date)
    to_date = date.fromisoformat(args.to_date)

    from dotenv import load_dotenv

    load_dotenv(_DOTENV, override=False)
    from sqlalchemy import func, select

    from bolsa_application.sync_instrument import BackfillInstrumentDailyBars
    from bolsa_infrastructure.database.migrations import ensure_migrated
    from bolsa_infrastructure.database.models.tables import (
        InstrumentRow,
        OhlcvBarRow,
    )
    from bolsa_infrastructure.database.repositories.instrument_repository import (
        SqlAlchemyInstrumentRepository,
    )
    from bolsa_infrastructure.database.repositories.ohlcv_repository import (
        SqlAlchemyOhlcvRepository,
    )

    if args.apply:
        from bolsa_infrastructure.config import get_settings
        from bolsa_infrastructure.database.session import (
            create_engine,
            create_session_factory,
        )

        get_settings.cache_clear()
        settings = get_settings()
        await asyncio.to_thread(ensure_migrated)
        engine = create_engine(settings)
        factory = create_session_factory(engine)
    else:
        engine, factory = audit_common.create_readonly_database()

    results: list[dict[str, Any]] = []
    try:
        async with factory() as session:
            rows = (
                await session.execute(
                    select(InstrumentRow.id, InstrumentRow.symbol).where(
                        InstrumentRow.exchange == "BME",
                        InstrumentRow.symbol.in_(tickers),
                    )
                )
            ).all()
            ids = {str(symbol): str(iid) for iid, symbol in rows}
            missing = sorted(set(tickers) - set(ids))
            if missing:
                raise SystemExit(f"instrumentos BME ausentes: {','.join(missing)}")
            for ticker in tickers:
                instrument_id = ids[ticker]
                before = (
                    await session.execute(
                        select(
                            func.min(OhlcvBarRow.timestamp),
                            func.count(),
                        ).where(
                            OhlcvBarRow.instrument_id == instrument_id,
                            OhlcvBarRow.timeframe == "1d",
                        )
                    )
                ).one()
                entry: dict[str, Any] = {
                    "ticker": ticker,
                    "instrumentId": instrument_id,
                    "requestedWindow": {
                        "from": from_date.isoformat(),
                        "to": to_date.isoformat(),
                    },
                    "minBarBefore": (
                        before[0].astimezone(UTC).date().isoformat()
                        if isinstance(before[0], datetime)
                        else str(before[0])[:10]
                        if before[0] is not None
                        else None
                    ),
                    "barCountBefore": int(before[1] or 0),
                }
                if args.apply:
                    use_case = BackfillInstrumentDailyBars(
                        SqlAlchemyInstrumentRepository(session),
                        SqlAlchemyOhlcvRepository(session),
                    )
                    result = await use_case.execute(
                        instrument_id,
                        from_date=from_date,
                        to_date=to_date,
                    )
                    await session.commit()
                    entry["status"] = result.status if result else "none"
                    entry["barsAdded"] = int(result.bars_added) if result else 0
                    entry["barsInserted"] = int(result.bars_inserted) if result else 0
                    entry["barsSkipped"] = int(result.bars_skipped) if result else 0
                    entry["error"] = result.error if result else None
                    after = (
                        await session.execute(
                            select(
                                func.min(OhlcvBarRow.timestamp),
                                func.count(),
                            ).where(
                                OhlcvBarRow.instrument_id == instrument_id,
                                OhlcvBarRow.timeframe == "1d",
                            )
                        )
                    ).one()
                    entry["minBarAfter"] = (
                        after[0].astimezone(UTC).date().isoformat()
                        if isinstance(after[0], datetime)
                        else str(after[0])[:10]
                        if after[0] is not None
                        else None
                    )
                    entry["barCountAfter"] = int(after[1] or 0)
                    print(
                        f"{ticker} status={entry['status']} added={entry['barsAdded']} "
                        f"min={entry['minBarBefore']}->{entry['minBarAfter']}"
                    )
                else:
                    entry["status"] = "planned"
                results.append(entry)
    finally:
        await engine.dispose()

    report = {
        "schemaVersion": "dia-d-ohlcv-warmup-backfill-v1",
        "generatedAt": datetime.now(UTC)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "applied": bool(args.apply),
        "window": {"from": from_date.isoformat(), "to": to_date.isoformat()},
        "tickers": results,
        "barsAddedTotal": sum(int(r.get("barsAdded", 0)) for r in results),
        "createdMinBefore": min(r["minBarBefore"] for r in results),
        "createdMinAfter": min(r["minBarAfter"] for r in results)
        if args.apply
        else None,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "out": str(args.out),
                "applied": report["applied"],
                "barsAddedTotal": report["barsAddedTotal"],
                "tickers": len(results),
            },
            ensure_ascii=False,
        )
    )
    if args.apply and any(
        r.get("status") not in ("success", "partial") for r in results
    ):
        raise SystemExit(2)


if __name__ == "__main__":
    audit_common.run_async(main())

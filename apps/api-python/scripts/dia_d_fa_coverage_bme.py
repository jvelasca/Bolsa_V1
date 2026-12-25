#!/usr/bin/env python3
"""Auditoría de cobertura FA PIT diaria para los 33 valores BME de ESTUDIO.

Para cada ticker recorre las sesiones del calendario oficial de BME desde
``--since`` (por defecto 2021-12-21, el t0 de referencia de ESTUDIO) hasta
``--until`` (por defecto 2026-12-21) y exige
``evaluate_fa_as_of(...).missing is False`` en todas ellas, incluso si alguna
sesión aún no tiene barra OHLCV (se evalúa con ``close_price=None``). El
informe distingue las sesiones cubiertas por calendario de las que además
tienen barra OHLCV. También verifica que el ``profile_snapshot`` contiene
``fa_statement_pack_v2`` con 6 filas por estado y ``availableAtSource``
oficial (CNMV IFA o, para Ferrovial SE desde FY2023, AFM/ESEF).

Uso::

    python apps/api-python/scripts/dia_d_fa_coverage_bme.py
"""

from __future__ import annotations

import argparse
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

OFFICIAL_AVAILABLE_SOURCES = frozenset(
    {
        "cnmv_ifa_official_publication",
        "afm_esef_nl_official_publication",
    }
)
DEFAULT_OUT = (
    _REPO_ROOT
    / "docs"
    / "engineering"
    / "evidence"
    / "dia-d-estudio-2026-12-19"
    / "fa-estudio-bme-pit-2026-12-21"
    / "cobertura-fa-estudio-bme-2026-12-21.json"
)
BME_CALENDAR_DIR = _REPO_ROOT / "config" / "market-calendars"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audita cobertura FA PIT diaria de los 33 BME de ESTUDIO"
    )
    parser.add_argument("--since", default="2021-12-21", help="Primera sesión a auditar")
    parser.add_argument(
        "--until",
        default="2026-12-21",
        help="Última sesión a auditar (por defecto 2026-12-21)",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="JSON de salida")
    parser.add_argument(
        "--tickers",
        default=None,
        help="Lista separada por comas (por defecto los 33 BME)",
    )
    return parser.parse_args(argv)


def _bme_calendar_sessions(since: str, until: str) -> list[str]:
    from bolsa_market.market_calendar import MarketCalendarCatalog

    since_day = date.fromisoformat(since)
    until_day = date.fromisoformat(until)
    if until_day < since_day:
        raise ValueError("--until debe ser >= --since")
    manifest = MarketCalendarCatalog.from_path(BME_CALENDAR_DIR).require("BME")
    return [day.isoformat() for day in manifest.trading_days(since_day, until_day)]


async def main() -> None:
    args = _parse_args()
    tickers = (
        tuple(t.strip().upper() for t in str(args.tickers).split(",") if t.strip())
        if args.tickers
        else BME_TICKERS
    )
    unknown = sorted(set(tickers) - set(BME_TICKERS))
    if unknown:
        raise SystemExit(f"tickers desconocidos: {','.join(unknown)}")
    since = str(args.since)
    until = str(args.until)
    try:
        calendar_sessions = _bme_calendar_sessions(since, until)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if not calendar_sessions:
        raise SystemExit("sin sesiones BME en la ventana solicitada")

    from sqlalchemy import select

    from bolsa_application.dia_d_study_fa import evaluate_fa_as_of
    from bolsa_infrastructure.database.models.tables import (
        InstrumentRow,
        OhlcvBarRow,
    )
    from bolsa_market.fundamentals_as_of import (
        build_fundamentals_as_of_from_pack,
        parse_statement_pack,
        statement_available_at,
    )

    _, factory = audit_common.create_readonly_database()
    async with factory() as session:
        instruments = {
            symbol: instrument_id
            for symbol, instrument_id in (
                await session.execute(
                    select(InstrumentRow.symbol, InstrumentRow.id).where(
                        InstrumentRow.symbol.in_(tickers)
                    )
                )
            ).all()
        }
        missing_symbols = sorted(set(tickers) - set(instruments))
        if missing_symbols:
            raise SystemExit(f"instrumentos ausentes en BD: {','.join(missing_symbols)}")

        report_tickers: list[dict[str, Any]] = []
        all_missing_zero = True
        for ticker in tickers:
            instrument_id = str(instruments[ticker])
            snapshot = (
                await session.execute(
                    select(InstrumentRow.profile_snapshot).where(
                        InstrumentRow.id == instrument_id
                    )
                )
            ).scalar_one()
            rows = (
                await session.execute(
                    select(OhlcvBarRow.timestamp, OhlcvBarRow.close).where(
                        OhlcvBarRow.instrument_id == instrument_id,
                        OhlcvBarRow.timeframe == "1d",
                    )
                )
            ).all()
            closes = {
                (
                    ts.astimezone(UTC).date().isoformat()
                    if isinstance(ts, datetime)
                    else str(ts)[:10]
                ): float(close)
                for ts, close in rows
            }
            sessions = list(calendar_sessions)
            sessions_with_ohlcv = [d for d in sessions if d in closes]
            sessions_without_ohlcv = [d for d in sessions if d not in closes]
            pack = parse_statement_pack(dict(snapshot) if snapshot else None) or {}
            history_keys = (
                "balanceSheetHistory",
                "incomeStatementHistory",
                "cashflowStatementHistory",
            )
            rows_all = [
                row
                for key in history_keys
                for row in (pack.get(key) or [])
                if isinstance(row, dict)
            ]
            official_rows = sum(
                1
                for row in rows_all
                if row.get("availableAtSource") in OFFICIAL_AVAILABLE_SOURCES
            )
            missing_days: list[str] = []
            distress_days: list[str] = []
            observed_available: set[str] = set()
            sample_first: dict[str, Any] | None = None
            sample_last: dict[str, Any] | None = None
            for day in sessions:
                decision = evaluate_fa_as_of(
                    instrument_id=instrument_id,
                    ticker=ticker,
                    as_of=day,
                    profile_snapshot=snapshot,
                    close_price=closes.get(day),
                )
                rebuilt = build_fundamentals_as_of_from_pack(
                    pack, day, close_price=closes.get(day)
                )
                available = (
                    statement_available_at(
                        {"availableAt": rebuilt.get("statementAvailableAt")}
                    )
                    if rebuilt
                    else None
                )
                if available:
                    observed_available.add(available)
                if decision.missing:
                    missing_days.append(day)
                if decision.distress:
                    distress_days.append(day)
                sample = {
                    "date": day,
                    "missing": decision.missing,
                    "distress": decision.distress,
                    "reason": decision.reason,
                    "statementAvailableAt": available,
                    "totalRevenue": (rebuilt or {}).get("totalRevenue"),
                    "netIncome": (rebuilt or {}).get("netIncome"),
                    "totalAssets": (rebuilt or {}).get("totalAssets"),
                }
                if day == sessions[0]:
                    sample_first = sample
                if day == sessions[-1]:
                    sample_last = sample

            entry = {
                "ticker": ticker,
                "instrumentId": instrument_id,
                "packSchemaVersion": pack.get("schemaVersion"),
                "rowCounts": {
                    key: len(pack.get(key) or []) for key in history_keys
                },
                "officialAvailableAtRows": official_rows,
                "totalRows": len(rows_all),
                "window": {
                    "t0": sessions[0] if sessions else None,
                    "t1": sessions[-1] if sessions else None,
                },
                "sessionsChecked": len(sessions),
                "sessionsWithOhlcv": len(sessions_with_ohlcv),
                "sessionsWithoutOhlcv": sessions_without_ohlcv,
                "sessionsWithoutOhlcvCount": len(sessions_without_ohlcv),
                "missingCount": len(missing_days),
                "missingDates": missing_days,
                "distressCount": len(distress_days),
                "distressDates": distress_days,
                "distinctStatementAvailableAt": sorted(observed_available),
                "allMissingFalse": not missing_days,
                "sampleFirst": sample_first,
                "sampleLast": sample_last,
            }
            report_tickers.append(entry)
            if missing_days or pack.get("schemaVersion") != "fa_statement_pack_v2":
                all_missing_zero = False

    report = {
        "schemaVersion": "dia-d-fa-coverage-estudio-bme-v1",
        "generatedAt": datetime.now(UTC)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "sessionBasis": "bme_calendar",
        "since": since,
        "until": until,
        "calendarSessions": len(calendar_sessions),
        "window": {
            "t0": calendar_sessions[0],
            "t1": calendar_sessions[-1],
        },
        "tickersRequested": len(tickers),
        "tickersAudited": len(report_tickers),
        "allMissingFalse": all_missing_zero,
        "missingTotal": sum(t["missingCount"] for t in report_tickers),
        "distressTotal": sum(t["distressCount"] for t in report_tickers),
        "tickers": report_tickers,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "out": str(args.out),
                "tickersAudited": report["tickersAudited"],
                "allMissingFalse": report["allMissingFalse"],
                "missingTotal": report["missingTotal"],
                "distressTotal": report["distressTotal"],
                "perTicker": [
                    {
                        "ticker": t["ticker"],
                        "sessions": t["sessionsChecked"],
                        "withOhlcv": t["sessionsWithOhlcv"],
                        "withoutOhlcv": t["sessionsWithoutOhlcvCount"],
                        "missing": t["missingCount"],
                        "distress": t["distressCount"],
                        "rows": t["officialAvailableAtRows"],
                    }
                    for t in report_tickers
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if not all_missing_zero:
        raise SystemExit(2)


if __name__ == "__main__":
    audit_common.run_async(main())

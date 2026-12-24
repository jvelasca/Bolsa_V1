#!/usr/bin/env python3
"""Replay de solo lectura de la ficha de análisis v2.

Camina el histórico diario, publica fichas y cierra estados. No envía órdenes
ni declara una operativa ganadora por la tasa de OBJETIVO ALCANZADO.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import psycopg

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages" / "py" / "analytics" / "src"))

from bolsa_analytics.analysis.card_v1 import build_technical_analysis_card  # noqa: E402
from bolsa_analytics.analysis.improvement_v1 import evaluate_improvement_candidate  # noqa: E402
from bolsa_analytics.analysis.outcome_v1 import (  # noqa: E402
    resolve_analysis_outcome,
    summarize_analysis_scorecard,
    weekday_session_dates,
)
from bolsa_analytics.indicators.compute import OhlcvBar  # noqa: E402

SYMBOLS = ("BBVA.MC", "SAN.MC")
OUT_DIR = ROOT / "docs" / "engineering" / "evidence" / "ficha-analisis-v2-2026-12-23"


def _database_url() -> str:
    env = os.environ.get("DATABASE_URL", "").strip()
    if not env:
        dotenv = ROOT / ".env"
        if dotenv.exists():
            for line in dotenv.read_text(encoding="utf-8").splitlines():
                if line.startswith("DATABASE_URL="):
                    env = line.split("=", 1)[1].strip().strip('"')
                    break
    if not env:
        raise RuntimeError("Falta DATABASE_URL")
    return env.replace("postgresql+psycopg://", "postgresql://", 1).split("?")[0]


def _load_instrument(conn: psycopg.Connection[Any], yahoo_symbol: str) -> tuple[str, str]:
    row = conn.execute(
        "SELECT id, symbol FROM instruments WHERE yahoo_symbol = %s",
        (yahoo_symbol,),
    ).fetchone()
    if row is None:
        raise RuntimeError(f"No está {yahoo_symbol} en instruments")
    return str(row[0]), str(row[1])


def _load_bars(
    conn: psycopg.Connection[Any],
    instrument_id: str,
    timeframe: str,
) -> list[OhlcvBar]:
    rows = conn.execute(
        """
        SELECT timestamp, open, high, low, close, volume
        FROM ohlcv_bars
        WHERE instrument_id = %s AND timeframe = %s
        ORDER BY timestamp ASC
        """,
        (instrument_id, timeframe),
    ).fetchall()
    bars: list[OhlcvBar] = []
    today = datetime.now(UTC).date()
    for ts, open_, high, low, close, volume in rows:
        stamp = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)
        bar_day = date.fromisoformat(stamp[:10])
        if timeframe == "1d" and bar_day >= today:
            continue
        bars.append(
            OhlcvBar(
                timestamp=stamp,
                open=float(open_),
                high=float(high),
                low=float(low),
                close=float(close),
                volume=float(volume),
            )
        )
    return bars


def replay_symbol(daily: list[OhlcvBar], hourly: list[OhlcvBar]) -> dict[str, Any]:
    cards: list[dict[str, Any]] = []
    close_targets = 0
    reward_risks: list[float] = []
    last_publish = len(daily) - 21
    for end in range(59, max(59, last_publish) + 1):
        window = daily[: end + 1]
        publication = build_technical_analysis_card(window)
        status = publication.get("status")
        outcome = None
        if status == "in_progress":
            future = daily[end + 1 :]
            as_of = date.fromisoformat(window[-1].timestamp[:10])
            session_dates = None
            if future:
                last = date.fromisoformat(future[min(len(future), 20) - 1].timestamp[:10])
                session_dates = weekday_session_dates(as_of, last)
            outcome = resolve_analysis_outcome(
                direction=publication.get("direction"),
                invalidation=(publication.get("invalidation") or {}).get("price"),
                target1=(publication.get("target1") or {}).get("price"),
                target2=(publication.get("target2") or {}).get("price"),
                subsequent_bars=future,
                entry=publication.get("referenceClose"),
                engine_version="analysis_engine_v2",
                as_of_bar_date=as_of,
                session_dates=session_dates,
                intrabar_bars=hourly or None,
            )
            status = outcome["status"]
            if publication.get("closeTarget"):
                close_targets += 1
            if publication.get("rewardRiskR") is not None:
                reward_risks.append(float(publication["rewardRiskR"]))
        cards.append({"status": status, "publication": publication, "outcome": outcome})
    scorecard = summarize_analysis_scorecard(cards)
    mean_rr = None if not reward_risks else round(sum(reward_risks) / len(reward_risks), 4)
    return {
        "bars": len(daily),
        "hourlyBars": len(hourly),
        "publishedOperable": len(reward_risks),
        "closeTargetCards": close_targets,
        "meanRewardRiskR": mean_rr,
        "scorecard": scorecard,
        "lastCard": None
        if not daily
        else {
            "asOf": daily[-1].timestamp[:10],
            "close": daily[-1].close,
            "direction": build_technical_analysis_card(daily).get("direction"),
            "status": build_technical_analysis_card(daily).get("status"),
            "mediasMovilesPct": build_technical_analysis_card(daily).get("mediasMovilesPct"),
            "indicadoresTecnicosPct": build_technical_analysis_card(daily).get(
                "indicadoresTecnicosPct"
            ),
        },
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {
        "engineVersion": "analysis_engine_v2",
        "generatedAt": datetime.now(UTC).isoformat(),
        "note": "OBJETIVO ALCANZADO mide veracidad técnica, no rentabilidad ni operativa ganadora.",
        "symbols": {},
    }
    series: list[list[OhlcvBar]] = []
    with psycopg.connect(_database_url()) as conn:
        for yahoo in SYMBOLS:
            instrument_id, symbol = _load_instrument(conn, yahoo)
            daily = _load_bars(conn, instrument_id, "1d")[-500:]
            hourly = _load_bars(conn, instrument_id, "1h")
            series.append(daily)
            report["symbols"][yahoo] = {
                "instrumentId": instrument_id,
                "symbol": symbol,
                **replay_symbol(daily, hourly),
            }
    if len(series) >= 2:
        report["improvement"] = evaluate_improvement_candidate(
            series[0],
            peer_bars=series,
        )
    out_json = OUT_DIR / "replay-bbva-san.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

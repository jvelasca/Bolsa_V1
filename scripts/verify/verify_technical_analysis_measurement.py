#!/usr/bin/env python3
"""Verificación de solo lectura de la medición de ficha ADR-058/059.

Sondas puras (sin DB, sin API, sin red):
- Calendario diario con festivo excluido por sesiones de manifiesto.
- Ventana semanal de 20 barras y detección de semana ISO completa ausente.
- ``threshold_first`` con barras 1h: racha adversa y cierre ``threshold_pierced``.

Uso (repo root):
  .venv\\Scripts\\python.exe -B scripts\\verify\\verify_technical_analysis_measurement.py
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ANALYTICS_SRC = ROOT / "packages" / "py" / "analytics" / "src"
if str(ANALYTICS_SRC) not in sys.path:
    sys.path.insert(0, str(ANALYTICS_SRC))

from bolsa_analytics.analysis.outcome_v1 import resolve_analysis_outcome  # noqa: E402
from bolsa_analytics.indicators.compute import OhlcvBar  # noqa: E402


def _flat_bars(days: list[date]) -> list[OhlcvBar]:
    return [
        OhlcvBar(f"{day.isoformat()}T00:00:00Z", 10.0, 10.2, 9.8, 10.0, 1)
        for day in days
    ]


def _daily_with_manifest_holiday() -> dict[str, object]:
    as_of = date(2024, 2, 29)
    weekdays: list[date] = []
    cursor = date(2024, 3, 1)
    while len(weekdays) < 21:
        if cursor.weekday() < 5:
            weekdays.append(cursor)
        cursor += timedelta(days=1)
    holiday = weekdays[10]
    sessions = [day for day in weekdays if day != holiday][:20]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.0,
        target1=12.0,
        subsequent_bars=_flat_bars(sessions),
        as_of_bar_date=as_of,
        session_dates=set(sessions),
        timeframe="1d",
        calendar_venue="BME",
    )
    assert outcome["status"] == "threshold_held", outcome
    assert outcome["calendarSource"] == "manifest", outcome
    assert outcome["calendarGap"] == [], outcome
    return {"status": outcome["status"], "calendarSource": outcome["calendarSource"]}


def _weekly_20_bars() -> dict[str, object]:
    as_of = date(2024, 1, 1)
    weekly = [date(2024, 1, 5) + timedelta(days=7 * i) for i in range(20)]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.0,
        target1=12.0,
        subsequent_bars=_flat_bars(weekly),
        as_of_bar_date=as_of,
        timeframe="1wk",
    )
    assert outcome["status"] == "threshold_held", outcome
    assert outcome["calendarSource"] == "weekday_fallback", outcome
    return {"status": outcome["status"], "calendarSource": outcome["calendarSource"]}


def _weekly_missing_full_week() -> dict[str, object]:
    as_of = date(2024, 1, 1)
    skipped = date(2024, 3, 8)
    all_days = [date(2024, 1, 5) + timedelta(days=7 * i) for i in range(21)]
    weekly = [day for day in all_days if day != skipped]
    last = weekly[-1]
    sessions = {
        day
        for day in (as_of + timedelta(days=i) for i in range(1, (last - as_of).days + 1))
        if day.weekday() < 5
    }
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.0,
        target1=12.0,
        subsequent_bars=_flat_bars(weekly),
        as_of_bar_date=as_of,
        session_dates=sessions,
        timeframe="1wk",
    )
    assert outcome["status"] == "in_progress", outcome
    assert outcome["ambiguity"] == "session_gap", outcome
    assert "2024-W10" in outcome["calendarGap"], outcome
    return {"status": outcome["status"], "calendarGap": outcome["calendarGap"]}


def _threshold_first_then_adverse() -> dict[str, object]:
    bars = [
        OhlcvBar("2024-02-01T00:00:00Z", 10.0, 11.5, 9.4, 10.2, 1),
        OhlcvBar("2024-02-02T00:00:00Z", 10.2, 10.3, 9.4, 9.5, 1),
    ]
    hours = [
        OhlcvBar("2024-02-01T10:00:00Z", 10.0, 10.1, 9.4, 9.8, 1),
        OhlcvBar("2024-02-01T11:00:00Z", 9.8, 11.5, 9.7, 10.2, 1),
    ]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=11.4,
        subsequent_bars=bars,
        entry=10.0,
        as_of_bar_date=date(2024, 1, 31),
        intrabar_bars=hours,
    )
    assert outcome["status"] == "invalidated", outcome
    assert outcome["barsObserved"] == 2, outcome
    return {"status": outcome["status"], "barsObserved": outcome["barsObserved"]}


def _threshold_first_single_bar_pierced() -> dict[str, object]:
    as_of = date(2024, 1, 31)
    days = [as_of + timedelta(days=i) for i in range(1, 21)]
    bars = [
        OhlcvBar(f"{days[0].isoformat()}T00:00:00Z", 10.0, 11.5, 9.4, 10.2, 1),
        *_flat_bars(days[1:]),
    ]
    hours = [
        OhlcvBar(f"{days[0].isoformat()}T10:00:00Z", 10.0, 10.1, 9.4, 9.8, 1),
        OhlcvBar(f"{days[0].isoformat()}T11:00:00Z", 9.8, 11.5, 9.7, 10.2, 1),
    ]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=11.4,
        subsequent_bars=bars,
        entry=10.0,
        as_of_bar_date=as_of,
        session_dates=set(days),
        intrabar_bars=hours,
    )
    assert outcome["status"] == "threshold_pierced", outcome
    return {"status": outcome["status"], "barsObserved": outcome["barsObserved"]}


def main() -> int:
    probes = {
        "daily_manifest_holiday": _daily_with_manifest_holiday,
        "weekly_20_bars": _weekly_20_bars,
        "weekly_missing_full_week": _weekly_missing_full_week,
        "threshold_first_then_adverse": _threshold_first_then_adverse,
        "threshold_first_single_bar_pierced": _threshold_first_single_bar_pierced,
    }
    result: dict[str, object] = {}
    for name, probe in probes.items():
        try:
            result[name] = {"ok": True, **probe()}
        except AssertionError as exc:
            result[name] = {"ok": False, "error": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if all(item["ok"] for item in result.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

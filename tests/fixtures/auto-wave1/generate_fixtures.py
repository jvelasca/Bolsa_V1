"""Generador determinista de fixtures sintéticos de la Ola 1 AUTO.

Todos los artefactos declaran explícitamente:
``fixtureClass="SYNTHETIC_TECHNICAL"``, ``isHistorical=false``,
``validatesPitHistory=false`` y ``validatesEconomicResults=false``.
No representan datos reales, históricos ni resultados económicos.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEED = 20261216
VERSION = "auto-wave1-fixtures-v1"
FLAGS = {
    "fixtureClass": "SYNTHETIC_TECHNICAL",
    "isHistorical": False,
    "validatesPitHistory": False,
    "validatesEconomicResults": False,
    "seed": SEED,
    "version": VERSION,
    "fixtureVersion": VERSION,
}


def write(name: str, payload: dict) -> None:
    data = dict(FLAGS)
    data.update(payload)
    (ROOT / name).write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def sessions(start: date, end: date, holidays: set[str]) -> list[date]:
    out: list[date] = []
    current = start
    while current <= end:
        if current.weekday() < 5 and current.isoformat() not in holidays:
            out.append(current)
        current += timedelta(days=1)
    return out


def main() -> None:
    rng = random.Random(SEED)
    holiday = "2026-01-19"
    calendar_sessions = sessions(date(2026, 1, 2), date(2026, 2, 20), {holiday})
    write(
        "calendar.json",
        {
            "venue": "BME",
            "timezone": "Europe/Madrid",
            "coverageStart": "2026-01-01",
            "coverageEnd": "2026-03-31",
            "holidays": [holiday],
            "partialCloses": [
                {
                    "date": "2026-01-30",
                    "closeTime": "14:00",
                    "reason": "SYNTHETIC_PARTIAL_CLOSE",
                }
            ],
            "regularOpenTime": "09:00",
            "regularCloseTime": "17:30",
            "regularPostCloseTime": "17:35",
            "version": "bme-synthetic-2026.1",
            "source": "synthetic-fixture-generator",
            "sourceVersion": VERSION,
            "provenance": {
                "origin": "generated",
                "note": "Calendario sintético; no usar como calendario de producción",
            },
        },
    )

    instruments = [
        {
            "instrumentId": "inst-bbva-es",
            "ticker": "BBVA",
            "isin": "SYNTHBBVAES001",
            "exchange": "BME",
            "currency": "EUR",
            "name": "BBVA Synthetic Spain",
        },
        {
            "instrumentId": "inst-bbva-mx",
            "ticker": "BBVA",
            "isin": "SYNTHBBVAMX002",
            "exchange": "BMV",
            "currency": "MXN",
            "name": "BBVA Synthetic Mexico",
        },
        {
            "instrumentId": "inst-san-es",
            "ticker": "SAN",
            "isin": "SYNTHSANES003",
            "exchange": "BME",
            "currency": "EUR",
            "name": "SAN Synthetic",
        },
    ]
    write("instruments.json", {"instruments": instruments})

    identity_layers = (
        "ohlcv",
        "sectorObservations",
        "trials",
        "proposals",
        "candidates",
        "versions",
        "journal",
        "reservations",
        "pendingOrders",
        "exits",
        "transactions",
        "fills",
        "evidences",
        "bindings",
    )
    write(
        "identity_chain.json",
        {
            "instruments": instruments,
            "ohlcv": [
                {"instrumentId": "inst-bbva-es", "symbol": "BBVA", "timestamp": "2026-01-02T17:30:00+01:00"},
                {"instrumentId": "inst-bbva-mx", "symbol": "BBVA", "timestamp": "2026-01-02T15:00:00-06:00"},
                {"instrumentId": "inst-san-es", "symbol": "SAN", "timestamp": "2026-01-02T17:30:00+01:00"},
            ],
            "sectorObservations": [
                {"instrumentId": "inst-bbva-es", "sector": "FINANCIALS", "asOf": "2026-01-02"},
                {"instrumentId": "inst-bbva-mx", "sector": "FINANCIALS", "asOf": "2026-01-02"},
                {"instrumentId": "inst-san-es", "sector": "FINANCIALS", "asOf": "2026-01-02"},
            ],
            # trialId -> hypothesisId es la relación real (FK a hypotheses.id); no
            # existe relación durable trials -> proposals.
            "trials": [
                {"trialId": "trial-1", "instrumentId": "inst-bbva-es", "hypothesisId": "hyp-1"},
            ],
            "proposals": [
                {"proposalId": "prop-1", "instrumentId": "inst-san-es", "decisionId": "dec-estudio-1"},
            ],
            "versions": [
                {"versionId": "ver-1", "instrumentId": "inst-san-es", "candidateId": "cand-1"},
            ],
            "candidates": [
                {"candidateId": "cand-1", "instrumentId": "inst-san-es"},
            ],
            "journal": [
                {"decisionId": "dec-1", "instrumentId": "inst-bbva-es", "action": "HOLD"},
                {"decisionId": "dec-2", "instrumentId": "inst-bbva-mx", "action": "HOLD"},
            ],
            "reservations": [
                {"reservationId": "res-1", "instrumentId": "inst-bbva-es", "exitOrderId": "exit-1"},
            ],
            "pendingOrders": [
                {"pendingOrderId": "pend-1", "instrumentId": "inst-bbva-es"},
            ],
            "fills": [
                {
                    "fillId": "fill-1",
                    "instrumentId": "inst-bbva-es",
                    "cycleId": "cycle-1",
                },
            ],
            "exits": [
                {
                    "exitId": "exit-1",
                    "instrumentId": "inst-bbva-es",
                    "reservationId": "res-1",
                },
            ],
            "transactions": [
                {"transactionId": "txn-1", "instrumentId": "inst-bbva-es"},
                {"transactionId": "txn-2", "instrumentId": "inst-bbva-mx"},
            ],
            "bindings": [
                {"bindingId": "bind-1", "instrumentId": "inst-bbva-es", "evidenceId": "ev-1"},
            ],
            "evidences": [
                {"evidenceId": "ev-1", "instrumentId": "inst-bbva-es", "trialId": "trial-1"},
            ],
            "layerStatus": {layer: "measured" for layer in identity_layers},
        },
    )

    # OHLCV limpio: >= 20 sesiones válidas para liquidez y calendario.
    bars_by_instrument: dict[str, list[dict]] = {}
    for idx, inst in enumerate(instruments):
        base = 10.0 + idx * 5.0
        rows = []
        for n, day in enumerate(calendar_sessions):
            drift = 1.0 + 0.002 * n + rng.uniform(-0.004, 0.004)
            close = round(base * drift, 4)
            open_ = round(close * (1 + rng.uniform(-0.003, 0.003)), 4)
            high = round(max(open_, close) * (1 + rng.uniform(0.001, 0.006)), 4)
            low = round(min(open_, close) * (1 - rng.uniform(0.001, 0.006)), 4)
            volume = int(1_000_000 + n * 10_000 + idx * 50_000)
            rows.append(
                {
                    "instrumentId": inst["instrumentId"],
                    "timeframe": "1d",
                    "timestamp": f"{day.isoformat()}T17:30:00+01:00",
                    "open": open_,
                    "high": high,
                    "low": low,
                    "close": close,
                    "volume": volume,
                    "currency": inst["currency"],
                }
            )
        bars_by_instrument[inst["instrumentId"]] = rows
    write(
        "ohlcv_clean.json",
        {
            "bars": bars_by_instrument,
            "asOf": "2026-02-20T23:59:59+01:00",
            "sessions": [day.isoformat() for day in calendar_sessions],
        },
    )

    write(
        "quality_cases.json",
        {
            "cases": [
                {"id": "zero_available", "rawValue": 0, "availability": "available", "freshness": "fresh"},
                {"id": "null_value", "rawValue": None, "availability": "null", "freshness": "not_measured"},
                {"id": "empty_value", "rawValue": "", "availability": "empty", "freshness": "not_measured"},
                {"id": "unknown_value", "rawValue": None, "availability": "unknown", "freshness": "unknown"},
                {"id": "not_evaluated", "rawValue": None, "availability": "not_evaluated", "freshness": "not_measured"},
                {"id": "unavailable", "rawValue": None, "availability": "unavailable", "freshness": "unknown"},
                {"id": "stale_available", "rawValue": 12.5, "availability": "available", "freshness": "stale"},
                {"id": "fresh_available", "rawValue": 12.5, "availability": "available", "freshness": "fresh"},
            ]
        },
    )

    write(
        "liquidity_cases.json",
        {
            "advWindow": 20,
            "minSessions": 20,
            "cutoff": "2026-02-20T23:59:59+01:00",
            "cases": [
                {"id": "nineteen_sessions", "sessions": 19, "currency": "EUR", "expectedAllowed": False},
                {"id": "twenty_sessions", "sessions": 20, "currency": "EUR", "expectedAllowed": True},
                {"id": "mixed_currency", "sessions": 20, "currency": "EUR+MXN", "expectedAllowed": False},
                {"id": "unknown_currency", "sessions": 20, "currency": None, "expectedAllowed": False},
                {"id": "catalog_high_adv_no_pit", "sessions": 0, "currency": "EUR", "expectedAllowed": False},
            ],
        },
    )

    write(
        "indicators_cases.json",
        {
            "series": [
                {
                    "timestamp": f"{day.isoformat()}T17:30:00+01:00",
                    "close": round(100 + n * 0.5 + rng.uniform(-1.0, 1.0), 4),
                    "volume": 1000 + n,
                }
                for n, day in enumerate(calendar_sessions[:40])
            ],
            "warmup": {"sma": 5, "ema": 5, "rsi": 14, "macd": [12, 26, 9]},
        },
    )

    write(
        "manifest.json",
        {
            "description": "Paquete sintético Ola 1 AUTO (identidad, OHLCV, calidad, liquidez, calendario, indicadores)",
            "files": {
                "calendar": "calendar.json",
                "instruments": "instruments.json",
                "identityChain": "identity_chain.json",
                "ohlcvClean": "ohlcv_clean.json",
                "qualityCases": "quality_cases.json",
                "liquidityCases": "liquidity_cases.json",
                "indicatorCases": "indicators_cases.json",
            },
        },
    )


if __name__ == "__main__":
    main()

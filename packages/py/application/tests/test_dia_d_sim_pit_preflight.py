"""Compuerta preflight PIT Sim Walk — cobertura de sector, ADV y divisa."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from bolsa_application.dia_d_sim_pit_preflight import (
    PitPreflightInstrument,
    build_pit_preflight_report,
)

_T0 = "2026-01-20"


def _bars(count: int = 20, *, end: date = date(2026, 1, 20)) -> list[dict[str, Any]]:
    start = end - timedelta(days=count - 1)
    rows: list[dict[str, Any]] = []
    for index in range(count):
        day = (start + timedelta(days=index)).isoformat()
        rows.append(
            {
                "timestamp": f"{day}T00:00:00Z",
                "open": 10.0,
                "high": 10.0,
                "low": 10.0,
                "close": 10.0,
                "volume": 100.0,
            }
        )
    return rows


def _observation(**overrides: Any) -> dict[str, Any]:
    obs: dict[str, Any] = {
        "sector": "consumer cyclical",
        "asOf": "2025-12-31",
        "source": "external_sector_history",
        "sourceReference": "export:2025:OR:row=17",
        "sourceVersion": "2025.1",
        "retrievedAt": "2026-01-02T10:00:00+00:00",
    }
    obs.update(overrides)
    return obs


def _instrument(
    *,
    key: str = "OR",
    instrument_id: str = "02f4563312794f9a813d60f1a",
    currency: str | None = "EUR",
) -> PitPreflightInstrument:
    return PitPreflightInstrument(
        key=key,
        instrument_id=instrument_id,
        symbol="OR",
        currency=currency,
    )


def test_full_universe_passes_with_provenance_adv_and_currency() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": _bars()},
    )
    assert report["ok"] is True
    assert report["gaps"] == []
    row = report["instruments"][0]
    assert row["gaps"] == []
    assert row["instrumentId"] == "02f4563312794f9a813d60f1a"
    assert row["sector"] == "consumer cyclical"
    assert row["sectorAsOf"] == "2025-12-31"
    assert row["sectorSource"] == "external_sector_history"
    assert row["sectorReference"] == "export:2025:OR:row=17"
    assert row["barsAvailable"] == 20
    assert row["validSessions"] == 20
    assert row["liquiditySessions"] == 20
    assert row["liquidityNotional"] == 1_000.0
    assert row["liquidityCurrency"] == "EUR"
    assert row["currency"] == "EUR"


def test_missing_sector_fails() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={},
        bars_by_symbol={"OR": _bars()},
    )
    assert report["ok"] is False
    assert "sector_missing" in report["instruments"][0]["gaps"]


def test_nineteen_sessions_fails_liquidity_gate() -> None:
    bars = _bars(19, end=date(2026, 1, 19))
    bars.append(
        {
            "timestamp": "2026-01-21T00:00:00Z",
            "open": 10.0,
            "high": 10.0,
            "low": 10.0,
            "close": 10.0,
            "volume": 100.0,
        }
    )
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": bars},
    )
    assert report["ok"] is False
    row = report["instruments"][0]
    assert row["validSessions"] == 19
    assert "liquidity_missing" in row["gaps"]


def test_unknown_currency_fails() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument(currency=None)],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": _bars()},
    )
    assert report["ok"] is False
    row = report["instruments"][0]
    assert "currency_unknown" in row["gaps"]
    assert row["liquidityCurrency"] is None


def test_mixed_currency_universe_fails() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[
            _instrument(key="OR", currency="EUR"),
            _instrument(
                key="SAN.MC",
                instrument_id="03a4573312794f9a813d60f1b",
                currency="USD",
            ),
        ],
        observations={
            "02f4563312794f9a813d60f1a": _observation(),
            "03a4573312794f9a813d60f1b": _observation(),
        },
        bars_by_symbol={"OR": _bars(), "SAN.MC": _bars()},
    )
    assert report["ok"] is False
    assert report["gaps"] == ["currency_mixed:EUR,USD"]
    assert all("currency_mixed" in row["gaps"] for row in report["instruments"])


def test_observation_after_t0_and_missing_provenance_fail() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={
            "02f4563312794f9a813d60f1a": _observation(
                asOf="2026-01-21",
                sourceReference="",
            )
        },
        bars_by_symbol={"OR": _bars()},
    )
    assert report["ok"] is False
    gaps = report["instruments"][0]["gaps"]
    assert "sector_after_t0" in gaps
    assert "sector_provenance_missing" in gaps

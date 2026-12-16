from __future__ import annotations

import pytest
from bolsa_market.market_calendar import (
    CalendarCoverageError,
    MarketCalendarManifest,
)

from bolsa_application.dia_d_sim_runs import artifact_to_result_dict
from bolsa_application.dia_d_sim_walk import make_sim_run_inputs, run_mode_a, trading_calendar


def _manifest(*, holidays: tuple[str, ...] = ("2026-06-02",)) -> MarketCalendarManifest:
    return MarketCalendarManifest(
        venue="BME",
        timezone_name="Europe/Madrid",
        coverage_start="2026-05-01",
        coverage_end="2026-06-30",
        holidays=holidays,
        version="synthetic-replay-2026.1",
        source="synthetic-fixture",
        source_version="auto-wave1-fixtures-v1",
        provenance={"origin": "generated"},
        fixture_class="SYNTHETIC_TECHNICAL",
    )


def _bars() -> dict[str, list[dict]]:
    return {
        "SIM": [
            {"timestamp": "2026-06-01T00:00:00Z", "open": 99.0, "close": 100.0, "volume": 1000.0},
            {"timestamp": "2026-06-02T00:00:00Z", "open": 100.0, "close": 101.0, "volume": 1000.0},
            {"timestamp": "2026-06-03T00:00:00Z", "open": 101.0, "close": 102.0, "volume": 1000.0},
        ]
    }


class _Provider:
    def signals_for_day(self, day, *, bars_by_symbol, universe, next_day):
        return []


def _inputs():
    return make_sim_run_inputs(
        policy={"enabled": True, "buyNotionalMin": 10, "buyNotionalMax": 100_000},
        mode="A",
        t0="2026-06-01",
        t1="2026-06-03",
        universe=("SIM",),
        code_version="calendar-test",
        slippage_bps=0.0,
    )


def test_trading_calendar_uses_manifest_and_excludes_holiday() -> None:
    days = trading_calendar(
        _bars(),
        t0="2026-06-01",
        t1="2026-06-03",
        universe=("SIM",),
        max_trading_days=10,
        calendar_manifest=_manifest(),
    )
    assert days == ("2026-06-01", "2026-06-03")


def test_trading_calendar_without_manifest_keeps_legacy_union() -> None:
    days = trading_calendar(
        _bars(),
        t0="2026-06-01",
        t1="2026-06-03",
        universe=("SIM",),
        max_trading_days=10,
    )
    assert days == ("2026-06-01", "2026-06-02", "2026-06-03")


def test_replay_same_manifest_hash_and_changed_manifest_changes_hash() -> None:
    first = run_mode_a(
        _inputs(),
        bars_by_symbol=_bars(),
        signal_provider=_Provider(),
        calendar_manifest=_manifest(),
    )
    replay = run_mode_a(
        _inputs(),
        bars_by_symbol=_bars(),
        signal_provider=_Provider(),
        calendar_manifest=_manifest(),
    )
    changed = run_mode_a(
        _inputs(),
        bars_by_symbol=_bars(),
        signal_provider=_Provider(),
        calendar_manifest=_manifest(holidays=()),
    )
    assert first.input_hash == replay.input_hash
    assert first.input_hash != changed.input_hash
    assert len(first.daily_curve) == 2
    assert len(changed.daily_curve) == 3
    result = artifact_to_result_dict(first)
    descriptor = result["inputs"]["calendar"]
    assert descriptor["calendars"][0]["version"] == "synthetic-replay-2026.1"
    assert descriptor["calendars"][0]["digest"] == _manifest().digest
    assert descriptor["digest"].startswith("sha256:")


def test_out_of_coverage_replay_fails_closed() -> None:
    with pytest.raises(CalendarCoverageError):
        run_mode_a(
            make_sim_run_inputs(
                policy={"enabled": True},
                mode="A",
                t0="2026-06-01",
                t1="2026-07-15",
                universe=("SIM",),
                code_version="calendar-test",
            ),
            bars_by_symbol=_bars(),
            signal_provider=_Provider(),
            calendar_manifest=_manifest(),
        )

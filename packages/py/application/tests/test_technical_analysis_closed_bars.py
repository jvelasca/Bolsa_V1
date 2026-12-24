"""La ficha solo usa velas cerradas."""

from datetime import UTC, datetime

from bolsa_application.technical_analysis_service import _closed_bars
from bolsa_domain.value_objects.timeframe import TimeFrame


class _Bar:
    def __init__(self, timestamp: str) -> None:
        self.timestamp = timestamp


def test_closed_bars_keeps_history_when_last_bar_is_old() -> None:
    bars = [_Bar("2020-01-02T00:00:00Z"), _Bar("2020-01-03T00:00:00Z")]
    assert _closed_bars(bars, TimeFrame.D1) == bars


def test_closed_bars_drops_today_daily_bar() -> None:
    today = datetime.now(UTC).date().isoformat()
    bars = [_Bar("2020-01-03T00:00:00Z"), _Bar(f"{today}T00:00:00Z")]
    kept = _closed_bars(bars, TimeFrame.D1)
    assert [bar.timestamp for bar in kept] == ["2020-01-03T00:00:00Z"]

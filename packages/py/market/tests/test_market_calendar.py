from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from bolsa_market.market_calendar import (
    CalendarError,
    expected_last_daily_bar,
    resolve_exchange_timezone,
    resolve_session_state,
)


def test_resolve_exchange_timezone_bme() -> None:
    tz = resolve_exchange_timezone("BME", "ES")
    assert str(tz) == "Europe/Madrid"


def test_expected_last_daily_bar_weekend() -> None:
    saturday = datetime(2026, 6, 27, 12, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    expected = expected_last_daily_bar(
        exchange="BME", country="ES", as_of=saturday, allow_legacy=True
    )
    assert expected.isoformat() == "2026-06-26"


def test_expected_last_daily_bar_before_close() -> None:
    morning = datetime(2026, 6, 24, 10, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    expected = expected_last_daily_bar(
        exchange="BME", country="ES", as_of=morning, allow_legacy=True
    )
    assert expected.isoformat() == "2026-06-23"


def test_expected_last_daily_bar_after_close() -> None:
    evening = datetime(2026, 6, 24, 18, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    expected = expected_last_daily_bar(
        exchange="BME", country="ES", as_of=evening, allow_legacy=True
    )
    assert expected.isoformat() == "2026-06-24"


def test_resolve_session_state_pre_open_post() -> None:
    pre = datetime(2026, 6, 24, 8, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    open_ = datetime(2026, 6, 24, 10, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    post = datetime(2026, 6, 24, 18, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    assert resolve_session_state(exchange="BME", as_of=pre, allow_legacy=True) == "PRE"
    assert resolve_session_state(exchange="BME", as_of=open_, allow_legacy=True) == "OPEN"
    assert resolve_session_state(exchange="BME", as_of=post, allow_legacy=True) == "POST"


def test_calendar_without_manifest_fails_closed_in_production_mode() -> None:
    moment = datetime(2026, 6, 24, 10, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    with pytest.raises(CalendarError, match="calendar_manifest_required"):
        expected_last_daily_bar(exchange="BME", as_of=moment)
    with pytest.raises(CalendarError, match="calendar_manifest_required"):
        resolve_session_state(exchange="BME", as_of=moment)

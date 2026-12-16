from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pytest

from bolsa_market.market_calendar import manifest_from_dict
from bolsa_market.ohlcv_integrity import (
    OhlcvInterpolationError,
    reject_interpolation,
    validate_ohlcv_bars,
)

FIXTURES = Path(__file__).resolve().parents[4] / "tests" / "fixtures" / "auto-wave1"


def _manifest():
    raw = json.loads((FIXTURES / "calendar.json").read_text(encoding="utf-8-sig"))
    return manifest_from_dict(raw)


def _bars() -> list[dict]:
    raw = json.loads((FIXTURES / "ohlcv_clean.json").read_text(encoding="utf-8-sig"))
    return list(raw["bars"]["inst-bbva-es"])


def test_clean_fixture_passes_with_calendar() -> None:
    report = validate_ohlcv_bars(
        _bars(),
        instrument_id="inst-bbva-es",
        as_of="2026-02-20T23:59:59+01:00",
        calendar_manifest=_manifest(),
    )
    assert report.ok is True
    assert report.issues == ()
    assert report.rows_accepted == len(_bars())
    assert report.rows_rejected == 0
    assert "2026-01-19" not in report.accepted_sessions
    assert "2026-01-30" in report.accepted_sessions


def test_duplicate_exact_bar_rejected() -> None:
    bars = _bars()
    bars.append(dict(bars[-1]))
    report = validate_ohlcv_bars(bars, instrument_id="inst-bbva-es", as_of="2026-02-20T23:59:59+01:00")
    assert report.ok is False
    codes = [issue.code for issue in report.issues]
    assert "duplicate_bar" in codes
    duplicate = next(issue for issue in report.issues if issue.code == "duplicate_bar")
    assert duplicate.row_index == len(bars) - 1
    assert duplicate.session is not None


def test_duplicate_session_with_different_time_rejected() -> None:
    bars = _bars()
    clone = dict(bars[0])
    clone["timestamp"] = "2026-01-02T10:00:00+01:00"
    clone["close"] = round(float(clone["close"]) + 0.01, 4)
    clone["high"] = round(max(clone["open"], clone["close"], clone["high"]) + 0.01, 4)
    bars.append(clone)
    report = validate_ohlcv_bars(bars, instrument_id="inst-bbva-es", as_of="2026-02-20T23:59:59+01:00")
    assert "duplicate_session" in [issue.code for issue in report.issues]


def test_future_bar_rejected() -> None:
    bars = _bars()
    future = dict(bars[-1])
    future["timestamp"] = "2026-03-02T17:30:00+01:00"
    bars.append(future)
    report = validate_ohlcv_bars(bars, instrument_id="inst-bbva-es", as_of="2026-02-20T23:59:59+01:00")
    issue = next(issue for issue in report.issues if issue.code == "future_bar")
    assert issue.row_index == len(bars) - 1


@pytest.mark.parametrize(
    ("field", "value", "expected_code"),
    [
        ("open", float("nan"), "open_non_finite"),
        ("high", float("inf"), "high_non_finite"),
        ("close", -1.0, "price_non_positive"),
        ("volume", -5, "volume_negative"),
        ("open", "not-a-number", "open_not_numeric"),
    ],
)
def test_corrupt_values_rejected(field: str, value: object, expected_code: str) -> None:
    bars = _bars()
    bars[3][field] = value
    report = validate_ohlcv_bars(bars, instrument_id="inst-bbva-es", as_of="2026-02-20T23:59:59+01:00")
    assert report.ok is False
    assert expected_code in [issue.code for issue in report.issues]
    assert any(issue.row_index == 3 for issue in report.issues)


def test_incoherent_ohlc_geometry_rejected() -> None:
    bars = _bars()
    bars[1]["high"] = float(bars[1]["low"]) - 0.5
    report = validate_ohlcv_bars(bars, instrument_id="inst-bbva-es", as_of="2026-02-20T23:59:59+01:00")
    assert "ohlc_incoherent" in [issue.code for issue in report.issues]


def test_timestamp_without_timezone_rejected() -> None:
    bars = _bars()
    bars[2]["timestamp"] = "2026-01-06T17:30:00"
    report = validate_ohlcv_bars(bars, instrument_id="inst-bbva-es", as_of="2026-02-20T23:59:59+01:00")
    assert "timestamp_timezone_missing" in [issue.code for issue in report.issues]


def test_missing_valid_session_reported_but_holiday_allowed() -> None:
    bars = _bars()
    removed = next(bar for bar in bars if str(bar["timestamp"]).startswith("2026-01-15"))
    bars.remove(removed)
    report = validate_ohlcv_bars(
        bars,
        instrument_id="inst-bbva-es",
        as_of="2026-02-20T23:59:59+01:00",
        calendar_manifest=_manifest(),
    )
    assert report.ok is False
    missing = [issue for issue in report.issues if issue.code == "missing_session"]
    assert [issue.session for issue in missing] == ["2026-01-15"]


def test_calendar_holiday_gap_is_not_reported_missing() -> None:
    report = validate_ohlcv_bars(
        _bars(),
        instrument_id="inst-bbva-es",
        as_of="2026-02-20T23:59:59+01:00",
        calendar_manifest=_manifest(),
    )
    assert "2026-01-19" not in {issue.session for issue in report.issues}


def test_interpolated_flag_rejected() -> None:
    bars = _bars()
    bars[4]["interpolated"] = True
    report = validate_ohlcv_bars(bars, instrument_id="inst-bbva-es", as_of="2026-02-20T23:59:59+01:00")
    assert "interpolated_bar_forbidden" in [issue.code for issue in report.issues]


def test_reject_interpolation_guard_fails_closed() -> None:
    with pytest.raises(OhlcvInterpolationError, match="ohlcv_interpolation_forbidden"):
        reject_interpolation(["2026-01-02", "2026-01-03"], ["2026-01-02"])
    # Sin huecos no lanza.
    reject_interpolation(["2026-01-02"], ["2026-01-02"])


def test_out_of_coverage_calendar_fails_closed() -> None:
    from bolsa_market.market_calendar import CalendarCoverageError

    bars = _bars()
    future = dict(bars[-1])
    future["timestamp"] = "2026-04-01T17:30:00+02:00"
    bars.append(future)
    with pytest.raises(CalendarCoverageError):
        # Aunque as_of sea amplio, la sesión fuera de cobertura revienta cerrado.
        validate_ohlcv_bars(
            bars,
            instrument_id="inst-bbva-es",
            as_of="2026-04-02T00:00:00+02:00",
            calendar_manifest=_manifest(),
        )


def test_naive_as_of_datetime_rejected() -> None:
    report = validate_ohlcv_bars(
        _bars(),
        instrument_id="inst-bbva-es",
        as_of=datetime(2026, 2, 20, 23, 59, 59),
    )
    assert "as_of_timezone_missing" in [issue.code for issue in report.issues]


def test_report_serialization_is_stable() -> None:
    report = validate_ohlcv_bars(_bars(), instrument_id="inst-bbva-es", as_of=date(2026, 2, 20))
    assert report.to_dict()["schemaVersion"] == "ohlcv-integrity-v1"
    assert report.to_dict()["issueCount"] == len(report.issues)
    assert report.to_dict() == report.to_dict()

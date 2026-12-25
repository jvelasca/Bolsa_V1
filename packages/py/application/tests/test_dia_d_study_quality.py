"""Gate de calidad del viaje DÍA-D por valor."""

from __future__ import annotations

from bolsa_application.dia_d_study_quality import evaluate_value_quality


def _bar(day: str, *, adj: float | None = 10.0, close: float = 10.0) -> dict:
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 1000,
        "adj_close": adj,
    }


def _weekdays(n: int = 25) -> list[dict]:
    from datetime import date, timedelta

    out: list[dict] = []
    cursor = date(2026, 1, 2)
    while len(out) < n:
        if cursor.weekday() < 5:
            out.append(_bar(cursor.isoformat()))
        cursor += timedelta(days=1)
    return out


def test_san_like_series_passes() -> None:
    report = evaluate_value_quality(
        instrument_id="san-id",
        symbol="SAN",
        exchange="BME",
        yahoo_symbol="SAN.MC",
        country="ES",
        bars=_weekdays(),
        requested_start="2026-01-02",
    )
    assert report.passed is True
    assert report.venue == "BME"


def test_weekend_and_missing_adj_close_block() -> None:
    bars = _weekdays()
    bars.append(_bar("2026-01-03", adj=None, close=10.0))  # Saturday
    bars[0] = _bar(str(bars[0]["timestamp"])[:10], adj=None)
    report = evaluate_value_quality(
        instrument_id="acs-id",
        symbol="ACS",
        exchange="BME",
        yahoo_symbol="ACS.MC",
        country="ES",
        bars=bars,
    )
    assert report.passed is False
    assert "quality_weekend_bars" in report.reasons
    assert "quality_adj_close_missing" in report.reasons


def test_unknown_exchange_with_yahoo_suffix_declares_inferred_gap() -> None:
    report = evaluate_value_quality(
        instrument_id="ad-id",
        symbol="AD",
        exchange="UNKNOWN",
        yahoo_symbol="AD.AS",
        country="NL",
        bars=_weekdays(),
    )
    assert report.passed is True
    assert report.venue == "EURONEXT_AMSTERDAM"
    assert "quality_venue_inferred_from_suffix_or_country" in report.gaps


def test_short_history_is_declared_not_faked() -> None:
    report = evaluate_value_quality(
        instrument_id="san-id",
        symbol="SAN",
        exchange="BME",
        yahoo_symbol="SAN.MC",
        country="ES",
        bars=_weekdays(),
        requested_start="2020-01-01",
    )
    assert report.passed is True
    assert "quality_history_short" in report.gaps

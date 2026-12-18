"""Tests de normalización de venues y catálogo real A-07 provisionado."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from bolsa_market.market_calendar import (
    CalendarCoverageError,
    CalendarError,
    MarketCalendarCatalog,
    canonical_calendar_venue,
    expected_last_daily_bar,
    load_calendar_manifest_catalog,
)

CALENDARS_DIR = Path(__file__).resolve().parents[4] / "config" / "market-calendars"
EXPECTED_VENUES = {
    "BME",
    "XETRA",
    "EURONEXT_PARIS",
    "BORSA_ITALIANA",
    "EURONEXT_AMSTERDAM",
    "EURONEXT_BRUSSELS",
    "NASDAQ_HELSINKI",
    "US",
}


@pytest.mark.parametrize(
    ("exchange", "symbol", "country", "expected"),
    [
        ("BME", "SAN.MC", "ES", "BME"),
        ("BMAD", "CHAOS_ES", "ES", "BME"),
        ("MC", "SAN.MC", "ES", "BME"),
        ("XETRA", "SAP.DE", "DE", "XETRA"),
        ("UNKNOWN", "SAN.PA", "FR", "EURONEXT_PARIS"),
        ("UNKNOWN", "ENI.MI", "IT", "BORSA_ITALIANA"),
        ("UNKNOWN", "ASML.AS", "NL", "EURONEXT_AMSTERDAM"),
        ("UNKNOWN", "UCB.BR", "BE", "EURONEXT_BRUSSELS"),
        ("UNKNOWN", "NOKIA.HE", "FI", "NASDAQ_HELSINKI"),
        ("NYQ", "BBVA", "US", "US"),
        ("UNKNOWN", "AAPL", "US", "US"),
        ("US", "MSFT", "US", "US"),
    ],
)
def test_canonical_calendar_venue_aliases_and_suffixes(
    exchange: str,
    symbol: str,
    country: str,
    expected: str,
) -> None:
    assert (
        canonical_calendar_venue(
            exchange, yahoo_symbol=symbol, symbol=symbol, country=country
        )
        == expected
    )


def test_canonical_calendar_venue_fails_closed_on_ambiguity_or_unknown() -> None:
    with pytest.raises(CalendarError, match="calendar_venue_ambiguous"):
        canonical_calendar_venue(
            "BME", yahoo_symbol="SAN.PA", symbol="SAN.PA", country="ES"
        )
    with pytest.raises(CalendarError, match="calendar_venue_unresolved"):
        canonical_calendar_venue("UNKNOWN", symbol="SIN_SUFIJO", country="ES")
    with pytest.raises(CalendarError, match="calendar_venue_unresolved"):
        canonical_calendar_venue("NOPE", symbol="ABC", country="ES")


def test_provisioned_catalog_loads_without_fixtures_and_valid_digests() -> None:
    manifests = load_calendar_manifest_catalog(CALENDARS_DIR)
    assert set(manifests) == EXPECTED_VENUES
    catalog = MarketCalendarCatalog.from_path(CALENDARS_DIR)
    assert set(catalog.venues) == EXPECTED_VENUES
    for venue, manifest in manifests.items():
        assert manifest.venue == venue
        assert manifest.fixture_class is None
        assert manifest.source
        assert manifest.source_version
        assert manifest.provenance
        assert manifest.digest.startswith("sha256:")
        assert len(manifest.digest) == len("sha256:") + 64
        expected_digest = "sha256:" + hashlib.sha256(
            json.dumps(
                manifest.canonical_payload(),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        assert manifest.digest == expected_digest
        assert manifest.coverage == (date(2024, 1, 1), date(2027, 12, 31))
        assert manifest.regular_open_time < manifest.regular_close_time
        assert manifest.regular_close_time <= manifest.regular_post_close_time


def test_provisioned_bme_holidays_partial_closes_and_sessions() -> None:
    catalog = MarketCalendarCatalog.from_path(CALENDARS_DIR)
    bme = catalog.require("BME")
    assert "2026-04-03" in bme.holidays  # Viernes Santo 2026
    assert bme.is_trading_day(date(2026, 4, 3)) is False
    assert bme.is_trading_day(date(2026, 4, 2)) is True
    partial = bme.partial_close_for(date(2026, 12, 24))
    assert partial is not None
    assert partial.close_time == "14:00"
    assert bme.session_bounds(date(2026, 12, 24))[1] == datetime.strptime(
        "14:00", "%H:%M"
    ).time()
    assert bme.session_bounds(date(2026, 12, 23))[1] == datetime.strptime(
        "17:30", "%H:%M"
    ).time()
    after_partial_close = datetime(2026, 12, 24, 14, 30, tzinfo=ZoneInfo("Europe/Madrid"))
    assert expected_last_daily_bar(
        exchange="BME", as_of=after_partial_close, manifest=bme
    ) == date(2026, 12, 24)


def test_provisioned_catalog_covers_each_venue_schedule() -> None:
    catalog = MarketCalendarCatalog.from_path(CALENDARS_DIR)
    # Alias/sufijos resuelven al manifiesto canónico vía catálogo.
    assert catalog.require("BMAD").venue == "BME"
    paris = catalog.require("EURONEXT_PARIS")
    assert paris.timezone_name == "Europe/Paris"
    assert "2026-04-03" in paris.holidays
    us = catalog.require("NYQ")
    assert us.venue == "US"
    assert us.timezone_name == "America/New_York"
    assert us.regular_open_time == "09:30"
    assert us.regular_close_time == "16:00"
    partial_us = us.partial_close_for(date(2026, 11, 27))
    assert partial_us is not None and partial_us.close_time == "13:00"
    helsinki = catalog.require("NASDAQ_HELSINKI")
    assert helsinki.timezone_name == "Europe/Helsinki"
    assert helsinki.regular_open_time == "10:00"
    assert helsinki.regular_close_time == "18:30"


def test_provisioned_catalog_fails_closed_out_of_coverage() -> None:
    catalog = MarketCalendarCatalog.from_path(CALENDARS_DIR)
    bme = catalog.require("BME")
    with pytest.raises(CalendarCoverageError, match="calendar_date_out_of_coverage"):
        bme.is_trading_day(date(2023, 12, 29))
    with pytest.raises(CalendarCoverageError, match="calendar_date_out_of_coverage"):
        expected_last_daily_bar(
            exchange="BME",
            as_of=datetime(2028, 1, 4, 18, 0, tzinfo=ZoneInfo("Europe/Madrid")),
            manifest=bme,
        )

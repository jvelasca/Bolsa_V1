"""Catálogo runtime A-07: resolución por venue canónico y aliases."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from bolsa_infrastructure.config import get_settings
from bolsa_infrastructure.market_calendar_catalog import (
    get_market_calendar_catalog,
    resolve_runtime_calendar_manifest,
)
from bolsa_market.market_calendar import CalendarCoverageError


@pytest.fixture(autouse=True)
def _clean_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.delenv("MARKET_CALENDAR_MANIFESTS_DIR", raising=False)
    monkeypatch.delenv("MARKET_CALENDAR_ALLOW_LEGACY", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_runtime_catalog_loads_real_manifests_from_default_path() -> None:
    catalog = get_market_calendar_catalog()
    assert set(catalog.venues) == {
        "BME",
        "XETRA",
        "EURONEXT_PARIS",
        "BORSA_ITALIANA",
        "EURONEXT_AMSTERDAM",
        "EURONEXT_BRUSSELS",
        "NASDAQ_HELSINKI",
        "US",
    }
    assert catalog.require("BME").fixture_class is None


def test_runtime_resolver_accepts_aliases() -> None:
    assert resolve_runtime_calendar_manifest("BME").venue == "BME"
    assert resolve_runtime_calendar_manifest("BMAD").venue == "BME"
    assert resolve_runtime_calendar_manifest("XETRA").venue == "XETRA"
    assert resolve_runtime_calendar_manifest("NYQ").venue == "US"


def test_runtime_resolver_fails_closed_on_unknown_venue() -> None:
    with pytest.raises(CalendarCoverageError, match="calendar_venue_not_covered"):
        resolve_runtime_calendar_manifest("UNKNOWN_VENUE")

"""Medición de la ficha: calendario por venue/timeframe y cierre sin look-ahead."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from bolsa_analytics.indicators.compute import OhlcvBar
from bolsa_market.market_calendar import CalendarError, MarketCalendarCatalog

from bolsa_application.technical_analysis_service import TechnicalAnalysisService

_MANIFESTS = MarketCalendarCatalog.from_path(
    Path(__file__).resolve().parents[4] / "config" / "market-calendars"
)


class _Analyses:
    def __init__(self) -> None:
        self.feed: dict[str, SimpleNamespace] = {}

    async def update_follow_up(self, row, *, status, outcome, news):
        row.status = status
        row.outcome = outcome
        row.news = news
        return row

    async def get_feed(self, card_id: str):
        return self.feed.get(card_id)

    async def upsert_feed(self, **kwargs):
        existing = self.feed.get(kwargs["card_id"])
        if existing is not None and existing.snapshot == kwargs["snapshot"]:
            return existing, False
        row = SimpleNamespace(snapshot=kwargs["snapshot"], card_id=kwargs["card_id"])
        self.feed[kwargs["card_id"]] = row
        return row, True

    async def list_feed(self, instrument_id: str, timeframe: str):
        return list(self.feed.values())


class _Ohlcv:
    def __init__(self, bars: list[OhlcvBar]) -> None:
        self.bars = bars

    async def get_bars(self, instrument_id: str, timeframe, limit: int = 400):
        return self.bars[-limit:]


class _Instruments:
    def __init__(self, exchange: str = "BME") -> None:
        self.exchange = exchange

    async def get_by_id(self, instrument_id: str):
        return SimpleNamespace(
            id=instrument_id,
            symbol="BBVA",
            yahoo_symbol="BBVA.MC",
            exchange=self.exchange,
            country="ES",
        )


def _card(timeframe: str, as_of: date) -> SimpleNamespace:
    return SimpleNamespace(
        id=f"card-{timeframe}",
        instrument_id="bbva",
        timeframe=timeframe,
        as_of_bar_date=as_of,
        engine_version="analysis_engine_v2",
        publication={
            "status": "in_progress",
            "direction": "bullish",
            "engineVersion": "analysis_engine_v2",
            "indicatorPack": "analysis_pack_v2",
            "barsFingerprint": "abc",
            "referenceClose": 10.0,
            "invalidation": {"price": 9.0},
            "target1": {"price": 12.0},
            "windowBars": 20,
            "thresholds": {"bullishMinPct": 60.0, "bearishMaxPct": 40.0},
            "maVotes": [],
            "indicatorVotes": [],
        },
        status="in_progress",
        outcome=None,
        news=None,
        created_at=datetime(2024, 1, 1, tzinfo=UTC),
    )


def _flat_bars(days: list[date]) -> list[OhlcvBar]:
    return [
        OhlcvBar(f"{day.isoformat()}T00:00:00Z", 10, 10.2, 9.8, 10.0, 1)
        for day in days
    ]


@pytest.mark.asyncio
async def test_daily_manifest_skips_holiday_and_closes_with_resolved_bar_date() -> None:
    manifest = _MANIFESTS.require("BME")
    as_of = date(2024, 3, 27)
    sessions = manifest.trading_days(as_of + timedelta(days=1), date(2024, 6, 30))[:20]
    # La ventana cruza Viernes Santo y Lunes de Pascua: no son huecos.
    assert date(2024, 3, 29) not in sessions
    assert date(2024, 4, 1) not in sessions
    bars = _flat_bars(sessions)
    analyses = _Analyses()
    card = _card("1d", as_of)
    service = TechnicalAnalysisService(
        analyses,
        _Ohlcv(bars),
        _Instruments("BME"),
        calendar_manifest_resolver=lambda venue: manifest,
    )

    closed = await service._follow_card(card, bars, [])

    assert closed is True
    assert card.status == "threshold_held"
    assert card.outcome["calendarVenue"] == "BME"
    assert card.outcome["calendarSource"] == "manifest"
    assert card.outcome["calendarGap"] == []
    await service._feed_card(card, bars)
    snapshot = analyses.feed[card.id].snapshot
    assert snapshot["status"] == "threshold_held"
    assert snapshot["resolvedBarDate"] == sessions[-1].isoformat()


@pytest.mark.asyncio
async def test_weekly_manifest_closes_window_with_resolved_bar_date() -> None:
    manifest = _MANIFESTS.require("BME")
    as_of = date(2024, 1, 5)
    weekly_days = [as_of + timedelta(days=7 * i) for i in range(1, 21)]
    bars = _flat_bars(weekly_days)
    analyses = _Analyses()
    card = _card("1wk", as_of)
    service = TechnicalAnalysisService(
        analyses,
        _Ohlcv(bars),
        _Instruments("BME"),
        calendar_manifest_resolver=lambda venue: manifest,
    )

    closed = await service._follow_card(card, bars, [], timeframe=None)

    assert closed is True
    assert card.status == "threshold_held"
    assert card.outcome["calendarSource"] == "manifest"
    assert card.outcome["calendarGap"] == []
    await service._feed_card(card, bars)
    snapshot = analyses.feed[card.id].snapshot
    assert snapshot["resolvedBarDate"] == weekly_days[-1].isoformat()


@pytest.mark.asyncio
async def test_weekly_missing_whole_week_stays_open_with_session_gap() -> None:
    manifest = _MANIFESTS.require("BME")
    as_of = date(2024, 1, 5)
    skipped = date(2024, 3, 15)
    all_weekly = [as_of + timedelta(days=7 * i) for i in range(1, 22)]
    weekly_days = [day for day in all_weekly if day != skipped]
    assert len(weekly_days) == 20
    bars = _flat_bars(weekly_days)
    card = _card("1wk", as_of)
    service = TechnicalAnalysisService(
        _Analyses(),
        _Ohlcv(bars),
        _Instruments("BME"),
        calendar_manifest_resolver=lambda venue: manifest,
    )

    closed = await service._follow_card(card, bars, [], timeframe=None)

    assert closed is False
    assert card.status == "in_progress"
    assert card.outcome["ambiguity"] == "session_gap"
    assert "2024-W11" in card.outcome["calendarGap"]


@pytest.mark.asyncio
async def test_venue_without_manifest_records_declared_weekday_fallback() -> None:
    as_of = date(2024, 3, 27)
    sessions = [
        day
        for day in (as_of + timedelta(days=i) for i in range(1, 40))
        if day.weekday() < 5
    ][:20]
    bars = _flat_bars(sessions)
    card = _card("1d", as_of)

    def _missing(venue: str):
        raise CalendarError(f"calendar_venue_not_covered:{venue}")

    service = TechnicalAnalysisService(
        _Analyses(),
        _Ohlcv(bars),
        _Instruments("BME"),
        calendar_manifest_resolver=_missing,
    )

    await service._follow_card(card, bars, [])

    assert card.status == "threshold_held"
    assert card.outcome["calendarVenue"] == "BME"
    assert card.outcome["calendarSource"] == "weekday_fallback"
    assert "calendar_venue_not_covered" in card.outcome["calendarFallbackReason"]

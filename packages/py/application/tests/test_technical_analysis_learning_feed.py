"""Alimentación ADR-059.1 en el servicio: régimen as-of, sin look-ahead."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest
from bolsa_analytics.indicators.compute import OhlcvBar

from bolsa_application.discovery_market_regime import classify_market_regime
from bolsa_application.technical_analysis_service import TechnicalAnalysisService


class _Analyses:
    def __init__(self) -> None:
        self.feed: dict[str, SimpleNamespace] = {}
        self.cards: list[SimpleNamespace] = []

    async def get_feed(self, card_id: str):
        return self.feed.get(card_id)

    async def upsert_feed(self, **kwargs):
        row = SimpleNamespace(snapshot=kwargs["snapshot"], card_id=kwargs["card_id"])
        self.feed[kwargs["card_id"]] = row
        return row, True

    async def list_feed(self, instrument_id: str, timeframe: str):
        return list(self.feed.values())

    async def list_for(self, instrument_id: str, timeframe: str):
        return list(self.cards)


class _Instruments:
    async def get_by_id(self, instrument_id: str):
        return SimpleNamespace(id=instrument_id, yahoo_symbol="BBVA.MC", exchange="BME")


class _Ohlcv:
    def __init__(self, bars: list[OhlcvBar]) -> None:
        self.bars = bars

    async def get_bars(self, instrument_id: str, timeframe, limit: int = 400):
        return self.bars[-limit:]


def _bars(count: int) -> list[OhlcvBar]:
    bars: list[OhlcvBar] = []
    price = 10.0
    day = date(2025, 1, 2)
    while len(bars) < count:
        if day.weekday() < 5:
            close = price + 0.05
            bars.append(
                OhlcvBar(
                    timestamp=f"{day.isoformat()}T00:00:00Z",
                    open=price,
                    high=close + 0.1,
                    low=price - 0.1,
                    close=close,
                    volume=1000,
                )
            )
            price = close
        day = day.fromordinal(day.toordinal() + 1)
    return bars


@pytest.mark.asyncio
async def test_feed_uses_only_bars_through_as_of_for_regime() -> None:
    bars = _bars(80)
    as_of = date.fromisoformat(bars[59].timestamp[:10])
    prefix = bars[:60]
    mutated = list(bars)
    last = mutated[-1]
    mutated[-1] = OhlcvBar(
        timestamp=last.timestamp,
        open=last.open,
        high=last.high * 3,
        low=last.low * 0.2,
        close=last.close * 2,
        volume=last.volume,
    )
    analyses = _Analyses()
    card = SimpleNamespace(
        id="card-1",
        instrument_id="bbva",
        timeframe="1d",
        as_of_bar_date=as_of,
        engine_version="analysis_engine_v2",
        publication={
            "status": "neutral",
            "direction": "neutral",
            "engineVersion": "analysis_engine_v2",
            "indicatorPack": "analysis_pack_v2",
            "barsFingerprint": "abc",
            "thresholds": {"bullishMinPct": 60.0, "bearishMaxPct": 40.0},
            "maVotes": [],
            "indicatorVotes": [],
            "windowBars": 20,
        },
        status="neutral",
        outcome=None,
        created_at=datetime(2025, 3, 20, tzinfo=UTC),
    )
    analyses.cards = [card]
    service = TechnicalAnalysisService(analyses, _Ohlcv(mutated), _Instruments())
    await service._feed_card(card, mutated)
    snapshot = analyses.feed["card-1"].snapshot
    assert snapshot["regime"] == classify_market_regime(prefix)
    assert snapshot["status"] == "neutral"
    assert snapshot["resolvedBarDate"] == as_of.isoformat()
    publication_before = dict(card.publication)
    await service._feed_card(card, mutated)
    assert card.publication == publication_before
    assert len(analyses.feed) == 1


@pytest.mark.asyncio
async def test_feed_transition_keeps_history_and_does_not_rewrite_publication() -> None:
    bars = _bars(80)
    as_of = date.fromisoformat(bars[59].timestamp[:10])
    analyses = _Analyses()
    card = SimpleNamespace(
        id="card-live",
        instrument_id="bbva",
        timeframe="1d",
        as_of_bar_date=as_of,
        engine_version="analysis_engine_v2",
        publication={
            "status": "in_progress",
            "direction": "bullish",
            "engineVersion": "analysis_engine_v2",
            "indicatorPack": "analysis_pack_v2",
            "barsFingerprint": "abc",
            "thresholds": {"bullishMinPct": 60.0, "bearishMaxPct": 40.0},
            "maVotes": [],
            "indicatorVotes": [],
            "windowBars": 20,
        },
        status="in_progress",
        outcome={"barsObserved": 2, "evidence": "open"},
        created_at=datetime(2025, 3, 20, tzinfo=UTC),
    )
    analyses.cards = [card]
    service = TechnicalAnalysisService(analyses, _Ohlcv(bars), _Instruments())
    await service._feed_card(card, bars)
    publication_before = dict(card.publication)
    card.status = "target_hit"
    card.outcome = {"barsObserved": 5, "evidence": "El precio tocó el objetivo 1."}
    await service._feed_card(card, bars)
    snapshot = analyses.feed["card-live"].snapshot
    assert card.publication == publication_before
    assert len(analyses.feed) == 1
    assert snapshot["status"] == "target_hit"
    assert [item["status"] for item in snapshot["statusHistory"]] == ["in_progress", "target_hit"]
    diagnosis = await service.diagnose("bbva", diagnosis_as_of=as_of)
    assert diagnosis["openWindows"]["n"] == 1
    assert diagnosis["coverage"]["target_hit"] == 0
    closed = await service.diagnose("bbva", diagnosis_as_of=date.fromisoformat(snapshot["resolvedBarDate"]))
    assert closed["coverage"]["target_hit"] == 1
    assert card.publication == publication_before

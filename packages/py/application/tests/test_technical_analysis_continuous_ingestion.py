"""ADR-059.2: alimentación continua e idempotente de todos los desenlaces."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_analytics.indicators.compute import OhlcvBar
from bolsa_application import technical_analysis_service as service_module
from bolsa_application.technical_analysis_service import TechnicalAnalysisService


class _FeedRepo:
    def __init__(self) -> None:
        self.cards: list[SimpleNamespace] = []
        self.feed: dict[str, SimpleNamespace] = {}
        self.inserted: list[dict[str, Any]] = []

    async def list_open(self, instrument_id: str, timeframe: str):
        return [
            card
            for card in self.cards
            if card.instrument_id == instrument_id
            and card.timeframe == timeframe
            and card.status == "in_progress"
        ]

    async def latest(self, instrument_id: str, timeframe: str):
        return None

    async def insert_publication(self, **kwargs: Any) -> SimpleNamespace:
        self.inserted.append(kwargs)
        row = SimpleNamespace(
            id=f"card-{len(self.cards) + 1}",
            instrument_id=kwargs["instrument_id"],
            timeframe=kwargs["timeframe"],
            as_of_bar_date=kwargs["as_of_bar_date"],
            engine_version=kwargs["engine_version"],
            publication=kwargs["publication"],
            status=kwargs["status"],
            outcome=None,
            news=kwargs["news"],
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self.cards.append(row)
        return row

    async def update_follow_up(
        self,
        row: SimpleNamespace,
        *,
        status: str,
        outcome: dict[str, Any] | None,
        news: dict[str, Any] | None,
    ) -> SimpleNamespace:
        row.status = status
        row.outcome = outcome
        row.news = news
        row.updated_at = datetime.now(UTC)
        return row

    async def list_for(self, instrument_id: str, timeframe: str):
        return [
            card
            for card in self.cards
            if card.instrument_id == instrument_id and card.timeframe == timeframe
        ]

    async def get_feed(self, card_id: str):
        return self.feed.get(card_id)

    async def upsert_feed(self, **kwargs: Any):
        previous = self.feed.get(kwargs["card_id"])
        row = SimpleNamespace(snapshot=kwargs["snapshot"], card_id=kwargs["card_id"])
        self.feed[kwargs["card_id"]] = row
        return row, previous is None or previous.snapshot != row.snapshot

    async def list_feed(self, instrument_id: str, timeframe: str):
        return list(self.feed.values())

    async def count_cards_missing_feed(self) -> int:
        return sum(1 for card in self.cards if card.id not in self.feed)

    async def list_feed_reconciliation_candidates(self, limit: int = 500):
        return [card for card in self.cards if card.id not in self.feed][:limit]

    async def list_all_feed(self):
        return list(self.feed.values())

    async def latest_open_proposal(self, instrument_id: str):
        return None

    async def active_profile(self):
        return None


class _Ohlcv:
    def __init__(self, bars: list[OhlcvBar]) -> None:
        self.bars = bars

    async def get_bars(self, instrument_id: str, timeframe: Any, limit: int = 400):
        return self.bars[-limit:]


class _Instruments:
    async def get_by_id(self, instrument_id: str):
        return SimpleNamespace(
            id=instrument_id,
            symbol="BBVA",
            yahoo_symbol="BBVA.MC",
            exchange="BME",
            country="ES",
        )


def _bars(count: int = 260) -> list[OhlcvBar]:
    start = date(2024, 1, 2)
    bars: list[OhlcvBar] = []
    price = 10.0
    for index in range(count):
        day = start + timedelta(days=index)
        if day.weekday() >= 5:
            continue
        close = price + 0.08
        bars.append(
            OhlcvBar(
                timestamp=f"{day.isoformat()}T00:00:00Z",
                open=price,
                high=close + 0.2,
                low=price - 0.1,
                close=close,
                volume=1000,
            )
        )
        price = close
        if len(bars) >= count:
            break
    return bars


@pytest.mark.asyncio
async def test_publication_materializes_feed_in_same_flow_and_notifier_runs_on_demand(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _no_news(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return {"measured": False, "items": [], "gap": "sin noticias"}

    monkeypatch.setattr(service_module, "build_news_block", _no_news)
    bars = _bars()
    repo = _FeedRepo()
    notified: list[dict[str, Any]] = []
    service = TechnicalAnalysisService(
        repo,  # type: ignore[arg-type]
        _Ohlcv(bars),  # type: ignore[arg-type]
        _Instruments(),  # type: ignore[arg-type]
        research_notifier=notified.append,
    )

    payload = await service.get_or_publish("bbva", timeframe="1d")

    card_id = payload["id"]
    assert card_id in repo.feed
    snapshot = repo.feed[card_id].snapshot
    assert snapshot["engineVersion"] == "analysis_engine_v2"
    assert snapshot["indicatorPack"] == "analysis_pack_v2"
    assert payload["learningSignal"]["missingFeedRows"] == 0
    # El aviso no se emite dentro del servicio antes del commit.
    assert notified == []
    service.notify_committed(payload)
    assert len(notified) == 1
    assert notified[0]["cardIds"] == [card_id]
    assert notified[0]["event"] == "technical_analysis_published_or_followed"


@pytest.mark.asyncio
async def test_follow_up_transition_updates_feed_history_and_diagnosis() -> None:
    bars = _bars()
    as_of = date.fromisoformat(bars[120].timestamp[:10])
    repo = _FeedRepo()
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
            "invalidation": {"price": 1.0},
            "target1": {"price": 0.1},
        },
        status="in_progress",
        outcome={"barsObserved": 1, "evidence": "open"},
        news=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    repo.cards = [card]
    service = TechnicalAnalysisService(
        repo,  # type: ignore[arg-type]
        _Ohlcv(bars),  # type: ignore[arg-type]
        _Instruments(),  # type: ignore[arg-type]
    )

    await service._try_feed_card(card, bars)
    assert repo.feed["card-live"].snapshot["status"] == "in_progress"
    card.status = "target_hit"
    card.outcome = {"barsObserved": 3, "evidence": "target hit"}
    card.updated_at = datetime.now(UTC) + timedelta(seconds=1)
    await service._try_feed_card(card, bars)

    snapshot = repo.feed["card-live"].snapshot
    assert snapshot["status"] == "target_hit"
    assert [item["status"] for item in snapshot["statusHistory"]] == [
        "in_progress",
        "target_hit",
    ]
    # Idempotente: repetir no añade historial.
    await service._try_feed_card(card, bars)
    assert len(repo.feed["card-live"].snapshot["statusHistory"]) == 2


@pytest.mark.asyncio
async def test_reconciliator_feeds_orphan_cards_and_reports_zero_missing() -> None:
    bars = _bars()
    repo = _FeedRepo()
    as_of = date.fromisoformat(bars[-30].timestamp[:10])
    orphan = SimpleNamespace(
        id="orphan-1",
        instrument_id="bbva",
        timeframe="1d",
        as_of_bar_date=as_of,
        engine_version="analysis_engine_v2",
        publication={
            "status": "neutral",
            "direction": "neutral",
            "engineVersion": "analysis_engine_v2",
            "indicatorPack": "analysis_pack_v2",
            "barsFingerprint": "xyz",
            "thresholds": {"bullishMinPct": 60.0, "bearishMaxPct": 40.0},
            "maVotes": [],
            "indicatorVotes": [],
            "windowBars": 20,
        },
        status="neutral",
        outcome=None,
        news=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    repo.cards = [orphan]
    service = TechnicalAnalysisService(
        repo,  # type: ignore[arg-type]
        _Ohlcv(bars),  # type: ignore[arg-type]
        _Instruments(),  # type: ignore[arg-type]
    )
    assert await service._missing_feed_count() == 1

    result = await service.reconcile_feed(
        diagnosis_as_of=date.fromisoformat(bars[-1].timestamp[:10])
    )

    assert result["reconciledCardIds"] == ["orphan-1"]
    assert result["missingFeedRows"] == 0
    assert result["complete"] is True
    assert repo.feed["orphan-1"].snapshot["status"] == "neutral"


@pytest.mark.asyncio
async def test_feed_covers_all_non_operable_statuses_idempotently() -> None:
    bars = _bars()
    as_of = date.fromisoformat(bars[120].timestamp[:10])
    statuses = ["neutral", "no_target", "no_invalidation", "in_progress", "unmeasured"]
    repo = _FeedRepo()
    for index, status in enumerate(statuses):
        card = SimpleNamespace(
            id=f"card-{index}",
            instrument_id="bbva",
            timeframe="1d",
            as_of_bar_date=as_of,
            engine_version="analysis_engine_v2",
            publication={
                "status": status,
                "direction": None if status == "unmeasured" else "bullish",
                "engineVersion": "analysis_engine_v2",
                "indicatorPack": "analysis_pack_v2",
                "barsFingerprint": f"fp-{index}",
                "thresholds": {"bullishMinPct": 60.0, "bearishMaxPct": 40.0},
                "maVotes": [],
                "indicatorVotes": [],
                "windowBars": 20,
            },
            status=status,
            outcome=None,
            news=None,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        repo.cards.append(card)
    service = TechnicalAnalysisService(
        repo,  # type: ignore[arg-type]
        _Ohlcv(bars),  # type: ignore[arg-type]
        _Instruments(),  # type: ignore[arg-type]
    )
    assert await service._missing_feed_count() == len(statuses)
    result = await service.reconcile_feed(
        diagnosis_as_of=date.fromisoformat(bars[-1].timestamp[:10])
    )
    assert result["missingFeedRows"] == 0
    assert {row.snapshot["status"] for row in repo.feed.values()} == set(statuses)

"""Las noticias posteriores al as-of no entran en una ficha ya fechada."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_analytics.analysis.card_v1 import build_technical_analysis_card
from bolsa_analytics.indicators.compute import OhlcvBar
from bolsa_application import technical_analysis_news as news_module
from bolsa_application.technical_analysis_news import (
    NEWS_INVALID_GAP,
    NEWS_SUMMARY_MAX_LENGTH,
    build_news_block,
    news_available_on_or_before,
    validate_news_channel_payload,
)
from bolsa_application.technical_analysis_service import TechnicalAnalysisService


def test_news_after_as_of_is_excluded() -> None:
    later = datetime(2024, 3, 2, 10, 0, tzinfo=UTC).timestamp()
    assert news_available_on_or_before(later, date(2024, 3, 1)) is False


def test_news_on_as_of_day_is_kept() -> None:
    same_day = datetime(2024, 3, 1, 16, 0, tzinfo=UTC).timestamp()
    assert news_available_on_or_before(same_day, date(2024, 3, 1)) is True


def test_news_without_date_is_excluded_when_as_of_exists() -> None:
    assert news_available_on_or_before(None, date(2024, 3, 1)) is False


class _FakeYahoo:
    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items = items
        self.calls = 0

    async def fetch_news(self, symbol: str, news_count: int = 6) -> list[dict[str, Any]]:
        self.calls += 1
        return self.items


class _FakeProxy:
    def __init__(
        self,
        completion: Any = None,
        *,
        raises: Exception | None = None,
    ) -> None:
        self.completion = completion
        self.raises = raises
        self.calls: list[dict[str, Any]] = []

    def complete_structured(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.raises is not None:
            raise self.raises
        return self.completion


def _headline_items(
    day: date = date(2024, 3, 1),
    *,
    title: str = "BBVA beats record profit",
) -> list[dict[str, Any]]:
    return [
        {
            "title": title,
            "providerPublishTime": datetime(
                day.year, day.month, day.day, 10, 0, tzinfo=UTC
            ).timestamp(),
            "publisher": "fake-wire",
        }
    ]


def _valid_completion(
    stance: str = "bullish",
    summary: str = "Titulares favorables sin cambiar los niveles técnicos.",
) -> SimpleNamespace:
    return SimpleNamespace(
        payload={"stance": stance, "summary": summary},
        provider="fake-local",
    )


@pytest.mark.asyncio
async def test_valid_news_channel_payload_uses_configured_default_proxy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    proxy = _FakeProxy(_valid_completion())
    yahoo = _FakeYahoo(_headline_items())
    monkeypatch.setattr(news_module, "get_default_proxy", lambda: proxy)
    monkeypatch.setattr(news_module, "get_yahoo_finance_client", lambda: yahoo)

    result = await build_news_block("BBVA.MC", as_of=date(2024, 3, 1))

    assert len(proxy.calls) == 1
    assert proxy.calls[0]["prompt_template_id"] == "prompt_news_channel_v1"
    assert proxy.calls[0]["allow_cloud"] is False
    assert yahoo.calls == 1
    assert result["measured"] is True
    assert result["method"] == "llm"
    assert result["provider"] == "fake-local"
    assert result["stance"] == "bullish"
    assert result["summary"] == "Titulares favorables sin cambiar los niveles técnicos."
    assert result["gap"] is None
    assert result["frozenAsOf"] == "2024-03-01"
    assert [item["title"] for item in result["items"]] == ["BBVA beats record profit"]


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {"stance": "muy_alcista", "summary": "Lectura inventada."},
        {"stance": "bullish"},
        {"stance": "bullish", "summary": "   "},
        {"stance": "bullish", "summary": "x" * (NEWS_SUMMARY_MAX_LENGTH + 1)},
    ],
)
def test_validate_news_channel_payload_rejects_invalid_contract(
    payload: Any,
) -> None:
    valid, errors = validate_news_channel_payload(payload)
    assert valid is None
    assert errors


@pytest.mark.asyncio
async def test_invalid_news_channel_payload_is_inconclusive_and_not_heuristic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    completion = SimpleNamespace(
        payload={"stance": "muy_alcista", "summary": "Lectura inventada."},
        provider="fake-local",
    )
    yahoo = _FakeYahoo(_headline_items())
    monkeypatch.setattr(news_module, "get_yahoo_finance_client", lambda: yahoo)

    result = await build_news_block(
        "BBVA.MC",
        as_of=date(2024, 3, 1),
        proxy=_FakeProxy(completion),
    )

    assert result["measured"] is False
    assert result["method"] == "llm"
    assert result["provider"] == "fake-local"
    assert result["stance"] is None
    assert result["summary"] is None
    assert result["gap"] == NEWS_INVALID_GAP
    assert result["validationErrors"]
    assert result["frozenAsOf"] == "2024-03-01"
    assert len(result["items"]) == 1


@pytest.mark.asyncio
async def test_absent_news_provider_uses_declared_heuristic_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    proxy = _FakeProxy(None)
    yahoo = _FakeYahoo(_headline_items())
    monkeypatch.setattr(news_module, "get_yahoo_finance_client", lambda: yahoo)

    result = await build_news_block(
        "BBVA.MC",
        as_of=date(2024, 3, 1),
        proxy=proxy,
    )

    assert len(proxy.calls) == 1
    assert result["measured"] is True
    assert result["method"] == "heuristic_title_keywords"
    assert result["stance"] == "bullish"
    assert result["gap"] is None
    assert result["frozenAsOf"] == "2024-03-01"
    assert result["items"][0]["heuristicScore"] > 0


@pytest.mark.asyncio
async def test_missing_default_proxy_falls_back_without_blocking_publication(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    yahoo = _FakeYahoo(_headline_items())
    monkeypatch.setattr(news_module, "get_yahoo_finance_client", lambda: yahoo)

    def _raise_proxy() -> Any:
        raise RuntimeError("proxy no configurado")

    monkeypatch.setattr(news_module, "get_default_proxy", _raise_proxy)

    result = await build_news_block("BBVA.MC", as_of=date(2024, 3, 1))

    assert result["measured"] is True
    assert result["method"] == "heuristic_title_keywords"
    assert result["frozenAsOf"] == "2024-03-01"


class _NewsAnalyses:
    def __init__(self) -> None:
        self.inserted: list[dict[str, Any]] = []
        self.row: SimpleNamespace | None = None

    async def active_profile(self) -> None:
        return None

    async def list_open(self, instrument_id: str, timeframe: str) -> list[Any]:
        return []

    async def latest(self, instrument_id: str, timeframe: str) -> Any:
        return None

    async def insert_publication(self, **kwargs: Any) -> SimpleNamespace:
        self.inserted.append(kwargs)
        self.row = SimpleNamespace(
            id="ta-news",
            instrument_id=kwargs["instrument_id"],
            timeframe=kwargs["timeframe"],
            as_of_bar_date=kwargs["as_of_bar_date"],
            engine_version=kwargs["engine_version"],
            publication=kwargs["publication"],
            status=kwargs["status"],
            outcome=None,
            news=kwargs["news"],
            created_at=datetime.now(UTC),
        )
        return self.row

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
        return row

    async def list_for(self, instrument_id: str, timeframe: str) -> list[Any]:
        return []

    async def latest_open_proposal(self, instrument_id: str) -> None:
        return None


class _NewsOhlcv:
    def __init__(self, bars: list[OhlcvBar]) -> None:
        self.bars = bars

    async def get_bars(self, instrument_id: str, timeframe: Any, limit: int = 400):
        return self.bars[-limit:]


class _NewsInstruments:
    async def get_by_id(self, instrument_id: str) -> SimpleNamespace:
        return SimpleNamespace(
            id=instrument_id,
            symbol="BBVA",
            yahoo_symbol="BBVA.MC",
            exchange="BME",
            country="ES",
        )


@pytest.mark.asyncio
async def test_news_does_not_change_technical_percentages_or_frozen_publication(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start = date(2024, 1, 2)
    bars = [
        OhlcvBar(
            f"{(start + timedelta(days=index)).isoformat()}T00:00:00Z",
            10.0 + index * 0.05,
            10.3 + index * 0.05,
            9.8 + index * 0.05,
            10.1 + index * 0.05,
            1000.0,
        )
        for index in range(160)
    ]
    as_of = date.fromisoformat(bars[-1].timestamp[:10])
    expected = build_technical_analysis_card(bars)
    expected_ma = expected.get("mediasMovilesPct")
    expected_tech = expected.get("indicadoresTecnicosPct")
    expected_thresholds = dict(expected.get("thresholds") or {})
    proxy = _FakeProxy(_valid_completion())
    yahoo = _FakeYahoo(_headline_items(as_of))
    monkeypatch.setattr(news_module, "get_default_proxy", lambda: proxy)
    monkeypatch.setattr(news_module, "get_yahoo_finance_client", lambda: yahoo)
    repo = _NewsAnalyses()
    service = TechnicalAnalysisService(
        repo,  # type: ignore[arg-type]
        _NewsOhlcv(bars),  # type: ignore[arg-type]
        _NewsInstruments(),  # type: ignore[arg-type]
    )

    payload = await service.get_or_publish("bbva", timeframe="1d")

    publication = repo.inserted[0]["publication"]
    assert "news" not in publication
    assert publication["mediasMovilesPct"] == expected_ma
    assert publication["indicadoresTecnicosPct"] == expected_tech
    assert publication["thresholds"] == expected_thresholds
    assert publication == expected
    assert repo.inserted[0]["news"] is not None
    assert repo.inserted[0]["news"]["method"] == "llm"
    assert repo.inserted[0]["news"]["frozenAsOf"] == as_of.isoformat()
    assert payload["publication"]["mediasMovilesPct"] == expected_ma
    assert payload["publication"]["indicadoresTecnicosPct"] == expected_tech

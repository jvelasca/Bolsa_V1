"""Promoción por experimento validado y bloque fundamental PIT separado."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_analytics.analysis.experimental_v1 import (
    BASELINE_CONFIG,
    experiment_config_hash,
)
from bolsa_analytics.indicators.compute import OhlcvBar
from bolsa_application import technical_analysis_service as service_module
from bolsa_application.technical_analysis_service import TechnicalAnalysisService


def _bars(count: int = 130) -> list[OhlcvBar]:
    bars: list[OhlcvBar] = []
    day = date(2024, 1, 2)
    price = 100.0
    for index in range(count):
        while day.weekday() >= 5:
            day += timedelta(days=1)
        close = price + 0.25 * (1.0 + 0.03 * ((index % 6) - 3))
        bars.append(
            OhlcvBar(
                timestamp=f"{day.isoformat()}T00:00:00Z",
                open=price,
                high=close + 0.3,
                low=price - 0.2,
                close=close,
                volume=1000 + index,
            )
        )
        price = close
        day += timedelta(days=1)
    return bars


class _PublicationRepo:
    def __init__(
        self,
        *,
        parameters: dict[str, Any] | None = None,
        bullish_min_pct: float = 60.0,
        bearish_max_pct: float = 40.0,
    ) -> None:
        self.inserted: list[dict[str, Any]] = []
        self.row: SimpleNamespace | None = None
        self.profile = SimpleNamespace(
            id="pv-promoted",
            version=2,
            parent_version_id="pv-base",
            engine_version="analysis_engine_v2",
            indicator_pack="analysis_pack_v2",
            bullish_min_pct=bullish_min_pct,
            bearish_max_pct=bearish_max_pct,
            parameters=dict(parameters or {}),
            parameter_hash="x" * 64,
            source_proposal_id=None,
            source_hypothesis_id="hyp-1",
            source_experiment_id="exp-1",
            source_corpus_id="replay:1",
            evaluation_snapshot=None,
            activation_reason="human_ack",
            created_at=datetime.now(UTC),
        )

    async def active_profile(self) -> SimpleNamespace:
        return self.profile

    async def list_open(self, instrument_id: str, timeframe: str) -> list[Any]:
        return []

    async def latest(self, instrument_id: str, timeframe: str) -> Any:
        return self.row

    async def insert_publication(self, **kwargs: Any) -> SimpleNamespace:
        self.inserted.append(kwargs)
        self.row = SimpleNamespace(
            id="ta-new",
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

    async def list_for(self, instrument_id: str, timeframe: str) -> list[Any]:
        return []

    async def latest_open_proposal(self, instrument_id: str) -> None:
        return None


class _Ohlcv:
    def __init__(self, bars: list[OhlcvBar]) -> None:
        self.bars = bars

    async def get_bars(
        self,
        instrument_id: str,
        timeframe: Any,
        limit: int = 400,
    ) -> list[OhlcvBar]:
        return self.bars[-limit:]


class _Instruments:
    def __init__(self, snapshot: dict[str, Any] | None = None) -> None:
        self.snapshot = snapshot

    async def get_by_id(self, instrument_id: str) -> SimpleNamespace:
        return SimpleNamespace(
            id=instrument_id,
            symbol="BBVA",
            yahoo_symbol="BBVA.MC",
            exchange="BME",
            country="ES",
        )

    async def get_profile_snapshot(self, instrument_id: str) -> dict[str, Any] | None:
        return self.snapshot


async def _no_news(*args: Any, **kwargs: Any) -> dict[str, Any]:
    return {"method": "NewsChannelV1", "stance": "neutral", "summary": "Sin noticias.", "items": []}


def _dict_hash(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _healthy_snapshot() -> dict[str, Any]:
    def row() -> dict[str, Any]:
        return {
            "endDate": "2021-12-31",
            "availableAt": "2022-02-15",
            "availableAtSource": "cnmv_ifa_official_publication",
            "totalAssets": 38_000_000_000.0,
            "totalStockholderEquity": 4_000_000_000.0,
            "totalDebt": 21_000_000_000.0,
            "cash": 6_000_000_000.0,
            "ordinarySharesNumber": 6_000_000_000.0,
            "totalCurrentAssets": 10_000_000_000.0,
            "totalCurrentLiabilities": 8_000_000_000.0,
            "retainedEarnings": 1_000_000_000.0,
            "totalLiab": 34_000_000_000.0,
            "totalRevenue": 41_000_000_000.0,
            "operatingIncome": 2_500_000_000.0,
            "netIncome": 2_000_000_000.0,
            "ebitda": 3_000_000_000.0,
            "totalCashFromOperatingActivities": 2_500_000_000.0,
            "capitalExpenditures": -1_000_000_000.0,
            "netIncomeCashflow": 2_000_000_000.0,
        }

    return {
        "statementPack": {
            "schemaVersion": "fa_statement_pack_v2",
            "capturedAt": "2026-12-25T00:00:00Z",
            "sector": "Financial Services",
            "balanceSheetHistory": [row()],
            "incomeStatementHistory": [row()],
            "cashflowStatementHistory": [row()],
        }
    }


def _service(
    repo: _PublicationRepo,
    *,
    snapshot: dict[str, Any] | None = None,
) -> TechnicalAnalysisService:
    return TechnicalAnalysisService(
        repo,  # type: ignore[arg-type]
        _Ohlcv(_bars()),  # type: ignore[arg-type]
        _Instruments(snapshot),  # type: ignore[arg-type]
    )


@pytest.mark.asyncio
async def test_promoted_profile_config_drives_new_card_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_module, "build_news_block", _no_news)
    config = {
        **BASELINE_CONFIG,
        "thresholds": [55.0, 45.0],
        "familyWeights": {"trend": 1.5},
        "indicatorPeriods": {"rsi": 7},
    }
    repo = _PublicationRepo(
        parameters={
            "source": "validated_experiment",
            "experimentConfig": config,
            "experimentConfigHash": experiment_config_hash(config),
            "experimentId": "exp-1",
        },
        bullish_min_pct=55.0,
        bearish_max_pct=45.0,
    )
    payload = await _service(repo).get_or_publish(
        "bbva",
        include_fundamentals=False,
    )
    assert len(repo.inserted) == 1
    publication = repo.inserted[0]["publication"]
    assert publication["engineVersion"] == "analysis_experiment_engine_v1"
    assert publication["indicatorPack"] != "analysis_pack_v2"
    assert publication["experimentConfigHash"] == experiment_config_hash(config)
    assert publication["thresholds"] == {"bullishMinPct": 55.0, "bearishMaxPct": 45.0}
    assert publication["windowBars"] == 20
    assert publication["profileId"] == "pv-promoted"
    assert publication["profileVersion"] == 2
    assert repo.inserted[0]["engine_version"] == "analysis_experiment_engine_v1"
    assert payload["activeProfile"]["sourceExperimentId"] == "exp-1"


@pytest.mark.asyncio
async def test_base_profile_keeps_frozen_v2_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_module, "build_news_block", _no_news)
    repo = _PublicationRepo()
    await _service(repo).get_or_publish("bbva", include_fundamentals=False)
    publication = repo.inserted[0]["publication"]
    assert publication["engineVersion"] == "analysis_engine_v2"
    assert publication["indicatorPack"] == "analysis_pack_v2"
    assert "experimentConfigHash" not in publication
    assert repo.inserted[0]["engine_version"] == "analysis_engine_v2"


@pytest.mark.asyncio
async def test_fundamental_pit_block_is_separate_and_technical_payload_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_module, "build_news_block", _no_news)
    with_block_repo = _PublicationRepo()
    with_payload = await _service(
        with_block_repo,
        snapshot=_healthy_snapshot(),
    ).get_or_publish("bbva")
    without_repo = _PublicationRepo()
    without_payload = await _service(
        without_repo,
        snapshot=_healthy_snapshot(),
    ).get_or_publish("bbva", include_fundamentals=False)

    assert with_payload["fundamentalPit"] is not None
    block = with_payload["fundamentalPit"]
    assert block["contract"] == "fundamental_pit_v1"
    assert block["asOf"] == with_payload["asOfBarDate"]
    assert block["channel"] == "fundamental_pit"
    assert block["completeness"]["essentialFields"]
    assert "provenance" in block and "gaps" in block
    assert block["guard"]["guard"] == "fundamental_pit_consumption_guard_v2"
    assert block["requestedMode"] == "complete"
    assert block["consumable"] == block["guard"]["consumable"]
    assert block["contractHashValid"] is True
    assert block["separateFromTechnicalEngine"] is True
    assert block["independentOfNewsChannel"] is True
    assert block["contractPayload"]["contractHash"] == block["contractHash"]
    assert "fundamentalPit" not in with_payload["publication"]
    assert "fundamentalPit" not in (with_payload["news"] or {})

    assert without_payload["fundamentalPit"] is None
    assert _dict_hash(with_payload["publication"]) == _dict_hash(
        without_payload["publication"]
    )
    assert _dict_hash(with_payload["news"]) == _dict_hash(without_payload["news"])
    assert with_payload["status"] == without_payload["status"]
    assert with_payload["outcome"] == without_payload["outcome"]
    assert with_payload["activeThresholds"] == without_payload["activeThresholds"]
    assert with_payload["engineVersion"] == without_payload["engineVersion"]
    assert "fundamental_pit_v1" not in json.dumps(
        with_payload["publication"], sort_keys=True
    )

    # Modo scoring_only se declara en el guard sin mezclar con el técnico.
    scoring_repo = _PublicationRepo()
    scoring_payload = await _service(
        scoring_repo,
        snapshot=_healthy_snapshot(),
    ).get_or_publish("bbva", fundamental_mode="scoring_only")
    assert scoring_payload["fundamentalPit"]["requestedMode"] == "scoring_only"
    assert scoring_payload["fundamentalPit"]["guard"]["mode"] == "scoring_only"


@pytest.mark.asyncio
async def test_fundamental_gap_is_shown_as_gap_and_never_filled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_module, "build_news_block", _no_news)
    repo = _PublicationRepo()
    payload = await _service(repo, snapshot=None).get_or_publish("bbva")
    block = payload["fundamentalPit"]
    assert block is not None
    assert block["status"] == "gap"
    assert block["gaps"][0]["code"] == "fa_pit_missing"
    assert block["usableForScoring"] is False
    assert block["consumable"] is False
    assert block["guard"]["consumable"] is False
    assert block["guard"]["blockingReasons"]
    assert block["contractHashValid"] is True
    # El hueco no se convierte en señal ni altera el payload técnico.
    gap_repo = _PublicationRepo()
    gap_without = await _service(gap_repo, snapshot=None).get_or_publish(
        "bbva",
        include_fundamentals=False,
    )
    assert _dict_hash(payload["publication"]) == _dict_hash(gap_without["publication"])
    assert _dict_hash(payload["news"]) == _dict_hash(gap_without["news"])

    off_repo = _PublicationRepo()
    off = await _service(off_repo, snapshot=None).get_or_publish(
        "bbva",
        fundamental_mode="off",
    )
    assert off["fundamentalPit"] is None
    with pytest.raises(ValueError, match="fundamental_mode"):
        await _service(off_repo, snapshot=None).get_or_publish(
            "bbva",
            fundamental_mode="inventado",
        )

"""Integración diagnóstico→simulador y alineación del replay al contrato de medición."""

from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta

from bolsa_analytics.analysis.improvement_v1 import (
    _replay,
    evaluate_improvement_candidate,
)
from bolsa_analytics.analysis.outcome_v1 import weekday_session_dates
from bolsa_analytics.analysis.simulation_input_v1 import (
    SIMULATION_INPUT_RULE,
    SIMULATION_INPUT_VERSION,
    build_candidate_simulation_input,
)
from bolsa_analytics.indicators.compute import OhlcvBar


def _bars(
    count: int,
    *,
    start_price: float = 100.0,
    step: float = 0.35,
) -> list[OhlcvBar]:
    bars: list[OhlcvBar] = []
    day = date(2024, 1, 2)
    price = start_price
    for _ in range(count):
        while day.weekday() >= 5:
            day += timedelta(days=1)
        close = price + step
        bars.append(
            OhlcvBar(
                timestamp=f"{day.isoformat()}T00:00:00Z",
                open=price,
                high=close + 0.3,
                low=price - 0.2,
                close=close,
                volume=1000,
            )
        )
        price = close
        day += timedelta(days=1)
    return bars


def test_replay_as_of_equals_truncated_series_and_counts_closed_bars() -> None:
    series = _bars(220)
    cutoff = date.fromisoformat(series[190].timestamp[:10])
    full = _replay(
        series,
        bullish_min_pct=60.0,
        bearish_max_pct=40.0,
        publish_from=60,
        as_of=cutoff,
    )
    truncated = _replay(
        series[:191],
        bullish_min_pct=60.0,
        bearish_max_pct=40.0,
        publish_from=60,
    )
    assert full["closedCards"] > 0
    assert full["closedCards"] == truncated["closedCards"]
    assert full["hitRate"] == truncated["hitRate"]
    assert full["referenceExpectancyR"] == truncated["referenceExpectancyR"]
    assert full["closedCardIds"] == truncated["closedCardIds"]
    trace = full["closedCardsTrace"]
    assert trace
    assert all(item["publishIndex"] >= 59 for item in trace)
    assert all(item["asOfBarDate"] <= cutoff.isoformat() for item in trace)


def test_evaluate_forwards_calendar_intrabar_and_diagnosis_cutoff() -> None:
    series = _bars(220)
    cutoff = date.fromisoformat(series[200].timestamp[:10])
    calls: list[tuple[date, date]] = []

    def provider(start: date, last: date) -> tuple[set[date], str, str | None]:
        calls.append((start, last))
        return weekday_session_dates(start, last), "TEST_VENUE", None

    diagnosis = {
        "diagnosisAsOf": cutoff.isoformat(),
        "artifactHash": "abc123",
        "closedCardIds": ["c1"],
        "episodeCardIds": ["c1"],
        "assets": ["AAA"],
        "timeframes": ["1d"],
        "regimes": ["trend_up"],
        "families": {"trend": {}},
    }
    result = evaluate_improvement_candidate(
        series,
        peer_bars=[series, list(series)],
        diagnosis_input=diagnosis,
        as_of=None,
        timeframe="1d",
        hourly_bars=list(series),
        session_provider=provider,
        instrument_id="AAA",
    )
    assert result["integratesAutomatically"] is False
    assert result["asOf"] == cutoff.isoformat()
    assert result["usedOnlyDataThrough"] == cutoff.isoformat()
    contract = result["measurementContract"]
    assert contract["engineVersion"] == "analysis_engine_v2"
    assert contract["timeframe"] == "1d"
    assert contract["intrabar"] is True
    assert contract["calendar"] == "manifest_or_provider"
    assert contract["publishFromCountsClosedBars"] is True
    assert contract["resolveUsesAsOfBarDate"] is True
    assert calls
    assert all(start < last for start, last in calls)
    baseline_trace = result["baseline"]["closedCardsTrace"]
    assert all(
        item["asOfBarDate"] <= cutoff.isoformat()
        for item in baseline_trace
    )
    alignment = result["diagnosisAlignment"]
    assert alignment is not None
    assert alignment["readOnly"] is True
    assert alignment["fedReplay"] is True
    assert alignment["usedOnlyDataThrough"] == cutoff.isoformat()
    assert alignment["closedCardIds"] == ["c1"]
    assert alignment["families"] == ["trend"]


def test_build_candidate_simulation_input_is_read_only_and_structured() -> None:
    diagnosis = {
        "diagnosisVersion": "diagnosis_v1",
        "diagnosisAsOf": "2024-06-03",
        "artifactHash": "hash-1",
        "technical": {"cardIds": ["c2", "c1"]},
        "overlap": {"episodeCardIds": ["c1"]},
        "byInstrument": {"AAA": {"cardIds": ["c1", "c2", "c3"]}},
        "byTimeframe": {"1d": {"cardIds": ["c1", "c2", "c3"]}},
        "byDirection": {
            "bullish": {"cardIds": ["c1"]},
            "bearish": {"cardIds": ["c2"]},
        },
        "byRegime": {
            "trend_up": {"cardIds": ["c1"]},
            "range": {"cardIds": ["c2"]},
        },
        "byFamily": {
            "trend": {
                "alignedWithDirection": {
                    "technical": {"cardIds": ["c1"]},
                    "overlap": {"episodeCardIds": ["c1"]},
                },
                "againstDirection": {
                    "technical": {"cardIds": ["c2"]},
                    "overlap": {"episodeCardIds": []},
                },
            }
        },
    }
    original = deepcopy(diagnosis)
    rows = [
        {
            "cardId": "c1",
            "instrumentId": "AAA",
            "timeframe": "1d",
            "asOfBarDate": "2024-05-01",
            "resolvedBarDate": "2024-05-15",
            "publishIndex": 10,
            "status": "target_hit",
        },
        {
            "cardId": "c2",
            "instrumentId": "AAA",
            "timeframe": "1d",
            "asOfBarDate": "2024-05-20",
            "resolvedBarDate": "2024-06-01",
            "publishIndex": 25,
            "status": "threshold_held",
        },
        {
            "cardId": "c3",
            "instrumentId": "AAA",
            "timeframe": "1d",
            "asOfBarDate": "2024-05-25",
            "resolvedBarDate": "2024-06-02",
            "publishIndex": 30,
            "status": "invalidated",
        },
    ]
    result = build_candidate_simulation_input(diagnosis, ledger_rows=rows)
    assert diagnosis == original
    assert result["inputVersion"] == SIMULATION_INPUT_VERSION
    assert result["diagnosisAsOf"] == "2024-06-03"
    assert result["diagnosisArtifactHash"] == "hash-1"
    assert result["assets"] == ["AAA"]
    assert result["timeframes"] == ["1d"]
    assert result["regimes"] == ["range", "trend_up"]
    assert result["closedCardIds"] == ["c1", "c2"]
    assert result["episodeCardIds"] == ["c1"]
    assert result["nonOverlappingEpisodes"] == 1
    assert [card["cardId"] for card in result["episodes"]] == ["c1"]
    assert result["families"]["trend"]["alignedWithDirection"]["closedCardIds"] == ["c1"]
    assert result["families"]["trend"]["againstDirection"]["closedCardIds"] == ["c2"]
    closed = {card["cardId"]: card for card in result["closedCards"]}
    assert closed["c1"]["familyAlignments"] == {"trend": "alignedWithDirection"}
    assert closed["c1"]["episode"] is True
    assert closed["c2"]["episode"] is False
    assert closed["c2"]["publishIndex"] == 25
    assert result["dates"]["minAsOf"] == "2024-05-01"
    assert result["dates"]["maxResolved"] == "2024-06-01"
    assert result["readOnly"] is True
    assert result["modifiesThresholds"] is False
    assert result["integratesAutomatically"] is False
    assert result["rules"]["simulationInput"] == SIMULATION_INPUT_RULE

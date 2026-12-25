"""Scorecard segmentado por motor, perfil, activo, timeframe y periodo."""

from __future__ import annotations

from typing import Any

from bolsa_analytics.analysis.outcome_v1 import (
    summarize_analysis_scorecard,
    summarize_analysis_scorecard_segmented,
)

DIMENSIONS = (
    "byEngineVersion",
    "byProfile",
    "byInstrument",
    "byTimeframe",
    "byMonth",
    "byYear",
)


def _card(
    card_id: str,
    status: str,
    *,
    engine: str = "analysis_engine_v2",
    pack: str | None = "analysis_pack_v2",
    bull: float | None = 60.0,
    bear: float | None = 40.0,
    instrument: str = "BBVA",
    timeframe: str = "1d",
    as_of: str = "2026-03-02",
    publication_status: str = "in_progress",
    r_value: float | None = None,
) -> dict[str, Any]:
    publication: dict[str, Any] = {
        "status": publication_status,
        "engineVersion": engine,
        "windowBars": 20,
        "direction": "bullish",
        "referenceClose": 10.0,
        "invalidation": {"price": 9.0},
        "target1": {"price": 12.0},
    }
    if pack is not None:
        publication["indicatorPack"] = pack
    if bull is not None and bear is not None:
        publication["thresholds"] = {
            "bullishMinPct": bull,
            "bearishMaxPct": bear,
        }
    outcome = None
    if r_value is not None:
        outcome = {"referenceExpectancyR": r_value}
    return {
        "cardId": card_id,
        "engineVersion": engine,
        "instrumentId": instrument,
        "timeframe": timeframe,
        "asOfBarDate": as_of,
        "status": status,
        "publication": publication,
        "outcome": outcome,
    }


def _mixed_cards() -> list[dict[str, Any]]:
    return [
        _card("a", "target_hit", as_of="2026-03-02", r_value=1.5),
        _card("b", "invalidated", as_of="2026-03-10", r_value=-1.0),
        _card(
            "c",
            "threshold_held",
            pack=None,
            bull=None,
            bear=None,
            as_of="2026-04-20",
            r_value=0.3,
        ),
        _card(
            "d",
            "target_hit",
            engine="analysis_engine_v1",
            pack="analysis_pack_v1",
            bull=55.0,
            bear=45.0,
            as_of="2025-12-01",
            r_value=1.2,
        ),
        _card("e", "in_progress", as_of="2026-04-21"),
    ]


def test_segmented_separates_engines_and_profiles_without_mixing_rates() -> None:
    segmented = summarize_analysis_scorecard_segmented(_mixed_cards())

    assert segmented["scorecardVersion"] == "scorecard_v1"
    assert segmented["n"] == 5
    assert segmented["mixedEngineVersions"] is True
    by_engine = segmented["byEngineVersion"]
    assert set(by_engine) == {"analysis_engine_v2", "analysis_engine_v1"}
    assert by_engine["analysis_engine_v2"]["n"] == 4
    assert by_engine["analysis_engine_v2"]["closedOperable"] == 3
    assert by_engine["analysis_engine_v2"]["hitRate"] == round(1 / 3, 4)
    assert by_engine["analysis_engine_v1"]["n"] == 1
    assert by_engine["analysis_engine_v1"]["hitRate"] == 1.0

    by_profile = segmented["byProfile"]
    assert "legacy_sin_perfil" in by_profile
    assert "analysis_engine_v2|analysis_pack_v2|60/40" in by_profile
    assert "analysis_engine_v1|analysis_pack_v1|55/45" in by_profile
    known = by_profile["analysis_engine_v2|analysis_pack_v2|60/40"]
    assert known["n"] == 3
    assert known["closedOperable"] == 2
    assert known["hitRate"] == 0.5
    legacy = by_profile["legacy_sin_perfil"]
    assert legacy["n"] == 1
    assert legacy["closedOperable"] == 1
    assert legacy["hitRate"] == 0.0
    assert legacy["cardIds"] == ["c"]


def test_every_segmentation_sums_to_total_n_and_closed_operable() -> None:
    segmented = summarize_analysis_scorecard_segmented(_mixed_cards())
    total_n = segmented["n"]
    total_closed = segmented["closedOperable"]
    for dimension in DIMENSIONS:
        buckets = segmented[dimension]
        assert buckets, dimension
        assert sum(bucket["n"] for bucket in buckets.values()) == total_n, dimension
        assert (
            sum(bucket["closedOperable"] for bucket in buckets.values())
            == total_closed
        ), dimension
    assert set(segmented["byInstrument"]) == {
        "analysis_engine_v2::BBVA",
        "analysis_engine_v1::BBVA",
    }
    assert set(segmented["byTimeframe"]) == {
        "analysis_engine_v2::1d",
        "analysis_engine_v1::1d",
    }
    assert set(segmented["byMonth"]) == {
        "analysis_engine_v2::2026-03",
        "analysis_engine_v2::2026-04",
        "analysis_engine_v1::2025-12",
    }
    assert set(segmented["byYear"]) == {
        "analysis_engine_v2::2026",
        "analysis_engine_v1::2025",
    }


def test_overlap_and_episode_metrics_are_exposed_per_segment() -> None:
    segmented = summarize_analysis_scorecard_segmented(_mixed_cards())
    v2 = segmented["byEngineVersion"]["analysis_engine_v2"]
    assert v2["closedOperable"] == 3
    assert v2["overlappingClosedOperable"] == 1
    assert v2["nonOverlappingEpisodes"] == 2
    assert v2["episodeHitRate"] == 0.5
    assert v2["overlap"]["independentObservations"] is False
    assert "N fichas" in segmented["overlap"]["note"]
    # v1 y v2 no se agregan en episodeHitRate de cabecera.
    assert segmented["episodeHitRate"] is None
    assert segmented["overlap"]["mixedEngineVersions"] is True


def test_single_engine_overlap_reports_episode_hit_rate() -> None:
    cards = [
        _card(
            f"hit-{index}",
            "target_hit",
            as_of=f"2026-03-{index + 2:02d}",
            r_value=1.2,
        )
        for index in range(5)
    ]
    segmented = summarize_analysis_scorecard_segmented(cards)
    assert segmented["mixedEngineVersions"] is False
    assert segmented["closedOperable"] == 5
    assert segmented["overlappingClosedOperable"] == 4
    assert segmented["nonOverlappingEpisodes"] == 1
    assert segmented["episodeHitRate"] == 1.0
    assert segmented["overlap"]["independentObservations"] is False


def test_open_or_neutral_only_segment_keeps_hit_rate_none() -> None:
    cards = [
        _card("open", "in_progress"),
        _card("neutral", "neutral", publication_status="neutral"),
    ]
    segmented = summarize_analysis_scorecard_segmented(cards)
    for dimension in DIMENSIONS:
        for bucket in segmented[dimension].values():
            assert bucket["hitRate"] is None
    assert segmented["closedOperable"] == 0
    assert segmented["episodeHitRate"] is None


def test_legacy_profile_does_not_mix_engine_rates() -> None:
    cards = [
        _card("v2-legacy", "target_hit", pack=None, bull=None, bear=None),
        _card(
            "v1-legacy",
            "invalidated",
            engine="analysis_engine_v1",
            pack=None,
            bull=None,
            bear=None,
        ),
    ]
    segmented = summarize_analysis_scorecard_segmented(cards)
    legacy = segmented["byProfile"]["legacy_sin_perfil"]
    assert legacy["n"] == 2
    assert legacy["mixedEngineVersions"] is True
    assert legacy["hitRate"] is None
    assert legacy["referenceExpectancyR"] is None
    assert segmented["byEngineVersion"]["analysis_engine_v2"]["hitRate"] == 1.0
    assert segmented["byEngineVersion"]["analysis_engine_v1"]["hitRate"] == 0.0


def test_inconclusive_adverse_block_is_separate_from_official_metrics() -> None:
    base_cards = [
        {
            "cardId": "hit",
            "status": "target_hit",
            "publication": {"status": "in_progress"},
            "outcome": {"referenceExpectancyR": 1.2},
        },
        {
            "cardId": "miss",
            "status": "invalidated",
            "publication": {"status": "in_progress"},
            "outcome": {"referenceExpectancyR": -1.0},
        },
        {
            "cardId": "pierced",
            "status": "threshold_pierced",
            "publication": {"status": "in_progress"},
            "outcome": {"referenceExpectancyR": -0.2},
        },
    ]
    inconclusive = [
        {
            "cardId": "inc-1",
            "status": "inconclusive",
            "publication": {"status": "in_progress"},
            "outcome": {"referenceExpectancyR": -1.0},
        },
        {
            "cardId": "inc-2",
            "status": "inconclusive",
            "publication": {"status": "in_progress"},
            "outcome": {"referenceExpectancyR": -1.0},
        },
    ]
    without = summarize_analysis_scorecard(base_cards)
    with_inconclusive = summarize_analysis_scorecard(base_cards + inconclusive)
    assert with_inconclusive["hitRate"] == without["hitRate"] == 0.5
    assert (
        with_inconclusive["referenceExpectancyR"]
        == without["referenceExpectancyR"]
        == 0.1
    )
    assert with_inconclusive["closedOperable"] == 2
    assert with_inconclusive["inconclusive"] == 2
    block = with_inconclusive["inconclusiveAdverse"]
    assert block["n"] == 2
    assert block["assumedR"] == -1.0
    assert block["meanR"] == -1.0
    assert block["aggregateR"] == -2.0
    assert block["cardIds"] == ["inc-1", "inc-2"]
    assert block["includedInHitRate"] is False
    assert block["includedInReferenceExpectancy"] is False
    assert "pierced" not in block["cardIds"]
    segmented = summarize_analysis_scorecard_segmented(base_cards + inconclusive)
    assert segmented["inconclusiveAdverse"]["n"] == 2
    v2 = segmented["byEngineVersion"]["legacy_sin_perfil"]
    assert v2["inconclusiveAdverse"]["n"] == 2


def test_published_profile_identity_is_preferred_over_deterministic_fallback() -> None:
    published = _card("published", "target_hit", r_value=1.4)
    published["publication"]["profileId"] = "pv-version-id"
    published["publication"]["profileVersion"] = 2
    legacy = _card("legacy-card", "invalidated", r_value=-1.0)
    segmented = summarize_analysis_scorecard_segmented([published, legacy])
    by_profile = segmented["byProfile"]
    assert "pv-version-id" in by_profile
    assert "analysis_engine_v2|analysis_pack_v2|60/40" in by_profile
    bucket = by_profile["pv-version-id"]
    assert bucket["profileVersion"] == 2
    assert bucket["cardIds"] == ["published"]
    assert bucket["n"] == 1


def test_legacy_scorecard_remains_compatible() -> None:
    cards = [
        {
            "status": "target_hit",
            "publication": {"status": "in_progress"},
            "outcome": {"referenceExpectancyR": 1.2},
        },
        {
            "status": "invalidated",
            "publication": {"status": "in_progress"},
            "outcome": {"referenceExpectancyR": -1.0},
        },
    ]
    legacy = summarize_analysis_scorecard(cards)
    assert legacy["closedOperable"] == 2
    assert legacy["hitRate"] == 0.5
    assert "no rentabilidad" in legacy["note"]
    segmented = summarize_analysis_scorecard_segmented(cards)
    assert segmented["n"] == 2
    assert segmented["byProfile"]["legacy_sin_perfil"]["closedOperable"] == 2

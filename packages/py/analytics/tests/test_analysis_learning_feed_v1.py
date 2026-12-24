"""ADR-059.1: alimentación completa, corte temporal, idempotencia y diagnóstico."""

from __future__ import annotations

from copy import deepcopy
from datetime import date

from bolsa_analytics.analysis.learning_feed_v1 import (
    FEED_STATUSES,
    build_feed_snapshot,
    diagnose_feed,
    family_votes_from_publication,
    merge_feed_snapshot,
)
from bolsa_analytics.analysis.outcome_v1 import summarize_analysis_scorecard

AS_OF = date(2026, 3, 2)


def _publication(
    *,
    status: str = "in_progress",
    direction: str | None = "bullish",
    fingerprint: str = "fp-1",
    family_vote: str = "bullish",
) -> dict:
    return {
        "engineVersion": "analysis_engine_v2",
        "indicatorPack": "analysis_pack_v2",
        "barsFingerprint": fingerprint,
        "status": status,
        "direction": direction,
        "windowBars": 20,
        "thresholds": {"bullishMinPct": 60.0, "bearishMaxPct": 40.0},
        "maVotes": [
            {"key": "sma_7", "group": "ma_7", "vote": family_vote},
            {"key": "ema_7", "group": "ma_7", "vote": family_vote},
        ],
        "indicatorVotes": [
            {"key": "rsi_14", "group": "momentum", "vote": "bearish"},
            {"key": "macd", "group": "trend", "vote": family_vote},
        ],
    }


def _row(
    *,
    card_id: str,
    status: str,
    publication_status: str = "in_progress",
    direction: str | None = "bullish",
    as_of: str = "2026-03-02",
    resolved: str | None = "2026-03-10",
    instrument: str = "bbva",
    timeframe: str = "1d",
    publish_index: int | None = 100,
    family_vote: str = "bullish",
    regime: str | None = "trend_up",
) -> dict:
    publication = _publication(
        status=publication_status,
        direction=direction,
        fingerprint=f"fp-{card_id}",
        family_vote=family_vote,
    )
    snapshot = build_feed_snapshot(
        card_id=card_id,
        instrument_id=instrument,
        timeframe=timeframe,
        as_of_bar_date=as_of,
        engine_version="analysis_engine_v2",
        publication=publication,
        status=status,
        outcome={"barsObserved": 5, "evidence": "synthetic", "referenceExpectancyR": 0.1},
        published_at="2026-03-02T18:00:00+00:00",
        subsequent_bar_dates=[
            date(2026, 3, 3),
            date(2026, 3, 4),
            date(2026, 3, 5),
            date(2026, 3, 6),
            date(2026, 3, 10),
        ],
        regime=regime,
        regime_math_version="discovery_market_regime_v0",
        publish_index=publish_index,
    )
    if resolved is not None:
        snapshot["resolvedBarDate"] = resolved
        snapshot["resolutionDateGap"] = False
    elif status == "in_progress":
        snapshot["resolvedBarDate"] = None
        snapshot["resolutionDateGap"] = False
    elif resolved is None and status not in {"neutral", "no_target", "no_invalidation", "unmeasured"}:
        snapshot["resolvedBarDate"] = None
        snapshot["resolutionDateGap"] = True
    return snapshot


def test_feed_covers_every_adr058_status() -> None:
    rows = [
        _row(card_id="open", status="in_progress", resolved=None, publish_index=1),
        _row(card_id="hit", status="target_hit", publish_index=2),
        _row(card_id="held", status="threshold_held", publish_index=3),
        _row(card_id="pierced", status="threshold_pierced", publish_index=4),
        _row(card_id="invalid", status="invalidated", publish_index=5),
        _row(card_id="inconc", status="inconclusive", publish_index=6),
        _row(
            card_id="neutral",
            status="neutral",
            publication_status="neutral",
            direction="neutral",
            resolved="2026-03-02",
            publish_index=7,
        ),
        _row(
            card_id="no-target",
            status="no_target",
            publication_status="no_target",
            resolved="2026-03-02",
            publish_index=8,
        ),
        _row(
            card_id="no-thr",
            status="no_invalidation",
            publication_status="no_invalidation",
            resolved="2026-03-02",
            publish_index=9,
        ),
        _row(
            card_id="gap",
            status="unmeasured",
            publication_status=None,
            direction=None,
            resolved=None,
            publish_index=10,
        ),
    ]
    diagnosis = diagnose_feed(rows, diagnosis_as_of="2026-03-20")
    for status in FEED_STATUSES:
        assert diagnosis["coverage"][status] >= 1, status
    assert diagnosis["n"] == 10


def test_open_window_is_not_an_error() -> None:
    diagnosis = diagnose_feed(
        [_row(card_id="open", status="in_progress", resolved=None)],
        diagnosis_as_of="2026-03-20",
    )
    assert diagnosis["roles"]["open"] == 1
    assert diagnosis["roles"]["technical_miss"] == 0
    assert diagnosis["technical"]["closedOperable"] == 0
    assert diagnosis["technical"]["hitRate"] is None
    assert diagnosis["openWindows"]["n"] == 1


def test_inconclusive_is_neither_hit_nor_miss() -> None:
    diagnosis = diagnose_feed(
        [_row(card_id="inconc", status="inconclusive")],
        diagnosis_as_of="2026-03-20",
    )
    assert diagnosis["inconclusive"]["n"] == 1
    assert diagnosis["technical"]["targetHit"] == 0
    assert diagnosis["technical"]["invalidated"] == 0
    assert diagnosis["technical"]["closedOperable"] == 0
    assert diagnosis["roles"]["non_conclusive"] == 1


def test_feed_is_idempotent_for_the_same_snapshot() -> None:
    snapshot = _row(card_id="hit", status="target_hit")
    first, created = merge_feed_snapshot(None, snapshot, fed_at="2026-03-11T00:00:00+00:00")
    second, changed = merge_feed_snapshot(first, snapshot, fed_at="2026-03-12T00:00:00+00:00")
    assert created is True
    assert changed is False
    assert second is first
    assert len(second["statusHistory"]) == 1


def test_status_transition_keeps_history_without_duplicating_identity() -> None:
    open_row = _row(card_id="live", status="in_progress", resolved=None)
    closed_row = _row(card_id="live", status="target_hit")
    first, _ = merge_feed_snapshot(None, open_row, fed_at="2026-03-03T00:00:00+00:00")
    second, changed = merge_feed_snapshot(first, closed_row, fed_at="2026-03-10T00:00:00+00:00")
    assert changed is True
    assert second["cardId"] == "live"
    assert second["identityKey"] == first["identityKey"]
    assert [item["status"] for item in second["statusHistory"]] == ["in_progress", "target_hit"]


def test_identity_binds_card_asset_engine_pack_fingerprint_and_thresholds() -> None:
    snapshot = _row(card_id="hit", status="target_hit")
    assert snapshot["cardId"] == "hit"
    assert snapshot["instrumentId"] == "bbva"
    assert snapshot["engineVersion"] == "analysis_engine_v2"
    assert snapshot["indicatorPack"] == "analysis_pack_v2"
    assert snapshot["barsFingerprint"] == "fp-hit"
    assert snapshot["thresholds"] == {"bullishMinPct": 60.0, "bearishMaxPct": 40.0}
    other = _row(card_id="hit", status="target_hit")
    other["barsFingerprint"] = "other"
    from bolsa_analytics.analysis.learning_feed_v1 import identity_key

    assert identity_key(snapshot) != identity_key(other)


def test_diagnosis_as_of_does_not_use_later_resolution() -> None:
    row = _row(card_id="late", status="target_hit", resolved="2026-03-10")
    early = diagnose_feed([row], diagnosis_as_of="2026-03-05")
    late = diagnose_feed([row], diagnosis_as_of="2026-03-10")
    assert early["coverage"]["in_progress"] == 1
    assert early["coverage"]["target_hit"] == 0
    assert early["openWindows"]["n"] == 1
    assert early["openWindows"]["cardIds"] == ["late"]
    assert early["technical"]["closedOperable"] == 0
    assert late["coverage"]["target_hit"] == 1
    assert late["openWindows"]["n"] == 0
    assert late["technical"]["targetHit"] == 1


def test_family_diagnosis_uses_published_votes_only() -> None:
    publication = _publication(family_vote="bullish")
    votes = family_votes_from_publication(publication)
    assert votes["ma_7"] == "bullish"
    assert votes["momentum"] == "bearish"
    row = _row(card_id="hit", status="target_hit", family_vote="bullish")
    diagnosis = diagnose_feed([row], diagnosis_as_of="2026-03-20")
    aligned = diagnosis["byFamily"]["ma_7"]["alignedWithDirection"]
    against = diagnosis["byFamily"]["momentum"]["againstDirection"]
    assert aligned["n"] == 1
    assert aligned["technical"]["targetHit"] == 1
    assert against["n"] == 1
    mutated = deepcopy(publication)
    mutated["maVotes"][0]["vote"] = "bearish"
    mutated["maVotes"][1]["vote"] = "bearish"
    assert family_votes_from_publication(publication)["ma_7"] == "bullish"


def test_overlap_reports_raw_n_and_non_overlapping_episodes() -> None:
    rows = [
        _row(card_id=f"c{index}", status="target_hit", publish_index=100 + index, as_of=f"2026-03-{index + 2:02d}")
        for index in range(5)
    ]
    diagnosis = diagnose_feed(rows, diagnosis_as_of="2026-03-30")
    assert diagnosis["overlap"]["closedOperable"] == 5
    assert diagnosis["overlap"]["overlappingClosedOperable"] == 4
    assert diagnosis["overlap"]["nonOverlappingEpisodes"] == 1
    assert diagnosis["overlap"]["independentObservations"] is False
    direction = diagnosis["byDirection"]["bullish"]
    assert direction["n"] == 5
    assert direction["overlap"]["closedOperable"] == 5
    assert direction["overlap"]["nonOverlappingEpisodes"] == 1
    assert direction["overlap"]["independentObservations"] is False
    family = diagnosis["byFamily"]["ma_7"]["alignedWithDirection"]
    assert family["overlap"]["closedOperable"] == 5
    assert family["overlap"]["nonOverlappingEpisodes"] == 1
    regime = diagnosis["byRegime"]["trend_up"]
    assert regime["overlap"]["nonOverlappingEpisodes"] == 1
    instrument = diagnosis["byInstrument"]["bbva"]
    assert instrument["overlap"]["closedOperable"] == 5
    horizon = diagnosis["byTimeframe"]["1d"]
    assert horizon["overlap"]["nonOverlappingEpisodes"] == 1


def test_same_ledger_and_as_of_reproduce_the_same_diagnosis() -> None:
    rows = [
        _row(card_id="hit", status="target_hit", publish_index=10),
        _row(card_id="miss", status="invalidated", publish_index=40, direction="bearish", family_vote="bearish"),
    ]
    first = diagnose_feed(rows, diagnosis_as_of=AS_OF.replace(day=20))
    second = diagnose_feed(list(reversed(rows)), diagnosis_as_of="2026-03-20")
    # El hash incluye el orden de cardIds en cubos; se ordenan. n y coverage deben coincidir.
    assert first["coverage"] == second["coverage"]
    assert first["technical"] == second["technical"]
    assert first["artifactHash"] == second["artifactHash"]


def test_diagnosis_does_not_mutate_the_ledger_or_scorecard_inputs() -> None:
    rows = [_row(card_id="hit", status="target_hit")]
    original = deepcopy(rows)
    publication = {
        "status": "in_progress",
        "direction": "bullish",
        "referenceClose": 10.0,
        "invalidation": {"price": 9.0},
        "target1": {"price": 11.0},
    }
    cards = [{"status": "target_hit", "publication": publication, "outcome": {"exitPrice": 11.0}}]
    before = summarize_analysis_scorecard(cards)
    diagnose_feed(rows, diagnosis_as_of="2026-03-20")
    after = summarize_analysis_scorecard(cards)
    assert rows == original
    assert before == after
    diagnosis = diagnose_feed(rows, diagnosis_as_of="2026-03-20")
    assert diagnosis["isolation"]["modifiesPublication"] is False
    assert diagnosis["isolation"]["promotesImprovement"] is False
    assert diagnosis["isolation"]["activationAllowed"] is False


def test_merge_then_as_of_reconstructs_open_window_without_using_updated_at() -> None:
    open_row = _row(card_id="live", status="in_progress", resolved=None)
    closed_row = _row(card_id="live", status="target_hit", resolved="2026-03-10")
    first, _ = merge_feed_snapshot(None, open_row, fed_at="2026-03-03T00:00:00+00:00")
    current, changed = merge_feed_snapshot(first, closed_row, fed_at="2026-03-11T00:00:00+00:00")
    current["updatedAt"] = "2026-12-23T18:00:00+00:00"
    current["fedAt"] = "2026-12-23T18:00:00+00:00"
    early = diagnose_feed([current], diagnosis_as_of="2026-03-05")
    late = diagnose_feed([current], diagnosis_as_of="2026-03-10")
    assert changed is True
    assert current["cardId"] == "live"
    assert current["identityKey"] == first["identityKey"]
    assert [item["status"] for item in current["statusHistory"]] == ["in_progress", "target_hit"]
    assert early["coverage"]["in_progress"] == 1
    assert early["coverage"]["target_hit"] == 0
    assert early["openWindows"]["n"] == 1
    assert early["openWindows"]["cardIds"] == ["live"]
    assert early["technical"]["closedOperable"] == 0
    assert late["coverage"]["target_hit"] == 1
    assert late["openWindows"]["n"] == 0
    assert late["technical"]["targetHit"] == 1


def test_reprocess_does_not_duplicate_history_or_episodes() -> None:
    snapshot = _row(card_id="hit", status="target_hit")
    first, _ = merge_feed_snapshot(None, snapshot, fed_at="2026-03-11T00:00:00+00:00")
    second, changed = merge_feed_snapshot(first, snapshot, fed_at="2026-03-12T00:00:00+00:00")
    diagnosis = diagnose_feed([second], diagnosis_as_of="2026-03-20")
    again = diagnose_feed([second], diagnosis_as_of="2026-03-20")
    assert changed is False
    assert second is first
    assert len(second["statusHistory"]) == 1
    assert diagnosis["n"] == 1
    assert diagnosis["overlap"]["closedOperable"] == 1
    assert diagnosis["overlap"]["nonOverlappingEpisodes"] == 1
    assert diagnosis["artifactHash"] == again["artifactHash"]


def test_closed_outcome_correction_keeps_trace_and_identity() -> None:
    hit = _row(card_id="live", status="target_hit")
    miss = _row(card_id="live", status="invalidated")
    miss["outcomeEvidence"] = "corrected-evidence"
    first, _ = merge_feed_snapshot(None, hit, fed_at="2026-03-11T00:00:00+00:00")
    corrected, changed = merge_feed_snapshot(first, miss, fed_at="2026-03-12T00:00:00+00:00")
    diagnosis = diagnose_feed([corrected], diagnosis_as_of="2026-03-20")
    assert changed is True
    assert corrected["cardId"] == "live"
    assert corrected["identityKey"] == first["identityKey"]
    assert corrected["corrected"] is True
    assert corrected["previousStatus"] == "target_hit"
    assert [item["reason"] for item in corrected["statusHistory"]] == ["feed", "correction"]
    assert corrected["statusHistory"][-1]["previousStatus"] == "target_hit"
    assert corrected["statusHistory"][-1]["outcomeEvidence"] == "corrected-evidence"
    assert diagnosis["technical"]["invalidated"] == 1
    assert diagnosis["technical"]["targetHit"] == 0
    assert diagnosis["n"] == 1


def test_evidence_change_on_closed_card_is_not_dropped() -> None:
    first_row = _row(card_id="live", status="target_hit")
    second_row = _row(card_id="live", status="target_hit")
    second_row["outcomeEvidence"] = "revised-evidence"
    first, _ = merge_feed_snapshot(None, first_row, fed_at="2026-03-11T00:00:00+00:00")
    merged, changed = merge_feed_snapshot(first, second_row, fed_at="2026-03-12T00:00:00+00:00")
    assert changed is True
    assert merged["outcomeEvidence"] == "revised-evidence"
    assert merged["statusHistory"][-1]["reason"] == "correction"


def test_resolution_date_gap_is_listed_apart_from_open_windows() -> None:
    gap = _row(card_id="gap-close", status="target_hit", resolved=None)
    open_row = _row(card_id="open", status="in_progress", resolved=None, publish_index=2)
    diagnosis = diagnose_feed([gap, open_row], diagnosis_as_of="2026-03-20")
    assert diagnosis["resolutionDateGaps"]["n"] == 1
    assert diagnosis["resolutionDateGaps"]["cardIds"] == ["gap-close"]
    assert diagnosis["openWindows"]["cardIds"] == ["open"]
    assert diagnosis["technical"]["closedOperable"] == 0
    assert diagnosis["technical"]["targetHit"] == 0
    assert diagnosis["roles"]["technical_miss"] == 0


def test_coverage_keeps_zero_counts_for_unseen_statuses() -> None:
    diagnosis = diagnose_feed(
        [_row(card_id="open", status="in_progress", resolved=None)],
        diagnosis_as_of="2026-03-20",
    )
    for status in FEED_STATUSES:
        assert status in diagnosis["coverage"]
    assert diagnosis["coverage"]["neutral"] == 0
    assert diagnosis["coverage"]["unmeasured"] == 0

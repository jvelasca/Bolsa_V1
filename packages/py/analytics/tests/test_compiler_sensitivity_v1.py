"""Fase diagnóstica ADR-059.2: sensibilidad y trazabilidad del compilador."""

from __future__ import annotations

import random
from datetime import date, timedelta
from typing import Any

import pytest

from bolsa_analytics.analysis.card_v1 import ANALYSIS_ENGINE_VERSION, INDICATOR_PACK_ID
from bolsa_analytics.analysis.compiler_sensitivity_v1 import (
    COMPILER_SENSITIVITY_VERSION,
    DIAGNOSTIC_CRITERIA,
    LEVER_GATE_VERSION,
    MIN_DECISION_CHANGE_FRACTION,
    SENSITIVITY_CLASSES,
    assert_baseline_equivalence,
    assess_lever_evidence,
    classify_card_sensitivity,
    enumerate_parameter_space,
    enumerate_registered_configs,
    evaluate_window_sensitivity,
    filter_preregistrable_candidates,
    predeclared_combination_specs,
)
from bolsa_analytics.analysis.experimental_v1 import (
    BASELINE_CONFIG,
    EXPERIMENT_ENGINE_VERSION,
    build_experimental_card,
    experiment_config_hash,
    experimental_identity,
    normalize_experiment_config,
)
from bolsa_analytics.indicators.compute import OhlcvBar


def _walk_bars(seed: int, count: int = 140) -> list[OhlcvBar]:
    rng = random.Random(seed)
    bars: list[OhlcvBar] = []
    day = date(2024, 1, 2)
    price = 100.0
    for index in range(count):
        while day.weekday() >= 5:
            day += timedelta(days=1)
        close = max(1.0, price + rng.uniform(-1.2, 1.1))
        open_ = price
        high = max(open_, close) + rng.uniform(0.0, 0.8)
        low = min(open_, close) - rng.uniform(0.0, 0.8)
        bars.append(
            OhlcvBar(
                timestamp=f"{day.isoformat()}T00:00:00Z",
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=1000 + index,
            )
        )
        price = close
        day += timedelta(days=1)
    return bars


def _flat_bars(count: int = 90, price: float = 100.0) -> list[OhlcvBar]:
    bars: list[OhlcvBar] = []
    day = date(2024, 1, 2)
    for index in range(count):
        while day.weekday() >= 5:
            day += timedelta(days=1)
        bars.append(
            OhlcvBar(
                timestamp=f"{day.isoformat()}T00:00:00Z",
                open=price,
                high=price,
                low=price,
                close=price,
                volume=1000 + index,
            )
        )
        day += timedelta(days=1)
    return bars


def test_registry_enumeration_covers_declared_space_without_invalid_values() -> None:
    space = enumerate_parameter_space()
    predeclared = predeclared_combination_specs()
    registered = enumerate_registered_configs()

    assert COMPILER_SENSITIVITY_VERSION == "compiler_sensitivity_v2"
    assert len(space) == 65
    assert len(predeclared) == 13
    assert len(registered) == 52
    assert {spec["parameter"] for spec in space} == {
        "thresholds",
        "familyWeights",
        "indicatorPeriods",
        "packVersion",
    }
    invalid = [spec for spec in space if not spec["valid"]]
    assert invalid == []
    assert all("thresholds:50.0/50.0" != spec["specId"] for spec in space)
    assert all(item["valid"] for item in registered)
    assert any(item["isBaseline"] for item in registered)
    assert any(
        item["parameterKey"] == "predeclaredCombination.pack_v3_rsi_7" for item in registered
    )


def test_diagnostic_criteria_maps_the_five_controls_explicitly() -> None:
    ids = [criterion["id"] for criterion in DIAGNOSTIC_CRITERIA]
    assert ids == [
        "config_to_card_traceability",
        "observable_differences",
        "negative_controls",
        "baseline_comparison",
        "operational_isolation",
    ]
    assert all(criterion["description"] for criterion in DIAGNOSTIC_CRITERIA)
    assert all(criterion["evidenceField"] for criterion in DIAGNOSTIC_CRITERIA)


def test_baseline_equivalence_is_bit_identical_and_classified_identical() -> None:
    bars = _walk_bars(0)[:120]
    assert assert_baseline_equivalence(bars) is True
    assert assert_baseline_equivalence(bars, BASELINE_CONFIG) is True
    result = evaluate_window_sensitivity(bars, BASELINE_CONFIG)
    assert result["classification"] == "identical"
    assert result["traceabilityValid"] is True
    assert result["decisionChanged"] is False
    assert result["indicatorChanged"] is False
    assert result["identityChanged"] is False
    # Un multiplicador 1.0 se normaliza a la línea base y no crea palanca.
    neutral_weight = evaluate_window_sensitivity(
        bars, {**BASELINE_CONFIG, "familyWeights": {"trend": 1.0}}
    )
    assert neutral_weight["classification"] == "identical"
    assert neutral_weight["configHash"] == experiment_config_hash(BASELINE_CONFIG)


def test_threshold_change_reaches_card_and_changes_effective_decision() -> None:
    bars = _walk_bars(0)[:120]
    config = {**BASELINE_CONFIG, "thresholds": [65.0, 35.0]}
    result = evaluate_window_sensitivity(bars, config)
    assert result["classification"] == "effective_decision"
    assert result["traceabilityValid"] is True
    assert result["decisionChanged"] is True
    assert result["directionChanged"] or result["statusChanged"]
    assert result["classification"] in SENSITIVITY_CLASSES
    candidate = build_experimental_card(bars, config)
    assert candidate["thresholds"] == {"bullishMinPct": 65.0, "bearishMaxPct": 35.0}
    assert candidate["experimentConfigHash"] == experiment_config_hash(config)
    assert candidate["engineVersion"] == ANALYSIS_ENGINE_VERSION


def test_family_weight_changes_indicator_percent_and_decision() -> None:
    bars = _walk_bars(4)[:120]
    config = {**BASELINE_CONFIG, "familyWeights": {"trend": 2.0}}
    result = evaluate_window_sensitivity(bars, config)
    assert result["classification"] == "effective_decision"
    assert result["traceabilityValid"] is True
    assert result["percentChanged"] is True
    assert result["decisionChanged"] is True
    candidate = build_experimental_card(bars, config)
    assert candidate["engineVersion"] == EXPERIMENT_ENGINE_VERSION
    assert candidate["indicatorPack"] == f"{INDICATOR_PACK_ID}+experiment_v1"
    assert candidate["experimentConfigHash"] == experiment_config_hash(config)


def test_indicator_period_changes_vote_key_and_stays_indicator_only() -> None:
    bars = _walk_bars(0)[:90]
    config = {**BASELINE_CONFIG, "indicatorPeriods": {"rsi": 7}}
    result = evaluate_window_sensitivity(bars, config)
    assert result["classification"] == "indicator_only"
    assert result["traceabilityValid"] is True
    assert result["votesChanged"] is True
    assert result["decisionChanged"] is False
    candidate = build_experimental_card(bars, config)
    rsi_votes = [
        vote for vote in candidate["indicatorVotes"] if str(vote["key"]).startswith("rsi_")
    ]
    assert [vote["key"] for vote in rsi_votes] == ["rsi_7"]
    assert rsi_votes[0]["label"] == "RSI (7)"


def test_pack_v3_is_identity_only_on_non_flat_and_changes_rsi_rule_on_flat() -> None:
    non_flat = _walk_bars(0)[:90]
    config = {**BASELINE_CONFIG, "packVersion": "analysis_pack_v3"}
    non_flat_result = evaluate_window_sensitivity(non_flat, config)
    assert non_flat_result["classification"] == "identity_only"
    assert non_flat_result["traceabilityValid"] is True
    assert non_flat_result["identityChanged"] is True
    assert non_flat_result["indicatorChanged"] is False

    flat = _flat_bars()
    flat_result = evaluate_window_sensitivity(flat, config)
    assert flat_result["classification"] == "indicator_only"
    assert flat_result["traceabilityValid"] is True
    assert flat_result["votesChanged"] is True
    baseline_card = build_experimental_card(flat, BASELINE_CONFIG)
    candidate_card = build_experimental_card(flat, config)
    baseline_rsi = next(
        vote for vote in baseline_card["indicatorVotes"] if vote["key"].startswith("rsi_")
    )
    candidate_rsi = next(
        vote for vote in candidate_card["indicatorVotes"] if vote["key"].startswith("rsi_")
    )
    assert baseline_rsi["value"] == 100.0
    assert candidate_rsi["value"] == 50.0
    assert candidate_card["indicatorPack"] == "analysis_pack_v3"


def test_wrapper_ignoring_parameter_is_not_reported_as_a_lever() -> None:
    bars = _walk_bars(0)[:90]
    baseline_card = build_experimental_card(bars, BASELINE_CONFIG)
    config = {**BASELINE_CONFIG, "familyWeights": {"trend": 2.0}}
    identity = experimental_identity(config)
    stamped_only = {
        **baseline_card,
        "engineVersion": identity["engineVersion"],
        "indicatorPack": identity["indicatorPack"],
        "experimentConfigHash": identity["configHash"],
    }
    ignored = classify_card_sensitivity(baseline_card, stamped_only, config)
    assert ignored["classification"] == "identity_only"
    assert ignored["decisionChanged"] is False
    assert ignored["traceabilityValid"] is True

    period_config = {**BASELINE_CONFIG, "indicatorPeriods": {"rsi": 7}}
    period_identity = experimental_identity(period_config)
    ignored_period = classify_card_sensitivity(
        baseline_card,
        {
            **stamped_only,
            "engineVersion": period_identity["engineVersion"],
            "indicatorPack": period_identity["indicatorPack"],
            "experimentConfigHash": period_identity["configHash"],
        },
        period_config,
    )
    assert ignored_period["classification"] == "traceability_error"
    assert any("rsi_7" in error for error in ignored_period["traceabilityErrors"])


def test_forbidden_or_unknown_parameters_remain_rejected() -> None:
    bars = _walk_bars(0)[:90]
    for bad in (
        {"target1": 1},
        {"windowBars": 10},
        {"thresholds": [50.0, 50.0]},
        {"familyWeights": {"momentum": 3.0}},
        {"indicatorPeriods": {"rsi": 5}},
        {"packVersion": "analysis_pack_v4"},
    ):
        with pytest.raises(ValueError):
            normalize_experiment_config(bad)
        with pytest.raises(ValueError):
            evaluate_window_sensitivity(bars, bad)


def test_lever_gate_rejects_inert_and_vote_only_candidates() -> None:
    effective_window = _walk_bars(0)[:120]
    vote_only_window = _walk_bars(0)[:90]
    non_flat_window = _walk_bars(0)[:90]
    threshold_config = {**BASELINE_CONFIG, "thresholds": [65.0, 35.0]}
    rsi_config = {**BASELINE_CONFIG, "indicatorPeriods": {"rsi": 7}}
    pack_config = {**BASELINE_CONFIG, "packVersion": "analysis_pack_v3"}

    effective = assess_lever_evidence(BASELINE_CONFIG, threshold_config, [effective_window])
    assert effective["gateVersion"] == LEVER_GATE_VERSION
    assert effective["classification"] == "effective_lever"
    assert effective["leverEligible"] is True
    assert effective["preregistrable"] is True
    assert effective["thresholds"]["minDecisionChangeFraction"] == MIN_DECISION_CHANGE_FRACTION

    vote_only = assess_lever_evidence(BASELINE_CONFIG, rsi_config, [vote_only_window])
    assert vote_only["classification"] == "vote_only"
    assert vote_only["leverEligible"] is False
    assert vote_only["fractions"]["votesChanged"] > 0.0
    assert vote_only["fractions"]["percentChanged"] == 0.0

    inert_pack = assess_lever_evidence(BASELINE_CONFIG, pack_config, [non_flat_window])
    assert inert_pack["classification"] == "inert"
    assert inert_pack["leverEligible"] is False

    baseline = assess_lever_evidence(BASELINE_CONFIG, BASELINE_CONFIG, [effective_window])
    assert baseline["classification"] == "inert"
    assert baseline["counts"]["identical"] == 1
    assert baseline["leverEligible"] is False

    insufficient = assess_lever_evidence(BASELINE_CONFIG, threshold_config, [])
    assert insufficient["classification"] == "insufficient_sample"
    assert insufficient["leverEligible"] is False


def test_filter_preregistrable_candidates_keeps_only_effective_levers() -> None:
    windows = [_walk_bars(0)[:120]]
    threshold_hypothesis: dict[str, Any] = {
        "hypothesisId": "hyp-test",
        "proposedChange": {**BASELINE_CONFIG, "thresholds": [65.0, 35.0]},
    }
    rsi_config = {**BASELINE_CONFIG, "indicatorPeriods": {"rsi": 7}}
    pack_config = {**BASELINE_CONFIG, "packVersion": "analysis_pack_v3"}
    filtered = filter_preregistrable_candidates(
        BASELINE_CONFIG,
        [threshold_hypothesis, rsi_config, pack_config],
        windows,
    )
    assert filtered["acceptedCount"] == 1
    assert filtered["rejectedCount"] == 2
    assert filtered["accepted"][0]["hypothesisId"] == "hyp-test"
    assert filtered["assessments"][0]["leverEligible"] is True
    assert filtered["assessments"][1]["classification"] in {"vote_only", "indicator_only"}
    assert filtered["assessments"][2]["classification"] == "inert"

"""Validación independiente de palancas ADR-059.2: contrato derivado del eje."""

from __future__ import annotations

import random
from copy import deepcopy
from datetime import date, timedelta
from typing import Any

from bolsa_analytics.analysis.card_v1 import ANALYSIS_ENGINE_VERSION
from bolsa_analytics.analysis.compiler_sensitivity_v1 import assert_baseline_equivalence
from bolsa_analytics.analysis.experimental_v1 import (
    BASELINE_CONFIG,
    EXPERIMENT_ENGINE_VERSION,
    build_experimental_card,
)
from bolsa_analytics.analysis.lever_validation_v1 import (
    VERDICT_COLLATERAL,
    VERDICT_IDENTICAL,
    VERDICT_TARGET,
    VERDICT_TRACEABILITY,
    declared_effect_for_config,
    validate_lever_cards,
    validate_lever_window,
)
from bolsa_analytics.indicators.compute import OhlcvBar


def _bars(seed: int = 0, count: int = 120) -> list[OhlcvBar]:
    rng = random.Random(seed)
    bars: list[OhlcvBar] = []
    day = date(2024, 1, 2)
    price = 100.0
    for index in range(count):
        while day.weekday() >= 5:
            day += timedelta(days=1)
        close = max(1.0, price + rng.uniform(-2.0, 2.0))
        open_ = price
        high = max(open_, close) + rng.uniform(0.0, 1.0)
        low = min(open_, close) - rng.uniform(0.0, 1.0)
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


def test_declared_effect_preserves_only_the_declared_axis_and_expected_identity() -> None:
    thresholds = declared_effect_for_config(
        {**BASELINE_CONFIG, "thresholds": [65.0, 35.0]}
    )
    assert thresholds["axis"] == "thresholds"
    assert thresholds["targetFields"] == ["direction", "status"]
    assert thresholds["allowedAlwaysFields"] == ["thresholds"]
    assert "mediasMovilesPct" in thresholds["invariantFields"]
    assert "indicadoresTecnicosPct" in thresholds["invariantFields"]
    assert "maVotes" in thresholds["invariantFields"]
    assert "indicatorVotes" in thresholds["invariantFields"]
    assert thresholds["expectedIdentity"]["engineVersion"] == ANALYSIS_ENGINE_VERSION

    weights_ma = declared_effect_for_config(
        {**BASELINE_CONFIG, "familyWeights": {"ma_7": 2.0}}
    )
    assert weights_ma["axis"] == "family_weights"
    assert weights_ma["targetFields"] == ["mediasMovilesPct"]
    assert "indicadoresTecnicosPct" in weights_ma["invariantFields"]
    assert "maVotes" in weights_ma["invariantFields"]
    assert weights_ma["expectedIdentity"]["engineVersion"] == EXPERIMENT_ENGINE_VERSION

    weights_indicator = declared_effect_for_config(
        {**BASELINE_CONFIG, "familyWeights": {"cycles": 2.0}}
    )
    assert weights_indicator["targetFields"] == ["indicadoresTecnicosPct"]
    assert "mediasMovilesPct" in weights_indicator["invariantFields"]

    periods = declared_effect_for_config(
        {**BASELINE_CONFIG, "indicatorPeriods": {"cmo": 14}}
    )
    assert periods["axis"] == "indicator_periods"
    assert periods["targetVotePrefixes"] == ["cmo"]
    assert "indicatorVotes" in periods["allowedAlwaysFields"]
    assert "indicadoresTecnicosPct" in periods["allowedAlwaysFields"]
    assert "mediasMovilesPct" in periods["invariantFields"]
    assert "maVotes" in periods["invariantFields"]

    pack = declared_effect_for_config(
        {**BASELINE_CONFIG, "packVersion": "analysis_pack_v3"}
    )
    assert pack["axis"] == "pack_version"
    assert pack["targetFields"] == ["indicadoresTecnicosPct", "indicatorVotes"]
    assert pack["expectedIdentity"]["indicatorPack"] == "analysis_pack_v3"
    assert "mediasMovilesPct" in pack["invariantFields"]
    assert "maVotes" in pack["invariantFields"]

    baseline = declared_effect_for_config(dict(BASELINE_CONFIG))
    assert baseline["axis"] == "baseline"
    assert baseline["targetFields"] == []
    assert baseline["components"] == []


def test_validate_lever_window_observes_target_effect_without_collateral() -> None:
    bars = _bars(0)
    assert assert_baseline_equivalence(bars) is True

    baseline_result = validate_lever_window(bars, BASELINE_CONFIG)
    assert baseline_result["axis"] == "baseline"
    assert baseline_result["verdict"] == VERDICT_IDENTICAL
    assert baseline_result["targetEffectObserved"] is False
    assert baseline_result["collateralFields"] == []
    assert baseline_result["traceabilityErrors"] == []

    thresholds = validate_lever_window(
        bars, {**BASELINE_CONFIG, "thresholds": [65.0, 35.0]}
    )
    assert thresholds["verdict"] == VERDICT_TARGET
    assert thresholds["targetEffectObserved"] is True
    assert thresholds["targetEvidence"]["thresholdsDecision"] is True
    assert thresholds["collateralFields"] == []
    assert thresholds["traceabilityErrors"] == []

    weights_indicator = validate_lever_window(
        bars, {**BASELINE_CONFIG, "familyWeights": {"cycles": 2.0}}
    )
    assert weights_indicator["verdict"] == VERDICT_TARGET
    assert weights_indicator["targetEvidence"]["familyWeightIndicatorsPct"] is True
    assert weights_indicator["targetEvidence"]["familyWeightMediasPct"] is False
    assert "mediasMovilesPct" not in weights_indicator["changedFields"]
    assert weights_indicator["collateralFields"] == []

    weights_ma = validate_lever_window(
        bars, {**BASELINE_CONFIG, "familyWeights": {"ma_7": 2.0}}
    )
    assert weights_ma["verdict"] == VERDICT_TARGET
    assert weights_ma["targetEvidence"]["familyWeightMediasPct"] is True
    assert weights_ma["targetEvidence"]["familyWeightIndicatorsPct"] is False
    assert "indicadoresTecnicosPct" not in weights_ma["changedFields"]
    assert weights_ma["collateralFields"] == []

    periods = validate_lever_window(
        bars, {**BASELINE_CONFIG, "indicatorPeriods": {"cmo": 14}}
    )
    assert periods["verdict"] == VERDICT_TARGET
    assert periods["targetEvidence"]["indicatorVotesTarget"] is True
    assert "maVotes" not in periods["changedFields"]
    assert "mediasMovilesPct" not in periods["changedFields"]
    assert periods["collateralFields"] == []


def _cards_for(
    bars: list[OhlcvBar],
    config: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    baseline_card = build_experimental_card(bars, BASELINE_CONFIG)
    candidate_card = build_experimental_card(bars, config)
    return baseline_card, candidate_card


def test_validate_lever_cards_detects_collateral_on_invariant_percentage() -> None:
    bars = _bars(0)
    config = {**BASELINE_CONFIG, "familyWeights": {"cycles": 2.0}}
    baseline_card, candidate_card = _cards_for(bars, config)
    tampered = deepcopy(candidate_card)
    tampered["mediasMovilesPct"] = float(tampered["mediasMovilesPct"] or 0.0) + 1.25
    result = validate_lever_cards(baseline_card, tampered, config)
    assert result["verdict"] == VERDICT_COLLATERAL
    assert "mediasMovilesPct" in result["collateralFields"]
    assert result["traceabilityErrors"] == []


def test_validate_lever_cards_detects_collateral_in_non_target_indicator_vote() -> None:
    bars = _bars(0)
    config = {**BASELINE_CONFIG, "indicatorPeriods": {"cmo": 14}}
    baseline_card, candidate_card = _cards_for(bars, config)
    tampered = deepcopy(candidate_card)
    for vote in tampered["indicatorVotes"]:
        if str(vote.get("key")) == "macd":
            vote["vote"] = "bullish" if vote.get("vote") != "bullish" else "bearish"
            break
    result = validate_lever_cards(baseline_card, tampered, config)
    assert result["verdict"] == VERDICT_COLLATERAL
    assert "indicatorVotes" in result["collateralFields"]
    assert result["targetEvidence"]["indicatorVotesTarget"] is True
    assert result["traceabilityErrors"] == []


def test_validate_lever_cards_detects_collateral_derived_field_without_decision_change() -> None:
    bars = _bars(0)
    config = {**BASELINE_CONFIG, "familyWeights": {"cycles": 2.0}}
    baseline_card, candidate_card = _cards_for(bars, config)
    assert candidate_card["direction"] == baseline_card["direction"]
    assert candidate_card["status"] == baseline_card["status"]
    tampered = deepcopy(candidate_card)
    tampered["gaps"] = [*list(tampered.get("gaps") or []), "efecto colateral simulado"]
    result = validate_lever_cards(baseline_card, tampered, config)
    assert result["verdict"] == VERDICT_COLLATERAL
    assert "gaps" in result["collateralFields"]
    assert result["traceabilityErrors"] == []


def test_validate_lever_cards_detects_traceability_error() -> None:
    bars = _bars(0)
    config = {**BASELINE_CONFIG, "thresholds": [65.0, 35.0]}
    baseline_card, candidate_card = _cards_for(bars, config)
    tampered = deepcopy(candidate_card)
    tampered["experimentConfigHash"] = "hash-incoherente"
    result = validate_lever_cards(baseline_card, tampered, config)
    assert result["verdict"] == VERDICT_TRACEABILITY
    assert result["traceabilityErrors"]
    assert any("experimentConfigHash" in error for error in result["traceabilityErrors"])

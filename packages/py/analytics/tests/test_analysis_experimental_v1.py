"""Catálogo experimental ADR-059.2: parámetros, identidad y compilador.

La línea base debe ser idéntica a la ficha congelada v2; cualquier cambio de
pack, pesos o periodos usa identidad experimental propia y nunca se etiqueta
como ``analysis_engine_v2``.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from bolsa_analytics.analysis.card_v1 import (
    ANALYSIS_ENGINE_VERSION,
    INDICATOR_PACK_ID,
    build_technical_analysis_card,
)
from bolsa_analytics.analysis.experimental_v1 import (
    BASELINE_CONFIG,
    EXPERIMENT_ENGINE_VERSION,
    EXPERIMENT_PARAMETER_REGISTRY,
    PARAMETER_REGISTRY,
    build_experimental_card,
    experiment_config_hash,
    experimental_identity,
    is_baseline_config,
    normalize_experiment_config,
    weighted_family_percent,
)
from bolsa_analytics.analysis.votes_v1 import compute_analysis_votes
from bolsa_analytics.indicators.compute import OhlcvBar


def _bars(count: int = 140, *, start_price: float = 100.0, step: float = 0.35) -> list[OhlcvBar]:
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


def test_registry_publishes_frozen_contract_and_predeclared_combinations() -> None:
    assert EXPERIMENT_PARAMETER_REGISTRY is PARAMETER_REGISTRY
    frozen = PARAMETER_REGISTRY["frozenContract"]
    assert frozen["engineVersion"] == ANALYSIS_ENGINE_VERSION
    assert frozen["indicatorPack"] == INDICATOR_PACK_ID
    assert frozen["windowBars"] == 20
    assert "T1/T2" in frozen["targets"]
    combinations = PARAMETER_REGISTRY["predeclaredCombinations"]
    assert "baseline_v2" in combinations
    assert "pack_v3" in combinations
    for name, config in combinations.items():
        normalized = normalize_experiment_config(config)
        assert normalized == config, name


def test_registry_declared_values_are_valid_and_equal_thresholds_are_not_declared() -> None:
    parameters = PARAMETER_REGISTRY["parameters"]
    declared_thresholds = [tuple(pair) for pair in parameters["thresholds"]["values"]]
    assert (50.0, 50.0) not in declared_thresholds
    for pair in declared_thresholds:
        normalized = normalize_experiment_config(
            {**BASELINE_CONFIG, "thresholds": [pair[0], pair[1]]}
        )
        assert normalized["thresholds"] == [float(pair[0]), float(pair[1])]
    for group in parameters["familyWeights"]["groups"]:
        for multiplier in parameters["familyWeights"]["allowedMultipliers"]:
            normalize_experiment_config(
                {**BASELINE_CONFIG, "familyWeights": {group: float(multiplier)}}
            )
    for indicator in ("rsi", "williamsR", "cmo"):
        for period in parameters["indicatorPeriods"][indicator]:
            normalize_experiment_config(
                {**BASELINE_CONFIG, "indicatorPeriods": {indicator: int(period)}}
            )
    for pack in parameters["packVersion"]["values"]:
        normalize_experiment_config({**BASELINE_CONFIG, "packVersion": str(pack)})
    with pytest.raises(ValueError, match="thresholds no predeclarado"):
        normalize_experiment_config({**BASELINE_CONFIG, "thresholds": [50.0, 50.0]})


def test_baseline_config_is_bit_identical_to_frozen_v2_card() -> None:
    bars = _bars(130)
    baseline = build_experimental_card(bars, BASELINE_CONFIG)
    frozen = build_technical_analysis_card(bars)
    assert is_baseline_config(BASELINE_CONFIG)
    assert baseline == frozen
    assert baseline["engineVersion"] == ANALYSIS_ENGINE_VERSION


def test_forbidden_or_unknown_measurement_parameters_are_rejected() -> None:
    for bad in (
        {"target1": 1},
        {"target2": 2},
        {"windowBars": 10},
        {"measurementContract": "otro"},
        {"unknown": 1},
        {"thresholds": [90.0, 10.0]},
        {"thresholds": [40.0, 60.0]},
        {"familyWeights": {"inexistente": 1.5}},
        {"familyWeights": {"trend": 3.0}},
        {"indicatorPeriods": {"rsi": 5}},
        {"indicatorPeriods": {"macd": 12}},
        {"packVersion": "analysis_pack_v4"},
    ):
        with pytest.raises(ValueError):
            normalize_experiment_config(bad)


def test_identity_separates_weights_periods_and_pack_from_engine_v2() -> None:
    assert experimental_identity(BASELINE_CONFIG)["engineVersion"] == ANALYSIS_ENGINE_VERSION
    assert normalized_identity_hash(BASELINE_CONFIG) == experiment_config_hash(BASELINE_CONFIG)

    threshold_only = {**BASELINE_CONFIG, "thresholds": [55.0, 45.0]}
    threshold_identity = experimental_identity(threshold_only)
    assert threshold_identity["engineVersion"] == ANALYSIS_ENGINE_VERSION
    assert threshold_identity["configHash"] != experiment_config_hash(BASELINE_CONFIG)

    for config in (
        {**BASELINE_CONFIG, "familyWeights": {"trend": 1.5}},
        {**BASELINE_CONFIG, "indicatorPeriods": {"rsi": 7}},
        {**BASELINE_CONFIG, "packVersion": "analysis_pack_v3"},
    ):
        identity = experimental_identity(config)
        assert identity["engineVersion"] == EXPERIMENT_ENGINE_VERSION
        assert identity["engineVersion"] != ANALYSIS_ENGINE_VERSION
        assert identity["configHash"] == experiment_config_hash(config)


def normalized_identity_hash(config: dict[str, Any]) -> str:
    return experiment_config_hash(config)


def test_experimental_card_uses_own_identity_and_detects_differences() -> None:
    bars = _bars(130)
    baseline = build_experimental_card(bars, BASELINE_CONFIG)
    weighted = build_experimental_card(
        bars,
        {**BASELINE_CONFIG, "familyWeights": {"trend": 1.5}},
    )
    assert weighted["engineVersion"] == EXPERIMENT_ENGINE_VERSION
    assert weighted["engineVersion"] != ANALYSIS_ENGINE_VERSION
    assert weighted["indicatorPack"] != INDICATOR_PACK_ID
    assert weighted["experimentConfigHash"] == experiment_config_hash(
        {**BASELINE_CONFIG, "familyWeights": {"trend": 1.5}}
    )
    assert weighted["windowBars"] == 20
    assert weighted["thresholds"] == baseline["thresholds"]

    pack_v3 = build_experimental_card(
        bars,
        {**BASELINE_CONFIG, "packVersion": "analysis_pack_v3"},
    )
    assert pack_v3["engineVersion"] == EXPERIMENT_ENGINE_VERSION
    assert pack_v3["indicatorPack"] == "analysis_pack_v3"
    # El hashes de configuración no colisionan entre experimentos distintos.
    assert weighted["experimentConfigHash"] != pack_v3["experimentConfigHash"]


def test_weighted_family_percent_declares_missing_votes_as_gaps() -> None:
    bars = _bars(130)
    ma_votes, indicator_votes, _ = compute_analysis_votes(bars)
    assert weighted_family_percent(ma_votes, {"trend": 1.5}) is not None
    assert weighted_family_percent(ma_votes, None) is not None
    assert weighted_family_percent([], {"trend": 1.5}) is None
    assert weighted_family_percent(indicator_votes, {"momentum": 0.75}) is not None

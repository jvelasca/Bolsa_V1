from __future__ import annotations

import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bolsa_analytics.analysis.experimental_v1 import (  # noqa: E402
    BASELINE_CONFIG,
    experiment_config_hash,
    normalize_experiment_config,
)
from bolsa_analytics.indicators.compute import OhlcvBar  # noqa: E402
from tools.adr059_2_demo_empirical import lever_validation as tool  # noqa: E402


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


def test_reference_v2_loads_the_44_effective_levers_and_8_non_effective_controls() -> None:
    reference = tool.load_reference_levers()
    assert reference["artifactHash"] == tool.EXPECTED_REFERENCE_HASH
    assert reference["sensitivityVersion"] == "compiler_sensitivity_v2"
    assert reference["parameterRegistryVersion"] == "experiment_parameter_registry_v2"
    assert reference["cycles"] == [1, 2, 3]
    assert len(reference["levers"]) == 44
    assert len(reference["negativeControls"]) == 8
    assert len(reference["effectiveLeverConfigHashes"]) == 44

    lever_hashes = {item["configHash"] for item in reference["levers"]}
    control_hashes = {item["configHash"] for item in reference["negativeControls"]}
    assert lever_hashes.isdisjoint(control_hashes)
    assert set(reference["effectiveLeverConfigHashes"]) == lever_hashes
    baseline_control = next(
        item for item in reference["negativeControls"] if item["isBaseline"]
    )
    assert baseline_control["configHash"] == experiment_config_hash(BASELINE_CONFIG)
    assert all(set(item["v2ByCycle"]) == {"1", "2", "3"} for item in reference["levers"])
    axes = {"thresholds": 0, "family_weights": 0, "indicator_periods": 0}
    for item in reference["levers"]:
        normalized = normalize_experiment_config(dict(item["config"]))
        assert experiment_config_hash(normalized) == item["configHash"]
        axis = tool.declared_effect_for_config(normalized)["axis"]
        if axis in axes:
            axes[axis] += 1
    assert axes == {"thresholds": 2, "family_weights": 38, "indicator_periods": 4}
    williams_21 = next(
        item
        for item in reference["levers"]
        if item["parameterKey"] == "indicatorPeriods.williamsR"
        and item["config"]["indicatorPeriods"].get("williamsR") == 21
    )
    assert williams_21["v2ByCycle"]["3"]["leverClassification"] == "indicator_only"
    assert williams_21["v2ByCycle"]["1"]["leverClassification"] == "effective_lever"


def test_tool_is_read_only_and_governance_flags_remain_blocked() -> None:
    flags = tool.isolation_flags()
    assert flags["readOnly"] is True
    assert flags["usedHoldout"] is False
    assert flags["holdoutBarsParsed"] is False
    assert flags["holdoutBarsLoaded"] == 0
    assert flags["networkUsed"] is False
    assert flags["writesLiveLedger"] is False
    assert flags["writesDatabase"] is False
    assert flags["mutatesCompiler"] is False
    assert flags["mutatesOperationalProfile"] is False
    assert flags["activationAllowed"] is False
    assert flags["improvementDemonstrated"] is False
    assert flags["profilesPromoted"] == 0
    assert flags["ackEmitted"] == 0
    assert tool.DEFAULT_OUTPUT.name == "lever-validation.json"
    assert tool.DEFAULT_OUTPUT.parent.name == "adr059-2-lever-validation-v1-2026-12-28"


def test_asset_worker_is_deterministic_and_reproduces_a_subset_without_holdout() -> None:
    bars = _bars(0)
    baseline_hash = experiment_config_hash(BASELINE_CONFIG)
    threshold_config = normalize_experiment_config(
        {**BASELINE_CONFIG, "thresholds": [65.0, 35.0]}
    )
    threshold_hash = experiment_config_hash(threshold_config)
    weights_config = normalize_experiment_config(
        {**BASELINE_CONFIG, "familyWeights": {"cycles": 2.0}}
    )
    weights_hash = experiment_config_hash(weights_config)
    pack_config = normalize_experiment_config(
        {**BASELINE_CONFIG, "packVersion": "analysis_pack_v3"}
    )
    pack_hash = experiment_config_hash(pack_config)
    last_date = bars[-1].timestamp[:10]
    payload: dict[str, Any] = {
        "asset": "AAA",
        "bars": bars,
        "startDate": last_date,
        "endDate": last_date,
        "baselineConfigHash": baseline_hash,
        "configs": [
            {"configHash": baseline_hash, "config": BASELINE_CONFIG},
            {"configHash": threshold_hash, "config": threshold_config},
            {"configHash": weights_hash, "config": weights_config},
            {"configHash": pack_hash, "config": pack_config},
        ],
    }
    first = tool.evaluate_asset_configs(payload)
    second = tool.evaluate_asset_configs(payload)
    assert first == second
    assert first["windowsEvaluated"] == 1
    assert first["baselineEquivalenceChecked"] == 1
    assert first["baselineEquivalenceOk"] is True
    baseline_state = first["states"][baseline_hash]
    threshold_state = first["states"][threshold_hash]
    weights_state = first["states"][weights_hash]
    assert baseline_state["classificationCounts"]["identical"] == 1
    assert baseline_state["verdictCounts"]["identical"] == 1
    assert baseline_state["traceabilityErrors"] == 0
    assert threshold_state["classificationCounts"]["effective_decision"] == 1
    assert threshold_state["targetEffectWindows"] == 1
    assert threshold_state["verdictCounts"]["efecto_objetivo"] == 1
    assert threshold_state["collateralWindows"] == 0
    assert threshold_state["traceabilityErrors"] == 0
    assert weights_state["targetEffectWindows"] == 1
    assert weights_state["verdictCounts"]["efecto_objetivo"] == 1
    assert weights_state["collateralWindows"] == 0
    assert weights_state["traceabilityErrors"] == 0
    pack_state = first["states"][pack_hash]
    assert pack_state["classificationCounts"]["identity_only"] == 1
    assert pack_state["targetEffectWindows"] == 0
    assert pack_state["verdictCounts"]["sin_efecto"] == 1
    assert pack_state["collateralWindows"] == 0
    assert pack_state["traceabilityErrors"] == 0
    serialized = json.dumps(first, sort_keys=True)
    assert serialized == json.dumps(second, sort_keys=True)

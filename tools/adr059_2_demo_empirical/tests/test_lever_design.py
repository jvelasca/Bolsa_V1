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
from bolsa_analytics.analysis.lever_design_v1 import (  # noqa: E402
    LEVER_DESIGN_VERSION,
    structural_group,
)
from bolsa_analytics.indicators.compute import OhlcvBar  # noqa: E402
from tools.adr059_2_demo_empirical import lever_design as tool  # noqa: E402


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


def test_references_load_44_validated_levers_and_v2_sensitivity() -> None:
    validation = tool.load_validation_reference()
    assert validation["artifactHash"] == tool.EXPECTED_VALIDATION_HASH
    assert validation["validationVersion"] == "lever_validation_v1"
    assert validation["cycleWindows"] == {1: 963, 2: 963, 3: 963}
    assert len(validation["levers"]) == 44
    assert all(item["validationVerdict"] == "validada" for item in validation["levers"])
    assert all(item["v2EffectiveInSomeCycle"] for item in validation["levers"])
    assert sum(1 for item in validation["levers"] if item["v2EffectiveInAllCycles"]) == 43
    williams_21 = next(
        item
        for item in validation["levers"]
        if item["parameterKey"] == "indicatorPeriods.williamsR"
        and item["config"]["indicatorPeriods"].get("williamsR") == 21
    )
    assert williams_21["configHash"] == (
        "641e32777f71ef954414bdf4616db1138293f576ab85b7162e608efed2fb3d73"
    )
    assert williams_21["v2LeverClassifications"]["3"] == "indicator_only"
    assert williams_21["v2LeverClassifications"]["1"] == "effective_lever"
    assert williams_21["validationVerdict"] == "validada"
    assert williams_21["structuralGroup"] == "indicatorPeriods.williamsR"
    for item in validation["levers"]:
        normalized = normalize_experiment_config(dict(item["config"]))
        assert experiment_config_hash(normalized) == item["configHash"]
        assert item["structuralGroup"] == structural_group(
            item["parameterKey"], normalized
        )
        assert item["referenceDecisionChanged"] > 0
    axes = {"thresholds": 0, "family_weights": 0, "indicator_periods": 0}
    for item in validation["levers"]:
        axis = str((item["declaredEffect"] or {}).get("axis"))
        axes[axis] += 1
    assert axes == {"thresholds": 2, "family_weights": 38, "indicator_periods": 4}

    sensitivity = tool.load_sensitivity_reference()
    assert sensitivity["artifactHash"] == tool.EXPECTED_SENSITIVITY_HASH
    assert sensitivity["sensitivityVersion"] == "compiler_sensitivity_v2"
    assert sensitivity["path"] == (
        "docs/engineering/evidence/adr059-2-compiler-sensitivity-v2-2026-12-28/"
        "compiler-sensitivity.json"
    )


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
    assert tool.DEFAULT_OUTPUT.name == "lever-design.json"
    assert tool.DEFAULT_OUTPUT.parent.name == "adr059-2-lever-design-v1-2026-12-28"
    assert LEVER_DESIGN_VERSION == "lever_design_v1"
    source_files = tool._source_files_digest()
    assert set(source_files) == {
        "packages/py/analytics/src/bolsa_analytics/analysis/lever_design_v1.py",
        "tools/adr059_2_demo_empirical/lever_design.py",
    }
    assert all(len(digest) == 64 for digest in source_files.values())


def test_asset_worker_signature_is_deterministic_and_uses_development_only() -> None:
    bars = _bars(0)
    threshold_config = normalize_experiment_config(
        {**BASELINE_CONFIG, "thresholds": [65.0, 35.0]}
    )
    weights_config = normalize_experiment_config(
        {**BASELINE_CONFIG, "familyWeights": {"cycles": 2.0}}
    )
    threshold_hash = experiment_config_hash(threshold_config)
    weights_hash = experiment_config_hash(weights_config)
    last_date = bars[-1].timestamp[:10]
    payload: dict[str, Any] = {
        "cycle": 1,
        "asset": "AAA",
        "bars": bars,
        "startDate": last_date,
        "endDate": last_date,
        "levers": [
            {"configHash": threshold_hash, "config": threshold_config},
            {"configHash": weights_hash, "config": weights_config},
        ],
    }
    first = tool.evaluate_asset_decision_windows(payload)
    second = tool.evaluate_asset_decision_windows(payload)
    assert first == second
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["windowsEvaluated"] == 1
    assert first["holdoutBarsLoaded"] == 0
    assert set(first["decisionWindows"]) == {threshold_hash, weights_hash}
    threshold_keys = first["decisionWindows"][threshold_hash]
    weights_keys = first["decisionWindows"][weights_hash]
    assert all(key.startswith("c1|AAA|") for key in threshold_keys)
    assert all(key.startswith("c1|AAA|") for key in weights_keys)
    assert len(threshold_keys) == 1
    assert len(weights_keys) <= 1
    assert len(weights_keys) == len(set(weights_keys))

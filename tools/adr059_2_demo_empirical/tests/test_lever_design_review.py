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

from bolsa_analytics.analysis.compiler_sensitivity_v1 import payload_sha256  # noqa: E402
from bolsa_analytics.analysis.experimental_v1 import (  # noqa: E402
    BASELINE_CONFIG,
    experiment_config_hash,
    normalize_experiment_config,
)
from bolsa_analytics.analysis.lever_design_review_v1 import (  # noqa: E402
    LEVER_DESIGN_REVIEW_VERSION,
)
from bolsa_analytics.indicators.compute import OhlcvBar  # noqa: E402
from tools.adr059_2_demo_empirical import lever_design_review as tool  # noqa: E402

THRESHOLDS_REPRESENTATIVE = (
    "49ac785f70d517d87f944a46cce01fff80edc1e22db6ad2bc97f5437d5c1fe5a"
)
WILLIAMS_21 = "641e32777f71ef954414bdf4616db1138293f576ab85b7162e608efed2fb3d73"
CYCLE_REPRESENTATIVE = (
    "8fc9a366f147d4092f7b87c179ec748157358cae0a5e14e089dc70b155ae9d05"
)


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


def test_design_reference_loads_frozen_v1() -> None:
    design = tool.load_design_reference()
    assert design["artifactHash"] == tool.EXPECTED_DESIGN_HASH
    assert design["designVersion"] == "lever_design_v1"
    assert design["cycles"] == [1, 2, 3]
    assert design["leversInDesign"] == 44
    assert len(design["representatives"]) == 28
    assert len(design["hypotheses"]) == 28
    hashes = {item["configHash"] for item in design["representatives"]}
    assert THRESHOLDS_REPRESENTATIVE in hashes
    assert WILLIAMS_21 in hashes
    assert CYCLE_REPRESENTATIVE in hashes
    thresholds = next(
        item
        for item in design["representatives"]
        if item["configHash"] == THRESHOLDS_REPRESENTATIVE
    )
    assert thresholds["structuralGroup"] == "thresholds"
    assert thresholds["hypothesisId"] == "H-DESIGN-28"
    assert thresholds["designDecisionChangeWindows"] == 961
    for item in design["representatives"]:
        normalized = normalize_experiment_config(dict(item["config"]))
        assert experiment_config_hash(normalized) == item["configHash"]
        assert item["hypothesisId"]
        assert len(item["designSignatureHash"]) == 64
        assert item["designDecisionChangeWindows"] > 0
    assert design["path"] == (
        "docs/engineering/evidence/adr059-2-lever-design-v1-2026-12-28/lever-design.json"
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
    assert tool.DEFAULT_OUTPUT.name == "lever-design-review.json"
    assert (
        tool.DEFAULT_OUTPUT.parent.name
        == "adr059-2-lever-design-review-v1-2026-12-28"
    )
    assert LEVER_DESIGN_REVIEW_VERSION == "lever_design_review_v1"
    source_files = tool._source_files_digest()
    assert set(source_files) == {
        "packages/py/analytics/src/bolsa_analytics/analysis/lever_design_review_v1.py",
        "tools/adr059_2_demo_empirical/lever_design_review.py",
    }
    assert all(len(digest) == 64 for digest in source_files.values())


def test_task_payload_worker_is_deterministic_and_uses_development_only() -> None:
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
    context: dict[str, Any] = {
        "cycle": 1,
        "assets": ["AAA"],
        "bars": {"AAA": bars},
        "development": {"startDate": last_date, "endDate": last_date},
    }
    configs = [
        {"configHash": threshold_hash, "config": threshold_config},
        {"configHash": weights_hash, "config": weights_config},
    ]
    tasks = tool._task_payloads(context, configs)
    assert len(tasks) == 1
    first = tool.evaluate_asset_decision_windows(tasks[0])
    second = tool.evaluate_asset_decision_windows(tasks[0])
    assert first == second
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["windowsEvaluated"] == 1
    assert first["holdoutBarsLoaded"] == 0
    assert set(first["decisionWindows"]) == {threshold_hash, weights_hash}
    for keys in first["decisionWindows"].values():
        assert all(key.startswith("c1|AAA|") for key in keys)
        assert len(keys) == len(set(keys))


def test_review_artifact_on_disk_is_unsealed_and_consistent() -> None:
    artifact_path = tool.DEFAULT_OUTPUT
    assert artifact_path.exists(), "falta generar lever-design-review.json"
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    stored_hash = str(artifact.get("artifactHash") or "")
    assert len(stored_hash) == 64
    assert stored_hash == payload_sha256(
        {key: value for key, value in artifact.items() if key != "artifactHash"}
    )
    assert artifact["designReviewVersion"] == "lever_design_review_v1"
    reference = artifact["reference"] or {}
    assert reference["design"]["artifactHash"] == tool.EXPECTED_DESIGN_HASH
    assert reference["design"]["designVersion"] == "lever_design_v1"
    assert reference["validation"]["artifactHash"] == (
        "d44e4eb39352be4836d732fca31fe6621c9bc48bc44ed36c7b75797af9c6aa79"
    )
    assert reference["sensitivity"]["artifactHash"] == (
        "5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8"
    )
    isolation = artifact["isolation"] or {}
    for key, expected in (
        ("readOnly", True),
        ("usedHoldout", False),
        ("holdoutBarsParsed", False),
        ("holdoutBarsLoaded", 0),
        ("networkUsed", False),
        ("writesLiveLedger", False),
        ("writesDatabase", False),
        ("mutatesCompiler", False),
        ("mutatesOperationalProfile", False),
        ("activationAllowed", False),
        ("improvementDemonstrated", False),
        ("profilesPromoted", 0),
        ("ackEmitted", 0),
    ):
        assert isolation[key] == expected
    recomputation = artifact["recomputation"]
    assert recomputation["representativesRecomputed"] == 28
    assert recomputation["decisionSignaturesReproduceDesign"] is True
    assert recomputation["cycleSummary"]["windowsPerCycle"] == {
        "1": 963,
        "2": 963,
        "3": 963,
    }
    assert recomputation["cycleSummary"]["windowEvaluations"] == 28 * 2889
    independence = artifact["independence"]
    assert independence["summary"]["representatives"] == 28
    assert independence["summary"]["effectiveIndependentObservations"] <= 28
    identifiability = artifact["identifiability"]
    assert identifiability["thresholdsTreatedAsSeparateAxis"] is True
    assert identifiability["thresholdsConfigHash"] == THRESHOLDS_REPRESENTATIVE
    assert identifiability["thresholdsContrastUnitId"] == "unit_thresholds"
    assert len(identifiability["entries"]) == 27
    assert all(
        entry["configHash"] != THRESHOLDS_REPRESENTATIVE
        for entry in identifiability["entries"]
    )
    thresholds_entry = identifiability["thresholds"]
    assert thresholds_entry["metrics"]["nonOverlappingEpisodes"] >= 20
    assert thresholds_entry["identifiabilityVerdict"] == "identifiable"
    power = artifact["powerCoverage"]
    assert len(power["candidates"]) == 28
    assert power["constants"]["windowsPerCycle"] == 963
    assert power["constants"]["windowsPerAsset"] == 321
    multiplicity = artifact["multiplicity"]
    assert multiplicity["originalAdjustedAlpha"] == 0.001786
    assert multiplicity["proposedFamilySize"] == (
        1 + identifiability["verdictCounts"]["identifiable"]
    )
    assert multiplicity["proposedAdjustedAlpha"] == round(
        0.05 / multiplicity["proposedFamilySize"], 6
    )
    assert THRESHOLDS_REPRESENTATIVE in multiplicity["proposedFamilyConfigHashes"]
    summary = artifact["summary"]
    assert summary["hypothesesReviewed"] == 28
    assert summary["hypothesesSealed"] == 0
    assert summary["sealed"] is False
    assert summary["hypothesesAuthorizedForPreregistration"] == []
    assert summary["thresholdsTreatedAsSeparateAxis"] is True
    assert summary["improvementDemonstrated"] is False
    assert summary["activationAllowed"] is False
    assert summary["usedHoldout"] is False
    assert summary["holdoutNotOpened"] is True

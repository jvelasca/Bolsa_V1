from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bolsa_analytics.analysis.lever_design_power_v1 import (  # noqa: E402
    LEVER_DESIGN_POWER_VERSION,
    classify_fold,
    classify_sample,
    episodes_from_windows,
    fold_power_control,
    multiplicity_options,
    redundancy_control,
)
from bolsa_analytics.analysis.lever_design_review_v1 import (  # noqa: E402
    AT_RISK_VERDICT,
    EVALUABLE_VERDICT,
    NOT_EVALUABLE_VERDICT,
)
from tools.adr059_2_demo_empirical import lever_design_power as tool  # noqa: E402
from tools.adr059_2_demo_empirical.sealing import sealed_hash  # noqa: E402

THRESHOLDS_HASH = (
    "49ac785f70d517d87f944a46cce01fff80edc1e22db6ad2bc97f5437d5c1fe5a"
)
CMO_10_HASH = (
    "48945b0b1c028fffd403a9805f918f46803aab15e6595083c6e993009cfef639"
)
CMO_14_HASH = (
    "ab6588a5cf16c58565d3869098683134274110171465914d056d20aa8c13ed57"
)


def _date_range(start: date, count: int) -> list[str]:
    return [
        (start + timedelta(days=index)).isoformat()
        for index in range(count)
    ]


def test_classification_thresholds() -> None:
    assert classify_sample(20) == EVALUABLE_VERDICT
    assert classify_sample(5) == AT_RISK_VERDICT
    assert classify_sample(4) == NOT_EVALUABLE_VERDICT
    assert classify_fold(10) == EVALUABLE_VERDICT
    assert classify_fold(1) == AT_RISK_VERDICT
    assert classify_fold(0) == NOT_EVALUABLE_VERDICT


def test_episodes_and_fold_power_purge_horizon_crossing() -> None:
    dates = _date_range(date(2024, 1, 1), 90)
    windows = [
        f"c1|AAA|{dates[count - 1]}|{count}"
        for count in (10, 15, 29, 30, 49, 60)
    ]
    episodes = episodes_from_windows(windows, window_bars=20)
    assert [episode["startBars"] for episode in episodes] == [10, 30, 60]
    assert all(episode["asset"] == "AAA" for episode in episodes)
    folds_by_cycle = {
        1: [
            {
                "fold": 1,
                "startDate": dates[0],
                "endDate": dates[19],
                "purgedBeforeStart": True,
                "embargoBars": 20,
                "horizonBars": 20,
            },
            {
                "fold": 2,
                "startDate": dates[20],
                "endDate": dates[59],
                "purgedBeforeStart": True,
                "embargoBars": 20,
                "horizonBars": 20,
            },
        ]
    }
    bar_dates_by_cycle = {1: {"AAA": dates}}
    control = fold_power_control(
        config_hash="abc",
        hypothesis_id="H-TEST",
        parameter_key="indicatorPeriods.cmo",
        structural_group="indicatorPeriods.cmo",
        episode_basis="residual_vs_thresholds",
        windows=windows,
        total_windows=len(windows),
        folds_by_cycle=folds_by_cycle,
        bar_dates_by_cycle=bar_dates_by_cycle,
    )
    assert control["episodes"] == 3
    assert control["episodesByAsset"] == {"AAA": 3}
    assert control["episodesAssignedToFolds"] == 1
    assert control["episodesPurgedByFoldBoundary"] == 2
    assert control["episodesOutsideFolds"] == 0
    assert [(item["fold"], item["episodes"]) for item in control["episodesByFold"]] == [
        (1, 0),
        (2, 1),
    ]
    assert control["minimumEpisodesPerFold"] == 0
    assert control["maximumEpisodesPerFold"] == 1
    assert control["foldVerdict"] == NOT_EVALUABLE_VERDICT
    assert control["coverageVerdict"] == NOT_EVALUABLE_VERDICT
    assert control["episodesPerFold"] == control["minimumEpisodesPerFold"]


def test_redundancy_and_multiplicity_helpers() -> None:
    finalists = [
        {
            "configHash": "a",
            "hypothesisId": "H-A",
            "parameterKey": "indicatorPeriods.cmo",
            "structuralGroup": "indicatorPeriods.cmo",
        },
        {
            "configHash": "b",
            "hypothesisId": "H-B",
            "parameterKey": "indicatorPeriods.cmo",
            "structuralGroup": "indicatorPeriods.cmo",
        },
        {
            "configHash": "c",
            "hypothesisId": "H-C",
            "parameterKey": "thresholds",
            "structuralGroup": "thresholds",
        },
    ]
    basis = {
        "a": {"c1|AAA|2024-01-01|1", "c1|AAA|2024-01-02|2"},
        "b": {"c1|AAA|2024-01-02|2", "c1|AAA|2024-01-03|3"},
        "c": {"c1|AAA|2024-02-01|1"},
    }
    redundancy = redundancy_control(
        finalists,
        basis,
        full_signatures=basis,
        focus_hypothesis_ids=(("H-A", "H-B"),),
    )
    assert redundancy["summary"]["pairsCompared"] == 3
    assert redundancy["summary"]["sameAxisPairs"] == 1
    assert len(redundancy["focusHypothesisPairs"]) == 1
    focus = redundancy["focusHypothesisPairs"][0]
    assert focus["leftHypothesisId"] == "H-A"
    assert focus["rightHypothesisId"] == "H-B"
    assert focus["intersection"] == 1
    assert focus["union"] == 3
    assert focus["redundant"] is False
    assert len(redundancy["fullSignatureFocusPairs"]) == 1
    multiplicity = multiplicity_options(
        finalists,
        (
            {"option": "A", "label": "tres", "hypothesisIds": ["H-A", "H-B", "H-C"]},
            {"option": "B", "label": "dos", "hypothesisIds": ["H-A", "H-B"]},
        ),
    )
    assert multiplicity["originalAdjustedAlpha"] == 0.001786
    assert multiplicity["notAppliedRetroactively"] is True
    options = {item["option"]: item for item in multiplicity["options"]}
    assert options["A"]["familySize"] == 3
    assert options["A"]["adjustedAlpha"] == 0.016667
    assert options["B"]["familySize"] == 2
    assert options["B"]["adjustedAlpha"] == 0.025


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
    review = tool.load_design_review_reference()
    assert review["artifactHash"] == tool.EXPECTED_DESIGN_REVIEW_HASH
    assert tool.DEFAULT_OUTPUT.name == "lever-design-power.json"
    assert (
        tool.DEFAULT_OUTPUT.parent.name
        == "adr059-2-lever-design-governance-2026-12-28"
    )
    assert LEVER_DESIGN_POWER_VERSION == "lever_design_power_v1"
    source_files = tool._source_files_digest()
    assert set(source_files) == {
        "packages/py/analytics/src/bolsa_analytics/analysis/lever_design_power_v1.py",
        "tools/adr059_2_demo_empirical/lever_design_power.py",
    }
    assert all(len(digest) == 64 for digest in source_files.values())


def test_power_artifact_on_disk_is_unsealed_and_consistent() -> None:
    artifact_path = tool.DEFAULT_OUTPUT
    assert artifact_path.exists(), "falta generar lever-design-power.json"
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    stored_hash = str(artifact.get("artifactHash") or "")
    assert len(stored_hash) == 64
    assert stored_hash == sealed_hash(artifact)
    assert artifact["designPowerVersion"] == "lever_design_power_v1"
    assert artifact["generatedBy"] == (
        "tools/adr059_2_demo_empirical/lever_design_power.py"
    )
    reference = artifact["reference"] or {}
    assert reference["design"]["artifactHash"] == (
        "162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec"
    )
    assert reference["validation"]["artifactHash"] == (
        "d44e4eb39352be4836d732fca31fe6621c9bc48bc44ed36c7b75797af9c6aa79"
    )
    assert reference["sensitivity"]["artifactHash"] == (
        "5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8"
    )
    assert reference["designReview"]["artifactHash"] == (
        tool.EXPECTED_DESIGN_REVIEW_HASH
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
        ("hypothesesSealed", 0),
        ("sealed", False),
        ("preregistrationAuthorized", False),
        ("holdoutNotOpened", True),
    ):
        assert isolation[key] == expected
    assert isolation["hypothesesAuthorizedForPreregistration"] == []
    assert len(artifact["cycleCorpora"]) == 3
    assert all(
        corpus["holdoutBarsLoaded"] == 0 and len(corpus["walkForward"]) == 3
        for corpus in artifact["cycleCorpora"]
    )
    recomputation = artifact["recomputation"]
    assert recomputation["finalistsRecomputed"] == 4
    assert recomputation["decisionSignaturesReproduceDesign"] is True
    assert recomputation["cycleSummary"]["windowsPerCycle"] == {
        "1": 963,
        "2": 963,
        "3": 963,
    }
    assert recomputation["cycleSummary"]["windowEvaluations"] == 4 * 2889
    assert recomputation["cycleSummary"]["holdoutBarsLoaded"] == 0

    candidates = artifact["powerByFold"]["candidates"]
    assert [item["hypothesisId"] for item in candidates] == [
        "H-DESIGN-24",
        "H-DESIGN-25",
        "H-DESIGN-27",
        "H-DESIGN-28",
    ]
    expected_episodes = {
        "H-DESIGN-24": 45,
        "H-DESIGN-25": 32,
        "H-DESIGN-27": 24,
        "H-DESIGN-28": 127,
    }
    expected_windows = {
        "H-DESIGN-24": 83,
        "H-DESIGN-25": 48,
        "H-DESIGN-27": 33,
        "H-DESIGN-28": 961,
    }
    for candidate in candidates:
        assert candidate["episodes"] == expected_episodes[candidate["hypothesisId"]]
        assert candidate["windows"] == expected_windows[candidate["hypothesisId"]]
        assert candidate["foldCount"] == 9
        counts = [entry["episodes"] for entry in candidate["episodesByFold"]]
        assert candidate["minimumEpisodesPerFold"] == min(counts)
        assert candidate["maximumEpisodesPerFold"] == max(counts)
        assert candidate["episodesPerFold"] == candidate["minimumEpisodesPerFold"]
        assert candidate["episodesAssignedToFolds"] == sum(counts)
        assert candidate["episodesAssignedToFolds"] + candidate[
            "episodesPurgedByFoldBoundary"
        ] + candidate["episodesOutsideFolds"] == candidate["episodes"]
        assert candidate["coverageVerdict"] in {
            AT_RISK_VERDICT,
            NOT_EVALUABLE_VERDICT,
        }
        assert candidate["foldVerdict"] != EVALUABLE_VERDICT
        assert candidate["criteria"]["S4_walk_forward_embargo"] == candidate[
            "foldVerdict"
        ]
        assert candidate["reviewPrevious"]["episodes"] == candidate["episodes"]
        assert set(candidate["minimumEpisodesPerFoldByCycle"]) == {"1", "2", "3"}
        assert candidate["changedFromReview"] is True
    by_id = {item["hypothesisId"]: item for item in candidates}
    assert by_id["H-DESIGN-27"]["minimumEpisodesPerFold"] == 0
    assert by_id["H-DESIGN-27"]["foldVerdict"] == NOT_EVALUABLE_VERDICT
    assert by_id["H-DESIGN-28"]["minimumEpisodesPerFold"] == 6
    assert by_id["H-DESIGN-28"]["minimumEpisodesPerFold"] < 10
    assert artifact["powerByFold"]["summary"]["coverageEvaluable"] == 0

    redundancy = artifact["redundancy"]
    assert redundancy["summary"]["finalists"] == 4
    assert redundancy["summary"]["pairsCompared"] == 6
    assert redundancy["summary"]["sameAxisPairs"] == 1
    assert len(redundancy["focusHypothesisPairs"]) == 1
    focus = redundancy["focusHypothesisPairs"][0]
    assert {focus["leftHypothesisId"], focus["rightHypothesisId"]} == {
        "H-DESIGN-24",
        "H-DESIGN-25",
    }
    assert focus["jaccard"] == 0.423913
    assert focus["overlapCoefficient"] == 0.8125
    assert focus["redundant"] is False
    full_focus = redundancy["fullSignatureFocusPairs"][0]
    assert full_focus["jaccard"] == 0.301587
    assert full_focus["overlapCoefficient"] == 0.626374
    assert full_focus["redundant"] is False

    multiplicity = artifact["multiplicityOptions"]
    assert multiplicity["originalAdjustedAlpha"] == 0.001786
    assert multiplicity["historicalAlphaRetained"] == 0.001786
    assert multiplicity["notAppliedRetroactively"] is True
    options = {item["option"]: item for item in multiplicity["options"]}
    assert options["A"]["familySize"] == 3
    assert options["A"]["adjustedAlpha"] == 0.016667
    assert options["B"]["familySize"] == 4
    assert options["B"]["adjustedAlpha"] == 0.0125
    assert multiplicity["decisionStatus"] == "PENDIENTE DE DECISION HUMANA"

    summary = artifact["summary"]
    assert summary["finalistsEvaluated"] == 4
    assert summary["realFoldCoverageEvaluable"] == 0
    assert summary["previousReviewCoverageEvaluable"] == 3
    assert summary["sameAxisPairs"] == 1
    assert summary["hypothesesSealed"] == 0
    assert summary["hypothesesAuthorizedForPreregistration"] == []
    assert summary["preregistrationAuthorized"] is False
    assert summary["sealed"] is False
    assert summary["improvementDemonstrated"] is False
    assert summary["activationAllowed"] is False
    assert summary["usedHoldout"] is False
    assert summary["holdoutNotOpened"] is True
    assert artifact["decisionStatus"]["state"] == "PENDIENTE DE DECISION HUMANA"
    assert artifact["decisionStatus"]["authorizationRequired"] is True

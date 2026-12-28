"""Revisión de diseño v1 ADR-059.2: independencia, identificabilidad y potencia."""

from __future__ import annotations

from typing import Any

from bolsa_analytics.analysis.experiment_v1 import (
    ALPHA,
    MIN_CLOSED_OPERABLE,
    adjusted_alpha,
)
from bolsa_analytics.analysis.lever_design_review_v1 import (
    AT_RISK_VERDICT,
    CORRELATED_CLUSTER_VERDICT,
    DILUTED_VERDICT,
    EVALUABLE_VERDICT,
    IDENTIFIABLE_VERDICT,
    INDEPENDENT_VERDICT,
    LEVER_DESIGN_REVIEW_VERSION,
    NOT_EVALUABLE_VERDICT,
    NOT_IDENTIFIABLE_VERDICT,
    THRESHOLDS_CONTRAST_UNIT_ID,
    build_design_review_summary,
    identifiability_control,
    independence_control,
    multiplicity_control,
    parse_window_key,
    power_coverage_control,
    window_metrics,
)


def _key(cycle: int, asset: str, as_of: str, bars_count: int) -> str:
    return f"c{cycle}|{asset}|{as_of}|{bars_count}"


def _spaced_keys(
    cycle: int,
    asset: str,
    start_bars: int,
    count: int,
    *,
    step: int = 20,
) -> list[str]:
    return [
        _key(cycle, asset, f"2024-01-{index + 1:02d}", start_bars + index * step)
        for index in range(count)
    ]


def _rep(
    digest: str,
    parameter_key: str,
    *,
    group: str | None = None,
    hypothesis_id: str | None = None,
) -> dict[str, Any]:
    return {
        "configHash": digest,
        "parameterKey": parameter_key,
        "structuralGroup": group or parameter_key,
        "hypothesisId": hypothesis_id or f"H-{digest[:4]}",
    }


def test_parse_window_key_and_non_overlapping_episodes() -> None:
    assert parse_window_key("c1|AAA|2024-01-02|40") == (1, "AAA", "2024-01-02", 40)
    assert LEVER_DESIGN_REVIEW_VERSION == "lever_design_review_v1"

    # 10 acepta; 29 (gap 19) queda solapada; 30 (gap 20) y 50 (gap 20) nuevas.
    windows = [
        _key(1, "AAA", "2024-01-02", 10),
        _key(1, "AAA", "2024-01-21", 29),
        _key(1, "AAA", "2024-01-22", 30),
        _key(1, "AAA", "2024-02-11", 50),
        _key(1, "BBB", "2024-01-02", 10),
        _key(1, "BBB", "2024-01-03", 11),
    ]
    metrics = window_metrics(windows)
    assert metrics["rawWindows"] == 6
    assert metrics["distinctAssets"] == 2
    assert metrics["distinctCycles"] == [1]
    assert metrics["nonOverlappingEpisodes"] == 4
    assert metrics["episodesPerAsset"] == {"AAA": 3, "BBB": 1}
    assert metrics["episodesPerCycle"] == {"1": 4}
    assert window_metrics([])["nonOverlappingEpisodes"] == 0

    try:
        parse_window_key("malformed")
    except ValueError:
        pass
    else:  # pragma: no cover - la validación debe rechazar claves inválidas
        raise AssertionError("parse_window_key debió rechazar una clave inválida")


def test_independence_control_clusters_correlated_and_keeps_independent() -> None:
    shared = _spaced_keys(1, "AAA", 10, 30)
    reps = [
        _rep("a" * 8, "familyWeights.cycles"),
        _rep("b" * 8, "familyWeights.momentum"),
        _rep("c" * 8, "indicatorPeriods.cmo"),
        _rep("t" * 8, "thresholds", group="thresholds"),
    ]
    signatures = {
        "a" * 8: shared,
        "b" * 8: shared + [_key(1, "DDD", "2024-02-01", 10)],
        "c" * 8: _spaced_keys(1, "CCC", 10, 30),
        "t" * 8: shared + _spaced_keys(1, "BBB", 10, 30),
    }
    control = independence_control(reps, signatures)
    assert control["summary"]["representatives"] == 4
    assert control["summary"]["pairsCompared"] == 6
    assert control["summary"]["clusters"] == 1
    assert control["summary"]["clusteredRepresentatives"] == 3
    assert control["summary"]["independentRepresentatives"] == 1
    assert control["summary"]["effectiveIndependentObservations"] == 2
    details = {item["configHash"]: item for item in control["representatives"]}
    assert details["a" * 8]["independenceVerdict"] == CORRELATED_CLUSTER_VERDICT
    assert details["a" * 8]["clusterId"] == "cluster_01"
    assert "b" * 8 in details["a" * 8]["correlatedWith"]
    assert details["c" * 8]["independenceVerdict"] == INDEPENDENT_VERDICT
    assert details["c" * 8]["clusterId"] is None
    assert control["independentRepresentatives"] == ["c" * 8]
    pair = next(
        item
        for item in control["pairComparisons"]
        if {item["left"], item["right"]} == {"a" * 8, "t" * 8}
    )
    assert pair["containment"] in {"left_in_right", "right_in_left"}
    assert pair["classification"] == "containment"
    assert sorted(
        [pair["conditionalRightGivenLeft"], pair["conditionalLeftGivenRight"]]
    ) == [30 / 60, 1.0]


def test_identifiability_treats_thresholds_as_separate_axis() -> None:
    thresholds_windows = _spaced_keys(1, "AAA", 10, 60) + _spaced_keys(1, "BBB", 10, 10)
    reps = [
        _rep("t" * 8, "thresholds", group="thresholds", hypothesis_id="H-DESIGN-28"),
        _rep("i" * 8, "familyWeights.cycles", hypothesis_id="H-DESIGN-01"),
        _rep("d" * 8, "familyWeights.ma_7", hypothesis_id="H-DESIGN-12"),
        _rep("n" * 8, "indicatorPeriods.cmo", hypothesis_id="H-DESIGN-24"),
    ]
    signatures = {
        "t" * 8: thresholds_windows,
        # 30 ventanas dentro de thresholds + 25 episodios residuales en ciclo 2.
        "i" * 8: thresholds_windows[:30] + _spaced_keys(2, "CCC", 10, 25),
        # 40 ventanas dentro de thresholds + 2 ventanas residuales solapadas.
        "d" * 8: thresholds_windows[:40]
        + [_key(2, "CCC", "2024-03-01", 10), _key(2, "CCC", "2024-03-02", 11)],
        # Firma completamente contenida en thresholds.
        "n" * 8: thresholds_windows[:40],
    }
    control = identifiability_control(reps, signatures)
    assert control["thresholdsTreatedAsSeparateAxis"] is True
    assert control["thresholdsConfigHash"] == "t" * 8
    assert control["thresholdsContrastUnitId"] == THRESHOLDS_CONTRAST_UNIT_ID == "unit_thresholds"
    assert control["thresholds"]["identifiabilityVerdict"] == IDENTIFIABLE_VERDICT
    assert control["thresholds"]["metrics"]["nonOverlappingEpisodes"] == 70
    assert all(entry["configHash"] != "t" * 8 for entry in control["entries"])
    entries = {entry["configHash"]: entry for entry in control["entries"]}
    assert entries["i" * 8]["identifiabilityVerdict"] == IDENTIFIABLE_VERDICT
    assert entries["i" * 8]["residualWindows"] == 25
    assert entries["i" * 8]["sharedWithThresholds"] == 30
    assert entries["i" * 8]["thresholdsExplainedFraction"] == round(30 / 55, 6)
    assert entries["i" * 8]["residualMetrics"]["nonOverlappingEpisodes"] == 25
    assert entries["d" * 8]["identifiabilityVerdict"] == DILUTED_VERDICT
    assert entries["d" * 8]["residualWindows"] == 2
    assert entries["d" * 8]["residualMetrics"]["nonOverlappingEpisodes"] == 1
    assert entries["n" * 8]["identifiabilityVerdict"] == NOT_IDENTIFIABLE_VERDICT
    assert entries["n" * 8]["residualWindows"] == 0
    assert control["verdictCounts"] == {
        "diluted_by_thresholds": 1,
        "identifiable": 1,
        "not_identifiable": 1,
    }
    assert control["summary"]["identifiableConfigHashes"] == ["i" * 8]
    assert control["summary"]["evaluatedRepresentatives"] == 3

    # El umbral mínimo es configurable y MIN_CLOSED_OPERABLE sigue siendo 20.
    assert MIN_CLOSED_OPERABLE == 20
    stricter = identifiability_control(
        reps, signatures, min_residual_episodes=30
    )
    strict_entries = {entry["configHash"]: entry for entry in stricter["entries"]}
    assert strict_entries["i" * 8]["identifiabilityVerdict"] == DILUTED_VERDICT
    assert stricter["thresholds"]["identifiabilityVerdict"] == IDENTIFIABLE_VERDICT


def test_power_coverage_classifies_criteria_by_episodes() -> None:
    thresholds_windows = _spaced_keys(1, "AAA", 10, 40)
    reps = [
        _rep("t" * 8, "thresholds", group="thresholds"),
        _rep("s" * 8, "familyWeights.cycles"),
        _rep("m" * 8, "familyWeights.ma_7"),
        _rep("r" * 8, "indicatorPeriods.cmo"),
        _rep("z" * 8, "familyWeights.trend"),
    ]
    signatures = {
        "t" * 8: thresholds_windows,
        "s" * 8: thresholds_windows + _spaced_keys(2, "CCC", 10, 35),
        "m" * 8: thresholds_windows + _spaced_keys(2, "CCC", 10, 25),
        "r" * 8: thresholds_windows + _spaced_keys(2, "CCC", 10, 7),
        "z" * 8: thresholds_windows[:10],
    }
    identifiability = identifiability_control(reps, signatures)
    power = power_coverage_control(
        identifiability,
        windows_per_cycle=963,
        assets_per_cycle=3,
    )
    assert power["constants"]["minClosedOperable"] == MIN_CLOSED_OPERABLE
    assert power["constants"]["windowsPerCycle"] == 963
    assert power["constants"]["windowsPerAsset"] == 321
    assert power["constants"]["walkForwardFolds"] == 3
    assert power["constants"]["embargoBars"] == 20
    assert power["constants"]["holdoutFraction"] == 0.2
    candidates = {item["configHash"]: item for item in power["candidates"]}
    assert set(candidates) == {"t" * 8, "s" * 8, "m" * 8, "r" * 8, "z" * 8}
    assert candidates["t" * 8]["episodeBasis"] == "own_signature"
    assert candidates["s" * 8]["episodeBasis"] == "residual_vs_thresholds"
    # 40 episodios -> 13 por pliegue -> todos los criterios evaluables.
    assert candidates["t" * 8]["episodes"] == 40
    assert candidates["t" * 8]["coverageVerdict"] == EVALUABLE_VERDICT
    assert candidates["s" * 8]["episodes"] == 35
    assert candidates["s" * 8]["episodesPerFold"] == 11
    assert candidates["s" * 8]["coverageVerdict"] == EVALUABLE_VERDICT
    assert candidates["s" * 8]["holdoutEpisodesEstimate"] == 7
    # 25 episodios -> muestra evaluable pero 8 por pliegue < 10 -> S4 at_risk.
    assert candidates["m" * 8]["episodes"] == 25
    assert candidates["m" * 8]["criteria"]["S1_joint_gates"] == EVALUABLE_VERDICT
    assert candidates["m" * 8]["criteria"]["S4_walk_forward_embargo"] == AT_RISK_VERDICT
    assert candidates["m" * 8]["coverageVerdict"] == AT_RISK_VERDICT
    # 7 episodios -> muestra at_risk (entre 5 y 19), no not_evaluable.
    assert candidates["r" * 8]["episodes"] == 7
    assert candidates["r" * 8]["criteria"]["S1_joint_gates"] == AT_RISK_VERDICT
    assert candidates["r" * 8]["criteria"]["S4_walk_forward_embargo"] == AT_RISK_VERDICT
    assert candidates["r" * 8]["coverageVerdict"] == AT_RISK_VERDICT
    # 0 episodios residuales -> no evaluable.
    assert candidates["z" * 8]["episodes"] == 0
    assert candidates["z" * 8]["coverageVerdict"] == NOT_EVALUABLE_VERDICT
    for item in candidates.values():
        assert list(item["criteria"]) == [
            "S1_joint_gates",
            "S2_min_sample",
            "S3_no_degradation",
            "S4_walk_forward_embargo",
            "S5_expectancy_separate",
            "R1_gate_failure",
            "R2_material_degradation",
            "I1_insufficient_sample",
            "I2_preconditions",
        ]
        assert item["criteria"]["I1_insufficient_sample"] == EVALUABLE_VERDICT
        assert item["criteria"]["I2_preconditions"] == EVALUABLE_VERDICT
    assert power["summary"]["notEvaluable"] >= 1


def test_multiplicity_recalculates_bonferroni_and_summary_remains_unsealed() -> None:
    thresholds_windows = _spaced_keys(1, "AAA", 10, 40)
    reps = [
        _rep("t" * 8, "thresholds", group="thresholds"),
        _rep("i" * 8, "familyWeights.cycles"),
        _rep("d" * 8, "familyWeights.ma_7"),
    ]
    signatures = {
        "t" * 8: thresholds_windows,
        "i" * 8: thresholds_windows + _spaced_keys(2, "CCC", 10, 35),
        "d" * 8: thresholds_windows + _spaced_keys(2, "CCC", 10, 2),
    }
    independence = independence_control(reps, signatures)
    identifiability = identifiability_control(reps, signatures)
    power = power_coverage_control(
        identifiability, windows_per_cycle=963, assets_per_cycle=3
    )
    multiplicity = multiplicity_control(identifiability, power)
    assert multiplicity["originalFamilySize"] == 28
    assert multiplicity["originalAdjustedAlpha"] == round(adjusted_alpha(28, ALPHA), 6)
    assert multiplicity["originalAdjustedAlpha"] == 0.001786
    assert multiplicity["proposedFamilySize"] == 2
    assert multiplicity["proposedAdjustedAlpha"] == round(adjusted_alpha(2, ALPHA), 6)
    assert multiplicity["proposedFamilyConfigHashes"] == ["i" * 8, "t" * 8]
    assert multiplicity["thresholdsIncluded"] is True
    assert multiplicity["recalculationRequiredBeforeSealing"] is True
    assert "recalcul" in multiplicity["rule"]

    summary = build_design_review_summary(
        independence,
        identifiability,
        power,
        multiplicity,
        hypotheses_reviewed=28,
    )
    assert summary["hypothesesReviewed"] == 28
    assert summary["hypothesesSealed"] == 0
    assert summary["sealed"] is False
    assert summary["hypothesesAuthorizedForPreregistration"] == []
    assert summary["thresholdsTreatedAsSeparateAxis"] is True
    assert summary["identifiableRepresentatives"] == 1
    assert summary["dilutedByThresholds"] == 1
    assert summary["notIdentifiable"] == 0
    assert summary["recommendedForHumanReview"] == ["i" * 8, "t" * 8]
    assert summary["improvementDemonstrated"] is False
    assert summary["activationAllowed"] is False
    assert summary["usedHoldout"] is False
    assert summary["holdoutNotOpened"] is True
    assert summary["originalAdjustedAlpha"] == 0.001786
    assert summary["proposedFamilySize"] == 2

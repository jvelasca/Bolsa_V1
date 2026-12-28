"""Diseño experimental v1 ADR-059.2: agrupación, redundancia y borradores."""

from __future__ import annotations

from typing import Any

from bolsa_analytics.analysis.experiment_v1 import (
    ALPHA,
    COVERAGE_TOLERANCE,
    EMBARGO_BARS,
    MIN_CLOSED_OPERABLE,
    WINDOW_BARS,
    adjusted_alpha,
)
from bolsa_analytics.analysis.lever_design_v1 import (
    CONTAINMENT_BOTH,
    CONTAINMENT_LEFT_IN_RIGHT,
    CONTAINMENT_NONE,
    CONTAINMENT_RIGHT_IN_LEFT,
    DESIGN_STATUS_DRAFT,
    PAIR_CONTAINMENT,
    PAIR_DISJOINT,
    PAIR_EQUIVALENT,
    PAIR_HIGH_OVERLAP,
    PAIR_PARTIAL_OVERLAP,
    build_equivalence_classes,
    build_hypothesis_draft,
    pair_comparison,
    select_levers,
    signature_hash,
    structural_group,
)


def _lever(
    digest: str,
    parameter_key: str,
    windows: list[str],
    *,
    effective_all: bool = True,
) -> dict[str, Any]:
    return {
        "configHash": digest,
        "parameterKey": parameter_key,
        "structuralGroup": structural_group(parameter_key),
        "v2EffectiveInAllCycles": effective_all,
        "v2EffectiveInSomeCycle": True,
        "v2LeverClassifications": {"1": "effective_lever", "2": "effective_lever", "3": "effective_lever"},
        "validationVerdict": "validada",
        "decisionWindows": frozenset(windows),
    }


def test_pair_comparison_classifies_every_overlap_regime() -> None:
    equivalent = pair_comparison({"a", "b", "c"}, {"a", "b", "c"})
    assert equivalent["classification"] == PAIR_EQUIVALENT
    assert equivalent["containment"] == CONTAINMENT_BOTH
    assert equivalent["jaccard"] == 1.0
    assert equivalent["redundant"] is True
    assert equivalent["comparisonRecommended"] is False

    contained = pair_comparison({"a", "b"}, {"a", "b", "c"})
    assert contained["classification"] == PAIR_CONTAINMENT
    assert contained["containment"] == CONTAINMENT_LEFT_IN_RIGHT
    assert contained["overlapCoefficient"] == 1.0
    assert contained["redundant"] is True
    assert contained["comparisonRecommended"] is False

    container = pair_comparison({"a", "b", "c"}, {"a", "b"})
    assert container["classification"] == PAIR_CONTAINMENT
    assert container["containment"] == CONTAINMENT_RIGHT_IN_LEFT
    assert container["redundant"] is True

    high = pair_comparison({"a", "b", "c"}, {"a", "b", "d"})
    assert high["classification"] == PAIR_HIGH_OVERLAP
    assert high["jaccard"] == 0.5
    assert high["redundant"] is True
    assert high["comparisonRecommended"] is False

    partial = pair_comparison({"a", "b"}, {"b", "c"})
    assert partial["classification"] == PAIR_PARTIAL_OVERLAP
    assert partial["jaccard"] == 0.333333
    assert partial["redundant"] is False
    assert partial["comparisonRecommended"] is True

    disjoint = pair_comparison({"a"}, {"b"})
    assert disjoint["classification"] == PAIR_DISJOINT
    assert disjoint["intersection"] == 0
    assert disjoint["containment"] == CONTAINMENT_NONE
    assert disjoint["redundant"] is False

    empty_pair = pair_comparison(set(), set())
    assert empty_pair["classification"] == PAIR_EQUIVALENT
    assert empty_pair["jaccard"] == 1.0

    empty_one = pair_comparison(set(), {"a"})
    assert empty_one["classification"] == PAIR_DISJOINT
    assert empty_one["redundant"] is False


def test_signature_hash_is_order_independent_and_sensitive() -> None:
    assert signature_hash({"b", "a"}) == signature_hash(["a", "b"])
    assert signature_hash(["a"]) != signature_hash(["a", "b"])
    assert signature_hash([]) == signature_hash(())


def test_structural_group_uses_parameter_axis() -> None:
    assert structural_group("thresholds") == "thresholds"
    assert structural_group("familyWeights.cycles") == "familyWeights.cycles"
    assert structural_group("indicatorPeriods.williamsR") == "indicatorPeriods.williamsR"
    assert (
        structural_group(None, {"familyWeights": {"ma_7": 2.0}})
        == "familyWeights.ma_7"
    )
    assert (
        structural_group(None, {"indicatorPeriods": {"cmo": 14}})
        == "indicatorPeriods.cmo"
    )


def test_equivalence_classes_pick_deterministic_representative() -> None:
    levers = [
        _lever("z" * 8, "familyWeights.ma_50", ["w1", "w2"], effective_all=False),
        _lever("a" * 8, "familyWeights.ma_50", ["w2", "w1"], effective_all=True),
        _lever("m" * 8, "familyWeights.ma_50", ["w1", "w2"], effective_all=True),
    ]
    classes = build_equivalence_classes(levers)
    assert len(classes) == 1
    item = classes[0]
    assert item["classId"] == "eq_01"
    assert item["representative"] == "a" * 8
    assert item["excludedEquivalentHashes"] == ["m" * 8, "z" * 8]
    assert item["memberCount"] == 3
    assert item["windowsWithDecisionChange"] == 2
    # El orden de entrada no altera el resultado.
    assert build_equivalence_classes(list(reversed(levers))) == classes


def test_select_levers_avoids_redundant_comparisons_and_groups_contrast_units() -> None:
    levers = [
        _lever("a1", "familyWeights.ma_7", ["w1", "w2"]),
        _lever("a2", "familyWeights.ma_50", ["w1", "w2"]),
        _lever("b1", "familyWeights.structure", ["w1", "w2", "w3"]),
        _lever("c1", "indicatorPeriods.cmo", ["w9"]),
        _lever("c2", "indicatorPeriods.williamsR", ["w8"]),
    ]
    selection = select_levers(levers)

    assert [item["classId"] for item in selection["equivalenceClasses"]] == [
        "eq_01",
        "eq_02",
        "eq_03",
        "eq_04",
    ]
    assert selection["redundantPairsAmongRepresentatives"][0]["classification"] == PAIR_CONTAINMENT
    assert selection["pairsByClassification"] == {
        "equivalent": 1,
        "containment": 2,
        "high_overlap": 0,
        "partial_overlap": 0,
        "disjoint": 7,
    }
    assert selection["excludedEquivalentHashes"] == ["a1"]
    assert sorted(selection["representatives"]) == ["a2", "b1", "c1", "c2"]

    units = selection["contrastUnits"]
    assert len(units) == 3
    a_unit = next(unit for unit in units if "a2" in unit["members"])
    assert a_unit["members"] == ["a2", "b1"]
    assert a_unit["primary"] == "a2"
    assert a_unit["independent"] is False
    independent = set(selection["independentRepresentatives"])
    assert independent == {"c1", "c2"}

    details = {item["configHash"]: item for item in selection["representativeDetails"]}
    assert details["a2"]["redundantWithRepresentatives"] == ["b1"]
    assert details["a2"]["isPrimaryForUnit"] is True
    assert details["b1"]["isPrimaryForUnit"] is False
    assert details["c1"]["independent"] is True
    assert all("decisionWindows" not in pair for pair in selection["pairComparisons"])


def test_hypothesis_draft_is_unsealed_and_keeps_dimensions_separate() -> None:
    lever = _lever("a1", "indicatorPeriods.williamsR", ["w1"])
    lever.update(
        {
            "declaredEffect": {"axis": "indicator_periods", "description": "voto", "targetFields": ["indicatorVotes"]},
            "v2LeverClassifications": {"1": "effective_lever", "2": "effective_lever", "3": "indicator_only"},
            "v2EffectiveInAllCycles": False,
            "development": {
                "decisionChangeWindows": 38,
                "decisionChangeFraction": 0.013153,
            },
        }
    )
    draft = build_hypothesis_draft(
        "H-DESIGN-01",
        lever,
        declared_family_size=4,
        contrast_unit_id="unit_01",
        is_primary_for_unit=True,
    )
    assert draft["status"] == DESIGN_STATUS_DRAFT
    assert draft["sealed"] is False
    assert draft["hypothesisId"] == "H-DESIGN-01"
    assert draft["configHash"] == "a1"
    assert draft["axis"] == "indicator_periods"
    assert draft["criteria"]["constants"] == {
        "declaredFamilySize": 4,
        "alpha": ALPHA,
        "adjustedAlpha": round(adjusted_alpha(4), 6),
        "minClosedOperable": MIN_CLOSED_OPERABLE,
        "coverageTolerance": COVERAGE_TOLERANCE,
        "nonConclusiveTolerance": COVERAGE_TOLERANCE,
        "embargoBars": EMBARGO_BARS,
        "measurementWindowBars": WINDOW_BARS,
        "walkForwardFolds": 3,
        "holdoutFraction": 0.2,
    }
    # La puerta v2 (indicator_only en el ciclo 3) no se colapsa en «sin efecto».
    dimensions = draft["dimensions"]
    assert dimensions["v2GateClassificationByCycle"]["3"] == "indicator_only"
    assert dimensions["validationVerdict"] == "validada"
    assert dimensions["developmentDecisionChangeWindows"] == 38
    assert "indicator_only no equivale a sin efecto" in dimensions["note"]
    assert [item["id"] for item in draft["criteria"]["success"]] == [
        "S1_joint_gates",
        "S2_min_sample",
        "S3_no_degradation",
        "S4_walk_forward_embargo",
        "S5_expectancy_separate",
    ]
    assert [item["id"] for item in draft["criteria"]["rejection"]] == [
        "R1_gate_failure",
        "R2_material_degradation",
    ]
    assert [item["id"] for item in draft["criteria"]["inconclusive"]] == [
        "I1_insufficient_sample",
        "I2_preconditions",
    ]
    assert draft["metrics"]["primary"]["id"] == "technical_veracity"
    assert draft["metrics"]["secondary"]["id"] == "reference_expectancy"
    assert any("sellarse con hash" in note for note in draft["notes"])

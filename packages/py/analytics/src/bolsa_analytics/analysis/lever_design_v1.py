"""Diseño experimental v1 de las palancas validadas ADR-059.2.

Módulo puro y de solo lectura. Agrupa las palancas por eje/parámetro
estructural y por equivalencia de comportamiento (misma firma de ventanas con
cambio de decisión en desarrollo), clasifica los pares por solapamiento para
evitar comparaciones redundantes, selecciona representantes deterministas y
genera borradores de hipótesis con criterios de éxito, rechazo e inconclusión
construidos con las constantes vigentes del experimento.

Mantiene separadas tres dimensiones que no deben confundirse:
clasificación de la puerta v2 (``effective_lever``, ``indicator_only``...),
veredicto de validación del efecto declarado (``validada``) y cambio de
decisión observado en desarrollo. En particular, ``indicator_only`` no es
sinónimo de «sin efecto».

No consulta la red, no abre el hold-out, no escribe en el ledger ni en la base
de datos, no modifica el compilador ni el perfil operativo y no demuestra
mejora empírica (``improvementDemonstrated=false``, ``activationAllowed=false``).
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from bolsa_analytics.analysis.experiment_v1 import (
    ALPHA,
    COVERAGE_TOLERANCE,
    EMBARGO_BARS,
    HOLDOUT_FRACTION,
    MIN_CLOSED_OPERABLE,
    NON_CONCLUSIVE_TOLERANCE,
    WALK_FORWARD_FOLDS,
    adjusted_alpha,
)
from bolsa_analytics.analysis.outcome_v1 import WINDOW_BARS

LEVER_DESIGN_VERSION = "lever_design_v1"

HIGH_OVERLAP_JACCARD_THRESHOLD = 0.5

PAIR_EQUIVALENT = "equivalent"
PAIR_CONTAINMENT = "containment"
PAIR_HIGH_OVERLAP = "high_overlap"
PAIR_PARTIAL_OVERLAP = "partial_overlap"
PAIR_DISJOINT = "disjoint"

PAIR_CLASSIFICATIONS: tuple[str, ...] = (
    PAIR_EQUIVALENT,
    PAIR_CONTAINMENT,
    PAIR_HIGH_OVERLAP,
    PAIR_PARTIAL_OVERLAP,
    PAIR_DISJOINT,
)
REDUNDANT_PAIR_CLASSES: tuple[str, ...] = (
    PAIR_EQUIVALENT,
    PAIR_CONTAINMENT,
    PAIR_HIGH_OVERLAP,
)

CONTAINMENT_BOTH = "both"
CONTAINMENT_LEFT_IN_RIGHT = "left_in_right"
CONTAINMENT_RIGHT_IN_LEFT = "right_in_left"
CONTAINMENT_NONE = "none"

DESIGN_STATUS_DRAFT = "draft"
HYPOTHESIS_ID_PREFIX = "H-DESIGN"

EVIDENCE_DIMENSIONS_NOTE = (
    "La clasificación de la puerta v2, el veredicto de validación del efecto "
    "declarado y el cambio de decisión observado en desarrollo son dimensiones "
    "separadas; indicator_only no equivale a sin efecto."
)

COMPARISON_POLICY = (
    "No comparar dos palancas del mismo grupo de equivalencia; conservar solo el "
    "representante determinista. Tratar los pares con contención o alta "
    "superposición (Jaccard >= umbral) como comparación redundante y agruparlos en "
    "una sola unidad de contraste. Conservar como independientes los pares con "
    "solapamiento parcial o disjuntos."
)


def _render_containment(
    left: frozenset[str],
    right: frozenset[str],
) -> str:
    if left == right:
        return CONTAINMENT_BOTH
    if not left or not right:
        return CONTAINMENT_NONE
    if left < right:
        return CONTAINMENT_LEFT_IN_RIGHT
    if right < left:
        return CONTAINMENT_RIGHT_IN_LEFT
    return CONTAINMENT_NONE


def canonical_windows(windows: Iterable[Any]) -> frozenset[str]:
    """Normaliza un conjunto de ventanas a claves de texto."""
    return frozenset(str(item) for item in windows)


def signature_hash(windows: Iterable[Any]) -> str:
    """Hash estable de una firma de ventanas con cambio de decisión."""
    canonical = sorted(canonical_windows(windows))
    payload = "\n".join(canonical).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def structural_group(parameter_key: str | None, config: Mapping[str, Any] | None = None) -> str:
    """Grupo estructural por eje/parámetro: thresholds, familyWeights.<g>, indicatorPeriods.<i>."""
    key = str(parameter_key or "")
    if key == "thresholds":
        return "thresholds"
    if key.startswith("familyWeights.") or key.startswith("indicatorPeriods."):
        return key
    if isinstance(config, Mapping):
        weights = sorted(str(group) for group in (config.get("familyWeights") or {}))
        if len(weights) == 1:
            return f"familyWeights.{weights[0]}"
        periods = sorted(str(indicator) for indicator in (config.get("indicatorPeriods") or {}))
        if len(periods) == 1:
            return f"indicatorPeriods.{periods[0]}"
        if key == "packVersion" or str(config.get("packVersion") or "") not in ("", "analysis_pack_v2"):
            if list(config.get("thresholds") or []) != [60.0, 40.0] and not weights and not periods:
                return "thresholds"
    return key or "unknown"


def pair_comparison(
    left_windows: Iterable[Any],
    right_windows: Iterable[Any],
    *,
    jaccard_threshold: float = HIGH_OVERLAP_JACCARD_THRESHOLD,
) -> dict[str, Any]:
    """Compara dos firmas de cambio de decisión y clasifica su solapamiento."""
    left = canonical_windows(left_windows)
    right = canonical_windows(right_windows)
    intersection = left & right
    union = left | right
    left_count = len(left)
    right_count = len(right)
    intersection_count = len(intersection)
    union_count = len(union)
    if union_count == 0:
        jaccard = 1.0
    else:
        jaccard = round(float(intersection_count) / float(union_count), 6)
    min_count = min(left_count, right_count)
    if min_count == 0:
        overlap_coefficient = 1.0 if union_count == 0 else 0.0
    else:
        overlap_coefficient = round(float(intersection_count) / float(min_count), 6)
    containment = _render_containment(left, right)

    if left == right:
        classification = PAIR_EQUIVALENT
    elif not left or not right:
        classification = PAIR_DISJOINT
    elif left < right or right < left:
        classification = PAIR_CONTAINMENT
    elif jaccard >= float(jaccard_threshold):
        classification = PAIR_HIGH_OVERLAP
    elif intersection_count > 0:
        classification = PAIR_PARTIAL_OVERLAP
    else:
        classification = PAIR_DISJOINT

    redundant = classification in REDUNDANT_PAIR_CLASSES
    return {
        "intersection": intersection_count,
        "union": union_count,
        "leftSize": left_count,
        "rightSize": right_count,
        "jaccard": jaccard,
        "overlapCoefficient": overlap_coefficient,
        "containment": containment,
        "classification": classification,
        "redundant": redundant,
        "comparisonRecommended": not redundant,
    }


def representative_sort_key(lever: Mapping[str, Any]) -> tuple[int, str, str]:
    """Orden determinista del representante: efectivo en todos los ciclos, clave y hash."""
    return (
        0 if bool(lever.get("v2EffectiveInAllCycles")) else 1,
        str(lever.get("parameterKey") or ""),
        str(lever.get("configHash") or ""),
    )


def build_equivalence_classes(levers: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Agrupa palancas con firma idéntica de ventanas con cambio de decisión."""
    buckets: dict[frozenset[str], list[Mapping[str, Any]]] = {}
    for lever in levers:
        signature = canonical_windows(lever.get("decisionWindows") or ())
        buckets.setdefault(signature, []).append(lever)
    classes: list[dict[str, Any]] = []
    for signature, members in buckets.items():
        ordered = sorted(members, key=representative_sort_key)
        representative = ordered[0]
        excluded = sorted(str(item["configHash"]) for item in ordered[1:])
        classes.append(
            {
                "classId": "",
                "signatureHash": signature_hash(signature),
                "windowsWithDecisionChange": len(signature),
                "memberCount": len(members),
                "representative": str(representative["configHash"]),
                "representativeParameterKey": representative.get("parameterKey"),
                "memberHashes": sorted(str(item["configHash"]) for item in members),
                "excludedEquivalentHashes": excluded,
            }
        )
    classes.sort(
        key=lambda item: (
            str(item.get("representativeParameterKey") or ""),
            str(item.get("representative") or ""),
        )
    )
    for index, item in enumerate(classes, start=1):
        item["classId"] = f"eq_{index:02d}"
    return classes


def _contrast_units(
    representatives: Sequence[str],
    redundant_pairs: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    parent: dict[str, str] = {digest: digest for digest in representatives}

    def find(digest: str) -> str:
        root = digest
        while parent[root] != root:
            root = parent[root]
        while parent[digest] != root:
            parent[digest], digest = root, parent[digest]
        return root

    def union(left: str, right: str) -> None:
        left_root = find(left)
        right_root = find(right)
        if left_root == right_root:
            return
        if left_root < right_root:
            parent[right_root] = left_root
        else:
            parent[left_root] = right_root

    for pair in redundant_pairs:
        left = str(pair["left"])
        right = str(pair["right"])
        if left in parent and right in parent:
            union(left, right)

    order = {digest: index for index, digest in enumerate(representatives)}
    components: dict[str, list[str]] = {}
    for digest in representatives:
        components.setdefault(find(digest), []).append(digest)
    units: list[dict[str, Any]] = []
    for members in components.values():
        ordered = sorted(members, key=lambda digest: order[digest])
        units.append(
            {
                "unitId": "",
                "members": ordered,
                "primary": ordered[0],
                "size": len(ordered),
                "independent": len(ordered) == 1,
            }
        )
    units.sort(key=lambda item: order[str(item["primary"])])
    for index, item in enumerate(units, start=1):
        item["unitId"] = f"unit_{index:02d}"
    return units


def select_levers(
    levers: Sequence[Mapping[str, Any]],
    *,
    jaccard_threshold: float = HIGH_OVERLAP_JACCARD_THRESHOLD,
) -> dict[str, Any]:
    """Selecciona representantes y evita comparaciones redundantes entre palancas."""
    ordered_levers = sorted(levers, key=lambda item: str(item.get("configHash") or ""))
    sets = {
        str(item["configHash"]): canonical_windows(item.get("decisionWindows") or ())
        for item in ordered_levers
    }
    by_hash = {str(item["configHash"]): item for item in ordered_levers}

    classes = build_equivalence_classes(ordered_levers)
    representatives = [str(item["representative"]) for item in classes]
    representative_set = set(representatives)
    excluded_equivalent = sorted(
        digest
        for item in classes
        for digest in item["excludedEquivalentHashes"]
    )

    pair_entries: list[dict[str, Any]] = []
    redundant_pairs: list[dict[str, Any]] = []
    redundant_among_representatives: list[dict[str, Any]] = []
    classification_counts = {name: 0 for name in PAIR_CLASSIFICATIONS}
    hashes = sorted(sets)
    for index, left in enumerate(hashes):
        for right in hashes[index + 1 :]:
            comparison = pair_comparison(
                sets[left], sets[right], jaccard_threshold=jaccard_threshold
            )
            left_lever = by_hash[left]
            right_lever = by_hash[right]
            entry = {
                "left": left,
                "right": right,
                "leftParameterKey": left_lever.get("parameterKey"),
                "rightParameterKey": right_lever.get("parameterKey"),
                "leftGroup": left_lever.get("structuralGroup"),
                "rightGroup": right_lever.get("structuralGroup"),
                "sameStructuralGroup": (
                    left_lever.get("structuralGroup") == right_lever.get("structuralGroup")
                ),
                **comparison,
            }
            pair_entries.append(entry)
            classification_counts[comparison["classification"]] += 1
            if comparison["redundant"]:
                redundant_pairs.append(
                    {
                        "left": left,
                        "right": right,
                        "leftParameterKey": left_lever.get("parameterKey"),
                        "rightParameterKey": right_lever.get("parameterKey"),
                        "leftGroup": left_lever.get("structuralGroup"),
                        "rightGroup": right_lever.get("structuralGroup"),
                        "classification": comparison["classification"],
                        "containment": comparison["containment"],
                        "intersection": comparison["intersection"],
                        "union": comparison["union"],
                        "jaccard": comparison["jaccard"],
                    }
                )
                if left in representative_set and right in representative_set:
                    redundant_among_representatives.append(
                        {
                            "left": left,
                            "right": right,
                            "classification": comparison["classification"],
                            "containment": comparison["containment"],
                            "jaccard": comparison["jaccard"],
                        }
                    )

    units = _contrast_units(representatives, redundant_among_representatives)
    unit_by_member: dict[str, Mapping[str, Any]] = {}
    for unit in units:
        for member in unit["members"]:
            unit_by_member[member] = unit

    representative_details: list[dict[str, Any]] = []
    for digest in representatives:
        unit = unit_by_member[digest]
        lever = by_hash[digest]
        equivalent_class = next(
            item for item in classes if str(item["representative"]) == digest
        )
        representative_details.append(
            {
                "configHash": digest,
                "parameterKey": lever.get("parameterKey"),
                "structuralGroup": lever.get("structuralGroup"),
                "equivalenceClassId": equivalent_class["classId"],
                "windowsWithDecisionChange": equivalent_class["windowsWithDecisionChange"],
                "excludedEquivalentHashes": list(
                    equivalent_class["excludedEquivalentHashes"]
                ),
                "contrastUnitId": unit["unitId"],
                "isPrimaryForUnit": digest == unit["primary"],
                "independent": bool(unit["independent"]),
                "redundantWithRepresentatives": sorted(
                    str(pair["right"] if pair["left"] == digest else pair["left"])
                    for pair in redundant_among_representatives
                    if digest in (pair["left"], pair["right"])
                ),
            }
        )

    return {
        "jaccardThreshold": float(jaccard_threshold),
        "comparisonPolicy": COMPARISON_POLICY,
        "equivalenceClasses": classes,
        "pairComparisons": pair_entries,
        "pairsByClassification": dict(classification_counts),
        "redundantPairs": redundant_pairs,
        "redundantPairsAmongRepresentatives": redundant_among_representatives,
        "representatives": representatives,
        "representativeDetails": representative_details,
        "excludedEquivalentHashes": excluded_equivalent,
        "contrastUnits": units,
        "independentRepresentatives": [
            digest for digest in representatives if bool(unit_by_member[digest]["independent"])
        ],
    }


def build_hypothesis_draft(
    hypothesis_id: str,
    lever: Mapping[str, Any],
    *,
    declared_family_size: int,
    contrast_unit_id: str | None = None,
    is_primary_for_unit: bool = True,
) -> dict[str, Any]:
    """Borrador no sellado de hipótesis con criterios explícitos de dictamen."""
    family_size = max(1, int(declared_family_size))
    adjusted = round(adjusted_alpha(family_size, ALPHA), 6)
    development = dict(lever.get("development") or {})
    declared = lever.get("declaredEffect")
    declared_map: Mapping[str, Any] = declared if isinstance(declared, Mapping) else {}
    v2_classifications = {
        str(key): str(value)
        for key, value in sorted(
            (lever.get("v2LeverClassifications") or {}).items(),
            key=lambda pair: str(pair[0]),
        )
    }
    decision_windows = int(development.get("decisionChangeWindows") or 0)
    decision_fraction = float(development.get("decisionChangeFraction") or 0.0)

    constants = {
        "declaredFamilySize": family_size,
        "alpha": float(ALPHA),
        "adjustedAlpha": adjusted,
        "minClosedOperable": int(MIN_CLOSED_OPERABLE),
        "coverageTolerance": float(COVERAGE_TOLERANCE),
        "nonConclusiveTolerance": float(NON_CONCLUSIVE_TOLERANCE),
        "embargoBars": int(EMBARGO_BARS),
        "measurementWindowBars": int(WINDOW_BARS),
        "walkForwardFolds": int(WALK_FORWARD_FOLDS),
        "holdoutFraction": float(HOLDOUT_FRACTION),
    }

    return {
        "hypothesisId": hypothesis_id,
        "status": DESIGN_STATUS_DRAFT,
        "sealed": False,
        "configHash": str(lever.get("configHash") or ""),
        "parameterKey": lever.get("parameterKey"),
        "axis": (declared_map.get("axis") if declared_map else None),
        "structuralGroup": lever.get("structuralGroup"),
        "contrastUnitId": contrast_unit_id,
        "isPrimaryForUnit": bool(is_primary_for_unit),
        "declaredEffect": {
            "description": declared_map.get("description"),
            "targetFields": list(declared_map.get("targetFields") or []),
        },
        "dimensions": {
            "v2GateClassificationByCycle": v2_classifications,
            "v2EffectiveInAllCycles": bool(lever.get("v2EffectiveInAllCycles")),
            "v2EffectiveInSomeCycle": bool(lever.get("v2EffectiveInSomeCycle")),
            "validationVerdict": lever.get("validationVerdict"),
            "developmentDecisionChangeWindows": decision_windows,
            "developmentDecisionChangeFraction": decision_fraction,
            "note": EVIDENCE_DIMENSIONS_NOTE,
        },
        "metrics": {
            "primary": {
                "id": "technical_veracity",
                "description": (
                    "Veracidad técnica fuera de muestra frente a la línea base en las "
                    "mismas fechas y activos."
                ),
            },
            "secondary": {
                "id": "reference_expectancy",
                "description": (
                    "Expectancy de referencia, evaluada por separado de la veracidad "
                    "técnica."
                ),
            },
        },
        "criteria": {
            "constants": constants,
            "success": [
                {
                    "id": "S1_joint_gates",
                    "description": (
                        "Supera las puertas conjuntas de desarrollo y la evaluación fuera "
                        "de muestra pre-registrada en veracidad técnica con p-valor "
                        f"unilateral <= {adjusted} (alpha {float(ALPHA)} / "
                        f"{family_size} hipótesis declaradas)."
                    ),
                },
                {
                    "id": "S2_min_sample",
                    "description": (
                        f"closedOperable >= {int(MIN_CLOSED_OPERABLE)} en línea base y "
                        "candidato sobre las mismas fechas y activos, con recuento "
                        "separado entre N bruto y episodios no solapados."
                    ),
                },
                {
                    "id": "S3_no_degradation",
                    "description": (
                        "Sin degradación material: variación de cobertura y de no "
                        f"concluyentes dentro de ±{float(COVERAGE_TOLERANCE)} y sin "
                        "empeoramiento material por activo, horizonte, régimen o pliegue."
                    ),
                },
                {
                    "id": "S4_walk_forward_embargo",
                    "description": (
                        "Evaluación walk-forward con purga y embargo de "
                        f"{int(EMBARGO_BARS)} velas y ventana de medición de "
                        f"{int(WINDOW_BARS)} velas."
                    ),
                },
                {
                    "id": "S5_expectancy_separate",
                    "description": (
                        "Expectancy de referencia no materialmente inferior a la línea "
                        "base en las mismas fechas y activos (dimensión separada de la "
                        "veracidad)."
                    ),
                },
            ],
            "rejection": [
                {
                    "id": "R1_gate_failure",
                    "description": (
                        "Incumple una o más puertas conjuntas o no sostiene la mejora "
                        "declarada de veracidad técnica frente a la línea base."
                    ),
                },
                {
                    "id": "R2_material_degradation",
                    "description": (
                        "Degrada materialmente la cobertura, la tasa de no concluyentes, "
                        "algún activo, horizonte, régimen o pliegue, o la expectancy de "
                        "referencia."
                    ),
                },
            ],
            "inconclusive": [
                {
                    "id": "I1_insufficient_sample",
                    "description": (
                        "Muestra insuficiente o condiciones no comparables: "
                        f"closedOperable < {int(MIN_CLOSED_OPERABLE)} o episodios no "
                        "solapados insuficientes."
                    ),
                },
                {
                    "id": "I2_preconditions",
                    "description": (
                        "El prerregistro o el sello del hold-out no se fija con hash antes "
                        "de evaluar o la comparación línea base/candidato no es válida."
                    ),
                },
            ],
        },
        "notes": [
            "Borrador no sellado: los criterios deben fijarse y sellarse con hash antes "
            "de evaluar cualquier tramo fuera de muestra.",
            EVIDENCE_DIMENSIONS_NOTE,
        ],
    }

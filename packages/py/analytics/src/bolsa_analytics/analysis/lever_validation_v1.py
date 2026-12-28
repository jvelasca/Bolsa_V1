"""Validación independiente de palancas del compilador experimental ADR-059.2.

Módulo puro y de solo lectura. Deriva del eje del parámetro el efecto declarado
de cada palanca y compara la ficha candidata contra la línea base de la misma
ventana: efecto objetivo observado, efectos colaterales fuera del contrato y
errores de trazabilidad reutilizando ``classify_card_sensitivity``.

No modifica ``experimental_v1``, ``compiler_sensitivity_v1`` ni la ficha
congelada; no consulta la red, no abre el hold-out, no escribe en el ledger ni
en la base de datos y no altera el perfil operativo.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from bolsa_analytics.analysis.compiler_sensitivity_v1 import (
    classify_card_sensitivity,
)
from bolsa_analytics.analysis.experimental_v1 import (
    BASELINE_CONFIG,
    build_experimental_card,
    experiment_config_hash,
    experimental_identity,
    is_baseline_config,
    normalize_experiment_config,
)
from bolsa_analytics.indicators.compute import OhlcvBar

LEVER_VALIDATION_VERSION = "lever_validation_v1"

IDENTITY_FIELDS: tuple[str, ...] = (
    "engineVersion",
    "indicatorPack",
    "experimentConfigHash",
)

# Campos observables de la ficha experimental. Cualquier diferencia fuera de los
# campos permitidos para el eje se considera efecto colateral no declarado.
CARD_FIELDS: tuple[str, ...] = (
    "asOfTimestamp",
    "barsFingerprint",
    "closeTarget",
    "direction",
    "engineVersion",
    "experimentConfigHash",
    "gaps",
    "indicadoresTecnicosPct",
    "indicatorPack",
    "indicatorVotes",
    "invalidation",
    "maVotes",
    "measured",
    "mediasMovilesPct",
    "percentDenominator",
    "priceMaRatios",
    "referenceClose",
    "rewardRiskR",
    "status",
    "statusLabel",
    "target1",
    "target2",
    "thresholds",
    "windowBars",
    "zigzagConfirmed",
)

# Campos derivados de la decisión: solo pueden cambiar si cambia direction o
# status. Si cambian con la decisión intacta son un efecto colateral.
DECISION_DERIVED_FIELDS: tuple[str, ...] = (
    "closeTarget",
    "direction",
    "gaps",
    "invalidation",
    "rewardRiskR",
    "status",
    "statusLabel",
    "target1",
    "target2",
)

# Compatibilidad declarada entre el nombre del parámetro de periodo y el prefijo
# de la clave del voto en la ficha experimental.
PERIOD_VOTE_PREFIXES: dict[str, str] = {
    "rsi": "rsi",
    "williamsR": "willr",
    "cmo": "cmo",
}

# Familia cuyo porcentaje ponderado debe cambiar al variar el multiplicador del
# grupo. Los grupos de medias solo intervienen en mediasMovilesPct y los grupos
# de indicadores solo en indicadoresTecnicosPct.
FAMILY_WEIGHT_TARGET_FIELDS: dict[str, str] = {
    "ma_7": "mediasMovilesPct",
    "ma_20": "mediasMovilesPct",
    "ma_50": "mediasMovilesPct",
    "ma_100": "mediasMovilesPct",
    "ma_smooth": "mediasMovilesPct",
    "momentum": "indicadoresTecnicosPct",
    "trend": "indicadoresTecnicosPct",
    "dynamic_trend": "indicadoresTecnicosPct",
    "structure": "indicadoresTecnicosPct",
    "cycles": "indicadoresTecnicosPct",
}

VERDICT_TARGET = "efecto_objetivo"
VERDICT_NONE = "sin_efecto"
VERDICT_COLLATERAL = "efecto_colateral"
VERDICT_TRACEABILITY = "traceability_error"
VERDICT_IDENTICAL = "identical"


def _canonical_field_list(fields: Sequence[str]) -> list[str]:
    return sorted({str(field) for field in fields})


def _vote_matches_prefixes(vote: Mapping[str, Any], prefixes: Sequence[str]) -> bool:
    key = str(vote.get("key") or "")
    for prefix in prefixes:
        if key == prefix or key.startswith(prefix + "_"):
            return True
    return False


def declared_effect_for_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """Contrato de efecto declarado derivado del eje del parámetro."""
    normalized = normalize_experiment_config(dict(config))
    digest = experiment_config_hash(normalized)
    identity = experimental_identity(normalized)

    if is_baseline_config(normalized):
        allowed: set[str] = set()
        return {
            "validationVersion": LEVER_VALIDATION_VERSION,
            "axis": "baseline",
            "configHash": digest,
            "description": "Configuración base sin palanca declarada.",
            "components": [],
            "expectedIdentity": {
                "engineVersion": identity.get("engineVersion"),
                "indicatorPack": identity.get("indicatorPack"),
                "configHash": identity.get("configHash"),
            },
            "targetFields": [],
            "allowedAlwaysFields": [],
            "decisionDerivedFields": list(DECISION_DERIVED_FIELDS),
            "invariantFields": _canonical_field_list(
                field
                for field in CARD_FIELDS
                if field not in IDENTITY_FIELDS
                and field not in allowed
                and field not in DECISION_DERIVED_FIELDS
            ),
            "thresholdsChanged": False,
            "packChanged": False,
            "targetVotePrefixes": [],
            "familyWeightGroups": [],
            "familyWeightTargetFields": [],
        }

    thresholds_changed = [float(value) for value in normalized["thresholds"]] != [
        float(value) for value in BASELINE_CONFIG["thresholds"]
    ]
    weights = dict(normalized["familyWeights"])
    periods = dict(normalized["indicatorPeriods"])
    pack_changed = str(normalized["packVersion"]) != str(BASELINE_CONFIG["packVersion"])

    axes: list[str] = []
    components: list[dict[str, Any]] = []
    target_fields: list[str] = []
    allowed: set[str] = set()
    descriptions: list[str] = []

    if thresholds_changed:
        axes.append("thresholds")
        allowed.add("thresholds")
        target_fields.extend(["direction", "status"])
        components.append(
            {
                "axis": "thresholds",
                "thresholds": list(normalized["thresholds"]),
                "targetFields": ["direction", "status"],
                "description": (
                    "Cambiar los umbrales de dirección solo puede alterar direction/status "
                    "y los campos derivados de la decisión."
                ),
            }
        )
        descriptions.append(
            f"thresholds={list(normalized['thresholds'])}: cambia direction/status "
            "sin tocar votos ni porcentajes"
        )

    if weights:
        axes.append("family_weights")
        weight_fields = _canonical_field_list(
            FAMILY_WEIGHT_TARGET_FIELDS[str(group)] for group in weights
        )
        allowed.update(weight_fields)
        target_fields.extend(weight_fields)
        components.append(
            {
                "axis": "family_weights",
                "groups": sorted(str(group) for group in weights),
                "multipliers": {str(group): float(value) for group, value in sorted(weights.items())},
                "targetFields": weight_fields,
                "description": (
                    "Variar el multiplicador de un grupo de familia solo puede alterar "
                    "el porcentaje ponderado de su familia y, si cambia la decisión, "
                    "los campos derivados."
                ),
            }
        )
        sorted_groups = sorted(str(group) for group in weights)
        descriptions.append(
            f"familyWeights {sorted_groups}: cambia {weight_fields} sin tocar votos "
            "ni la otra familia"
        )

    target_prefixes: list[str] = []
    if periods:
        axes.append("indicator_periods")
        target_prefixes = _canonical_field_list(
            PERIOD_VOTE_PREFIXES[str(indicator)] for indicator in periods
        )
        allowed.update(["indicatorVotes", "indicadoresTecnicosPct"])
        target_fields.extend(["indicatorVotes", "indicadoresTecnicosPct"])
        components.append(
            {
                "axis": "indicator_periods",
                "indicatorPeriods": {
                    str(indicator): int(period) for indicator, period in sorted(periods.items())
                },
                "targetVotePrefixes": target_prefixes,
                "targetFields": ["indicatorVotes", "indicadoresTecnicosPct"],
                "description": (
                    "Cambiar el periodo de un indicador solo puede alterar la entrada "
                    "de voto de ese indicador, indicadoresTecnicosPct y, si cambia la "
                    "decisión, los campos derivados."
                ),
            }
        )
        sorted_periods = {str(k): int(v) for k, v in sorted(periods.items())}
        descriptions.append(
            f"indicatorPeriods {sorted_periods}: cambia solo el voto de "
            f"{target_prefixes} e indicadoresTecnicosPct"
        )

    if pack_changed:
        axes.append("pack_version")
        allowed.update(["indicatorVotes", "indicadoresTecnicosPct"])
        target_fields.extend(["indicatorVotes", "indicadoresTecnicosPct"])
        components.append(
            {
                "axis": "pack_version",
                "packVersion": str(normalized["packVersion"]),
                "targetFields": ["indicatorVotes", "indicadoresTecnicosPct"],
                "description": (
                    "Cambiar el pack solo puede alterar la familia de indicadores "
                    "(votos y porcentaje) y, si cambia la decisión, los campos derivados."
                ),
            }
        )
        descriptions.append(
            f"packVersion={normalized['packVersion']}: cambia la familia de indicadores"
        )

    axis = axes[0] if len(axes) == 1 else "combination"
    invariant_fields = _canonical_field_list(
        field
        for field in CARD_FIELDS
        if field not in IDENTITY_FIELDS
        and field not in allowed
        and field not in DECISION_DERIVED_FIELDS
    )

    return {
        "validationVersion": LEVER_VALIDATION_VERSION,
        "axis": axis,
        "configHash": digest,
        "description": "; ".join(descriptions) if descriptions else "Sin efecto declarado.",
        "components": components,
        "expectedIdentity": {
            "engineVersion": identity.get("engineVersion"),
            "indicatorPack": identity.get("indicatorPack"),
            "configHash": identity.get("configHash"),
        },
        "targetFields": _canonical_field_list(target_fields),
        "allowedAlwaysFields": _canonical_field_list(allowed),
        "decisionDerivedFields": list(DECISION_DERIVED_FIELDS),
        "invariantFields": invariant_fields,
        "thresholdsChanged": thresholds_changed,
        "packChanged": pack_changed,
        "targetVotePrefixes": target_prefixes,
        "familyWeightGroups": sorted(str(group) for group in weights),
        "familyWeightTargetFields": (
            _canonical_field_list(FAMILY_WEIGHT_TARGET_FIELDS[str(group)] for group in weights)
            if weights
            else []
        ),
    }


def _empty_target_evidence() -> dict[str, bool]:
    return {
        "thresholdsDecision": False,
        "familyWeightMediasPct": False,
        "familyWeightIndicatorsPct": False,
        "indicatorVotesTarget": False,
        "packIndicators": False,
    }


def _snapshot_fields(
    baseline_card: Mapping[str, Any],
    candidate_card: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "baselineDirection": baseline_card.get("direction"),
        "candidateDirection": candidate_card.get("direction"),
        "baselineStatus": baseline_card.get("status"),
        "candidateStatus": candidate_card.get("status"),
        "baselineMediasMovilesPct": baseline_card.get("mediasMovilesPct"),
        "candidateMediasMovilesPct": candidate_card.get("mediasMovilesPct"),
        "baselineIndicadoresTecnicosPct": baseline_card.get("indicadoresTecnicosPct"),
        "candidateIndicadoresTecnicosPct": candidate_card.get("indicadoresTecnicosPct"),
    }


def validate_lever_cards(
    baseline_card: Mapping[str, Any],
    candidate_card: Mapping[str, Any],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Valida una ficha candidata contra la línea base de la misma ventana."""
    normalized = normalize_experiment_config(dict(config))
    contract = declared_effect_for_config(normalized)
    base = dict(baseline_card)
    candidate = dict(candidate_card)
    classification = classify_card_sensitivity(base, candidate, normalized)
    traceability_errors = [str(error) for error in (classification.get("traceabilityErrors") or [])]
    changed_fields = sorted(
        key for key in (set(base) | set(candidate)) if base.get(key) != candidate.get(key)
    )
    direction_changed = base.get("direction") != candidate.get("direction")
    status_changed = base.get("status") != candidate.get("status")
    decision_changed = direction_changed or status_changed

    if contract["axis"] == "baseline":
        verdict = VERDICT_TRACEABILITY if traceability_errors else VERDICT_IDENTICAL
        return {
            "validationVersion": LEVER_VALIDATION_VERSION,
            "configHash": contract["configHash"],
            "axis": "baseline",
            "classification": classification.get("classification"),
            "traceabilityErrors": traceability_errors,
            "decisionChanged": False,
            "directionChanged": False,
            "statusChanged": False,
            "indicatorChanged": bool(classification.get("indicatorChanged")),
            "percentChanged": bool(classification.get("percentChanged")),
            "votesChanged": bool(classification.get("votesChanged")),
            "identityChanged": bool(classification.get("identityChanged")),
            "targetEffectObserved": False,
            "targetEvidence": _empty_target_evidence(),
            "collateralFields": [],
            "changedFields": changed_fields,
            "verdict": verdict,
            **_snapshot_fields(base, candidate),
        }

    prefixes = list(contract["targetVotePrefixes"])
    pack_changed = bool(contract["packChanged"])
    target_votes_changed = False
    non_target_votes_equal = True
    if prefixes:
        base_votes = [
            dict(vote) for vote in (base.get("indicatorVotes") or []) if isinstance(vote, Mapping)
        ]
        candidate_votes = [
            dict(vote)
            for vote in (candidate.get("indicatorVotes") or [])
            if isinstance(vote, Mapping)
        ]
        base_target = [vote for vote in base_votes if _vote_matches_prefixes(vote, prefixes)]
        candidate_target = [
            vote for vote in candidate_votes if _vote_matches_prefixes(vote, prefixes)
        ]
        base_rest = [vote for vote in base_votes if not _vote_matches_prefixes(vote, prefixes)]
        candidate_rest = [
            vote for vote in candidate_votes if not _vote_matches_prefixes(vote, prefixes)
        ]
        target_votes_changed = base_target != candidate_target
        non_target_votes_equal = base_rest == candidate_rest

    weight_group_present = bool(contract["familyWeightGroups"])
    weight_fields = set(contract["familyWeightTargetFields"])
    target_evidence = {
        "thresholdsDecision": bool(contract["thresholdsChanged"]) and decision_changed,
        "familyWeightMediasPct": (
            weight_group_present
            and "mediasMovilesPct" in weight_fields
            and base.get("mediasMovilesPct") != candidate.get("mediasMovilesPct")
        ),
        "familyWeightIndicatorsPct": (
            weight_group_present
            and "indicadoresTecnicosPct" in weight_fields
            and base.get("indicadoresTecnicosPct") != candidate.get("indicadoresTecnicosPct")
        ),
        "indicatorVotesTarget": bool(prefixes) and target_votes_changed,
        "packIndicators": bool(pack_changed)
        and (
            base.get("indicatorVotes") != candidate.get("indicatorVotes")
            or base.get("indicadoresTecnicosPct") != candidate.get("indicadoresTecnicosPct")
        ),
    }
    target_observed = any(target_evidence.values())

    allowed_always = set(contract["allowedAlwaysFields"])
    collateral: set[str] = set()
    for field in changed_fields:
        if field in IDENTITY_FIELDS:
            continue
        if field == "indicatorVotes" and field in allowed_always:
            if pack_changed:
                continue
            if prefixes and non_target_votes_equal:
                continue
            collateral.add(field)
            continue
        if field in allowed_always:
            continue
        if field in DECISION_DERIVED_FIELDS and decision_changed:
            continue
        collateral.add(field)

    collateral_fields = sorted(collateral)
    if traceability_errors:
        verdict = VERDICT_TRACEABILITY
    elif collateral_fields:
        verdict = VERDICT_COLLATERAL
    elif target_observed:
        verdict = VERDICT_TARGET
    else:
        verdict = VERDICT_NONE

    return {
        "validationVersion": LEVER_VALIDATION_VERSION,
        "configHash": contract["configHash"],
        "axis": contract["axis"],
        "classification": classification.get("classification"),
        "traceabilityErrors": traceability_errors,
        "decisionChanged": decision_changed,
        "directionChanged": direction_changed,
        "statusChanged": status_changed,
        "indicatorChanged": bool(classification.get("indicatorChanged")),
        "percentChanged": bool(classification.get("percentChanged")),
        "votesChanged": bool(classification.get("votesChanged")),
        "identityChanged": bool(classification.get("identityChanged")),
        "targetEffectObserved": target_observed,
        "targetEvidence": target_evidence,
        "collateralFields": collateral_fields,
        "changedFields": changed_fields,
        "verdict": verdict,
        **_snapshot_fields(base, candidate),
    }


def validate_lever_window(
    bars: Sequence[OhlcvBar],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compila línea base y candidato en una ventana y valida el contrato declarado."""
    window = list(bars)
    normalized = normalize_experiment_config(
        dict(BASELINE_CONFIG if config is None else config)
    )
    baseline_card = build_experimental_card(window, BASELINE_CONFIG)
    candidate_card = build_experimental_card(window, normalized)
    return validate_lever_cards(baseline_card, candidate_card, normalized)

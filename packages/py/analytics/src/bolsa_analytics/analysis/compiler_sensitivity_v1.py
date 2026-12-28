"""Sensibilidad diagnóstica del compilador experimental ADR-059.2.

Módulo puro y de solo lectura. No modifica ``experimental_v1`` ni la ficha
congelada: recompila configuraciones declaradas y clasifica si un parámetro
llega a la ficha, si cambia indicadores o si altera la decisión analítica.

Los cinco criterios de la fase diagnóstica están declarados en
``DIAGNOSTIC_CRITERIA`` para que el artefacto de evidencia los mapee sin
ambigüedad.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from copy import deepcopy
from typing import Any

from bolsa_analytics.analysis.card_v1 import (
    MIN_BARS,
    build_technical_analysis_card,
)
from bolsa_analytics.analysis.experimental_v1 import (
    BASELINE_CONFIG,
    PARAMETER_REGISTRY,
    PARAMETER_REGISTRY_VERSION,
    build_experimental_card,
    experiment_config_hash,
    experimental_identity,
    is_baseline_config,
    normalize_experiment_config,
)
from bolsa_analytics.indicators.compute import OhlcvBar

COMPILER_SENSITIVITY_VERSION = "compiler_sensitivity_v2"
LEVER_GATE_VERSION = "compiler_lever_gate_v1"

# Umbrales versionados de la puerta previa al prerregistro. Una configuración
# solo es admisible si cambia la decisión (dirección o estado) en al menos esta
# fracción de las ventanas de desarrollo evaluadas.
MIN_DECISION_CHANGE_FRACTION = 0.01
MIN_INDICATOR_CHANGE_FRACTION = 0.01

SENSITIVITY_CLASSES = (
    "traceability_error",
    "effective_decision",
    "indicator_only",
    "identity_only",
    "identical",
)

LEVER_CLASSES = (
    "effective_lever",
    "indicator_only",
    "vote_only",
    "inert",
    "traceability_error",
    "insufficient_sample",
)

DIAGNOSTIC_CRITERIA: tuple[dict[str, str], ...] = (
    {
        "id": "config_to_card_traceability",
        "description": (
            "La configuración declarada debe quedar reflejada en la ficha "
            "(identidad, hash, umbrales y votos de periodo) y corresponder a la misma ventana."
        ),
        "evidenceField": "configurations[].aggregate.traceabilityErrors",
    },
    {
        "id": "observable_differences",
        "description": (
            "Comparar votos, porcentajes, dirección y estado frente a la línea "
            "base para distinguir palanca efectiva, cambio de indicador y solo identidad."
        ),
        "evidenceField": "configurations[].aggregate.classificationCounts",
    },
    {
        "id": "negative_controls",
        "description": (
            "La configuración base contra sí misma debe ser idéntica; parámetros "
            "ignorados por el compilador deben quedar como identity_only o traceability_error; "
            "series no planas con pack v3 no deben simular una palanca."
        ),
        "evidenceField": "configurations[] con classificationCounts.identical y controles unitarios",
    },
    {
        "id": "baseline_comparison",
        "description": (
            "Cada ficha candidata se compara con la ficha de la línea base en la "
            "misma ventana y con el mismo fingerprint de barras."
        ),
        "evidenceField": "cycles[].baselineConfigHash y configurations[].aggregate",
    },
    {
        "id": "operational_isolation",
        "description": (
            "Solo lectura: sin hold-out, sin red, sin ledger vivo, sin base de "
            "datos, sin cambio del perfil operativo ni del compilador, y activationAllowed=false."
        ),
        "evidenceField": "isolation",
    },
)

_IDENTITY_KEYS = ("engineVersion", "indicatorPack", "experimentConfigHash", "thresholds")
_DECISION_KEYS = ("direction", "status")
_PERCENT_KEYS = ("mediasMovilesPct", "indicadoresTecnicosPct")
_VOTE_KEYS = ("maVotes", "indicatorVotes")
_PERIOD_PREFIXES = {
    "rsi": "rsi_",
    "williamsR": "willr_",
    "cmo": "cmo_",
}


def _canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def payload_sha256(payload: Any) -> str:
    """SHA-256 determinista de una carga JSON."""
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def card_fingerprint(card: Mapping[str, Any]) -> str:
    """Huella determinista de una ficha compilada."""
    return payload_sha256(dict(card))


def _descriptor(
    *,
    spec_id: str,
    origin: str,
    axis: str,
    parameter: str,
    target: str,
    value: Any,
    config: Mapping[str, Any],
) -> dict[str, Any]:
    raw_config = deepcopy(dict(config))
    validation_errors: list[str] = []
    try:
        normalized = normalize_experiment_config(raw_config)
        digest = experiment_config_hash(normalized)
        baseline = is_baseline_config(normalized)
        valid = True
    except ValueError as exc:
        # El registro puede declarar valores que el validador rechaza; la fase
        # diagnóstica debe exponerlos como error de trazabilidad, no ocultarlos.
        normalized = raw_config
        digest = f"invalid:{payload_sha256(raw_config)}"
        baseline = False
        valid = False
        validation_errors.append(str(exc))
    if parameter in {"familyWeights", "indicatorPeriods"}:
        parameter_key = f"{parameter}.{target}"
    elif parameter == "thresholds":
        parameter_key = "thresholds"
    elif parameter == "packVersion":
        parameter_key = "packVersion"
    else:
        parameter_key = f"{parameter}.{target}"
    return {
        "specId": spec_id,
        "origin": origin,
        "axis": axis,
        "parameter": parameter,
        "parameterKey": parameter_key,
        "target": target,
        "value": deepcopy(value),
        "config": normalized,
        "configHash": digest,
        "isBaseline": baseline,
        "valid": valid,
        "validationErrors": validation_errors,
    }


def _normalized_thresholds(value: Any) -> list[float]:
    pair = list(value)
    return [float(pair[0]), float(pair[1])]


def enumerate_parameter_space() -> list[dict[str, Any]]:
    """Enumera todo valor declarado en ``PARAMETER_REGISTRY['parameters']``."""
    parameters = PARAMETER_REGISTRY["parameters"]
    specs: list[dict[str, Any]] = []
    for raw_thresholds in parameters["thresholds"]["values"]:
        thresholds = _normalized_thresholds(raw_thresholds)
        config = {**deepcopy(BASELINE_CONFIG), "thresholds": thresholds}
        specs.append(
            _descriptor(
                spec_id=f"thresholds:{thresholds[0]}/{thresholds[1]}",
                origin="parameter_space",
                axis="thresholds",
                parameter="thresholds",
                target="thresholds",
                value=thresholds,
                config=config,
            )
        )
    for group in parameters["familyWeights"]["groups"]:
        for multiplier in parameters["familyWeights"]["allowedMultipliers"]:
            value = float(multiplier)
            config = {**deepcopy(BASELINE_CONFIG), "familyWeights": {group: value}}
            specs.append(
                _descriptor(
                    spec_id=f"familyWeights:{group}={value}",
                    origin="parameter_space",
                    axis="family_weights",
                    parameter="familyWeights",
                    target=str(group),
                    value=value,
                    config=config,
                )
            )
    period_parameters = parameters["indicatorPeriods"]
    for indicator in ("rsi", "williamsR", "cmo"):
        for raw_period in period_parameters[indicator]:
            period = int(raw_period)
            config = {**deepcopy(BASELINE_CONFIG), "indicatorPeriods": {indicator: period}}
            specs.append(
                _descriptor(
                    spec_id=f"indicatorPeriods:{indicator}={period}",
                    origin="parameter_space",
                    axis="indicator_periods",
                    parameter="indicatorPeriods",
                    target=indicator,
                    value=period,
                    config=config,
                )
            )
    for pack in parameters["packVersion"]["values"]:
        pack_value = str(pack)
        config = {**deepcopy(BASELINE_CONFIG), "packVersion": pack_value}
        specs.append(
            _descriptor(
                spec_id=f"packVersion:{pack_value}",
                origin="parameter_space",
                axis="pack_version",
                parameter="packVersion",
                target="packVersion",
                value=pack_value,
                config=config,
            )
        )
    return specs


def _predeclared_axis(normalized: Mapping[str, Any]) -> tuple[str, str, str, Any]:
    custom_axes: list[tuple[str, str, str, Any]] = []
    if normalized["familyWeights"]:
        custom_axes.append(
            ("family_weights", "familyWeights", "combination", deepcopy(normalized["familyWeights"]))
        )
    if normalized["indicatorPeriods"]:
        custom_axes.append(
            (
                "indicator_periods",
                "indicatorPeriods",
                "combination",
                deepcopy(normalized["indicatorPeriods"]),
            )
        )
    if normalized["packVersion"] != BASELINE_CONFIG["packVersion"]:
        custom_axes.append(
            ("pack_version", "packVersion", "combination", normalized["packVersion"])
        )
    if list(normalized["thresholds"]) != list(BASELINE_CONFIG["thresholds"]):
        custom_axes.append(
            ("thresholds", "thresholds", "combination", deepcopy(normalized["thresholds"]))
        )
    if len(custom_axes) == 1:
        return custom_axes[0]
    return (
        "combination",
        "predeclaredCombination",
        "combination",
        deepcopy(dict(normalized)),
    )


def predeclared_combination_specs() -> list[dict[str, Any]]:
    """Enumera las combinaciones predeclaradas del registro."""
    specs: list[dict[str, Any]] = []
    for name, raw_config in PARAMETER_REGISTRY["predeclaredCombinations"].items():
        normalized = normalize_experiment_config(dict(raw_config))
        axis, parameter, _target, value = _predeclared_axis(normalized)
        single_axis = (
            len(
                [
                    bool(normalized["familyWeights"]),
                    bool(normalized["indicatorPeriods"]),
                    normalized["packVersion"] != BASELINE_CONFIG["packVersion"],
                    list(normalized["thresholds"]) != list(BASELINE_CONFIG["thresholds"]),
                ]
            )
            == 1
        )
        if single_axis and parameter in {"thresholds", "packVersion"}:
            parameter_key = parameter
        else:
            parameter_key = f"predeclaredCombination.{name}"
        specs.append(
            {
                "specId": f"predeclared:{name}",
                "origin": "predeclared_combinations",
                "axis": axis,
                "parameter": parameter,
                "parameterKey": parameter_key,
                "target": str(name),
                "value": deepcopy(value),
                "config": normalized,
                "configHash": experiment_config_hash(normalized),
                "isBaseline": is_baseline_config(normalized),
                "valid": True,
                "validationErrors": [],
            }
        )
    return specs


def enumerate_registered_configs() -> list[dict[str, Any]]:
    """Unión deduplicada por hash de espacio declarado y combinaciones predeclaradas."""
    merged: dict[str, dict[str, Any]] = {}
    for spec in [*enumerate_parameter_space(), *predeclared_combination_specs()]:
        digest = str(spec["configHash"])
        if digest not in merged:
            merged[digest] = {
                "configHash": digest,
                "config": deepcopy(spec["config"]),
                "isBaseline": bool(spec["isBaseline"]),
                "valid": bool(spec.get("valid", True)),
                "validationErrors": list(spec.get("validationErrors") or []),
                "parameterKey": str(spec["parameterKey"]),
                "parameterKeys": [str(spec["parameterKey"])],
                "axes": [str(spec["axis"])],
                "specIds": [str(spec["specId"])],
                "origins": [str(spec["origin"])],
            }
            continue
        item = merged[digest]
        parameter_key = str(spec["parameterKey"])
        if parameter_key not in item["parameterKeys"]:
            item["parameterKeys"].append(parameter_key)
        axis = str(spec["axis"])
        if axis not in item["axes"]:
            item["axes"].append(axis)
        spec_id = str(spec["specId"])
        if spec_id not in item["specIds"]:
            item["specIds"].append(spec_id)
        origin = str(spec["origin"])
        if origin not in item["origins"]:
            item["origins"].append(origin)
        # Prioriza la clave de un parámetro simple frente a una combinación.
        if item["parameterKey"].startswith("predeclaredCombination.") and not parameter_key.startswith(
            "predeclaredCombination."
        ):
            item["parameterKey"] = parameter_key
    for item in merged.values():
        item["axes"] = sorted(item["axes"])
        item["parameterKeys"] = sorted(item["parameterKeys"])
        item["specIds"] = sorted(item["specIds"])
        item["origins"] = sorted(item["origins"])
    return sorted(
        merged.values(),
        key=lambda item: (str(item["parameterKey"]), str(item["configHash"])),
    )


def _traceability_errors(
    baseline_card: Mapping[str, Any],
    candidate_card: Mapping[str, Any],
    normalized: Mapping[str, Any],
) -> list[str]:
    errors: list[str] = []
    if baseline_card.get("barsFingerprint") != candidate_card.get("barsFingerprint"):
        errors.append("La ficha candidata no corresponde a la misma ventana que la línea base.")
    if is_baseline_config(dict(normalized)):
        if dict(candidate_card) != dict(baseline_card):
            errors.append(
                "La configuración base no reproduce bit a bit la ficha congelada de la ventana."
            )
        return errors
    identity = experimental_identity(dict(normalized))
    expected_identity = {
        "engineVersion": identity.get("engineVersion"),
        "indicatorPack": identity.get("indicatorPack"),
        "experimentConfigHash": identity.get("configHash"),
    }
    for key, expected in expected_identity.items():
        if candidate_card.get(key) != expected:
            errors.append(
                f"Identidad incoherente en {key}: "
                f"ficha={candidate_card.get(key)!r} esperado={expected!r}."
            )
    expected_thresholds = normalized.get("thresholds") or []
    card_thresholds = candidate_card.get("thresholds")
    if not isinstance(card_thresholds, Mapping) or len(expected_thresholds) != 2:
        errors.append("La ficha candidata no declara los umbrales de la configuración.")
    else:
        try:
            actual_pair = [
                float(card_thresholds.get("bullishMinPct")),
                float(card_thresholds.get("bearishMaxPct")),
            ]
        except (TypeError, ValueError):
            actual_pair = []
        if actual_pair != [float(expected_thresholds[0]), float(expected_thresholds[1])]:
            errors.append("Los umbrales de la ficha no coinciden con la configuración declarada.")
    periods = normalized.get("indicatorPeriods") or {}
    votes = candidate_card.get("indicatorVotes")
    if periods:
        if not isinstance(votes, list):
            errors.append("La ficha candidata no expone votos de indicadores.")
        else:
            keys = {str(vote.get("key")) for vote in votes if isinstance(vote, Mapping)}
            for indicator, period in periods.items():
                prefix = _PERIOD_PREFIXES.get(str(indicator))
                if prefix is None:
                    continue
                expected_key = f"{prefix}{int(period)}"
                if expected_key not in keys:
                    errors.append(
                        f"El periodo declarado {indicator}={period} no se refleja en la ficha "
                        f"(falta voto {expected_key})."
                    )
    return errors


def _changed_keys(
    baseline_card: Mapping[str, Any],
    candidate_card: Mapping[str, Any],
) -> list[str]:
    keys = set(baseline_card) | set(candidate_card)
    return sorted(key for key in keys if baseline_card.get(key) != candidate_card.get(key))


def classify_card_sensitivity(
    baseline_card: Mapping[str, Any],
    candidate_card: Mapping[str, Any],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Clasifica una ficha candidata frente a la línea base de la misma ventana."""
    base = dict(baseline_card)
    candidate = dict(candidate_card)
    normalized = normalize_experiment_config(dict(BASELINE_CONFIG if config is None else config))
    errors = _traceability_errors(base, candidate, normalized)
    changed_fields = _changed_keys(base, candidate)
    direction_changed = base.get("direction") != candidate.get("direction")
    status_changed = base.get("status") != candidate.get("status")
    decision_changed = direction_changed or status_changed
    percent_changed = any(base.get(key) != candidate.get(key) for key in _PERCENT_KEYS)
    votes_changed = any(base.get(key) != candidate.get(key) for key in _VOTE_KEYS)
    indicator_changed = percent_changed or votes_changed
    identity_changed = any(base.get(key) != candidate.get(key) for key in _IDENTITY_KEYS)
    observable_keys = [
        key
        for key in (set(base) | set(candidate))
        if key not in _IDENTITY_KEYS and key not in _DECISION_KEYS
    ]
    observable_changed = any(base.get(key) != candidate.get(key) for key in observable_keys)

    if errors:
        classification = "traceability_error"
    elif decision_changed:
        classification = "effective_decision"
    elif observable_changed or indicator_changed:
        classification = "indicator_only"
    elif identity_changed:
        classification = "identity_only"
    else:
        classification = "identical"

    return {
        "sensitivityVersion": COMPILER_SENSITIVITY_VERSION,
        "configHash": experiment_config_hash(normalized),
        "classification": classification,
        "traceabilityValid": not errors,
        "traceabilityErrors": errors,
        "baselineCardFingerprint": card_fingerprint(base),
        "candidateCardFingerprint": card_fingerprint(candidate),
        "changedFields": changed_fields,
        "decisionChanged": decision_changed,
        "directionChanged": direction_changed,
        "statusChanged": status_changed,
        "indicatorChanged": indicator_changed,
        "percentChanged": percent_changed,
        "votesChanged": votes_changed,
        "identityChanged": identity_changed,
        "baselineDirection": base.get("direction"),
        "candidateDirection": candidate.get("direction"),
        "baselineStatus": base.get("status"),
        "candidateStatus": candidate.get("status"),
        "baselineMediasMovilesPct": base.get("mediasMovilesPct"),
        "candidateMediasMovilesPct": candidate.get("mediasMovilesPct"),
        "baselineIndicadoresTecnicosPct": base.get("indicadoresTecnicosPct"),
        "candidateIndicadoresTecnicosPct": candidate.get("indicadoresTecnicosPct"),
    }


def evaluate_window_sensitivity(
    bars: Sequence[OhlcvBar],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compila línea base y candidato para una ventana y devuelve la clasificación."""
    window = list(bars)
    normalized = normalize_experiment_config(
        dict(BASELINE_CONFIG if config is None else config)
    )
    baseline_card = build_experimental_card(window, BASELINE_CONFIG)
    candidate_card = build_experimental_card(window, normalized)
    return classify_card_sensitivity(baseline_card, candidate_card, normalized)


def assert_baseline_equivalence(
    bars: Sequence[OhlcvBar],
    config: Mapping[str, Any] | None = None,
) -> bool:
    """Verifica bit a bit que la configuración base sigue siendo la ficha v2 congelada."""
    normalized = normalize_experiment_config(
        dict(BASELINE_CONFIG if config is None else config)
    )
    if not is_baseline_config(normalized):
        raise ValueError("La equivalencia bit a bit solo aplica a la configuración base.")
    window = list(bars)
    frozen = build_technical_analysis_card(window)
    experimental = build_experimental_card(window, normalized)
    if experimental != frozen or card_fingerprint(experimental) != card_fingerprint(frozen):
        raise AssertionError(
            "La configuración base del compilador experimental ya no es idéntica a la ficha v2."
        )
    return True


def _fraction(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(float(count) / float(total), 6)


def assess_lever_evidence(
    baseline_config: Mapping[str, Any] | None,
    candidate_config: Mapping[str, Any],
    windows: Iterable[Sequence[OhlcvBar]],
    *,
    min_decision_change_fraction: float = MIN_DECISION_CHANGE_FRACTION,
    min_indicator_change_fraction: float = MIN_INDICATOR_CHANGE_FRACTION,
) -> dict[str, Any]:
    """Evalúa si un candidato tiene palanca causal observable antes de prerregistrarlo."""
    baseline = normalize_experiment_config(
        dict(BASELINE_CONFIG if baseline_config is None else baseline_config)
    )
    candidate = normalize_experiment_config(dict(candidate_config))
    counts = {
        "effective_decision": 0,
        "indicator_only": 0,
        "identity_only": 0,
        "identical": 0,
        "traceability_error": 0,
    }
    decision_changed = 0
    indicator_changed = 0
    percent_changed = 0
    votes_changed = 0
    identity_changed = 0
    total = 0
    for bars in windows:
        total += 1
        window = list(bars)
        baseline_card = build_experimental_card(window, baseline)
        candidate_card = build_experimental_card(window, candidate)
        result = classify_card_sensitivity(baseline_card, candidate_card, candidate)
        classification = str(result["classification"])
        counts[classification] = counts.get(classification, 0) + 1
        decision_changed += int(bool(result["decisionChanged"]))
        indicator_changed += int(bool(result["indicatorChanged"]))
        percent_changed += int(bool(result["percentChanged"]))
        votes_changed += int(bool(result["votesChanged"]))
        identity_changed += int(bool(result["identityChanged"]))

    decision_fraction = _fraction(decision_changed, total)
    indicator_fraction = _fraction(indicator_changed, total)
    percent_fraction = _fraction(percent_changed, total)
    votes_fraction = _fraction(votes_changed, total)
    reasons: list[str] = []
    if total <= 0:
        classification = "insufficient_sample"
        eligible = False
        reasons.append("Sin ventanas de desarrollo para acreditar la palanca.")
    elif counts["traceability_error"] > 0:
        classification = "traceability_error"
        eligible = False
        reasons.append("La configuración no es trazable hasta la ficha en al menos una ventana.")
    elif decision_fraction >= float(min_decision_change_fraction):
        classification = "effective_lever"
        eligible = True
    elif percent_fraction >= float(min_indicator_change_fraction):
        classification = "indicator_only"
        eligible = False
        reasons.append(
            "Cambia indicadores pero no alcanza la fracción mínima de cambio de dirección o estado."
        )
    elif votes_fraction > 0.0:
        classification = "vote_only"
        eligible = False
        reasons.append("Solo cambia votos internos sin alterar porcentajes ni decisión.")
    elif counts["identity_only"] > 0:
        classification = "inert"
        eligible = False
        reasons.append("Solo cambia identidad o hash; no produce diferencia observable.")
    else:
        classification = "inert"
        eligible = False
        reasons.append("La ficha candidata es idéntica a la línea base.")
    if total > 0 and counts["traceability_error"] == 0 and decision_fraction < float(
        min_decision_change_fraction
    ):
        reasons.append(
            "Fracción de cambio de decisión "
            f"{decision_fraction:.6f} < {float(min_decision_change_fraction):.6f}."
        )
    return {
        "sensitivityVersion": COMPILER_SENSITIVITY_VERSION,
        "gateVersion": LEVER_GATE_VERSION,
        "thresholds": {
            "minDecisionChangeFraction": float(min_decision_change_fraction),
            "minIndicatorChangeFraction": float(min_indicator_change_fraction),
        },
        "baselineConfig": baseline,
        "candidateConfig": candidate,
        "baselineConfigHash": experiment_config_hash(baseline),
        "candidateConfigHash": experiment_config_hash(candidate),
        "windowsEvaluated": total,
        "counts": counts,
        "fractions": {
            "decisionChanged": decision_fraction,
            "indicatorChanged": indicator_fraction,
            "percentChanged": percent_fraction,
            "votesChanged": votes_fraction,
            "identityChanged": _fraction(identity_changed, total),
        },
        "classification": classification,
        "leverEligible": eligible,
        "preregistrable": eligible,
        "reasons": reasons,
    }


def _extract_candidate_config(candidate: Any) -> dict[str, Any]:
    if not isinstance(candidate, Mapping):
        raise ValueError("Cada candidato debe ser una configuración o una hipótesis con proposedChange.")
    if "proposedChange" in candidate:
        change = candidate["proposedChange"]
        if not isinstance(change, Mapping):
            raise ValueError("proposedChange debe ser un objeto de configuración.")
        return dict(change)
    known = set(BASELINE_CONFIG)
    if "config" in candidate and not (set(candidate) & known):
        nested = candidate["config"]
        if not isinstance(nested, Mapping):
            raise ValueError("config debe ser un objeto de configuración.")
        return dict(nested)
    return dict(candidate)


def filter_preregistrable_candidates(
    baseline_config: Mapping[str, Any] | None,
    candidates: Sequence[Any],
    windows: Sequence[Sequence[OhlcvBar]],
    *,
    min_decision_change_fraction: float = MIN_DECISION_CHANGE_FRACTION,
    min_indicator_change_fraction: float = MIN_INDICATOR_CHANGE_FRACTION,
) -> dict[str, Any]:
    """Separa candidatos con palanca acreditada de los inertes o solo-voto."""
    accepted: list[Any] = []
    rejected: list[dict[str, Any]] = []
    assessments: list[dict[str, Any]] = []
    for index, candidate in enumerate(candidates):
        config = _extract_candidate_config(candidate)
        assessment = assess_lever_evidence(
            baseline_config,
            config,
            windows,
            min_decision_change_fraction=min_decision_change_fraction,
            min_indicator_change_fraction=min_indicator_change_fraction,
        )
        assessments.append(
            {
                "candidateIndex": index,
                "candidateConfigHash": assessment["candidateConfigHash"],
                "classification": assessment["classification"],
                "leverEligible": assessment["leverEligible"],
                "reasons": assessment["reasons"],
            }
        )
        if assessment["leverEligible"]:
            accepted.append(deepcopy(candidate))
        else:
            rejected.append(
                {
                    "candidate": deepcopy(candidate),
                    "assessment": assessment,
                }
            )
    return {
        "sensitivityVersion": COMPILER_SENSITIVITY_VERSION,
        "gateVersion": LEVER_GATE_VERSION,
        "thresholds": {
            "minDecisionChangeFraction": float(min_decision_change_fraction),
            "minIndicatorChangeFraction": float(min_indicator_change_fraction),
        },
        "windowsEvaluated": len(windows),
        "acceptedCount": len(accepted),
        "rejectedCount": len(rejected),
        "accepted": accepted,
        "rejected": rejected,
        "assessments": assessments,
    }


# Alias explícito para consumidores que documentan la versión del registro.
SENSITIVITY_REGISTRY_VERSION = PARAMETER_REGISTRY_VERSION
SENSITIVITY_MIN_BARS = MIN_BARS

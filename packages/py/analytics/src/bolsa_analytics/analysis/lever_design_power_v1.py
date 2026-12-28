"""Potencia real por pliegue walk-forward de los contrastes finalistas ADR-059.2.

Módulo puro de solo lectura que, a partir de firmas ya recompiladas en memoria:

1. Descompone cada firma en episodios no solapados con separación mínima
   ``WINDOW_BARS``.
2. Asigna cada episodio a los pliegues walk-forward congelados de su ciclo
   (tres pliegues por ciclo) aplicando la regla de purga por horizonte: un
   episodio cuya ventana de medición de ``WINDOW_BARS`` velas termina después
   del corte del pliegue no cuenta en ese pliegue.
3. Calcula la potencia real por ciclo y pliegue sin promediar y dictamina
   ``S4`` con el mínimo observado frente a ``MIN_FOLD_CLOSED``.
4. Compara las firmas residuales de los finalistas para justificar su no
   redundancia y propone el alpha ajustado para las familias definitivas sin
   alterar el alpha histórico ni aplicarlo retroactivamente.

No consulta la red, no abre el hold-out, no escribe en el ledger ni en la base
de datos, no modifica el compilador ni el perfil operativo y no sella
hipótesis (``improvementDemonstrated=false``, ``activationAllowed=false``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from bolsa_analytics.analysis.experiment_v1 import (
    ALPHA,
    EMBARGO_BARS,
    HOLDOUT_FRACTION,
    MIN_CLOSED_OPERABLE,
    MIN_EPISODES_FOR_HYPOTHESIS,
    MIN_FOLD_CLOSED,
    WALK_FORWARD_FOLDS,
    adjusted_alpha,
)
from bolsa_analytics.analysis.lever_design_review_v1 import (
    AT_RISK_VERDICT,
    CRITERIA_IDS,
    EVALUABLE_VERDICT,
    NOT_EVALUABLE_VERDICT,
    SAMPLE_DEPENDENT_CRITERIA,
    parse_window_key,
)
from bolsa_analytics.analysis.lever_design_v1 import (
    HIGH_OVERLAP_JACCARD_THRESHOLD,
    pair_comparison,
)
from bolsa_analytics.analysis.outcome_v1 import WINDOW_BARS

LEVER_DESIGN_POWER_VERSION = "lever_design_power_v1"

POWER_FOLD_POLICY = (
    "Cada firma se descompone en episodios no solapados con separación mínima "
    "de WINDOW_BARS velas dentro de cada (ciclo, activo). Cada episodio se "
    "asigna al pliegue walk-forward congelado de su ciclo cuya ventana de "
    "fechas contiene la fecha del episodio. Un episodio cuenta en el pliegue "
    "solo si su ventana de medición de WINDOW_BARS velas termina dentro del "
    "pliegue; si cruza el corte, queda purgado y no se reasigna. S4 se dictamina "
    "con el mínimo real de episodios por pliegue entre todos los ciclos y "
    "pliegues, sin dividir el total entre el número de pliegues."
)
REDUNDANCY_POLICY = (
    "Los finalistas se comparan con su firma de contraste: la firma residual "
    "frente a thresholds para los representantes no thresholds y la firma "
    "propia para unit_thresholds. Se informa además la comparación con la "
    "firma completa del par de foco para que la decisión humana sobre el eje "
    "compartido sea explícita."
)
MULTIPLICITY_POLICY = (
    "El alpha ajustado por Bonferroni se recalcula solo como propuesta sobre "
    "cada familia definitiva. El alpha histórico de 28 borradores se conserva "
    "y el nuevo alpha no se aplica retroactivamente a resultados observados."
)


def classify_sample(
    episodes: int,
    *,
    min_closed_operable: int = MIN_CLOSED_OPERABLE,
    min_episodes_for_hypothesis: int = MIN_EPISODES_FOR_HYPOTHESIS,
) -> str:
    """Clasificación de potencia por muestra de episodios no solapados."""
    if int(episodes) >= int(min_closed_operable):
        return EVALUABLE_VERDICT
    if int(episodes) >= int(min_episodes_for_hypothesis):
        return AT_RISK_VERDICT
    return NOT_EVALUABLE_VERDICT


def classify_fold(
    minimum_episodes_per_fold: int,
    *,
    min_fold_closed: int = MIN_FOLD_CLOSED,
) -> str:
    """Clasificación S4 con el mínimo real de episodios por pliegue."""
    if int(minimum_episodes_per_fold) >= int(min_fold_closed):
        return EVALUABLE_VERDICT
    if int(minimum_episodes_per_fold) >= 1:
        return AT_RISK_VERDICT
    return NOT_EVALUABLE_VERDICT


def episodes_from_windows(
    windows: Iterable[Any],
    *,
    window_bars: int = WINDOW_BARS,
) -> list[dict[str, Any]]:
    """Descompone una firma en episodios no solapados por (ciclo, activo)."""
    unique = {str(item) for item in windows}
    keys = sorted(parse_window_key(str(item)) for item in unique)
    grouped: dict[tuple[int, str], list[tuple[str, int]]] = {}
    for cycle, asset, as_of, bars_count in keys:
        grouped.setdefault((cycle, asset), []).append((as_of, bars_count))
    episodes: list[dict[str, Any]] = []
    for (cycle, asset), group in sorted(grouped.items()):
        ordered = sorted(group, key=lambda item: (item[1], item[0]))
        last_bars: int | None = None
        for as_of, bars_count in ordered:
            if last_bars is None or bars_count - last_bars >= int(window_bars):
                episodes.append(
                    {
                        "cycle": int(cycle),
                        "asset": str(asset),
                        "startAsOf": str(as_of),
                        "startBars": int(bars_count),
                    }
                )
                last_bars = int(bars_count)
    return episodes


def _fold_lookup(
    folds_by_cycle: Mapping[int, Sequence[Mapping[str, Any]]],
) -> dict[int, list[dict[str, Any]]]:
    lookup: dict[int, list[dict[str, Any]]] = {}
    for cycle_key, raw_folds in folds_by_cycle.items():
        cycle = int(cycle_key)
        entries: list[dict[str, Any]] = []
        for raw in sorted(raw_folds, key=lambda item: int(item["fold"])):
            entries.append(
                {
                    "cycle": cycle,
                    "fold": int(raw["fold"]),
                    "startDate": str(raw["startDate"]),
                    "endDate": str(raw["endDate"]),
                    "purgedBeforeStart": bool(raw.get("purgedBeforeStart", True)),
                    "embargoBars": int(raw.get("embargoBars") or EMBARGO_BARS),
                    "horizonBars": int(raw.get("horizonBars") or WINDOW_BARS),
                }
            )
        lookup[cycle] = entries
    return lookup


def _find_fold(
    entries: Sequence[Mapping[str, Any]],
    as_of: str,
) -> Mapping[str, Any] | None:
    for entry in entries:
        if str(entry["startDate"]) <= str(as_of) <= str(entry["endDate"]):
            return entry
    return None


def fold_power_control(
    *,
    config_hash: str,
    hypothesis_id: str | None,
    parameter_key: str | None,
    structural_group: str | None,
    episode_basis: str,
    windows: Iterable[Any],
    total_windows: int,
    folds_by_cycle: Mapping[int, Sequence[Mapping[str, Any]]],
    bar_dates_by_cycle: Mapping[int, Mapping[str, Sequence[str]]],
    min_closed_operable: int = MIN_CLOSED_OPERABLE,
    min_episodes_for_hypothesis: int = MIN_EPISODES_FOR_HYPOTHESIS,
    min_fold_closed: int = MIN_FOLD_CLOSED,
    walk_forward_folds: int = WALK_FORWARD_FOLDS,
    embargo_bars: int = EMBARGO_BARS,
    window_bars: int = WINDOW_BARS,
    holdout_fraction: float = HOLDOUT_FRACTION,
) -> dict[str, Any]:
    """Potencia real por ciclo y pliegue para un contraste finalista."""
    episodes = episodes_from_windows(windows, window_bars=window_bars)
    fold_lookup = _fold_lookup(folds_by_cycle)
    fold_entries: list[dict[str, Any]] = []
    entry_by_key: dict[tuple[int, int], dict[str, Any]] = {}
    for cycle in sorted(fold_lookup):
        for entry in fold_lookup[cycle]:
            record = {
                **entry,
                "episodes": 0,
                "episodesByAsset": {},
                "purgedByFoldBoundary": 0,
                "purgedByAsset": {},
            }
            fold_entries.append(record)
            entry_by_key[(int(cycle), int(entry["fold"]))] = record

    episodes_by_cycle: dict[str, int] = {}
    episodes_by_asset: dict[str, int] = {}
    assigned = 0
    purged = 0
    unassigned = 0
    for episode in episodes:
        cycle = int(episode["cycle"])
        asset = str(episode["asset"])
        as_of = str(episode["startAsOf"])
        episodes_by_cycle[str(cycle)] = episodes_by_cycle.get(str(cycle), 0) + 1
        episodes_by_asset[asset] = episodes_by_asset.get(asset, 0) + 1
        entries = fold_lookup.get(cycle, [])
        fold = _find_fold(entries, as_of)
        if fold is None:
            unassigned += 1
            continue
        record = entry_by_key[(cycle, int(fold["fold"]))]
        asset_dates = list((bar_dates_by_cycle.get(cycle) or {}).get(asset) or [])
        exit_index = int(episode["startBars"]) + int(window_bars) - 1
        exit_date = (
            str(asset_dates[exit_index])
            if 0 <= exit_index < len(asset_dates)
            else None
        )
        if exit_date is not None and exit_date <= str(fold["endDate"]):
            record["episodes"] = int(record["episodes"]) + 1
            record["episodesByAsset"][asset] = (
                int(record["episodesByAsset"].get(asset) or 0) + 1
            )
            assigned += 1
        else:
            record["purgedByFoldBoundary"] = (
                int(record["purgedByFoldBoundary"]) + 1
            )
            record["purgedByAsset"][asset] = (
                int(record["purgedByAsset"].get(asset) or 0) + 1
            )
            purged += 1

    fold_counts = [int(record["episodes"]) for record in fold_entries]
    minimum = min(fold_counts) if fold_counts else 0
    maximum = max(fold_counts) if fold_counts else 0
    minimum_by_cycle: dict[str, int] = {}
    for cycle in sorted(fold_lookup):
        counts = [
            int(record["episodes"])
            for record in fold_entries
            if int(record["cycle"]) == cycle
        ]
        minimum_by_cycle[str(cycle)] = min(counts) if counts else 0

    episodes_total = len(episodes)
    sample_verdict = classify_sample(
        episodes_total,
        min_closed_operable=min_closed_operable,
        min_episodes_for_hypothesis=min_episodes_for_hypothesis,
    )
    fold_verdict = classify_fold(minimum, min_fold_closed=min_fold_closed)
    criteria: dict[str, str] = {}
    for criterion_id in CRITERIA_IDS:
        if criterion_id in SAMPLE_DEPENDENT_CRITERIA:
            criteria[criterion_id] = sample_verdict
        elif criterion_id == "S4_walk_forward_embargo":
            criteria[criterion_id] = fold_verdict
        else:
            criteria[criterion_id] = EVALUABLE_VERDICT
    if NOT_EVALUABLE_VERDICT in criteria.values():
        coverage = NOT_EVALUABLE_VERDICT
    elif AT_RISK_VERDICT in criteria.values():
        coverage = AT_RISK_VERDICT
    else:
        coverage = EVALUABLE_VERDICT

    return {
        "configHash": str(config_hash),
        "hypothesisId": hypothesis_id,
        "parameterKey": parameter_key,
        "structuralGroup": structural_group,
        "episodeBasis": str(episode_basis),
        "windows": int(total_windows),
        "episodes": episodes_total,
        "episodesByCycle": dict(sorted(episodes_by_cycle.items())),
        "episodesByAsset": dict(sorted(episodes_by_asset.items())),
        "episodesByFold": fold_entries,
        "foldCount": len(fold_entries),
        "episodesPerFold": minimum,
        "minimumEpisodesPerFold": minimum,
        "maximumEpisodesPerFold": maximum,
        "minimumEpisodesPerFoldByCycle": dict(sorted(minimum_by_cycle.items())),
        "episodesAssignedToFolds": assigned,
        "episodesPurgedByFoldBoundary": purged,
        "episodesOutsideFolds": unassigned,
        "meetsMinClosedOperable": episodes_total >= int(min_closed_operable),
        "holdoutEpisodesEstimate": int(episodes_total * float(holdout_fraction)),
        "sampleVerdict": sample_verdict,
        "foldVerdict": fold_verdict,
        "criteria": criteria,
        "coverageVerdict": coverage,
        "constants": {
            "minClosedOperable": int(min_closed_operable),
            "minEpisodesForHypothesis": int(min_episodes_for_hypothesis),
            "minFoldClosed": int(min_fold_closed),
            "walkForwardFolds": int(walk_forward_folds),
            "embargoBars": int(embargo_bars),
            "measurementWindowBars": int(window_bars),
            "holdoutFraction": float(holdout_fraction),
        },
    }


def redundancy_control(
    finalists: Sequence[Mapping[str, Any]],
    basis_signatures: Mapping[str, Iterable[Any]],
    *,
    full_signatures: Mapping[str, Iterable[Any]] | None = None,
    focus_hypothesis_ids: Sequence[tuple[str, str]] = (),
    jaccard_threshold: float = HIGH_OVERLAP_JACCARD_THRESHOLD,
) -> dict[str, Any]:
    """Solapamiento entre las firmas de contraste de los finalistas."""
    ordered = sorted(finalists, key=lambda item: str(item.get("configHash") or ""))
    by_hash = {str(item.get("configHash") or ""): item for item in ordered}
    hashes = list(by_hash)
    sets = {
        digest: {str(item) for item in (basis_signatures.get(digest) or ())}
        for digest in hashes
    }
    pairs: list[dict[str, Any]] = []
    classification_counts = {
        "equivalent": 0,
        "containment": 0,
        "high_overlap": 0,
        "partial_overlap": 0,
        "disjoint": 0,
    }
    for index, left in enumerate(hashes):
        for right in hashes[index + 1 :]:
            comparison = pair_comparison(
                sets[left], sets[right], jaccard_threshold=jaccard_threshold
            )
            left_size = int(comparison["leftSize"])
            right_size = int(comparison["rightSize"])
            intersection = int(comparison["intersection"])
            entry = {
                "left": left,
                "right": right,
                "leftHypothesisId": by_hash[left].get("hypothesisId"),
                "rightHypothesisId": by_hash[right].get("hypothesisId"),
                "leftGroup": by_hash[left].get("structuralGroup"),
                "rightGroup": by_hash[right].get("structuralGroup"),
                "sameParameterKey": by_hash[left].get("parameterKey")
                == by_hash[right].get("parameterKey"),
                "intersection": intersection,
                "union": int(comparison["union"]),
                "jaccard": comparison["jaccard"],
                "overlapCoefficient": comparison["overlapCoefficient"],
                "conditionalRightGivenLeft": (
                    round(float(intersection) / float(left_size), 6)
                    if left_size > 0
                    else 0.0
                ),
                "conditionalLeftGivenRight": (
                    round(float(intersection) / float(right_size), 6)
                    if right_size > 0
                    else 0.0
                ),
                "containment": comparison["containment"],
                "classification": comparison["classification"],
                "redundant": bool(comparison["redundant"]),
            }
            pairs.append(entry)
            classification_counts[str(comparison["classification"])] += 1

    focus_pairs: list[dict[str, Any]] = []
    full_focus_pairs: list[dict[str, Any]] = []
    focus_set = {(str(left), str(right)) for left, right in focus_hypothesis_ids}
    for entry in pairs:
        pair_ids = {str(entry["leftHypothesisId"]), str(entry["rightHypothesisId"])}
        if focus_set and any(
            {str(left), str(right)} == pair_ids for left, right in focus_set
        ):
            focus_pairs.append(entry)

    if full_signatures is not None and focus_hypothesis_ids:
        full_sets = {
            digest: {str(item) for item in (full_signatures.get(digest) or ())}
            for digest in hashes
        }
        for left_id, right_id in focus_hypothesis_ids:
            left = next(
                (
                    digest
                    for digest in hashes
                    if str(by_hash[digest].get("hypothesisId")) == str(left_id)
                ),
                None,
            )
            right = next(
                (
                    digest
                    for digest in hashes
                    if str(by_hash[digest].get("hypothesisId")) == str(right_id)
                ),
                None,
            )
            if left is None or right is None:
                continue
            comparison = pair_comparison(
                full_sets[left], full_sets[right], jaccard_threshold=jaccard_threshold
            )
            left_size = int(comparison["leftSize"])
            right_size = int(comparison["rightSize"])
            intersection = int(comparison["intersection"])
            full_focus_pairs.append(
                {
                    "basis": "full_signature",
                    "left": left,
                    "right": right,
                    "leftHypothesisId": left_id,
                    "rightHypothesisId": right_id,
                    "leftGroup": by_hash[left].get("structuralGroup"),
                    "rightGroup": by_hash[right].get("structuralGroup"),
                    "sameParameterKey": by_hash[left].get("parameterKey")
                    == by_hash[right].get("parameterKey"),
                    "intersection": intersection,
                    "union": int(comparison["union"]),
                    "jaccard": comparison["jaccard"],
                    "overlapCoefficient": comparison["overlapCoefficient"],
                    "conditionalRightGivenLeft": (
                        round(float(intersection) / float(left_size), 6)
                        if left_size > 0
                        else 0.0
                    ),
                    "conditionalLeftGivenRight": (
                        round(float(intersection) / float(right_size), 6)
                        if right_size > 0
                        else 0.0
                    ),
                    "containment": comparison["containment"],
                    "classification": comparison["classification"],
                    "redundant": bool(comparison["redundant"]),
                }
            )
    same_axis_pairs = [
        entry
        for entry in pairs
        if entry["sameParameterKey"]
    ]
    return {
        "policy": REDUNDANCY_POLICY,
        "jaccardThreshold": float(jaccard_threshold),
        "basis": "residual_or_own_signature",
        "finalists": hashes,
        "pairComparisons": pairs,
        "pairsByClassification": dict(classification_counts),
        "redundantPairs": [entry for entry in pairs if entry["redundant"]],
        "sameAxisPairs": same_axis_pairs,
        "focusHypothesisPairs": focus_pairs,
        "fullSignatureFocusPairs": full_focus_pairs,
        "summary": {
            "finalists": len(hashes),
            "pairsCompared": len(pairs),
            "redundantPairs": sum(1 for entry in pairs if entry["redundant"]),
            "sameAxisPairs": len(same_axis_pairs),
            "focusPairs": len(focus_pairs),
        },
    }


def multiplicity_options(
    finalists: Sequence[Mapping[str, Any]],
    family_definitions: Sequence[Mapping[str, Any]],
    *,
    original_family_size: int = 28,
    alpha: float = ALPHA,
) -> dict[str, Any]:
    """Propone alpha ajustado por familia definitiva sin tocar el histórico."""
    by_id = {
        str(item.get("hypothesisId")): item for item in finalists
    }
    by_hash = {
        str(item.get("configHash")): item for item in finalists
    }
    options: list[dict[str, Any]] = []
    for definition in family_definitions:
        identifiers = [str(item) for item in (definition.get("hypothesisIds") or [])]
        hashes: list[str] = []
        resolved_ids: list[str] = []
        for identifier in identifiers:
            if identifier in by_id:
                hashes.append(str(by_id[identifier].get("configHash")))
                resolved_ids.append(str(by_id[identifier].get("hypothesisId")))
            elif identifier in by_hash:
                hashes.append(identifier)
                resolved_ids.append(str(by_hash[identifier].get("hypothesisId")))
            else:
                raise RuntimeError(
                    f"Contraste de familia desconocido para el artefacto: {identifier!r}."
                )
        unique_hashes = sorted(set(hashes))
        options.append(
            {
                "option": str(definition.get("option") or ""),
                "label": str(definition.get("label") or ""),
                "hypothesisIds": sorted(set(resolved_ids)),
                "familySize": len(unique_hashes),
                "adjustedAlpha": round(
                    adjusted_alpha(len(unique_hashes), alpha), 6
                ),
                "configHashes": unique_hashes,
                "requiresHumanAuthorizationBeforeSealing": True,
            }
        )
    return {
        "policy": MULTIPLICITY_POLICY,
        "alpha": float(alpha),
        "originalFamilySize": int(original_family_size),
        "originalAdjustedAlpha": round(
            adjusted_alpha(int(original_family_size), alpha), 6
        ),
        "historicalAlphaRetained": round(
            adjusted_alpha(int(original_family_size), alpha), 6
        ),
        "recalculationRequiredBeforeSealing": True,
        "notAppliedRetroactively": True,
        "options": options,
        "decisionStatus": "PENDIENTE DE DECISION HUMANA",
    }


def build_power_summary(
    power_by_fold: Sequence[Mapping[str, Any]],
    redundancy: Mapping[str, Any],
    multiplicity: Mapping[str, Any],
    *,
    previous_evaluable: int | None = None,
) -> dict[str, Any]:
    """Síntesis de gobernanza del hito de potencia (sin sellar nada)."""
    counts = {
        EVALUABLE_VERDICT: 0,
        AT_RISK_VERDICT: 0,
        NOT_EVALUABLE_VERDICT: 0,
    }
    for item in power_by_fold:
        counts[str(item["coverageVerdict"])] = (
            int(counts.get(str(item["coverageVerdict"]), 0)) + 1
        )
    return {
        "finalistsEvaluated": len(power_by_fold),
        "realFoldCoverageEvaluable": counts[EVALUABLE_VERDICT],
        "realFoldCoverageAtRisk": counts[AT_RISK_VERDICT],
        "realFoldCoverageNotEvaluable": counts[NOT_EVALUABLE_VERDICT],
        "previousReviewCoverageEvaluable": (
            None if previous_evaluable is None else int(previous_evaluable)
        ),
        "minimumEpisodesPerFold": min(
            (int(item["minimumEpisodesPerFold"]) for item in power_by_fold),
            default=0,
        ),
        "maximumEpisodesPerFold": max(
            (int(item["maximumEpisodesPerFold"]) for item in power_by_fold),
            default=0,
        ),
        "sameAxisPairs": int((redundancy.get("summary") or {}).get("sameAxisPairs") or 0),
        "familyOptions": len(multiplicity.get("options") or []),
        "hypothesesSealed": 0,
        "hypothesesAuthorizedForPreregistration": [],
        "preregistrationAuthorized": False,
        "sealed": False,
        "improvementDemonstrated": False,
        "activationAllowed": False,
        "usedHoldout": False,
        "holdoutNotOpened": True,
    }

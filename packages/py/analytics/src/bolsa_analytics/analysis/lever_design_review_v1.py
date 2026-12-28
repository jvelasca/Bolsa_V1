"""Revisión de diseño v1 de las palancas validadas ADR-059.2 (solo lectura).

Módulo puro que evalúa los tres controles recomendados por el dictamen de
auditoría antes de sellar los borradores ``H-DESIGN-01..28``:

1. **Independencia estadística:** margen y solapamiento entre las firmas de los
   28 representantes, con grafo de redundancia y componentes de observaciones
   correlacionadas.
2. **Identificabilidad:** ``thresholds`` se trata como eje estructural propio
   (``unit_thresholds``) y no absorbe al resto; para cada uno de los otros 27
   representantes se calcula la firma residual frente a ``thresholds`` y se
   dictamina si es identificable con los episodios no solapados disponibles.
3. **Potencia y cobertura:** se clasifica cada criterio ``S1``–``S5``,
   ``R1``–``R2`` e ``I1``–``I2`` como ``evaluable``, ``at_risk`` o
   ``not_evaluable`` según los episodios no solapados disponibles.

Además recalcula el alpha ajustado por Bonferroni sobre la familia definitiva
propuesta (``1`` ``thresholds`` más los representantes identificables).

No consulta la red, no abre el hold-out, no escribe en el ledger ni en la base
de datos, no modifica el compilador ni el perfil operativo y no demuestra
mejora empírica (``improvementDemonstrated=false``, ``activationAllowed=false``).
No sella hipótesis: los borradores siguen siendo propuestas.
"""

from __future__ import annotations

import hashlib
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
from bolsa_analytics.analysis.lever_design_v1 import (
    HIGH_OVERLAP_JACCARD_THRESHOLD,
    pair_comparison,
)
from bolsa_analytics.analysis.outcome_v1 import WINDOW_BARS

LEVER_DESIGN_REVIEW_VERSION = "lever_design_review_v1"

THRESHOLDS_STRUCTURAL_GROUP = "thresholds"
THRESHOLDS_CONTRAST_UNIT_ID = "unit_thresholds"

INDEPENDENT_VERDICT = "independent"
CORRELATED_CLUSTER_VERDICT = "correlated_cluster"

IDENTIFIABLE_VERDICT = "identifiable"
DILUTED_VERDICT = "diluted_by_thresholds"
NOT_IDENTIFIABLE_VERDICT = "not_identifiable"

EVALUABLE_VERDICT = "evaluable"
AT_RISK_VERDICT = "at_risk"
NOT_EVALUABLE_VERDICT = "not_evaluable"

CRITERIA_IDS: tuple[str, ...] = (
    "S1_joint_gates",
    "S2_min_sample",
    "S3_no_degradation",
    "S4_walk_forward_embargo",
    "S5_expectancy_separate",
    "R1_gate_failure",
    "R2_material_degradation",
    "I1_insufficient_sample",
    "I2_preconditions",
)
SAMPLE_DEPENDENT_CRITERIA: tuple[str, ...] = (
    "S1_joint_gates",
    "S2_min_sample",
    "S3_no_degradation",
    "S5_expectancy_separate",
    "R1_gate_failure",
    "R2_material_degradation",
)
STRUCTURAL_CRITERIA: tuple[str, ...] = (
    "I1_insufficient_sample",
    "I2_preconditions",
)

INDEPENDENCE_POLICY = (
    "Dos representantes con firma equivalente, con contención o con Jaccard >= "
    "umbral comparten ventanas de decisión y no son observaciones independientes: "
    "se agrupan en un mismo componente correlacionado. Los episodios no solapados "
    "se cuentan con separación mínima de WINDOW_BARS velas dentro de cada "
    "(ciclo, activo)."
)
IDENTIFIABILITY_POLICY = (
    "thresholds se trata como eje estructural propio (unit_thresholds) y no "
    "absorbe al resto de representantes. Para cada palanca restante la firma "
    "residual es su firma de cambio de decisión menos la firma de thresholds; es "
    "identificable si conserva al menos MIN_CLOSED_OPERABLE episodios no "
    "solapados propios, está diluida si conserva entre 1 y 19 y no es "
    "identificable si no conserva ninguno."
)
POWER_COVERAGE_POLICY = (
    "La base de episodios es la firma residual frente a thresholds para las "
    "palancas restantes y la firma propia para unit_thresholds. Un criterio de "
    "muestra es evaluable con >= MIN_CLOSED_OPERABLE episodios no solapados, "
    "at_risk entre MIN_EPISODES_FOR_HYPOTHESIS y MIN_CLOSED_OPERABLE-1 y "
    "not_evaluable por debajo de MIN_EPISODES_FOR_HYPOTHESIS. S4 es evaluable si "
    "los episodios por pliegue walk-forward alcanzan MIN_FOLD_CLOSED. I1 e I2 son "
    "siempre decidibles porque dependen del recuento de muestra y de las "
    "precondiciones selladas."
)
MULTIPLICITY_RULE = (
    "El alpha ajustado por Bonferroni debe recalcularse sobre el conjunto "
    "definitivo de hipotesis selladas: si cambia el numero de contrastes, se "
    "recalcula antes del sellado."
)

WindowKey = tuple[int, str, str, int]


def parse_window_key(key: str) -> WindowKey:
    """Descompone una clave ``c{cycle}|{asset}|{as_of}|{bars_count}``."""
    parts = str(key).split("|")
    if len(parts) != 4 or not parts[0].startswith("c"):
        raise ValueError(f"Clave de ventana inválida: {key!r}.")
    try:
        cycle = int(parts[0][1:])
        bars_count = int(parts[3])
    except ValueError as error:
        raise ValueError(f"Clave de ventana inválida: {key!r}.") from error
    return cycle, parts[1], parts[2], bars_count


def _normalized_windows(windows: Iterable[Any]) -> frozenset[str]:
    return frozenset(str(item) for item in windows)


def _window_metrics(
    windows: Iterable[Any],
    *,
    window_bars: int = WINDOW_BARS,
) -> dict[str, Any]:
    keys = sorted(parse_window_key(str(item)) for item in _normalized_windows(windows))
    grouped: dict[tuple[int, str], list[tuple[str, int]]] = {}
    for cycle, asset, as_of, bars_count in keys:
        grouped.setdefault((cycle, asset), []).append((as_of, bars_count))
    episodes_by_cycle: dict[str, int] = {}
    episodes_by_asset: dict[str, int] = {}
    total_episodes = 0
    for (cycle, asset), group in sorted(grouped.items()):
        ordered = sorted(group, key=lambda item: (item[1], item[0]))
        last_bars: int | None = None
        episodes = 0
        for _, bars_count in ordered:
            if last_bars is None or bars_count - last_bars >= int(window_bars):
                episodes += 1
                last_bars = bars_count
        total_episodes += episodes
        episodes_by_cycle[str(cycle)] = episodes_by_cycle.get(str(cycle), 0) + episodes
        episodes_by_asset[asset] = episodes_by_asset.get(asset, 0) + episodes
    cycles = sorted({cycle for cycle, _, _, _ in keys})
    return {
        "rawWindows": len(keys),
        "distinctDates": len({as_of for _, _, as_of, _ in keys}),
        "distinctAssets": len({asset for _, asset, _, _ in keys}),
        "distinctCycles": cycles,
        "nonOverlappingEpisodes": total_episodes,
        "episodesPerCycle": dict(sorted(episodes_by_cycle.items())),
        "episodesPerAsset": dict(sorted(episodes_by_asset.items())),
    }


def window_metrics(
    windows: Iterable[Any],
    *,
    window_bars: int = WINDOW_BARS,
) -> dict[str, Any]:
    """Métricas de muestra de una firma: ventanas, fechas y episodios no solapados."""
    return _window_metrics(windows, window_bars=window_bars)


def _component_clusters(
    ordered: Sequence[str],
    redundant_pairs: Sequence[Mapping[str, Any]],
) -> list[list[str]]:
    parent: dict[str, str] = {digest: digest for digest in ordered}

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
        if ordered.index(left_root) <= ordered.index(right_root):
            parent[right_root] = left_root
        else:
            parent[left_root] = right_root

    for pair in redundant_pairs:
        left = str(pair["left"])
        right = str(pair["right"])
        if left in parent and right in parent:
            union(left, right)
    components: dict[str, list[str]] = {}
    for digest in ordered:
        components.setdefault(find(digest), []).append(digest)
    ordered_components = sorted(
        components.values(), key=lambda members: ordered.index(members[0])
    )
    return [sorted(members, key=ordered.index) for members in ordered_components]


def independence_control(
    representatives: Sequence[Mapping[str, Any]],
    signatures: Mapping[str, Iterable[Any]],
    *,
    jaccard_threshold: float = HIGH_OVERLAP_JACCARD_THRESHOLD,
    window_bars: int = WINDOW_BARS,
) -> dict[str, Any]:
    """Control de independencia estadística entre los representantes."""
    ordered = sorted(representatives, key=lambda item: str(item.get("configHash") or ""))
    hashes = [str(item.get("configHash") or "") for item in ordered]
    by_hash = {str(item.get("configHash") or ""): item for item in ordered}
    sets = {
        digest: _normalized_windows(signatures.get(digest) or ()) for digest in hashes
    }
    pair_entries: list[dict[str, Any]] = []
    redundant_pairs: list[dict[str, Any]] = []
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
            left_size = comparison["leftSize"]
            right_size = comparison["rightSize"]
            intersection = comparison["intersection"]
            entry = {
                "left": left,
                "right": right,
                "leftGroup": by_hash[left].get("structuralGroup"),
                "rightGroup": by_hash[right].get("structuralGroup"),
                "intersection": intersection,
                "union": comparison["union"],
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
                "redundant": comparison["redundant"],
            }
            pair_entries.append(entry)
            classification_counts[comparison["classification"]] += 1
            if comparison["redundant"]:
                redundant_pairs.append(
                    {
                        "left": left,
                        "right": right,
                        "classification": comparison["classification"],
                        "containment": comparison["containment"],
                        "intersection": intersection,
                        "jaccard": comparison["jaccard"],
                    }
                )
    components = _component_clusters(hashes, redundant_pairs)
    clusters: list[dict[str, Any]] = []
    cluster_by_member: dict[str, str] = {}
    for members in components:
        if len(members) < 2:
            continue
        cluster_id = f"cluster_{len(clusters) + 1:02d}"
        clusters.append(
            {
                "clusterId": cluster_id,
                "members": members,
                "size": len(members),
            }
        )
        for member in members:
            cluster_by_member[member] = cluster_id
    correlated_with: dict[str, list[str]] = {digest: [] for digest in hashes}
    for pair in redundant_pairs:
        correlated_with[str(pair["left"])].append(str(pair["right"]))
        correlated_with[str(pair["right"])].append(str(pair["left"]))
    details: list[dict[str, Any]] = []
    independent_members: list[str] = []
    for digest in hashes:
        metrics = _window_metrics(sets[digest], window_bars=window_bars)
        cluster_id = cluster_by_member.get(digest)
        verdict = CORRELATED_CLUSTER_VERDICT if cluster_id else INDEPENDENT_VERDICT
        if not cluster_id:
            independent_members.append(digest)
        details.append(
            {
                "configHash": digest,
                "parameterKey": by_hash[digest].get("parameterKey"),
                "structuralGroup": by_hash[digest].get("structuralGroup"),
                "hypothesisId": by_hash[digest].get("hypothesisId"),
                "metrics": metrics,
                "independenceVerdict": verdict,
                "clusterId": cluster_id,
                "correlatedWith": sorted(correlated_with[digest]),
            }
        )
    effective_observations = len(clusters) + len(independent_members)
    return {
        "jaccardThreshold": float(jaccard_threshold),
        "windowBars": int(window_bars),
        "policy": INDEPENDENCE_POLICY,
        "representatives": details,
        "pairComparisons": pair_entries,
        "redundantPairs": redundant_pairs,
        "pairsByClassification": dict(classification_counts),
        "clusters": clusters,
        "independentRepresentatives": sorted(independent_members),
        "summary": {
            "representatives": len(hashes),
            "pairsCompared": len(pair_entries),
            "redundantPairs": len(redundant_pairs),
            "clusters": len(clusters),
            "clusteredRepresentatives": len(hashes) - len(independent_members),
            "independentRepresentatives": len(independent_members),
            "effectiveIndependentObservations": effective_observations,
            "maxClusterSize": max((item["size"] for item in clusters), default=1),
        },
    }


def _thresholds_representative(
    representatives: Sequence[Mapping[str, Any]],
    *,
    thresholds_config_hash: str | None = None,
) -> Mapping[str, Any]:
    if thresholds_config_hash:
        for item in representatives:
            if str(item.get("configHash") or "") == thresholds_config_hash:
                return item
        raise RuntimeError(
            "thresholds_config_hash no corresponde a ningún representante: "
            f"{thresholds_config_hash!r}."
        )
    candidates = [
        item
        for item in representatives
        if str(item.get("structuralGroup") or "") == THRESHOLDS_STRUCTURAL_GROUP
        or str(item.get("parameterKey") or "") == THRESHOLDS_STRUCTURAL_GROUP
    ]
    if len(candidates) != 1:
        raise RuntimeError(
            "Se esperaba exactamente un representante de thresholds y se "
            f"encontraron {len(candidates)}."
        )
    return candidates[0]


def identifiability_control(
    representatives: Sequence[Mapping[str, Any]],
    signatures: Mapping[str, Iterable[Any]],
    *,
    thresholds_config_hash: str | None = None,
    min_residual_episodes: int = MIN_CLOSED_OPERABLE,
    window_bars: int = WINDOW_BARS,
) -> dict[str, Any]:
    """Control de identificabilidad con thresholds como eje estructural propio."""
    ordered = sorted(representatives, key=lambda item: str(item.get("configHash") or ""))
    thresholds = _thresholds_representative(
        ordered, thresholds_config_hash=thresholds_config_hash
    )
    thresholds_hash = str(thresholds.get("configHash") or "")
    thresholds_windows = _normalized_windows(signatures.get(thresholds_hash) or ())
    thresholds_metrics = _window_metrics(thresholds_windows, window_bars=window_bars)
    thresholds_verdict = (
        IDENTIFIABLE_VERDICT
        if thresholds_metrics["nonOverlappingEpisodes"] >= int(min_residual_episodes)
        else NOT_IDENTIFIABLE_VERDICT
    )
    thresholds_entry = {
        "configHash": thresholds_hash,
        "hypothesisId": thresholds.get("hypothesisId"),
        "parameterKey": thresholds.get("parameterKey"),
        "structuralGroup": thresholds.get("structuralGroup"),
        "contrastUnitId": THRESHOLDS_CONTRAST_UNIT_ID,
        "metrics": thresholds_metrics,
        "identifiabilityVerdict": thresholds_verdict,
    }
    entries: list[dict[str, Any]] = []
    counts = {
        IDENTIFIABLE_VERDICT: 0,
        DILUTED_VERDICT: 0,
        NOT_IDENTIFIABLE_VERDICT: 0,
    }
    for item in ordered:
        digest = str(item.get("configHash") or "")
        if digest == thresholds_hash:
            continue
        windows = _normalized_windows(signatures.get(digest) or ())
        shared = windows & thresholds_windows
        residual = windows - thresholds_windows
        signature_size = len(windows)
        residual_metrics = _window_metrics(residual, window_bars=window_bars)
        residual_episodes = int(residual_metrics["nonOverlappingEpisodes"])
        if not residual:
            verdict = NOT_IDENTIFIABLE_VERDICT
        elif residual_episodes >= int(min_residual_episodes):
            verdict = IDENTIFIABLE_VERDICT
        else:
            verdict = DILUTED_VERDICT
        counts[verdict] += 1
        entries.append(
            {
                "configHash": digest,
                "hypothesisId": item.get("hypothesisId"),
                "parameterKey": item.get("parameterKey"),
                "structuralGroup": item.get("structuralGroup"),
                "signatureSize": signature_size,
                "sharedWithThresholds": len(shared),
                "residualWindows": len(residual),
                "thresholdsExplainedFraction": (
                    round(float(len(shared)) / float(signature_size), 6)
                    if signature_size > 0
                    else 0.0
                ),
                "residualShare": (
                    round(float(len(residual)) / float(signature_size), 6)
                    if signature_size > 0
                    else 0.0
                ),
                "residualSignatureHash": hashlib.sha256(
                    "\n".join(sorted(residual)).encode("utf-8")
                ).hexdigest(),
                "residualMetrics": residual_metrics,
                "identifiabilityVerdict": verdict,
            }
        )
    return {
        "thresholdsTreatedAsSeparateAxis": True,
        "thresholdsConfigHash": thresholds_hash,
        "thresholdsContrastUnitId": THRESHOLDS_CONTRAST_UNIT_ID,
        "policy": IDENTIFIABILITY_POLICY,
        "minResidualEpisodes": int(min_residual_episodes),
        "windowBars": int(window_bars),
        "thresholds": thresholds_entry,
        "entries": entries,
        "verdictCounts": dict(sorted(counts.items())),
        "summary": {
            "thresholdsConfigHash": thresholds_hash,
            "thresholdsEpisodes": int(thresholds_metrics["nonOverlappingEpisodes"]),
            "evaluatedRepresentatives": len(entries),
            "identifiable": counts[IDENTIFIABLE_VERDICT],
            "dilutedByThresholds": counts[DILUTED_VERDICT],
            "notIdentifiable": counts[NOT_IDENTIFIABLE_VERDICT],
            "identifiableConfigHashes": sorted(
                entry["configHash"]
                for entry in entries
                if entry["identifiabilityVerdict"] == IDENTIFIABLE_VERDICT
            ),
        },
    }


def _sample_classification(
    episodes: int,
    *,
    min_closed_operable: int,
    min_episodes_for_hypothesis: int,
) -> str:
    if episodes >= int(min_closed_operable):
        return EVALUABLE_VERDICT
    if episodes >= int(min_episodes_for_hypothesis):
        return AT_RISK_VERDICT
    return NOT_EVALUABLE_VERDICT


def _fold_classification(
    episodes_per_fold: int,
    *,
    min_fold_closed: int,
) -> str:
    if episodes_per_fold >= int(min_fold_closed):
        return EVALUABLE_VERDICT
    if episodes_per_fold >= 1:
        return AT_RISK_VERDICT
    return NOT_EVALUABLE_VERDICT


def power_coverage_control(
    identifiability: Mapping[str, Any],
    *,
    windows_per_cycle: int = 0,
    assets_per_cycle: int = 0,
    min_closed_operable: int = MIN_CLOSED_OPERABLE,
    min_episodes_for_hypothesis: int = MIN_EPISODES_FOR_HYPOTHESIS,
    min_fold_closed: int = MIN_FOLD_CLOSED,
    walk_forward_folds: int = WALK_FORWARD_FOLDS,
    embargo_bars: int = EMBARGO_BARS,
    holdout_fraction: float = HOLDOUT_FRACTION,
    window_bars: int = WINDOW_BARS,
) -> dict[str, Any]:
    """Control de potencia y cobertura por criterio de dictamen."""
    thresholds = identifiability.get("thresholds") or {}
    entries = list(identifiability.get("entries") or [])
    candidates: list[dict[str, Any]] = [
        {
            "configHash": thresholds.get("configHash"),
            "hypothesisId": thresholds.get("hypothesisId"),
            "parameterKey": thresholds.get("parameterKey"),
            "structuralGroup": thresholds.get("structuralGroup"),
            "identifiabilityVerdict": thresholds.get("identifiabilityVerdict"),
            "episodeBasis": "own_signature",
            "episodes": int((thresholds.get("metrics") or {}).get("nonOverlappingEpisodes") or 0),
            "windows": int((thresholds.get("metrics") or {}).get("rawWindows") or 0),
        }
    ]
    for entry in entries:
        residual_metrics = entry.get("residualMetrics") or {}
        candidates.append(
            {
                "configHash": entry.get("configHash"),
                "hypothesisId": entry.get("hypothesisId"),
                "parameterKey": entry.get("parameterKey"),
                "structuralGroup": entry.get("structuralGroup"),
                "identifiabilityVerdict": entry.get("identifiabilityVerdict"),
                "episodeBasis": "residual_vs_thresholds",
                "episodes": int(residual_metrics.get("nonOverlappingEpisodes") or 0),
                "windows": int(entry.get("residualWindows") or 0),
            }
        )
    results: list[dict[str, Any]] = []
    verdict_counts = {
        EVALUABLE_VERDICT: 0,
        AT_RISK_VERDICT: 0,
        NOT_EVALUABLE_VERDICT: 0,
    }
    for candidate in candidates:
        episodes = int(candidate["episodes"])
        episodes_per_fold = episodes // max(1, int(walk_forward_folds))
        sample_verdict = _sample_classification(
            episodes,
            min_closed_operable=min_closed_operable,
            min_episodes_for_hypothesis=min_episodes_for_hypothesis,
        )
        fold_verdict = _fold_classification(
            episodes_per_fold, min_fold_closed=min_fold_closed
        )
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
        verdict_counts[coverage] += 1
        results.append(
            {
                "configHash": candidate["configHash"],
                "hypothesisId": candidate["hypothesisId"],
                "parameterKey": candidate["parameterKey"],
                "structuralGroup": candidate["structuralGroup"],
                "identifiabilityVerdict": candidate["identifiabilityVerdict"],
                "episodeBasis": candidate["episodeBasis"],
                "episodes": episodes,
                "windows": int(candidate["windows"]),
                "episodesPerFold": episodes_per_fold,
                "meetsMinClosedOperable": episodes >= int(min_closed_operable),
                "holdoutEpisodesEstimate": int(
                    episodes * float(holdout_fraction)
                ),
                "criteria": criteria,
                "coverageVerdict": coverage,
            }
        )
    windows_per_asset = (
        int(windows_per_cycle) // int(assets_per_cycle)
        if int(windows_per_cycle) > 0 and int(assets_per_cycle) > 0
        else 0
    )
    return {
        "policy": POWER_COVERAGE_POLICY,
        "constants": {
            "minClosedOperable": int(min_closed_operable),
            "minEpisodesForHypothesis": int(min_episodes_for_hypothesis),
            "minFoldClosed": int(min_fold_closed),
            "walkForwardFolds": int(walk_forward_folds),
            "embargoBars": int(embargo_bars),
            "measurementWindowBars": int(window_bars),
            "holdoutFraction": float(holdout_fraction),
            "windowsPerCycle": int(windows_per_cycle),
            "windowsPerAsset": windows_per_asset,
            "assetsPerCycle": int(assets_per_cycle),
        },
        "criteriaIds": list(CRITERIA_IDS),
        "candidates": results,
        "coverageVerdictCounts": dict(sorted(verdict_counts.items())),
        "summary": {
            "candidates": len(results),
            "evaluable": verdict_counts[EVALUABLE_VERDICT],
            "atRisk": verdict_counts[AT_RISK_VERDICT],
            "notEvaluable": verdict_counts[NOT_EVALUABLE_VERDICT],
            "evaluableConfigHashes": sorted(
                item["configHash"]
                for item in results
                if item["coverageVerdict"] == EVALUABLE_VERDICT
            ),
            "minEpisodesObserved": min((item["episodes"] for item in results), default=0),
            "maxEpisodesObserved": max((item["episodes"] for item in results), default=0),
        },
    }


def multiplicity_control(
    identifiability: Mapping[str, Any],
    power_coverage: Mapping[str, Any],
    *,
    original_family_size: int = 28,
    alpha: float = ALPHA,
) -> dict[str, Any]:
    """Recálculo de Bonferroni vinculado al conjunto definitivo de contrastes."""
    all_candidates = list(power_coverage.get("candidates") or [])
    by_hash = {str(item.get("configHash") or ""): item for item in all_candidates}
    identifiable_hashes = sorted(
        str(item.get("configHash") or "")
        for item in (identifiability.get("entries") or [])
        if item.get("identifiabilityVerdict") == IDENTIFIABLE_VERDICT
    )
    thresholds_hash = str(identifiability.get("thresholdsConfigHash") or "")
    proposed_hashes = sorted(identifiable_hashes + [thresholds_hash])
    proposed_family_size = len(proposed_hashes)
    evaluable_identifiable = [
        digest
        for digest in identifiable_hashes
        if (by_hash.get(digest) or {}).get("coverageVerdict") == EVALUABLE_VERDICT
    ]
    return {
        "rule": MULTIPLICITY_RULE,
        "alpha": float(alpha),
        "originalFamilySize": int(original_family_size),
        "originalAdjustedAlpha": round(
            adjusted_alpha(int(original_family_size), alpha), 6
        ),
        "proposedFamilySize": proposed_family_size,
        "proposedAdjustedAlpha": round(adjusted_alpha(proposed_family_size, alpha), 6),
        "proposedFamilyConfigHashes": proposed_hashes,
        "thresholdsIncluded": thresholds_hash in proposed_hashes,
        "identifiableNonThresholds": len(identifiable_hashes),
        "identifiableAndCoverageEvaluable": len(evaluable_identifiable),
        "recalculationRequiredBeforeSealing": True,
    }


def build_design_review_summary(
    independence: Mapping[str, Any],
    identifiability: Mapping[str, Any],
    power_coverage: Mapping[str, Any],
    multiplicity: Mapping[str, Any],
    *,
    hypotheses_reviewed: int,
) -> dict[str, Any]:
    """Síntesis de gobernanza de la revisión de diseño (sin sellar nada)."""
    power_by_hash = {
        str(item.get("configHash") or ""): item
        for item in (power_coverage.get("candidates") or [])
    }
    identifiable_hashes = sorted(
        str(item.get("configHash") or "")
        for item in (identifiability.get("entries") or [])
        if item.get("identifiabilityVerdict") == IDENTIFIABLE_VERDICT
    )
    recommended = sorted(
        [
            thresholds_hash
            for thresholds_hash in [str(identifiability.get("thresholdsConfigHash") or "")]
            if thresholds_hash
            and thresholds_hash in power_by_hash
            and power_by_hash[thresholds_hash].get("coverageVerdict") == EVALUABLE_VERDICT
        ]
        + [
            digest
            for digest in identifiable_hashes
            if (power_by_hash.get(digest) or {}).get("coverageVerdict")
            == EVALUABLE_VERDICT
        ]
    )
    return {
        "hypothesesReviewed": int(hypotheses_reviewed),
        "hypothesesSealed": 0,
        "sealed": False,
        "hypothesesAuthorizedForPreregistration": [],
        "recommendedForHumanReview": recommended,
        "thresholdsTreatedAsSeparateAxis": True,
        "effectiveIndependentObservations": int(
            (independence.get("summary") or {}).get("effectiveIndependentObservations") or 0
        ),
        "identifiableRepresentatives": int(
            identifiability["verdictCounts"][IDENTIFIABLE_VERDICT]
        ),
        "dilutedByThresholds": int(identifiability["verdictCounts"][DILUTED_VERDICT]),
        "notIdentifiable": int(identifiability["verdictCounts"][NOT_IDENTIFIABLE_VERDICT]),
        "coverageEvaluable": int(power_coverage["coverageVerdictCounts"][EVALUABLE_VERDICT]),
        "coverageAtRisk": int(power_coverage["coverageVerdictCounts"][AT_RISK_VERDICT]),
        "coverageNotEvaluable": int(
            power_coverage["coverageVerdictCounts"][NOT_EVALUABLE_VERDICT]
        ),
        "originalAdjustedAlpha": multiplicity["originalAdjustedAlpha"],
        "proposedFamilySize": multiplicity["proposedFamilySize"],
        "proposedAdjustedAlpha": multiplicity["proposedAdjustedAlpha"],
        "improvementDemonstrated": False,
        "activationAllowed": False,
        "usedHoldout": False,
        "holdoutNotOpened": True,
    }

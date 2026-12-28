"""Política determinista de propuestas para la campaña empírica ADR-059.2.

La política vive fuera de la superficie congelada. Lee únicamente el
diagnóstico 059.1 del tramo de desarrollo (con ``diagnosisAsOf`` explícito) y
propone hipótesis usando parámetros ya admitidos por el registro experimental
vigente. No evalúa desarrollo, no abre el hold-out y no consulta barras.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from bolsa_analytics.analysis.experiment_v1 import (
    ALPHA,
    EMBARGO_BARS,
    HYPOTHESIS_VERSION,
    MIN_CLOSED_OPERABLE,
    MIN_EPISODES_FOR_HYPOTHESIS,
    WINDOW_BARS,
    adjusted_alpha,
    hypothesis_preregistration_hash,
)
from bolsa_analytics.analysis.experimental_v1 import (
    PARAMETER_REGISTRY,
    experiment_config_hash,
    is_baseline_config,
    normalize_experiment_config,
)
from bolsa_analytics.analysis.outcome_v1 import WINDOW_BARS as OUTCOME_WINDOW_BARS
from tools.adr059_2_demo_empirical import config as campaign_config

ALLOWED_GROUP_WEIGHTS = frozenset(
    PARAMETER_REGISTRY["parameters"]["familyWeights"]["groups"]
)


def _family_eligible(family: str, bucket: dict[str, Any]) -> dict[str, Any] | None:
    if family not in ALLOWED_GROUP_WEIGHTS:
        return None
    aligned = (bucket or {}).get("alignedWithDirection") or {}
    technical = aligned.get("technical") or {}
    overlap = aligned.get("overlap") or {}
    closed = int(technical.get("closedOperable") or 0)
    episodes = int(overlap.get("nonOverlappingEpisodes") or 0)
    hit_rate = technical.get("hitRate")
    if closed < campaign_config.MIN_FAMILY_CLOSED:
        return None
    if episodes < campaign_config.MIN_FAMILY_EPISODES:
        return None
    if hit_rate is None:
        return None
    return {
        "family": family,
        "hitRate": float(hit_rate),
        "closedOperable": closed,
        "episodes": episodes,
    }


def _weakest_regime(
    diagnosis: dict[str, Any],
    global_hit_rate: float | None,
) -> dict[str, Any] | None:
    if global_hit_rate is None:
        return None
    candidates: list[dict[str, Any]] = []
    for regime, bucket in sorted((diagnosis.get("byRegime") or {}).items()):
        technical = (bucket or {}).get("technical") or {}
        closed = int(technical.get("closedOperable") or 0)
        hit_rate = technical.get("hitRate")
        if closed < MIN_CLOSED_OPERABLE or hit_rate is None:
            continue
        if float(hit_rate) <= global_hit_rate - campaign_config.FAMILY_GAP:
            candidates.append(
                {
                    "regime": regime,
                    "hitRate": float(hit_rate),
                    "closedOperable": closed,
                }
            )
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item["hitRate"], item["regime"]))
    return candidates[0]


def _axis_for_config(config: dict[str, Any]) -> str:
    normalized = normalize_experiment_config(config)
    if normalized["familyWeights"]:
        return "family_weights"
    if normalized["indicatorPeriods"]:
        return "indicator_periods"
    if normalized["packVersion"] != "analysis_pack_v2":
        return "pack_v3"
    if normalized["thresholds"] != [60.0, 40.0]:
        return "thresholds"
    return "baseline"


def _candidate_specs(
    diagnosis: dict[str, Any],
    *,
    carried: tuple[dict[str, Any], ...],
    max_candidates: int,
) -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(spec: dict[str, Any]) -> None:
        if len(specs) >= max_candidates:
            return
        try:
            normalized = normalize_experiment_config(spec.get("proposedChange") or {})
        except ValueError:
            return
        if is_baseline_config(normalized):
            return
        digest = experiment_config_hash(normalized)
        if digest in seen:
            return
        seen.add(digest)
        spec = dict(spec)
        spec["proposedChange"] = normalized
        specs.append(spec)

    for entry in carried:
        raw_config = entry.get("candidateConfig")
        if not isinstance(raw_config, dict):
            continue
        try:
            normalized = normalize_experiment_config(raw_config)
        except ValueError:
            continue
        if is_baseline_config(normalized):
            continue
        family = str(entry.get("hypothesisFamily") or _axis_for_config(normalized))
        add(
            {
                "family": family,
                "observedPattern": {
                    "scope": f"replication_from_cycle_{entry.get('sourceCycle')}",
                    "metric": "hitRate",
                    "observed": entry.get("sourceHitRate"),
                    "closedOperable": entry.get("sourceClosedOperable"),
                    "episodes": entry.get("sourceEpisodes"),
                },
                "proposedChange": normalized,
                "expectedEffect": (
                    "Replicar fuera de muestra la configuración confirmada en un ciclo "
                    "anterior sin reabrir sus puertas."
                ),
                "falsificationCriterion": (
                    "Se refuta si no supera las mismas puertas conjuntas congeladas, "
                    "si depende de un activo/régimen/pliegue o si no repite en el hold-out."
                ),
                "origin": f"replication_cycle_{entry.get('sourceCycle')}",
            }
        )

    technical = diagnosis.get("technical") or {}
    global_hit_rate_raw = technical.get("hitRate")
    global_hit_rate = None if global_hit_rate_raw is None else float(global_hit_rate_raw)
    global_closed = int(technical.get("closedOperable") or 0)
    global_episodes = int((diagnosis.get("overlap") or {}).get("nonOverlappingEpisodes") or 0)

    eligible: list[dict[str, Any]] = []
    for family, bucket in sorted((diagnosis.get("byFamily") or {}).items()):
        parsed = _family_eligible(str(family), bucket)
        if parsed is not None:
            eligible.append(parsed)

    strongest: dict[str, Any] | None = None
    weakest: dict[str, Any] | None = None
    if eligible:
        strongest = sorted(
            eligible,
            key=lambda item: (-item["hitRate"], item["family"]),
        )[0]
        weakest = sorted(
            eligible,
            key=lambda item: (item["hitRate"], item["family"]),
        )[0]

    if global_hit_rate is not None and strongest is not None and weakest is not None:
        if strongest["hitRate"] - global_hit_rate >= campaign_config.FAMILY_GAP:
            name = str(strongest["family"])
            add(
                {
                    "family": "family_weights",
                    "observedPattern": {
                        "scope": f"family:{name}/alignedWithDirection",
                        "metric": "hitRate",
                        "observed": strongest["hitRate"],
                        "globalHitRate": global_hit_rate,
                        "closedOperable": strongest["closedOperable"],
                        "episodes": strongest["episodes"],
                    },
                    "proposedChange": {
                        "familyWeights": {name: campaign_config.UPWEIGHT},
                    },
                    "expectedEffect": (
                        "Reforzar la familia con mejor veracidad observada en desarrollo "
                        "sin cambiar cobertura ni el contrato de medición."
                    ),
                    "falsificationCriterion": (
                        "Se refuta si no mejora veracidad y expectancy, si pierde cobertura "
                        "o no concluyentes, o si no generaliza en activos/pliegues/hold-out."
                    ),
                }
            )
        if global_hit_rate - weakest["hitRate"] >= campaign_config.FAMILY_GAP:
            name = str(weakest["family"])
            add(
                {
                    "family": "family_weights",
                    "observedPattern": {
                        "scope": f"family:{name}/alignedWithDirection",
                        "metric": "hitRate",
                        "observed": weakest["hitRate"],
                        "globalHitRate": global_hit_rate,
                        "closedOperable": weakest["closedOperable"],
                        "episodes": weakest["episodes"],
                    },
                    "proposedChange": {
                        "familyWeights": {name: campaign_config.DOWNWEIGHT},
                    },
                    "expectedEffect": (
                        "Reducir el peso de la familia con peor veracidad observada en "
                        "desarrollo sin elevar la abstención."
                    ),
                    "falsificationCriterion": (
                        "Se refuta si no mejora veracidad y expectancy, si reduce cobertura "
                        "o eleva no concluyentes, o si no generaliza en activos/pliegues/hold-out."
                    ),
                }
            )

        momentum = next((item for item in eligible if item["family"] == "momentum"), None)
        if momentum is not None:
            if momentum["hitRate"] <= global_hit_rate - campaign_config.FAMILY_GAP:
                add(
                    {
                        "family": "indicator_periods",
                        "observedPattern": {
                            "scope": "family:momentum/alignedWithDirection",
                            "metric": "hitRate",
                            "observed": momentum["hitRate"],
                            "globalHitRate": global_hit_rate,
                            "closedOperable": momentum["closedOperable"],
                            "episodes": momentum["episodes"],
                        },
                        "proposedChange": {"indicatorPeriods": {"rsi": 21}},
                        "expectedEffect": (
                            "Suavizar RSI a 21 velas para reducir señales de momentum "
                            "débil observadas en desarrollo."
                        ),
                        "falsificationCriterion": (
                            "Se refuta si no mejora veracidad y expectancy con la misma "
                            "cobertura y no concluyentes, o si no generaliza fuera de muestra."
                        ),
                    }
                )
            elif momentum["hitRate"] >= global_hit_rate + campaign_config.FAMILY_GAP:
                add(
                    {
                        "family": "indicator_periods",
                        "observedPattern": {
                            "scope": "family:momentum/alignedWithDirection",
                            "metric": "hitRate",
                            "observed": momentum["hitRate"],
                            "globalHitRate": global_hit_rate,
                            "closedOperable": momentum["closedOperable"],
                            "episodes": momentum["episodes"],
                        },
                        "proposedChange": {"indicatorPeriods": {"rsi": 7}},
                        "expectedEffect": (
                            "Acelerar RSI a 7 velas en mercados donde momentum muestra "
                            "mejor veracidad observada en desarrollo."
                        ),
                        "falsificationCriterion": (
                            "Se refuta si no mejora veracidad y expectancy con la misma "
                            "cobertura y no concluyentes, o si no generaliza fuera de muestra."
                        ),
                    }
                )

    weak_regime = _weakest_regime(diagnosis, global_hit_rate)
    if weak_regime is not None:
        add(
            {
                "family": "thresholds",
                "observedPattern": {
                    "scope": f"regime:{weak_regime['regime']}",
                    "metric": "hitRate",
                    "observed": weak_regime["hitRate"],
                    "globalHitRate": global_hit_rate,
                    "closedOperable": weak_regime["closedOperable"],
                    "episodes": global_episodes,
                },
                "proposedChange": {"thresholds": [65.0, 35.0]},
                "expectedEffect": (
                    "Elevar la exigencia de dirección en régimen débil para mejorar "
                    "veracidad sin degradar cobertura ni no concluyentes."
                ),
                "falsificationCriterion": (
                    "Se refuta si no mejora veracidad y expectancy, si reduce cobertura "
                    "o eleva no concluyentes, o si no generaliza fuera de muestra."
                ),
            }
        )

    if len(specs) < max_candidates:
        add(
            {
                "family": "pack_v3",
                "observedPattern": {
                    "scope": "global",
                    "metric": "hitRate",
                    "observed": global_hit_rate,
                    "closedOperable": global_closed,
                    "episodes": global_episodes,
                },
                "proposedChange": {"packVersion": "analysis_pack_v3"},
                "expectedEffect": (
                    "Probar la convención RSI v3 sobre serie plana como alternativa "
                    "predeclarada del catálogo experimental."
                ),
                "falsificationCriterion": (
                    "Se refuta si la convención v3 no mejora veracidad y expectancy "
                    "con la misma cobertura o si no generaliza en activos/pliegues/hold-out."
                ),
            }
        )

    return specs


def build_hypotheses_for_cycle(
    diagnosis: dict[str, Any],
    corpus_meta: dict[str, Any],
    *,
    cycle: int,
    carried: tuple[dict[str, Any], ...] = (),
    max_candidates: int = campaign_config.MAX_CANDIDATES_PER_CYCLE,
) -> dict[str, Any]:
    """Construye hipótesis pre-registradas y sus hashes deterministas."""
    technical = diagnosis.get("technical") or {}
    overlap = diagnosis.get("overlap") or {}
    closed_operable = int(technical.get("closedOperable") or 0)
    episodes = int(overlap.get("nonOverlappingEpisodes") or 0)
    corpus_kind = str(corpus_meta.get("corpusKind") or "replay")
    corpus_id = corpus_meta.get("corpusId")
    corpus_hash = corpus_meta.get("artifactHash")
    development = (corpus_meta.get("slices") or {}).get("development") or {}
    holdout = (corpus_meta.get("slices") or {}).get("holdout") or {}
    sample = {
        "rawN": int(diagnosis.get("n") or 0),
        "episodes": episodes,
        "closedOperable": closed_operable,
        "corpusKind": corpus_kind,
        "corpusId": corpus_id,
        "corpusArtifactHash": corpus_hash,
    }
    reasons: list[str] = []
    if closed_operable < MIN_CLOSED_OPERABLE:
        reasons.append(
            f"Muestra insuficiente: closedOperable={closed_operable} < {MIN_CLOSED_OPERABLE}."
        )
    if episodes < MIN_EPISODES_FOR_HYPOTHESIS:
        reasons.append(
            f"Episodios no solapados insuficientes: {episodes} < {MIN_EPISODES_FOR_HYPOTHESIS}."
        )
    if WINDOW_BARS != OUTCOME_WINDOW_BARS:
        reasons.append("Ventana de medición incoherente entre módulos congelados.")
    if reasons:
        return {
            "policyVersion": campaign_config.POLICY_VERSION,
            "cycle": int(cycle),
            "hypothesisVersion": HYPOTHESIS_VERSION,
            "status": "sin_hipotesis",
            "reasons": reasons,
            "sample": sample,
            "declaredCandidates": 0,
            "declaredByFamily": {},
            "hypotheses": [],
        }

    specs = _candidate_specs(
        diagnosis,
        carried=tuple(carried),
        max_candidates=max(0, int(max_candidates)),
    )
    if not specs:
        return {
            "policyVersion": campaign_config.POLICY_VERSION,
            "cycle": int(cycle),
            "hypothesisVersion": HYPOTHESIS_VERSION,
            "status": "sin_hipotesis",
            "reasons": ["No hay patrón de error con muestra suficiente."],
            "sample": sample,
            "declaredCandidates": 0,
            "declaredByFamily": {},
            "hypotheses": [],
        }

    family_sizes = Counter(str(spec["family"]) for spec in specs)
    scope = {
        "assets": list((corpus_meta.get("construction") or {}).get("assets") or []),
        "regimes": sorted((diagnosis.get("byRegime") or {}).keys()),
        "directions": sorted((diagnosis.get("byDirection") or {}).keys()),
        "families": sorted((diagnosis.get("byFamily") or {}).keys()),
    }
    hypotheses: list[dict[str, Any]] = []
    for spec in specs:
        family = str(spec["family"])
        family_size = int(family_sizes[family])
        hypothesis: dict[str, Any] = {
            "hypothesisVersion": HYPOTHESIS_VERSION,
            "hypothesisId": None,
            "policyVersion": campaign_config.POLICY_VERSION,
            "cycle": int(cycle),
            "family": family,
            "origin": spec.get("origin", "diagnosis"),
            "observedPattern": spec["observedPattern"],
            "scope": scope,
            "sample": sample,
            "proposedChange": spec["proposedChange"],
            "proposedChangeHash": experiment_config_hash(spec["proposedChange"]),
            "expectedEffect": spec["expectedEffect"],
            "falsificationCriterion": spec["falsificationCriterion"],
            "protocol": {
                "protocolVersion": "adr059_2_protocol_v1",
                "policyVersion": campaign_config.POLICY_VERSION,
                "corpusKind": corpus_kind,
                "corpusId": corpus_id,
                "corpusArtifactHash": corpus_hash,
                "developmentSlice": development,
                "holdoutSealed": bool(holdout.get("sealed")),
                "holdoutStartDate": holdout.get("startDate"),
                "holdoutEndDate": holdout.get("endDate"),
                "holdoutSealHash": holdout.get("sealHash"),
                "horizonBars": WINDOW_BARS,
                "embargoBars": int(
                    (corpus_meta.get("construction") or {}).get("embargoBars")
                    or EMBARGO_BARS
                ),
                "primaryMetrics": ["hitRate", "referenceExpectancyR"],
                "secondaryMetrics": [
                    "coverage.operableRate",
                    "coverage.nonConclusiveRate",
                    "nonOverlappingEpisodes",
                ],
                "multipleComparisons": {
                    "method": "bonferroni",
                    "family": family,
                    "declaredCandidates": family_size,
                    "alpha": ALPHA,
                    "adjustedAlpha": round(adjusted_alpha(family_size), 6),
                },
                "minClosedOperable": MIN_CLOSED_OPERABLE,
                "minAssets": 2,
                "preregisteredBeforeEvaluation": True,
                "usedHoldoutForDesign": False,
            },
        }
        digest = hypothesis_preregistration_hash(hypothesis)
        hypothesis["preregistrationHash"] = digest
        hypothesis["hypothesisId"] = f"hyp-{digest[:16]}"
        hypotheses.append(hypothesis)

    return {
        "policyVersion": campaign_config.POLICY_VERSION,
        "cycle": int(cycle),
        "hypothesisVersion": HYPOTHESIS_VERSION,
        "status": "hypotheses_generated",
        "sample": sample,
        "declaredCandidates": len(hypotheses),
        "declaredByFamily": dict(sorted(family_sizes.items())),
        "hypotheses": hypotheses,
    }

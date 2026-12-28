"""Potencia real por pliegue walk-forward de los contrastes finalistas ADR-059.2.

Hito de gobernanza previo al prerregistro. Recompila en memoria las firmas de
los cuatro contrastes finalistas (``H-DESIGN-24``, ``H-DESIGN-25``,
``H-DESIGN-27`` y ``H-DESIGN-28``) sobre solo desarrollo, verifica que
reproducen el diseño experimental congelado y calcula:

- episodios reales por ciclo y pliegue walk-forward, con purga por horizonte;
- veredicto de potencia/cobertura sin promediar el total entre pliegues;
- solapamiento entre firmas residuales de los finalistas;
- opciones de alpha ajustado para las familias definitivas de 3 y 4 contrastes.

No consulta la red, no abre el hold-out, no escribe en la base de datos ni en
el ledger vivo, no modifica el compilador ni el perfil operativo, no sella
hipótesis y no demuestra mejora empírica (``improvementDemonstrated=false``,
``activationAllowed=false``).

Uso:
    .\\.venv\\Scripts\\python.exe -m tools.adr059_2_demo_empirical.lever_design_power --workers 8
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bolsa_analytics.analysis.compiler_sensitivity_v1 import payload_sha256  # noqa: E402
from bolsa_analytics.analysis.experiment_v1 import (  # noqa: E402
    ALPHA,
    EMBARGO_BARS,
    HOLDOUT_FRACTION,
    MIN_CLOSED_OPERABLE,
    MIN_EPISODES_FOR_HYPOTHESIS,
    MIN_FOLD_CLOSED,
    WALK_FORWARD_FOLDS,
    experiment_config_hash,
)
from bolsa_analytics.analysis.lever_design_power_v1 import (  # noqa: E402
    LEVER_DESIGN_POWER_VERSION,
    build_power_summary,
    fold_power_control,
    multiplicity_options,
    redundancy_control,
)
from bolsa_analytics.analysis.lever_design_review_v1 import (  # noqa: E402
    LEVER_DESIGN_REVIEW_VERSION,
)
from bolsa_analytics.analysis.lever_design_v1 import (  # noqa: E402
    HIGH_OVERLAP_JACCARD_THRESHOLD,
    signature_hash,
)
from bolsa_analytics.analysis.outcome_v1 import WINDOW_BARS  # noqa: E402
from tools.adr059_2_demo_empirical.compiler_sensitivity import (  # noqa: E402
    load_cycle_development,
    verify_protocol_seal,
)
from tools.adr059_2_demo_empirical.lever_design import (  # noqa: E402
    EXPECTED_WINDOWS_PER_CYCLE,
    evaluate_asset_decision_windows,
    isolation_flags,
    load_sensitivity_reference,
    load_validation_reference,
)
from tools.adr059_2_demo_empirical.lever_design_review import (  # noqa: E402
    load_design_reference,
)
from tools.adr059_2_demo_empirical.sealing import (  # noqa: E402
    sealed_hash,
    sha256_file,
)

EVIDENCE_DIR = (
    REPO_ROOT
    / "docs/engineering/evidence/adr059-2-lever-design-governance-2026-12-28"
)
DEFAULT_OUTPUT = EVIDENCE_DIR / "lever-design-power.json"
DESIGN_REVIEW_ARTIFACT = (
    REPO_ROOT
    / "docs/engineering/evidence/adr059-2-lever-design-review-v1-2026-12-28"
    / "lever-design-review.json"
)
EXPECTED_DESIGN_REVIEW_HASH = (
    "f0c0c226b36bef95f8b24e12cf6bae2485569581dbce435c241cf3232adad5a0"
)
CAMPAIGN_EVIDENCE_DIR = (
    REPO_ROOT / "docs/engineering/evidence/adr059-2-demo-empirica-2026-12-28"
)
EXPECTED_ASSETS_PER_CYCLE = 3

THRESHOLDS_CONFIG_HASH = (
    "49ac785f70d517d87f944a46cce01fff80edc1e22db6ad2bc97f5437d5c1fe5a"
)

FINALIST_SPECS: tuple[dict[str, str], ...] = (
    {
        "hypothesisId": "H-DESIGN-24",
        "configHash": "48945b0b1c028fffd403a9805f918f46803aab15e6595083c6e993009cfef639",
        "episodeBasis": "residual_vs_thresholds",
        "reviewRole": "recommendedForHumanReview",
    },
    {
        "hypothesisId": "H-DESIGN-25",
        "configHash": "ab6588a5cf16c58565d3869098683134274110171465914d056d20aa8c13ed57",
        "episodeBasis": "residual_vs_thresholds",
        "reviewRole": "recommendedForHumanReview",
    },
    {
        "hypothesisId": "H-DESIGN-27",
        "configHash": "ab52f94b688e2e7c28948198fec48edfc418c471d7658bfd967a4566105c5d70",
        "episodeBasis": "residual_vs_thresholds",
        "reviewRole": "identifiable_at_risk_s4",
    },
    {
        "hypothesisId": "H-DESIGN-28",
        "configHash": THRESHOLDS_CONFIG_HASH,
        "episodeBasis": "own_signature",
        "reviewRole": "recommendedForHumanReview",
    },
)

FAMILY_DEFINITIONS: tuple[dict[str, Any], ...] = (
    {
        "option": "A",
        "label": "Familia de 3: H-DESIGN-24, H-DESIGN-25 y H-DESIGN-28",
        "hypothesisIds": ["H-DESIGN-24", "H-DESIGN-25", "H-DESIGN-28"],
    },
    {
        "option": "B",
        "label": "Familia de 4: H-DESIGN-24, H-DESIGN-25, H-DESIGN-27 y H-DESIGN-28",
        "hypothesisIds": [
            "H-DESIGN-24",
            "H-DESIGN-25",
            "H-DESIGN-27",
            "H-DESIGN-28",
        ],
    },
)
FOCUS_HYPOTHESIS_PAIRS: tuple[tuple[str, str], ...] = (
    ("H-DESIGN-24", "H-DESIGN-25"),
)


def _read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _git_head() -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return completed.stdout.strip() or "unknown"


def _relative(path: Path) -> str:
    return str(Path(path).relative_to(REPO_ROOT)).replace("\\", "/")


def _source_files_digest() -> dict[str, str]:
    paths = [
        REPO_ROOT
        / "packages/py/analytics/src/bolsa_analytics/analysis/lever_design_power_v1.py",
        REPO_ROOT / "tools/adr059_2_demo_empirical/lever_design_power.py",
    ]
    return {_relative(path): sha256_file(path) for path in paths}


def load_design_review_reference(path: Path | None = None) -> dict[str, Any]:
    """Carga y verifica el artefacto congelado de la revisión de diseño v1."""
    target = DESIGN_REVIEW_ARTIFACT if path is None else Path(path)
    payload = _read_json(target)
    if not isinstance(payload, dict):
        raise RuntimeError("El artefacto de revisión de diseño no es un objeto JSON.")
    stored_hash = str(payload.get("artifactHash") or "")
    without_hash = {key: value for key, value in payload.items() if key != "artifactHash"}
    recomputed_hash = payload_sha256(without_hash)
    if stored_hash != recomputed_hash:
        raise RuntimeError(
            "El artefacto de revisión de diseño no reproduce su artifactHash: "
            f"declarado={stored_hash} recalculado={recomputed_hash}."
        )
    if stored_hash != EXPECTED_DESIGN_REVIEW_HASH:
        raise RuntimeError(
            "El artefacto de revisión de diseño no es el v1 congelado esperado: "
            f"{stored_hash} != {EXPECTED_DESIGN_REVIEW_HASH}."
        )
    if str(payload.get("designReviewVersion")) != LEVER_DESIGN_REVIEW_VERSION:
        raise RuntimeError(
            "Versión de revisión de diseño inesperada: "
            f"{payload.get('designReviewVersion')!r}."
        )
    return payload


def load_cycle_folds(
    cycle: int,
    context: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Carga los pliegues walk-forward congelados del prerregistro del ciclo."""
    prereg_path = (
        CAMPAIGN_EVIDENCE_DIR
        / "ciclos"
        / f"ciclo-{int(cycle)}"
        / "preregistro.json"
    )
    if not prereg_path.exists():
        raise FileNotFoundError(f"Falta el prerregistro congelado: {prereg_path}")
    prereg = _read_json(prereg_path)
    if int(prereg.get("cycle") or 0) != int(cycle):
        raise RuntimeError("El prerregistro no corresponde al ciclo solicitado.")
    corpus = prereg.get("corpus") or {}
    raw_folds = list(corpus.get("walkForward") or [])
    if len(raw_folds) != int(WALK_FORWARD_FOLDS):
        raise RuntimeError(
            f"El ciclo {cycle} no declara {WALK_FORWARD_FOLDS} pliegues: "
            f"{len(raw_folds)}."
        )
    development = corpus.get("development") or {}
    context_development = context.get("development") or {}
    if (
        str(development.get("startDate") or "")
        != str(context_development.get("startDate") or "")
        or str(development.get("endDate") or "")
        != str(context_development.get("endDate") or "")
        or sorted(development.get("assetIds") or [])
        != sorted(context.get("assets") or [])
    ):
        raise RuntimeError(
            f"El tramo de desarrollo del prerregistro no coincide con el corpus del ciclo {cycle}."
        )
    folds: list[dict[str, Any]] = []
    for raw in sorted(raw_folds, key=lambda item: int(item["fold"])):
        entry = {
            "fold": int(raw["fold"]),
            "startDate": str(raw["startDate"]),
            "endDate": str(raw["endDate"]),
            "purgedBeforeStart": bool(raw.get("purgedBeforeStart", True)),
            "embargoBars": int(raw.get("embargoBars") or 0),
            "horizonBars": int(raw.get("horizonBars") or 0),
        }
        if entry["startDate"] > entry["endDate"]:
            raise RuntimeError(
                f"Pliegue inválido en el ciclo {cycle}: {entry['fold']}."
            )
        if entry["horizonBars"] != int(WINDOW_BARS):
            raise RuntimeError(
                f"El pliegue {entry['fold']} del ciclo {cycle} no usa horizonte {WINDOW_BARS}."
            )
        if entry["embargoBars"] != int(EMBARGO_BARS):
            raise RuntimeError(
                f"El pliegue {entry['fold']} del ciclo {cycle} no usa embargo {EMBARGO_BARS}."
            )
        if not entry["purgedBeforeStart"]:
            raise RuntimeError(
                f"El pliegue {entry['fold']} del ciclo {cycle} no declara purga previa."
            )
        folds.append(entry)
    manifest_path = CAMPAIGN_EVIDENCE_DIR / "corpus" / f"ciclo-{int(cycle)}" / "manifest.json"
    meta = {
        "cycle": int(cycle),
        "cutoff": str(context.get("cutoff") or ""),
        "corpusId": (context.get("preregistration") or {}).get("corpusId"),
        "corpusArtifactHash": (context.get("preregistration") or {}).get(
            "corpusArtifactHash"
        ),
        "manifestPath": _relative(manifest_path),
        "manifestSha256": str(context.get("manifestSha256") or ""),
        "preregistrationPath": _relative(prereg_path),
        "preregistrationSha256": sha256_file(prereg_path),
        "development": deepcopy(development),
        "walkForward": deepcopy(folds),
        "holdoutBarsLoaded": int(context.get("holdoutBarsLoaded") or 0),
    }
    return folds, meta


def recompute_finalist_signatures(
    design: Mapping[str, Any],
    *,
    workers: int = 1,
) -> dict[str, Any]:
    """Recompila en desarrollo las firmas de los cuatro finalistas."""
    validation = load_validation_reference()
    config_by_hash = {
        str(item["configHash"]): item["config"]
        for item in validation["levers"]
    }
    design_by_hash = {
        str(item["configHash"]): item
        for item in design["representatives"]
    }
    missing_design = [
        spec["configHash"]
        for spec in FINALIST_SPECS
        if spec["configHash"] not in design_by_hash
    ]
    if missing_design:
        raise RuntimeError(
            "Finalistas ausentes del diseño experimental congelado: "
            f"{missing_design}."
        )
    missing_validation = [
        spec["configHash"]
        for spec in FINALIST_SPECS
        if spec["configHash"] not in config_by_hash
    ]
    if missing_validation:
        raise RuntimeError(
            "Finalistas ausentes de la validación congelada: "
            f"{missing_validation}."
        )
    for spec in FINALIST_SPECS:
        digest = spec["configHash"]
        design_rep = design_by_hash[digest]
        normalized_hash = experiment_config_hash(dict(design_rep["config"]))
        if normalized_hash != digest:
            raise RuntimeError(
                f"El configHash del finalista {digest} no se reproduce al normalizar."
            )
        if experiment_config_hash(dict(config_by_hash[digest])) != digest:
            raise RuntimeError(
                f"La configuración de validación del finalista {digest} no reproduce su hash."
            )

    selected_cycles = sorted(int(cycle) for cycle in design["cycles"])
    contexts = [load_cycle_development(cycle) for cycle in selected_cycles]
    prepared = [
        {
            "configHash": spec["configHash"],
            "config": deepcopy(design_by_hash[spec["configHash"]]["config"]),
        }
        for spec in FINALIST_SPECS
    ]
    tasks: list[dict[str, Any]] = []
    for context in contexts:
        for asset in sorted(context["assets"]):
            tasks.append(
                {
                    "cycle": int(context["cycle"]),
                    "asset": str(asset),
                    "bars": list((context["bars"] or {}).get(asset) or []),
                    "startDate": str(context["development"]["startDate"]),
                    "endDate": str(context["development"]["endDate"]),
                    "levers": prepared,
                }
            )
    if int(workers) > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(max_workers=int(workers)) as executor:
            results = list(executor.map(evaluate_asset_decision_windows, tasks))
    else:
        results = [evaluate_asset_decision_windows(task) for task in tasks]

    signatures: dict[str, list[str]] = {
        spec["configHash"]: [] for spec in FINALIST_SPECS
    }
    windows_by_cycle: dict[int, dict[str, int]] = {
        cycle: {} for cycle in selected_cycles
    }
    for task, result in zip(tasks, results, strict=True):
        if int(result.get("holdoutBarsLoaded") or 0) != 0:
            raise RuntimeError("La recompilación de potencia cargó barras de hold-out.")
        cycle = int(task["cycle"])
        asset = str(task["asset"])
        windows_by_cycle[cycle][asset] = int(result.get("windowsEvaluated") or 0)
        for digest, keys in (result.get("decisionWindows") or {}).items():
            if digest in signatures:
                signatures[str(digest)].extend(str(key) for key in keys)

    windows_per_cycle: dict[str, int] = {}
    assets_per_cycle: dict[str, int] = {}
    for context in contexts:
        cycle = int(context["cycle"])
        by_asset = windows_by_cycle.get(cycle, {})
        total = sum(by_asset.values())
        if total != EXPECTED_WINDOWS_PER_CYCLE:
            raise RuntimeError(
                f"El ciclo {cycle} recompila {total} ventanas y se esperaban "
                f"{EXPECTED_WINDOWS_PER_CYCLE}."
            )
        if len(by_asset) != EXPECTED_ASSETS_PER_CYCLE:
            raise RuntimeError(
                f"El ciclo {cycle} recompila {len(by_asset)} activos y se esperaban "
                f"{EXPECTED_ASSETS_PER_CYCLE}."
            )
        windows_per_cycle[str(cycle)] = total
        assets_per_cycle[str(cycle)] = len(by_asset)

    signature_check: list[dict[str, Any]] = []
    for spec in FINALIST_SPECS:
        digest = spec["configHash"]
        design_rep = design_by_hash[digest]
        keys = sorted(signatures[digest])
        if len(keys) != len(set(keys)):
            raise RuntimeError(
                f"Ventanas duplicadas en la firma recompilada de {digest}."
            )
        recomputed_hash = signature_hash(keys)
        if len(keys) != int(design_rep["designDecisionChangeWindows"]):
            raise RuntimeError(
                f"La firma recompilada de {digest} no reproduce el diseño: "
                f"{len(keys)} != {design_rep['designDecisionChangeWindows']}."
            )
        if recomputed_hash != str(design_rep["designSignatureHash"]):
            raise RuntimeError(
                f"El signatureHash recompilado de {digest} no reproduce el diseño."
            )
        per_cycle_check: list[dict[str, Any]] = []
        for cycle in selected_cycles:
            cycle_keys = [key for key in keys if key.startswith(f"c{cycle}|")]
            design_cycle = next(
                (
                    entry
                    for entry in design_rep["designPerCycle"]
                    if int(entry.get("cycle") or 0) == cycle
                ),
                None,
            )
            expected_count = (
                int((design_cycle or {}).get("decisionChangeWindows") or 0)
                if design_cycle is not None
                else None
            )
            if expected_count is not None and len(cycle_keys) != expected_count:
                raise RuntimeError(
                    f"La firma recompilada de {digest} en el ciclo {cycle} no "
                    f"reproduce el diseño: {len(cycle_keys)} != {expected_count}."
                )
            per_cycle_check.append(
                {
                    "cycle": cycle,
                    "decisionChangeWindows": len(cycle_keys),
                    "reproducesDesign": expected_count is None
                    or len(cycle_keys) == expected_count,
                }
            )
        signature_check.append(
            {
                "configHash": digest,
                "hypothesisId": design_rep.get("hypothesisId"),
                "decisionChangeWindows": len(keys),
                "signatureHash": recomputed_hash,
                "reproducesDesign": True,
                "perCycle": per_cycle_check,
            }
        )

    return {
        "signatures": signatures,
        "contexts": contexts,
        "cycleSummary": {
            "cycles": selected_cycles,
            "windowsPerCycle": windows_per_cycle,
            "assetsPerCycle": assets_per_cycle,
            "windowsEvaluatedPerFinalist": EXPECTED_WINDOWS_PER_CYCLE
            * len(selected_cycles),
            "windowEvaluations": len(FINALIST_SPECS)
            * EXPECTED_WINDOWS_PER_CYCLE
            * len(selected_cycles),
            "holdoutBarsLoaded": 0,
        },
        "signatureCheck": signature_check,
    }


def _bar_dates_by_cycle(
    contexts: Sequence[Mapping[str, Any]],
) -> dict[int, dict[str, list[str]]]:
    result: dict[int, dict[str, list[str]]] = {}
    for context in contexts:
        cycle = int(context["cycle"])
        by_asset: dict[str, list[str]] = {}
        for asset in sorted(context["assets"]):
            bars = sorted(
                (context.get("bars") or {}).get(str(asset)) or [],
                key=lambda bar: str(bar.timestamp),
            )
            by_asset[str(asset)] = [str(bar.timestamp)[:10] for bar in bars]
        result[cycle] = by_asset
    return result


def build_design_power_diagnostic(
    *,
    workers: int = 1,
    jaccard_threshold: float = HIGH_OVERLAP_JACCARD_THRESHOLD,
) -> dict[str, Any]:
    """Construye el artefacto JSON determinista de potencia sin escribir."""
    design = load_design_reference()
    validation = load_validation_reference()
    sensitivity = load_sensitivity_reference()
    review = load_design_review_reference()
    protocol = verify_protocol_seal()
    recomputation = recompute_finalist_signatures(design, workers=workers)
    contexts = list(recomputation["contexts"])
    signatures = recomputation["signatures"]

    design_by_hash = {
        str(item["configHash"]): item for item in design["representatives"]
    }
    identifiability = review.get("identifiability") or {}
    thresholds_hash = str(identifiability.get("thresholdsConfigHash") or "")
    if thresholds_hash != THRESHOLDS_CONFIG_HASH:
        raise RuntimeError(
            "El thresholdsConfigHash de la revisión no es el congelado esperado: "
            f"{thresholds_hash!r}."
        )
    root_thresholds = identifiability.get("thresholds") or {}
    ident_by_hash = {
        str(item.get("configHash") or ""): item
        for item in (identifiability.get("entries") or [])
    }
    power_by_hash = {
        str(item.get("configHash") or ""): item
        for item in ((review.get("powerCoverage") or {}).get("candidates") or [])
    }
    review_signature_by_hash = {
        str(item.get("configHash") or ""): item
        for item in ((review.get("recomputation") or {}).get("signatureCheck") or [])
    }

    thresholds_windows = {str(key) for key in signatures[thresholds_hash]}
    root_metrics = root_thresholds.get("metrics") or {}
    if int(root_metrics.get("rawWindows") or 0) != len(thresholds_windows):
        raise RuntimeError(
            "La firma propia de thresholds no reproduce las ventanas de la revisión."
        )

    finalists: list[dict[str, Any]] = []
    basis_signatures: dict[str, set[str]] = {}
    for spec in FINALIST_SPECS:
        digest = spec["configHash"]
        design_rep = design_by_hash[digest]
        full_windows = {str(key) for key in signatures[digest]}
        if spec["episodeBasis"] == "own_signature":
            if digest != thresholds_hash:
                raise RuntimeError("Solo unit_thresholds puede usar firma propia.")
            basis_windows = set(full_windows)
            expected_windows = int(root_metrics.get("rawWindows") or 0)
            expected_episodes = int(root_metrics.get("nonOverlappingEpisodes") or 0)
            expected_residual_hash = None
        else:
            ident = ident_by_hash.get(digest)
            if ident is None:
                raise RuntimeError(
                    f"El finalista {digest} no aparece en la identificabilidad congelada."
                )
            basis_windows = full_windows - thresholds_windows
            expected_windows = int(ident.get("residualWindows") or 0)
            expected_episodes = int(
                (ident.get("residualMetrics") or {}).get("nonOverlappingEpisodes") or 0
            )
            expected_residual_hash = str(ident.get("residualSignatureHash") or "")
            computed_residual_hash = hashlib.sha256(
                "\n".join(sorted(basis_windows)).encode("utf-8")
            ).hexdigest()
            if computed_residual_hash != expected_residual_hash:
                raise RuntimeError(
                    f"La firma residual de {digest} no reproduce la revisión: "
                    f"{computed_residual_hash} != {expected_residual_hash}."
                )
        if len(basis_windows) != expected_windows:
            raise RuntimeError(
                f"La firma de contraste de {digest} tiene {len(basis_windows)} ventanas "
                f"y la revisión declara {expected_windows}."
            )
        review_signature = review_signature_by_hash.get(digest) or {}
        if str(review_signature.get("signatureHash") or "") != str(
            design_rep["designSignatureHash"]
        ):
            raise RuntimeError(
                f"La revisión congelada no declara la firma de {digest} que reproduce el diseño."
            )
        basis_signatures[digest] = basis_windows
        finalists.append(
            {
                "hypothesisId": spec["hypothesisId"],
                "configHash": digest,
                "parameterKey": design_rep.get("parameterKey"),
                "structuralGroup": design_rep.get("structuralGroup"),
                "episodeBasis": spec["episodeBasis"],
                "reviewRole": spec["reviewRole"],
                "signatureWindows": len(full_windows),
                "contrastWindows": len(basis_windows),
                "expectedEpisodes": expected_episodes,
                "config": deepcopy(design_rep.get("config") or {}),
            }
        )

    folds_by_cycle: dict[int, list[dict[str, Any]]] = {}
    cycle_corpora: list[dict[str, Any]] = []
    for context in contexts:
        folds, meta = load_cycle_folds(int(context["cycle"]), context)
        folds_by_cycle[int(context["cycle"])] = folds
        cycle_corpora.append(meta)
    bar_dates_by_cycle = _bar_dates_by_cycle(contexts)

    power_candidates: list[dict[str, Any]] = []
    for finalist in finalists:
        digest = finalist["configHash"]
        expected_episodes = int(finalist["expectedEpisodes"])
        control = fold_power_control(
            config_hash=digest,
            hypothesis_id=finalist["hypothesisId"],
            parameter_key=finalist["parameterKey"],
            structural_group=finalist["structuralGroup"],
            episode_basis=finalist["episodeBasis"],
            windows=basis_signatures[digest],
            total_windows=int(finalist["contrastWindows"]),
            folds_by_cycle=folds_by_cycle,
            bar_dates_by_cycle=bar_dates_by_cycle,
            min_closed_operable=MIN_CLOSED_OPERABLE,
            min_episodes_for_hypothesis=MIN_EPISODES_FOR_HYPOTHESIS,
            min_fold_closed=MIN_FOLD_CLOSED,
            walk_forward_folds=WALK_FORWARD_FOLDS,
            embargo_bars=EMBARGO_BARS,
            window_bars=WINDOW_BARS,
            holdout_fraction=HOLDOUT_FRACTION,
        )
        if int(control["episodes"]) != expected_episodes:
            raise RuntimeError(
                f"Los episodios de {digest} no reproducen la revisión: "
                f"{control['episodes']} != {expected_episodes}."
            )
        previous = power_by_hash.get(digest) or {}
        control["reviewPrevious"] = {
            "episodes": int(previous.get("episodes") or 0),
            "episodesPerFold": int(previous.get("episodesPerFold") or 0),
            "sampleVerdict": previous.get("sampleVerdict"),
            "criteria": deepcopy(previous.get("criteria") or {}),
            "coverageVerdict": previous.get("coverageVerdict"),
            "holdoutEpisodesEstimate": int(
                previous.get("holdoutEpisodesEstimate") or 0
            ),
        }
        control["changedFromReview"] = (
            control["coverageVerdict"] != previous.get("coverageVerdict")
            or control["foldVerdict"]
            != (previous.get("criteria") or {}).get("S4_walk_forward_embargo")
        )
        control["reviewRole"] = finalist["reviewRole"]
        power_candidates.append(control)

    finalist_metadata = [
        {
            "configHash": item["configHash"],
            "hypothesisId": item["hypothesisId"],
            "parameterKey": item["parameterKey"],
            "structuralGroup": item["structuralGroup"],
        }
        for item in finalists
    ]
    redundancy = redundancy_control(
        finalist_metadata,
        basis_signatures,
        full_signatures=signatures,
        focus_hypothesis_ids=FOCUS_HYPOTHESIS_PAIRS,
        jaccard_threshold=float(jaccard_threshold),
    )
    multiplicity = multiplicity_options(finalist_metadata, FAMILY_DEFINITIONS)
    summary = build_power_summary(
        power_candidates,
        redundancy,
        multiplicity,
        previous_evaluable=int(
            ((review.get("powerCoverage") or {}).get("summary") or {}).get(
                "evaluable"
            )
            or 0
        ),
    )

    isolation = isolation_flags()
    isolation.update(
        {
            "hypothesesSealed": 0,
            "hypothesesAuthorizedForPreregistration": [],
            "sealed": False,
            "preregistrationAuthorized": False,
            "holdoutNotOpened": True,
        }
    )
    payload: dict[str, Any] = {
        "designPowerVersion": LEVER_DESIGN_POWER_VERSION,
        "generatedBy": "tools/adr059_2_demo_empirical/lever_design_power.py",
        "generatedAt": datetime.now(UTC).isoformat(),
        "sourceCommit": _git_head(),
        "sourceFiles": _source_files_digest(),
        "protocol": protocol,
        "reference": {
            "design": {
                "path": design["path"],
                "artifactHash": design["artifactHash"],
                "designVersion": design["designVersion"],
            },
            "validation": {
                "path": validation["path"],
                "artifactHash": validation["artifactHash"],
                "validationVersion": validation["validationVersion"],
            },
            "sensitivity": {
                "path": sensitivity["path"],
                "artifactHash": sensitivity["artifactHash"],
                "sensitivityVersion": sensitivity["sensitivityVersion"],
            },
            "designReview": {
                "path": _relative(DESIGN_REVIEW_ARTIFACT),
                "artifactHash": review["artifactHash"],
                "designReviewVersion": review["designReviewVersion"],
            },
        },
        "cycleCorpora": cycle_corpora,
        "constants": {
            "minClosedOperable": int(MIN_CLOSED_OPERABLE),
            "minEpisodesForHypothesis": int(MIN_EPISODES_FOR_HYPOTHESIS),
            "minFoldClosed": int(MIN_FOLD_CLOSED),
            "walkForwardFolds": int(WALK_FORWARD_FOLDS),
            "embargoBars": int(EMBARGO_BARS),
            "measurementWindowBars": int(WINDOW_BARS),
            "holdoutFraction": float(HOLDOUT_FRACTION),
            "alpha": float(ALPHA),
            "windowsPerCycle": int(EXPECTED_WINDOWS_PER_CYCLE),
            "assetsPerCycle": int(EXPECTED_ASSETS_PER_CYCLE),
        },
        "isolation": isolation,
        "finalists": finalists,
        "recomputation": {
            "cycleSummary": recomputation["cycleSummary"],
            "finalistsRecomputed": len(recomputation["signatureCheck"]),
            "signatureCheck": recomputation["signatureCheck"],
            "decisionSignaturesReproduceDesign": all(
                bool(item["reproducesDesign"])
                for item in recomputation["signatureCheck"]
            ),
        },
        "powerByFold": {
            "candidates": power_candidates,
            "summary": {
                "candidates": len(power_candidates),
                "minimumEpisodesPerFold": min(
                    (int(item["minimumEpisodesPerFold"]) for item in power_candidates),
                    default=0,
                ),
                "maximumEpisodesPerFold": max(
                    (int(item["maximumEpisodesPerFold"]) for item in power_candidates),
                    default=0,
                ),
                "coverageEvaluable": sum(
                    1
                    for item in power_candidates
                    if item["coverageVerdict"] == "evaluable"
                ),
                "coverageAtRisk": sum(
                    1
                    for item in power_candidates
                    if item["coverageVerdict"] == "at_risk"
                ),
                "coverageNotEvaluable": sum(
                    1
                    for item in power_candidates
                    if item["coverageVerdict"] == "not_evaluable"
                ),
            },
        },
        "redundancy": redundancy,
        "multiplicityOptions": multiplicity,
        "decisionStatus": {
            "state": "PENDIENTE DE DECISION HUMANA",
            "authorizationRequired": True,
            "options": ["A_familia_3", "B_familia_4", "C_no_prerregistrar"],
            "notes": (
                "El artefacto no elige opción ni autoriza el prerregistro. La "
                "decisión humana debe registrar la familia definitiva, la "
                "justificación de no redundancia del eje cmo, la evidencia de "
                "potencia por pliegue y el alpha ajustado antes de sellar."
            ),
        },
        "summary": summary,
        "artifactHash": "",
    }
    payload["artifactHash"] = sealed_hash(payload)
    return payload


def write_design_power_diagnostic(
    payload: Mapping[str, Any],
    output_path: Path | None = None,
) -> Path:
    target = DEFAULT_OUTPUT if output_path is None else Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return target


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Potencia real por pliegue walk-forward de los finalistas ADR-059.2"
        )
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Ruta del JSON de potencia por pliegue.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Procesos worker para la recompilación (el resultado es determinista).",
    )
    parser.add_argument(
        "--jaccard-threshold",
        type=float,
        default=HIGH_OVERLAP_JACCARD_THRESHOLD,
        help="Umbral de Jaccard para marcar alta superposición como correlacionada.",
    )
    args = parser.parse_args(argv)
    payload = build_design_power_diagnostic(
        workers=max(1, int(args.workers)),
        jaccard_threshold=float(args.jaccard_threshold),
    )
    target = write_design_power_diagnostic(payload, args.output)
    print(f"Potencia por pliegue escrita en {target}")
    print(f"Artifact hash: {payload['artifactHash']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

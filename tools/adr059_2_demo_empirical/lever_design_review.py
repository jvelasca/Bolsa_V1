"""Revisión de diseño v1 de las palancas validadas ADR-059.2 (solo lectura).

Recompila en memoria las firmas de cambio de decisión de los 28 representantes
del diseño experimental v1 sobre las ventanas de desarrollo de los ciclos 1, 2 y
3, verifica que reproducen el artefacto congelado ``lever-design.json`` y aplica
los tres controles recomendados por el dictamen de auditoría antes de sellar:

- independencia estadística entre representantes;
- identificabilidad frente a ``thresholds``, tratado como eje estructural propio;
- potencia y cobertura por criterio de dictamen (``S1``–``S5``, ``R1``–``R2``,
  ``I1``–``I2``), más el recálculo de Bonferroni sobre la familia definitiva.

No consulta la red, no abre el hold-out, no escribe en la base de datos ni en el
ledger vivo, no modifica el compilador ni el perfil operativo, no sella
hipótesis y no demuestra mejora empírica (``improvementDemonstrated=false``,
``activationAllowed=false``).

Uso:
    .\\.venv\\Scripts\\python.exe -m tools.adr059_2_demo_empirical.lever_design_review --workers 8
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bolsa_analytics.analysis.compiler_sensitivity_v1 import payload_sha256  # noqa: E402
from bolsa_analytics.analysis.experimental_v1 import (  # noqa: E402
    BASELINE_CONFIG,
    experiment_config_hash,
)
from bolsa_analytics.analysis.lever_design_review_v1 import (  # noqa: E402
    LEVER_DESIGN_REVIEW_VERSION,
    build_design_review_summary,
    identifiability_control,
    independence_control,
    multiplicity_control,
    power_coverage_control,
)
from bolsa_analytics.analysis.lever_design_v1 import (  # noqa: E402
    HIGH_OVERLAP_JACCARD_THRESHOLD,
    LEVER_DESIGN_VERSION,
    signature_hash,
)
from tools.adr059_2_demo_empirical.compiler_sensitivity import (  # noqa: E402
    load_cycle_development,
    verify_protocol_seal,
)
from tools.adr059_2_demo_empirical.lever_design import (  # noqa: E402
    EXPECTED_LEVERS,
    EXPECTED_WINDOWS_PER_CYCLE,
    evaluate_asset_decision_windows,
    isolation_flags,
    load_sensitivity_reference,
    load_validation_reference,
)
from tools.adr059_2_demo_empirical.sealing import sha256_file  # noqa: E402

EVIDENCE_DIR = (
    REPO_ROOT / "docs/engineering/evidence/adr059-2-lever-design-review-v1-2026-12-28"
)
DEFAULT_OUTPUT = EVIDENCE_DIR / "lever-design-review.json"
DESIGN_ARTIFACT = (
    REPO_ROOT
    / "docs/engineering/evidence/adr059-2-lever-design-v1-2026-12-28"
    / "lever-design.json"
)
EXPECTED_DESIGN_HASH = (
    "162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec"
)
EXPECTED_REPRESENTATIVES = 28
EXPECTED_HYPOTHESES = 28
EXPECTED_ASSETS_PER_CYCLE = 3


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


def _source_files_digest() -> dict[str, str]:
    paths = [
        REPO_ROOT
        / "packages/py/analytics/src/bolsa_analytics/analysis/lever_design_review_v1.py",
        REPO_ROOT / "tools/adr059_2_demo_empirical/lever_design_review.py",
    ]
    return {
        str(path.relative_to(REPO_ROOT)).replace("\\", "/"): sha256_file(path)
        for path in paths
    }


def load_design_reference(design_path: Path | None = None) -> dict[str, Any]:
    """Carga y verifica el artefacto congelado del diseño experimental v1."""
    path = DESIGN_ARTIFACT if design_path is None else Path(design_path)
    payload = _read_json(path)
    if not isinstance(payload, dict):
        raise RuntimeError("El artefacto de diseño experimental no es un objeto JSON.")
    stored_hash = str(payload.get("artifactHash") or "")
    without_hash = {key: value for key, value in payload.items() if key != "artifactHash"}
    recomputed_hash = payload_sha256(without_hash)
    if stored_hash != recomputed_hash:
        raise RuntimeError(
            "El artefacto de diseño no reproduce su artifactHash: "
            f"declarado={stored_hash} recalculado={recomputed_hash}."
        )
    if stored_hash != EXPECTED_DESIGN_HASH:
        raise RuntimeError(
            "El artefacto de diseño no es el lever_design_v1 congelado esperado: "
            f"{stored_hash} != {EXPECTED_DESIGN_HASH}."
        )
    if str(payload.get("designVersion")) != LEVER_DESIGN_VERSION:
        raise RuntimeError(
            f"Versión de diseño inesperada: {payload.get('designVersion')!r}."
        )
    if str(payload.get("baselineConfigHash") or "") != experiment_config_hash(
        BASELINE_CONFIG
    ):
        raise RuntimeError(
            "El baselineConfigHash del diseño no coincide con BASELINE_CONFIG."
        )
    hypotheses = list(payload.get("hypotheses") or [])
    if len(hypotheses) != EXPECTED_HYPOTHESES:
        raise RuntimeError(
            f"El artefacto de diseño no contiene {EXPECTED_HYPOTHESES} borradores: "
            f"{len(hypotheses)}."
        )
    hypothesis_by_hash = {
        str(item.get("configHash") or ""): str(item.get("hypothesisId") or "")
        for item in hypotheses
    }
    selection = payload.get("selection") or {}
    details = list(selection.get("representativeDetails") or [])
    if len(details) != EXPECTED_REPRESENTATIVES:
        raise RuntimeError(
            f"El diseño no contiene {EXPECTED_REPRESENTATIVES} representantes: "
            f"{len(details)}."
        )
    levers_by_hash = {
        str(item.get("configHash") or ""): item
        for item in (payload.get("levers") or [])
    }
    representatives: list[dict[str, Any]] = []
    for detail in sorted(details, key=lambda item: str(item.get("configHash") or "")):
        digest = str(detail.get("configHash") or "")
        lever = levers_by_hash.get(digest)
        if lever is None:
            raise RuntimeError(
                f"El representante {digest} no aparece en los levers del diseño."
            )
        representatives.append(
            {
                "configHash": digest,
                "parameterKey": detail.get("parameterKey"),
                "structuralGroup": detail.get("structuralGroup"),
                "hypothesisId": hypothesis_by_hash.get(digest),
                "contrastUnitId": detail.get("contrastUnitId"),
                "isPrimaryForUnit": bool(detail.get("isPrimaryForUnit")),
                "designDecisionChangeWindows": int(
                    (lever.get("development") or {}).get("decisionChangeWindows") or 0
                ),
                "designSignatureHash": str(
                    (lever.get("development") or {}).get("signatureHash") or ""
                ),
                "designPerCycle": deepcopy(
                    (lever.get("development") or {}).get("perCycle") or []
                ),
                "config": deepcopy(lever.get("config") or {}),
            }
        )
    cycles = [int(item["cycle"]) for item in (payload.get("cycles") or [])]
    return {
        "path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "artifactHash": stored_hash,
        "designVersion": str(payload.get("designVersion")),
        "hypotheses": hypotheses,
        "representatives": representatives,
        "cycles": cycles,
        "leversInDesign": len(levers_by_hash),
        "reference": deepcopy(payload.get("reference") or {}),
    }


def _task_payloads(
    context: Mapping[str, Any],
    configs: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    prepared = [
        {
            "configHash": str(item["configHash"]),
            "config": deepcopy(item["config"]),
        }
        for item in configs
    ]
    tasks: list[dict[str, Any]] = []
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
    return tasks


def recompute_representative_signatures(
    design: Mapping[str, Any],
    *,
    workers: int = 1,
) -> dict[str, Any]:
    """Recompila en desarrollo las firmas de los 28 representantes."""
    validation = load_validation_reference()
    config_by_hash = {
        str(item["configHash"]): item["config"]
        for item in validation["levers"]
    }
    representatives = list(design["representatives"])
    if len(representatives) != EXPECTED_REPRESENTATIVES:
        raise RuntimeError(
            "El diseño no contiene los representantes esperados para recompilar."
        )
    if len(config_by_hash) != EXPECTED_LEVERS:
        raise RuntimeError("La validación no contiene las 44 palancas esperadas.")
    missing = [
        item["configHash"]
        for item in representatives
        if item["configHash"] not in config_by_hash
    ]
    if missing:
        raise RuntimeError(
            "Representantes sin configuración en la validación congelada: "
            f"{missing}."
        )
    selected_cycles = sorted(int(cycle) for cycle in design["cycles"])
    if not selected_cycles:
        raise RuntimeError("El diseño no declara ciclos evaluados.")
    contexts = [load_cycle_development(cycle) for cycle in selected_cycles]
    tasks: list[dict[str, Any]] = []
    for context in contexts:
        tasks.extend(_task_payloads(context, representatives))
    if int(workers) > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(max_workers=int(workers)) as executor:
            results = list(executor.map(evaluate_asset_decision_windows, tasks))
    else:
        results = [evaluate_asset_decision_windows(task) for task in tasks]
    signatures: dict[str, list[str]] = {
        str(item["configHash"]): [] for item in representatives
    }
    windows_by_cycle: dict[int, dict[str, int]] = {cycle: {} for cycle in selected_cycles}
    for task, result in zip(tasks, results, strict=True):
        if int(result.get("holdoutBarsLoaded") or 0) != 0:
            raise RuntimeError("La recompilación de la revisión cargó barras de hold-out.")
        cycle = int(task["cycle"])
        asset = str(task["asset"])
        windows_by_cycle[cycle][asset] = int(result.get("windowsEvaluated") or 0)
        for digest, keys in (result.get("decisionWindows") or {}).items():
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
        windows_per_cycle[str(cycle)] = total
        assets_per_cycle[str(cycle)] = len(by_asset)
    total_windows = sum(windows_per_cycle.values())
    if int(design["leversInDesign"]) != EXPECTED_LEVERS:
        raise RuntimeError("El diseño no declara las 44 palancas esperadas.")
    signature_check: list[dict[str, Any]] = []
    for item in representatives:
        digest = str(item["configHash"])
        keys = sorted(signatures[digest])
        if len(keys) != len(set(keys)):
            raise RuntimeError(
                f"Ventanas duplicadas en la firma recompilada de {digest}."
            )
        recomputed_hash = signature_hash(keys)
        if len(keys) != int(item["designDecisionChangeWindows"]):
            raise RuntimeError(
                f"La firma recompilada de {digest} no reproduce el diseño: "
                f"{len(keys)} != {item['designDecisionChangeWindows']}."
            )
        if recomputed_hash != str(item["designSignatureHash"]):
            raise RuntimeError(
                f"El signatureHash recompilado de {digest} no reproduce el diseño."
            )
        per_cycle_check = []
        for cycle in selected_cycles:
            cycle_keys = [
                key for key in keys if key.startswith(f"c{cycle}|")
            ]
            design_cycle = next(
                (
                    entry
                    for entry in item["designPerCycle"]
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
                "hypothesisId": item.get("hypothesisId"),
                "decisionChangeWindows": len(keys),
                "signatureHash": recomputed_hash,
                "reproducesDesign": True,
                "perCycle": per_cycle_check,
            }
        )
    return {
        "signatures": signatures,
        "cycleSummary": {
            "cycles": selected_cycles,
            "windowsPerCycle": windows_per_cycle,
            "assetsPerCycle": assets_per_cycle,
            "windowsEvaluatedPerRepresentative": total_windows,
            "windowEvaluations": total_windows * len(representatives),
            "holdoutBarsLoaded": 0,
        },
        "signatureCheck": signature_check,
    }


def build_design_review_diagnostic(
    *,
    workers: int = 1,
    jaccard_threshold: float = HIGH_OVERLAP_JACCARD_THRESHOLD,
    design_path: Path | None = None,
) -> dict[str, Any]:
    """Construye el artefacto JSON determinista de la revisión sin escribir."""
    design = load_design_reference(design_path)
    validation = load_validation_reference()
    sensitivity = load_sensitivity_reference()
    protocol = verify_protocol_seal()
    recomputation = recompute_representative_signatures(design, workers=workers)
    signatures = recomputation["signatures"]
    cycle_summary = recomputation["cycleSummary"]
    metadata = [
        {
            "configHash": item["configHash"],
            "parameterKey": item["parameterKey"],
            "structuralGroup": item["structuralGroup"],
            "hypothesisId": item["hypothesisId"],
        }
        for item in design["representatives"]
    ]
    independence = independence_control(
        metadata,
        signatures,
        jaccard_threshold=float(jaccard_threshold),
    )
    identifiability = identifiability_control(metadata, signatures)
    windows_per_cycle = int(cycle_summary["windowsPerCycle"].get("1") or 0)
    assets_per_cycle = int(cycle_summary["assetsPerCycle"].get("1") or 0)
    if len(set(cycle_summary["windowsPerCycle"].values())) != 1:
        raise RuntimeError("Los ciclos no comparten el número de ventanas.")
    if len(set(cycle_summary["assetsPerCycle"].values())) != 1:
        raise RuntimeError("Los ciclos no comparten el número de activos.")
    if assets_per_cycle != EXPECTED_ASSETS_PER_CYCLE:
        raise RuntimeError(
            f"Se esperaban {EXPECTED_ASSETS_PER_CYCLE} activos por ciclo y hay "
            f"{assets_per_cycle}."
        )
    power_coverage = power_coverage_control(
        identifiability,
        windows_per_cycle=windows_per_cycle,
        assets_per_cycle=assets_per_cycle,
    )
    multiplicity = multiplicity_control(identifiability, power_coverage)
    summary = build_design_review_summary(
        independence,
        identifiability,
        power_coverage,
        multiplicity,
        hypotheses_reviewed=len(design["hypotheses"]),
    )
    payload: dict[str, Any] = {
        "designReviewVersion": LEVER_DESIGN_REVIEW_VERSION,
        "generatedBy": "tools/adr059_2_demo_empirical/lever_design_review.py",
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
        },
        "baselineConfig": deepcopy(BASELINE_CONFIG),
        "baselineConfigHash": experiment_config_hash(BASELINE_CONFIG),
        "overlapThresholds": {"jaccardHighOverlap": float(jaccard_threshold)},
        "isolation": isolation_flags(),
        "recomputation": {
            "cycleSummary": cycle_summary,
            "representativesRecomputed": len(recomputation["signatureCheck"]),
            "signatureCheck": recomputation["signatureCheck"],
            "decisionSignaturesReproduceDesign": all(
                bool(item["reproducesDesign"])
                for item in recomputation["signatureCheck"]
            ),
        },
        "independence": independence,
        "identifiability": identifiability,
        "powerCoverage": power_coverage,
        "multiplicity": multiplicity,
        "summary": summary,
        "artifactHash": "",
    }
    payload["artifactHash"] = payload_sha256(
        {key: value for key, value in payload.items() if key != "artifactHash"}
    )
    return payload


def write_design_review_diagnostic(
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
            "Revisión de diseño v1 de las palancas del compilador ADR-059.2"
        )
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Ruta del JSON de revisión de diseño.",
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
    payload = build_design_review_diagnostic(
        workers=max(1, int(args.workers)),
        jaccard_threshold=float(args.jaccard_threshold),
    )
    target = write_design_review_diagnostic(payload, args.output)
    print(f"Revisión de diseño escrita en {target}")
    print(f"Artifact hash: {payload['artifactHash']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

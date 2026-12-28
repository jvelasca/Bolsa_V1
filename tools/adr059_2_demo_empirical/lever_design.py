"""Diseño experimental v1 de las 44 palancas validadas ADR-059.2 (solo lectura).

Recompila en memoria las 44 palancas validadas sobre las ventanas de desarrollo
de los tres ciclos, calcula la firma de ventanas con cambio de decisión de cada
palanca, agrupa por eje/parámetro estructural y por equivalencia de
comportamiento, clasifica los pares por solapamiento para evitar comparaciones
redundantes, selecciona representantes deterministas y genera borradores de
hipótesis con criterios explícitos de éxito, rechazo e inconclusión.

No consulta la red, no abre el hold-out, no escribe en la base de datos ni en el
ledger vivo, no modifica el compilador ni el perfil operativo y no demuestra
mejora empírica (``improvementDemonstrated=false``, ``activationAllowed=false``).
Los borradores de hipótesis no son un prerregistro sellado.

Uso:
    .\\.venv\\Scripts\\python.exe -m tools.adr059_2_demo_empirical.lever_design --workers 8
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
    build_experimental_card,
    experiment_config_hash,
    normalize_experiment_config,
)
from bolsa_analytics.analysis.lever_design_v1 import (  # noqa: E402
    EVIDENCE_DIMENSIONS_NOTE,
    HIGH_OVERLAP_JACCARD_THRESHOLD,
    HYPOTHESIS_ID_PREFIX,
    LEVER_DESIGN_VERSION,
    build_hypothesis_draft,
    select_levers,
    signature_hash,
    structural_group,
)
from bolsa_analytics.analysis.lever_validation_v1 import (  # noqa: E402
    declared_effect_for_config,
)
from tools.adr059_2_demo_empirical.compiler_sensitivity import (  # noqa: E402
    development_windows,
    load_cycle_development,
    verify_protocol_seal,
)
from tools.adr059_2_demo_empirical.sealing import sha256_file  # noqa: E402

EVIDENCE_DIR = (
    REPO_ROOT / "docs/engineering/evidence/adr059-2-lever-design-v1-2026-12-28"
)
DEFAULT_OUTPUT = EVIDENCE_DIR / "lever-design.json"
VALIDATION_ARTIFACT = (
    REPO_ROOT
    / "docs/engineering/evidence/adr059-2-lever-validation-v1-2026-12-28"
    / "lever-validation.json"
)
EXPECTED_VALIDATION_HASH = (
    "d44e4eb39352be4836d732fca31fe6621c9bc48bc44ed36c7b75797af9c6aa79"
)
SENSITIVITY_ARTIFACT = (
    REPO_ROOT
    / "docs/engineering/evidence/adr059-2-compiler-sensitivity-v2-2026-12-28"
    / "compiler-sensitivity.json"
)
EXPECTED_SENSITIVITY_HASH = (
    "5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8"
)
EXPECTED_LEVERS = 44
EXPECTED_WINDOWS_PER_CYCLE = 963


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


def isolation_flags() -> dict[str, Any]:
    return {
        "readOnly": True,
        "usedHoldout": False,
        "holdoutBarsParsed": False,
        "holdoutBarsLoaded": 0,
        "networkUsed": False,
        "writesLiveLedger": False,
        "writesDatabase": False,
        "mutatesCompiler": False,
        "mutatesOperationalProfile": False,
        "activationAllowed": False,
        "improvementDemonstrated": False,
        "profilesPromoted": 0,
        "ackEmitted": 0,
    }


def _source_files_digest() -> dict[str, str]:
    paths = [
        REPO_ROOT
        / "packages/py/analytics/src/bolsa_analytics/analysis/lever_design_v1.py",
        REPO_ROOT / "tools/adr059_2_demo_empirical/lever_design.py",
    ]
    return {
        str(path.relative_to(REPO_ROOT)).replace("\\", "/"): sha256_file(path)
        for path in paths
    }


def _fraction(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(float(count) / float(total), 6)


def load_validation_reference(validation_path: Path | None = None) -> dict[str, Any]:
    """Carga y verifica las 44 palancas validadas del artefacto congelado."""
    path = VALIDATION_ARTIFACT if validation_path is None else Path(validation_path)
    payload = _read_json(path)
    if not isinstance(payload, dict):
        raise RuntimeError("El artefacto de validación de palancas no es un objeto JSON.")
    stored_hash = str(payload.get("artifactHash") or "")
    without_hash = {key: value for key, value in payload.items() if key != "artifactHash"}
    recomputed_hash = payload_sha256(without_hash)
    if stored_hash != recomputed_hash:
        raise RuntimeError(
            "El artefacto de validación no reproduce su artifactHash: "
            f"declarado={stored_hash} recalculado={recomputed_hash}."
        )
    if stored_hash != EXPECTED_VALIDATION_HASH:
        raise RuntimeError(
            "El artefacto de validación no es el v1 congelado esperado: "
            f"{stored_hash} != {EXPECTED_VALIDATION_HASH}."
        )
    if str(payload.get("validationVersion")) != "lever_validation_v1":
        raise RuntimeError(
            f"Versión de validación inesperada: {payload.get('validationVersion')!r}."
        )
    summary = payload.get("summary") or {}
    expected_verdicts = {
        "validada": 44,
        "efecto_no_observado": 0,
        "efecto_colateral": 0,
        "traceability_error": 0,
    }
    if summary.get("leverVerdicts") != expected_verdicts:
        raise RuntimeError(
            "El artefacto de validación no declara 44 palancas validadas: "
            f"{summary.get('leverVerdicts')!r}."
        )
    baseline_hash = str(payload.get("baselineConfigHash") or "")
    if baseline_hash != experiment_config_hash(BASELINE_CONFIG):
        raise RuntimeError(
            "El baselineConfigHash de la validación no coincide con BASELINE_CONFIG."
        )
    cycle_windows: dict[int, int] = {}
    cycle_cutoffs: dict[int, str] = {}
    for cycle_payload in payload.get("cycles") or []:
        cycle = int(cycle_payload["cycle"])
        cycle_windows[cycle] = int(cycle_payload.get("windowsEvaluated") or 0)
        cycle_cutoffs[cycle] = str(cycle_payload.get("cutoff") or "")

    raw_levers = payload.get("levers") or []
    if len(raw_levers) != EXPECTED_LEVERS:
        raise RuntimeError(
            f"El artefacto de validación no contiene {EXPECTED_LEVERS} palancas: "
            f"{len(raw_levers)}."
        )
    levers: list[dict[str, Any]] = []
    for item in sorted(raw_levers, key=lambda entry: str(entry.get("configHash") or "")):
        digest = str(item.get("configHash") or "")
        normalized = normalize_experiment_config(dict(item.get("config") or {}))
        if experiment_config_hash(normalized) != digest:
            raise RuntimeError(
                f"El configHash de la palanca {digest} no se reproduce al normalizar."
            )
        aggregate = item.get("aggregate") or {}
        verdict = str(aggregate.get("verdict") or "")
        if verdict != "validada":
            raise RuntimeError(
                f"La palanca {digest} no está validada en el artefacto: {verdict!r}."
            )
        reference_per_cycle: dict[int, int] = {}
        for entry in item.get("perCycle") or []:
            reference_per_cycle[int(entry["cycle"])] = int(
                ((entry.get("summary") or {}).get("decisionChanged")) or 0
            )
        parameter_key = item.get("parameterKey")
        levers.append(
            {
                "configHash": digest,
                "config": normalized,
                "parameterKey": parameter_key,
                "parameterKeys": list(item.get("parameterKeys") or []),
                "axes": list(item.get("axes") or []),
                "specIds": list(item.get("specIds") or []),
                "origins": list(item.get("origins") or []),
                "declaredEffect": declared_effect_for_config(normalized),
                "structuralGroup": structural_group(parameter_key, normalized),
                "v2LeverClassifications": {
                    str(key): value
                    for key, value in (item.get("v2LeverClassifications") or {}).items()
                },
                "v2EffectiveInAllCycles": bool(item.get("v2EffectiveInAllCycles")),
                "v2EffectiveInSomeCycle": bool(item.get("v2EffectiveInSomeCycle")),
                "validationVerdict": verdict,
                "referenceWindowsEvaluated": int(aggregate.get("windowsEvaluated") or 0),
                "referenceDecisionChanged": int(aggregate.get("decisionChanged") or 0),
                "referencePerCycleDecisionChanged": reference_per_cycle,
            }
        )
    return {
        "path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "artifactHash": stored_hash,
        "validationVersion": str(payload.get("validationVersion")),
        "baselineConfigHash": baseline_hash,
        "cycleWindows": cycle_windows,
        "cycleCutoffs": cycle_cutoffs,
        "levers": levers,
    }


def load_sensitivity_reference(sensitivity_path: Path | None = None) -> dict[str, Any]:
    """Verifica el artefacto v2 congelado del diagnóstico de sensibilidad."""
    path = SENSITIVITY_ARTIFACT if sensitivity_path is None else Path(sensitivity_path)
    payload = _read_json(path)
    if not isinstance(payload, dict):
        raise RuntimeError("El artefacto de sensibilidad v2 no es un objeto JSON.")
    stored_hash = str(payload.get("artifactHash") or "")
    without_hash = {key: value for key, value in payload.items() if key != "artifactHash"}
    recomputed_hash = payload_sha256(without_hash)
    if stored_hash != recomputed_hash:
        raise RuntimeError(
            "El artefacto de sensibilidad v2 no reproduce su artifactHash: "
            f"declarado={stored_hash} recalculado={recomputed_hash}."
        )
    if stored_hash != EXPECTED_SENSITIVITY_HASH:
        raise RuntimeError(
            "El artefacto de sensibilidad no es el v2 congelado esperado: "
            f"{stored_hash} != {EXPECTED_SENSITIVITY_HASH}."
        )
    if str(payload.get("sensitivityVersion")) != "compiler_sensitivity_v2":
        raise RuntimeError(
            f"Versión de sensibilidad inesperada: {payload.get('sensitivityVersion')!r}."
        )
    if str(payload.get("baselineConfigHash") or "") != experiment_config_hash(
        BASELINE_CONFIG
    ):
        raise RuntimeError(
            "El baselineConfigHash de sensibilidad v2 no coincide con BASELINE_CONFIG."
        )
    return {
        "path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "artifactHash": stored_hash,
        "sensitivityVersion": str(payload.get("sensitivityVersion")),
    }


def evaluate_asset_decision_windows(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Firma de ventanas con cambio de decisión por palanca para un activo (worker)."""
    cycle = int(payload["cycle"])
    asset = str(payload["asset"])
    bars = list(payload["bars"])
    start_date = str(payload["startDate"])
    end_date = str(payload["endDate"])
    levers = list(payload["levers"])
    changes: dict[str, list[str]] = {
        str(item["configHash"]): [] for item in levers
    }
    windows = development_windows(bars, start_date=start_date, end_date=end_date)
    for bars_count, as_of, window in windows:
        baseline_card = build_experimental_card(window, BASELINE_CONFIG)
        base_direction = baseline_card.get("direction")
        base_status = baseline_card.get("status")
        key = f"c{cycle}|{asset}|{as_of}|{bars_count}"
        for item in levers:
            candidate_card = build_experimental_card(window, item["config"])
            if (
                candidate_card.get("direction") != base_direction
                or candidate_card.get("status") != base_status
            ):
                changes[str(item["configHash"])].append(key)
    return {
        "cycle": cycle,
        "asset": asset,
        "windowsEvaluated": len(windows),
        "decisionWindows": changes,
        "holdoutBarsLoaded": 0,
    }


def _task_payloads(
    context: Mapping[str, Any],
    levers: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    prepared = [
        {
            "configHash": str(item["configHash"]),
            "config": deepcopy(item["config"]),
        }
        for item in levers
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


def build_lever_design_diagnostic(
    *,
    cycles: Sequence[int] = (1, 2, 3),
    workers: int = 1,
    jaccard_threshold: float = HIGH_OVERLAP_JACCARD_THRESHOLD,
    validation_path: Path | None = None,
    sensitivity_path: Path | None = None,
) -> dict[str, Any]:
    """Construye el artefacto JSON determinista de diseño sin escribir en disco."""
    validation = load_validation_reference(validation_path)
    sensitivity = load_sensitivity_reference(sensitivity_path)
    protocol = verify_protocol_seal()
    selected_cycles = sorted({int(cycle) for cycle in cycles})
    for cycle in selected_cycles:
        if cycle not in validation["cycleWindows"]:
            raise RuntimeError(
                f"El ciclo {cycle} no existe en el artefacto de validación."
            )
    contexts = [load_cycle_development(cycle) for cycle in selected_cycles]
    levers = validation["levers"]

    tasks: list[dict[str, Any]] = []
    for context in contexts:
        tasks.extend(_task_payloads(context, levers))
    if int(workers) > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(max_workers=int(workers)) as executor:
            asset_results = list(executor.map(evaluate_asset_decision_windows, tasks))
    else:
        asset_results = [evaluate_asset_decision_windows(task) for task in tasks]

    hashes = [str(item["configHash"]) for item in levers]
    decision_by_lever_cycle: dict[str, dict[int, list[str]]] = {
        digest: {cycle: [] for cycle in selected_cycles} for digest in hashes
    }
    windows_by_cycle: dict[int, dict[str, int]] = {
        cycle: {} for cycle in selected_cycles
    }
    for task, result in zip(tasks, asset_results, strict=True):
        cycle = int(task["cycle"])
        asset = str(task["asset"])
        if int(result.get("holdoutBarsLoaded") or 0) != 0:
            raise RuntimeError("La evaluación de diseño cargó barras de hold-out.")
        windows_by_cycle[int(cycle)][asset] = int(result.get("windowsEvaluated") or 0)
        for digest, keys in (result.get("decisionWindows") or {}).items():
            decision_by_lever_cycle[str(digest)][int(cycle)].extend(
                str(key) for key in keys
            )

    cycle_payloads: list[dict[str, Any]] = []
    for context in contexts:
        cycle = int(context["cycle"])
        windows_by_asset = windows_by_cycle.get(cycle, {})
        total_windows = sum(windows_by_asset.values())
        expected_windows = int(validation["cycleWindows"].get(cycle) or 0)
        if total_windows != expected_windows:
            raise RuntimeError(
                f"El ciclo {cycle} recompila {total_windows} ventanas y la validación "
                f"declara {expected_windows}."
            )
        if total_windows != EXPECTED_WINDOWS_PER_CYCLE:
            raise RuntimeError(
                f"El ciclo {cycle} no reproduce las {EXPECTED_WINDOWS_PER_CYCLE} "
                f"ventanas de desarrollo esperadas: {total_windows}."
            )
        cycle_payloads.append(
            {
                "cycle": cycle,
                "cutoff": context["cutoff"],
                "assets": list(context["assets"]),
                "development": deepcopy(context["development"]),
                "preregistration": deepcopy(context["preregistration"]),
                "manifestSha256": context["manifestSha256"],
                "manifestHashes": deepcopy(context["manifestHashes"]),
                "rowsInFile": deepcopy(context["rowsInFile"]),
                "barsLoaded": deepcopy(context["barsLoaded"]),
                "rowsAfterDevelopmentCutoff": deepcopy(
                    context["rowsAfterDevelopmentCutoff"]
                ),
                "holdoutBarsLoaded": 0,
                "windowsEvaluated": total_windows,
                "windowsByAsset": dict(sorted(windows_by_asset.items())),
            }
        )

    total_windows_all = sum(
        int(item["windowsEvaluated"]) for item in cycle_payloads
    )
    design_levers: list[dict[str, Any]] = []
    selection_inputs: list[dict[str, Any]] = []
    axis_counts: dict[str, int] = {}
    for lever in levers:
        digest = str(lever["configHash"])
        per_cycle: list[dict[str, Any]] = []
        all_windows: list[str] = []
        for cycle_payload in cycle_payloads:
            cycle = int(cycle_payload["cycle"])
            keys = sorted(decision_by_lever_cycle[digest][cycle])
            if len(keys) != len(set(keys)):
                raise RuntimeError(
                    f"Ventanas duplicadas en la firma de {digest} en el ciclo {cycle}."
                )
            expected_reference = lever["referencePerCycleDecisionChanged"].get(cycle)
            if expected_reference is not None and len(keys) != expected_reference:
                raise RuntimeError(
                    f"La firma de cambio de decisión de {digest} en el ciclo {cycle} "
                    f"no reproduce la validación: {len(keys)} != {expected_reference}."
                )
            all_windows.extend(keys)
            total = int(cycle_payload["windowsEvaluated"])
            per_cycle.append(
                {
                    "cycle": cycle,
                    "cutoff": cycle_payload["cutoff"],
                    "windowsEvaluated": total,
                    "decisionChangeWindows": len(keys),
                    "decisionChangeFraction": _fraction(len(keys), total),
                    "signatureHash": signature_hash(keys),
                }
            )
        all_windows = sorted(all_windows)
        if len(all_windows) != len(set(all_windows)):
            raise RuntimeError(
                f"Ventanas duplicadas en la firma global de {digest}."
            )
        decision_count = len(all_windows)
        if decision_count != lever["referenceDecisionChanged"]:
            raise RuntimeError(
                f"La firma global de {digest} no reproduce la validación: "
                f"{decision_count} != {lever['referenceDecisionChanged']}."
            )
        if total_windows_all != lever["referenceWindowsEvaluated"]:
            raise RuntimeError(
                f"Las ventanas evaluadas de {digest} no coinciden con la validación: "
                f"{total_windows_all} != {lever['referenceWindowsEvaluated']}."
            )
        development = {
            "windowsEvaluated": total_windows_all,
            "decisionChangeWindows": decision_count,
            "decisionChangeFraction": _fraction(decision_count, total_windows_all),
            "signatureHash": signature_hash(all_windows),
            "perCycle": per_cycle,
        }
        axis = str((lever["declaredEffect"] or {}).get("axis") or "unknown")
        axis_counts[axis] = int(axis_counts.get(axis) or 0) + 1
        design_levers.append(
            {
                "configHash": digest,
                "parameterKey": lever["parameterKey"],
                "parameterKeys": list(lever["parameterKeys"]),
                "axes": list(lever["axes"]),
                "specIds": list(lever["specIds"]),
                "origins": list(lever["origins"]),
                "config": deepcopy(lever["config"]),
                "declaredEffect": deepcopy(lever["declaredEffect"]),
                "structuralGroup": lever["structuralGroup"],
                "v2LeverClassifications": dict(lever["v2LeverClassifications"]),
                "v2EffectiveInAllCycles": bool(lever["v2EffectiveInAllCycles"]),
                "v2EffectiveInSomeCycle": bool(lever["v2EffectiveInSomeCycle"]),
                "validationVerdict": str(lever["validationVerdict"]),
                "development": development,
                "evidenceDimensions": {
                    "v2GateClassificationByCycle": dict(
                        lever["v2LeverClassifications"]
                    ),
                    "validationVerdict": str(lever["validationVerdict"]),
                    "developmentDecisionChange": {
                        "windows": decision_count,
                        "fraction": development["decisionChangeFraction"],
                        "signatureHash": development["signatureHash"],
                    },
                    "note": EVIDENCE_DIMENSIONS_NOTE,
                },
            }
        )
        selection_inputs.append(
            {
                "configHash": digest,
                "parameterKey": lever["parameterKey"],
                "structuralGroup": lever["structuralGroup"],
                "v2EffectiveInAllCycles": bool(lever["v2EffectiveInAllCycles"]),
                "decisionWindows": frozenset(all_windows),
            }
        )

    selection = select_levers(
        selection_inputs, jaccard_threshold=float(jaccard_threshold)
    )
    representative_set = set(selection["representatives"])
    class_by_representative = {
        str(item["representative"]): str(item["classId"])
        for item in selection["equivalenceClasses"]
    }
    groups_map: dict[str, dict[str, Any]] = {}
    for lever in design_levers:
        group_key = str(lever["structuralGroup"])
        group = groups_map.setdefault(
            group_key,
            {
                "groupId": group_key,
                "structuralGroup": group_key,
                "axis": (lever["declaredEffect"] or {}).get("axis"),
                "parameterKey": lever["parameterKey"],
                "configHashes": [],
                "representativeConfigHashes": [],
                "equivalenceClassIds": [],
            },
        )
        group["configHashes"].append(str(lever["configHash"]))
    for group_key in sorted(groups_map):
        group = groups_map[group_key]
        group["configHashes"] = sorted(group["configHashes"])
        group["count"] = len(group["configHashes"])
        group["representativeConfigHashes"] = sorted(
            digest
            for digest in group["configHashes"]
            if digest in representative_set
        )
        group["equivalenceClassIds"] = sorted(
            {
                class_by_representative[digest]
                for digest in group["representativeConfigHashes"]
            }
        )
    groups = [groups_map[key] for key in sorted(groups_map)]

    lever_by_hash = {str(lever["configHash"]): lever for lever in design_levers}
    detail_by_hash = {
        str(item["configHash"]): item for item in selection["representativeDetails"]
    }
    representatives = [str(digest) for digest in selection["representatives"]]
    family_size = len(representatives)
    hypotheses: list[dict[str, Any]] = []
    for index, digest in enumerate(representatives, start=1):
        detail = detail_by_hash[digest]
        hypotheses.append(
            build_hypothesis_draft(
                f"{HYPOTHESIS_ID_PREFIX}-{index:02d}",
                lever_by_hash[digest],
                declared_family_size=family_size,
                contrast_unit_id=str(detail["contrastUnitId"]),
                is_primary_for_unit=bool(detail["isPrimaryForUnit"]),
            )
        )

    per_lever_windows = [int(lever["development"]["windowsEvaluated"]) for lever in design_levers]
    all_windows_consistent = len(set(per_lever_windows)) == 1
    if not all_windows_consistent:
        raise RuntimeError("Las palancas no comparten el mismo número de ventanas.")

    summary = {
        "leversEvaluated": len(design_levers),
        "cyclesEvaluated": selected_cycles,
        "windowsEvaluated": total_windows_all,
        "windowEvaluations": len(design_levers) * total_windows_all,
        "leversByAxis": dict(sorted(axis_counts.items())),
        "structuralGroups": len(groups),
        "leversByStructuralGroup": {
            str(group["groupId"]): int(group["count"]) for group in groups
        },
        "pairsCompared": len(selection["pairComparisons"]),
        "pairsByClassification": dict(selection["pairsByClassification"]),
        "redundantPairs": len(selection["redundantPairs"]),
        "redundantPairsAmongRepresentatives": len(
            selection["redundantPairsAmongRepresentatives"]
        ),
        "equivalenceClasses": len(selection["equivalenceClasses"]),
        "representativesSelected": len(representatives),
        "excludedAsEquivalent": len(selection["excludedEquivalentHashes"]),
        "contrastUnits": len(selection["contrastUnits"]),
        "independentRepresentatives": len(selection["independentRepresentatives"]),
        "hypothesesDrafted": len(hypotheses),
        "hypothesisStatus": "draft",
        "sealedHypotheses": sum(1 for item in hypotheses if bool(item.get("sealed"))),
        "validationReferenceMatches": True,
        "sensitivityReferenceMatches": True,
        "decisionSignaturesReproduceValidation": True,
        "holdoutNotOpened": True,
        "v2GateAndEffectSeparated": True,
    }

    payload: dict[str, Any] = {
        "designVersion": LEVER_DESIGN_VERSION,
        "generatedBy": "tools/adr059_2_demo_empirical/lever_design.py",
        "sourceCommit": _git_head(),
        "sourceFiles": _source_files_digest(),
        "protocol": protocol,
        "reference": {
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
        "overlapThresholds": {
            "jaccardHighOverlap": float(jaccard_threshold),
        },
        "comparisonPolicy": selection["comparisonPolicy"],
        "isolation": isolation_flags(),
        "cycles": cycle_payloads,
        "levers": design_levers,
        "groups": groups,
        "selection": {
            "equivalenceClasses": selection["equivalenceClasses"],
            "representatives": representatives,
            "representativeDetails": selection["representativeDetails"],
            "excludedEquivalentHashes": selection["excludedEquivalentHashes"],
            "contrastUnits": selection["contrastUnits"],
            "independentRepresentatives": selection["independentRepresentatives"],
            "redundantPairsAmongRepresentatives": selection[
                "redundantPairsAmongRepresentatives"
            ],
        },
        "redundantPairs": selection["redundantPairs"],
        "pairComparisons": selection["pairComparisons"],
        "hypotheses": hypotheses,
        "summary": summary,
        "artifactHash": "",
    }
    payload["artifactHash"] = payload_sha256(
        {key: value for key, value in payload.items() if key != "artifactHash"}
    )
    return payload


def write_lever_design_diagnostic(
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
        description="Diseño experimental v1 de palancas del compilador ADR-059.2"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Ruta del JSON de diseño experimental.",
    )
    parser.add_argument(
        "--cycles",
        type=int,
        nargs="+",
        default=[1, 2, 3],
        help="Ciclos a evaluar (por defecto 1 2 3).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Procesos worker para el barrido (el resultado es determinista).",
    )
    parser.add_argument(
        "--jaccard-threshold",
        type=float,
        default=HIGH_OVERLAP_JACCARD_THRESHOLD,
        help="Umbral de Jaccard para marcar alta superposición como redundante.",
    )
    args = parser.parse_args(argv)
    payload = build_lever_design_diagnostic(
        cycles=tuple(args.cycles),
        workers=max(1, int(args.workers)),
        jaccard_threshold=float(args.jaccard_threshold),
    )
    target = write_lever_design_diagnostic(payload, args.output)
    print(f"Diseño experimental escrito en {target}")
    print(f"Artifact hash: {payload['artifactHash']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

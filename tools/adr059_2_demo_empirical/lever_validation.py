"""Validación independiente de las palancas efectivas ADR-059.2 (solo lectura).

Recompila en memoria las 44 palancas efectivas del artefacto v2 congelado sobre
las ventanas de desarrollo de los tres ciclos y contrasta cada una contra su
efecto declarado derivado del eje del parámetro: línea base de la misma ventana,
trazabilidad de configuración y control de efectos colaterales. Reproduce además
los controles negativos y comprueba que las clasificaciones v2 siguen siendo
comparables.

No consulta la red, no abre el hold-out, no escribe en la base de datos ni en el
ledger vivo, no modifica el compilador ni el perfil operativo y no demuestra
mejora empírica (``improvementDemonstrated=false``, ``activationAllowed=false``).

Uso:
    .\\.venv\\Scripts\\python.exe -m tools.adr059_2_demo_empirical.lever_validation --workers 8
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

from bolsa_analytics.analysis.compiler_sensitivity_v1 import (  # noqa: E402
    DIAGNOSTIC_CRITERIA,
    MIN_DECISION_CHANGE_FRACTION,
    MIN_INDICATOR_CHANGE_FRACTION,
    SENSITIVITY_CLASSES,
    assert_baseline_equivalence,
    enumerate_registered_configs,
    payload_sha256,
)
from bolsa_analytics.analysis.experimental_v1 import (  # noqa: E402
    BASELINE_CONFIG,
    PARAMETER_REGISTRY_VERSION,
    build_experimental_card,
    experiment_config_hash,
)
from bolsa_analytics.analysis.lever_validation_v1 import (  # noqa: E402
    LEVER_VALIDATION_VERSION,
    VERDICT_COLLATERAL,
    VERDICT_IDENTICAL,
    VERDICT_NONE,
    VERDICT_TARGET,
    VERDICT_TRACEABILITY,
    declared_effect_for_config,
    validate_lever_cards,
)
from tools.adr059_2_demo_empirical.compiler_sensitivity import (  # noqa: E402
    development_windows,
    load_cycle_development,
    verify_protocol_seal,
)
from tools.adr059_2_demo_empirical.sealing import sha256_file  # noqa: E402

DEFAULT_OUTPUT = (
    REPO_ROOT
    / "docs/engineering/evidence/adr059-2-lever-validation-v1-2026-12-28"
    / "lever-validation.json"
)
REFERENCE_ARTIFACT = (
    REPO_ROOT
    / "docs/engineering/evidence/adr059-2-compiler-sensitivity-v2-2026-12-28"
    / "compiler-sensitivity.json"
)
EXPECTED_REFERENCE_HASH = (
    "5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8"
)

LEVER_VERDICTS = (
    "validada",
    "efecto_no_observado",
    "efecto_colateral",
    "traceability_error",
)

_METRIC_KEYS = (
    "decisionChanged",
    "directionChanged",
    "statusChanged",
    "indicatorChanged",
    "percentChanged",
    "votesChanged",
    "identityChanged",
)
_TARGET_EVIDENCE_KEYS = (
    "thresholdsDecision",
    "familyWeightMediasPct",
    "familyWeightIndicatorsPct",
    "indicatorVotesTarget",
    "packIndicators",
)
_VERDICT_KEYS = (
    VERDICT_TARGET,
    VERDICT_NONE,
    VERDICT_COLLATERAL,
    VERDICT_TRACEABILITY,
    VERDICT_IDENTICAL,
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
        / "packages/py/analytics/src/bolsa_analytics/analysis/lever_validation_v1.py",
        REPO_ROOT / "tools/adr059_2_demo_empirical/lever_validation.py",
    ]
    return {
        str(path.relative_to(REPO_ROOT)).replace("\\", "/"): sha256_file(path)
        for path in paths
    }


def _reference_cycle_snapshot(entry: Mapping[str, Any]) -> dict[str, Any]:
    aggregate = dict(entry.get("aggregate") or {})
    return {
        "leverClassification": entry.get("leverClassification"),
        "classification": aggregate.get("classification"),
        "classificationCounts": {
            name: int((aggregate.get("classificationCounts") or {}).get(name) or 0)
            for name in SENSITIVITY_CLASSES
        },
        "traceabilityErrors": int(aggregate.get("traceabilityErrors") or 0),
        "decisionChanged": int(aggregate.get("decisionChanged") or 0),
        "directionChanged": int(aggregate.get("directionChanged") or 0),
        "statusChanged": int(aggregate.get("statusChanged") or 0),
        "indicatorChanged": int(aggregate.get("indicatorChanged") or 0),
        "percentChanged": int(aggregate.get("percentChanged") or 0),
        "votesChanged": int(aggregate.get("votesChanged") or 0),
        "identityChanged": int(aggregate.get("identityChanged") or 0),
        "cardsChanged": int(aggregate.get("cardsChanged") or 0),
    }


def load_reference_levers(reference_path: Path | None = None) -> dict[str, Any]:
    """Carga las 44 palancas efectivas y los 8 controles no efectivos de v2."""
    path = REFERENCE_ARTIFACT if reference_path is None else Path(reference_path)
    payload = _read_json(path)
    stored_hash = str(payload.get("artifactHash") or "")
    without_hash = {key: value for key, value in payload.items() if key != "artifactHash"}
    recomputed_hash = payload_sha256(without_hash)
    if stored_hash != recomputed_hash:
        raise RuntimeError(
            "El artefacto de sensibilidad v2 no reproduce su artifactHash: "
            f"declarado={stored_hash} recalculado={recomputed_hash}."
        )
    if stored_hash != EXPECTED_REFERENCE_HASH:
        raise RuntimeError(
            "El artefacto de referencia no es el v2 congelado esperado: "
            f"{stored_hash} != {EXPECTED_REFERENCE_HASH}."
        )
    if str(payload.get("sensitivityVersion")) != "compiler_sensitivity_v2":
        raise RuntimeError(
            f"Versión de sensibilidad inesperada: {payload.get('sensitivityVersion')!r}."
        )
    registry = payload.get("registry") or {}
    reference_registry_version = str(registry.get("parameterRegistryVersion") or "")
    if reference_registry_version != PARAMETER_REGISTRY_VERSION:
        raise RuntimeError(
            "La versión del registro en el artefacto v2 no coincide con el runtime: "
            f"{reference_registry_version} != {PARAMETER_REGISTRY_VERSION}."
        )

    runtime_registered = {
        str(item["configHash"]): item for item in enumerate_registered_configs()
    }
    reference_registered = {
        str(item["configHash"]): item for item in (registry.get("configurations") or [])
    }
    if set(runtime_registered) != set(reference_registered):
        raise RuntimeError(
            "Las configuraciones del registro runtime no coinciden con el artefacto v2."
        )
    for digest, item in reference_registered.items():
        runtime_item = runtime_registered[digest]
        if runtime_item.get("config") != item.get("config"):
            raise RuntimeError(
                f"La configuración {digest} difiere entre el registro runtime y el artefacto v2."
            )

    entries_by_key: dict[tuple[int, str], Mapping[str, Any]] = {}
    effective_in_cycle: dict[int, set[str]] = {}
    for cycle_payload in payload.get("cycles") or []:
        cycle = int(cycle_payload["cycle"])
        effective_in_cycle[cycle] = set()
        for entry in cycle_payload.get("configurations") or []:
            digest = str(entry["configHash"])
            entries_by_key[(cycle, digest)] = entry
            if str(entry.get("leverClassification")) == "effective_lever":
                effective_in_cycle[cycle].add(digest)

    declared_effective = {
        str(digest) for digest in (payload.get("summary") or {}).get("effectiveLeverConfigHashes") or []
    }
    observed_effective = set().union(*effective_in_cycle.values()) if effective_in_cycle else set()
    if declared_effective != observed_effective:
        raise RuntimeError(
            "El resumen del artefacto v2 no coincide con las palancas efectivas por ciclo."
        )

    cycles = sorted({int(item["cycle"]) for item in payload.get("cycles") or []})
    levers: list[dict[str, Any]] = []
    negative_controls: list[dict[str, Any]] = []
    for digest, item in sorted(
        reference_registered.items(),
        key=lambda pair: (str(pair[1].get("parameterKey")), pair[0]),
    ):
        v2_by_cycle: dict[str, dict[str, Any]] = {}
        for cycle in cycles:
            entry = entries_by_key.get((cycle, digest))
            if entry is None:
                raise RuntimeError(
                    f"Falta la entrada v2 de {digest} en el ciclo {cycle}."
                )
            v2_by_cycle[str(cycle)] = _reference_cycle_snapshot(entry)
        record = {
            "configHash": digest,
            "config": deepcopy(item.get("config")),
            "isBaseline": bool(item.get("isBaseline")),
            "valid": bool(item.get("valid", True)),
            "parameterKey": item.get("parameterKey"),
            "parameterKeys": list(item.get("parameterKeys") or []),
            "axes": list(item.get("axes") or []),
            "specIds": list(item.get("specIds") or []),
            "origins": list(item.get("origins") or []),
            "v2ByCycle": v2_by_cycle,
        }
        if digest in declared_effective:
            levers.append(record)
        else:
            negative_controls.append(record)

    return {
        "path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "artifactHash": stored_hash,
        "sensitivityVersion": str(payload.get("sensitivityVersion")),
        "parameterRegistryVersion": reference_registry_version,
        "baselineConfig": deepcopy(payload.get("baselineConfig")),
        "baselineConfigHash": str(payload.get("baselineConfigHash")),
        "gateThresholds": deepcopy(payload.get("gateThresholds")),
        "criteria": deepcopy(payload.get("criteria") or []),
        "cycles": cycles,
        "effectiveLeverConfigHashes": sorted(declared_effective),
        "levers": levers,
        "negativeControls": negative_controls,
    }


def _new_state() -> dict[str, Any]:
    return {
        "windowsEvaluated": 0,
        "cardsChanged": 0,
        "classificationCounts": {name: 0 for name in SENSITIVITY_CLASSES},
        "traceabilityErrors": 0,
        "decisionChanged": 0,
        "directionChanged": 0,
        "statusChanged": 0,
        "indicatorChanged": 0,
        "percentChanged": 0,
        "votesChanged": 0,
        "identityChanged": 0,
        "targetEffectWindows": 0,
        "collateralWindows": 0,
        "collateralFieldCounts": {},
        "verdictCounts": {name: 0 for name in _VERDICT_KEYS},
        "targetEvidenceCounts": {name: 0 for name in _TARGET_EVIDENCE_KEYS},
        "examples": {},
    }


def _example_from_result(
    *,
    asset: str,
    as_of_bar_date: str,
    bars_count: int,
    config_hash: str,
    result: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "asset": asset,
        "asOfBarDate": as_of_bar_date,
        "barsCount": bars_count,
        "configHash": config_hash,
        "axis": result.get("axis"),
        "verdict": result.get("verdict"),
        "classification": result.get("classification"),
        "targetEffectObserved": bool(result.get("targetEffectObserved")),
        "collateralFields": list(result.get("collateralFields") or []),
        "targetEvidence": dict(result.get("targetEvidence") or {}),
        "changedFields": list(result.get("changedFields") or []),
        "traceabilityErrors": list(result.get("traceabilityErrors") or []),
        "baselineDirection": result.get("baselineDirection"),
        "candidateDirection": result.get("candidateDirection"),
        "baselineStatus": result.get("baselineStatus"),
        "candidateStatus": result.get("candidateStatus"),
        "baselineMediasMovilesPct": result.get("baselineMediasMovilesPct"),
        "candidateMediasMovilesPct": result.get("candidateMediasMovilesPct"),
        "baselineIndicadoresTecnicosPct": result.get("baselineIndicadoresTecnicosPct"),
        "candidateIndicadoresTecnicosPct": result.get("candidateIndicadoresTecnicosPct"),
    }


def evaluate_asset_configs(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Evalúa un activo para todas las configuraciones (función de worker)."""
    asset = str(payload["asset"])
    bars = list(payload["bars"])
    start_date = str(payload["startDate"])
    end_date = str(payload["endDate"])
    baseline_hash = str(payload["baselineConfigHash"])
    configs = list(payload["configs"])
    states: dict[str, dict[str, Any]] = {
        str(item["configHash"]): _new_state() for item in configs
    }
    windows = development_windows(bars, start_date=start_date, end_date=end_date)
    equivalence_checked = 0
    equivalence_ok = True
    last_index = len(windows) - 1
    for index, (bars_count, as_of, window) in enumerate(windows):
        baseline_card = build_experimental_card(window, BASELINE_CONFIG)
        if index in (0, last_index):
            equivalence_checked += 1
            try:
                equivalence_ok = bool(
                    assert_baseline_equivalence(window, BASELINE_CONFIG)
                ) and equivalence_ok
            except (AssertionError, ValueError):
                equivalence_ok = False
        for item in configs:
            config_hash = str(item["configHash"])
            normalized = item["config"]
            if config_hash == baseline_hash:
                candidate_card = baseline_card
            else:
                candidate_card = build_experimental_card(window, normalized)
            result = validate_lever_cards(baseline_card, candidate_card, normalized)
            state = states[config_hash]
            state["windowsEvaluated"] += 1
            classification = str(result.get("classification"))
            state["classificationCounts"][classification] = (
                int(state["classificationCounts"].get(classification) or 0) + 1
            )
            if classification != "identical":
                state["cardsChanged"] += 1
            if result.get("traceabilityErrors"):
                state["traceabilityErrors"] += 1
            for metric in _METRIC_KEYS:
                state[metric] += int(bool(result.get(metric)))
            if result.get("targetEffectObserved"):
                state["targetEffectWindows"] += 1
            collateral_fields = list(result.get("collateralFields") or [])
            if collateral_fields:
                state["collateralWindows"] += 1
                field_counts = state["collateralFieldCounts"]
                for field in collateral_fields:
                    field_counts[field] = int(field_counts.get(field) or 0) + 1
            verdict = str(result.get("verdict"))
            state["verdictCounts"][verdict] = int(state["verdictCounts"].get(verdict) or 0) + 1
            evidence = result.get("targetEvidence") or {}
            for key in _TARGET_EVIDENCE_KEYS:
                state["targetEvidenceCounts"][key] += int(bool(evidence.get(key)))
            if verdict not in state["examples"]:
                state["examples"][verdict] = _example_from_result(
                    asset=asset,
                    as_of_bar_date=as_of,
                    bars_count=bars_count,
                    config_hash=config_hash,
                    result=result,
                )
    return {
        "asset": asset,
        "windowsEvaluated": len(windows),
        "baselineEquivalenceChecked": equivalence_checked,
        "baselineEquivalenceOk": equivalence_ok,
        "states": states,
    }


def _merge_asset_states(
    asset_results: Sequence[Mapping[str, Any]],
    config_hashes: Sequence[str],
) -> dict[str, dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {digest: _new_state() for digest in config_hashes}
    ordered_assets = sorted(asset_results, key=lambda item: str(item["asset"]))
    for asset_result in ordered_assets:
        states = asset_result.get("states") or {}
        for digest in config_hashes:
            source = states.get(digest)
            if not isinstance(source, Mapping):
                continue
            target = merged[digest]
            target["windowsEvaluated"] += int(source.get("windowsEvaluated") or 0)
            target["cardsChanged"] += int(source.get("cardsChanged") or 0)
            target["traceabilityErrors"] += int(source.get("traceabilityErrors") or 0)
            for name in SENSITIVITY_CLASSES:
                target["classificationCounts"][name] += int(
                    (source.get("classificationCounts") or {}).get(name) or 0
                )
            for metric in _METRIC_KEYS:
                target[metric] += int(source.get(metric) or 0)
            target["targetEffectWindows"] += int(source.get("targetEffectWindows") or 0)
            target["collateralWindows"] += int(source.get("collateralWindows") or 0)
            for field, count in (source.get("collateralFieldCounts") or {}).items():
                target["collateralFieldCounts"][str(field)] = (
                    int(target["collateralFieldCounts"].get(str(field)) or 0) + int(count)
                )
            for name in _VERDICT_KEYS:
                target["verdictCounts"][name] += int(
                    (source.get("verdictCounts") or {}).get(name) or 0
                )
            for name in _TARGET_EVIDENCE_KEYS:
                target["targetEvidenceCounts"][name] += int(
                    (source.get("targetEvidenceCounts") or {}).get(name) or 0
                )
            source_examples = source.get("examples") or {}
            for name in _VERDICT_KEYS:
                if name not in target["examples"] and name in source_examples:
                    target["examples"][name] = deepcopy(source_examples[name])
    return merged


def _fraction(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(float(count) / float(total), 6)


def _example_list(examples: Mapping[str, Any]) -> list[dict[str, Any]]:
    priority = [
        VERDICT_TARGET,
        VERDICT_COLLATERAL,
        VERDICT_TRACEABILITY,
        VERDICT_NONE,
        VERDICT_IDENTICAL,
    ]
    ordered: list[dict[str, Any]] = []
    for name in priority:
        if name in examples:
            ordered.append(deepcopy(examples[name]))
    for name in sorted(examples):
        if name not in priority:
            ordered.append(deepcopy(examples[name]))
    return ordered[:5]


def _state_summary(state: Mapping[str, Any]) -> dict[str, Any]:
    total = int(state.get("windowsEvaluated") or 0)
    counts = {
        name: int((state.get("classificationCounts") or {}).get(name) or 0)
        for name in SENSITIVITY_CLASSES
    }
    metrics = {key: int(state.get(key) or 0) for key in _METRIC_KEYS}
    target_windows = int(state.get("targetEffectWindows") or 0)
    collateral_windows = int(state.get("collateralWindows") or 0)
    return {
        "windowsEvaluated": total,
        "cardsChanged": int(state.get("cardsChanged") or 0),
        "traceabilityErrors": int(state.get("traceabilityErrors") or 0),
        **metrics,
        "targetEffectWindows": target_windows,
        "collateralWindows": collateral_windows,
        "classificationCounts": counts,
        "windowVerdicts": {
            name: int((state.get("verdictCounts") or {}).get(name) or 0)
            for name in _VERDICT_KEYS
        },
        "targetEvidenceCounts": {
            name: int((state.get("targetEvidenceCounts") or {}).get(name) or 0)
            for name in _TARGET_EVIDENCE_KEYS
        },
        "collateralFieldCounts": {
            str(field): int(count)
            for field, count in sorted((state.get("collateralFieldCounts") or {}).items())
        },
        "fractions": {
            "cardsChanged": _fraction(int(state.get("cardsChanged") or 0), total),
            "traceabilityErrors": _fraction(int(state.get("traceabilityErrors") or 0), total),
            "decisionChanged": _fraction(int(state.get("decisionChanged") or 0), total),
            "directionChanged": _fraction(int(state.get("directionChanged") or 0), total),
            "statusChanged": _fraction(int(state.get("statusChanged") or 0), total),
            "indicatorChanged": _fraction(int(state.get("indicatorChanged") or 0), total),
            "percentChanged": _fraction(int(state.get("percentChanged") or 0), total),
            "votesChanged": _fraction(int(state.get("votesChanged") or 0), total),
            "identityChanged": _fraction(int(state.get("identityChanged") or 0), total),
            "targetEffectWindows": _fraction(target_windows, total),
            "collateralWindows": _fraction(collateral_windows, total),
        },
        "examples": _example_list(state.get("examples") or {}),
    }


def _lever_verdict(summary: Mapping[str, Any]) -> str:
    if int(summary.get("traceabilityErrors") or 0) > 0:
        return "traceability_error"
    if int(summary.get("collateralWindows") or 0) > 0:
        return "efecto_colateral"
    if int(summary.get("targetEffectWindows") or 0) > 0:
        return "validada"
    return "efecto_no_observado"


def _state_matches_v2(
    state: Mapping[str, Any],
    reference_snapshot: Mapping[str, Any],
) -> bool:
    if int(state.get("windowsEvaluated") or 0) != sum(
        int(value) for value in (reference_snapshot.get("classificationCounts") or {}).values()
    ):
        return False
    counts = state.get("classificationCounts") or {}
    for name in SENSITIVITY_CLASSES:
        if int(counts.get(name) or 0) != int(
            (reference_snapshot.get("classificationCounts") or {}).get(name) or 0
        ):
            return False
    for key in (
        *_METRIC_KEYS,
        "traceabilityErrors",
        "cardsChanged",
    ):
        if int(state.get(key) or 0) != int(reference_snapshot.get(key) or 0):
            return False
    return True


def _task_payloads(
    context: Mapping[str, Any],
    configs: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    baseline_hash = experiment_config_hash(BASELINE_CONFIG)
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
                "baselineConfigHash": baseline_hash,
                "configs": prepared,
            }
        )
    return tasks


def _cycle_payload(
    context: Mapping[str, Any],
    reference: Mapping[str, Any],
    asset_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    levers = list(reference["levers"])
    negative_controls = list(reference["negativeControls"])
    config_hashes = [
        str(item["configHash"]) for item in [*levers, *negative_controls]
    ]
    merged = _merge_asset_states(asset_results, config_hashes)
    windows_by_asset = {
        str(asset_result["asset"]): int(asset_result.get("windowsEvaluated") or 0)
        for asset_result in sorted(asset_results, key=lambda item: str(item["asset"]))
    }
    total_windows = sum(windows_by_asset.values())
    cycle = int(context["cycle"])
    baseline_hash = str(reference["baselineConfigHash"])

    lever_entries: list[dict[str, Any]] = []
    for lever in levers:
        digest = str(lever["configHash"])
        state = merged[digest]
        summary = _state_summary(state)
        reference_snapshot = dict((lever.get("v2ByCycle") or {}).get(str(cycle)) or {})
        matches = _state_matches_v2(state, reference_snapshot)
        if not matches:
            raise RuntimeError(
                f"La recompilación de {digest} en el ciclo {cycle} no reproduce v2."
            )
        lever_entries.append(
            {
                "configHash": digest,
                "parameterKey": lever.get("parameterKey"),
                "parameterKeys": list(lever.get("parameterKeys") or []),
                "axes": list(lever.get("axes") or []),
                "specIds": list(lever.get("specIds") or []),
                "config": deepcopy(lever.get("config")),
                "declaredEffect": declared_effect_for_config(dict(lever["config"])),
                "summary": summary,
                "verdict": _lever_verdict(summary),
                "v2ReproductionMatches": matches,
                "v2LeverClassification": reference_snapshot.get("leverClassification"),
                "v2Classification": reference_snapshot.get("classification"),
            }
        )

    control_entries: list[dict[str, Any]] = []
    for control in negative_controls:
        digest = str(control["configHash"])
        state = merged[digest]
        summary = _state_summary(state)
        reference_snapshot = dict((control.get("v2ByCycle") or {}).get(str(cycle)) or {})
        matches = _state_matches_v2(state, reference_snapshot)
        if not matches:
            raise RuntimeError(
                f"El control negativo {digest} en el ciclo {cycle} no reproduce v2."
            )
        decision_fraction = float((summary.get("fractions") or {}).get("decisionChanged") or 0.0)
        remains_non_effective = (
            decision_fraction < float(MIN_DECISION_CHANGE_FRACTION)
            and int((summary.get("classificationCounts") or {}).get("traceability_error") or 0)
            == 0
        )
        is_baseline = bool(control.get("isBaseline"))
        baseline_identical = (
            not is_baseline
            or (
                int((summary.get("classificationCounts") or {}).get("identical") or 0)
                == total_windows
                and int(summary.get("cardsChanged") or 0) == 0
                and int(summary.get("traceabilityErrors") or 0) == 0
            )
        )
        control_entries.append(
            {
                "configHash": digest,
                "parameterKey": control.get("parameterKey"),
                "parameterKeys": list(control.get("parameterKeys") or []),
                "axes": list(control.get("axes") or []),
                "specIds": list(control.get("specIds") or []),
                "config": deepcopy(control.get("config")),
                "isBaseline": is_baseline,
                "summary": summary,
                "v2ReproductionMatches": matches,
                "v2LeverClassification": reference_snapshot.get("leverClassification"),
                "v2Classification": reference_snapshot.get("classification"),
                "remainsNonEffective": remains_non_effective and baseline_identical,
            }
        )

    baseline_control = next(
        (item for item in control_entries if item["configHash"] == baseline_hash),
        None,
    )
    equivalence_ok = all(
        bool(asset_result.get("baselineEquivalenceOk"))
        for asset_result in asset_results
    )
    baseline_self = {
        "configHash": baseline_hash,
        "windowsEvaluated": total_windows,
        "identical": int(
            ((baseline_control or {}).get("summary") or {})
            .get("classificationCounts", {})
            .get("identical", 0)
        ),
        "traceabilityErrors": int(
            ((baseline_control or {}).get("summary") or {}).get("traceabilityErrors", 0)
        ),
        "cardsChanged": int(
            ((baseline_control or {}).get("summary") or {}).get("cardsChanged", 0)
        ),
        "equivalenceCheckedWindows": sum(
            int(item.get("baselineEquivalenceChecked") or 0) for item in asset_results
        ),
        "equivalenceOk": equivalence_ok,
    }

    return {
        "cycle": cycle,
        "cutoff": context["cutoff"],
        "assets": list(context["assets"]),
        "development": deepcopy(context["development"]),
        "preregistration": deepcopy(context["preregistration"]),
        "manifestSha256": context["manifestSha256"],
        "manifestHashes": deepcopy(context["manifestHashes"]),
        "rowsInFile": deepcopy(context["rowsInFile"]),
        "barsLoaded": deepcopy(context["barsLoaded"]),
        "rowsAfterDevelopmentCutoff": deepcopy(context["rowsAfterDevelopmentCutoff"]),
        "holdoutBarsLoaded": 0,
        "windowsEvaluated": total_windows,
        "windowsByAsset": windows_by_asset,
        "baselineSelf": baseline_self,
        "v2Reproduction": {
            "configsCompared": len(config_hashes),
            "cycleEvaluations": len(config_hashes),
            "matches": True,
        },
        "levers": lever_entries,
        "negativeControls": control_entries,
    }


def _combine_lever_cycle_summaries(
    lever: Mapping[str, Any],
    cycle_entries: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    state = _new_state()
    v2_classifications: dict[str, Any] = {}
    per_cycle: list[dict[str, Any]] = []
    for entry in cycle_entries:
        summary = entry["summary"]
        cycle = int(entry["cycle"])
        state["windowsEvaluated"] += int(summary["windowsEvaluated"])
        state["cardsChanged"] += int(summary["cardsChanged"])
        state["traceabilityErrors"] += int(summary["traceabilityErrors"])
        for name in SENSITIVITY_CLASSES:
            state["classificationCounts"][name] += int(summary["classificationCounts"][name])
        for metric in _METRIC_KEYS:
            state[metric] += int(summary[metric])
        state["targetEffectWindows"] += int(summary["targetEffectWindows"])
        state["collateralWindows"] += int(summary["collateralWindows"])
        for field, count in summary["collateralFieldCounts"].items():
            state["collateralFieldCounts"][field] = (
                int(state["collateralFieldCounts"].get(field) or 0) + int(count)
            )
        for name in _VERDICT_KEYS:
            state["verdictCounts"][name] += int(summary["windowVerdicts"][name])
        for name in _TARGET_EVIDENCE_KEYS:
            state["targetEvidenceCounts"][name] += int(summary["targetEvidenceCounts"][name])
        for example in summary["examples"]:
            verdict = str(example.get("verdict"))
            if verdict not in state["examples"]:
                state["examples"][verdict] = deepcopy(example)
        v2_classifications[str(cycle)] = entry.get("v2LeverClassification")
        per_cycle.append(
            {
                "cycle": cycle,
                "cutoff": entry.get("cutoff"),
                "windowsEvaluated": int(summary["windowsEvaluated"]),
                "v2ReproductionMatches": bool(entry.get("v2ReproductionMatches")),
                "v2LeverClassification": entry.get("v2LeverClassification"),
                "v2Classification": entry.get("v2Classification"),
                "summary": summary,
                "verdict": entry.get("verdict"),
            }
        )
    aggregate_summary = _state_summary(state)
    aggregate_summary["verdict"] = _lever_verdict(aggregate_summary)
    return {
        "configHash": lever.get("configHash"),
        "parameterKey": lever.get("parameterKey"),
        "parameterKeys": list(lever.get("parameterKeys") or []),
        "axes": list(lever.get("axes") or []),
        "specIds": list(lever.get("specIds") or []),
        "origins": list(lever.get("origins") or []),
        "config": deepcopy(lever.get("config")),
        "declaredEffect": declared_effect_for_config(dict(lever["config"])),
        "perCycle": per_cycle,
        "aggregate": aggregate_summary,
        "v2LeverClassifications": v2_classifications,
        "v2EffectiveInAllCycles": all(
            value == "effective_lever" for value in v2_classifications.values()
        ),
        "v2EffectiveInSomeCycle": any(
            value == "effective_lever" for value in v2_classifications.values()
        ),
    }


def _combine_control_cycles(
    control: Mapping[str, Any],
    cycle_entries: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    state = _new_state()
    per_cycle: list[dict[str, Any]] = []
    for entry in cycle_entries:
        summary = entry["summary"]
        cycle = int(entry["cycle"])
        state["windowsEvaluated"] += int(summary["windowsEvaluated"])
        state["cardsChanged"] += int(summary["cardsChanged"])
        state["traceabilityErrors"] += int(summary["traceabilityErrors"])
        for name in SENSITIVITY_CLASSES:
            state["classificationCounts"][name] += int(summary["classificationCounts"][name])
        for metric in _METRIC_KEYS:
            state[metric] += int(summary[metric])
        for name in _VERDICT_KEYS:
            state["verdictCounts"][name] += int(summary["windowVerdicts"][name])
        for name in _TARGET_EVIDENCE_KEYS:
            state["targetEvidenceCounts"][name] += int(summary["targetEvidenceCounts"][name])
        for example in summary["examples"]:
            verdict = str(example.get("verdict"))
            if verdict not in state["examples"]:
                state["examples"][verdict] = deepcopy(example)
        per_cycle.append(
            {
                "cycle": cycle,
                "windowsEvaluated": int(summary["windowsEvaluated"]),
                "v2ReproductionMatches": bool(entry.get("v2ReproductionMatches")),
                "v2LeverClassification": entry.get("v2LeverClassification"),
                "v2Classification": entry.get("v2Classification"),
                "remainsNonEffective": bool(entry.get("remainsNonEffective")),
                "summary": summary,
                "verdict": entry.get("verdict"),
            }
        )
    aggregate_summary = _state_summary(state)
    return {
        "configHash": control.get("configHash"),
        "parameterKey": control.get("parameterKey"),
        "parameterKeys": list(control.get("parameterKeys") or []),
        "axes": list(control.get("axes") or []),
        "specIds": list(control.get("specIds") or []),
        "origins": list(control.get("origins") or []),
        "config": deepcopy(control.get("config")),
        "isBaseline": bool(control.get("isBaseline")),
        "perCycle": per_cycle,
        "aggregate": aggregate_summary,
        "v2Preserved": all(
            bool(entry.get("v2ReproductionMatches")) and bool(entry.get("remainsNonEffective"))
            for entry in cycle_entries
        ),
    }


def build_lever_validation_diagnostic(
    *,
    cycles: Sequence[int] = (1, 2, 3),
    workers: int = 1,
    reference_path: Path | None = None,
) -> dict[str, Any]:
    """Construye el artefacto JSON determinista de validación sin escribir en disco."""
    reference = load_reference_levers(reference_path)
    protocol = verify_protocol_seal()
    selected_cycles = sorted({int(cycle) for cycle in cycles})
    contexts = [load_cycle_development(cycle) for cycle in selected_cycles]
    all_configs = [*reference["levers"], *reference["negativeControls"]]
    tasks: list[dict[str, Any]] = []
    for context in contexts:
        tasks.extend(_task_payloads(context, all_configs))
    if int(workers) > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(max_workers=int(workers)) as executor:
            asset_results = list(executor.map(evaluate_asset_configs, tasks))
    else:
        asset_results = [evaluate_asset_configs(task) for task in tasks]
    by_cycle: dict[int, list[Mapping[str, Any]]] = {
        int(context["cycle"]): [] for context in contexts
    }
    for task, result in zip(tasks, asset_results, strict=True):
        by_cycle[int(task["cycle"])].append(result)
    cycle_payloads = [
        _cycle_payload(context, reference, by_cycle[int(context["cycle"])])
        for context in contexts
    ]

    lever_aggregates: list[dict[str, Any]] = []
    for lever in reference["levers"]:
        digest = str(lever["configHash"])
        cycle_entries: list[dict[str, Any]] = []
        for cycle_payload in cycle_payloads:
            entry = next(
                (
                    item
                    for item in cycle_payload["levers"]
                    if str(item["configHash"]) == digest
                ),
                None,
            )
            if entry is None:
                raise RuntimeError(
                    f"Falta la palanca {digest} en el ciclo {cycle_payload['cycle']}."
                )
            cycle_entries.append({**entry, "cycle": cycle_payload["cycle"], "cutoff": cycle_payload["cutoff"]})
        lever_aggregates.append(_combine_lever_cycle_summaries(lever, cycle_entries))

    control_aggregates: list[dict[str, Any]] = []
    for control in reference["negativeControls"]:
        digest = str(control["configHash"])
        cycle_entries = []
        for cycle_payload in cycle_payloads:
            entry = next(
                (
                    item
                    for item in cycle_payload["negativeControls"]
                    if str(item["configHash"]) == digest
                ),
                None,
            )
            if entry is None:
                raise RuntimeError(
                    f"Falta el control negativo {digest} en el ciclo {cycle_payload['cycle']}."
                )
            cycle_entries.append({**entry, "cycle": cycle_payload["cycle"]})
        control_aggregates.append(_combine_control_cycles(control, cycle_entries))

    verdicts = {name: 0 for name in LEVER_VERDICTS}
    axis_counts: dict[str, int] = {}
    validated_hashes: list[str] = []
    no_effect_hashes: list[str] = []
    collateral_hashes: list[str] = []
    traceability_hashes: list[str] = []
    collateral_field_totals: dict[str, int] = {}
    for lever in lever_aggregates:
        verdict = str(lever["aggregate"]["verdict"])
        verdicts[verdict] = int(verdicts.get(verdict) or 0) + 1
        axis = str((lever.get("declaredEffect") or {}).get("axis") or "unknown")
        axis_counts[axis] = int(axis_counts.get(axis) or 0) + 1
        digest = str(lever["configHash"])
        if verdict == "validada":
            validated_hashes.append(digest)
        elif verdict == "efecto_no_observado":
            no_effect_hashes.append(digest)
        elif verdict == "efecto_colateral":
            collateral_hashes.append(digest)
        elif verdict == "traceability_error":
            traceability_hashes.append(digest)
        for field, count in (lever["aggregate"].get("collateralFieldCounts") or {}).items():
            collateral_field_totals[str(field)] = (
                int(collateral_field_totals.get(str(field)) or 0) + int(count)
            )
    negative_controls_preserved = all(
        bool(control["v2Preserved"]) for control in control_aggregates
    )
    baseline_self_identical = all(
        bool((cycle_payload.get("baselineSelf") or {}).get("equivalenceOk"))
        and int((cycle_payload.get("baselineSelf") or {}).get("identical") or 0)
        == int((cycle_payload.get("baselineSelf") or {}).get("windowsEvaluated") or 0)
        and int((cycle_payload.get("baselineSelf") or {}).get("traceabilityErrors") or 0) == 0
        and int((cycle_payload.get("baselineSelf") or {}).get("cardsChanged") or 0) == 0
        for cycle_payload in cycle_payloads
    )
    v2_reproduction_matches = all(
        bool(cycle_payload["v2Reproduction"]["matches"]) for cycle_payload in cycle_payloads
    ) and all(bool(lever["v2ReproductionMatches"]) for cycle_payload in cycle_payloads for lever in cycle_payload["levers"]) and all(
        bool(control["v2ReproductionMatches"])
        for cycle_payload in cycle_payloads
        for control in cycle_payload["negativeControls"]
    )
    gate_threshold = float(
        (reference.get("gateThresholds") or {}).get("minDecisionChangeFraction")
        or MIN_DECISION_CHANGE_FRACTION
    )
    v2_lever_gate_preserved = all(
        float(
            (entry.get("summary", {}).get("fractions") or {}).get("decisionChanged") or 0.0
        )
        >= gate_threshold
        and int((entry.get("summary") or {}).get("traceabilityErrors") or 0) == 0
        for lever in lever_aggregates
        for entry in lever["perCycle"]
        if entry.get("v2LeverClassification") == "effective_lever"
    )
    five_criteria_comparable = bool(
        [dict(item) for item in DIAGNOSTIC_CRITERIA]
        == [dict(item) for item in (reference.get("criteria") or [])]
        and v2_reproduction_matches
        and negative_controls_preserved
        and baseline_self_identical
        and str(reference["baselineConfigHash"]) == experiment_config_hash(BASELINE_CONFIG)
    )

    payload: dict[str, Any] = {
        "validationVersion": LEVER_VALIDATION_VERSION,
        "generatedBy": "tools/adr059_2_demo_empirical/lever_validation.py",
        "sourceCommit": _git_head(),
        "sourceFiles": _source_files_digest(),
        "protocol": protocol,
        "reference": {
            "path": reference["path"],
            "artifactHash": reference["artifactHash"],
            "sensitivityVersion": reference["sensitivityVersion"],
            "parameterRegistryVersion": reference["parameterRegistryVersion"],
            "effectiveLeverConfigHashes": list(reference["effectiveLeverConfigHashes"]),
        },
        "baselineConfig": deepcopy(BASELINE_CONFIG),
        "baselineConfigHash": experiment_config_hash(BASELINE_CONFIG),
        "gateThresholds": {
            "minDecisionChangeFraction": float(
                (reference.get("gateThresholds") or {}).get("minDecisionChangeFraction")
                or MIN_DECISION_CHANGE_FRACTION
            ),
            "minIndicatorChangeFraction": float(
                (reference.get("gateThresholds") or {}).get("minIndicatorChangeFraction")
                or MIN_INDICATOR_CHANGE_FRACTION
            ),
        },
        "criteria": [deepcopy(dict(item)) for item in DIAGNOSTIC_CRITERIA],
        "isolation": isolation_flags(),
        "cycles": cycle_payloads,
        "levers": lever_aggregates,
        "negativeControls": control_aggregates,
        "summary": {
            "cyclesEvaluated": selected_cycles,
            "leversEvaluated": len(lever_aggregates),
            "leverEvaluations": len(lever_aggregates) * len(cycle_payloads),
            "windowEvaluations": sum(
                int(item["windowsEvaluated"])
                for lever in lever_aggregates
                for item in lever["perCycle"]
            ),
            "leverVerdicts": verdicts,
            "leversByAxis": dict(sorted(axis_counts.items())),
            "leversValidatedConfigHashes": sorted(validated_hashes),
            "leversWithoutObservedEffectConfigHashes": sorted(no_effect_hashes),
            "leversWithCollateralEffectsConfigHashes": sorted(collateral_hashes),
            "leversWithTraceabilityErrorsConfigHashes": sorted(traceability_hashes),
            "collateralFieldTotals": dict(sorted(collateral_field_totals.items())),
            "negativeControlsEvaluated": len(control_aggregates),
            "negativeControlsPreserved": negative_controls_preserved,
            "baselineSelfIdentical": baseline_self_identical,
            "v2ReproductionMatches": v2_reproduction_matches,
            "v2LeverGatePreserved": v2_lever_gate_preserved,
            "v2EffectiveLeversInAllCycles": sum(
                1 for lever in lever_aggregates if lever["v2EffectiveInAllCycles"]
            ),
            "v2EffectiveLeversInSomeCycle": sum(
                1 for lever in lever_aggregates if lever["v2EffectiveInSomeCycle"]
            ),
            "fiveCriteriaComparable": five_criteria_comparable,
        },
        "artifactHash": "",
    }
    payload["artifactHash"] = payload_sha256(
        {key: value for key, value in payload.items() if key != "artifactHash"}
    )
    return payload


def write_lever_validation_diagnostic(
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
        description="Validación independiente de palancas del compilador ADR-059.2"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Ruta del JSON de validación de palancas.",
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
    args = parser.parse_args(argv)
    payload = build_lever_validation_diagnostic(
        cycles=tuple(args.cycles),
        workers=max(1, int(args.workers)),
    )
    target = write_lever_validation_diagnostic(payload, args.output)
    print(f"Validación de palancas escrita en {target}")
    print(f"Artifact hash: {payload['artifactHash']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Barrido diagnóstico de solo lectura del compilador experimental ADR-059.2.

Recompila en memoria todas las configuraciones declaradas en el registro
experimental sobre las ventanas de desarrollo congeladas de la campaña y emite
un único JSON determinista. No consulta la red, no abre el hold-out, no escribe
en la base de datos ni en el ledger vivo, ni modifica el compilador o el perfil
operativo.

Uso:
    .\\.venv\\Scripts\\python.exe -m tools.adr059_2_demo_empirical.compiler_sensitivity
"""

from __future__ import annotations

import argparse
import csv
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

from bolsa_analytics.analysis.card_v1 import MIN_BARS  # noqa: E402
from bolsa_analytics.analysis.compiler_sensitivity_v1 import (  # noqa: E402
    COMPILER_SENSITIVITY_VERSION,
    DIAGNOSTIC_CRITERIA,
    LEVER_GATE_VERSION,
    MIN_DECISION_CHANGE_FRACTION,
    MIN_INDICATOR_CHANGE_FRACTION,
    SENSITIVITY_CLASSES,
    classify_card_sensitivity,
    enumerate_parameter_space,
    enumerate_registered_configs,
    payload_sha256,
    predeclared_combination_specs,
)
from bolsa_analytics.analysis.experimental_v1 import (  # noqa: E402
    BASELINE_CONFIG,
    PARAMETER_REGISTRY_VERSION,
    build_experimental_card,
    experiment_config_hash,
)
from bolsa_analytics.indicators.compute import OhlcvBar  # noqa: E402
from tools.adr059_2_demo_empirical import config as campaign_config  # noqa: E402
from tools.adr059_2_demo_empirical.sealing import sha256_file  # noqa: E402

EVIDENCE_DIR = (
    REPO_ROOT / "docs/engineering/evidence/adr059-2-demo-empirica-2026-12-28"
)
DEFAULT_OUTPUT = (
    REPO_ROOT
    / "docs/engineering/evidence/adr059-2-compiler-sensitivity-v2-2026-12-28"
    / "compiler-sensitivity.json"
)
PROTOCOL_DOCUMENT = "preregistro-protocolo.md"
PROTOCOL_SEAL = "protocolo-seal.json"

_METRIC_KEYS = (
    "decisionChanged",
    "directionChanged",
    "statusChanged",
    "indicatorChanged",
    "percentChanged",
    "votesChanged",
    "identityChanged",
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


def verify_protocol_seal(evidence_dir: Path | None = None) -> dict[str, Any]:
    """Verifica el sello del protocolo sin modificarlo."""
    base = EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    protocol_doc = base / PROTOCOL_DOCUMENT
    seal_path = base / PROTOCOL_SEAL
    if not protocol_doc.exists() or not seal_path.exists():
        raise FileNotFoundError(f"Falta protocolo o sello en {base}")
    seal = _read_json(seal_path)
    expected = str(seal.get("protocolSha256") or "")
    actual = sha256_file(protocol_doc)
    if not expected or actual != expected:
        raise RuntimeError(
            f"El protocolo sellado cambió: sha256 actual={actual} != sellado={expected}."
        )
    if not str(seal.get("protocolCommit") or ""):
        raise RuntimeError("El sello no declara protocolCommit.")
    return {
        "protocolDocument": PROTOCOL_DOCUMENT,
        "protocolSha256": actual,
        "protocolCommit": str(seal.get("protocolCommit")),
        "sealFile": PROTOCOL_SEAL,
        "sealSha256": sha256_file(seal_path),
    }


def load_cycle_development(
    cycle: int,
    evidence_dir: Path | None = None,
) -> dict[str, Any]:
    """Carga barras del tramo de desarrollo congelado; descarta filas posteriores.

    El CSV completo se hashea para verificar el manifiesto, pero solo se
    construyen objetos ``OhlcvBar`` hasta ``development.endDate``. Ninguna
    ventana ni objeto de barra posterior al corte de desarrollo se utiliza.
    """
    base = EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    spec = campaign_config.cycle_spec(cycle)
    corpus_dir = campaign_config.corpus_dir(cycle, evidence_dir=base)
    manifest_path = corpus_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Falta el manifiesto del ciclo {cycle}: {manifest_path}")
    manifest = _read_json(manifest_path)
    if int(manifest.get("cycle") or 0) != int(cycle):
        raise RuntimeError("El manifiesto no corresponde al ciclo solicitado.")
    if str(manifest.get("cutoff") or "") != str(spec["cutoff"]):
        raise RuntimeError("El corte del manifiesto no coincide con el protocolo.")

    prereg_path = base / "ciclos" / str(spec["directory"]) / "preregistro.json"
    if not prereg_path.exists():
        raise FileNotFoundError(f"Falta el prerregistro del ciclo {cycle}: {prereg_path}")
    prereg = _read_json(prereg_path)
    if int(prereg.get("cycle") or 0) != int(cycle):
        raise RuntimeError("El prerregistro no corresponde al ciclo solicitado.")
    corpus_meta = prereg.get("corpus") or {}
    development = corpus_meta.get("development") or {}
    start_date = str(development.get("startDate") or "")
    end_date = str(development.get("endDate") or "")
    if not start_date or not end_date:
        raise RuntimeError("El prerregistro no declara el tramo de desarrollo.")
    if sorted(development.get("assetIds") or []) != sorted(spec["assets"]):
        raise RuntimeError("Los activos del tramo de desarrollo no coinciden con el protocolo.")

    manifest_assets = list(manifest.get("assets") or [])
    symbols = sorted(str(item.get("symbol")) for item in manifest_assets)
    if symbols != sorted(spec["assets"]):
        raise RuntimeError("Los activos del manifiesto no coinciden con el protocolo.")

    bars_by_asset: dict[str, list[OhlcvBar]] = {}
    manifest_hashes: dict[str, str] = {}
    rows_in_file: dict[str, int] = {}
    bars_loaded: dict[str, int] = {}
    rows_after_development_cutoff: dict[str, int] = {}
    for item in sorted(manifest_assets, key=lambda asset: str(asset["symbol"])):
        symbol = str(item["symbol"])
        csv_path = corpus_dir / str(item["file"])
        if not csv_path.exists():
            raise FileNotFoundError(f"Falta CSV de barras: {csv_path}")
        digest = sha256_file(csv_path)
        expected_digest = str(item.get("sha256") or "")
        if digest != expected_digest:
            raise RuntimeError(
                f"Hash de barras no coincide para {symbol}: {digest} != {expected_digest}"
            )
        manifest_hashes[symbol] = digest
        parsed: list[OhlcvBar] = []
        row_count = 0
        skipped_after_cutoff = 0
        with csv_path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                row_count += 1
                timestamp = str(row["timestamp"])
                if timestamp[:10] > end_date:
                    skipped_after_cutoff += 1
                    continue
                parsed.append(
                    OhlcvBar(
                        timestamp=timestamp,
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        volume=float(row["volume"]),
                    )
                )
        if int(item.get("bars") or 0) != row_count:
            raise RuntimeError(
                f"El manifiesto declara {item.get('bars')} barras para {symbol} "
                f"pero el CSV contiene {row_count}."
            )
        if not parsed:
            raise RuntimeError(f"Serie de desarrollo vacía para {symbol}.")
        parsed.sort(key=lambda bar: bar.timestamp)
        bars_by_asset[symbol] = parsed
        rows_in_file[symbol] = row_count
        bars_loaded[symbol] = len(parsed)
        rows_after_development_cutoff[symbol] = skipped_after_cutoff

    return {
        "cycle": int(cycle),
        "cutoff": str(spec["cutoff"]),
        "assets": sorted(bars_by_asset),
        "development": {
            "startDate": start_date,
            "endDate": end_date,
        },
        "preregistration": {
            "corpusId": corpus_meta.get("corpusId"),
            "corpusArtifactHash": corpus_meta.get("artifactHash"),
            "corpusKind": corpus_meta.get("corpusKind"),
        },
        "manifestSha256": sha256_file(manifest_path),
        "manifestHashes": manifest_hashes,
        "rowsInFile": rows_in_file,
        "barsLoaded": bars_loaded,
        "rowsAfterDevelopmentCutoff": rows_after_development_cutoff,
        "holdoutBarsLoaded": 0,
        "bars": bars_by_asset,
    }


def development_windows(
    bars: Sequence[OhlcvBar],
    *,
    start_date: str,
    end_date: str,
) -> list[tuple[int, str, list[OhlcvBar]]]:
    """Devuelve ventanas cerradas cuyo corte cae dentro del desarrollo."""
    ordered = sorted(bars, key=lambda bar: bar.timestamp)
    windows: list[tuple[int, str, list[OhlcvBar]]] = []
    for end in range(MIN_BARS - 1, len(ordered)):
        as_of = ordered[end].timestamp[:10]
        if as_of < start_date or as_of > end_date:
            continue
        windows.append((end + 1, as_of, ordered[: end + 1]))
    return windows


def _new_state() -> dict[str, Any]:
    state: dict[str, Any] = {
        "windowsEvaluated": 0,
        "cardsChanged": 0,
        "classificationCounts": {name: 0 for name in SENSITIVITY_CLASSES},
        "examples": {},
    }
    for metric in _METRIC_KEYS:
        state[metric] = 0
    return state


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
        "classification": result.get("classification"),
        "baselineDirection": result.get("baselineDirection"),
        "candidateDirection": result.get("candidateDirection"),
        "baselineStatus": result.get("baselineStatus"),
        "candidateStatus": result.get("candidateStatus"),
        "baselineMediasMovilesPct": result.get("baselineMediasMovilesPct"),
        "candidateMediasMovilesPct": result.get("candidateMediasMovilesPct"),
        "baselineIndicadoresTecnicosPct": result.get("baselineIndicadoresTecnicosPct"),
        "candidateIndicadoresTecnicosPct": result.get("candidateIndicadoresTecnicosPct"),
        "changedFields": list(result.get("changedFields") or []),
        "traceabilityErrors": list(result.get("traceabilityErrors") or []),
    }


def evaluate_asset_configs(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Evalúa un activo para todas las configuraciones válidas (función de worker)."""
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
    for bars_count, as_of, window in windows:
        baseline_card = build_experimental_card(window, BASELINE_CONFIG)
        for item in configs:
            config_hash = str(item["configHash"])
            normalized_config = item["config"]
            if config_hash == baseline_hash:
                candidate_card = baseline_card
            else:
                candidate_card = build_experimental_card(window, normalized_config)
            result = classify_card_sensitivity(
                baseline_card, candidate_card, normalized_config
            )
            state = states[config_hash]
            state["windowsEvaluated"] += 1
            classification = str(result["classification"])
            state["classificationCounts"][classification] += 1
            if classification != "identical":
                state["cardsChanged"] += 1
            for metric in _METRIC_KEYS:
                state[metric] += int(bool(result.get(metric)))
            if classification not in state["examples"]:
                state["examples"][classification] = _example_from_result(
                    asset=asset,
                    as_of_bar_date=as_of,
                    bars_count=bars_count,
                    config_hash=config_hash,
                    result=result,
                )
    return {
        "asset": asset,
        "windowsEvaluated": len(windows),
        "states": states,
    }


def _merge_asset_states(
    asset_results: Sequence[Mapping[str, Any]],
    config_hashes: Sequence[str],
) -> dict[str, dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {
        digest: _new_state() for digest in config_hashes
    }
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
            source_counts = source.get("classificationCounts") or {}
            for name in SENSITIVITY_CLASSES:
                target["classificationCounts"][name] += int(source_counts.get(name) or 0)
            for metric in _METRIC_KEYS:
                target[metric] += int(source.get(metric) or 0)
            source_examples = source.get("examples") or {}
            for name in SENSITIVITY_CLASSES:
                if name not in target["examples"] and name in source_examples:
                    target["examples"][name] = deepcopy(source_examples[name])
    return merged


def _fraction(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(float(count) / float(total), 6)


def _example_list(examples: Mapping[str, Any]) -> list[dict[str, Any]]:
    priority = [
        "effective_decision",
        "indicator_only",
        "identity_only",
        "traceability_error",
        "identical",
    ]
    ordered: list[dict[str, Any]] = []
    for name in priority:
        if name in examples:
            ordered.append(deepcopy(examples[name]))
    for name in sorted(examples):
        if name not in priority:
            ordered.append(deepcopy(examples[name]))
    return ordered[:5]


def _aggregate_classification(
    *,
    validation_errors: Sequence[str],
    counts: Mapping[str, int],
) -> str:
    if validation_errors:
        return "traceability_error"
    if int(counts.get("traceability_error") or 0) > 0:
        return "traceability_error"
    if int(counts.get("effective_decision") or 0) > 0:
        return "effective_decision"
    if int(counts.get("indicator_only") or 0) > 0:
        return "indicator_only"
    if int(counts.get("identity_only") or 0) > 0:
        return "identity_only"
    return "identical"


def _build_aggregate(
    *,
    state: Mapping[str, Any],
    validation_errors: Sequence[str] = (),
) -> dict[str, Any]:
    total = int(state.get("windowsEvaluated") or 0)
    counts = {
        name: int((state.get("classificationCounts") or {}).get(name) or 0)
        for name in SENSITIVITY_CLASSES
    }
    cards_changed = int(state.get("cardsChanged") or 0)
    aggregates: dict[str, Any] = {
        "windowsEvaluated": total,
        "cardsChanged": cards_changed,
        "traceabilityErrors": counts["traceability_error"],
        "decisionChanged": int(state.get("decisionChanged") or 0),
        "directionChanged": int(state.get("directionChanged") or 0),
        "statusChanged": int(state.get("statusChanged") or 0),
        "indicatorChanged": int(state.get("indicatorChanged") or 0),
        "percentChanged": int(state.get("percentChanged") or 0),
        "votesChanged": int(state.get("votesChanged") or 0),
        "identityChanged": int(state.get("identityChanged") or 0),
        "classificationCounts": counts,
        "classification": _aggregate_classification(
            validation_errors=validation_errors,
            counts=counts,
        ),
        "fractions": {
            "cardsChanged": _fraction(cards_changed, total),
            "decisionChanged": _fraction(int(state.get("decisionChanged") or 0), total),
            "directionChanged": _fraction(int(state.get("directionChanged") or 0), total),
            "statusChanged": _fraction(int(state.get("statusChanged") or 0), total),
            "indicatorChanged": _fraction(int(state.get("indicatorChanged") or 0), total),
            "percentChanged": _fraction(int(state.get("percentChanged") or 0), total),
            "votesChanged": _fraction(int(state.get("votesChanged") or 0), total),
            "identityChanged": _fraction(int(state.get("identityChanged") or 0), total),
            "traceabilityErrors": _fraction(int(counts["traceability_error"]), total),
        },
        "examples": _example_list(state.get("examples") or {}),
    }
    if validation_errors:
        aggregates["validationErrors"] = list(validation_errors)
    return aggregates


def _lever_status(aggregate: Mapping[str, Any]) -> dict[str, Any]:
    total = int(aggregate.get("windowsEvaluated") or 0)
    counts = aggregate.get("classificationCounts") or {}
    fractions = aggregate.get("fractions") or {}
    validation_errors = list(aggregate.get("validationErrors") or [])
    reasons: list[str] = []
    if validation_errors:
        classification = "traceability_error"
        eligible = False
        reasons.append("La configuración declarada no pasa la validación del compilador.")
    elif total <= 0:
        classification = "insufficient_sample"
        eligible = False
        reasons.append("Sin ventanas de desarrollo evaluadas.")
    elif int(counts.get("traceability_error") or 0) > 0:
        classification = "traceability_error"
        eligible = False
        reasons.append("La configuración no es trazable hasta la ficha en alguna ventana.")
    elif float(fractions.get("decisionChanged") or 0.0) >= MIN_DECISION_CHANGE_FRACTION:
        classification = "effective_lever"
        eligible = True
    elif float(fractions.get("percentChanged") or 0.0) >= MIN_INDICATOR_CHANGE_FRACTION:
        classification = "indicator_only"
        eligible = False
        reasons.append(
            "Cambia indicadores pero no alcanza la fracción mínima de cambio de dirección o estado."
        )
    elif int(aggregate.get("votesChanged") or 0) > 0:
        classification = "vote_only"
        eligible = False
        reasons.append("Solo cambia votos internos sin alterar porcentajes ni decisión.")
    elif int(aggregate.get("identityChanged") or 0) > 0:
        classification = "inert"
        eligible = False
        reasons.append("Solo cambia identidad, hash o metadatos de configuración.")
    else:
        classification = "inert"
        eligible = False
        reasons.append("La configuración se reduce a la línea base.")
    if total > 0 and classification != "traceability_error" and not eligible:
        reasons.append(
            "Fracción de cambio de decisión "
            f"{float(fractions.get('decisionChanged') or 0.0):.6f} < "
            f"{MIN_DECISION_CHANGE_FRACTION:.6f}."
        )
    return {
        "gateVersion": LEVER_GATE_VERSION,
        "classification": classification,
        "leverEligible": eligible,
        "preregistrable": eligible,
        "reasons": reasons,
    }


def _config_result(
    config: Mapping[str, Any],
    aggregate: Mapping[str, Any],
) -> dict[str, Any]:
    lever = _lever_status(aggregate)
    return {
        "configHash": config.get("configHash"),
        "config": deepcopy(config.get("config")),
        "isBaseline": bool(config.get("isBaseline")),
        "valid": bool(config.get("valid", True)),
        "parameterKey": config.get("parameterKey"),
        "parameterKeys": list(config.get("parameterKeys") or []),
        "axes": list(config.get("axes") or []),
        "specIds": list(config.get("specIds") or []),
        "origins": list(config.get("origins") or []),
        "aggregate": deepcopy(dict(aggregate)),
        "leverClassification": lever["classification"],
        "leverEligible": lever["leverEligible"],
        "preregistrable": lever["preregistrable"],
        "leverReasons": lever["reasons"],
    }


def _combined_aggregate(
    results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    state = _new_state()
    validation_errors: list[str] = []
    for result in results:
        aggregate = result.get("aggregate") or {}
        state["windowsEvaluated"] += int(aggregate.get("windowsEvaluated") or 0)
        state["cardsChanged"] += int(aggregate.get("cardsChanged") or 0)
        counts = aggregate.get("classificationCounts") or {}
        for name in SENSITIVITY_CLASSES:
            state["classificationCounts"][name] += int(counts.get(name) or 0)
        for metric in _METRIC_KEYS:
            state[metric] += int(aggregate.get(metric) or 0)
        for error in aggregate.get("validationErrors") or []:
            if str(error) not in validation_errors:
                validation_errors.append(str(error))
        for example in aggregate.get("examples") or []:
            classification = str(example.get("classification"))
            if classification not in state["examples"]:
                state["examples"][classification] = deepcopy(example)
    return _build_aggregate(state=state, validation_errors=validation_errors)


def _group_by_parameter(
    results: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for result in results:
        keys = set(str(key) for key in (result.get("parameterKeys") or []))
        primary = result.get("parameterKey")
        if primary:
            keys.add(str(primary))
        for key in sorted(keys):
            grouped.setdefault(key, []).append(result)
    output: dict[str, dict[str, Any]] = {}
    for key in sorted(grouped):
        entries = sorted(grouped[key], key=lambda item: str(item.get("configHash")))
        combined = _combined_aggregate(entries)
        output[key] = {
            "parameterKey": key,
            "configurations": [
                {
                    "configHash": entry.get("configHash"),
                    "parameterKey": entry.get("parameterKey"),
                    "isBaseline": entry.get("isBaseline"),
                    "classification": (entry.get("aggregate") or {}).get("classification"),
                    "leverClassification": entry.get("leverClassification"),
                    "leverEligible": entry.get("leverEligible"),
                }
                for entry in entries
            ],
            "configCount": len(entries),
            "configHashes": [str(entry.get("configHash")) for entry in entries],
            "aggregate": combined,
        }
    return output


def _source_files_digest() -> dict[str, str]:
    paths = [
        REPO_ROOT
        / "packages/py/analytics/src/bolsa_analytics/analysis/compiler_sensitivity_v1.py",
        REPO_ROOT / "tools/adr059_2_demo_empirical/compiler_sensitivity.py",
    ]
    return {
        str(path.relative_to(REPO_ROOT)).replace("\\", "/"): sha256_file(path)
        for path in paths
    }


def _isolation_flags() -> dict[str, Any]:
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


def _tasks_for_cycle(
    context: Mapping[str, Any],
    configs: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    baseline_hash = experiment_config_hash(BASELINE_CONFIG)
    valid_configs = [
        {
            "configHash": str(item["configHash"]),
            "config": deepcopy(item["config"]),
        }
        for item in configs
        if bool(item.get("valid", True))
    ]
    for asset in sorted(context["assets"]):
        tasks.append(
            {
                "cycle": int(context["cycle"]),
                "asset": str(asset),
                "bars": list((context["bars"] or {}).get(asset) or []),
                "startDate": str(context["development"]["startDate"]),
                "endDate": str(context["development"]["endDate"]),
                "baselineConfigHash": baseline_hash,
                "configs": valid_configs,
            }
        )
    return tasks


def _cycle_payload(
    context: Mapping[str, Any],
    registered: Sequence[Mapping[str, Any]],
    asset_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    configs = [deepcopy(dict(item)) for item in registered]
    valid_hashes = [str(item["configHash"]) for item in configs if bool(item.get("valid", True))]
    merged_states = _merge_asset_states(asset_results, valid_hashes)
    windows_by_asset = {
        str(asset_result["asset"]): int(asset_result.get("windowsEvaluated") or 0)
        for asset_result in asset_results
    }
    total_windows = sum(windows_by_asset.values())
    results: list[dict[str, Any]] = []
    for config in configs:
        digest = str(config["configHash"])
        validation_errors = list(config.get("validationErrors") or [])
        if not bool(config.get("valid", True)):
            state = _new_state()
            state["windowsEvaluated"] = total_windows
            state["classificationCounts"]["traceability_error"] = total_windows
            aggregate = _build_aggregate(state=state, validation_errors=validation_errors)
        else:
            aggregate = _build_aggregate(
                state=merged_states.get(digest) or _new_state(),
                validation_errors=validation_errors,
            )
        results.append(_config_result(config, aggregate))
    results.sort(
        key=lambda item: (str(item["parameterKey"]), str(item["configHash"]))
    )
    return {
        "cycle": int(context["cycle"]),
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
        "configurations": results,
        "byParameter": _group_by_parameter(results),
    }


def build_sensitivity_diagnostic(
    *,
    evidence_dir: Path | None = None,
    cycles: Sequence[int] = (1, 2, 3),
    workers: int = 1,
) -> dict[str, Any]:
    """Construye el artefacto JSON determinista sin escribir en disco."""
    base = EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    protocol = verify_protocol_seal(base)
    registered = enumerate_registered_configs()
    contexts = [load_cycle_development(int(cycle), evidence_dir=base) for cycle in cycles]
    tasks: list[dict[str, Any]] = []
    for context in contexts:
        tasks.extend(_tasks_for_cycle(context, registered))
    if int(workers) > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(max_workers=int(workers)) as executor:
            asset_results = list(executor.map(evaluate_asset_configs, tasks))
    else:
        asset_results = [evaluate_asset_configs(task) for task in tasks]
    by_cycle: dict[int, list[Mapping[str, Any]]] = {int(context["cycle"]): [] for context in contexts}
    for task, result in zip(tasks, asset_results, strict=True):
        by_cycle[int(task["cycle"])].append(result)
    cycle_payloads = [
        _cycle_payload(context, registered, by_cycle[int(context["cycle"])])
        for context in contexts
    ]
    all_results = [
        result
        for cycle_payload in cycle_payloads
        for result in cycle_payload["configurations"]
    ]
    summary_by_parameter = _group_by_parameter(all_results)
    effective_configs = sorted(
        {
            str(result["configHash"])
            for result in all_results
            if result["leverClassification"] == "effective_lever"
        }
    )
    payload: dict[str, Any] = {
        "sensitivityVersion": COMPILER_SENSITIVITY_VERSION,
        "gateVersion": LEVER_GATE_VERSION,
        "generatedBy": "tools/adr059_2_demo_empirical/compiler_sensitivity.py",
        "sourceCommit": _git_head(),
        "sourceFiles": _source_files_digest(),
        "protocol": protocol,
        "baselineConfig": deepcopy(BASELINE_CONFIG),
        "baselineConfigHash": experiment_config_hash(BASELINE_CONFIG),
        "gateThresholds": {
            "minDecisionChangeFraction": MIN_DECISION_CHANGE_FRACTION,
            "minIndicatorChangeFraction": MIN_INDICATOR_CHANGE_FRACTION,
        },
        "criteria": [deepcopy(dict(criterion)) for criterion in DIAGNOSTIC_CRITERIA],
        "isolation": _isolation_flags(),
        "registry": {
            "parameterRegistryVersion": PARAMETER_REGISTRY_VERSION,
            "parameterSpaceCount": len(enumerate_parameter_space()),
            "predeclaredCombinationsCount": len(predeclared_combination_specs()),
            "uniqueConfigurations": len(registered),
            "configurations": [
                {
                    "configHash": item["configHash"],
                    "config": deepcopy(item["config"]),
                    "isBaseline": item["isBaseline"],
                    "valid": item["valid"],
                    "validationErrors": list(item.get("validationErrors") or []),
                    "parameterKey": item["parameterKey"],
                    "parameterKeys": list(item["parameterKeys"]),
                    "axes": list(item["axes"]),
                    "specIds": list(item["specIds"]),
                    "origins": list(item["origins"]),
                }
                for item in registered
            ],
        },
        "cycles": cycle_payloads,
        "summary": {
            "cyclesEvaluated": [int(cycle_payload["cycle"]) for cycle_payload in cycle_payloads],
            "configurationsPerCycle": len(registered),
            "configurationEvaluations": len(all_results),
            "effectiveLeverConfigHashes": effective_configs,
            "invalidDeclaredConfigurations": sorted(
                str(item["configHash"])
                for item in registered
                if not bool(item.get("valid", True))
            ),
            "byParameter": summary_by_parameter,
        },
    }
    payload["artifactHash"] = payload_sha256(payload)
    return payload


def write_sensitivity_diagnostic(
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
        description="Barrido diagnóstico de sensibilidad del compilador ADR-059.2"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Ruta del JSON diagnóstico de salida.",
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
    payload = build_sensitivity_diagnostic(
        cycles=tuple(args.cycles),
        workers=max(1, int(args.workers)),
    )
    target = write_sensitivity_diagnostic(payload, args.output)
    print(f"Diagnóstico de sensibilidad escrito en {target}")
    print(f"Artifact hash: {payload['artifactHash']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

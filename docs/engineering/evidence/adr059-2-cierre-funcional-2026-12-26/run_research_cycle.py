"""Primer ciclo de investigación ADR-059.2 sobre un corpus replay reproducible.

Lee las barras diarias reales congeladas en ``replay_bars/`` (con hash SHA-256
verificado contra su manifiesto), construye un corpus ``corpusKind=replay``
aislado del ledger vivo, diagnostica, pre-registra hipótesis, simula
desarrollo/walk-forward con purga y embargo y, solo si un candidato supera
desarrollo, abre el hold-out sellado una vez por familia.

No escribe en la base de datos, no modifica el ledger vivo, no promociona
perfiles y no activa AUTO/PAPER/LIVE.

Uso:
    .\\.venv\\Scripts\\python.exe docs\\engineering\\evidence\\adr059-2-cierre-funcional-2026-12-26\\run_research_cycle.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from bolsa_analytics.analysis.experiment_v1 import (
    HOLDOUT_FRACTION,
    REPLAY_CORPUS_VERSION,
    WINDOW_BARS,
    EMBARGO_BARS,
    WALK_FORWARD_FOLDS,
    build_replay_corpus,
    build_replay_diagnosis,
    evaluate_development,
    evaluate_holdout,
    finalize_experiment,
    generate_hypotheses,
    seal_holdout,
)
from bolsa_analytics.analysis.experimental_v1 import (
    BASELINE_CONFIG,
    PARAMETER_REGISTRY_VERSION,
)
from bolsa_analytics.indicators.compute import OhlcvBar
from bolsa_application.discovery_market_regime import (
    MATH_VERSION_MARKET_REGIME_V0,
    NO_REGIME,
    classify_market_regime,
)

OUT_DIR = Path(__file__).resolve().parent
ARTIFACT_PATH = OUT_DIR / "ciclo-investigacion-adr059-2.json"
DICTAMEN_PATH = OUT_DIR / "dictamen-adr059-2-2026-12-26.md"
REPLAY_BARS_DIR = OUT_DIR / "replay_bars"
REPLAY_BARS_MANIFEST = OUT_DIR / "replay_bars_manifest.json"

_DECLARED_CANDIDATES_PER_FAMILY = 2


def _json_default(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def _canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=_json_default,
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _code_commit() -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return completed.stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001 - evidencia reproducible sin depender de git
        return "unknown"


def _code_tree_hash() -> str:
    repo_root = OUT_DIR.parents[3]
    files = [
        Path(__file__).resolve(),
        repo_root / "packages/py/analytics/src/bolsa_analytics/analysis/experimental_v1.py",
        repo_root / "packages/py/analytics/src/bolsa_analytics/analysis/experiment_v1.py",
        repo_root / "packages/py/analytics/src/bolsa_analytics/analysis/card_v1.py",
        repo_root / "packages/py/analytics/src/bolsa_analytics/analysis/outcome_v1.py",
        repo_root / "packages/py/analytics/src/bolsa_analytics/analysis/learning_feed_v1.py",
    ]
    hasher = hashlib.sha256()
    for path in files:
        hasher.update(str(path.relative_to(repo_root)).replace("\\", "/").encode("utf-8"))
        hasher.update(b"\0")
        if path.exists():
            hasher.update(path.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def _calendar_hash(bars: dict[str, list[OhlcvBar]]) -> str:
    dates = sorted({bar.timestamp[:10] for series in bars.values() for bar in series})
    return _canonical_sha256({"sessions": dates, "rule": "closed_bars_union_v1"})


def _regime_classifier(window: list[OhlcvBar]) -> str | None:
    try:
        classified = classify_market_regime(
            window,
            math_version=MATH_VERSION_MARKET_REGIME_V0,
        )
    except Exception:  # noqa: BLE001 - clasificador externo best-effort
        return None
    if classified and classified != NO_REGIME:
        return str(classified)
    return None


def _load_frozen_replay_bars() -> tuple[dict[str, list[OhlcvBar]], dict[str, Any]]:
    manifest = json.loads(REPLAY_BARS_MANIFEST.read_text(encoding="utf-8"))
    bars: dict[str, list[OhlcvBar]] = {}
    selected: list[dict[str, Any]] = []
    for asset in manifest.get("assets") or []:
        symbol = str(asset["symbol"])
        csv_path = OUT_DIR / str(asset["file"])
        digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        if digest != asset.get("sha256"):
            raise RuntimeError(
                f"Hash de barras replay no coincide para {symbol}: "
                f"{digest} != {asset.get('sha256')}"
            )
        series: list[OhlcvBar] = []
        with csv_path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                series.append(
                    OhlcvBar(
                        timestamp=str(row["timestamp"]),
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        volume=float(row["volume"]),
                    )
                )
        if len(series) < 2:
            raise RuntimeError(f"Serie replay vacía para {symbol}")
        bars[symbol] = series
        selected.append(
            {
                "instrumentId": symbol,
                "symbol": symbol,
                "bars": len(series),
                "firstDate": series[0].timestamp[:10],
                "lastDate": series[-1].timestamp[:10],
                "sha256": digest,
            }
        )
    if len(bars) < 2:
        raise RuntimeError("Se requieren al menos dos activos en el corpus replay congelado")
    return bars, {
        "source": manifest.get("source"),
        "datasetVersion": manifest.get("datasetVersion"),
        "sourceUrlTemplate": manifest.get("sourceUrlTemplate"),
        "fetchedAt": manifest.get("fetchedAt"),
        "closedBeforeDate": manifest.get("closedBeforeDate"),
        "commonEndDate": manifest.get("commonEndDate"),
        "maxBarsPerAsset": manifest.get("maxBarsPerAsset"),
        "selectedAssets": selected,
        "liveDatabaseTouched": False,
    }


def _compact_diagnosis(diagnosis: dict[str, Any]) -> dict[str, Any]:
    technical = diagnosis.get("technical") or {}
    overlap = diagnosis.get("overlap") or {}
    return {
        "corpusKind": diagnosis.get("corpusKind"),
        "corpusId": diagnosis.get("corpusId"),
        "corpusArtifactHash": diagnosis.get("corpusArtifactHash"),
        "diagnosisAsOf": diagnosis.get("diagnosisAsOf"),
        "n": diagnosis.get("n"),
        "technical": {
            "closedOperable": technical.get("closedOperable"),
            "targetHit": technical.get("targetHit"),
            "thresholdHeld": technical.get("thresholdHeld"),
            "invalidated": technical.get("invalidated"),
            "hitRate": technical.get("hitRate"),
        },
        "overlap": {
            "closedOperable": overlap.get("closedOperable"),
            "overlappingClosedOperable": overlap.get("overlappingClosedOperable"),
            "nonOverlappingEpisodes": overlap.get("nonOverlappingEpisodes"),
            "episodeHitRate": overlap.get("episodeHitRate"),
        },
        "coverage": diagnosis.get("coverage"),
        "feedCoverage": diagnosis.get("feedCoverage"),
        "artifactHash": diagnosis.get("artifactHash"),
    }


def _experiment_summary(experiment: dict[str, Any]) -> dict[str, Any]:
    dev = experiment.get("development") or {}
    hold = experiment.get("holdoutEvaluation") or {}
    return {
        "experimentId": experiment.get("experimentId"),
        "hypothesisId": experiment.get("hypothesisId"),
        "hypothesisFamily": experiment.get("hypothesisFamily"),
        "status": experiment.get("status"),
        "decision": experiment.get("decision"),
        "ackEligible": experiment.get("ackEligible"),
        "requiresHumanAck": experiment.get("requiresHumanAck"),
        "integratesAutomatically": experiment.get("integratesAutomatically"),
        "activationAllowed": experiment.get("activationAllowed"),
        "artifactHash": experiment.get("artifactHash"),
        "preregistrationHash": experiment.get("preregistrationHash"),
        "candidateConfig": experiment.get("candidateConfig"),
        "development": {
            "status": dev.get("status"),
            "gates": dev.get("gates"),
            "reasons": dev.get("reasons") or [],
            "baseline": dev.get("baseline"),
            "candidate": dev.get("candidate"),
            "commonCards": dev.get("commonCards"),
            "byAsset": dev.get("byAsset"),
            "byRegime": dev.get("byRegime"),
            "byDirection": dev.get("byDirection"),
            "walkForward": dev.get("walkForward"),
            "multipleComparisons": dev.get("multipleComparisons"),
            "assetGate": dev.get("assetGate"),
            "artifactHash": dev.get("artifactHash"),
        },
        "holdout": {
            "status": hold.get("status"),
            "gates": hold.get("gates"),
            "reasons": hold.get("reasons") or [],
            "baseline": hold.get("baseline"),
            "candidate": hold.get("candidate"),
            "commonCards": hold.get("commonCards"),
            "byAsset": hold.get("byAsset"),
            "byRegime": hold.get("byRegime"),
            "byDirection": hold.get("byDirection"),
            "multipleComparisons": hold.get("multipleComparisons"),
            "assetGate": hold.get("assetGate"),
            "meta": hold.get("holdout"),
            "artifactHash": hold.get("artifactHash"),
        }
        if hold
        else None,
    }


def main() -> None:
    bars, source_meta = _load_frozen_replay_bars()
    corpus = build_replay_corpus(
        bars,
        corpus_version=REPLAY_CORPUS_VERSION,
        code_commit=_code_commit(),
        calendar_hash=_calendar_hash(bars),
        baseline_profile=BASELINE_CONFIG,
        holdout_fraction=HOLDOUT_FRACTION,
        embargo_bars=EMBARGO_BARS,
        walk_forward_folds=WALK_FORWARD_FOLDS,
    )
    diagnosis = build_replay_diagnosis(
        corpus,
        regime_classifier=_regime_classifier,
    )
    generated = generate_hypotheses(
        diagnosis,
        corpus,
        max_candidates_per_family=_DECLARED_CANDIDATES_PER_FAMILY,
    )
    seal = seal_holdout(corpus)
    opened_families: set[str] = set()
    records: list[dict[str, Any]] = []
    for hypothesis in generated.get("hypotheses") or []:
        development = evaluate_development(
            corpus,
            hypothesis,
            regime_classifier=_regime_classifier,
        )
        holdout: dict[str, Any] | None = None
        if development.get("status") == "ready_for_holdout":
            family = str(hypothesis.get("family") or "unknown")
            if family in opened_families:
                holdout = {
                    "experimentVersion": "adr059_2_experiment_v1",
                    "stage": "holdout",
                    "status": "rejected_by_holdout_gate",
                    "reasons": [
                        "Hold-out bloqueado: ya fue abierto para esta familia de hipótesis."
                    ],
                    "gates": {"holdoutAccess": False},
                    "holdout": {
                        "startDate": seal.get("startDate"),
                        "endDate": seal.get("endDate"),
                        "sealHash": seal.get("sealHash"),
                        "singleAccess": True,
                        "evaluatedOnce": False,
                    },
                    "sampleInsufficient": True,
                    "usedHoldout": False,
                    "holdoutAccessed": False,
                    "integratesAutomatically": False,
                    "activationAllowed": False,
                }
            else:
                opened_families.add(family)
                holdout = evaluate_holdout(
                    corpus,
                    hypothesis,
                    access_token=str(seal["sealHash"]),
                    regime_classifier=_regime_classifier,
                )
        experiment = finalize_experiment(hypothesis, development, holdout)
        records.append(
            {
                "hypothesis": hypothesis,
                "experiment": experiment,
                "experimentSummary": _experiment_summary(experiment),
            }
        )

    decisions = [item["experiment"].get("decision") for item in records]
    validated = [
        item for item in records if item["experiment"].get("status") == "validated_awaiting_ack"
    ]
    functional_closure = {
        "mechanismExecuted": True,
        "stages": [
            "replay_corpus_isolated",
            "diagnosis_059_1",
            "hypotheses_preregistered",
            "development_walk_forward_purged",
            "holdout_single_access",
            "final_dictamen",
        ],
        "corpusKind": "replay",
        "isolatedFromLiveLedger": True,
        "writesLiveLedger": False,
        "writesDatabase": False,
        "activationAllowed": False,
    }
    improvement = {
        "demonstrated": bool(validated),
        "validatedExperiments": len(validated),
        "awaitingHumanAck": len(validated),
        "promotedProfiles": 0,
        "note": (
            "Mejora empírica validada y pendiente de ACK humano; no se promociona automáticamente."
            if validated
            else "Ningún candidato superó todas las puertas; no se rebaja la puerta ni se promociona."
        ),
    }
    artifact: dict[str, Any] = {
        "artifactVersion": "adr059_2_research_cycle_v1",
        "generatedAt": datetime.now(UTC).isoformat(),
        "codeCommit": corpus["codeCommit"],
        "codeTreeHash": _code_tree_hash(),
        "parameterRegistryVersion": PARAMETER_REGISTRY_VERSION,
        "baselineProfile": corpus["baselineProfile"],
        "sourceData": source_meta,
        "corpus": {
            "corpusId": corpus["corpusId"],
            "corpusVersion": corpus["corpusVersion"],
            "corpusKind": corpus["corpusKind"],
            "artifactHash": corpus["artifactHash"],
            "barsHash": corpus["barsHash"],
            "calendarHash": corpus["calendarHash"],
            "construction": corpus["construction"],
            "slices": corpus["slices"],
        },
        "diagnosis": _compact_diagnosis(diagnosis),
        "hypothesisGeneration": {
            "status": generated.get("status"),
            "sample": generated.get("sample"),
            "declaredCandidates": generated.get("declaredCandidates"),
            "declaredByFamily": generated.get("declaredByFamily"),
            "reasons": generated.get("reasons") or [],
        },
        "hypotheses": [item["hypothesis"] for item in records],
        "experiments": [item["experimentSummary"] for item in records],
        "fullExperiments": [item["experiment"] for item in records],
        "holdout": {
            "sealed": seal["sealed"],
            "singleAccess": seal["singleAccess"],
            "startDate": seal["startDate"],
            "endDate": seal["endDate"],
            "sealHash": seal["sealHash"],
            "openedFamilies": sorted(opened_families),
            "embargoBars": seal["embargoBars"],
            "horizonBars": WINDOW_BARS,
        },
        "dictamen": {
            "functionalClosure": functional_closure,
            "improvement": improvement,
            "decisions": {
                "CONFIRMADA": decisions.count("CONFIRMADA"),
                "REFUTADA": decisions.count("REFUTADA"),
                "INCONCLUSA": decisions.count("INCONCLUSA"),
            },
            "overall": (
                "CIERRE_FUNCIONAL_CON_MEJORA_PENDIENTE_DE_ACK"
                if validated
                else "CIERRE_FUNCIONAL_SIN_MEJORA_EMPIRICA_DEMOSTRADA"
            ),
            "humanAckRequired": True,
            "activationAllowed": False,
        },
    }
    hash_payload = {
        key: value for key, value in artifact.items() if key != "generatedAt"
    }
    artifact["artifactHash"] = _canonical_sha256(hash_payload)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACT_PATH.write_text(
        json.dumps(artifact, indent=2, ensure_ascii=False, default=_json_default) + "\n",
        encoding="utf-8",
    )
    _write_dictamen(artifact)
    print(
        json.dumps(
            {
                "corpusId": corpus["corpusId"],
                "corpusArtifactHash": corpus["artifactHash"],
                "diagnosisN": diagnosis.get("n"),
                "hypotheses": len(records),
                "decisions": artifact["dictamen"]["decisions"],
                "overall": artifact["dictamen"]["overall"],
                "artifactHash": artifact["artifactHash"],
                "artifactPath": str(ARTIFACT_PATH),
                "dictamenPath": str(DICTAMEN_PATH),
            },
            indent=2,
        )
    )


def _write_dictamen(artifact: dict[str, Any]) -> None:
    corpus = artifact["corpus"]
    diagnosis = artifact["diagnosis"]
    source = artifact["sourceData"]
    lines = [
        "# ADR-059.2 — Dictamen reproducible del primer ciclo de investigación",
        "",
        f"- Fecha de ejecución: {artifact['generatedAt']}",
        f"- Commit del código: `{artifact['codeCommit']}`",
        f"- Hash del árbol de fuentes (`codeTreeHash`): `{artifact['codeTreeHash']}`",
        "- El `artifactHash` excluye solo `generatedAt`, por lo que dos ejecuciones producen el mismo hash reproducible.",
        f"- Registro de parámetros: `{artifact['parameterRegistryVersion']}`",
        f"- Hash del artefacto: `{artifact['artifactHash']}`",
        f"- Fuente de datos: `{source.get('source')}` (barras reales congeladas en `replay_bars/`, "
        f"sin escrituras en BD ni ledger vivo)",
        f"- Dataset: `{source.get('datasetVersion')}` · corte {source.get('commonEndDate')} · "
        f"descargado {source.get('fetchedAt')}",
        f"- Activos: {', '.join(str(item['instrumentId']) for item in source.get('selectedAssets', []))}",
        f"- Hashes de barras: "
        + ", ".join(
            f"`{item['instrumentId']}`=`{item.get('sha256')}`"
            for item in source.get("selectedAssets", [])
        ),
        "",
        "## Corpus replay aislado",
        "",
        f"- `corpusId`: `{corpus['corpusId']}`",
        f"- `corpusVersion`: `{corpus['corpusVersion']}` · `corpusKind`: `{corpus['corpusKind']}`",
        f"- `artifactHash`: `{corpus['artifactHash']}`",
        f"- `barsHash`: `{corpus['barsHash']}`",
        f"- `calendarHash`: `{corpus['calendarHash']}`",
        f"- Desarrollo: {corpus['slices']['development']['startDate']} → "
        f"{corpus['slices']['development']['endDate']}",
        f"- Hold-out sellado: {artifact['holdout']['startDate']} → "
        f"{artifact['holdout']['endDate']} · embargo {artifact['holdout']['embargoBars']} velas · "
        f"ventana {artifact['holdout']['horizonBars']} velas",
        f"- Sello del hold-out: `{artifact['holdout']['sealHash']}`",
        f"- Familias que abrieron hold-out: {artifact['holdout']['openedFamilies'] or 'ninguna'}",
        f"- Aislamiento del ledger vivo: `writesLiveLedger={corpus['construction']['ledgerIsolation']['writesLiveLedger']}`, "
        f"`foreignKeysToLiveTables={corpus['construction']['ledgerIsolation']['foreignKeysToLiveTables']}`",
        "",
        "## Diagnóstico 059.1 (replay)",
        "",
        f"- N bruto: {diagnosis.get('n')}",
        f"- Fichas cerradas operables: {(diagnosis.get('technical') or {}).get('closedOperable')}",
        f"- Tasa de acierto: {(diagnosis.get('technical') or {}).get('hitRate')}",
        f"- Episodios no solapados: {(diagnosis.get('overlap') or {}).get('nonOverlappingEpisodes')}",
        f"- `artifactHash` del diagnóstico: `{diagnosis.get('artifactHash')}`",
        "",
        "## Hipótesis y experimentos",
        "",
        f"- Estado del motor de hipótesis: `{artifact['hypothesisGeneration']['status']}`",
        f"- Candidatos pre-registrados por familia: {artifact['hypothesisGeneration']['declaredByFamily']}",
        "",
        "| Experimento | Hipótesis | Familia | Desarrollo | Hold-out | Dictamen | Hash |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for exp in artifact["experiments"]:
        lines.append(
            "| `{eid}` | `{hid}` | {fam} | {dev} | {hold} | **{dec}** (`{status}`) | `{hash}` |".format(
                eid=exp.get("experimentId"),
                hid=exp.get("hypothesisId"),
                fam=exp.get("hypothesisFamily"),
                dev=(exp.get("development") or {}).get("status"),
                hold=(exp.get("holdout") or {}).get("status") if exp.get("holdout") else "no abierto",
                dec=exp.get("decision"),
                status=exp.get("status"),
                hash=exp.get("artifactHash"),
            )
        )
    lines.extend(["", "## Motivos de rechazo o bloqueo", ""])
    any_reason = False
    for exp in artifact["experiments"]:
        reasons = list((exp.get("development") or {}).get("reasons") or [])
        hold = exp.get("holdout") or {}
        reasons.extend(list(hold.get("reasons") or []))
        if reasons:
            any_reason = True
            lines.append(f"### `{exp.get('experimentId')}`")
            lines.append("")
            for reason in dict.fromkeys(reasons):
                lines.append(f"- {reason}")
            lines.append("")
    if not any_reason:
        lines.append("Sin motivos de rechazo: el candidato superó todas las puertas.")
        lines.append("")
    lines.extend(
        [
            "## Dictamen",
            "",
            f"- **Cierre funcional**: mecanismo ejecutado de extremo a extremo = "
            f"`{artifact['dictamen']['functionalClosure']['mechanismExecuted']}`; "
            f"escrituras en ledger vivo = `{artifact['dictamen']['functionalClosure']['writesLiveLedger']}`.",
            f"- **Mejora empírica demostrada**: `{artifact['dictamen']['improvement']['demonstrated']}`; "
            f"experimentos validados pendientes de ACK humano = {artifact['dictamen']['improvement']['validatedExperiments']}; "
            f"perfiles promovidos automáticamente = {artifact['dictamen']['improvement']['promotedProfiles']}.",
            f"- **Dictamen global**: `{artifact['dictamen']['overall']}`.",
            "- `activationAllowed=false`: no se activa AUTO/PAPER/LIVE ni se envía ninguna orden.",
            "- Ninguna puerta se rebajó: todos los intentos, incluidas refutaciones, quedan archivados.",
            "",
            "## Reproducción",
            "",
            "```powershell",
            ".\\.venv\\Scripts\\python.exe docs\\engineering\\evidence\\adr059-2-cierre-funcional-2026-12-26\\run_research_cycle.py",
            "```",
            "",
        ]
    )
    DICTAMEN_PATH.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()

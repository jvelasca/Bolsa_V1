"""Campaña empírica preregistrada ADR-059.2.

Separa tres fases por ciclo: prerregistro (sin evaluar), evaluación única
(desarrollo y, solo si procede, hold-out sellado) y dictamen de campaña.
No escribe base de datos, no modifica el ledger vivo, no promociona perfiles
y no activa AUTO/PAPER/LIVE.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from bolsa_analytics.analysis.experiment_v1 import (  # noqa: E402
    EMBARGO_BARS,
    HOLDOUT_FRACTION,
    REPLAY_CORPUS_VERSION,
    WALK_FORWARD_FOLDS,
    WINDOW_BARS,
    build_replay_corpus,
    build_replay_diagnosis,
    evaluate_development,
    evaluate_holdout,
    finalize_experiment,
    hypothesis_preregistration_hash,
    seal_holdout,
)
from bolsa_analytics.analysis.experimental_v1 import (  # noqa: E402
    BASELINE_CONFIG,
    PARAMETER_REGISTRY_VERSION,
)
from bolsa_analytics.indicators.compute import OhlcvBar  # noqa: E402
from bolsa_application.discovery_market_regime import (  # noqa: E402
    MATH_VERSION_MARKET_REGIME_V0,
    NO_REGIME,
    classify_market_regime,
)
from tools.adr059_2_demo_empirical import config as campaign_config  # noqa: E402
from tools.adr059_2_demo_empirical import proposal_policy  # noqa: E402
from tools.adr059_2_demo_empirical.sealing import (  # noqa: E402
    canonical_sha256,
    read_json,
    sealed_hash,
    sha256_file,
    write_json,
)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _protocol_paths(evidence_dir: Path) -> tuple[Path, Path]:
    base = Path(evidence_dir)
    return base / "preregistro-protocolo.md", base / "protocolo-seal.json"


def seal_protocol(evidence_dir: Path | None = None) -> dict[str, Any]:
    base = campaign_config.EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    protocol_doc, seal_path = _protocol_paths(base)
    if not protocol_doc.exists():
        raise FileNotFoundError(f"Falta el protocolo: {protocol_doc}")
    completed = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    protocol_commit = completed.stdout.strip()
    if not protocol_commit:
        raise RuntimeError("No se pudo resolver el commit del protocolo.")
    seal = {
        "campaignVersion": campaign_config.CAMPAIGN_VERSION,
        "protocolVersion": campaign_config.PROTOCOL_VERSION,
        "protocolDocument": protocol_doc.name,
        "protocolSha256": sha256_file(protocol_doc),
        "protocolCommit": protocol_commit,
        "sealedAt": _utc_now(),
    }
    write_json(seal_path, seal)
    return seal


def load_protocol_seal(evidence_dir: Path | None = None) -> dict[str, Any]:
    base = campaign_config.EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    protocol_doc, seal_path = _protocol_paths(base)
    if not seal_path.exists():
        raise FileNotFoundError(f"Falta el sello del protocolo: {seal_path}")
    seal = read_json(seal_path)
    expected = str(seal.get("protocolSha256") or "")
    actual = sha256_file(protocol_doc)
    if not expected or actual != expected:
        raise RuntimeError(
            "El protocolo sellado cambió: "
            f"sha256 actual={actual} != sellado={expected}."
        )
    if not str(seal.get("protocolCommit") or ""):
        raise RuntimeError("El sello no declara protocolCommit.")
    return seal


def _load_cycle_bars(
    evidence_dir: Path,
    cycle: int,
) -> tuple[dict[str, list[OhlcvBar]], dict[str, Any]]:
    spec = campaign_config.cycle_spec(cycle)
    corpus_dir = campaign_config.corpus_dir(cycle, evidence_dir=evidence_dir)
    manifest_path = corpus_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Falta el manifiesto del ciclo {cycle}: {manifest_path}")
    manifest = read_json(manifest_path)
    if int(manifest.get("cycle") or 0) != int(cycle):
        raise RuntimeError("El manifiesto no corresponde al ciclo solicitado.")
    if str(manifest.get("cutoff") or "") != str(spec["cutoff"]):
        raise RuntimeError("El corte del manifiesto no coincide con el protocolo.")
    bars: dict[str, list[OhlcvBar]] = {}
    selected: list[dict[str, Any]] = []
    for asset in manifest.get("assets") or []:
        symbol = str(asset["symbol"])
        csv_path = corpus_dir / str(asset["file"])
        if not csv_path.exists():
            raise FileNotFoundError(f"Falta CSV de barras: {csv_path}")
        digest = sha256_file(csv_path)
        if digest != asset.get("sha256"):
            raise RuntimeError(
                f"Hash de barras no coincide para {symbol}: {digest} != {asset.get('sha256')}"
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
            raise RuntimeError(f"Serie vacía para {symbol}")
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
    if sorted(bars) != sorted(spec["assets"]):
        raise RuntimeError(
            f"Activos del manifiesto {sorted(bars)} != protocolo {sorted(spec['assets'])}"
        )
    source_meta = {
        "cycle": int(cycle),
        "cutoff": str(spec["cutoff"]),
        "datasetVersion": manifest.get("datasetVersion"),
        "source": manifest.get("source"),
        "sourceUrlTemplate": manifest.get("sourceUrlTemplate"),
        "fetchedAt": manifest.get("fetchedAt"),
        "closedBeforeDate": manifest.get("closedBeforeDate"),
        "barsPerAsset": manifest.get("barsPerAsset"),
        "commonStartDate": manifest.get("commonStartDate"),
        "commonEndDate": manifest.get("commonEndDate"),
        "calendarHash": manifest.get("calendarHash"),
        "selectedAssets": selected,
        "liveDatabaseTouched": False,
    }
    return bars, source_meta


def _calendar_hash(bars: dict[str, list[OhlcvBar]]) -> str:
    dates = sorted({bar.timestamp[:10] for series in bars.values() for bar in series})
    return canonical_sha256({"sessions": dates, "rule": "closed_bars_union_v1"})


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


def _build_corpus(
    evidence_dir: Path,
    cycle: int,
    protocol_commit: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    bars, source_meta = _load_cycle_bars(evidence_dir, cycle)
    corpus = build_replay_corpus(
        bars,
        corpus_version=REPLAY_CORPUS_VERSION,
        code_commit=protocol_commit,
        calendar_hash=_calendar_hash(bars),
        baseline_profile=BASELINE_CONFIG,
        holdout_fraction=HOLDOUT_FRACTION,
        embargo_bars=EMBARGO_BARS,
        walk_forward_folds=WALK_FORWARD_FOLDS,
    )
    return corpus, source_meta


def _strip_heavy_fields(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _strip_heavy_fields(item)
            for key, item in value.items()
            if key not in {"cardIds", "episodeCardIds", "trace"}
        }
    if isinstance(value, list):
        return [_strip_heavy_fields(item) for item in value]
    return value


def _compact_diagnosis(diagnosis: dict[str, Any]) -> dict[str, Any]:
    compact: dict[str, Any] = {
        "diagnosisVersion": diagnosis.get("diagnosisVersion"),
        "feedVersion": diagnosis.get("feedVersion"),
        "diagnosisAsOf": diagnosis.get("diagnosisAsOf"),
        "n": diagnosis.get("n"),
        "excludedFutureCards": diagnosis.get("excludedFutureCards"),
        "coverage": diagnosis.get("coverage"),
        "roles": diagnosis.get("roles"),
        "technical": _strip_heavy_fields(diagnosis.get("technical") or {}),
        "overlap": _strip_heavy_fields(diagnosis.get("overlap") or {}),
        "byInstrument": _strip_heavy_fields(diagnosis.get("byInstrument") or {}),
        "byDirection": _strip_heavy_fields(diagnosis.get("byDirection") or {}),
        "byRegime": _strip_heavy_fields(diagnosis.get("byRegime") or {}),
        "byFamily": _strip_heavy_fields(diagnosis.get("byFamily") or {}),
        "corpusKind": diagnosis.get("corpusKind"),
        "corpusId": diagnosis.get("corpusId"),
        "corpusArtifactHash": diagnosis.get("corpusArtifactHash"),
        "feedCoverage": diagnosis.get("feedCoverage"),
        "replayCountsSeparate": diagnosis.get("replayCountsSeparate"),
        "artifactHash": diagnosis.get("artifactHash"),
    }
    return compact


def _corpus_summary(corpus: dict[str, Any]) -> dict[str, Any]:
    slices = corpus.get("slices") or {}
    return {
        "corpusId": corpus.get("corpusId"),
        "corpusVersion": corpus.get("corpusVersion"),
        "corpusKind": corpus.get("corpusKind"),
        "codeCommit": corpus.get("codeCommit"),
        "artifactHash": corpus.get("artifactHash"),
        "barsHash": corpus.get("barsHash"),
        "calendarHash": corpus.get("calendarHash"),
        "baselineProfile": corpus.get("baselineProfile"),
        "parameterRegistryVersion": PARAMETER_REGISTRY_VERSION,
        "construction": corpus.get("construction"),
        "development": slices.get("development"),
        "walkForward": slices.get("walkForward"),
        "holdout": slices.get("holdout"),
    }


def _cycle_result_path(evidence_dir: Path, cycle: int) -> Path:
    return campaign_config.cycle_evidence_dir(cycle, evidence_dir=evidence_dir) / "resultado.json"


def _cycle_prereg_path(evidence_dir: Path, cycle: int) -> Path:
    return campaign_config.cycle_evidence_dir(cycle, evidence_dir=evidence_dir) / "preregistro.json"


def carried_candidates(
    evidence_dir: Path,
    before_cycle: int,
) -> tuple[dict[str, Any], ...]:
    """Configuraciones confirmadas en ciclos previos y no refutadas después."""
    by_config: dict[str, dict[str, Any]] = {}
    for item in campaign_config.CYCLES:
        cycle = int(item["cycle"])
        if cycle >= int(before_cycle):
            break
        result_path = _cycle_result_path(evidence_dir, cycle)
        if not result_path.exists():
            continue
        result = read_json(result_path)
        for exp in result.get("experiments") or []:
            config_hash = str(exp.get("candidateConfigHash") or "")
            config = exp.get("candidateConfig")
            if not config_hash or not isinstance(config, dict):
                continue
            record = by_config.setdefault(
                config_hash,
                {
                    "candidateConfigHash": config_hash,
                    "candidateConfig": config,
                    "hypothesisFamily": exp.get("hypothesisFamily"),
                    "confirmedCycles": [],
                    "refuted": False,
                    "lastSource": None,
                },
            )
            if exp.get("decision") == "CONFIRMADA":
                record["confirmedCycles"].append(cycle)
                holdout = exp.get("holdout") or {}
                source_block = holdout.get("candidate") or (exp.get("development") or {}).get(
                    "candidate"
                ) or {}
                record["lastSource"] = {
                    "sourceCycle": cycle,
                    "sourceHitRate": source_block.get("hitRate"),
                    "sourceClosedOperable": source_block.get("closedOperable"),
                    "sourceEpisodes": source_block.get("nonOverlappingEpisodes"),
                }
            elif exp.get("decision") == "REFUTADA":
                record["refuted"] = True
    carried: list[dict[str, Any]] = []
    for config_hash in sorted(by_config):
        record = by_config[config_hash]
        if record["refuted"] or not record["confirmedCycles"]:
            continue
        source = record["lastSource"] or {}
        carried.append(
            {
                "candidateConfig": record["candidateConfig"],
                "candidateConfigHash": config_hash,
                "hypothesisFamily": record["hypothesisFamily"],
                "sourceCycle": source.get("sourceCycle") or record["confirmedCycles"][-1],
                "sourceHitRate": source.get("sourceHitRate"),
                "sourceClosedOperable": source.get("sourceClosedOperable"),
                "sourceEpisodes": source.get("sourceEpisodes"),
                "confirmedCycles": list(record["confirmedCycles"]),
            }
        )
    return tuple(carried)


def preregister_cycle(
    evidence_dir: Path | None = None,
    cycle: int = 1,
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    base = campaign_config.EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    seal = load_protocol_seal(base)
    spec = campaign_config.cycle_spec(cycle)
    protocol_commit = str(seal["protocolCommit"])
    corpus, source_meta = _build_corpus(base, cycle, protocol_commit)
    diagnosis = build_replay_diagnosis(
        corpus,
        regime_classifier=_regime_classifier,
    )
    carried = carried_candidates(base, cycle)
    hypothesis_generation = proposal_policy.build_hypotheses_for_cycle(
        diagnosis,
        corpus,
        cycle=cycle,
        carried=carried,
        max_candidates=campaign_config.MAX_CANDIDATES_PER_CYCLE,
    )
    payload: dict[str, Any] = {
        "campaignVersion": campaign_config.CAMPAIGN_VERSION,
        "protocolVersion": campaign_config.PROTOCOL_VERSION,
        "protocolSha256": seal["protocolSha256"],
        "protocolCommit": protocol_commit,
        "policyVersion": campaign_config.POLICY_VERSION,
        "cycle": int(cycle),
        "cutoff": str(spec["cutoff"]),
        "assets": list(spec["assets"]),
        "generatedAt": generated_at or _utc_now(),
        "sourceData": source_meta,
        "corpus": _corpus_summary(corpus),
        "diagnosis": _compact_diagnosis(diagnosis),
        "carriedCandidates": list(carried),
        "hypothesisGeneration": hypothesis_generation,
        "hypotheses": hypothesis_generation.get("hypotheses") or [],
    }
    digest = sealed_hash(payload, extra_excluded=("preregistrationHash",))
    payload["preregistrationHash"] = digest
    target = _cycle_prereg_path(base, cycle)
    if target.exists():
        existing = read_json(target)
        if existing.get("preregistrationHash") != digest:
            raise RuntimeError(
                "El prerregistro existente no coincide con el recalculado; "
                "no se sobrescribe evidencia sellada."
            )
        return existing
    write_json(target, payload)
    return payload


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
        "candidateConfigHash": experiment.get("candidateConfigHash"),
        "baselineConfig": experiment.get("baselineConfig"),
        "baselineConfigHash": experiment.get("baselineConfigHash"),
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


def _blocked_holdout(seal: dict[str, Any]) -> dict[str, Any]:
    return {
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


def evaluate_cycle(
    evidence_dir: Path | None = None,
    cycle: int = 1,
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    base = campaign_config.EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    prereg_path = _cycle_prereg_path(base, cycle)
    result_path = _cycle_result_path(base, cycle)
    if not prereg_path.exists():
        raise FileNotFoundError(f"Falta el prerregistro del ciclo {cycle}: {prereg_path}")
    if result_path.exists():
        raise RuntimeError(
            "El resultado del ciclo ya existe; el hold-out no se reabre ni se reevalúa."
        )
    prereg = read_json(prereg_path)
    if sealed_hash(prereg, extra_excluded=("preregistrationHash",)) != prereg.get(
        "preregistrationHash"
    ):
        raise RuntimeError("El prerregistro no supera la verificación de integridad.")
    seal_protocol_doc = load_protocol_seal(base)
    if str(prereg.get("protocolSha256")) != str(seal_protocol_doc.get("protocolSha256")):
        raise RuntimeError("El prerregistro no corresponde al protocolo sellado.")
    if int(prereg.get("cycle") or 0) != int(cycle):
        raise RuntimeError("El prerregistro no corresponde al ciclo solicitado.")
    protocol_commit = str(prereg.get("protocolCommit") or "")
    corpus, _source_meta = _build_corpus(base, cycle, protocol_commit)
    if corpus.get("artifactHash") != (prereg.get("corpus") or {}).get("artifactHash"):
        raise RuntimeError("El corpus reconstruido no coincide con el prerregistro.")
    diagnosis = build_replay_diagnosis(
        corpus,
        regime_classifier=_regime_classifier,
    )
    if diagnosis.get("artifactHash") != (prereg.get("diagnosis") or {}).get("artifactHash"):
        raise RuntimeError("El diagnóstico reconstruido no coincide con el prerregistro.")
    hypotheses = list(prereg.get("hypotheses") or [])
    for hypothesis in hypotheses:
        if hypothesis_preregistration_hash(hypothesis) != hypothesis.get("preregistrationHash"):
            raise RuntimeError("Hash de hipótesis alterado respecto al prerregistro.")

    seal = seal_holdout(corpus)
    opened_families: set[str] = set()
    records: list[dict[str, Any]] = []
    for hypothesis in hypotheses:
        development = evaluate_development(
            corpus,
            hypothesis,
            regime_classifier=_regime_classifier,
        )
        holdout: dict[str, Any] | None = None
        if development.get("status") == "ready_for_holdout":
            family = str(hypothesis.get("family") or "unknown")
            if family in opened_families:
                holdout = _blocked_holdout(seal)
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
        item
        for item in records
        if item["experiment"].get("status") == "validated_awaiting_ack"
    ]
    result: dict[str, Any] = {
        "campaignVersion": campaign_config.CAMPAIGN_VERSION,
        "protocolVersion": campaign_config.PROTOCOL_VERSION,
        "protocolSha256": prereg.get("protocolSha256"),
        "protocolCommit": protocol_commit,
        "policyVersion": campaign_config.POLICY_VERSION,
        "cycle": int(cycle),
        "cutoff": prereg.get("cutoff"),
        "generatedAt": generated_at or _utc_now(),
        "preregistrationHash": prereg.get("preregistrationHash"),
        "corpus": prereg.get("corpus"),
        "diagnosis": prereg.get("diagnosis"),
        "hypothesisGeneration": prereg.get("hypothesisGeneration"),
        "hypotheses": hypotheses,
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
            "decisions": {
                "CONFIRMADA": decisions.count("CONFIRMADA"),
                "REFUTADA": decisions.count("REFUTADA"),
                "INCONCLUSA": decisions.count("INCONCLUSA"),
            },
            "validatedAwaitingAck": len(validated),
            "promotedProfiles": 0,
            "ackEmitted": 0,
            "requiresHumanAck": True,
            "integratesAutomatically": False,
            "activationAllowed": False,
            "overall": (
                "CICLO_CON_MEJORA_PENDIENTE_DE_ACK"
                if validated
                else "CICLO_SIN_MEJORA_EMPIRICA_DEMOSTRADA"
            ),
            "note": (
                "Mejora empírica validada en este ciclo y pendiente de ACK humano; "
                "no se promociona automáticamente."
                if validated
                else "Ningún candidato superó todas las puertas; no se rebaja la puerta "
                "ni se promociona."
            ),
        },
    }
    result["artifactHash"] = sealed_hash(result)
    result_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(result_path, result)
    _write_cycle_dictamen(result_path.parent / f"dictamen-ciclo-{cycle}.md", result)
    return result


def _write_cycle_dictamen(path: Path, result: dict[str, Any]) -> None:
    corpus = result.get("corpus") or {}
    diagnosis = result.get("diagnosis") or {}
    holdout = result.get("holdout") or {}
    lines = [
        f"# ADR-059.2 — Dictamen reproducible del ciclo {result.get('cycle')}",
        "",
        f"- Fecha de ejecución: {result.get('generatedAt')}",
        f"- Corte del ciclo: {result.get('cutoff')}",
        f"- Commit del protocolo: `{result.get('protocolCommit')}`",
        f"- Hash del protocolo: `{result.get('protocolSha256')}`",
        f"- Hash del prerregistro: `{result.get('preregistrationHash')}`",
        f"- Hash del artefacto del ciclo: `{result.get('artifactHash')}`",
        f"- Activos: {', '.join(str(item) for item in ((corpus.get('construction') or {}).get('assets') or []))}",
        "",
        "## Corpus replay aislado",
        "",
        f"- `corpusId`: `{corpus.get('corpusId')}`",
        f"- `artifactHash`: `{corpus.get('artifactHash')}`",
        f"- `barsHash`: `{corpus.get('barsHash')}`",
        f"- `calendarHash`: `{corpus.get('calendarHash')}`",
        f"- Desarrollo: {(corpus.get('development') or {}).get('startDate')} → "
        f"{(corpus.get('development') or {}).get('endDate')}",
        f"- Hold-out sellado: {holdout.get('startDate')} → {holdout.get('endDate')} · "
        f"embargo {holdout.get('embargoBars')} velas · ventana {holdout.get('horizonBars')} velas",
        f"- Sello del hold-out: `{holdout.get('sealHash')}`",
        f"- Familias que abrieron hold-out: {holdout.get('openedFamilies') or 'ninguna'}",
        "",
        "## Diagnóstico 059.1 (solo desarrollo)",
        "",
        f"- N bruto: {diagnosis.get('n')}",
        f"- Fichas cerradas operables: {(diagnosis.get('technical') or {}).get('closedOperable')}",
        f"- Tasa de acierto: {(diagnosis.get('technical') or {}).get('hitRate')}",
        f"- Episodios no solapados: {(diagnosis.get('overlap') or {}).get('nonOverlappingEpisodes')}",
        f"- `artifactHash` del diagnóstico: `{diagnosis.get('artifactHash')}`",
        "",
        "## Hipótesis y experimentos",
        "",
        "| Experimento | Hipótesis | Familia | Desarrollo | Hold-out | Dictamen | Hash |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for exp in result.get("experiments") or []:
        hold_summary = exp.get("holdout") or {}
        lines.append(
            "| `{eid}` | `{hid}` | {fam} | {dev} | {hold} | **{dec}** (`{status}`) | `{hash}` |".format(
                eid=exp.get("experimentId"),
                hid=exp.get("hypothesisId"),
                fam=exp.get("hypothesisFamily"),
                dev=(exp.get("development") or {}).get("status"),
                hold=hold_summary.get("status") if hold_summary else "no abierto",
                dec=exp.get("decision"),
                status=exp.get("status"),
                hash=exp.get("artifactHash"),
            )
        )
    lines.extend(["", "## Motivos de rechazo o bloqueo", ""])
    any_reason = False
    for exp in result.get("experiments") or []:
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
    dictamen = result.get("dictamen") or {}
    lines.extend(
        [
            "## Dictamen del ciclo",
            "",
            f"- Decisiones: {dictamen.get('decisions')}",
            f"- Experimentos validados pendientes de ACK humano: {dictamen.get('validatedAwaitingAck')}",
            f"- Perfiles promovidos: {dictamen.get('promotedProfiles')}",
            f"- Dictamen global: `{dictamen.get('overall')}`",
            "- `activationAllowed=false`: no se activa AUTO/PAPER/LIVE ni se envía ninguna orden.",
            "- Ninguna puerta se rebajó: todos los intentos quedan archivados.",
            "",
            "## Reproducción",
            "",
            "```powershell",
            ".\\.venv\\Scripts\\python.exe tools\\adr059_2_demo_empirical\\campaign.py evaluate --cycle "
            f"{result.get('cycle')}",
            "```",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def build_campaign_dictamen(
    cycle_results: list[dict[str, Any]],
    *,
    generated_at: str | None = None,
    protocol_sha256: str | None = None,
    protocol_commit: str | None = None,
) -> dict[str, Any]:
    sorted_results = sorted(cycle_results, key=lambda item: int(item.get("cycle") or 0))
    entries: list[dict[str, Any]] = []
    configs: dict[str, dict[str, Any]] = {}
    cycle_summaries: list[dict[str, Any]] = []
    total_decisions = {"CONFIRMADA": 0, "REFUTADA": 0, "INCONCLUSA": 0}
    for result in sorted_results:
        cycle = int(result.get("cycle") or 0)
        cycle_decisions = {"CONFIRMADA": 0, "REFUTADA": 0, "INCONCLUSA": 0}
        for exp in result.get("experiments") or []:
            decision = str(exp.get("decision") or "")
            if decision in cycle_decisions:
                cycle_decisions[decision] += 1
                total_decisions[decision] += 1
            config_hash = str(exp.get("candidateConfigHash") or "")
            config = exp.get("candidateConfig") or {}
            gates = exp.get("development") or {}
            holdout = exp.get("holdout") or {}
            failed_gates = sorted(
                key
                for key, value in (gates.get("gates") or {}).items()
                if value is not True
            )
            if holdout:
                failed_gates.extend(
                    sorted(
                        key
                        for key, value in (holdout.get("gates") or {}).items()
                        if value is not True and key not in failed_gates
                    )
                )
            entry = {
                "cycle": cycle,
                "experimentId": exp.get("experimentId"),
                "hypothesisId": exp.get("hypothesisId"),
                "hypothesisFamily": exp.get("hypothesisFamily"),
                "candidateConfigHash": config_hash,
                "candidateConfig": config,
                "decision": decision,
                "status": exp.get("status"),
                "ackEligible": bool(exp.get("ackEligible")),
                "holdoutAccessed": bool(holdout),
                "failedGates": failed_gates,
                "reasons": list(
                    dict.fromkeys(
                        list((exp.get("development") or {}).get("reasons") or [])
                        + list((holdout or {}).get("reasons") or [])
                    )
                ),
                "artifactHash": exp.get("artifactHash"),
            }
            entries.append(entry)
            if config_hash:
                record = configs.setdefault(
                    config_hash,
                    {
                        "candidateConfigHash": config_hash,
                        "candidateConfig": config,
                        "evaluations": [],
                    },
                )
                record["evaluations"].append(
                    {
                        "cycle": cycle,
                        "experimentId": exp.get("experimentId"),
                        "decision": decision,
                        "status": exp.get("status"),
                        "holdoutAccessed": bool(holdout),
                    }
                )
        cycle_summaries.append(
            {
                "cycle": cycle,
                "cutoff": result.get("cutoff"),
                "corpusId": (result.get("corpus") or {}).get("corpusId"),
                "corpusArtifactHash": (result.get("corpus") or {}).get("artifactHash"),
                "preregistrationHash": result.get("preregistrationHash"),
                "artifactHash": result.get("artifactHash"),
                "decisions": cycle_decisions,
                "experiments": len(result.get("experiments") or []),
                "holdoutOpenedFamilies": (result.get("holdout") or {}).get(
                    "openedFamilies"
                )
                or [],
            }
        )
    config_verdicts: list[dict[str, Any]] = []
    for config_hash in sorted(configs):
        record = configs[config_hash]
        evals = record["evaluations"]
        confirmed = [item["cycle"] for item in evals if item["decision"] == "CONFIRMADA"]
        refuted = [item["cycle"] for item in evals if item["decision"] == "REFUTADA"]
        inconclusive = [
            item["cycle"] for item in evals if item["decision"] == "INCONCLUSA"
        ]
        if refuted:
            status = "NO_DEMOSTRADA"
            reason = "La configuración fue refutada en al menos un ciclo evaluado."
        elif len(confirmed) >= 2:
            status = "DEMOSTRADA_GENERALIZABLE"
            reason = (
                "La misma configuración fue CONFIRMADA en al menos dos ciclos "
                "independientes y no fue refutada en ningún ciclo evaluado."
            )
        elif len(confirmed) == 1:
            status = "PARCIAL_EN_UN_CICLO_NO_GENERALIZABLE"
            reason = (
                "La configuración fue CONFIRMADA en un solo ciclo; la regla "
                "preregistrada exige al menos dos ciclos independientes."
            )
        else:
            status = "NO_DEMOSTRADA"
            reason = "La configuración no fue confirmada en ningún ciclo evaluado."
        config_verdicts.append(
            {
                "candidateConfigHash": config_hash,
                "candidateConfig": record["candidateConfig"],
                "confirmedCycles": confirmed,
                "refutedCycles": refuted,
                "inconclusiveCycles": inconclusive,
                "evaluations": evals,
                "status": status,
                "reason": reason,
            }
        )
    if any(item["status"] == "DEMOSTRADA_GENERALIZABLE" for item in config_verdicts):
        verdict = "MEJORA_EMPIRICA_DEMOSTRADA_GENERALIZABLE"
        demonstrated = True
        verdict_reason = (
            "Al menos una configuración cumple la regla preregistrada de dos ciclos "
            "independientes confirmados sin refutación."
        )
    elif any(
        item["status"] == "PARCIAL_EN_UN_CICLO_NO_GENERALIZABLE"
        for item in config_verdicts
    ):
        verdict = "MEJORA_PARCIAL_EN_UN_CICLO_NO_GENERALIZABLE"
        demonstrated = False
        verdict_reason = (
            "Hay confirmación en un solo ciclo; no se declara mejora empírica "
            "generalizable ni se promociona ningún perfil."
        )
    else:
        verdict = "MEJORA_EMPIRICA_NO_DEMOSTRADA"
        demonstrated = False
        verdict_reason = (
            "Ninguna configuración cumple la regla preregistrada de mejora "
            "generalizable; todos los intentos quedan archivados."
        )
    payload: dict[str, Any] = {
        "campaignVersion": campaign_config.CAMPAIGN_VERSION,
        "protocolVersion": campaign_config.PROTOCOL_VERSION,
        "protocolSha256": protocol_sha256,
        "protocolCommit": protocol_commit,
        "generatedAt": generated_at or _utc_now(),
        "cycles": cycle_summaries,
        "totalExperiments": len(entries),
        "totalHypotheses": sum(
            int(item.get("experiments") or 0) for item in cycle_summaries
        ),
        "decisions": total_decisions,
        "experiments": entries,
        "configVerdicts": config_verdicts,
        "dictamen": {
            "verdict": verdict,
            "improvementDemonstrated": demonstrated,
            "reason": verdict_reason,
            "rule": (
                "DEMOSTRADA solo si la misma candidateConfigHash obtiene CONFIRMADA "
                "en al menos dos ciclos independientes y no es REFUTADA en ningún "
                "ciclo donde se preregistró y evaluó."
            ),
            "promotionPerformed": False,
            "profilesPromoted": 0,
            "ackEmitted": 0,
            "requiresHumanAckForPromotion": True,
            "activationAllowed": False,
            "functionalClosureReevaluated": False,
            "functionalClosureStatus": (
                "7 PASS · 0 PARTIAL · 0 FAIL — cierre funcional previo, no "
                "recalificado en esta campaña"
            ),
        },
        "governance": {
            "mainTouched": False,
            "tagsMoved": False,
            "liveLedgerWrites": False,
            "frozenEvidenceTouched": False,
            "frozenEngineTouched": False,
            "profilesPromoted": 0,
            "activationAllowed": False,
            "autoPaperLiveEnabled": False,
        },
    }
    payload["artifactHash"] = sealed_hash(payload)
    return payload


def _write_campaign_dictamen(path: Path, payload: dict[str, Any]) -> None:
    dictamen = payload.get("dictamen") or {}
    lines = [
        "# ADR-059.2 — Dictamen de la campaña empírica de veracidad",
        "",
        f"- Fecha de ejecución: {payload.get('generatedAt')}",
        f"- Versión de campaña: `{payload.get('campaignVersion')}`",
        f"- Hash del artefacto de campaña: `{payload.get('artifactHash')}`",
        f"- Veredicto: **{dictamen.get('verdict')}**",
        f"- Mejora empírica demostrada: `{dictamen.get('improvementDemonstrated')}`",
        f"- Regla preregistrada: {dictamen.get('rule')}",
        f"- Motivo: {dictamen.get('reason')}",
        "",
        "## Ciclos independientes",
        "",
        "| Ciclo | Corte | Corpus | Experimentos | CONFIRMADA | REFUTADA | INCONCLUSA | Hold-out abierto |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for cycle in payload.get("cycles") or []:
        decisions = cycle.get("decisions") or {}
        lines.append(
            f"| {cycle.get('cycle')} | {cycle.get('cutoff')} | `{cycle.get('corpusId')}` | "
            f"{cycle.get('experiments')} | {decisions.get('CONFIRMADA', 0)} | "
            f"{decisions.get('REFUTADA', 0)} | {decisions.get('INCONCLUSA', 0)} | "
            f"{', '.join(cycle.get('holdoutOpenedFamilies') or []) or 'ninguna'} |"
        )
    lines.extend(
        [
            "",
            "## Experimentos",
            "",
            "| Ciclo | Experimento | Familia | Dictamen | Estado | Hold-out |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for exp in payload.get("experiments") or []:
        lines.append(
            f"| {exp.get('cycle')} | `{exp.get('experimentId')}` | "
            f"{exp.get('hypothesisFamily')} | {exp.get('decision')} | "
            f"`{exp.get('status')}` | {'sí' if exp.get('holdoutAccessed') else 'no'} |"
        )
    lines.extend(
        [
            "",
            "## Veredicto por configuración candidata",
            "",
            "| `candidateConfigHash` | Confirmados | Refutados | Inconclusos | Estado |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for item in payload.get("configVerdicts") or []:
        lines.append(
            f"| `{str(item.get('candidateConfigHash'))[:16]}` | "
            f"{item.get('confirmedCycles') or '—'} | {item.get('refutedCycles') or '—'} | "
            f"{item.get('inconclusiveCycles') or '—'} | {item.get('status')} |"
        )
    lines.extend(
        [
            "",
            "## Separación de estados",
            "",
            "- **Cierre funcional ADR-059.2:** 7 PASS · 0 PARTIAL · 0 FAIL (previo, no recalificado).",
            f"- **Mejora empírica:** {dictamen.get('verdict')}.",
            "- **Promoción de perfiles:** no realizada; 0 ACK emitidos; `activationAllowed=false`.",
            "",
            "## Gobernanza",
            "",
            "- `main` sin tocar; tags inmutables; ledger vivo sin escrituras.",
            "- Corpus congelado y expedientes históricos sin modificar.",
            "- AUTO/PAPER/LIVE deshabilitados; sin órdenes ni dinero real.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def finalize_campaign(
    evidence_dir: Path | None = None,
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    base = campaign_config.EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    seal = load_protocol_seal(base)
    cycle_results: list[dict[str, Any]] = []
    for spec in campaign_config.CYCLES:
        cycle = int(spec["cycle"])
        result_path = _cycle_result_path(base, cycle)
        prereg_path = _cycle_prereg_path(base, cycle)
        if not result_path.exists() or not prereg_path.exists():
            raise FileNotFoundError(
                f"Faltan evidencia sellada del ciclo {cycle}: {result_path}"
            )
        prereg = read_json(prereg_path)
        result = read_json(result_path)
        if sealed_hash(prereg, extra_excluded=("preregistrationHash",)) != prereg.get(
            "preregistrationHash"
        ):
            raise RuntimeError(f"Prerregistro del ciclo {cycle} alterado.")
        if sealed_hash(result) != result.get("artifactHash"):
            raise RuntimeError(f"Resultado del ciclo {cycle} alterado.")
        if result.get("preregistrationHash") != prereg.get("preregistrationHash"):
            raise RuntimeError(f"Ciclo {cycle}: resultado no corresponde al prerregistro.")
        cycle_results.append(result)
    payload = build_campaign_dictamen(
        cycle_results,
        generated_at=generated_at,
        protocol_sha256=str(seal["protocolSha256"]),
        protocol_commit=str(seal["protocolCommit"]),
    )
    write_json(base / "dictamen-campana.json", payload)
    _write_campaign_dictamen(base / "dictamen-campana.md", payload)
    return payload


def verify_reproducibility(evidence_dir: Path | None = None) -> dict[str, Any]:
    """Recalcula prerregistros y desarrollo sin reabrir ningún hold-out."""
    base = campaign_config.EVIDENCE_DIR if evidence_dir is None else Path(evidence_dir)
    seal = load_protocol_seal(base)
    report: dict[str, Any] = {"cycles": [], "holdoutReopened": False}
    all_ok = True
    cycle_results: list[dict[str, Any]] = []
    for spec in campaign_config.CYCLES:
        cycle = int(spec["cycle"])
        prereg = read_json(_cycle_prereg_path(base, cycle))
        result = read_json(_cycle_result_path(base, cycle))
        cycle_results.append(result)
        protocol_commit = str(prereg.get("protocolCommit") or "")
        if protocol_commit != str(seal.get("protocolCommit")):
            all_ok = False
            raise RuntimeError(f"Ciclo {cycle}: protocolCommit distinto del sellado.")
        corpus, _meta = _build_corpus(base, cycle, protocol_commit)
        diagnosis = build_replay_diagnosis(corpus, regime_classifier=_regime_classifier)
        prereg_hash = sealed_hash(prereg, extra_excluded=("preregistrationHash",))
        development_hashes_ok = True
        stored_by_hypothesis = {
            exp.get("hypothesisId"): exp for exp in result.get("fullExperiments") or []
        }
        for hypothesis in prereg.get("hypotheses") or []:
            stored = stored_by_hypothesis.get(hypothesis.get("hypothesisId"))
            if not stored:
                development_hashes_ok = False
                continue
            recomputed = evaluate_development(
                corpus,
                hypothesis,
                regime_classifier=_regime_classifier,
            )
            if recomputed.get("artifactHash") != (stored.get("development") or {}).get(
                "artifactHash"
            ):
                development_hashes_ok = False
        cycle_ok = (
            prereg_hash == prereg.get("preregistrationHash")
            and (result.get("corpus") or {}).get("artifactHash") == corpus.get("artifactHash")
            and (result.get("diagnosis") or {}).get("artifactHash")
            == diagnosis.get("artifactHash")
            and development_hashes_ok
        )
        all_ok = all_ok and cycle_ok
        report["cycles"].append(
            {
                "cycle": cycle,
                "preregistrationHash": prereg.get("preregistrationHash"),
                "corpusArtifactHash": corpus.get("artifactHash"),
                "diagnosisArtifactHash": diagnosis.get("artifactHash"),
                "developmentHashesOk": development_hashes_ok,
                "ok": cycle_ok,
                "holdoutOpenedFamilies": (result.get("holdout") or {}).get(
                    "openedFamilies"
                )
                or [],
            }
        )
    dictamen_path = base / "dictamen-campana.json"
    if dictamen_path.exists():
        stored_dictamen = read_json(dictamen_path)
        rebuilt = build_campaign_dictamen(
            cycle_results,
            protocol_sha256=str(seal.get("protocolSha256")),
            protocol_commit=str(seal.get("protocolCommit")),
        )
        report["campaignDictamenHashMatches"] = (
            rebuilt.get("artifactHash") == stored_dictamen.get("artifactHash")
        )
        all_ok = all_ok and bool(report["campaignDictamenHashMatches"])
    else:
        report["campaignDictamenHashMatches"] = False
        all_ok = False
    report["ok"] = all_ok
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Campaña empírica ADR-059.2")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("seal-protocol")
    prereg_parser = subparsers.add_parser("preregister")
    prereg_parser.add_argument("--cycle", type=int, required=True)
    eval_parser = subparsers.add_parser("evaluate")
    eval_parser.add_argument("--cycle", type=int, required=True)
    subparsers.add_parser("finalize")
    subparsers.add_parser("verify-repro")
    args = parser.parse_args(argv)
    if args.command == "seal-protocol":
        print(json.dumps(seal_protocol(), indent=2, ensure_ascii=False))
    elif args.command == "preregister":
        payload = preregister_cycle(cycle=args.cycle)
        print(
            json.dumps(
                {
                    "cycle": payload.get("cycle"),
                    "preregistrationHash": payload.get("preregistrationHash"),
                    "corpusId": (payload.get("corpus") or {}).get("corpusId"),
                    "hypotheses": len(payload.get("hypotheses") or []),
                    "status": (payload.get("hypothesisGeneration") or {}).get("status"),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    elif args.command == "evaluate":
        payload = evaluate_cycle(cycle=args.cycle)
        print(
            json.dumps(
                {
                    "cycle": payload.get("cycle"),
                    "artifactHash": payload.get("artifactHash"),
                    "decisions": (payload.get("dictamen") or {}).get("decisions"),
                    "overall": (payload.get("dictamen") or {}).get("overall"),
                    "holdoutOpenedFamilies": (payload.get("holdout") or {}).get(
                        "openedFamilies"
                    ),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    elif args.command == "finalize":
        payload = finalize_campaign()
        print(
            json.dumps(
                {
                    "artifactHash": payload.get("artifactHash"),
                    "verdict": (payload.get("dictamen") or {}).get("verdict"),
                    "decisions": payload.get("decisions"),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    elif args.command == "verify-repro":
        report = verify_reproducibility()
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if not report.get("ok"):
            raise SystemExit(1)


if __name__ == "__main__":
    main()

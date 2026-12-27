#!/usr/bin/env python3
"""Reauditoria independiente de solo lectura ADR-059.2 (7 puntos del dictamen).

No modifica el repositorio. Recalcula hashes desde los CSV congelados,
reconstruye el corpus, verifica los conteos 483 -> 284 -> 24 con su propio
algoritmo de no solapamiento, prueba casos negativos de las puertas, audita
estaticamente panel/API/fundamental y el aislamiento del ledger.

Uso:
    .\\.venv\\Scripts\\python.exe tools\\adr059_2_reaudit.py
"""

from __future__ import annotations

import ast
import csv
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/engineering/evidence/adr059-2-cierre-funcional-2026-12-26"
ARTIFACT_PATH = EVIDENCE / "ciclo-investigacion-adr059-2.json"
MANIFEST_PATH = EVIDENCE / "replay_bars_manifest.json"
BARS_DIR = EVIDENCE / "replay_bars"
CYCLE_SCRIPT = EVIDENCE / "run_research_cycle.py"

TSX = ROOT / "apps/web/src/features/trading/technical-analysis-card.tsx"
SERVICE = ROOT / "packages/py/application/src/bolsa_application/technical_analysis_service.py"
ROUTE = ROOT / "apps/api-python/src/bolsa_api/api/v1/routes/instrument_technical_analysis.py"
MIGRATION = ROOT / "packages/py/infrastructure/alembic/versions/087_analysis_learning_experiments.py"
TABLES = ROOT / "packages/py/infrastructure/src/bolsa_infrastructure/database/models/tables.py"
RESEARCH_REPO = (
    ROOT
    / "packages/py/infrastructure/src/bolsa_infrastructure/database/repositories/learning_research_repository.py"
)
FUNDAMENTAL_CONTRACT = (
    ROOT
    / "packages/py/application/src/bolsa_application/fundamental_pit_contract_v1.py"
)


@dataclass
class Check:
    id: str
    title: str
    status: str  # PASS | PARTIAL | FAIL
    details: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json(payload: Any, *, ensure_ascii: bool = True) -> str:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=ensure_ascii,
        default=str,
    )


def _sha256_payload(payload: Any, *, ensure_ascii: bool = True) -> str:
    return _sha256_bytes(_canonical_json(payload, ensure_ascii=ensure_ascii).encode("utf-8"))


def _git(*args: str, binary: bool = False) -> str | bytes:
    completed = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=not binary,
        timeout=30,
    )
    return completed.stdout


def _load_cycle_module() -> Any:
    spec = importlib.util.spec_from_file_location("adr059_2_cycle_audit", CYCLE_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("No se pudo cargar run_research_cycle.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read_bars_csv(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for raw in csv.DictReader(handle):
            rows.append(
                {
                    "timestamp": str(raw["timestamp"]),
                    "open": float(raw["open"]),
                    "high": float(raw["high"]),
                    "low": float(raw["low"]),
                    "close": float(raw["close"]),
                    "volume": float(raw["volume"]),
                }
            )
    return rows


# ── Punto 1: corpus congelado, fechado, hashes y reproducibilidad ────────────


def check_1_corpus(artifact: dict[str, Any]) -> Check:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    details: list[str] = []
    failures: list[str] = []
    bars_payload: dict[str, list[dict[str, Any]]] = {}
    all_dates: set[str] = set()
    per_asset: dict[str, Any] = {}

    observed_assets = {item["instrumentId"]: item for item in artifact["sourceData"]["selectedAssets"]}
    if len(manifest.get("assets") or []) < 2:
        failures.append("El manifiesto declara menos de dos activos.")

    for item in manifest.get("assets") or []:
        symbol = str(item["symbol"])
        path = EVIDENCE / str(item["file"])
        raw = path.read_bytes()
        digest = _sha256_bytes(raw)
        if digest != item.get("sha256"):
            failures.append(f"Manifiesto: SHA-256 de {symbol} no coincide ({digest}).")
        source_item = observed_assets.get(symbol)
        if not source_item or source_item.get("sha256") != digest:
            failures.append(f"Artefacto: SHA-256 de {symbol} no coincide con sourceData.")
        rows = _read_bars_csv(path)
        bars_payload[symbol] = rows
        dates = [row["timestamp"][:10] for row in rows]
        all_dates.update(dates)
        if len(rows) != int(item.get("bars") or 0):
            failures.append(f"{symbol}: filas {len(rows)} != manifiesto {item.get('bars')}.")
        if len(rows) != 300:
            failures.append(f"{symbol}: se esperaban 300 sesiones, hay {len(rows)}.")
        if len(dates) != len(set(dates)):
            failures.append(f"{symbol}: fechas duplicadas.")
        if dates != sorted(set(dates)):
            failures.append(f"{symbol}: timestamps no estrictamente crecientes.")
        if dates and (dates[0] != item.get("firstDate") or dates[-1] != item.get("lastDate")):
            failures.append(f"{symbol}: rango de fechas no coincide con manifiesto.")
        if dates and dates[-1] != manifest.get("commonEndDate"):
            failures.append(f"{symbol}: última fecha {dates[-1]} != corte {manifest.get('commonEndDate')}.")
        if any(row["high"] < max(row["open"], row["close"]) for row in rows):
            failures.append(f"{symbol}: máximo menor que apertura/cierre en alguna vela.")
        if any(row["low"] > min(row["open"], row["close"]) for row in rows):
            failures.append(f"{symbol}: mínimo mayor que apertura/cierre en alguna vela.")
        if any(row["volume"] < 0 for row in rows):
            failures.append(f"{symbol}: volumen negativo.")
        per_asset[symbol] = {
            "bars": len(rows),
            "firstDate": dates[0] if dates else None,
            "lastDate": dates[-1] if dates else None,
            "sha256": digest,
        }
        # Git debe preservar los bytes exactos (fresh checkout)
        blob = _git("show", f"HEAD:{path.relative_to(ROOT).as_posix()}", binary=True)
        if blob != raw:
            failures.append(
                f"{symbol}: el blob de HEAD difiere del fichero de trabajo "
                "(normalizacion de fin de linea rota la verificacion)."
            )
        attrs = _git("check-attr", "text", "--", path.relative_to(ROOT).as_posix())
        if "unset" not in attrs:
            failures.append(f"{symbol}: atributo git 'text' no desactivado (-text).")
        details.append(f"{symbol}: 300 barras, {dates[0]}..{dates[-1]}, sha256={digest[:16]}..., blob==disco.")

    # hashes independientes del corpus
    bars_hash = _sha256_payload(bars_payload)
    sessions = sorted(all_dates)
    calendar_hash = _sha256_payload(
        {"sessions": sessions, "rule": "closed_bars_union_v1"},
        ensure_ascii=False,
    )
    corpus = artifact["corpus"]
    if bars_hash != corpus.get("barsHash"):
        failures.append(f"barsHash recalculado {bars_hash} != artefacto {corpus.get('barsHash')}.")
    if calendar_hash != corpus.get("calendarHash"):
        failures.append(
            f"calendarHash recalculado {calendar_hash} != artefacto {corpus.get('calendarHash')}."
        )

    # reconstruccion completa del payload del corpus
    payload: dict[str, Any] = {
        "corpusVersion": corpus.get("corpusVersion"),
        "corpusKind": "replay",
        "codeCommit": artifact.get("codeCommit"),
        "baselineProfile": artifact.get("baselineProfile"),
        "parameterRegistryVersion": artifact.get("parameterRegistryVersion"),
        "construction": corpus.get("construction"),
        "barsHash": bars_hash,
        "calendarHash": calendar_hash,
        "bars": bars_payload,
        "hourlyBars": {},
        "slices": corpus.get("slices"),
    }
    content_hash = _sha256_payload(payload)
    corpus_id = f"replay:{content_hash[:16]}"
    payload_with_id = dict(payload)
    payload_with_id["corpusId"] = corpus_id
    corpus_artifact_hash = _sha256_payload(payload_with_id)
    if corpus_id != corpus.get("corpusId"):
        failures.append(f"corpusId recalculado {corpus_id} != artefacto {corpus.get('corpusId')}.")
    if corpus_artifact_hash != corpus.get("artifactHash"):
        failures.append(
            f"corpus artifactHash recalculado {corpus_artifact_hash} != artefacto {corpus.get('artifactHash')}."
        )

    # sello de hold-out reconstruido desde las barras
    slices = corpus.get("slices") or {}
    holdout = slices.get("holdout") or {}
    hold_start = str(holdout.get("startDate"))
    hold_end = str(holdout.get("endDate"))
    holdout_bars = {
        asset: [row for row in rows if hold_start <= row["timestamp"][:10] <= hold_end]
        for asset, rows in bars_payload.items()
    }
    seal_hash = _sha256_payload(
        {
            "corpusKind": "replay",
            "assetIds": sorted(bars_payload),
            "startDate": hold_start,
            "endDate": hold_end,
            "bars": holdout_bars,
        }
    )
    if seal_hash != holdout.get("sealHash"):
        failures.append(f"sealHash de hold-out recalculado {seal_hash} != artefacto {holdout.get('sealHash')}.")

    # separacion desarrollo/hold-out y embargo
    dev = slices.get("development") or {}
    dev_end = str(dev.get("endDate"))
    between = [day for day in sessions if dev_end < day < hold_start]
    if len(between) < int(holdout.get("embargoBars") or 0):
        failures.append(
            f"Embargo insuficiente: {len(between)} sesiones entre desarrollo y hold-out (exige {holdout.get('embargoBars')})."
        )
    if dev_end >= hold_start:
        failures.append("El desarrollo no termina antes del hold-out.")
    if len(holdout_bars) and any(not rows for rows in holdout_bars.values()):
        failures.append("Algún activo no tiene barras en el hold-out sellado.")

    # sellado por SHA: codeCommit debe ser ancestro y el codigo no puede cambiar despues
    code_commit = str(artifact.get("codeCommit") or "")
    try:
        _git("merge-base", "--is-ancestor", code_commit, "HEAD")
        code_diff = _git("diff", "--name-only", code_commit, "HEAD", "--", "packages", "apps").strip()
        if code_diff:
            failures.append(f"El codigo cambio despues de codeCommit: {code_diff}")
        details.append(f"codeCommit {code_commit[:12]} es ancestro de HEAD y packages/apps no cambian despues.")
    except subprocess.CalledProcessError:
        failures.append(f"codeCommit {code_commit} no es ancestro de HEAD.")

    details.append(
        "Límite declarado: la procedencia Yahoo Finance no es verificable más allá del "
        "manifiesto fechado y de las barras congeladas; no se consultó la red."
    )
    status = "FAIL" if failures else "PASS"
    return Check(
        id="1",
        title="Corpus congelado, fechado, hashes y sello de hold-out",
        status=status,
        details=[*details, *failures],
        metrics={
            "assets": per_asset,
            "sessions": len(sessions),
            "barsHash": bars_hash,
            "calendarHash": calendar_hash,
            "corpusId": corpus_id,
            "corpusArtifactHash": corpus_artifact_hash,
            "holdoutSealHash": seal_hash,
            "embargoSessionsBetween": len(between),
        },
    )


# ── Punto 2: 483 brutas -> 284 operables -> 24 episodios no solapados ────────


def check_2_counts(artifact: dict[str, Any]) -> Check:
    from bolsa_analytics.analysis.card_v1 import MIN_BARS
    from bolsa_analytics.analysis.experimental_v1 import build_experimental_card
    from bolsa_analytics.analysis.outcome_v1 import (
        OPERABLE_CLOSED_STATUSES,
        WINDOW_BARS,
        resolve_analysis_outcome,
    )
    from bolsa_analytics.indicators.compute import OhlcvBar

    details: list[str] = []
    failures: list[str] = []
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    config = artifact["baselineProfile"]
    development = (artifact["corpus"].get("slices") or {}).get("development") or {}
    cutoff = date.fromisoformat(str(development.get("endDate"))[:10])

    records: list[dict[str, Any]] = []
    for item in manifest.get("assets") or []:
        symbol = str(item["symbol"])
        rows = _read_bars_csv(EVIDENCE / str(item["file"]))
        bars = [
            OhlcvBar(
                timestamp=row["timestamp"],
                open=row["open"],
                high=row["high"],
                low=row["low"],
                close=row["close"],
                volume=row["volume"],
            )
            for row in rows
            if date.fromisoformat(row["timestamp"][:10]) <= cutoff
        ]
        for end in range(MIN_BARS - 1, len(bars)):
            window = bars[: end + 1]
            as_of = date.fromisoformat(window[-1].timestamp[:10])
            card = build_experimental_card(window, config)
            publication_status = str(card.get("status") or "unmeasured")
            final_status = publication_status
            if publication_status == "in_progress":
                future = bars[end + 1 : end + 1 + WINDOW_BARS]
                outcome = resolve_analysis_outcome(
                    direction=card.get("direction"),
                    invalidation=(card.get("invalidation") or {}).get("price"),
                    target1=(card.get("target1") or {}).get("price"),
                    target2=None
                    if card.get("target2") is None
                    else (card.get("target2") or {}).get("price"),
                    subsequent_bars=future,
                    entry=card.get("referenceClose"),
                    engine_version=str(
                        card.get("engineVersion") or "analysis_experiment_engine_v1"
                    ),
                    as_of_bar_date=as_of,
                    timeframe="1d",
                )
                final_status = str(outcome.get("status") or "in_progress")
            records.append(
                {
                    "asset": symbol,
                    "asOfBarDate": as_of.isoformat(),
                    "publishIndex": end,
                    "publicationStatus": publication_status,
                    "finalStatus": final_status,
                    "cardId": f"{symbol}:{as_of.isoformat()}",
                }
            )

    raw_n = len(records)
    closed = [
        record
        for record in records
        if record["publicationStatus"] == "in_progress"
        and record["finalStatus"] in OPERABLE_CLOSED_STATUSES
    ]
    closed_operable = len(closed)
    hits = sum(1 for record in closed if record["finalStatus"] == "target_hit")
    held = sum(1 for record in closed if record["finalStatus"] == "threshold_held")
    invalidated = sum(1 for record in closed if record["finalStatus"] == "invalidated")
    hit_rate = None if closed_operable == 0 else round(hits / closed_operable, 4)

    # algoritmo propio de episodios no solapados (codicia por publishIndex)
    episodes: list[dict[str, Any]] = []
    overlapping = 0
    by_asset: dict[str, list[dict[str, Any]]] = {}
    for record in closed:
        by_asset.setdefault(record["asset"], []).append(record)
    for asset in sorted(by_asset):
        ordered = sorted(by_asset[asset], key=lambda record: record["publishIndex"])
        for index, record in enumerate(ordered):
            for other in ordered[index + 1 :]:
                if other["publishIndex"] < record["publishIndex"] + WINDOW_BARS:
                    overlapping += 1
                    break
        next_free: int | None = None
        for record in ordered:
            index = int(record["publishIndex"])
            if next_free is None or index >= next_free:
                episodes.append(record)
                next_free = index + WINDOW_BARS
    episode_hits = sum(1 for record in episodes if record["finalStatus"] == "target_hit")
    episode_rate = None if not episodes else round(episode_hits / len(episodes), 4)

    expected = artifact["diagnosis"]
    expected_technical = expected.get("technical") or {}
    expected_overlap = expected.get("overlap") or {}
    comparisons = [
        ("n", raw_n, expected.get("n")),
        ("technical.closedOperable", closed_operable, expected_technical.get("closedOperable")),
        ("technical.targetHit", hits, expected_technical.get("targetHit")),
        ("technical.thresholdHeld", held, expected_technical.get("thresholdHeld")),
        ("technical.invalidated", invalidated, expected_technical.get("invalidated")),
        ("technical.hitRate", hit_rate, expected_technical.get("hitRate")),
        ("overlap.closedOperable", closed_operable, expected_overlap.get("closedOperable")),
        (
            "overlap.overlappingClosedOperable",
            overlapping,
            expected_overlap.get("overlappingClosedOperable"),
        ),
        (
            "overlap.nonOverlappingEpisodes",
            len(episodes),
            expected_overlap.get("nonOverlappingEpisodes"),
        ),
        ("overlap.episodeHitRate", episode_rate, expected_overlap.get("episodeHitRate")),
    ]
    for name, observed, declared in comparisons:
        if observed != declared:
            failures.append(f"{name}: recalculado {observed!r} != artefacto {declared!r}.")
        else:
            details.append(f"{name}: {observed!r} coincide con el artefacto.")
    if closed_operable != 284:
        failures.append(f"closedOperable recalculado {closed_operable} != 284.")
    if len(episodes) != 24:
        failures.append(f"nonOverlappingEpisodes recalculado {len(episodes)} != 24.")
    details.append(
        f"Recálculo desde CSV con el motor congelado y algoritmo propio de no solapamiento: "
        f"{raw_n} -> {closed_operable} -> {len(episodes)} (solapados {overlapping})."
    )
    status = "FAIL" if failures else "PASS"
    return Check(
        id="2",
        title="Transformación 483 observaciones -> 284 operables -> 24 episodios",
        status=status,
        details=[*details, *failures],
        metrics={
            "rawN": raw_n,
            "closedOperable": closed_operable,
            "targetHit": hits,
            "thresholdHeld": held,
            "invalidated": invalidated,
            "hitRate": hit_rate,
            "overlappingClosedOperable": overlapping,
            "nonOverlappingEpisodes": len(episodes),
            "episodeHitRate": episode_rate,
        },
    )


# ── Punto 3: pre-registro de hipótesis ───────────────────────────────────────


def check_3_preregistration(artifact: dict[str, Any]) -> Check:
    details: list[str] = []
    failures: list[str] = []
    hypotheses = artifact.get("hypotheses") or []
    experiments = artifact.get("fullExperiments") or []
    if len(hypotheses) != 2:
        failures.append(f"Se esperaban 2 hipótesis pre-registradas; hay {len(hypotheses)}.")
    if len(experiments) != len(hypotheses):
        failures.append("Número de experimentos distinto al de hipótesis.")

    corpus = artifact["corpus"]
    holdout = artifact["holdout"]
    expected_thresholds = [[65.0, 35.0], [55.0, 45.0]]
    observed_thresholds: list[list[float]] = []
    for hypothesis in hypotheses:
        payload = {
            key: value
            for key, value in hypothesis.items()
            if key not in {"preregistrationHash", "hypothesisId"}
        }
        digest = _sha256_payload(payload)
        if digest != hypothesis.get("preregistrationHash"):
            failures.append(f"{hypothesis.get('hypothesisId')}: preregistrationHash no reproduce.")
        if str(hypothesis.get("hypothesisId")) != f"hyp-{digest[:16]}":
            failures.append(f"{hypothesis.get('hypothesisId')}: ID no derivado del hash.")
        candidate_hash = _sha256_payload(hypothesis.get("proposedChange") or {})
        if candidate_hash != hypothesis.get("proposedChangeHash"):
            failures.append(
                f"{hypothesis.get('hypothesisId')}: proposedChangeHash no reproduce."
            )
        protocol = hypothesis.get("protocol") or {}
        checks = [
            (protocol.get("corpusId") == corpus.get("corpusId"), "corpusId del protocolo"),
            (
                protocol.get("corpusArtifactHash") == corpus.get("artifactHash"),
                "corpusArtifactHash del protocolo",
            ),
            (protocol.get("holdoutSealHash") == holdout.get("sealHash"), "holdoutSealHash"),
            (
                protocol.get("holdoutStartDate") == holdout.get("startDate")
                and protocol.get("holdoutEndDate") == holdout.get("endDate"),
                "fechas de hold-out",
            ),
            (protocol.get("preregisteredBeforeEvaluation") is True, "preregisteredBeforeEvaluation"),
            (protocol.get("usedHoldoutForDesign") is False, "usedHoldoutForDesign=False"),
            (
                (protocol.get("multipleComparisons") or {}).get("declaredCandidates") == 2,
                "declaredCandidates=2",
            ),
            (
                (protocol.get("multipleComparisons") or {}).get("adjustedAlpha") == 0.025,
                "adjustedAlpha=0.025",
            ),
        ]
        for ok, label in checks:
            if not ok:
                failures.append(f"{hypothesis.get('hypothesisId')}: falla {label}.")
        observed_thresholds.append((hypothesis.get("proposedChange") or {}).get("thresholds"))
        details.append(
            f"{hypothesis.get('hypothesisId')}: prereg={digest[:16]}..., familia={hypothesis.get('family')}, "
            f"cambio={hypothesis.get('proposedChange')}, protocolo íntegro."
        )
    if sorted(observed_thresholds) != sorted(expected_thresholds):
        failures.append(f"Candidatos pre-registrados inesperados: {observed_thresholds}.")

    # La evaluación no puede modificar la hipótesis ni abrir hold-out antes de tiempo
    for hypothesis, experiment in zip(hypotheses, experiments, strict=False):
        if experiment.get("hypothesisId") != hypothesis.get("hypothesisId"):
            failures.append("experiment.hypothesisId no coincide con la hipótesis.")
        if experiment.get("preregistrationHash") != hypothesis.get("preregistrationHash"):
            failures.append("experiment.preregistrationHash no coincide con la hipótesis.")
        development = experiment.get("development") or {}
        if development.get("preregistrationHash") != hypothesis.get("preregistrationHash"):
            failures.append("development.preregistrationHash no coincide con la hipótesis.")

    # orden estructural en el script del ciclo
    source = CYCLE_SCRIPT.read_text(encoding="utf-8")
    markers = [
        "generated = generate_hypotheses(",
        "for hypothesis in generated.get(\"hypotheses\") or []:",
        "development = evaluate_development(",
        "if development.get(\"status\") == \"ready_for_holdout\":",
        "holdout = evaluate_holdout(",
    ]
    positions = [source.find(marker) for marker in markers]
    for marker, pos in zip(markers, positions, strict=True):
        if pos < 0:
            failures.append(f"Marcador ausente en run_research_cycle.py: {marker!r}.")
    if all(pos >= 0 for pos in positions) and positions != sorted(positions):
        failures.append("El orden estructural de generación/evaluación no es preregistro->desarrollo->hold-out.")
    if source.count("evaluate_holdout(") != 1:
        failures.append("evaluate_holdout debe invocarse en un único punto y bajo la puerta de desarrollo.")

    try:
        commit_time = str(_git("show", "-s", "--format=%cI", str(artifact.get("codeCommit")))).strip()
        generated_at = str(artifact.get("generatedAt"))
        generated_dt = datetime.fromisoformat(generated_at)
        commit_dt = datetime.fromisoformat(commit_time)
        if generated_dt < commit_dt:
            failures.append(
                f"generatedAt ({generated_at}) es anterior al commit sellado ({commit_time})."
            )
        details.append(
            f"Sellado temporal básico: commit {commit_time} <= generado {generated_at}; "
            "el registro y la evaluación viven en el mismo artefacto determinista."
        )
    except Exception as exc:  # noqa: BLE001
        failures.append(f"No se pudo comparar generatedAt con el commit: {exc}")

    details.append(
        "Límite declarado: el orden temporal real 'registrado antes de ejecutar' solo se "
        "acredita por la estructura del script (generate_hypotheses antes del bucle de "
        "evaluación), los hashes de pre-registro y los timestamps de commit/artefacto; no "
        "existe un sello externo independiente previo a la ejecución."
    )
    status = "FAIL" if failures else "PASS"
    return Check(
        id="3",
        title="Hipótesis pre-registradas antes de la evaluación y no modificadas",
        status=status,
        details=[*details, *failures],
        metrics={
            "nHypotheses": len(hypotheses),
            "hypothesisIds": [item.get("hypothesisId") for item in hypotheses],
            "thresholds": observed_thresholds,
        },
    )


# ── Punto 4: puertas fail-closed ─────────────────────────────────────────────


def check_4_gates(artifact: dict[str, Any]) -> Check:
    from bolsa_analytics.analysis.experiment_v1 import (
        build_replay_corpus,
        evaluate_development,
        evaluate_holdout,
        experiment_artifact_hash,
        finalize_experiment,
        validate_experiment_for_ack,
    )

    details: list[str] = []
    failures: list[str] = []
    cycle = _load_cycle_module()

    # 1) manifiesto/CSV manipulado debe abortar antes de construir el corpus
    temp_dir = Path(tempfile.mkdtemp(prefix="adr059_2_audit_"))
    original_out_dir = cycle.OUT_DIR
    original_manifest = cycle.REPLAY_BARS_MANIFEST
    try:
        shutil.copytree(BARS_DIR, temp_dir / "replay_bars")
        shutil.copy2(MANIFEST_PATH, temp_dir / "replay_bars_manifest.json")
        tampered = temp_dir / "replay_bars" / "AAPL.csv"
        data = bytearray(tampered.read_bytes())
        data[-2] = (data[-2] + 1) % 256
        tampered.write_bytes(bytes(data))
        cycle.OUT_DIR = temp_dir
        cycle.REPLAY_BARS_MANIFEST = temp_dir / "replay_bars_manifest.json"
        try:
            cycle._load_frozen_replay_bars()
            failures.append("Manifiesto manipulado: _load_frozen_replay_bars no abortó.")
        except RuntimeError as exc:
            details.append(f"Manifiesto manipulado aborta: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append(f"Manifiesto manipulado lanzó excepción inesperada: {exc!r}")
    finally:
        cycle.OUT_DIR = original_out_dir
        cycle.REPLAY_BARS_MANIFEST = original_manifest
        shutil.rmtree(temp_dir, ignore_errors=True)

    # 2) reconstruye el corpus y verifica que el artefacto es reproducible
    bars, _source_meta = cycle._load_frozen_replay_bars()
    corpus = build_replay_corpus(
        bars,
        corpus_version=artifact["corpus"]["corpusVersion"],
        code_commit=str(artifact["codeCommit"]),
        calendar_hash=cycle._calendar_hash(bars),
        baseline_profile=artifact["baselineProfile"],
        holdout_fraction=0.2,
        embargo_bars=20,
        walk_forward_folds=3,
    )
    if corpus["artifactHash"] != artifact["corpus"]["artifactHash"]:
        failures.append("El corpus reconstruido no reproduce el artifactHash declarado.")
    else:
        details.append("Corpus reconstruido reproduce artifactHash y corpusId.")

    # 3) token de hold-out inválido o ausente debe ser denegado
    hypothesis = artifact["hypotheses"][0]
    for token in ("", "0" * 64):
        try:
            evaluate_holdout(corpus, hypothesis, access_token=token)
            failures.append("evaluate_holdout aceptó un token de sello inválido/ausente.")
        except ValueError as exc:
            details.append(f"Hold-out denegado con token {token!r}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append(f"evaluate_holdout lanzó excepción inesperada con token inválido: {exc!r}")

    # 4) hipótesis o configuración manipuladas deben romper el pre-registro
    tampered_hypothesis = json.loads(json.dumps(hypothesis))
    tampered_hypothesis["proposedChange"]["thresholds"] = [70.0, 30.0]
    for label, candidate in (
        ("preregistrationHash alterado", {**hypothesis, "preregistrationHash": "0" * 64}),
        ("proposedChange alterado", tampered_hypothesis),
    ):
        try:
            evaluate_development(corpus, candidate)
            failures.append(f"evaluate_development aceptó {label}.")
        except ValueError as exc:
            details.append(f"evaluate_development rechaza {label}: {exc}.")

    # 5) una hipótesis refutada nunca es elegible para ACK ni finaliza como validada
    full = artifact["fullExperiments"][0]
    development = full["development"]
    if development.get("holdoutAccessed") is not False or development.get("usedHoldout") is not False:
        failures.append("Development declara haber accedido al hold-out.")
    if development.get("status") != "rejected_by_development_gate":
        failures.append("El experimento de referencia no fue rechazado en desarrollo.")
    recomputed = finalize_experiment(hypothesis, development, None)
    if (
        recomputed.get("status") != "rejected_by_development_gate"
        or recomputed.get("ackEligible") is not False
        or recomputed.get("decision") != "REFUTADA"
        or recomputed.get("requiresHumanAck") is not True
        or recomputed.get("integratesAutomatically") is not False
        or recomputed.get("activationAllowed") is not False
    ):
        failures.append("finalize_experiment no mantiene fail-closed un desarrollo rechazado.")
    else:
        details.append("finalize_experiment mantiene REFUTADA, ackEligible=false y activationAllowed=false.")
    validation = validate_experiment_for_ack(full)
    if validation.get("valid") is not False or not validation.get("reasons"):
        failures.append("validate_experiment_for_ack declaró válido un experimento refutado.")
    else:
        details.append(f"validate_experiment_for_ack rechaza el experimento refutado: {validation['reasons'][0]}")
    for experiment in artifact["fullExperiments"]:
        if validate_experiment_for_ack(experiment).get("valid"):
            failures.append("Algún experimento refutado pasa validate_experiment_for_ack.")

    # 6) forja de estado: aunque se cambie status/decision/gates, el hash delata
    forged = json.loads(json.dumps(full))
    forged["status"] = "validated_awaiting_ack"
    forged["decision"] = "CONFIRMADA"
    forged["ackEligible"] = True
    forged["waitingForAck"] = True
    forged["gates"] = {key: True for key in (forged.get("gates") or {})}
    forged["reasons"] = []
    forged["artifactHash"] = experiment_artifact_hash(forged)
    forged["experimentId"] = f"exp-{forged['artifactHash'][:16]}"
    forged_validation = validate_experiment_for_ack(forged)
    if forged_validation.get("valid") is not False:
        failures.append("Un experimento forjado a validated_awaiting_ack pasó la validación de ACK.")
    else:
        details.append(
            "Forja de estado detectada: " + "; ".join(forged_validation.get("reasons", [])[:2])
        )

    # 7) el script solo abre hold-out bajo la puerta de desarrollo
    source = CYCLE_SCRIPT.read_text(encoding="utf-8")
    gate_pos = source.find("if development.get(\"status\") == \"ready_for_holdout\":")
    call_pos = source.find("holdout = evaluate_holdout(")
    if gate_pos < 0 or call_pos < 0 or call_pos < gate_pos:
        failures.append("evaluate_holdout no está bajo la puerta ready_for_holdout.")
    elif source.count("evaluate_holdout(") != 1:
        failures.append("Hay más de una llamada a evaluate_holdout.")
    else:
        details.append("El script abre hold-out únicamente tras ready_for_holdout y una vez por familia.")

    details.append(
        "Observación de implementación: las banderas 'gates' se derivan por coincidencia "
        "de subcadenas en 'reasons'; la decisión fail-closed usa 'passed = not reasons' y "
        "validate_experiment_for_ack exige reasons vacío, por lo que no se detectó una "
        "fuga, pero el cálculo de banderas es frágil ante cambios de redacción."
    )
    status = "FAIL" if failures else "PASS"
    return Check(
        id="4",
        title="Puertas de desarrollo, rechazo y hold-out fail-closed",
        status=status,
        details=[*details, *failures],
        metrics={
            "reconstructedCorpusHash": corpus["artifactHash"],
            "validatedFalseEligibility": validate_experiment_for_ack(full).get("valid"),
            "forgedValidationReasons": forged_validation.get("reasons", []),
        },
    )


# ── Punto 5: panel, API y promoción ──────────────────────────────────────────


def check_5_panel_api(artifact: dict[str, Any]) -> Check:
    from bolsa_analytics.analysis.experiment_v1 import validate_experiment_for_ack

    details: list[str] = []
    failures: list[str] = []
    tsx = TSX.read_text(encoding="utf-8")
    service = SERVICE.read_text(encoding="utf-8")
    route = ROUTE.read_text(encoding="utf-8")

    # Panel web: ACK solo con candidato elegible y estado validated_awaiting_ack
    waiting_block = re.search(
        r"const waiting\s*=\s*experiment\.ackEligible === true\s*&&\s*experiment\.status === \"validated_awaiting_ack\";",
        tsx,
    )
    if not waiting_block:
        failures.append("El panel no condiciona ACK a ackEligible && validated_awaiting_ack.")
    else:
        details.append("Panel: ACK condicionado a ackEligible=true y status=validated_awaiting_ack.")
    ack_pos = tsx.find('data-testid="technical-analysis-learning-ack"')
    if waiting_block and ack_pos > 0 and ack_pos < waiting_block.start():
        failures.append("El botón ACK aparece antes de la condición de elegibilidad.")
    if "technical-analysis-learning-promote" in tsx or "Promover" in tsx:
        failures.append("El panel expone una acción de promoción directa.")
    else:
        details.append("Panel: no existe botón de promoción directa.")
    rollback_cond = "activeVersion?.parentVersionId ?"
    rollback_testid = 'data-testid="technical-analysis-learning-rollback"'
    rollback_pos = tsx.find(rollback_testid)
    cond_pos = tsx.find(rollback_cond)
    if cond_pos < 0 or rollback_pos < 0 or rollback_pos < cond_pos:
        failures.append("El panel no condiciona el rollback a la existencia de versión anterior.")
    else:
        details.append("Panel: rollback solo se renderiza si la versión activa tiene parentVersionId.")

    # Servidor: ACK exige artefacto íntegro validado; ValueError -> 409
    service_ack = service.find("async def acknowledge(")
    service_block = service[service_ack : service_ack + 9000]
    if "validate_experiment_for_ack(" not in service_block or "if not check[\"valid\"]" not in service_block:
        failures.append("technical_analysis_service.acknowledge no exige validate_experiment_for_ack.")
    else:
        details.append("Servidor: acknowledge exige validate_experiment_for_ack sobre el artefacto persistido.")
    route_ack = route.find("async def learning_ack_experiment(")
    route_block = route[route_ack : route_ack + 1200]
    if "except ValueError" not in route_block or "status_code=409" not in route_block:
        failures.append("La ruta ACK no traduce ValueError a 409.")
    else:
        details.append("API: ACK de experimento no elegible responde 409 (ValueError).")
    for experiment in artifact["fullExperiments"]:
        validation = validate_experiment_for_ack(experiment)
        if validation.get("valid") or not validation.get("reasons"):
            failures.append("Un experimento refutado del artefacto es ACK-elegible.")
    if any(bool(item.get("ackEligible")) for item in artifact["fullExperiments"]):
        failures.append("Algún experimento refutado declara ackEligible=true.")
    if any(bool(item.get("integratesAutomatically")) for item in artifact["fullExperiments"]):
        failures.append("Algún experimento declara integratesAutomatically=true.")
    if any(bool(item.get("activationAllowed")) for item in artifact["fullExperiments"]):
        failures.append("Algún experimento declara activationAllowed=true.")
    improvement = artifact["dictamen"]["improvement"]
    if improvement.get("promotedProfiles") != 0 or improvement.get("demonstrated") is not False:
        failures.append("El dictamen declara promoción o mejora empírica no justificada.")
    else:
        details.append("Gobernanza: 0 perfiles promovidos, 0 ACK pendientes, activationAllowed=false.")
    if artifact.get("dictamen", {}).get("functionalClosure", {}).get("activationAllowed") is not False:
        failures.append("functionalClosure no fija activationAllowed=false.")

    # rollback: no exige candidato elegible; solo versión anterior
    repo_src = (
        ROOT
        / "packages/py/infrastructure/src/bolsa_infrastructure/database/repositories/technical_analysis_repository.py"
    ).read_text(encoding="utf-8")
    if "Solo se puede volver a una versión anterior." in repo_src:
        details.append(
            "Rollback: el backend solo permite activar una versión de número inferior a la actual "
            "y no exige candidato elegible; es restauración gobernada, no promoción de candidato."
        )
        rollback_note = True
    else:
        failures.append("No se encontró la restricción de rollback a versiones anteriores.")
        rollback_note = False

    status = "FAIL" if failures else "PASS"
    if not failures and rollback_note:
        # La afirmación literal "no permite rollback sin candidato elegible" no es exacta:
        # el rollback se permite si hay versión anterior aunque no haya candidato elegible.
        status = "PARTIAL"
        details.append(
            "Dictamen del punto: PARTIAL. ACK y promoción son fail-closed; el rollback no está "
            "condicionado a que exista un candidato elegible, sino a que exista una versión "
            "anterior promovida (decisión de diseño gobernado, pero la frase del dictamen debe "
            "precisarse)."
        )
    return Check(
        id="5",
        title="Panel web y API no permiten ACK, rollback ni promoción sin candidato elegible",
        status=status,
        details=[*details, *failures],
        metrics={
            "experimentsAckEligible": sum(
                1 for item in artifact["fullExperiments"] if item.get("ackEligible")
            ),
            "promotedProfiles": improvement.get("promotedProfiles"),
        },
    )


# ── Punto 6: fundamental_pit_v1 separado ─────────────────────────────────────


def check_6_fundamental(artifact: dict[str, Any]) -> Check:
    details: list[str] = []
    failures: list[str] = []
    service = SERVICE.read_text(encoding="utf-8")
    tsx = TSX.read_text(encoding="utf-8")
    contract = FUNDAMENTAL_CONTRACT.read_text(encoding="utf-8")

    if "async def _fundamental_pit_block(" not in service:
        failures.append("No existe _fundamental_pit_block en technical_analysis_service.py.")
    if '"fundamentalPit": fundamental' not in service:
        failures.append("El bloque fundamental no se devuelve separado en la respuesta.")
    if "separateFromTechnicalEngine" not in service or "independentOfNewsChannel" not in service:
        failures.append("El bloque fundamental no declara separación e independencia del canal de noticias.")
    guard_match = re.search(
        r'FUNDAMENTAL_PIT_CONSUMPTION_GUARD_VERSION\s*=\s*"([^"]+)"', contract
    )
    guard_version = guard_match.group(1) if guard_match else None
    if guard_version != "fundamental_pit_consumption_guard_v2":
        failures.append(f"Versión de guard inesperada: {guard_version!r}.")
    else:
        details.append(f"Contrato fundamental_pit_v1 con guard vigente {guard_version}.")
    usage = service.find("fundamental = (")
    if usage < 0:
        failures.append("No se encontró la llamada a _fundamental_pit_block.")
    else:
        for forbidden in (
            "build_experimental_card(",
            "build_technical_analysis_card(",
            "fundamental_pit_consumption",
        ):
            if forbidden in service[usage : usage + 900]:
                failures.append(f"El bloque fundamental parece entrar en {forbidden}.")
        details.append(
            "El bloque se compone después de publicar la ficha técnica y solo se añade como "
            "clave propia 'fundamentalPit'; no se pasa a build_experimental_card ni a "
            "build_technical_analysis_card."
        )
    if 'data-testid="technical-analysis-fundamental-pit"' not in tsx:
        failures.append("El panel web no renderiza el bloque fundamental separado.")
    if "guard: \"fundamental_pit_consumption_guard_v1\"" in (
        ROOT / "apps/web/src/features/trading/technical-analysis-card.test.tsx"
    ).read_text(encoding="utf-8"):
        details.append(
            "Nota: el fixture del test web usa la cadena '...guard_v1' como dato de entrada, "
            "pero no la afirma como contrato; el test de aplicación exige guard_v2."
        )
    details.append(
        "La prueba de aplicación de separación se ejecuta aparte: "
        "test_technical_analysis_promotion_and_fundamental.py::"
        "test_fundamental_pit_block_is_separate_and_technical_payload_unchanged."
    )
    status = "FAIL" if failures else "PASS"
    return Check(
        id="6",
        title="fundamental_pit_v1 permanece separado y no se presenta como consumido",
        status=status,
        details=[*details, *failures],
        metrics={"guardVersion": guard_version},
    )


# ── Punto 7: aislamiento del ledger vivo ─────────────────────────────────────


def check_7_ledger_isolation(artifact: dict[str, Any]) -> Check:
    details: list[str] = []
    failures: list[str] = []
    migration = MIGRATION.read_text(encoding="utf-8")
    research_repo = RESEARCH_REPO.read_text(encoding="utf-8")
    cycle_source = CYCLE_SCRIPT.read_text(encoding="utf-8")
    tables = TABLES.read_text(encoding="utf-8")

    if "ForeignKey" in migration:
        failures.append("La migración 087 contiene ForeignKey.")
    else:
        details.append("Migración 087 sin ForeignKey; tablas de investigación aisladas del ledger.")
    research_tables = [
        "analysis_replay_corpora",
        "analysis_learning_hypotheses",
        "analysis_learning_experiments",
        "analysis_learning_segment_results",
        "analysis_holdout_accesses",
    ]
    for table in research_tables:
        pos = tables.find(f'__tablename__ = "{table}"')
        if pos < 0:
            failures.append(f"Falta el modelo {table}.")
            continue
        next_class = tables.find("\nclass ", pos + 10)
        block = tables[pos : next_class if next_class > 0 else pos + 2500]
        if "ForeignKey" in block:
            failures.append(f"El modelo {table} tiene ForeignKey.")
    details.append("Los cinco modelos de investigación no declaran ForeignKey.")

    # el ciclo y el repositorio de investigación no importan ni escriben el ledger vivo
    tree = ast.parse(cycle_source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden_imports = [
        name
        for name in sorted(imported)
        if any(token in name.lower() for token in ("sqlalchemy", "infrastructure", "psycopg", "asyncpg", "database"))
    ]
    if forbidden_imports:
        failures.append(f"El ciclo importa módulos de BD: {forbidden_imports}.")
    else:
        details.append("run_research_cycle.py no importa SQLAlchemy, PostgreSQL ni infraestructura.")
    live_tables = ("analysis_outcome_feed", "ledger_entries", "analysis_improvement_proposals")
    if any(table in research_repo for table in live_tables):
        failures.append("El repositorio de investigación referencia tablas del ledger vivo.")
    else:
        details.append("learning_research_repository.py no referencia analysis_outcome_feed ni ledger_entries.")
    if "GRANT" in migration.upper() or "REVOKE" in migration.upper():
        details.append("La migración incluye GRANT/REVOKE.")
    else:
        details.append(
            "No hay GRANT/REVOKE ni rol de BD restringido en la migración o el repositorio: "
            "el aislamiento se apoya en ausencia de FK/código de escritura y en los indicadores "
            "writesLiveLedger/foreignKeysToLiveTables, no en permisos de base de datos."
        )
    details.append(
        "Límite declarado: el ledger vivo y sus permisos no se inspeccionaron en un PostgreSQL "
        "real; no se acreditó una transacción/rol sin permisos de escritura sobre el ledger."
    )
    # banderas del artefacto (evidencia comunicada, no verificacion de BD)
    closure = artifact["dictamen"]["functionalClosure"]
    if closure.get("writesLiveLedger") is not False or closure.get("writesDatabase") is not False:
        failures.append("El artefacto no declara writesLiveLedger/writesDatabase en false.")
    else:
        details.append("El artefacto declara writesLiveLedger=false y writesDatabase=false (auto-declarado).")

    status = "FAIL" if failures else "PARTIAL"
    if not failures:
        details.append(
            "Dictamen del punto: PARTIAL. PASS en aislamiento estructural/ejecución (el ciclo "
            "no abre BD); falta garantía por permisos y transacciones del ledger vivo."
        )
    return Check(
        id="7",
        title="Aislamiento del ledger vivo garantizado por estructura, permisos y transacciones",
        status=status,
        details=[*details, *failures],
        metrics={"permissionsEvidence": False},
    )


def main() -> int:
    artifact = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
    checks = [
        check_1_corpus(artifact),
        check_2_counts(artifact),
        check_3_preregistration(artifact),
        check_4_gates(artifact),
        check_5_panel_api(artifact),
        check_6_fundamental(artifact),
        check_7_ledger_isolation(artifact),
    ]
    summary = {
        "audit": "adr059_2_reaudit_v1",
        "generatedAt": datetime.now(UTC).isoformat(),
        "codeCommit": artifact.get("codeCommit"),
        "codeTreeHash": artifact.get("codeTreeHash"),
        "artifactHash": artifact.get("artifactHash"),
        "checks": [asdict(check) for check in checks],
        "overall": {
            "PASS": sum(1 for check in checks if check.status == "PASS"),
            "PARTIAL": sum(1 for check in checks if check.status == "PARTIAL"),
            "FAIL": sum(1 for check in checks if check.status == "FAIL"),
        },
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    return 1 if summary["overall"]["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())

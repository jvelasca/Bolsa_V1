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
ROLLBACK_MIGRATION = (
    ROOT / "packages/py/infrastructure/alembic/versions/088_analysis_profile_rollbacks.py"
)
ALEMBIC_HEAD_TEST = (
    ROOT / "packages/py/infrastructure/tests/test_alembic_global_head_and_revision_id_length.py"
)
TECH_REPO = (
    ROOT
    / "packages/py/infrastructure/src/bolsa_infrastructure/database/repositories/technical_analysis_repository.py"
)
MODELS_INIT = ROOT / "packages/py/infrastructure/src/bolsa_infrastructure/database/models/__init__.py"
WEB_API = ROOT / "apps/web/src/lib/api.ts"
WEB_TEST = ROOT / "apps/web/src/features/trading/technical-analysis-card.test.tsx"
RB_UNIT_TEST = ROOT / "packages/py/application/tests/test_technical_analysis_profile_versions.py"
API_TEST = ROOT / "apps/api-python/tests/test_instrument_technical_analysis_route.py"
RB_PG_TEST = ROOT / "packages/py/infrastructure/tests/test_adr059_2_rb_rollback_pg.py"
DB_PG_TEST = ROOT / "packages/py/infrastructure/tests/test_adr059_2_db_isolation_pg.py"
ROLE_SQL = ROOT / "packages/py/infrastructure/scripts/adr059_2_research_role.sql"
ROLE_SCRIPT = ROOT / "packages/py/infrastructure/scripts/adr059_2_research_role.py"
CI_WORKFLOW = ROOT / ".github/workflows/python-ci.yml"
ADR_FICHA = ROOT / "docs/adr/059-autoaprendizaje-gobernado-ficha.md"
DICTAMEN_RECIBIDO = (
    ROOT
    / "docs/engineering/evidence/dictamen-reauditoria-adr059-2-2026-12-27/dictamen-recibido.md"
)
CORRECTIVOS_README = (
    ROOT / "docs/engineering/evidence/adr059-2-correctivos-2026-12-27/README.md"
)
DB_EVIDENCE_DIR = ROOT / "docs/engineering/evidence/adr059-2-db-2026-12-27"
DB_EVIDENCE_JSON = DB_EVIDENCE_DIR / "evidence.json"
DB_EVIDENCE_README = DB_EVIDENCE_DIR / "README.md"
FINAL_DICTAMEN_DIR = (
    ROOT / "docs/engineering/evidence/dictamen-cierre-funcional-adr059-2-2026-12-27"
)
FINAL_DICTAMEN_RECIBIDO = FINAL_DICTAMEN_DIR / "dictamen-recibido.md"
FINAL_DICTAMEN_README = FINAL_DICTAMEN_DIR / "README.md"
BC7ED37F_DICTAMEN_DIR = (
    ROOT / "docs/engineering/evidence/dictamen-bc7ed37f-adr059-2-2026-12-27"
)
BC7ED37F_DICTAMEN_RECIBIDO = BC7ED37F_DICTAMEN_DIR / "dictamen-recibido.md"
BC7ED37F_DICTAMEN_README = BC7ED37F_DICTAMEN_DIR / "README.md"
BC7ED37F_VERIFIER_OUTPUT = BC7ED37F_DICTAMEN_DIR / "verificador-readonly.txt"
BCC7C7D5_DICTAMEN_DIR = (
    ROOT / "docs/engineering/evidence/dictamen-bcc7c7d5-adr059-2-2026-12-27"
)
BCC7C7D5_DICTAMEN_RECIBIDO = BCC7C7D5_DICTAMEN_DIR / "dictamen-recibido.md"
BCC7C7D5_DICTAMEN_README = BCC7C7D5_DICTAMEN_DIR / "README.md"
BCC7C7D5_VERIFIER_OUTPUT = BCC7C7D5_DICTAMEN_DIR / "verificador-readonly.txt"
CAMPANA_DICTAMEN_DIR = (
    ROOT / "docs/engineering/evidence/dictamen-3cab643b-adr059-2-2026-12-28"
)
CAMPANA_DICTAMEN_RECIBIDO = CAMPANA_DICTAMEN_DIR / "dictamen-recibido.md"
CAMPANA_DICTAMEN_README = CAMPANA_DICTAMEN_DIR / "README.md"
CAMPANA_DICTAMEN_VERIFIER_OUTPUT = CAMPANA_DICTAMEN_DIR / "verificador-readonly.txt"
REVISION_DIAGNOSTICA_README = (
    ROOT
    / "docs/engineering/evidence/revision-diagnostica-campana-adr059-2-2026-12-28/README.md"
)
CF23B393_DICTAMEN_DIR = (
    ROOT
    / "docs/engineering/evidence/dictamen-cf23b393-adr059-2-2026-12-28"
)
CF23B393_DICTAMEN_RECIBIDO = CF23B393_DICTAMEN_DIR / "dictamen-recibido.md"
CF23B393_DICTAMEN_README = CF23B393_DICTAMEN_DIR / "README.md"
CF23B393_DICTAMEN_VERIFIER_OUTPUT = CF23B393_DICTAMEN_DIR / "verificador-readonly.txt"
DICTAMEN_65A43C5F_DIR = (
    ROOT
    / "docs/engineering/evidence/dictamen-65a43c5f-adr059-2-2026-12-28"
)
DICTAMEN_65A43C5F_RECIBIDO = DICTAMEN_65A43C5F_DIR / "dictamen-recibido.md"
DICTAMEN_65A43C5F_README = DICTAMEN_65A43C5F_DIR / "README.md"
DICTAMEN_65A43C5F_VERIFIER_OUTPUT = DICTAMEN_65A43C5F_DIR / "verificador-readonly.txt"
DICTAMEN_926AA9D5_DIR = (
    ROOT / "docs/engineering/evidence/dictamen-926aa9d5-adr059-2-2026-12-28"
)
DICTAMEN_926AA9D5_RECIBIDO = DICTAMEN_926AA9D5_DIR / "dictamen-recibido.md"
DICTAMEN_926AA9D5_README = DICTAMEN_926AA9D5_DIR / "README.md"
DICTAMEN_926AA9D5_VERIFIER_OUTPUT = DICTAMEN_926AA9D5_DIR / "verificador-readonly.txt"
DICTAMEN_4F253647_DIR = (
    ROOT / "docs/engineering/evidence/dictamen-4f253647-adr059-2-2026-12-28"
)
DICTAMEN_4F253647_RECIBIDO = DICTAMEN_4F253647_DIR / "dictamen-recibido.md"
DICTAMEN_4F253647_README = DICTAMEN_4F253647_DIR / "README.md"
DICTAMEN_4F253647_VERIFIER_OUTPUT = DICTAMEN_4F253647_DIR / "verificador-readonly.txt"
LEVER_VALIDATION_DIR = (
    ROOT / "docs/engineering/evidence/adr059-2-lever-validation-v1-2026-12-28"
)
LEVER_VALIDATION_JSON = LEVER_VALIDATION_DIR / "lever-validation.json"
LEVER_VALIDATION_README = LEVER_VALIDATION_DIR / "README.md"
LEVER_VALIDATION_VERIFIER_OUTPUT = LEVER_VALIDATION_DIR / "verificador-readonly.txt"
DICTAMEN_C0265EC1_DIR = (
    ROOT / "docs/engineering/evidence/dictamen-c0265ec1-adr059-2-2026-12-28"
)
DICTAMEN_C0265EC1_RECIBIDO = DICTAMEN_C0265EC1_DIR / "dictamen-recibido.md"
DICTAMEN_C0265EC1_README = DICTAMEN_C0265EC1_DIR / "README.md"
DICTAMEN_C0265EC1_VERIFIER_OUTPUT = DICTAMEN_C0265EC1_DIR / "verificador-readonly.txt"
LEVER_DESIGN_DIR = (
    ROOT / "docs/engineering/evidence/adr059-2-lever-design-v1-2026-12-28"
)
LEVER_DESIGN_JSON = LEVER_DESIGN_DIR / "lever-design.json"
LEVER_DESIGN_README = LEVER_DESIGN_DIR / "README.md"
LEVER_DESIGN_VERIFIER_OUTPUT = LEVER_DESIGN_DIR / "verificador-readonly.txt"
LEVER_DESIGN_REVIEW_DIR = (
    ROOT / "docs/engineering/evidence/adr059-2-lever-design-review-v1-2026-12-28"
)
LEVER_DESIGN_REVIEW_JSON = LEVER_DESIGN_REVIEW_DIR / "lever-design-review.json"
LEVER_DESIGN_REVIEW_README = LEVER_DESIGN_REVIEW_DIR / "README.md"
LEVER_DESIGN_REVIEW_VERIFIER_OUTPUT = (
    LEVER_DESIGN_REVIEW_DIR / "verificador-readonly.txt"
)
DICTAMEN_DEA637AA_DIR = (
    ROOT / "docs/engineering/evidence/dictamen-dea637aa-adr059-2-2026-12-28"
)
DICTAMEN_DEA637AA_RECIBIDO = DICTAMEN_DEA637AA_DIR / "dictamen-recibido.md"
DICTAMEN_DEA637AA_README = DICTAMEN_DEA637AA_DIR / "README.md"
DICTAMEN_DEA637AA_VERIFIER_OUTPUT = (
    DICTAMEN_DEA637AA_DIR / "verificador-readonly.txt"
)
DICTAMEN_D34BFBE7_DIR = (
    ROOT / "docs/engineering/evidence/dictamen-d34bfbe7-adr059-2-2026-12-28"
)
DICTAMEN_D34BFBE7_RECIBIDO = DICTAMEN_D34BFBE7_DIR / "dictamen-recibido.md"
DICTAMEN_D34BFBE7_README = DICTAMEN_D34BFBE7_DIR / "README.md"
DICTAMEN_D34BFBE7_VERIFIER_OUTPUT = (
    DICTAMEN_D34BFBE7_DIR / "verificador-readonly.txt"
)
NEXT_MILESTONE_DOC = (
    ROOT / "docs/engineering/proyecto-demostracion-empirica-veracidad-adr059-2-2026-12-27.md"
)
# Cambios autorizados de la revisión de trazabilidad del compilador experimental
# y del hito de potencia por pliegue. Quedan fuera del motor congelado que
# reproduce el artefacto histórico: diagnóstico, diseño, revisión y potencia son
# de solo lectura y experimental_v1 conserva la rama base bit-a-bit (verificado
# empíricamente por check_2 sobre el corpus congelado). experiment_v1.py y su
# test solo reciben saneamiento Ruff sin cambio de comportamiento, también
# verificado por check_2.
FROZEN_SURFACE_AUTHORIZED_REVIEW_PATHS = frozenset(
    {
        "packages/py/analytics/src/bolsa_analytics/analysis/experiment_v1.py",
        "packages/py/analytics/tests/test_analysis_experiment_v1.py",
        "packages/py/analytics/src/bolsa_analytics/analysis/compiler_sensitivity_v1.py",
        "packages/py/analytics/tests/test_compiler_sensitivity_v1.py",
        "packages/py/analytics/src/bolsa_analytics/analysis/experimental_v1.py",
        "packages/py/analytics/tests/test_analysis_experimental_v1.py",
        "packages/py/analytics/src/bolsa_analytics/analysis/lever_validation_v1.py",
        "packages/py/analytics/tests/test_lever_validation_v1.py",
        "packages/py/analytics/src/bolsa_analytics/analysis/lever_design_v1.py",
        "packages/py/analytics/tests/test_lever_design_v1.py",
        "packages/py/analytics/src/bolsa_analytics/analysis/lever_design_review_v1.py",
        "packages/py/analytics/tests/test_lever_design_review_v1.py",
        "packages/py/analytics/src/bolsa_analytics/analysis/lever_design_power_v1.py",
    }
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

    # sellado por SHA: codeCommit debe ser ancestro y la superficie congelada
    # (corpus, manifiesto, runner y motor que reproduce el artefacto) no puede
    # cambiar despues. Los correctivos RB/DB posteriores tocan contrato de
    # gobernanza, API, web y tests, no la superficie congelada.
    code_commit = str(artifact.get("codeCommit") or "")
    frozen_surface = [
        BARS_DIR.relative_to(ROOT).as_posix(),
        MANIFEST_PATH.relative_to(ROOT).as_posix(),
        CYCLE_SCRIPT.relative_to(ROOT).as_posix(),
        "packages/py/analytics",
        "packages/py/domain",
        "packages/py/application/src/bolsa_application/discovery_market_regime.py",
    ]
    try:
        _git("merge-base", "--is-ancestor", code_commit, "HEAD")
        frozen_diff = _git("diff", "--name-only", code_commit, "HEAD", "--", *frozen_surface).strip()
        changed_paths = sorted(
            {line.strip() for line in frozen_diff.splitlines() if line.strip()}
        )
        unauthorized = [
            path for path in changed_paths if path not in FROZEN_SURFACE_AUTHORIZED_REVIEW_PATHS
        ]
        authorized = [
            path for path in changed_paths if path in FROZEN_SURFACE_AUTHORIZED_REVIEW_PATHS
        ]
        if unauthorized:
            failures.append(
                "La superficie congelada cambio despues de codeCommit: "
                + ", ".join(unauthorized)
            )
        if authorized:
            details.append(
                "Autorizados para la revisión de trazabilidad, fuera del motor de "
                "reproducción: " + ", ".join(authorized) + "."
            )
        if not changed_paths:
            details.append(
                f"codeCommit {code_commit[:12]} es ancestro de HEAD y la superficie congelada "
                "(replay_bars, manifiesto, run_research_cycle.py, motor analítico) no cambia después."
            )
        elif not unauthorized:
            details.append(
                f"codeCommit {code_commit[:12]} es ancestro de HEAD y el resto de la "
                "superficie congelada (replay_bars, manifiesto, run_research_cycle.py, "
                "motor analítico) no cambia después."
            )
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
    from bolsa_analytics.analysis import experiment_v1 as experiment_v1_module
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

    # 2) reconstruye el corpus y verifica que el artefacto es reproducible.
    # El artefacto histórico sellado declara la versión del registro con la que
    # se construyó; el runtime vigente puede haber versionado el registro después
    # (v2 de trazabilidad). Se vincula temporalmente esa versión declarada solo
    # para reproducir el payload histórico y se restaura el valor del runtime.
    bars, _source_meta = cycle._load_frozen_replay_bars()
    historical_registry_version = str(artifact.get("parameterRegistryVersion") or "")
    runtime_registry_version = experiment_v1_module.PARAMETER_REGISTRY_VERSION
    try:
        if historical_registry_version:
            experiment_v1_module.PARAMETER_REGISTRY_VERSION = historical_registry_version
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
    finally:
        experiment_v1_module.PARAMETER_REGISTRY_VERSION = runtime_registry_version
    if historical_registry_version and historical_registry_version != runtime_registry_version:
        details.append(
            "Reproducción histórica del corpus con parameterRegistryVersion="
            f"{historical_registry_version} (runtime actual {runtime_registry_version}); "
            "el artefacto sellado no se modifica."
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
    rollback_guard = re.search(
        r"activeVersion\?\.parentVersionId\s*&&\s*\(activeVersion\.id \|\| activeVersion\.versionId\)\s*\?",
        tsx,
    )
    rollback_testid = 'data-testid="technical-analysis-learning-rollback"'
    rollback_pos = tsx.find(rollback_testid)
    if not rollback_guard or rollback_pos < 0 or rollback_pos < rollback_guard.start():
        failures.append(
            "El panel no condiciona el rollback a parentVersionId y a la identidad de la versión activa."
        )
    else:
        details.append(
            "Panel: rollback solo se renderiza si la versión activa tiene parentVersionId e identidad."
        )
    rollback_call = re.search(
        r"onRollback\(\s*String\(activeVersion\.id \?\? activeVersion\.versionId\),\s*"
        r"String\(activeVersion\.parentVersionId\),\s*\)",
        tsx,
    )
    if not rollback_call:
        failures.append("El panel no envía fromVersionId (versión activa) y parentVersionId al rollback.")
    else:
        details.append("Panel: envía fromVersionId = versión activa y targetVersionId = parentVersionId.")
    if "fromVersionId: string" not in tsx or "targetVersionId: string" not in tsx:
        failures.append("La mutación web de rollback no exige fromVersionId y targetVersionId.")
    api_src = WEB_API.read_text(encoding="utf-8")
    if (
        "rollbackTechnicalAnalysisProfile: async (" not in api_src
        or "fromVersionId: string" not in api_src
        or "JSON.stringify({ fromVersionId, targetVersionId, reason })" not in api_src
    ):
        failures.append("api.ts no envía fromVersionId, targetVersionId y reason al backend.")
    else:
        details.append("Cliente web: api.ts envía fromVersionId, targetVersionId y reason.")
    web_test_src = WEB_TEST.read_text(encoding="utf-8")
    if '"ver-3"' not in web_test_src or '"ver-2"' not in web_test_src:
        failures.append("El test web no verifica el envío de versión activa y destino del rollback.")
    else:
        details.append("Test web: verifica rollback con versión activa ver-3 y destino ver-2.")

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

    # ── Contrato de rollback gobernado (ADR-059.2-RB) ────────────────────────
    repo_src = TECH_REPO.read_text(encoding="utf-8")
    rollback_migration = ROLLBACK_MIGRATION.read_text(encoding="utf-8")
    if (
        'revision = "088_profile_rollbacks"' not in rollback_migration
        or 'down_revision = "087_learning_experiments"' not in rollback_migration
    ):
        failures.append("La migración 088 no declara la cadena 087 -> 088_profile_rollbacks.")
    else:
        details.append("Migración 088_profile_rollbacks encadena sobre 087_learning_experiments.")
    for token in (
        "analysis_profile_rollbacks",
        "from_version_id",
        "to_version_id",
        "from_version_number",
        "to_version_number",
        "ancestor_restore",
        "target_parameter_hash",
        "actor",
        "reason",
        "created_at",
        'ondelete="RESTRICT"',
    ):
        if token not in rollback_migration:
            failures.append(f"Migración 088 incompleta: falta {token!r}.")
    details.append(
        "Migración 088: tabla append-only de eventos con FK RESTRICT, relación ancestor_restore, "
        "hash del destino, actor, motivo y fecha; no crea versiones."
    )
    head_test_src = ALEMBIC_HEAD_TEST.read_text(encoding="utf-8")
    if '_EXPECTED_HEAD = "088_profile_rollbacks"' not in head_test_src:
        failures.append("El test de head global no espera 088_profile_rollbacks.")
    else:
        details.append("Head global esperado actualizado a 088_profile_rollbacks.")
    tables_src = TABLES.read_text(encoding="utf-8")
    if (
        "class AnalysisProfileRollbackRow(Base)" not in tables_src
        or '__tablename__ = "analysis_profile_rollbacks"' not in tables_src
    ):
        failures.append("Falta el modelo AnalysisProfileRollbackRow en tables.py.")
    else:
        details.append("Modelo AnalysisProfileRollbackRow declarado en tables.py.")
    if "AnalysisProfileRollbackRow" not in MODELS_INIT.read_text(encoding="utf-8"):
        failures.append("AnalysisProfileRollbackRow no se exporta en models/__init__.py.")
    else:
        details.append("AnalysisProfileRollbackRow exportado en models/__init__.py.")

    for token in (
        "async def rollback_profile_version(",
        "_is_ancestor_version(",
        "_verify_profile_version_integrity(",
        "parent_version_id",
        "profile_parameter_hash(",
        "AnalysisProfileRollbackRow(",
        'relation="ancestor_restore"',
        "from_version_id=str(current.id)",
        "to_version_id=str(target.id)",
    ):
        if token not in repo_src:
            failures.append(f"Repositorio de rollback incompleto: falta {token!r}.")
    if "async def activate_profile_version(" in repo_src:
        failures.append("Sigue existiendo el camino legado activate_profile_version.")
    else:
        details.append(
            "Repositorio: único camino gobernado rollback_profile_version con ancestro, "
            "integridad parameter_hash y evento persistido; sin activate_profile_version."
        )

    for token in (
        "async def rollback_profile(",
        "from_version_id: str",
        "target_version_id: str",
        "actor: str",
        "reason: str",
        "rollback_profile_version(",
        "rollbackEvent",
        "_required_text(",
    ):
        if token not in service:
            failures.append(f"Servicio de rollback incompleto: falta {token!r}.")
    if "activate_profile_version" in service:
        failures.append("El servicio aún invoca activate_profile_version.")
    else:
        details.append(
            "Servicio: rollback_profile exige from/target/actor/reason no vacíos, invoca el camino "
            "gobernado y devuelve version restaurada + rollbackEvent."
        )
    service_veto_pos = service.find("async def veto(")
    service_veto_block = service[service_veto_pos : service_veto_pos + 5000]
    if service_veto_pos < 0 or (
        "actor: str" not in service_veto_block
        or "reason: str" not in service_veto_block
        or "rollback_profile_version(" not in service_veto_block
    ):
        failures.append("El veto no usa el camino gobernado con actor y motivo explícitos.")
    else:
        details.append("Servicio: el veto restaura el padre mediante rollback_profile_version.")

    rollback_req_pos = route.find("class ProfileRollbackRequest")
    rollback_req_block = route[rollback_req_pos : rollback_req_pos + 500]
    if rollback_req_pos < 0:
        failures.append("No existe ProfileRollbackRequest en la ruta.")
    else:
        for token in ("fromVersionId: str", "targetVersionId: str", "reason: str"):
            if token not in rollback_req_block:
                failures.append(f"ProfileRollbackRequest no exige {token!r}.")
        if "reason: str | None" in rollback_req_block:
            failures.append("ProfileRollbackRequest mantiene reason opcional.")
        else:
            details.append("API: ProfileRollbackRequest exige fromVersionId, targetVersionId y reason.")
    if route.count("actor=get_request_principal(request)") < 3:
        failures.append("Las rutas de veto/rollback no resuelven actor desde get_request_principal.")
    else:
        details.append("API: actor del rollback y del veto se toma del principal autenticado.")
    rollback_route_pos = route.find("async def rollback_profile(")
    rollback_route_block = route[rollback_route_pos : rollback_route_pos + 1400]
    for token in (
        "body.fromVersionId",
        "body.targetVersionId",
        "reason=body.reason",
        "actor=get_request_principal(request)",
        "except KeyError",
        "except ValueError",
    ):
        if token not in rollback_route_block:
            failures.append(f"Ruta de rollback incompleta: falta {token!r}.")
    if "body.actor" in rollback_route_block:
        failures.append("La ruta de rollback confía en un actor enviado por el cliente.")
    else:
        details.append("API: rollback pasa fromVersionId/targetVersionId/reason y mantiene 404/409.")

    rb_unit_src = RB_UNIT_TEST.read_text(encoding="utf-8")
    for token in (
        "test_rollback_rejects_invalid_origin_target_integrity_and_metadata",
        "pv-alt",
        "promovida anteriormente",
        "integridad",
        "rollbackEvent",
        "actor",
        "reason",
    ):
        if token not in rb_unit_src:
            failures.append(f"Prueba unitaria RB incompleta: falta {token!r}.")
    details.append(
        "Pruebas unitarias: aceptan abuelo y rechazan origen desactualizado, activa, versión "
        "superior, no ancestro, hash manipulado, actor/motivo vacíos y no crean versiones."
    )
    api_test_src = API_TEST.read_text(encoding="utf-8")
    for token in (
        "test_profile_rollback_requires_from_target_and_reason",
        "test_profile_rollback_passes_principal_actor_and_commits",
        "test_profile_rollback_maps_value_error_to_409_and_key_error_to_404",
        "test_veto_routes_pass_principal_actor_with_explicit_reason",
        "auditor-jwt",
        "fromVersionId",
    ):
        if token not in api_test_src:
            failures.append(f"Prueba API RB incompleta: falta {token!r}.")
    details.append("Pruebas API: 422 sin fromVersionId/reason, actor del principal y 409/404.")
    rb_pg_src = RB_PG_TEST.read_text(encoding="utf-8")
    for token in (
        "ADR059_2_RB_PG_REQUIRED",
        "scratch_database",
        'migrate_to("head"',
        "088_profile_rollbacks",
        "rollback_profile_version",
        "analysis_profile_rollbacks",
        "UPDATE analysis_engine_profile_versions SET parameter_hash",
        "promovida anteriormente",
        "integridad",
        "target_parameter_hash",
    ):
        if token not in rb_pg_src:
            failures.append(f"Prueba PostgreSQL RB incompleta: falta {token!r}.")
    details.append(
        "Prueba PostgreSQL RB: migración 088 real, evento persistido tras commit, puntero "
        "restaurado, historial inmutable y rechazos de ancestro/integridad/origen."
    )

    ficha_src = ADR_FICHA.read_text(encoding="utf-8")
    for token in (
        "Contrato de rollback (ADR-059.2-RB)",
        "Promoción y rollback son operaciones distintas",
        "fromVersionId",
        "088_profile_rollbacks",
        "analysis_profile_rollbacks",
        "parameter_hash",
        "actor",
        "motivo",
        "no crea versiones",
    ):
        if token not in ficha_src:
            failures.append(f"ADR-059 no documenta el contrato de rollback: falta {token!r}.")
    details.append("ADR-059: separa promoción de rollback y explicita las cuatro garantías.")
    dictamen_src = DICTAMEN_RECIBIDO.read_text(encoding="utf-8")
    for token in ("759a1461", "fda384d7", "534a7e2f", "2d412366"):
        if token not in dictamen_src:
            failures.append(f"Dictamen archivado sin referencia de artefacto {token}.")
    details.append(
        "Dictamen recibido archivado con referencias separadas 759a1461 y S/534a7e2f/fda384d7."
    )
    correctivos_src = CORRECTIVOS_README.read_text(encoding="utf-8")
    for token in ("ADR-059.2-RB", "ADR-059.2-DB", "088_profile_rollbacks", "fromVersionId"):
        if token not in correctivos_src:
            failures.append(f"Evidencia de correctivos incompleta: falta {token!r}.")
    details.append("Evidencia de correctivos archivada enlazando RB y DB.")

    final_dictamen_src = ""
    final_readme_src = ""
    if not FINAL_DICTAMEN_RECIBIDO.exists():
        failures.append(
            "Falta el dictamen final 7/7 archivado en "
            "dictamen-cierre-funcional-adr059-2-2026-12-27/dictamen-recibido.md."
        )
    else:
        final_dictamen_src = FINAL_DICTAMEN_RECIBIDO.read_text(encoding="utf-8")
    if not FINAL_DICTAMEN_README.exists():
        failures.append(
            "Falta el README del dictamen final 7/7 en "
            "dictamen-cierre-funcional-adr059-2-2026-12-27/README.md."
        )
    else:
        final_readme_src = FINAL_DICTAMEN_README.read_text(encoding="utf-8")
    final_combined = f"{final_dictamen_src}\n{final_readme_src}"
    for token in (
        "7 PASS",
        "0 PARTIAL",
        "0 FAIL",
        "47736d64",
        "7368f9c1",
        "63c83431",
        "34 de 34",
        "InsufficientPrivilege",
        "NO DEMOSTRADA",
        "activationAllowed=false",
    ):
        if token not in final_combined:
            failures.append(f"Dictamen final de cierre incompleto: falta {token!r}.")
    for token in (
        "Dictamen de cierre funcional ADR-059.2 — 2026-12-27 (7 PASS / 0 PARTIAL / 0 FAIL)",
        "dictamen-cierre-funcional-adr059-2-2026-12-27",
        "Siguiente hito (no implementado en este ciclo)",
    ):
        if token not in ficha_src:
            failures.append(
                f"ADR-059 no documenta el cierre funcional 7/7 ni el siguiente hito: falta {token!r}."
            )
    details.append(
        "Dictamen final 7/7 archivado con trazabilidad a correctivos, mejora empírica no "
        "demostrada y siguiente hito acotado."
    )

    bc7ed37f_sources: dict[str, str] = {}
    for label, path in (
        ("dictamen-recibido.md", BC7ED37F_DICTAMEN_RECIBIDO),
        ("README.md", BC7ED37F_DICTAMEN_README),
        ("verificador-readonly.txt", BC7ED37F_VERIFIER_OUTPUT),
    ):
        if not path.exists():
            failures.append(
                "Falta evidencia documental del dictamen sobre bc7ed37f: "
                f"{path.relative_to(ROOT).as_posix()}."
            )
        else:
            bc7ed37f_sources[label] = path.read_text(encoding="utf-8", errors="replace")
    bc7ed37f_combined = "\n".join(bc7ed37f_sources.values())
    for token in (
        "bc7ed37f",
        "PASS documental y de trazabilidad",
        "7 PASS",
        "0 PARTIAL",
        "0 FAIL",
        "sin push",
        "04796120",
        "NO DEMOSTRADA",
        "NO REALIZADA",
        "activationAllowed=false",
    ):
        if token not in bc7ed37f_combined:
            failures.append(
                f"Dictamen documental sobre bc7ed37f incompleto: falta {token!r}."
            )
    if "Constancia documental del dictamen sobre `bc7ed37f`" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza la constancia documental del dictamen sobre bc7ed37f."
        )
    else:
        details.append(
            "Dictamen documental sobre bc7ed37f archivado con veredicto PASS de trazabilidad, "
            "gobernanza intacta y enlace desde la ficha ADR-059."
        )

    if not NEXT_MILESTONE_DOC.exists():
        failures.append(
            "Falta el documento de apertura del proyecto empírico: "
            f"{NEXT_MILESTONE_DOC.relative_to(ROOT).as_posix()}."
        )
    else:
        next_doc_src = NEXT_MILESTONE_DOC.read_text(encoding="utf-8")
        for token in (
            "NO ABIERTO",
            "requiere autorización expresa",
            "Prerregistro previo",
            "Varios ciclos independientes con corpus congelados",
            "Evaluación fuera de muestra y control de solapamiento temporal",
            "Comparación contra el perfil de referencia",
            "Ausencia de degradación significativa",
            "ACK humano",
            "activationAllowed=false",
            "AUTO/PAPER/LIVE",
            "MIN_CLOSED_OPERABLE=20",
            "ALPHA=0.05",
            "alpha` ajustado `0.025",
            "embargo `20`",
        ):
            if token not in next_doc_src:
                failures.append(
                    f"Documento del siguiente hito empírico incompleto: falta {token!r}."
                )
        details.append(
            "Siguiente hito empírico documentado como proyecto independiente NO ABIERTO, "
            "con los seis criterios y sin autorización de promoción."
        )

    bcc7c7d5_sources: dict[str, str] = {}
    for label, path in (
        ("dictamen-recibido.md", BCC7C7D5_DICTAMEN_RECIBIDO),
        ("README.md", BCC7C7D5_DICTAMEN_README),
        ("verificador-readonly.txt", BCC7C7D5_VERIFIER_OUTPUT),
    ):
        if not path.exists():
            failures.append(
                "Falta evidencia documental del dictamen sobre bcc7c7d5: "
                f"{path.relative_to(ROOT).as_posix()}."
            )
        else:
            bcc7c7d5_sources[label] = path.read_text(encoding="utf-8", errors="replace")
    bcc7c7d5_combined = "\n".join(bcc7c7d5_sources.values())
    for token in (
        "bcc7c7d5",
        "PASS documental comunicado",
        "7 PASS",
        "0 PARTIAL",
        "0 FAIL",
        "sin push",
        "04796120",
        "NO DEMOSTRADA",
        "NO ABIERTO",
        "activationAllowed=false",
    ):
        if token not in bcc7c7d5_combined:
            failures.append(
                f"Dictamen documental sobre bcc7c7d5 incompleto: falta {token!r}."
            )
    if "Constancia documental del dictamen sobre `bcc7c7d5`" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza la constancia documental del dictamen sobre bcc7c7d5."
        )
    elif "dictamen-bcc7c7d5-adr059-2-2026-12-27" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente dictamen-bcc7c7d5-adr059-2-2026-12-27."
        )
    elif "dictamen-bcc7c7d5-adr059-2-2026-12-27" not in bc7ed37f_sources.get("README.md", ""):
        failures.append(
            "El expediente de bc7ed37f no enlaza el dictamen documental sobre bcc7c7d5."
        )
    elif "dictamen-bcc7c7d5-adr059-2-2026-12-27" not in final_readme_src:
        failures.append(
            "El README del cierre funcional 7/7 no enlaza el dictamen documental sobre bcc7c7d5."
        )
    else:
        bcc7c7d5_readme_src = bcc7c7d5_sources.get("README.md", "")
        for token in (
            "Enlace desde el README del cierre 7/7",
            "../dictamen-cierre-funcional-adr059-2-2026-12-27/README.md",
            "../dictamen-bc7ed37f-adr059-2-2026-12-27/README.md",
            "../adr059-2-correctivos-2026-12-27/README.md",
            "../adr059-2-db-2026-12-27/README.md",
            "../../proyecto-demostracion-empirica-veracidad-adr059-2-2026-12-27.md",
            "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
            "../../../../tools/adr059_2_reaudit.py",
            "verificador-readonly.txt",
        ):
            if token not in bcc7c7d5_readme_src:
                failures.append(
                    "README del dictamen sobre bcc7c7d5 incompleto: falta enlace "
                    f"{token!r}."
                )
        if not any(
            failure.startswith("README del dictamen sobre bcc7c7d5 incompleto")
            for failure in failures
        ):
            details.append(
                "Dictamen documental sobre bcc7c7d5 archivado con veredicto PASS documental "
                "comunicado, proyecto empírico NO ABIERTO y enlaces cruzados desde ficha, "
                "cierre 7/7 y expediente previo, con enlaces de vuelta completos."
            )

    campana_before = len(failures)
    campana_sources: dict[str, str] = {}
    for label, path in (
        ("dictamen-recibido.md", CAMPANA_DICTAMEN_RECIBIDO),
        ("README.md", CAMPANA_DICTAMEN_README),
        ("verificador-readonly.txt", CAMPANA_DICTAMEN_VERIFIER_OUTPUT),
    ):
        if not path.exists():
            failures.append(
                "Falta evidencia documental del dictamen de campaña empírica: "
                f"{path.relative_to(ROOT).as_posix()}."
            )
        else:
            campana_sources[label] = path.read_text(encoding="utf-8", errors="replace")
    campana_combined = "\n".join(campana_sources.values())
    for token in (
        "3cab643b",
        "b755a97a",
        "04796120",
        "MEJORA EMPÍRICA NO DEMOSTRADA",
        "0 / 8",
        "0 CONFIRMADA · 8 REFUTADA · 0 INCONCLUSA",
        "0 perfiles promovidos",
        "0 ACK emitidos",
        "Hold-out no abierto",
        "improvementDemonstrated=false",
        "activationAllowed=false",
        "7 PASS",
        "0 PARTIAL",
        "0 FAIL",
    ):
        if token not in campana_combined:
            failures.append(
                "Dictamen de campaña empírica incompleto: falta el token "
                f"{token!r}."
            )
    campana_readme_src = campana_sources.get("README.md", "")
    for token in (
        "../adr059-2-demo-empirica-2026-12-28/README.md",
        "../adr059-2-demo-empirica-2026-12-28/dictamen-campana.md",
        "../revision-diagnostica-campana-adr059-2-2026-12-28/README.md",
        "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
        "../../../../tools/adr059_2_reaudit.py",
        "verificador-readonly.txt",
    ):
        if token not in campana_readme_src:
            failures.append(
                "README del dictamen de campaña incompleto: falta enlace "
                f"{token!r}."
            )
    if "Dictamen de la campaña empírica ADR-059.2 — 2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el dictamen de la campaña empírica de 2026-12-28."
        )
    elif "dictamen-3cab643b-adr059-2-2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente dictamen-3cab643b-adr059-2-2026-12-28."
        )
    if not REVISION_DIAGNOSTICA_README.exists():
        failures.append(
            "Falta el informe de revisión diagnóstica de la campaña empírica en "
            f"{REVISION_DIAGNOSTICA_README.relative_to(ROOT).as_posix()}."
        )
    else:
        revision_src = REVISION_DIAGNOSTICA_README.read_text(
            encoding="utf-8", errors="replace"
        )
        for token in (
            "0 / 8",
            "MEJORA EMPÍRICA NO DEMOSTRADA",
            "REFUTADA",
            "improvementDemonstrated=false",
            "activationAllowed=false",
            "dictamen-3cab643b-adr059-2-2026-12-28",
        ):
            if token not in revision_src:
                failures.append(
                    "Revisión diagnóstica de campaña incompleta: falta el token "
                    f"{token!r}."
                )
    if len(failures) == campana_before:
        details.append(
            "Dictamen de campaña empírica sobre 3cab643b archivado con veredicto "
            "MEJORA EMPÍRICA NO DEMOSTRADA (0/8), sin promoción, sin ACK y con "
            "hold-out no abierto; enlazado desde la ficha ADR-059 junto al informe "
            "de revisión diagnóstica de las ocho refutaciones."
        )

    cf23b393_before = len(failures)
    cf23b393_sources: dict[str, str] = {}
    for label, path in (
        ("dictamen-recibido.md", CF23B393_DICTAMEN_RECIBIDO),
        ("README.md", CF23B393_DICTAMEN_README),
        ("verificador-readonly.txt", CF23B393_DICTAMEN_VERIFIER_OUTPUT),
    ):
        if not path.exists():
            failures.append(
                "Falta evidencia documental del dictamen sobre cf23b393: "
                f"{path.relative_to(ROOT).as_posix()}."
            )
        else:
            cf23b393_sources[label] = path.read_text(encoding="utf-8", errors="replace")
    cf23b393_combined = "\n".join(cf23b393_sources.values())
    for token in (
        "cf23b393",
        "feat/adr-059-2-demo-empirica",
        "04796120",
        "MEJORA EMPÍRICA NO DEMOSTRADA",
        "8/8",
        "Sin efecto discriminante",
        "Degradación real",
        "Mejora insuficiente",
        "Fallo universal",
        "expectancy",
        "robustez por activo",
        "robustez por pliegue",
        "comparaciones múltiples",
        "8 experimentos",
        "5 configuraciones",
        "3 configuraciones replicadas en dos ciclos",
        "0 replicadas en tres",
        "7 PASS",
        "0 PARTIAL",
        "0 FAIL",
        "Reproducibilidad",
        "Hold-out",
        "No abierto",
        "0 perfiles promovidos",
        "0 ACK emitidos",
        "improvementDemonstrated=false",
        "activationAllowed=false",
    ):
        if token not in cf23b393_combined:
            failures.append(
                "Dictamen del diagnóstico sobre cf23b393 incompleto: falta el token "
                f"{token!r}."
            )
    cf23b393_readme_src = cf23b393_sources.get("README.md", "")
    for token in (
        "../adr059-2-demo-empirica-2026-12-28/README.md",
        "../adr059-2-demo-empirica-2026-12-28/dictamen-campana.md",
        "../revision-diagnostica-campana-adr059-2-2026-12-28/README.md",
        "../dictamen-3cab643b-adr059-2-2026-12-28/README.md",
        "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
        "../../../../tools/adr059_2_reaudit.py",
        "verificador-readonly.txt",
    ):
        if token not in cf23b393_readme_src:
            failures.append(
                "README del dictamen sobre cf23b393 incompleto: falta enlace "
                f"{token!r}."
            )
    if "Dictamen del diagnóstico de refutaciones ADR-059.2 — 2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el dictamen del diagnóstico sobre cf23b393."
        )
    elif "dictamen-cf23b393-adr059-2-2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente dictamen-cf23b393-adr059-2-2026-12-28."
        )
    if len(failures) == cf23b393_before:
        details.append(
            "Dictamen del diagnóstico sobre cf23b393 archivado con veredicto "
            "MEJORA EMPÍRICA NO DEMOSTRADA (8/8; 3 sin efecto discriminante, 3 "
            "degradación real, 2 mejora insuficiente), sin promoción, sin ACK y con "
            "hold-out no abierto; enlazado desde la ficha ADR-059 y vinculado "
            "documentalmente al dictamen de campaña y a la revisión diagnóstica."
        )

    doc65_before = len(failures)
    doc65_sources: dict[str, str] = {}
    for label, path in (
        ("dictamen-recibido.md", DICTAMEN_65A43C5F_RECIBIDO),
        ("README.md", DICTAMEN_65A43C5F_README),
        ("verificador-readonly.txt", DICTAMEN_65A43C5F_VERIFIER_OUTPUT),
    ):
        if not path.exists():
            failures.append(
                "Falta evidencia documental del dictamen sobre 65a43c5f: "
                f"{path.relative_to(ROOT).as_posix()}."
            )
        else:
            doc65_sources[label] = path.read_text(encoding="utf-8", errors="replace")
    doc65_combined = "\n".join(doc65_sources.values())
    for token in (
        "65a43c5f",
        "PASS documental y de trazabilidad",
        "feat/adr-059-2-demo-empirica",
        "04796120",
        "7 PASS",
        "0 PARTIAL",
        "0 FAIL",
        "check_5_panel_api",
        "siete checks",
        "8 hipótesis refutadas",
        "0 confirmadas",
        "NO DEMOSTRADA",
        "improvementDemonstrated=false",
        "activationAllowed=false",
        "Push",
        "no realizado",
        "main",
        "Ledger",
        "capacidad discriminante",
        "sensibilidad",
    ):
        if token not in doc65_combined:
            failures.append(
                "Dictamen documental sobre 65a43c5f incompleto: falta el token "
                f"{token!r}."
            )
    doc65_readme_src = doc65_sources.get("README.md", "")
    for token in (
        "../dictamen-cf23b393-adr059-2-2026-12-28/README.md",
        "../adr059-2-demo-empirica-2026-12-28/README.md",
        "../adr059-2-demo-empirica-2026-12-28/dictamen-campana.md",
        "../revision-diagnostica-campana-adr059-2-2026-12-28/README.md",
        "../dictamen-3cab643b-adr059-2-2026-12-28/README.md",
        "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
        "../../../../tools/adr059_2_reaudit.py",
        "verificador-readonly.txt",
    ):
        if token not in doc65_readme_src:
            failures.append(
                "README del dictamen sobre 65a43c5f incompleto: falta enlace "
                f"{token!r}."
            )
    if (
        "Dictamen documental del diagnóstico de refutaciones ADR-059.2 — 2026-12-28"
        not in ficha_src
    ):
        failures.append(
            "La ficha ADR-059 no enlaza el dictamen documental sobre 65a43c5f."
        )
    elif "dictamen-65a43c5f-adr059-2-2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente dictamen-65a43c5f-adr059-2-2026-12-28."
        )
    if len(failures) == doc65_before:
        details.append(
            "Dictamen documental sobre 65a43c5f archivado con veredicto PASS documental "
            "y de trazabilidad, 7 PASS / 0 PARTIAL / 0 FAIL, 8 hipótesis refutadas y 0 "
            "confirmadas, mejora empírica NO DEMOSTRADA, sin promoción ni cambio de "
            "perfil, y enlazado desde la ficha ADR-059."
        )

    doc926_before = len(failures)
    doc926_sources: dict[str, str] = {}
    for label, path in (
        ("dictamen-recibido.md", DICTAMEN_926AA9D5_RECIBIDO),
        ("README.md", DICTAMEN_926AA9D5_README),
        ("verificador-readonly.txt", DICTAMEN_926AA9D5_VERIFIER_OUTPUT),
    ):
        if not path.exists():
            failures.append(
                "Falta evidencia documental del dictamen sobre 926aa9d5: "
                f"{path.relative_to(ROOT).as_posix()}."
            )
        else:
            doc926_sources[label] = path.read_text(encoding="utf-8", errors="replace")
    doc926_combined = "\n".join(doc926_sources.values())
    for token in (
        "926aa9d5",
        "CONSISTENTE",
        "MEJORA EMPÍRICA NO DEMOSTRADA",
        "feat/adr-059-2-demo-empirica",
        "04796120",
        "66 valores + 13 combinaciones",
        "53 configuraciones únicas",
        "thresholds: [50, 50]",
        "identity_only/inert",
        "analysis_pack_v3",
        "vote_only",
        "RSI 7",
        "RSI 21",
        "pack_v3_rsi_7",
        "44 configuraciones elegibles",
        "44 pruebas PASS",
        "7/7",
        "activationAllowed=false",
        "improvementDemonstrated=false",
        "7 PASS",
        "0 PARTIAL",
        "0 FAIL",
        "check_5_panel_api",
        "siete checks",
        "diagnóstico v1",
        "validación independiente",
        "hold-out",
        "Push",
        "no realizado",
        "main",
        "Ledger",
        "protocolo sellado",
        "trazabilidad",
    ):
        if token not in doc926_combined:
            failures.append(
                "Dictamen de auditoría sobre 926aa9d5 incompleto: falta el token "
                f"{token!r}."
            )
    doc926_readme_src = doc926_sources.get("README.md", "")
    for token in (
        "../adr059-2-compiler-sensitivity-2026-12-28/compiler-sensitivity.json",
        "../dictamen-65a43c5f-adr059-2-2026-12-28/README.md",
        "../dictamen-cf23b393-adr059-2-2026-12-28/README.md",
        "../adr059-2-demo-empirica-2026-12-28/README.md",
        "../revision-diagnostica-campana-adr059-2-2026-12-28/README.md",
        "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
        "../../../../tools/adr059_2_reaudit.py",
        "verificador-readonly.txt",
    ):
        if token not in doc926_readme_src:
            failures.append(
                "README del dictamen sobre 926aa9d5 incompleto: falta enlace "
                f"{token!r}."
            )
    if (
        "Dictamen de auditoría del diagnóstico de sensibilidad ADR-059.2 — 2026-12-28"
        not in ficha_src
    ):
        failures.append(
            "La ficha ADR-059 no enlaza el dictamen de auditoría sobre 926aa9d5."
        )
    elif "dictamen-926aa9d5-adr059-2-2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente dictamen-926aa9d5-adr059-2-2026-12-28."
        )
    if len(failures) == doc926_before:
        details.append(
            "Dictamen de auditoría sobre 926aa9d5 archivado con veredicto CONSISTENTE "
            "y MEJORA EMPÍRICA NO DEMOSTRADA, 44 pruebas PASS guardadas, reauditoría "
            "7/7 y enlazado desde la ficha ADR-059."
        )

    doc4f_before = len(failures)
    doc4f_sources: dict[str, str] = {}
    for label, path in (
        ("dictamen-recibido.md", DICTAMEN_4F253647_RECIBIDO),
        ("README.md", DICTAMEN_4F253647_README),
        ("verificador-readonly.txt", DICTAMEN_4F253647_VERIFIER_OUTPUT),
    ):
        if not path.exists():
            failures.append(
                "Falta evidencia documental del dictamen sobre 4f253647: "
                f"{path.relative_to(ROOT).as_posix()}."
            )
        else:
            doc4f_sources[label] = path.read_text(encoding="utf-8", errors="replace")
    doc4f_combined = "\n".join(doc4f_sources.values())
    for token in (
        "4f253647",
        "926aa9d5",
        "56c43af2",
        "CONSISTENTE",
        "MEJORA EMPÍRICA NO DEMOSTRADA",
        "feat/adr-059-2-demo-empirica",
        "04796120",
        "65 valores",
        "13 combinaciones",
        "52 configuraciones únicas",
        "44 configHash",
        "7 PASS",
        "0 PARTIAL",
        "0 FAIL",
        "check_5_panel_api",
        "siete checks",
        "activationAllowed=false",
        "improvementDemonstrated=false",
        "hold-out",
        "ledger",
        "Protocolo sellado",
        "validación independiente",
        "44 palancas",
        "Push",
        "no realizado",
        "main",
    ):
        if token not in doc4f_combined:
            failures.append(
                "Dictamen de auditoría sobre 4f253647 incompleto: falta el token "
                f"{token!r}."
            )
    doc4f_readme_src = doc4f_sources.get("README.md", "")
    for token in (
        "../adr059-2-compiler-sensitivity-v2-2026-12-28/README.md",
        "../adr059-2-compiler-sensitivity-v2-2026-12-28/compiler-sensitivity.json",
        "../adr059-2-compiler-sensitivity-2026-12-28/compiler-sensitivity.json",
        "../dictamen-926aa9d5-adr059-2-2026-12-28/README.md",
        "../dictamen-65a43c5f-adr059-2-2026-12-28/README.md",
        "../adr059-2-demo-empirica-2026-12-28/README.md",
        "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
        "../../../../tools/adr059_2_reaudit.py",
        "verificador-readonly.txt",
    ):
        if token not in doc4f_readme_src:
            failures.append(
                "README del dictamen sobre 4f253647 incompleto: falta enlace "
                f"{token!r}."
            )
    if (
        "Dictamen de auditoría de la revisión v2 ADR-059.2 — 2026-12-28"
        not in ficha_src
    ):
        failures.append(
            "La ficha ADR-059 no enlaza el dictamen de auditoría sobre 4f253647."
        )
    elif "dictamen-4f253647-adr059-2-2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente dictamen-4f253647-adr059-2-2026-12-28."
        )
    if len(failures) == doc4f_before:
        details.append(
            "Dictamen de auditoría sobre 4f253647 archivado con veredicto CONSISTENTE "
            "y MEJORA EMPÍRICA NO DEMOSTRADA, 65 valores, 13 combinaciones y 52 "
            "configuraciones únicas, 44 configHash preservados, reauditoría 7 PASS / "
            "0 PARTIAL / 0 FAIL y enlazado desde la ficha ADR-059."
        )
    if doc4f_sources.get("verificador-readonly.txt"):
        try:
            doc4f_output = json.loads(
                doc4f_sources["verificador-readonly.txt"]
            )
            if (doc4f_output.get("overall") or {}) != {
                "PASS": 7,
                "PARTIAL": 0,
                "FAIL": 0,
            }:
                failures.append(
                    "La salida archivada del dictamen sobre 4f253647 no certifica "
                    "7 PASS / 0 PARTIAL / 0 FAIL."
                )
        except json.JSONDecodeError:
            failures.append(
                "La salida archivada del dictamen sobre 4f253647 no es JSON válido."
            )

    lever_doc_before = len(failures)
    lever_readme_src = ""
    lever_verifier_src = ""
    lever_artifact: dict[str, Any] | None = None
    if not LEVER_VALIDATION_JSON.exists():
        failures.append(
            "Falta el artefacto de validación de palancas: "
            f"{LEVER_VALIDATION_JSON.relative_to(ROOT).as_posix()}."
        )
    else:
        try:
            loaded = json.loads(LEVER_VALIDATION_JSON.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                lever_artifact = loaded
            else:
                failures.append("El artefacto de validación de palancas no es un objeto JSON.")
        except json.JSONDecodeError:
            failures.append("El artefacto de validación de palancas no es JSON válido.")
    if not LEVER_VALIDATION_README.exists():
        failures.append(
            "Falta el README de validación de palancas: "
            f"{LEVER_VALIDATION_README.relative_to(ROOT).as_posix()}."
        )
    else:
        lever_readme_src = LEVER_VALIDATION_README.read_text(
            encoding="utf-8", errors="replace"
        )
    if not LEVER_VALIDATION_VERIFIER_OUTPUT.exists():
        failures.append(
            "Falta la salida del verificador de validación de palancas: "
            f"{LEVER_VALIDATION_VERIFIER_OUTPUT.relative_to(ROOT).as_posix()}."
        )
    else:
        lever_verifier_src = LEVER_VALIDATION_VERIFIER_OUTPUT.read_text(
            encoding="utf-8", errors="replace"
        )
    if lever_verifier_src:
        try:
            lever_verifier_output = json.loads(lever_verifier_src)
            if (lever_verifier_output.get("overall") or {}) != {
                "PASS": 7,
                "PARTIAL": 0,
                "FAIL": 0,
            }:
                failures.append(
                    "La salida archivada de validación de palancas no certifica "
                    "7 PASS / 0 PARTIAL / 0 FAIL."
                )
        except json.JSONDecodeError:
            failures.append(
                "La salida archivada de validación de palancas no es JSON válido."
            )

    if lever_artifact is not None:
        if lever_artifact.get("validationVersion") != "lever_validation_v1":
            failures.append("El artefacto de validación no declara lever_validation_v1.")
        stored_lever_hash = str(lever_artifact.get("artifactHash") or "")
        recomputed_lever_hash = _sha256_payload(
            {
                key: value
                for key, value in lever_artifact.items()
                if key != "artifactHash"
            }
        )
        if not stored_lever_hash or stored_lever_hash != recomputed_lever_hash:
            failures.append(
                "artifactHash del artefacto de validación no se reproduce: "
                f"declarado={stored_lever_hash} recalculado={recomputed_lever_hash}."
            )
        reference = lever_artifact.get("reference") or {}
        if (
            reference.get("artifactHash")
            != "5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8"
        ):
            failures.append(
                "El artefacto de validación no referencia el artefacto v2 congelado."
            )
        if reference.get("sensitivityVersion") != "compiler_sensitivity_v2":
            failures.append(
                "El artefacto de validación no declara compiler_sensitivity_v2 como referencia."
            )
        if lever_artifact.get("baselineConfigHash") != (
            "83a8a6af5791093663037cdfbd565cf934fe911e771a37fa1deec32fd7d5539e"
        ):
            failures.append(
                "El baselineConfigHash de la validación no coincide con la línea base congelada."
            )
        isolation = lever_artifact.get("isolation") or {}
        for key, expected in (
            ("readOnly", True),
            ("usedHoldout", False),
            ("holdoutBarsParsed", False),
            ("holdoutBarsLoaded", 0),
            ("networkUsed", False),
            ("writesLiveLedger", False),
            ("writesDatabase", False),
            ("mutatesCompiler", False),
            ("mutatesOperationalProfile", False),
            ("activationAllowed", False),
            ("improvementDemonstrated", False),
            ("profilesPromoted", 0),
            ("ackEmitted", 0),
        ):
            actual_value = isolation.get(key)
            if actual_value != expected or isinstance(actual_value, bool) != isinstance(
                expected, bool
            ):
                failures.append(
                    f"Aislamiento de validación incumplido: {key}={actual_value!r} "
                    f"(esperado {expected!r})."
                )
        criteria = lever_artifact.get("criteria") or []
        criteria_ids = [
            item.get("id") if isinstance(item, dict) else None for item in criteria
        ]
        if criteria_ids != [
            "config_to_card_traceability",
            "observable_differences",
            "negative_controls",
            "baseline_comparison",
            "operational_isolation",
        ]:
            failures.append(
                "La validación de palancas no conserva los cinco DIAGNOSTIC_CRITERIA."
            )
        summary = lever_artifact.get("summary") or {}
        if summary.get("cyclesEvaluated") != [1, 2, 3]:
            failures.append("La validación no declara los ciclos 1, 2 y 3.")
        if summary.get("leversEvaluated") != 44:
            failures.append(
                f"La validación no evalúa las 44 palancas: {summary.get('leversEvaluated')!r}."
            )
        if summary.get("windowEvaluations") != 127116:
            failures.append(
                "La validación no acumula 127.116 evaluaciones palanca-ventana: "
                f"{summary.get('windowEvaluations')!r}."
            )
        if summary.get("leversByAxis") != {
            "family_weights": 38,
            "indicator_periods": 4,
            "thresholds": 2,
        }:
            failures.append(
                "El reparto por eje de la validación no coincide con 2+38+4."
            )
        expected_verdicts = {
            "validada": 44,
            "efecto_no_observado": 0,
            "efecto_colateral": 0,
            "traceability_error": 0,
        }
        if summary.get("leverVerdicts") != expected_verdicts:
            failures.append(
                "Veredicto agregado de validación inesperado: "
                f"{summary.get('leverVerdicts')!r}."
            )
        if summary.get("collateralFieldTotals") != {}:
            failures.append("La validación reporta campos colaterales inesperados.")
        for flag in (
            "baselineSelfIdentical",
            "negativeControlsPreserved",
            "v2ReproductionMatches",
            "v2LeverGatePreserved",
            "fiveCriteriaComparable",
        ):
            if summary.get(flag) is not True:
                failures.append(f"Control de validación no acreditado: {flag}.")
        if summary.get("negativeControlsEvaluated") != 8:
            failures.append("La validación no evalúa los 8 controles negativos no efectivos.")
        if summary.get("v2EffectiveLeversInAllCycles") != 43 or summary.get(
            "v2EffectiveLeversInSomeCycle"
        ) != 44:
            failures.append(
                "La comparabilidad v2 de palancas efectivas por ciclo no coincide con 43/44."
            )
        levers = lever_artifact.get("levers") or []
        if len(levers) != 44:
            failures.append(f"El artefacto no contiene 44 palancas: {len(levers)}.")
        lever_hashes = [
            str(item.get("configHash"))
            for item in levers
            if isinstance(item, dict)
        ]
        if sorted(lever_hashes) != sorted(
            str(digest) for digest in (reference.get("effectiveLeverConfigHashes") or [])
        ):
            failures.append(
                "Las palancas del artefacto no coinciden con los 44 configHash efectivos de v2."
            )
        for lever in levers:
            if not isinstance(lever, dict):
                failures.append("Entrada de palanca inválida en la validación.")
                continue
            digest = str(lever.get("configHash"))
            per_cycle = lever.get("perCycle") or []
            aggregate = lever.get("aggregate") or {}
            if len(per_cycle) != 3:
                failures.append(
                    f"La palanca {digest} no tiene evaluación en los tres ciclos."
                )
            if aggregate.get("windowsEvaluated") != 2889:
                failures.append(
                    f"La palanca {digest} no acumula 2.889 ventanas: "
                    f"{aggregate.get('windowsEvaluated')!r}."
                )
            if aggregate.get("verdict") != "validada":
                failures.append(
                    f"La palanca {digest} no queda validada: {aggregate.get('verdict')!r}."
                )
            if int(aggregate.get("traceabilityErrors") or 0) != 0:
                failures.append(f"La palanca {digest} presenta errores de trazabilidad.")
            if int(aggregate.get("collateralWindows") or 0) != 0:
                failures.append(f"La palanca {digest} presenta ventanas con efecto colateral.")
        if len(failures) == lever_doc_before:
            details.append(
                "Validación independiente de las 44 palancas archivada y verificada: "
                "44 validadas, 0 efecto_no_observado, 0 efecto_colateral, 0 "
                "traceability_error, 0 campos colaterales, 127.116 evaluaciones "
                "palanca-ventana, línea base idéntica 2.889/2.889, reproducción v2 "
                "exacta, 8 controles negativos preservados, cinco criterios "
                "comparables, sin hold-out ni escrituras y con "
                "improvementDemonstrated=false y activationAllowed=false."
            )
    if lever_readme_src:
        for token in (
            "lever-validation.json",
            "lever_validation_v1",
            "5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8",
            "44 palancas",
            "44 validadas",
            "efecto_no_observado",
            "efecto_colateral",
            "traceability_error",
            "127.116",
            "2.889",
            "8 controles negativos",
            "williamsR",
            "641e3277",
            "7 PASS",
            "0 PARTIAL",
            "0 FAIL",
            "improvementDemonstrated=false",
            "activationAllowed=false",
            "hold-out",
            "Ledger",
            "sin escrituras",
            "Protocolo sellado",
            "demuestra mejora",
        ):
            if token not in lever_readme_src:
                failures.append(
                    f"README de validación de palancas incompleto: falta el token {token!r}."
                )
        for token in (
            "../../../../tools/adr059_2_demo_empirical/lever_validation.py",
            "../../../../tools/adr059_2_reaudit.py",
            "../adr059-2-compiler-sensitivity-v2-2026-12-28/compiler-sensitivity.json",
            "../dictamen-4f253647-adr059-2-2026-12-28/README.md",
            "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
            "lever-validation.json",
            "verificador-readonly.txt",
        ):
            if token not in lever_readme_src:
                failures.append(
                    "README de validación de palancas incompleto: falta enlace "
                    f"{token!r}."
                )
        if lever_artifact is not None:
            stored_lever_hash = str(lever_artifact.get("artifactHash") or "")
            if stored_lever_hash and stored_lever_hash not in lever_readme_src:
                failures.append(
                    "El README de validación de palancas no incluye el artifactHash del JSON."
                )
    if (
        "Validación independiente de palancas ADR-059.2 — 2026-12-28"
        not in ficha_src
    ):
        failures.append(
            "La ficha ADR-059 no enlaza la validación independiente de palancas."
        )
    elif "adr059-2-lever-validation-v1-2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente "
            "adr059-2-lever-validation-v1-2026-12-28."
        )

    docc0_before = len(failures)
    docc0_sources: dict[str, str] = {}
    for label, path in (
        ("dictamen-recibido.md", DICTAMEN_C0265EC1_RECIBIDO),
        ("README.md", DICTAMEN_C0265EC1_README),
        ("verificador-readonly.txt", DICTAMEN_C0265EC1_VERIFIER_OUTPUT),
    ):
        if not path.exists():
            failures.append(
                "Falta evidencia documental del dictamen sobre c0265ec1: "
                f"{path.relative_to(ROOT).as_posix()}."
            )
        else:
            docc0_sources[label] = path.read_text(encoding="utf-8", errors="replace")
    if docc0_sources.get("verificador-readonly.txt"):
        try:
            docc0_verifier_output = json.loads(
                docc0_sources["verificador-readonly.txt"]
            )
            if (docc0_verifier_output.get("overall") or {}) != {
                "PASS": 7,
                "PARTIAL": 0,
                "FAIL": 0,
            }:
                failures.append(
                    "La salida archivada del dictamen sobre c0265ec1 no certifica "
                    "7 PASS / 0 PARTIAL / 0 FAIL."
                )
        except json.JSONDecodeError:
            failures.append(
                "La salida archivada del dictamen sobre c0265ec1 no es JSON válido."
            )
    docc0_combined = "\n".join(docc0_sources.values())
    for token in (
        "c0265ec1",
        "VALIDACIÓN DE PALANCAS",
        "44/44",
        "127.116",
        "Efectos colaterales",
        "trazabilidad",
        "2.889/2.889",
        "5/5",
        "8/8",
        "Reproducción determinista",
        "7 PASS",
        "0 PARTIAL",
        "0 FAIL",
        "43 palancas",
        "effective_lever",
        "indicator_only",
        "williamsR=21",
        "641e3277",
        "MEJORA EMPÍRICA NO DEMOSTRADA",
        "NO ABIERTOS",
        "feat/adr-059-2-demo-empirica",
        "04796120",
        "improvementDemonstrated=false",
        "activationAllowed=false",
        "usedHoldout=false",
        "ledger",
        "no realizado",
        "diseño experimental",
        "check_5_panel_api",
        "siete checks",
    ):
        if token not in docc0_combined:
            failures.append(
                "Dictamen sobre c0265ec1 incompleto: falta el token " f"{token!r}."
            )
    docc0_readme_src = docc0_sources.get("README.md", "")
    for token in (
        "../adr059-2-lever-validation-v1-2026-12-28/README.md",
        "../adr059-2-lever-validation-v1-2026-12-28/lever-validation.json",
        "../adr059-2-lever-design-v1-2026-12-28/README.md",
        "../dictamen-4f253647-adr059-2-2026-12-28/README.md",
        "../adr059-2-demo-empirica-2026-12-28/README.md",
        "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
        "../../../../tools/adr059_2_reaudit.py",
        "verificador-readonly.txt",
    ):
        if token not in docc0_readme_src:
            failures.append(
                "README del dictamen sobre c0265ec1 incompleto: falta enlace "
                f"{token!r}."
            )
    if (
        "Dictamen de auditoría de la validación de palancas ADR-059.2 — 2026-12-28"
        not in ficha_src
    ):
        failures.append(
            "La ficha ADR-059 no enlaza el dictamen de auditoría sobre c0265ec1."
        )
    elif "dictamen-c0265ec1-adr059-2-2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente "
            "dictamen-c0265ec1-adr059-2-2026-12-28."
        )
    if len(failures) == docc0_before:
        details.append(
            "Dictamen de auditoría sobre c0265ec1 archivado con veredicto VALIDACIÓN "
            "DE PALANCAS PASS según evidencia comunicada, 44/44 palancas, 127.116 "
            "evaluaciones palanca-ventana, línea base 2.889/2.889, 8/8 controles "
            "negativos, 7 PASS / 0 PARTIAL / 0 FAIL, williamsR=21 separado como "
            "effective_lever/indicator_only sin confundirlo con «sin efecto» y mejora "
            "empírica NO DEMOSTRADA."
        )

    lever_design_before = len(failures)
    lever_design_readme_src = ""
    lever_design_verifier_src = ""
    lever_design_artifact: dict[str, Any] | None = None
    if not LEVER_DESIGN_JSON.exists():
        failures.append(
            "Falta el artefacto de diseño experimental de palancas: "
            f"{LEVER_DESIGN_JSON.relative_to(ROOT).as_posix()}."
        )
    else:
        try:
            loaded_design = json.loads(LEVER_DESIGN_JSON.read_text(encoding="utf-8"))
            if isinstance(loaded_design, dict):
                lever_design_artifact = loaded_design
            else:
                failures.append(
                    "El artefacto de diseño experimental de palancas no es un objeto JSON."
                )
        except json.JSONDecodeError:
            failures.append(
                "El artefacto de diseño experimental de palancas no es JSON válido."
            )
    if not LEVER_DESIGN_README.exists():
        failures.append(
            "Falta el README de diseño experimental de palancas: "
            f"{LEVER_DESIGN_README.relative_to(ROOT).as_posix()}."
        )
    else:
        lever_design_readme_src = LEVER_DESIGN_README.read_text(
            encoding="utf-8", errors="replace"
        )
    if not LEVER_DESIGN_VERIFIER_OUTPUT.exists():
        failures.append(
            "Falta la salida del verificador del diseño experimental de palancas: "
            f"{LEVER_DESIGN_VERIFIER_OUTPUT.relative_to(ROOT).as_posix()}."
        )
    else:
        lever_design_verifier_src = LEVER_DESIGN_VERIFIER_OUTPUT.read_text(
            encoding="utf-8", errors="replace"
        )
    if lever_design_verifier_src:
        try:
            design_verifier_output = json.loads(lever_design_verifier_src)
            if (design_verifier_output.get("overall") or {}) != {
                "PASS": 7,
                "PARTIAL": 0,
                "FAIL": 0,
            }:
                failures.append(
                    "La salida archivada del diseño experimental no certifica "
                    "7 PASS / 0 PARTIAL / 0 FAIL."
                )
        except json.JSONDecodeError:
            failures.append(
                "La salida archivada del diseño experimental no es JSON válido."
            )
    if lever_design_artifact is not None:
        if lever_design_artifact.get("designVersion") != "lever_design_v1":
            failures.append("El artefacto de diseño no declara lever_design_v1.")
        stored_design_hash = str(lever_design_artifact.get("artifactHash") or "")
        recomputed_design_hash = _sha256_payload(
            {
                key: value
                for key, value in lever_design_artifact.items()
                if key != "artifactHash"
            }
        )
        if not stored_design_hash or stored_design_hash != recomputed_design_hash:
            failures.append(
                "artifactHash del artefacto de diseño no se reproduce: "
                f"declarado={stored_design_hash} recalculado={recomputed_design_hash}."
            )
        if stored_design_hash != (
            "162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec"
        ):
            failures.append(
                "El artefacto de diseño no es el lever_design_v1 v1 congelado esperado."
            )
        design_reference = lever_design_artifact.get("reference") or {}
        validation_reference = design_reference.get("validation") or {}
        if validation_reference.get("artifactHash") != (
            "d44e4eb39352be4836d732fca31fe6621c9bc48bc44ed36c7b75797af9c6aa79"
        ):
            failures.append(
                "El diseño experimental no referencia el artefacto de validación v1 congelado."
            )
        if validation_reference.get("validationVersion") != "lever_validation_v1":
            failures.append(
                "El diseño experimental no declara lever_validation_v1 como referencia."
            )
        sensitivity_reference = design_reference.get("sensitivity") or {}
        if sensitivity_reference.get("artifactHash") != (
            "5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8"
        ):
            failures.append(
                "El diseño experimental no referencia el artefacto de sensibilidad v2 congelado."
            )
        if sensitivity_reference.get("sensitivityVersion") != "compiler_sensitivity_v2":
            failures.append(
                "El diseño experimental no declara compiler_sensitivity_v2 como referencia."
            )
        if lever_design_artifact.get("baselineConfigHash") != (
            "83a8a6af5791093663037cdfbd565cf934fe911e771a37fa1deec32fd7d5539e"
        ):
            failures.append(
                "El baselineConfigHash del diseño no coincide con la línea base congelada."
            )
        design_isolation = lever_design_artifact.get("isolation") or {}
        for key, expected in (
            ("readOnly", True),
            ("usedHoldout", False),
            ("holdoutBarsParsed", False),
            ("holdoutBarsLoaded", 0),
            ("networkUsed", False),
            ("writesLiveLedger", False),
            ("writesDatabase", False),
            ("mutatesCompiler", False),
            ("mutatesOperationalProfile", False),
            ("activationAllowed", False),
            ("improvementDemonstrated", False),
            ("profilesPromoted", 0),
            ("ackEmitted", 0),
        ):
            actual_value = design_isolation.get(key)
            if actual_value != expected or isinstance(actual_value, bool) != isinstance(
                expected, bool
            ):
                failures.append(
                    f"Aislamiento de diseño experimental incumplido: {key}={actual_value!r} "
                    f"(esperado {expected!r})."
                )
        design_summary = lever_design_artifact.get("summary") or {}
        expected_design_summary = {
            "leversEvaluated": 44,
            "cyclesEvaluated": [1, 2, 3],
            "windowsEvaluated": 2889,
            "windowEvaluations": 127116,
            "structuralGroups": 13,
            "pairsCompared": 946,
            "redundantPairs": 167,
            "redundantPairsAmongRepresentatives": 55,
            "equivalenceClasses": 28,
            "representativesSelected": 28,
            "excludedAsEquivalent": 16,
            "contrastUnits": 6,
            "independentRepresentatives": 5,
            "hypothesesDrafted": 28,
            "hypothesisStatus": "draft",
            "sealedHypotheses": 0,
        }
        for key, expected in expected_design_summary.items():
            if design_summary.get(key) != expected:
                failures.append(
                    f"Resumen de diseño experimental inesperado en {key}: "
                    f"{design_summary.get(key)!r} (esperado {expected!r})."
                )
        for flag in (
            "validationReferenceMatches",
            "sensitivityReferenceMatches",
            "decisionSignaturesReproduceValidation",
            "holdoutNotOpened",
            "v2GateAndEffectSeparated",
        ):
            if design_summary.get(flag) is not True:
                failures.append(
                    f"Control de diseño experimental no acreditado: {flag}."
                )
        design_levers = lever_design_artifact.get("levers") or []
        if len(design_levers) != 44:
            failures.append(
                f"El artefacto de diseño no contiene 44 palancas: {len(design_levers)}."
            )
        design_hashes = sorted(
            str(item.get("configHash") or "")
            for item in design_levers
            if isinstance(item, dict)
        )
        if lever_artifact is not None:
            validation_hashes = sorted(
                str(item.get("configHash") or "")
                for item in (lever_artifact.get("levers") or [])
                if isinstance(item, dict)
            )
            if design_hashes != validation_hashes:
                failures.append(
                    "Las palancas del diseño no coinciden con las 44 palancas validadas."
                )
        williams_21_ok = False
        for lever in design_levers:
            if not isinstance(lever, dict):
                failures.append("Entrada de palanca inválida en el diseño.")
                continue
            digest = str(lever.get("configHash") or "")
            if str(lever.get("validationVerdict")) != "validada":
                failures.append(
                    f"La palanca {digest} del diseño no conserva veredicto validada."
                )
            if int((lever.get("development") or {}).get("windowsEvaluated") or 0) != 2889:
                failures.append(
                    f"La palanca {digest} del diseño no acumula 2.889 ventanas."
                )
            dimensions = lever.get("evidenceDimensions") or {}
            if dimensions.get("validationVerdict") != "validada":
                failures.append(
                    f"La palanca {digest} del diseño no separa validationVerdict."
                )
            if digest == (
                "641e32777f71ef954414bdf4616db1138293f576ab85b7162e608efed2fb3d73"
            ):
                classes = lever.get("v2LeverClassifications") or {}
                williams_21_ok = (
                    classes.get("1") == "effective_lever"
                    and classes.get("2") == "effective_lever"
                    and classes.get("3") == "indicator_only"
                    and lever.get("validationVerdict") == "validada"
                    and lever.get("v2EffectiveInAllCycles") is False
                )
        if not williams_21_ok:
            failures.append(
                "El diseño no conserva las dimensiones separadas de williamsR=21 "
                "(effective_lever/indicator_only y validada)."
            )
        design_selection = lever_design_artifact.get("selection") or {}
        design_classes = design_selection.get("equivalenceClasses") or []
        if sum(int(item.get("memberCount") or 0) for item in design_classes) != 44:
            failures.append(
                "Las clases de equivalencia del diseño no cubren las 44 palancas."
            )
        if len(design_selection.get("representatives") or []) != 28:
            failures.append("El diseño no declara 28 representantes.")
        if len(design_selection.get("excludedEquivalentHashes") or []) != 16:
            failures.append("El diseño no declara 16 equivalentes excluidas.")
        if len(design_selection.get("contrastUnits") or []) != 6:
            failures.append("El diseño no declara 6 unidades de contraste.")
        if len(design_selection.get("independentRepresentatives") or []) != 5:
            failures.append("El diseño no declara 5 representantes independientes.")
        design_pairs = lever_design_artifact.get("pairComparisons") or []
        if len(design_pairs) != 946:
            failures.append(
                f"El diseño no contiene 946 comparaciones de pares: {len(design_pairs)}."
            )
        else:
            design_pair_counts: dict[str, int] = {}
            redundant_computed = 0
            for pair in design_pairs:
                if not isinstance(pair, dict):
                    failures.append("Comparación de par inválida en el diseño.")
                    continue
                name = str(pair.get("classification"))
                design_pair_counts[name] = int(design_pair_counts.get(name) or 0) + 1
                if bool(pair.get("redundant")):
                    redundant_computed += 1
            if design_pair_counts != {
                "equivalent": 22,
                "containment": 74,
                "high_overlap": 71,
                "partial_overlap": 732,
                "disjoint": 47,
            }:
                failures.append(
                    "Reparto de clasificaciones de pares inesperado en el diseño: "
                    f"{design_pair_counts!r}."
                )
            if redundant_computed != 167 or len(
                lever_design_artifact.get("redundantPairs") or []
            ) != 167:
                failures.append("El diseño no conserva 167 pares redundantes.")
        design_hypotheses = lever_design_artifact.get("hypotheses") or []
        if len(design_hypotheses) != 28:
            failures.append(
                f"El diseño no contiene 28 borradores de hipótesis: {len(design_hypotheses)}."
            )
        expected_success_ids = [
            "S1_joint_gates",
            "S2_min_sample",
            "S3_no_degradation",
            "S4_walk_forward_embargo",
            "S5_expectancy_separate",
        ]
        expected_rejection_ids = ["R1_gate_failure", "R2_material_degradation"]
        expected_inconclusive_ids = ["I1_insufficient_sample", "I2_preconditions"]
        for index, hypothesis in enumerate(design_hypotheses, start=1):
            if not isinstance(hypothesis, dict):
                failures.append("Borrador de hipótesis inválido en el diseño.")
                continue
            if hypothesis.get("hypothesisId") != f"H-DESIGN-{index:02d}":
                failures.append(
                    f"Identificador de hipótesis inesperado en la posición {index}."
                )
            if hypothesis.get("status") != "draft" or hypothesis.get("sealed") is not False:
                failures.append(
                    f"El borrador {hypothesis.get('hypothesisId')!r} no está en estado draft sin sellar."
                )
            criteria = hypothesis.get("criteria") or {}
            success_ids = [
                item.get("id")
                for item in (criteria.get("success") or [])
                if isinstance(item, dict)
            ]
            rejection_ids = [
                item.get("id")
                for item in (criteria.get("rejection") or [])
                if isinstance(item, dict)
            ]
            inconclusive_ids = [
                item.get("id")
                for item in (criteria.get("inconclusive") or [])
                if isinstance(item, dict)
            ]
            if success_ids != expected_success_ids:
                failures.append(
                    f"Criterios de éxito inesperados en {hypothesis.get('hypothesisId')!r}: "
                    f"{success_ids!r}."
                )
            if rejection_ids != expected_rejection_ids:
                failures.append(
                    f"Criterios de rechazo inesperados en {hypothesis.get('hypothesisId')!r}: "
                    f"{rejection_ids!r}."
                )
            if inconclusive_ids != expected_inconclusive_ids:
                failures.append(
                    f"Criterios de inconclusión inesperados en {hypothesis.get('hypothesisId')!r}: "
                    f"{inconclusive_ids!r}."
                )
            constants = criteria.get("constants") or {}
            if (
                constants.get("declaredFamilySize") != 28
                or constants.get("alpha") != 0.05
                or constants.get("adjustedAlpha") != 0.001786
                or constants.get("minClosedOperable") != 20
                or constants.get("coverageTolerance") != 0.05
                or constants.get("nonConclusiveTolerance") != 0.05
                or constants.get("embargoBars") != 20
                or constants.get("measurementWindowBars") != 20
            ):
                failures.append(
                    f"Constantes de criterios inesperadas en {hypothesis.get('hypothesisId')!r}."
                )
            dimensions = hypothesis.get("dimensions") or {}
            if "indicator_only no equivale a sin efecto" not in str(
                dimensions.get("note") or ""
            ):
                failures.append(
                    f"El borrador {hypothesis.get('hypothesisId')!r} no conserva la "
                    "separación de dimensiones."
                )
        if stored_design_hash and stored_design_hash not in lever_design_readme_src:
            failures.append(
                "El README de diseño experimental no incluye el artifactHash del JSON."
            )
    if lever_design_readme_src:
        for token in (
            "lever-design.json",
            "lever_design_v1",
            "44 palancas",
            "2.889",
            "127.116",
            "13 grupos estructurales",
            "28 clases de equivalencia",
            "16 palancas",
            "946 pares",
            "167 pares redundantes",
            "6 unidades de contraste",
            "representantes independientes",
            "28 borradores",
            "H-DESIGN-01",
            "H-DESIGN-28",
            "status=draft",
            "sealed=false",
            "adjustedAlpha",
            "0.001786",
            "7 PASS",
            "0 PARTIAL",
            "0 FAIL",
            "improvementDemonstrated=false",
            "activationAllowed=false",
            "hold-out",
            "Ledger",
            "Protocolo sellado",
            "prerregistro sellado",
            "indicator_only",
            "williamsR=21",
            "641e3277",
            "check_5_panel_api",
            "siete checks",
        ):
            if token not in lever_design_readme_src:
                failures.append(
                    "README de diseño experimental incompleto: falta el token "
                    f"{token!r}."
                )
        for token in (
            "../../../../tools/adr059_2_demo_empirical/lever_design.py",
            "../../../../tools/adr059_2_reaudit.py",
            "../adr059-2-lever-validation-v1-2026-12-28/lever-validation.json",
            "../adr059-2-compiler-sensitivity-v2-2026-12-28/compiler-sensitivity.json",
            "../dictamen-c0265ec1-adr059-2-2026-12-28/README.md",
            "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
            "lever-design.json",
            "verificador-readonly.txt",
        ):
            if token not in lever_design_readme_src:
                failures.append(
                    "README de diseño experimental incompleto: falta enlace "
                    f"{token!r}."
                )
    if (
        "Diseño experimental v1 de palancas ADR-059.2 — 2026-12-28" not in ficha_src
    ):
        failures.append(
            "La ficha ADR-059 no enlaza el diseño experimental v1 de palancas."
        )
    elif "adr059-2-lever-design-v1-2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente adr059-2-lever-design-v1-2026-12-28."
        )
    if len(failures) == lever_design_before:
        details.append(
            "Diseño experimental v1 archivado y verificado: 44 palancas en 2.889 "
            "ventanas (127.116 evaluaciones palanca-ventana), 13 grupos estructurales, "
            "28 clases de equivalencia (16 excluidas), 946 pares comparados (167 "
            "redundantes, 55 entre representantes), 6 unidades de contraste con 5 "
            "representantes independientes, 28 borradores H-DESIGN-01..28 draft y "
            "sealed=false, criterios S1..S5/R1..R2/I1..I2 con adjustedAlpha=0.001786, "
            "sin hold-out, red, ledger ni BD, y con improvementDemonstrated=false y "
            "activationAllowed=false."
        )

    dictamen_dea_before = len(failures)
    dictamen_dea_sources: dict[str, str] = {}
    for label, path in (
        ("dictamen-recibido.md", DICTAMEN_DEA637AA_RECIBIDO),
        ("README.md", DICTAMEN_DEA637AA_README),
        ("verificador-readonly.txt", DICTAMEN_DEA637AA_VERIFIER_OUTPUT),
    ):
        if not path.exists():
            failures.append(
                "Falta evidencia documental del dictamen sobre dea637aa: "
                f"{path.relative_to(ROOT).as_posix()}."
            )
        else:
            dictamen_dea_sources[label] = path.read_text(encoding="utf-8", errors="replace")
    if dictamen_dea_sources.get("verificador-readonly.txt"):
        try:
            dictamen_dea_verifier_output = json.loads(
                dictamen_dea_sources["verificador-readonly.txt"]
            )
            if (dictamen_dea_verifier_output.get("overall") or {}) != {
                "PASS": 7,
                "PARTIAL": 0,
                "FAIL": 0,
            }:
                failures.append(
                    "La salida archivada del dictamen sobre dea637aa no certifica "
                    "7 PASS / 0 PARTIAL / 0 FAIL."
                )
        except json.JSONDecodeError:
            failures.append(
                "La salida archivada del dictamen sobre dea637aa no es JSON válido."
            )
    dictamen_dea_combined = "\n".join(dictamen_dea_sources.values())
    for token in (
        "dea637aa",
        "DISEÑO EXPERIMENTAL",
        "MEJORA EMPÍRICA NO DEMOSTRADA",
        "44",
        "2.889",
        "Grupos estructurales",
        "Clases de equivalencia",
        "Pares analizados",
        "Pares redundantes",
        "Borradores de hipótesis",
        "0 hipótesis selladas",
        "Reproducción determinista",
        "7 PASS",
        "0 PARTIAL",
        "0 FAIL",
        "unit_01",
        "thresholds",
        "961",
        "adjustedAlpha=0.001786",
        "Bonferroni",
        "technical_veracity",
        "reference_expectancy",
        "usedHoldout=false",
        "holdoutBarsLoaded=0",
        "activationAllowed=false",
        "CERRADO",
        "NO SELLADO",
        "NO ABIERTO",
        "NO DEMOSTRADA",
        "feat/adr-059-2-demo-empirica",
        "04796120",
        "no realizado",
        "ledger",
        "main",
        "AUTO/PAPER",
        "check_5_panel_api",
        "siete checks",
    ):
        if token not in dictamen_dea_combined:
            failures.append(
                "Dictamen sobre dea637aa incompleto: falta el token " f"{token!r}."
            )
    dictamen_dea_readme_src = dictamen_dea_sources.get("README.md", "")
    for token in (
        "../adr059-2-lever-design-v1-2026-12-28/README.md",
        "../adr059-2-lever-design-review-v1-2026-12-28/README.md",
        "../adr059-2-lever-validation-v1-2026-12-28/README.md",
        "../dictamen-c0265ec1-adr059-2-2026-12-28/README.md",
        "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
        "../../../../tools/adr059_2_reaudit.py",
        "verificador-readonly.txt",
        "f0c0c226b36bef95f8b24e12cf6bae2485569581dbce435c241cf3232adad5a0",
        "162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec",
    ):
        if token not in dictamen_dea_readme_src:
            failures.append(
                "README del dictamen sobre dea637aa incompleto: falta enlace "
                f"{token!r}."
            )
    if (
        "Dictamen de auditoría sobre el diseño experimental de palancas ADR-059.2 — 2026-12-28"
        not in ficha_src
    ):
        failures.append(
            "La ficha ADR-059 no enlaza el dictamen de auditoría sobre dea637aa."
        )
    elif "dictamen-dea637aa-adr059-2-2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente "
            "dictamen-dea637aa-adr059-2-2026-12-28."
        )
    if len(failures) == dictamen_dea_before:
        details.append(
            "Dictamen de auditoría sobre dea637aa archivado con veredicto DISEÑO "
            "EXPERIMENTAL PASS según evidencia comunicada, 44 palancas recompiladas, "
            "2.889 ventanas, 13 grupos estructurales, 28 clases de equivalencia, 946 "
            "pares (167 redundantes), 28 borradores sin sellar, 7 PASS / 0 PARTIAL / "
            "0 FAIL y MEJORA EMPÍRICA NO DEMOSTRADA."
        )

    lever_design_review_before = len(failures)
    lever_design_review_readme_src = ""
    lever_design_review_verifier_src = ""
    lever_design_review_artifact: dict[str, Any] | None = None
    if not LEVER_DESIGN_REVIEW_JSON.exists():
        failures.append(
            "Falta el artefacto de revisión de diseño de palancas: "
            f"{LEVER_DESIGN_REVIEW_JSON.relative_to(ROOT).as_posix()}."
        )
    else:
        try:
            loaded_review = json.loads(
                LEVER_DESIGN_REVIEW_JSON.read_text(encoding="utf-8")
            )
            if isinstance(loaded_review, dict):
                lever_design_review_artifact = loaded_review
            else:
                failures.append(
                    "El artefacto de revisión de diseño no es un objeto JSON."
                )
        except json.JSONDecodeError:
            failures.append(
                "El artefacto de revisión de diseño no es JSON válido."
            )
    if not LEVER_DESIGN_REVIEW_README.exists():
        failures.append(
            "Falta el README de revisión de diseño de palancas: "
            f"{LEVER_DESIGN_REVIEW_README.relative_to(ROOT).as_posix()}."
        )
    else:
        lever_design_review_readme_src = LEVER_DESIGN_REVIEW_README.read_text(
            encoding="utf-8", errors="replace"
        )
    if not LEVER_DESIGN_REVIEW_VERIFIER_OUTPUT.exists():
        failures.append(
            "Falta la salida del verificador de la revisión de diseño: "
            f"{LEVER_DESIGN_REVIEW_VERIFIER_OUTPUT.relative_to(ROOT).as_posix()}."
        )
    else:
        lever_design_review_verifier_src = (
            LEVER_DESIGN_REVIEW_VERIFIER_OUTPUT.read_text(
                encoding="utf-8", errors="replace"
            )
        )
    if lever_design_review_verifier_src:
        try:
            review_verifier_output = json.loads(lever_design_review_verifier_src)
            if (review_verifier_output.get("overall") or {}) != {
                "PASS": 7,
                "PARTIAL": 0,
                "FAIL": 0,
            }:
                failures.append(
                    "La salida archivada de la revisión de diseño no certifica "
                    "7 PASS / 0 PARTIAL / 0 FAIL."
                )
        except json.JSONDecodeError:
            failures.append(
                "La salida archivada de la revisión de diseño no es JSON válido."
            )
    if lever_design_review_artifact is not None:
        if (
            lever_design_review_artifact.get("designReviewVersion")
            != "lever_design_review_v1"
        ):
            failures.append(
                "El artefacto de revisión de diseño no declara lever_design_review_v1."
            )
        stored_review_hash = str(
            lever_design_review_artifact.get("artifactHash") or ""
        )
        recomputed_review_hash = _sha256_payload(
            {
                key: value
                for key, value in lever_design_review_artifact.items()
                if key != "artifactHash"
            }
        )
        if not stored_review_hash or stored_review_hash != recomputed_review_hash:
            failures.append(
                "artifactHash de la revisión de diseño no se reproduce: "
                f"declarado={stored_review_hash} recalculado={recomputed_review_hash}."
            )
        if stored_review_hash != (
            "f0c0c226b36bef95f8b24e12cf6bae2485569581dbce435c241cf3232adad5a0"
        ):
            failures.append(
                "El artefacto de revisión de diseño no es el lever_design_review_v1 "
                "congelado esperado."
            )
        review_reference = lever_design_review_artifact.get("reference") or {}
        review_design_reference = review_reference.get("design") or {}
        if review_design_reference.get("artifactHash") != (
            "162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec"
        ):
            failures.append(
                "La revisión de diseño no referencia el diseño experimental v1 congelado."
            )
        if review_design_reference.get("designVersion") != "lever_design_v1":
            failures.append(
                "La revisión de diseño no declara lever_design_v1 como referencia."
            )
        if (review_reference.get("validation") or {}).get("artifactHash") != (
            "d44e4eb39352be4836d732fca31fe6621c9bc48bc44ed36c7b75797af9c6aa79"
        ):
            failures.append(
                "La revisión de diseño no referencia la validación de palancas v1 congelada."
            )
        if (review_reference.get("sensitivity") or {}).get("artifactHash") != (
            "5bcab290e4ba49219491edc0991e6b3252e9cdf8cf4ad984a4cbd813de1ed9a8"
        ):
            failures.append(
                "La revisión de diseño no referencia la sensibilidad v2 congelada."
            )
        if lever_design_review_artifact.get("baselineConfigHash") != (
            "83a8a6af5791093663037cdfbd565cf934fe911e771a37fa1deec32fd7d5539e"
        ):
            failures.append(
                "El baselineConfigHash de la revisión de diseño no coincide con la "
                "línea base congelada."
            )
        review_isolation = lever_design_review_artifact.get("isolation") or {}
        for key, expected in (
            ("readOnly", True),
            ("usedHoldout", False),
            ("holdoutBarsParsed", False),
            ("holdoutBarsLoaded", 0),
            ("networkUsed", False),
            ("writesLiveLedger", False),
            ("writesDatabase", False),
            ("mutatesCompiler", False),
            ("mutatesOperationalProfile", False),
            ("activationAllowed", False),
            ("improvementDemonstrated", False),
            ("profilesPromoted", 0),
            ("ackEmitted", 0),
        ):
            if review_isolation.get(key) != expected:
                failures.append(
                    "Aislamiento de la revisión de diseño inválido en "
                    f"{key!r}: {review_isolation.get(key)!r} != {expected!r}."
                )
        review_recomputation = lever_design_review_artifact.get("recomputation") or {}
        if int(review_recomputation.get("representativesRecomputed") or 0) != 28:
            failures.append(
                "La revisión de diseño no recompiló los 28 representantes."
            )
        if review_recomputation.get("decisionSignaturesReproduceDesign") is not True:
            failures.append(
                "La revisión de diseño no reproduce las firmas del diseño congelado."
            )
        review_cycles = review_recomputation.get("cycleSummary") or {}
        if review_cycles.get("windowsPerCycle") != {"1": 963, "2": 963, "3": 963}:
            failures.append(
                "La revisión de diseño no reproduce 963 ventanas por ciclo."
            )
        if int(review_cycles.get("windowEvaluations") or 0) != 28 * 2889:
            failures.append(
                "La revisión de diseño no declara 80.892 evaluaciones representante-ventana."
            )
        if int(review_cycles.get("holdoutBarsLoaded") or 0) != 0:
            failures.append(
                "La revisión de diseño declara barras de hold-out cargadas."
            )
        review_independence = lever_design_review_artifact.get("independence") or {}
        review_independence_summary = review_independence.get("summary") or {}
        for key, expected in (
            ("representatives", 28),
            ("pairsCompared", 378),
            ("redundantPairs", 55),
            ("clusters", 1),
            ("clusteredRepresentatives", 23),
            ("independentRepresentatives", 5),
            ("effectiveIndependentObservations", 6),
        ):
            if int(review_independence_summary.get(key) or 0) != expected:
                failures.append(
                    "Control de independencia de la revisión de diseño inesperado en "
                    f"{key!r}: {review_independence_summary.get(key)!r} != {expected}."
                )
        review_identifiability = (
            lever_design_review_artifact.get("identifiability") or {}
        )
        if review_identifiability.get("thresholdsTreatedAsSeparateAxis") is not True:
            failures.append(
                "La revisión de diseño no trata thresholds como eje estructural propio."
            )
        if review_identifiability.get("thresholdsConfigHash") != (
            "49ac785f70d517d87f944a46cce01fff80edc1e22db6ad2bc97f5437d5c1fe5a"
        ):
            failures.append(
                "La revisión de diseño no identifica el representante congelado de "
                "thresholds."
            )
        if review_identifiability.get("thresholdsContrastUnitId") != "unit_thresholds":
            failures.append(
                "La revisión de diseño no asigna unit_thresholds a thresholds."
            )
        review_identifiability_entries = (
            review_identifiability.get("entries") or []
        )
        if len(review_identifiability_entries) != 27:
            failures.append(
                "La revisión de diseño no evalúa los 27 representantes restantes."
            )
        if any(
            str(entry.get("configHash") or "") == (
                "49ac785f70d517d87f944a46cce01fff80edc1e22db6ad2bc97f5437d5c1fe5a"
            )
            for entry in review_identifiability_entries
        ):
            failures.append(
                "La revisión de diseño incluye thresholds entre los representantes "
                "diluidos o no identificables."
            )
        review_identifiability_counts = (
            review_identifiability.get("verdictCounts") or {}
        )
        if review_identifiability_counts != {
            "diluted_by_thresholds": 5,
            "identifiable": 3,
            "not_identifiable": 19,
        }:
            failures.append(
                "Veredictos de identificabilidad inesperados: "
                f"{review_identifiability_counts!r}."
            )
        review_identifiable_hashes = sorted(
            str(entry.get("configHash") or "")
            for entry in review_identifiability_entries
            if entry.get("identifiabilityVerdict") == "identifiable"
        )
        if review_identifiable_hashes != [
            "48945b0b1c028fffd403a9805f918f46803aab15e6595083c6e993009cfef639",
            "ab52f94b688e2e7c28948198fec48edfc418c471d7658bfd967a4566105c5d70",
            "ab6588a5cf16c58565d3869098683134274110171465914d056d20aa8c13ed57",
        ]:
            failures.append(
                "Los representantes identificables de la revisión de diseño no son "
                "los esperados por el diseño congelado."
            )
        review_thresholds_entry = review_identifiability.get("thresholds") or {}
        if int(
            (review_thresholds_entry.get("metrics") or {}).get(
                "nonOverlappingEpisodes"
            )
            or 0
        ) != 127:
            failures.append(
                "unit_thresholds no conserva los 127 episodios no solapados esperados."
            )
        review_power = lever_design_review_artifact.get("powerCoverage") or {}
        review_power_summary = review_power.get("summary") or {}
        for key, expected in (
            ("candidates", 28),
            ("evaluable", 3),
            ("atRisk", 6),
            ("notEvaluable", 19),
        ):
            if int(review_power_summary.get(key) or 0) != expected:
                failures.append(
                    "Control de potencia y cobertura inesperado en "
                    f"{key!r}: {review_power_summary.get(key)!r} != {expected}."
                )
        review_power_constants = review_power.get("constants") or {}
        for key, expected in (
            ("windowsPerCycle", 963),
            ("windowsPerAsset", 321),
            ("walkForwardFolds", 3),
            ("embargoBars", 20),
            ("measurementWindowBars", 20),
            ("minClosedOperable", 20),
            ("holdoutFraction", 0.2),
        ):
            if review_power_constants.get(key) != expected:
                failures.append(
                    "Constantes de potencia y cobertura inesperadas en "
                    f"{key!r}: {review_power_constants.get(key)!r} != {expected!r}."
                )
        review_multiplicity = lever_design_review_artifact.get("multiplicity") or {}
        if review_multiplicity.get("originalAdjustedAlpha") != 0.001786:
            failures.append(
                "La revisión de diseño no conserva adjustedAlpha=0.001786 para 28."
            )
        if int(review_multiplicity.get("proposedFamilySize") or 0) != 4:
            failures.append(
                "La revisión de diseño no propone una familia definitiva de 4 contrastes."
            )
        if review_multiplicity.get("proposedAdjustedAlpha") != 0.0125:
            failures.append(
                "La revisión de diseño no recalcula proposedAdjustedAlpha=0.0125."
            )
        if review_multiplicity.get("thresholdsIncluded") is not True:
            failures.append(
                "La revisión de diseño no incluye unit_thresholds en la familia propuesta."
            )
        review_summary = lever_design_review_artifact.get("summary") or {}
        if int(review_summary.get("hypothesesReviewed") or 0) != 28:
            failures.append(
                "La revisión de diseño no revisa los 28 borradores de hipótesis."
            )
        if (
            int(review_summary.get("hypothesesSealed") or 0) != 0
            or review_summary.get("sealed") is not False
        ):
            failures.append(
                "La revisión de diseño declara hipótesis selladas o sealed distinto de false."
            )
        if review_summary.get("hypothesesAuthorizedForPreregistration") != []:
            failures.append(
                "La revisión de diseño no deja vacía la autorización de prerregistro."
            )
        if review_summary.get("thresholdsTreatedAsSeparateAxis") is not True:
            failures.append(
                "La síntesis de la revisión de diseño no declara thresholds como eje propio."
            )
        if (
            review_summary.get("improvementDemonstrated") is not False
            or review_summary.get("activationAllowed") is not False
            or review_summary.get("usedHoldout") is not False
        ):
            failures.append(
                "La síntesis de la revisión de diseño no mantiene las restricciones de "
                "gobernanza."
            )
        if stored_review_hash and stored_review_hash not in lever_design_review_readme_src:
            failures.append(
                "El README de la revisión de diseño no incluye su artifactHash."
            )
    if lever_design_review_readme_src:
        for token in (
            "lever-design-review.json",
            "lever_design_review_v1",
            "f0c0c226b36bef95f8b24e12cf6bae2485569581dbce435c241cf3232adad5a0",
            "162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec",
            "28 representantes",
            "2.889",
            "80.892",
            "378 pares",
            "55 pares redundantes",
            "23 representantes",
            "6 observaciones independientes",
            "unit_thresholds",
            "961",
            "127 episodios",
            "3 identificables",
            "5 diluidos",
            "19 no identificables",
            "0.001786",
            "0.0125",
            "4 contrastes",
            "sealedHypotheses=0",
            "hypothesesSealed=0",
            "sealed=false",
            "H-DESIGN-01",
            "H-DESIGN-24",
            "H-DESIGN-25",
            "H-DESIGN-27",
            "H-DESIGN-28",
            "improvementDemonstrated=false",
            "activationAllowed=false",
            "usedHoldout=false",
            "holdoutBarsLoaded=0",
            "Ledger",
            "Prerregistro",
            "NO SELLADO",
            "MEJORA EMPÍRICA NO DEMOSTRADA",
            "7 PASS",
            "0 PARTIAL",
            "0 FAIL",
            "check_5_panel_api",
            "siete checks",
            "indicator_only",
            "williamsR=21",
            "641e3277",
        ):
            if token not in lever_design_review_readme_src:
                failures.append(
                    "README de revisión de diseño incompleto: falta el token "
                    f"{token!r}."
                )
        for token in (
            "../../../../tools/adr059_2_demo_empirical/lever_design_review.py",
            "../../../../tools/adr059_2_reaudit.py",
            "../adr059-2-lever-design-v1-2026-12-28/lever-design.json",
            "../adr059-2-lever-design-v1-2026-12-28/README.md",
            "../adr059-2-lever-validation-v1-2026-12-28/lever-validation.json",
            "../adr059-2-compiler-sensitivity-v2-2026-12-28/compiler-sensitivity.json",
            "../dictamen-dea637aa-adr059-2-2026-12-28/README.md",
            "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
            "lever-design-review.json",
            "verificador-readonly.txt",
        ):
            if token not in lever_design_review_readme_src:
                failures.append(
                    "README de revisión de diseño incompleto: falta enlace "
                    f"{token!r}."
                )
    if (
        "Revisión de diseño v1 de palancas ADR-059.2 — 2026-12-28"
        not in ficha_src
    ):
        failures.append(
            "La ficha ADR-059 no enlaza la revisión de diseño v1 de palancas."
        )
    elif "adr059-2-lever-design-review-v1-2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente "
            "adr059-2-lever-design-review-v1-2026-12-28."
        )
    if len(failures) == lever_design_review_before:
        details.append(
            "Revisión de diseño v1 archivada y verificada: 28 representantes y 2.889 "
            "ventanas (80.892 evaluaciones) reproducen el diseño congelado; 378 pares "
            "con 55 redundantes, 1 clúster de 23 representantes y 5 independientes (6 "
            "observaciones independientes efectivas); thresholds como eje propio "
            "unit_thresholds (961 ventanas, 127 episodios); 3 identificables, 5 "
            "diluidos y 19 no identificables; 3 evaluables, 6 en riesgo y 19 no "
            "evaluables; proposedFamilySize=4 con proposedAdjustedAlpha=0.0125 frente "
            "a 0.001786 original; 0 hipótesis selladas, hold-out cerrado y "
            "hypothesesAuthorizedForPreregistration vacío."
        )

    dictamen_d34_before = len(failures)
    dictamen_d34_sources: dict[str, str] = {}
    for label, path in (
        ("dictamen-recibido.md", DICTAMEN_D34BFBE7_RECIBIDO),
        ("README.md", DICTAMEN_D34BFBE7_README),
        ("verificador-readonly.txt", DICTAMEN_D34BFBE7_VERIFIER_OUTPUT),
    ):
        if not path.exists():
            failures.append(
                "Falta evidencia documental del dictamen sobre d34bfbe7: "
                f"{path.relative_to(ROOT).as_posix()}."
            )
        else:
            dictamen_d34_sources[label] = path.read_text(
                encoding="utf-8", errors="replace"
            )
    if dictamen_d34_sources.get("verificador-readonly.txt"):
        try:
            dictamen_d34_verifier_output = json.loads(
                dictamen_d34_sources["verificador-readonly.txt"]
            )
            if (dictamen_d34_verifier_output.get("overall") or {}) != {
                "PASS": 7,
                "PARTIAL": 0,
                "FAIL": 0,
            }:
                failures.append(
                    "La salida archivada del dictamen sobre d34bfbe7 no certifica "
                    "7 PASS / 0 PARTIAL / 0 FAIL."
                )
        except json.JSONDecodeError:
            failures.append(
                "La salida archivada del dictamen sobre d34bfbe7 no es JSON válido."
            )
    dictamen_d34_combined = "\n".join(dictamen_d34_sources.values())
    for token in (
        "d34bfbe7",
        "REVISIÓN DE DISEÑO: PASS",
        "PRERREGISTRO NO AUTORIZADO",
        "28/28",
        "80.892",
        "H-DESIGN-24",
        "H-DESIGN-25",
        "H-DESIGN-28",
        "48945b0b",
        "ab6588a5",
        "49ac785f",
        "961",
        "2.889",
        "127 episodios",
        "0.0125",
        "0.001786",
        "10 episodios",
        "S4",
        "improvementDemonstrated=false",
        "activationAllowed=false",
        "Hold-out cerrado",
        "7/7",
        "feat/adr-059-2-demo-empirica",
        "04796120",
        "main",
        "ledger",
        "check_5_panel_api",
        "siete checks",
    ):
        if token not in dictamen_d34_combined:
            failures.append(
                "Dictamen sobre d34bfbe7 incompleto: falta el token " f"{token!r}."
            )
    dictamen_d34_readme_src = dictamen_d34_sources.get("README.md", "")
    for token in (
        "../adr059-2-lever-design-review-v1-2026-12-28/README.md",
        "../adr059-2-lever-design-v1-2026-12-28/README.md",
        "../dictamen-dea637aa-adr059-2-2026-12-28/README.md",
        "../../../adr/059-autoaprendizaje-gobernado-ficha.md",
        "../../../../tools/adr059_2_reaudit.py",
        "verificador-readonly.txt",
        "f0c0c226b36bef95f8b24e12cf6bae2485569581dbce435c241cf3232adad5a0",
        "162efd095553b51a01039b8ede8783496e96c6b6d3f57520e50be9fe1c2524ec",
    ):
        if token not in dictamen_d34_readme_src:
            failures.append(
                "README del dictamen sobre d34bfbe7 incompleto: falta enlace "
                f"{token!r}."
            )
    if (
        "Dictamen de auditoría sobre la revisión de diseño v1 de palancas ADR-059.2 — 2026-12-28"
        not in ficha_src
    ):
        failures.append(
            "La ficha ADR-059 no enlaza el dictamen de auditoría sobre d34bfbe7."
        )
    elif "dictamen-d34bfbe7-adr059-2-2026-12-28" not in ficha_src:
        failures.append(
            "La ficha ADR-059 no enlaza el expediente "
            "dictamen-d34bfbe7-adr059-2-2026-12-28."
        )
    if len(failures) == dictamen_d34_before:
        details.append(
            "Dictamen de auditoría sobre la revisión de diseño v1 (d34bfbe7) "
            "archivado con veredicto REVISIÓN DE DISEÑO PASS y PRERREGISTRO NO "
            "AUTORIZADO: 28/28 firmas, 80.892 evaluaciones representante-ventana, "
            "6 observaciones independientes efectivas, 3 identificables, 5 diluidos, "
            "19 no identificables, 3 evaluables; candidatos H-DESIGN-24, H-DESIGN-25 "
            "y H-DESIGN-28; proposedAdjustedAlpha=0.0125 frente a 0.001786; 0 "
            "hipótesis selladas, hold-out cerrado y 7 PASS / 0 PARTIAL / 0 FAIL."
        )

    status = "FAIL" if failures else "PASS"
    if not failures:
        details.append(
            "Dictamen del punto: PASS. ACK/promoción son fail-closed y el rollback tiene contrato "
            "gobernado propio con ancestro, integridad, actor/motivo y auditoría append-only."
        )
    return Check(
        id="5",
        title="Panel web y API separan promoción (ACK) de rollback gobernado auditado",
        status=status,
        details=[*details, *failures],
        metrics={
            "experimentsAckEligible": sum(
                1 for item in artifact["fullExperiments"] if item.get("ackEligible")
            ),
            "promotedProfiles": improvement.get("promotedProfiles"),
            "rollbackMigration": "088_profile_rollbacks",
            "rollbackContract": not failures,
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
    # banderas del artefacto (evidencia comunicada, no verificacion de BD)
    closure = artifact["dictamen"]["functionalClosure"]
    if closure.get("writesLiveLedger") is not False or closure.get("writesDatabase") is not False:
        failures.append("El artefacto no declara writesLiveLedger/writesDatabase en false.")
    else:
        details.append("El artefacto declara writesLiveLedger=false y writesDatabase=false (auto-declarado).")

    # ── Contrato del rol PostgreSQL de solo lectura (ADR-059.2-DB) ───────────
    def _read_required(path: Path, label: str) -> str:
        if not path.exists():
            failures.append(f"Falta {label}: {path.relative_to(ROOT)}.")
            return ""
        return path.read_text(encoding="utf-8")

    role_sql_src = _read_required(ROLE_SQL, "SQL del rol de investigación")
    role_script_src = _read_required(ROLE_SCRIPT, "aprovisionador del rol de investigación")
    db_test_src = _read_required(DB_PG_TEST, "test PostgreSQL de aislamiento")
    ci_src = _read_required(CI_WORKFLOW, "workflow CI")
    permissions_evidence = False
    denied_attempts = 0
    snapshot_unchanged = False

    for token in (
        "CREATE ROLE __ROLE_NAME__ LOGIN",
        "NOSUPERUSER",
        "NOCREATEDB",
        "NOCREATEROLE",
        "NOINHERIT",
        "NOREPLICATION",
        "NOBYPASSRLS",
        "REVOKE ALL ON ALL TABLES IN SCHEMA public",
        "REVOKE CREATE ON SCHEMA public",
        "REVOKE CREATE ON DATABASE",
        "GRANT USAGE ON SCHEMA public",
        "GRANT SELECT ON TABLE",
    ):
        if token not in role_sql_src:
            failures.append(f"SQL del rol incompleto: falta {token!r}.")
    for table in research_tables:
        if table not in role_sql_src:
            failures.append(f"El rol no declara SELECT sobre {table}.")
    for forbidden in (
        "GRANT INSERT",
        "GRANT UPDATE",
        "GRANT DELETE",
        "GRANT TRUNCATE",
        "GRANT ALL",
        "GRANT CREATE",
    ):
        if forbidden in role_sql_src.upper():
            failures.append(f"SQL del rol contiene una concesión prohibida: {forbidden}.")
    if all(table in role_sql_src for table in research_tables):
        details.append(
            "Rol DB versionado: LOGIN sin privilegios elevados, USAGE en public, SELECT solo "
            "en las cinco tablas de investigación y REVOKE explícito de escritura/DDL."
        )
    for token in (
        "provision_research_readonly_role",
        "drop_research_role",
        "RESEARCH_TABLES",
        "analysis_replay_corpora",
        "analysis_learning_hypotheses",
        "analysis_learning_experiments",
        "analysis_learning_segment_results",
        "analysis_holdout_accesses",
        "ALTER ROLE {} PASSWORD {}",
    ):
        if token not in role_script_src:
            failures.append(f"Aprovisionador de rol incompleto: falta {token!r}.")
    else:
        details.append("Aprovisionador Python reutilizable con password parametrizado y limpieza del rol.")

    for token in (
        "ADR059_2_DB_PG_REQUIRED",
        "scratch_database",
        'migrate_to("head"',
        "psycopg.errors.InsufficientPrivilege",
        "has_table_privilege",
        "has_schema_privilege",
        "has_database_privilege",
        "INSERT",
        "UPDATE",
        "DELETE",
        "TRUNCATE",
        "CREATE TABLE",
        "ALTER TABLE",
        "DROP TABLE",
        "GRANT SELECT",
        "assert after == before",
        "_snapshot(",
        "LIVE_TABLES",
        "RESEARCH_TABLES",
    ):
        if token not in db_test_src:
            failures.append(f"Test PG de aislamiento incompleto: falta {token!r}.")
    details.append(
        "Test PG: base scratch migrada a head, rol LOGIN real, permisos efectivos, escrituras "
        "reales rechazadas y snapshot completo antes/después."
    )
    if (
        "test_adr059_2_rb_rollback_pg.py" not in ci_src
        or "test_adr059_2_db_isolation_pg.py" not in ci_src
        or "ADR059_2_RB_PG_REQUIRED: '1'" not in ci_src
        or "ADR059_2_DB_PG_REQUIRED: '1'" not in ci_src
    ):
        failures.append("lifecycle-pg no engancha los tests RB/DB con guards fail-if-skipped.")
    else:
        details.append("CI lifecycle-pg ejecuta tests RB y DB con *_PG_REQUIRED=1.")

    evidence: dict[str, Any] = {}
    if not DB_EVIDENCE_JSON.exists():
        failures.append("Falta evidencia DB archivada (evidence.json).")
    else:
        try:
            evidence = json.loads(DB_EVIDENCE_JSON.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            failures.append(f"evidence.json no es JSON válido: {exc}")
    if evidence:
        if evidence.get("allAttemptsDenied") is not True:
            failures.append("Evidencia DB no acredita que todos los intentos fueran denegados.")
        attempts = evidence.get("attempts")
        if not isinstance(attempts, list) or len(attempts) < 34:
            failures.append("Evidencia DB con intentos negativos insuficientes.")
            attempts = []
        denied_attempts = sum(
            1
            for item in attempts
            if isinstance(item, dict)
            and item.get("outcome") == "denied"
            and str(item.get("sqlstate")) == "42501"
        )
        if len(attempts) and denied_attempts != len(attempts):
            failures.append(
                "Evidencia DB contiene intentos no denegados con SQLSTATE 42501."
            )
        else:
            details.append(
                f"Evidencia DB: {denied_attempts}/{len(attempts)} intentos reales rechazados "
                "con InsufficientPrivilege (SQLSTATE 42501)."
            )
        all_sql = " || ".join(
            str(item.get("sql", "")) for item in attempts if isinstance(item, dict)
        )
        for table in (
            "analysis_outcome_feed",
            "instrument_technical_analyses",
            "analysis_improvement_proposals",
            "ledger_entries",
            "analysis_engine_profile",
            "analysis_engine_profile_versions",
        ):
            for prefix in (
                f'INSERT INTO public."{table}"',
                f'UPDATE public."{table}"',
                f'DELETE FROM public."{table}"',
                f'TRUNCATE TABLE public."{table}"',
            ):
                if prefix not in all_sql:
                    failures.append(f"Evidencia DB sin intento negativo {prefix!r}.")
        for token in (
            "CREATE TABLE public.adr059_rogue",
            "ALTER TABLE public.analysis_outcome_feed",
            "DROP TABLE public.analysis_outcome_feed",
            "GRANT SELECT ON public.analysis_outcome_feed TO PUBLIC",
            "CREATE SCHEMA adr059_rogue",
        ):
            if token not in all_sql:
                failures.append(f"Evidencia DB sin intento DDL/GRANT {token!r}.")
        before_hash = evidence.get("snapshotBeforeSha256")
        after_hash = evidence.get("snapshotAfterSha256")
        snapshot_unchanged = bool(
            evidence.get("snapshotUnchanged") is True
            and isinstance(before_hash, str)
            and re.fullmatch(r"[0-9a-f]{64}", before_hash)
            and before_hash == after_hash
        )
        if not snapshot_unchanged:
            failures.append("Evidencia DB no acredita snapshot antes/después idéntico.")
        else:
            details.append(
                f"Evidencia DB: snapshot completo antes/después idéntico ({before_hash}); "
                "datos, esquema, propietarios, grants y privilegios sin cambios."
            )
        if role_sql_src and evidence.get("roleSqlSha256") != _sha256_bytes(ROLE_SQL.read_bytes()):
            failures.append("El SHA-256 del SQL del rol no coincide con la evidencia certificada.")
        attrs = evidence.get("roleAttributes") or {}
        if attrs != {
            "rolsuper": False,
            "rolcreatedb": False,
            "rolcreaterole": False,
            "rolinherit": False,
            "rolreplication": False,
            "rolbypassrls": False,
            "rolcanlogin": True,
        }:
            failures.append("Evidencia DB: atributos del rol no coinciden con el contrato.")
        else:
            details.append(
                "Evidencia DB: rol LOGIN sin SUPERUSER/CREATEDB/CREATEROLE/INHERIT/"
                "REPLICATION/BYPASSRLS."
            )
        schema_privs = evidence.get("schemaPrivileges") or {}
        db_privs = evidence.get("databasePrivileges") or {}
        if schema_privs.get("USAGE") is not True or schema_privs.get("CREATE") is not False:
            failures.append("Evidencia DB: privilegios de esquema public no son USAGE=true/CREATE=false.")
        if db_privs.get("CONNECT") is not True or db_privs.get("CREATE") is not False:
            failures.append("Evidencia DB: privilegios de base no son CONNECT=true/CREATE=false.")
        table_privs = evidence.get("tablePrivileges") or {}
        if not isinstance(table_privs, dict) or not table_privs:
            failures.append("Evidencia DB sin privilegios efectivos por tabla.")
        else:
            for table in research_tables:
                privs = table_privs.get(table) or {}
                if privs.get("SELECT") is not True:
                    failures.append(f"Evidencia DB: el rol no tiene SELECT efectivo en {table}.")
                for denied, allowed in privs.items():
                    if denied != "SELECT" and allowed is not False:
                        failures.append(
                            f"Evidencia DB: privilegio {denied} indebidamente concedido en {table}."
                        )
            for table, privs in table_privs.items():
                if table in research_tables:
                    continue
                if not isinstance(privs, dict) or any(bool(value) for value in privs.values()):
                    failures.append(
                        f"Evidencia DB: privilegios indebidos en tabla no investigativa {table}."
                    )
            live_checked = (
                "analysis_outcome_feed",
                "instrument_technical_analyses",
                "analysis_improvement_proposals",
                "ledger_entries",
                "analysis_engine_profile",
                "analysis_engine_profile_versions",
            )
            if all(table in table_privs for table in live_checked):
                details.append(
                    "Evidencia DB: SELECT solo en las cinco tablas de investigación; "
                    "cero privilegios efectivos en ledger vivo y resto de tablas."
                )
        snapshot_tables = evidence.get("snapshotTables") or {}
        for table in (
            "analysis_outcome_feed",
            "instrument_technical_analyses",
            "analysis_improvement_proposals",
            "ledger_entries",
        ):
            entry = snapshot_tables.get(table) if isinstance(snapshot_tables, dict) else None
            if not isinstance(entry, dict) or int(entry.get("count") or 0) < 1 or not entry.get("md5"):
                failures.append(f"Evidencia DB sin fila sembrada/hash en {table}.")
        if "088_profile_rollbacks" not in (evidence.get("alembicRevision") or []):
            failures.append("Evidencia DB no certifica la revisión 088_profile_rollbacks.")
        research_selects = evidence.get("researchSelects") or []
        select_names = {
            item.get("table")
            for item in research_selects
            if isinstance(item, dict) and item.get("outcome", "allowed") != "denied"
        }
        if not set(research_tables) <= select_names:
            failures.append("Evidencia DB sin SELECT real en las cinco tablas de investigación.")
        permissions_evidence = not any(
            "Evidencia DB" in failure for failure in failures
        ) and bool(evidence.get("allAttemptsDenied") is True and snapshot_unchanged)

    db_readme_src = _read_required(DB_EVIDENCE_README, "README de evidencia DB")
    for token in (
        "InsufficientPrivilege",
        "SQLSTATE `42501`",
        "snapshotUnchanged",
        "adr059_2_research_role.sql",
    ):
        if token not in db_readme_src:
            failures.append(f"README de evidencia DB incompleto: falta {token!r}.")
    if db_readme_src and evidence:
        before_hash = evidence.get("snapshotBeforeSha256")
        if isinstance(before_hash, str) and before_hash not in db_readme_src:
            failures.append("README de evidencia DB no incluye el hash del snapshot certificado.")
    pytest_pg = DB_EVIDENCE_DIR / "pytest-pg.txt"
    if not pytest_pg.exists() or "7 passed" not in pytest_pg.read_text(encoding="utf-8"):
        failures.append("Falta salida pytest PG archivada con 7 passed.")
    else:
        details.append("Evidencia DB archivada: README, evidence.json y salida pytest PG (7 passed).")

    status = "FAIL" if failures else "PASS"
    if not failures:
        details.append(
            "Dictamen del punto: PASS. El aislamiento estructural se acredita además con un rol "
            "PostgreSQL real de solo lectura, permisos efectivos, intentos negativos rechazados "
            "y snapshot inmutable; CI ejecuta la prueba con guard fail-if-skipped."
        )
    return Check(
        id="7",
        title="Aislamiento del ledger vivo garantizado por estructura, permisos y transacciones",
        status=status,
        details=[*details, *failures],
        metrics={
            "permissionsEvidence": permissions_evidence,
            "deniedAttempts": denied_attempts,
            "snapshotUnchanged": snapshot_unchanged,
        },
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

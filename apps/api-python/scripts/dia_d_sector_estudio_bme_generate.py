#!/usr/bin/env python3
"""Generador reproducible de observaciones PIT de sector para los 33 BME de ESTUDIO.

Reutiliza el PDF oficial ``CNMV_IFC_1Semestre2021.pdf`` ya descargado (SHA-256
verificado), extrae las páginas 9-11, valida cada entrada del mapa contra el
texto del PDF y emite el lote de observaciones y la evidencia por valor.

Uso::

    uv run --with pypdf python apps/api-python/scripts/dia_d_sector_estudio_bme_generate.py
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _dia_d_sim_audit_common as audit_common  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parents[3]
_EVIDENCE_ROOT = (
    _REPO_ROOT / "docs" / "engineering" / "evidence" / "dia-d-estudio-2026-12-19"
)
_DEFAULT_PDF = (
    _EVIDENCE_ROOT / "sector-san-pit-2026-12-21" / "CNMV_IFC_1Semestre2021.pdf"
)
_DEFAULT_ACQUISITION_LOG = (
    _EVIDENCE_ROOT / "sector-san-pit-2026-12-21" / "obtencion-log.json"
)
_DEFAULT_EVIDENCE_DIR = _EVIDENCE_ROOT / "sector-estudio-bme-pit-2026-12-21"
_PAGES_TO_EXTRACT = (9, 10, 11)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genera observaciones PIT de sector de los 33 BME de ESTUDIO"
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        default=_DEFAULT_PDF,
        help="PDF oficial CNMV IFC 1S2021 ya descargado (no se duplica)",
    )
    parser.add_argument(
        "--acquisition-log",
        type=Path,
        default=_DEFAULT_ACQUISITION_LOG,
        help="obtencion-log.json con la fecha real de descarga del PDF",
    )
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=_DEFAULT_EVIDENCE_DIR,
        help="Directorio de evidencia a generar",
    )
    parser.add_argument(
        "--observations-out",
        type=Path,
        default=None,
        help="Ruta del JSON de observaciones (por defecto dentro de evidence-dir)",
    )
    return parser.parse_args(argv)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extract_pages(pdf_path: Path) -> tuple[dict[int, str], dict[str, str]]:
    pypdf: Any = importlib.import_module("pypdf")
    reader = pypdf.PdfReader(str(pdf_path))
    metadata = {str(key): str(value) for key, value in (reader.metadata or {}).items()}
    pages: dict[int, str] = {}
    for page_no in _PAGES_TO_EXTRACT:
        if page_no > len(reader.pages):
            raise RuntimeError(f"pdf_sin_pagina:{page_no}")
        pages[page_no] = str(reader.pages[page_no - 1].extract_text() or "")
    return pages, metadata


async def _resolve_instrument_ids(symbols: list[str]) -> dict[str, str]:
    async def _inner(session: Any) -> dict[str, str]:
        from sqlalchemy import select

        from bolsa_infrastructure.database.models.tables import InstrumentRow
        from bolsa_infrastructure.database.repositories.list_repository import (
            SqlAlchemyListRepository,
        )

        rows = (
            await session.execute(
                select(
                    InstrumentRow.id,
                    InstrumentRow.symbol,
                    InstrumentRow.exchange,
                ).where(
                    InstrumentRow.symbol.in_(symbols),
                    InstrumentRow.exchange == "BME",
                )
            )
        ).all()
        by_symbol: dict[str, str] = {}
        for instrument_id, raw_symbol, _exchange in rows:
            key = str(raw_symbol or "").strip().upper()
            if not key:
                continue
            canonical = str(instrument_id).strip()
            if key in by_symbol and by_symbol[key] != canonical:
                raise RuntimeError(f"simbolo_duplicado_en_BME:{key}")
            by_symbol[key] = canonical
        missing = [symbol for symbol in symbols if symbol not in by_symbol]
        if missing:
            raise RuntimeError(f"simbolos_no_resueltos:{','.join(missing)}")
        detail = await SqlAlchemyListRepository(session).get_by_id("estudio")
        if detail is None:
            raise RuntimeError("estudio_list_missing")
        estudio_ids = {str(item).strip() for item in detail.instrument_ids}
        outside = sorted(
            symbol
            for symbol in symbols
            if by_symbol[symbol] not in estudio_ids
        )
        if outside:
            raise RuntimeError(f"simbolos_fuera_de_estudio:{','.join(outside)}")
        return by_symbol

    return await audit_common.with_readonly_session(_inner)


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(_REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _build_extract_text(
    pages: dict[int, str],
    *,
    sha256: str,
    metadata: dict[str, str],
) -> str:
    from bolsa_application.dia_d_sector_ifc_estudio import (
        CNMV_IFC_PDF_FILENAME,
        CNMV_IFC_SOURCE_URL,
        CNMV_IFC_SOURCE_VERSION,
    )

    lines = [
        "EXTRACTO VERIFICABLE — CNMV, Información económica y financiera de las "
        "entidades con valores admitidos en mercados regulados españoles, "
        "Primer semestre 2021\n",
        f"URL oficial: {CNMV_IFC_SOURCE_URL}\n",
        f"Fichero reutilizado: {CNMV_IFC_PDF_FILENAME}\n",
        f"SHA-256 del PDF original: {sha256}\n",
        f"Taxonomía: {CNMV_IFC_SOURCE_VERSION}\n",
        f"Metadatos PDF: {json.dumps(metadata, ensure_ascii=False, sort_keys=True)}\n",
        "Cabecera HTTP oficial: Last-Modified: Thu, 11 Nov 2021 16:35:35 GMT\n\n",
    ]
    for page_no in _PAGES_TO_EXTRACT:
        lines.append(f"===== PÁGINA {page_no} =====\n")
        lines.append(pages[page_no].strip())
        lines.append("\n\n")
    return "".join(lines)


def main(argv: list[str] | None = None) -> int:
    from bolsa_application.dia_d_sector_ifc_estudio import (
        CNMV_IFC_AS_OF,
        CNMV_IFC_PDF_SHA256,
        CNMV_IFC_SOURCE_URL,
        CNMV_IFC_SOURCE_VERSION,
        all_ifc_mappings,
        build_ifc_observation_payload,
        build_ifc_value_manifest,
        validate_ifc_mappings,
        validate_mapping_against_pages,
    )

    args = _parse_args(argv)
    pdf_path = args.pdf
    acquisition_log_path = args.acquisition_log
    evidence_dir = args.evidence_dir
    observations_out = (
        args.observations_out
        if args.observations_out is not None
        else evidence_dir / "observaciones-sector-estudio-bme-2026-12-21.json"
    )

    if not pdf_path.exists():
        raise SystemExit(f"PDF no encontrado: {pdf_path}")
    sha256 = _sha256_file(pdf_path)
    if sha256 != CNMV_IFC_PDF_SHA256:
        raise SystemExit(
            f"SHA-256 del PDF no coincide: {sha256} != {CNMV_IFC_PDF_SHA256}"
        )

    if not acquisition_log_path.exists():
        raise SystemExit(f"obtencion-log no encontrado: {acquisition_log_path}")
    acquisition = json.loads(
        acquisition_log_path.read_text(encoding="utf-8-sig")
    )
    retrieved_at = str(acquisition.get("fetchedAtEndUtc") or "").strip()
    if not retrieved_at:
        raise SystemExit("obtencion-log sin fetchedAtEndUtc")
    if str(acquisition.get("sha256") or "").strip() != sha256:
        raise SystemExit("obtencion-log con SHA-256 distinto al PDF")

    entries = all_ifc_mappings()
    mapping_summary = validate_ifc_mappings(entries)
    pages, pdf_metadata = _extract_pages(pdf_path)
    page_validation = validate_mapping_against_pages(pages, entries)

    symbols = [entry.symbol for entry in entries]
    ids_by_symbol = audit_common.run_async(_resolve_instrument_ids(symbols))
    payload = build_ifc_observation_payload(
        ids_by_symbol,
        retrieved_at=retrieved_at,
    )
    generated_at = (
        datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )

    evidence_dir.mkdir(parents=True, exist_ok=True)
    (evidence_dir / "extracto-clasificacion-sectorial-estudio-bme.txt").write_text(
        _build_extract_text(pages, sha256=sha256, metadata=pdf_metadata),
        encoding="utf-8",
    )

    manifests: list[dict[str, Any]] = []
    por_valor_dir = evidence_dir / "por-valor"
    for entry in entries:
        manifest = build_ifc_value_manifest(
            entry,
            instrument_id=ids_by_symbol[entry.symbol],
        )
        manifest["source"]["reusedPdfPath"] = _relative(pdf_path)
        manifest["source"]["reusedAcquisitionLogPath"] = _relative(
            acquisition_log_path
        )
        manifest["retrievedAt"] = retrieved_at
        manifest["generatedAtUtc"] = generated_at
        _write_json(por_valor_dir / f"{entry.symbol}.json", manifest)
        manifests.append(manifest)

    _write_json(
        evidence_dir / "mapa-cnmv-ifc-estudio-bme.json",
        {
            "schemaVersion": "dia-d-ifc-sector-mapping-v1",
            "source": {
                "url": CNMV_IFC_SOURCE_URL,
                "sha256": sha256,
                "sourceVersion": CNMV_IFC_SOURCE_VERSION,
                "asOf": CNMV_IFC_AS_OF,
                "reusedPdfPath": _relative(pdf_path),
                "reusedAcquisitionLogPath": _relative(acquisition_log_path),
            },
            "generatedAtUtc": generated_at,
            "count": len(manifests),
            "entries": manifests,
        },
    )
    _write_json(observations_out, payload)

    acquisition_log = {
        "schemaVersion": "dia-d-sector-pit-estudio-bme-generation-v1",
        "source": "CNMV",
        "documentTitle": (
            "Información económica y financiera de las entidades con valores "
            "admitidos en mercados regulados españoles. Primer semestre 2021"
        ),
        "url": CNMV_IFC_SOURCE_URL,
        "sha256": sha256,
        "contentLength": pdf_path.stat().st_size,
        "reusedPdfPath": _relative(pdf_path),
        "reusedAcquisitionLogPath": _relative(acquisition_log_path),
        "pdfDuplicatedInThisFolder": False,
        "fetchedAtStartUtc": acquisition.get("fetchedAtStartUtc"),
        "fetchedAtEndUtc": retrieved_at,
        "retrievedAtUsedForObservations": retrieved_at,
        "httpHeaders": acquisition.get("httpHeaders"),
        "pdfMetadata": pdf_metadata,
        "officialDateEvidence": {
            **dict(acquisition.get("officialDateEvidence") or {}),
            "anchorDateChosen": CNMV_IFC_AS_OF,
        },
        "generatedAtUtc": generated_at,
        "mappingSummary": mapping_summary,
        "pageValidation": page_validation,
        "evidenceFiles": [
            "extracto-clasificacion-sectorial-estudio-bme.txt",
            "mapa-cnmv-ifc-estudio-bme.json",
            "por-valor/<TICKER>.json",
            observations_out.name,
        ],
        "notes": (
            "El PDF oficial no se duplica: se reutiliza el ya verificado en "
            "sector-san-pit-2026-12-21 y se registra su ruta y SHA-256. "
            "retrieved_at es la fecha real de descarga documentada en el "
            "obtencion-log reutilizado; no se fabrica ninguna fecha."
        ),
    }
    _write_json(evidence_dir / "obtencion-log.json", acquisition_log)

    print(
        json.dumps(
            {
                "ok": True,
                "evidenceDir": _relative(evidence_dir),
                "observationsOut": _relative(observations_out),
                "observationCount": len(payload["observations"]),
                "mapping": mapping_summary,
                "pageValidation": page_validation,
                "pdfSha256": sha256,
                "retrievedAt": retrieved_at,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

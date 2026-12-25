"""Importación auditada de vintages FA PIT (``fa_statement_pack_v2``).

El estudio DÍA-D consume ``profile_snapshot.statementPack`` y reconstruye la
foto fundamental ``as-of`` D usando ``availableAt``. Este módulo valida un lote
externo de estados financieros con ``availableAt`` oficial y lo fusiona con el
pack existente mediante :func:`merge_statement_packs`, sin tocar el resto del
``profile_snapshot``.

Reglas fail-closed:
- Procedencia obligatoria: ``source`` no prohibida (ni catálogo actual ni
  fuentes live), ``sourceReference`` no vacía, ``retrievedAt`` real y
  ``pack.capturedAt`` real; ninguno puede ser futuro.
- Cada fila exige ``endDate`` válido, ``availableAt`` obligatorio y
  estrictamente posterior al cierre del periodo, y ``availableAtSource``
  explícito distinto de ``first_capture``.
- ``availableAt`` no puede ser futuro ni posterior a la captura/obtención real.
- Los campos financieros deben ser números finitos (o ``{"raw": número}``).
- Clave de vintage ``(historial, endDate, instante availableAt)``: contenido
  idéntico es duplicado; contenido distinto bajo la misma clave es conflicto y
  bloquea el lote completo. Un mismo periodo con otra fecha de disponibilidad
  es un vintage nuevo (revisión/re-expresión) que se conserva sin sobrescribir
  el anterior.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from hashlib import sha256
from typing import Any

from bolsa_market.fundamentals_as_of import (
    STATEMENT_PACK_SCHEMA_VERSION,
    merge_statement_packs,
    statement_available_at,
    statement_end_date,
)

__all__ = [
    "FaPitCandidateRow",
    "FaPitImportPlan",
    "build_fa_pit_import_plan",
    "material_fingerprint",
    "parse_instant_utc",
]

_HISTORY_KEYS: tuple[str, ...] = (
    "balanceSheetHistory",
    "incomeStatementHistory",
    "cashflowStatementHistory",
)
_ROW_META_KEYS = frozenset({"endDate", "availableAt", "availableAtSource"})
_AVAILABILITY_METADATA_KEYS = frozenset(
    {
        "availableAt",
        "available_at",
        "availableAtSource",
        "publicationDate",
        "publishedAt",
        "filingDate",
        "filedDate",
        "acceptedDate",
    }
)
_PACK_ALLOWED_KEYS = frozenset(
    {"schemaVersion", "capturedAt", "sector", *_HISTORY_KEYS}
)
_FORBIDDEN_SOURCES = frozenset(
    {
        "instruments.sector",
        "instruments_current",
        "catalog_current",
        "catalog",
        "first_capture",
        "yahoo_live",
        "yahoo_finance_live",
        "yahoo_finance",
        "yfinance_live",
    }
)
_FORBIDDEN_AVAILABILITY_SOURCES = frozenset(
    {
        "first_capture",
        "capture",
        "captured_at",
        "retrieved_at",
        "unknown",
        "instruments.sector",
        "catalog",
    }
)


@dataclass(frozen=True, slots=True)
class FaPitCandidateRow:
    """Fila validada lista para fusionar en el pack."""

    history: str
    end_date: str
    available_at: str
    available_at_source: str
    material_sha256: str
    row: dict[str, Any]


@dataclass(frozen=True, slots=True)
class FaPitImportPlan:
    instrument_id: str
    source: str
    source_reference: str
    source_version: str
    retrieved_at: str
    captured_at: str
    current_pack: dict[str, Any] | None
    merged_pack: dict[str, Any] | None
    to_insert: tuple[FaPitCandidateRow, ...]
    rows_added: tuple[FaPitCandidateRow, ...]
    duplicates: tuple[dict[str, Any], ...]
    discarded: tuple[dict[str, Any], ...]
    conflicts: tuple[dict[str, Any], ...]
    rejected: tuple[dict[str, Any], ...]
    previous_row_counts: dict[str, int]
    merged_row_counts: dict[str, int]

    @property
    def ok(self) -> bool:
        return not self.conflicts and not self.rejected

    def summary(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "toInsert": len(self.to_insert),
            "rowsAdded": len(self.rows_added),
            "duplicates": len(self.duplicates),
            "discarded": len(self.discarded),
            "conflicts": len(self.conflicts),
            "rejected": len(self.rejected),
        }


def _field(row: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in row and row[key] is not None:
            return row[key]
    return None


def _required_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    return ""


def _parse_instant_impl(raw: Any) -> tuple[datetime | None, str]:
    value: Any = raw
    if isinstance(raw, Mapping):
        value = raw.get("raw")
        if value is None:
            value = raw.get("fmt")
    text = _required_text(value)
    if not text:
        return None, ""
    if len(text) == 10:
        try:
            parsed_day = date.fromisoformat(text)
        except ValueError:
            return None, text
        return datetime(parsed_day.year, parsed_day.month, parsed_day.day, tzinfo=UTC), text
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None, text
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC), text


def parse_instant_utc(raw: Any) -> datetime | None:
    """Convierte fecha/instante ISO a ``datetime`` UTC; ``None`` si es inválido."""
    parsed, _text = _parse_instant_impl(raw)
    return parsed


def _parse_end_date(raw: Any) -> date | None:
    text = statement_end_date(
        dict(raw) if isinstance(raw, Mapping) else {"endDate": raw}
    )
    if text is None or len(text) != 10:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _numeric_value(node: Any) -> float | None:
    if isinstance(node, bool) or node is None:
        return None
    if isinstance(node, (int, float)):
        value = float(node)
        return value if math.isfinite(value) else None
    if isinstance(node, Mapping):
        raw = node.get("raw")
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return None
        value = float(raw)
        return value if math.isfinite(value) else None
    return None


def _canonical_node(node: Any) -> Any:
    value = _numeric_value(node)
    if value is not None:
        return value
    if isinstance(node, str):
        return node.strip()
    return node


def _material_payload(row: Mapping[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for key, value in row.items():
        if key in _AVAILABILITY_METADATA_KEYS:
            continue
        if key == "endDate":
            payload[key] = statement_end_date(dict(row))
            continue
        payload[key] = _canonical_node(value)
    return payload


def material_fingerprint(row: Mapping[str, Any]) -> str:
    """Huella SHA-256 del contenido material (sin metadatos PIT)."""
    canonical = json.dumps(
        _material_payload(row),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return sha256(canonical.encode("utf-8")).hexdigest()


def _canonical_row_json(row: Mapping[str, Any]) -> str:
    return json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _validate_row(
    raw: Mapping[str, Any],
    *,
    history: str,
    index: int,
    today: date,
    retrieved_dt: datetime | None,
    captured_dt: datetime | None,
) -> tuple[FaPitCandidateRow | None, dict[str, Any] | None]:
    reasons: list[str] = []
    end_date = _parse_end_date(raw.get("endDate"))
    if "endDate" not in raw or raw.get("endDate") in (None, ""):
        reasons.append("end_date_missing")
    elif end_date is None:
        reasons.append("end_date_invalid")
    elif end_date > today:
        reasons.append("end_date_future")

    available_raw = raw.get("availableAt")
    available_dt: datetime | None = None
    available_text = _required_text(
        available_raw.get("raw") if isinstance(available_raw, Mapping) else available_raw
    )
    if "availableAt" not in raw or available_raw in (None, ""):
        reasons.append("available_at_missing")
    else:
        available_dt, available_text = _parse_instant_impl(available_raw)
        if available_dt is None:
            reasons.append("available_at_invalid")
        else:
            if available_dt.date() > today:
                reasons.append("available_at_future")
            if end_date is not None and available_dt.date() <= end_date:
                reasons.append("available_at_not_after_end_date")
            if captured_dt is not None and available_dt > captured_dt:
                reasons.append("available_at_after_captured_at")
            if retrieved_dt is not None and available_dt > retrieved_dt:
                reasons.append("available_at_after_retrieved_at")

    available_source = _required_text(raw.get("availableAtSource"))
    if "availableAtSource" not in raw or not available_source:
        reasons.append("available_at_source_missing")
    elif available_source.lower() in _FORBIDDEN_AVAILABILITY_SOURCES:
        reasons.append("available_at_source_forbidden")

    normalized: dict[str, Any] = {}
    for key, value in raw.items():
        if key in _ROW_META_KEYS:
            continue
        numeric = _numeric_value(value)
        if numeric is None:
            reasons.append(f"invalid_numeric_field:{key}")
        else:
            normalized[key] = numeric
    if not normalized:
        reasons.append("no_financial_fields")

    if reasons:
        return None, {
            "rowIndex": index,
            "history": history,
            "endDate": end_date.isoformat() if end_date is not None else str(raw.get("endDate") or ""),
            "availableAt": available_text,
            "reasons": reasons,
        }
    assert end_date is not None and available_dt is not None

    row: dict[str, Any] = {
        "endDate": end_date.isoformat(),
        "availableAt": available_text,
        "availableAtSource": available_source,
        **normalized,
    }
    return (
        FaPitCandidateRow(
            history=history,
            end_date=end_date.isoformat(),
            available_at=available_text,
            available_at_source=available_source,
            material_sha256=material_fingerprint(row),
            row=row,
        ),
        None,
    )


def _index_existing(
    previous_pack: Mapping[str, Any] | None,
) -> tuple[
    dict[tuple[str, str, datetime], list[tuple[str, str]]],
    dict[str, int],
]:
    index: dict[tuple[str, str, datetime], list[tuple[str, str]]] = {}
    counts: dict[str, int] = {key: 0 for key in _HISTORY_KEYS}
    if not isinstance(previous_pack, Mapping):
        return index, counts
    for history in _HISTORY_KEYS:
        rows = previous_pack.get(history)
        if not isinstance(rows, list):
            continue
        counts[history] = len([row for row in rows if isinstance(row, Mapping)])
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            end = statement_end_date(dict(row))
            available = statement_available_at(dict(row))
            instant = parse_instant_utc(available)
            if end is None or instant is None:
                continue
            key = (history, end, instant)
            index.setdefault(key, []).append(
                (material_fingerprint(row), available or "")
            )
    return index, counts


def build_fa_pit_import_plan(
    payload: Mapping[str, Any],
    *,
    known_instrument_ids: Mapping[str, str],
    previous_pack: Mapping[str, Any] | None,
    today: date,
) -> FaPitImportPlan:
    """Valida el lote completo y calcula el pack fusionado sin escribir."""
    rejected: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []

    if not isinstance(payload, Mapping):
        return FaPitImportPlan(
            instrument_id="",
            source="",
            source_reference="",
            source_version="",
            retrieved_at="",
            captured_at="",
            current_pack=None,
            merged_pack=None,
            to_insert=(),
            rows_added=(),
            duplicates=(),
            discarded=(),
            conflicts=(),
            rejected=({"rowIndex": -1, "reasons": ["payload_not_object"]},),
            previous_row_counts={key: 0 for key in _HISTORY_KEYS},
            merged_row_counts={key: 0 for key in _HISTORY_KEYS},
        )

    raw_instrument = _required_text(
        _field(payload, "instrumentId", "instrument_id")
    )
    canonical_instrument = known_instrument_ids.get(raw_instrument.lower())

    source = _required_text(_field(payload, "source"))
    source_reference = _required_text(
        _field(payload, "sourceReference", "source_reference")
    )
    source_version = _required_text(
        _field(payload, "sourceVersion", "source_version")
    )
    retrieved_dt, retrieved_text = _parse_instant_impl(
        _field(payload, "retrievedAt", "retrieved_at")
    )
    pack_raw = payload.get("pack")
    pack_mapping: Mapping[str, Any] = pack_raw if isinstance(pack_raw, Mapping) else {}
    captured_dt, captured_text = _parse_instant_impl(pack_mapping.get("capturedAt"))

    if not raw_instrument:
        rejected.append({"rowIndex": -1, "reasons": ["instrument_id_missing"]})
    elif canonical_instrument is None:
        rejected.append(
            {
                "rowIndex": -1,
                "instrumentId": raw_instrument,
                "reasons": [f"instrument_unknown:{raw_instrument}"],
            }
        )
    if not source:
        rejected.append({"rowIndex": -1, "reasons": ["source_missing"]})
    elif source.lower() in _FORBIDDEN_SOURCES:
        rejected.append(
            {"rowIndex": -1, "reasons": ["backdating_source_forbidden"]}
        )
    if not source_reference:
        rejected.append({"rowIndex": -1, "reasons": ["source_reference_missing"]})
    if retrieved_dt is None:
        rejected.append({"rowIndex": -1, "reasons": ["retrieved_at_invalid"]})
    elif retrieved_dt.date() > today:
        rejected.append({"rowIndex": -1, "reasons": ["retrieved_at_future"]})
    if not isinstance(pack_raw, Mapping):
        rejected.append({"rowIndex": -1, "reasons": ["pack_missing"]})
    else:
        unknown_pack_keys = sorted(set(pack_raw) - _PACK_ALLOWED_KEYS)
        for key in unknown_pack_keys:
            rejected.append(
                {"rowIndex": -1, "reasons": [f"unexpected_pack_field:{key}"]}
            )
        if pack_raw.get("schemaVersion") != STATEMENT_PACK_SCHEMA_VERSION:
            rejected.append(
                {"rowIndex": -1, "reasons": ["pack_schema_version_invalid"]}
            )
        if captured_dt is None:
            rejected.append({"rowIndex": -1, "reasons": ["captured_at_invalid"]})
        elif captured_dt.date() > today:
            rejected.append({"rowIndex": -1, "reasons": ["captured_at_future"]})

    existing_index, previous_counts = _index_existing(previous_pack)
    batch_seen: dict[tuple[str, str, datetime], tuple[str, FaPitCandidateRow]] = {}
    to_insert: list[FaPitCandidateRow] = []
    total_rows = 0

    if isinstance(pack_raw, Mapping):
        for history in _HISTORY_KEYS:
            raw_rows = pack_raw.get(history)
            if raw_rows is None:
                continue
            if not isinstance(raw_rows, list):
                rejected.append(
                    {
                        "rowIndex": -1,
                        "history": history,
                        "reasons": [f"history_not_list:{history}"],
                    }
                )
                continue
            for index, raw_row in enumerate(raw_rows):
                total_rows += 1
                if not isinstance(raw_row, Mapping):
                    rejected.append(
                        {
                            "rowIndex": index,
                            "history": history,
                            "reasons": ["row_not_object"],
                        }
                    )
                    continue
                candidate, rejection = _validate_row(
                    raw_row,
                    history=history,
                    index=index,
                    today=today,
                    retrieved_dt=retrieved_dt,
                    captured_dt=captured_dt,
                )
                if rejection is not None:
                    rejected.append(rejection)
                    continue
                assert candidate is not None
                available_instant = parse_instant_utc(candidate.available_at)
                assert available_instant is not None
                key = (candidate.history, candidate.end_date, available_instant)

                existing_matches = existing_index.get(key, [])
                if existing_matches:
                    if any(fp == candidate.material_sha256 for fp, _ in existing_matches):
                        duplicates.append(
                            {
                                "rowIndex": index,
                                "history": candidate.history,
                                "endDate": candidate.end_date,
                                "availableAt": candidate.available_at,
                                "materialSha256": candidate.material_sha256,
                                "reason": "duplicate_existing",
                            }
                        )
                    else:
                        conflicts.append(
                            {
                                "rowIndex": index,
                                "history": candidate.history,
                                "endDate": candidate.end_date,
                                "availableAt": candidate.available_at,
                                "existingAvailableAt": existing_matches[0][1],
                                "existingMaterialSha256": existing_matches[0][0],
                                "incomingMaterialSha256": candidate.material_sha256,
                                "reason": "conflict_existing",
                            }
                        )
                    continue

                previous_batch = batch_seen.get(key)
                if previous_batch is not None:
                    previous_fp, previous_candidate = previous_batch
                    if previous_fp == candidate.material_sha256:
                        duplicates.append(
                            {
                                "rowIndex": index,
                                "history": candidate.history,
                                "endDate": candidate.end_date,
                                "availableAt": candidate.available_at,
                                "materialSha256": candidate.material_sha256,
                                "reason": "duplicate_in_batch",
                            }
                        )
                    else:
                        conflicts.append(
                            {
                                "rowIndex": index,
                                "history": candidate.history,
                                "endDate": candidate.end_date,
                                "availableAt": candidate.available_at,
                                "existingAvailableAt": previous_candidate.available_at,
                                "existingMaterialSha256": previous_fp,
                                "incomingMaterialSha256": candidate.material_sha256,
                                "reason": "conflict_in_batch",
                            }
                        )
                    continue

                batch_seen[key] = (candidate.material_sha256, candidate)
                to_insert.append(candidate)

    if total_rows == 0 and not rejected:
        rejected.append({"rowIndex": -1, "reasons": ["no_statement_rows"]})

    base_previous = dict(previous_pack) if isinstance(previous_pack, Mapping) else None
    current_pack: dict[str, Any] | None = None
    merged_pack: dict[str, Any] | None = None
    rows_added: list[FaPitCandidateRow] = []
    discarded: list[dict[str, Any]] = []
    merged_counts: dict[str, int] = {key: 0 for key in _HISTORY_KEYS}

    blocked = bool(conflicts or rejected)
    if not blocked:
        if to_insert:
            histories: dict[str, list[dict[str, Any]]] = {
                key: [] for key in _HISTORY_KEYS
            }
            for candidate in to_insert:
                histories[candidate.history].append(candidate.row)
            previous_sector = (
                previous_pack.get("sector")
                if isinstance(previous_pack, Mapping)
                else None
            )
            current_pack = {
                "schemaVersion": STATEMENT_PACK_SCHEMA_VERSION,
                "capturedAt": captured_text,
                "sector": previous_sector,
                **histories,
            }
            merged_pack = merge_statement_packs(base_previous, current_pack)
            if merged_pack is not None:
                for history in _HISTORY_KEYS:
                    merged_rows = merged_pack.get(history)
                    if isinstance(merged_rows, list):
                        merged_counts[history] = len(
                            [row for row in merged_rows if isinstance(row, Mapping)]
                        )
                prev_counter: Counter[str] = Counter()
                if base_previous is not None:
                    for history in _HISTORY_KEYS:
                        rows = base_previous.get(history)
                        if isinstance(rows, list):
                            for row in rows:
                                if isinstance(row, Mapping):
                                    prev_counter[
                                        f"{history}:{_canonical_row_json(row)}"
                                    ] += 1
                added_counter: Counter[str] = Counter()
                for history in _HISTORY_KEYS:
                    rows = merged_pack.get(history)
                    if isinstance(rows, list):
                        for row in rows:
                            if isinstance(row, Mapping):
                                added_counter[
                                    f"{history}:{_canonical_row_json(row)}"
                                ] += 1
                delta = added_counter - prev_counter
                for candidate in to_insert:
                    canonical = (
                        f"{candidate.history}:{_canonical_row_json(candidate.row)}"
                    )
                    if delta[canonical] > 0:
                        delta[canonical] -= 1
                        rows_added.append(candidate)
                    else:
                        discarded.append(
                            {
                                "history": candidate.history,
                                "endDate": candidate.end_date,
                                "availableAt": candidate.available_at,
                                "materialSha256": candidate.material_sha256,
                                "reason": "identical_content_existing_vintage",
                            }
                        )
        else:
            merged_counts = dict(previous_counts)

    return FaPitImportPlan(
        instrument_id=canonical_instrument or raw_instrument,
        source=source,
        source_reference=source_reference,
        source_version=source_version,
        retrieved_at=retrieved_text,
        captured_at=captured_text,
        current_pack=current_pack,
        merged_pack=merged_pack,
        to_insert=tuple(to_insert),
        rows_added=tuple(rows_added),
        duplicates=tuple(duplicates),
        discarded=tuple(discarded),
        conflicts=tuple(conflicts),
        rejected=tuple(rejected),
        previous_row_counts=previous_counts,
        merged_row_counts=merged_counts,
    )

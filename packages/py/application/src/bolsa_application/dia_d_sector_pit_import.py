"""Importación auditada de observaciones PIT de sector (fuente histórica externa).

El Sim Walk no puede inferir sectores históricos desde ``instruments.sector``
(es el valor actual del catálogo y se sobrescribe). Este módulo valida un lote
externo con procedencia demostrable y decide qué filas insertar, cuáles son
duplicados idempotentes, cuáles entran en conflicto y cuáles se rechazan.

Reglas fail-closed:
- ``sector``, ``source``, ``source_reference``, ``source_version`` y
  ``retrieved_at`` son obligatorios y no vacíos.
- El instrumento debe existir en el catálogo (por ``instrument_id`` canónico,
  comparación insensible a mayúsculas).
- ``as_of`` debe ser una fecha ISO válida, no futura respecto a ``today`` y
  anterior o igual a la fecha de ``retrieved_at``.
- ``retrieved_at`` no puede ser futuro respecto a ``today``.
- No se aceptan fuentes que equivalgan al sector actual del catálogo
  (``instruments.sector`` u equivalentes): eso sería backdating no demostrable.
- Clave única ``(instrument_id, as_of)``: una fila existente idéntica es
  duplicado; cualquier diferencia de sector/fuente/procedencia es conflicto y
  bloquea el lote (no se sobrescribe).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

__all__ = [
    "SectorObservationImportPlan",
    "SectorObservationInput",
    "SectorObservationRecord",
    "build_sector_observation_import_plan",
    "parse_as_of",
    "parse_retrieved_at",
]

_FORBIDDEN_SOURCES = frozenset(
    {
        "instruments.sector",
        "instruments_current",
        "catalog_current",
        "catalog",
    }
)


@dataclass(frozen=True, slots=True)
class SectorObservationInput:
    instrument_id: str
    as_of: str
    sector: str
    source: str
    source_reference: str
    source_version: str
    retrieved_at: str


@dataclass(frozen=True, slots=True)
class SectorObservationRecord:
    """Fila ya existente (o validada) para comparar conflictos/duplicados."""

    instrument_id: str
    as_of: str
    sector: str
    source: str
    source_reference: str
    source_version: str
    retrieved_at: str = ""


@dataclass(frozen=True, slots=True)
class SectorObservationImportPlan:
    to_insert: tuple[SectorObservationInput, ...]
    duplicates: tuple[dict[str, Any], ...]
    conflicts: tuple[dict[str, Any], ...]
    rejected: tuple[dict[str, Any], ...]

    @property
    def ok(self) -> bool:
        return not self.conflicts and not self.rejected

    def summary(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "toInsert": len(self.to_insert),
            "duplicates": len(self.duplicates),
            "conflicts": len(self.conflicts),
            "rejected": len(self.rejected),
        }


def _field(row: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in row and row[key] is not None:
            return row[key]
    return None


def parse_as_of(raw: Any) -> date | None:
    text = str(raw or "").strip()
    if len(text) != 10:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def parse_retrieved_at(raw: Any) -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    if len(text) == 10:
        parsed_date = parse_as_of(text)
        if parsed_date is None:
            return None
        return datetime(parsed_date.year, parsed_date.month, parsed_date.day, tzinfo=UTC)
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        value = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _core_matches(
    left: SectorObservationInput | SectorObservationRecord,
    right: SectorObservationInput | SectorObservationRecord,
) -> bool:
    return (
        left.instrument_id == right.instrument_id
        and left.as_of == right.as_of
        and left.sector == right.sector
        and left.source == right.source
        and left.source_reference == right.source_reference
        and left.source_version == right.source_version
    )


def _validate_row(
    raw: Mapping[str, Any],
    *,
    index: int,
    known_instrument_ids: Mapping[str, str],
    today: date,
) -> tuple[SectorObservationInput | None, dict[str, Any] | None]:
    reasons: list[str] = []
    raw_instrument = str(
        _field(raw, "instrumentId", "instrument_id") or ""
    ).strip()
    canonical_instrument = known_instrument_ids.get(raw_instrument.lower())
    if not raw_instrument:
        reasons.append("instrument_id_missing")
    elif canonical_instrument is None:
        reasons.append(f"instrument_unknown:{raw_instrument}")

    raw_as_of = _field(raw, "asOf", "as_of")
    as_of_date = parse_as_of(raw_as_of)
    if as_of_date is None:
        reasons.append("as_of_invalid")
    elif as_of_date > today:
        reasons.append("as_of_future")

    sector = str(_field(raw, "sector") or "").strip()
    if not sector:
        reasons.append("sector_missing")

    source = str(_field(raw, "source") or "").strip()
    if not source:
        reasons.append("source_missing")
    elif source.lower() in _FORBIDDEN_SOURCES:
        reasons.append("backdating_from_current_catalog_forbidden")

    source_reference = str(
        _field(raw, "sourceReference", "source_reference") or ""
    ).strip()
    if not source_reference:
        reasons.append("source_reference_missing")

    source_version = str(
        _field(raw, "sourceVersion", "source_version") or ""
    ).strip()
    if not source_version:
        reasons.append("source_version_missing")

    raw_retrieved = _field(raw, "retrievedAt", "retrieved_at")
    retrieved_dt = parse_retrieved_at(raw_retrieved)
    if retrieved_dt is None:
        reasons.append("retrieved_at_invalid")
    else:
        if retrieved_dt.date() > today:
            reasons.append("retrieved_at_future")
        if as_of_date is not None and as_of_date > retrieved_dt.date():
            reasons.append("as_of_after_retrieved_at")

    if reasons:
        return None, {
            "rowIndex": index,
            "instrumentId": raw_instrument,
            "asOf": str(raw_as_of or "").strip(),
            "reasons": reasons,
        }
    assert (
        canonical_instrument is not None
        and as_of_date is not None
        and retrieved_dt is not None
    )
    return (
        SectorObservationInput(
            instrument_id=canonical_instrument,
            as_of=as_of_date.isoformat(),
            sector=sector,
            source=source,
            source_reference=source_reference,
            source_version=source_version,
            retrieved_at=retrieved_dt.isoformat(),
        ),
        None,
    )


def build_sector_observation_import_plan(
    rows: Sequence[Any],
    *,
    known_instrument_ids: Mapping[str, str],
    existing: Sequence[SectorObservationRecord] = (),
    today: date,
) -> SectorObservationImportPlan:
    """Valida el lote completo sin escribir; el llamante aplica ``to_insert``."""
    existing_by_key: dict[tuple[str, str], SectorObservationRecord] = {
        (record.instrument_id, record.as_of): record for record in existing
    }
    to_insert: list[SectorObservationInput] = []
    duplicates: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen: dict[tuple[str, str], SectorObservationInput] = {}

    for index, raw in enumerate(rows):
        if not isinstance(raw, Mapping):
            rejected.append(
                {
                    "rowIndex": index,
                    "instrumentId": "",
                    "asOf": "",
                    "reasons": ["row_not_object"],
                }
            )
            continue
        candidate, rejection = _validate_row(
            raw,
            index=index,
            known_instrument_ids=known_instrument_ids,
            today=today,
        )
        if rejection is not None:
            rejected.append(rejection)
            continue
        assert candidate is not None
        key = (candidate.instrument_id, candidate.as_of)
        existing_record = existing_by_key.get(key)
        if existing_record is not None:
            if _core_matches(candidate, existing_record):
                duplicates.append(
                    {
                        "rowIndex": index,
                        "instrumentId": candidate.instrument_id,
                        "asOf": candidate.as_of,
                        "reason": "duplicate_existing",
                    }
                )
            else:
                conflicts.append(
                    {
                        "rowIndex": index,
                        "instrumentId": candidate.instrument_id,
                        "asOf": candidate.as_of,
                        "existingSector": existing_record.sector,
                        "incomingSector": candidate.sector,
                        "reason": "conflict_existing",
                    }
                )
            continue
        previous = seen.get(key)
        if previous is not None:
            if _core_matches(candidate, previous):
                duplicates.append(
                    {
                        "rowIndex": index,
                        "instrumentId": candidate.instrument_id,
                        "asOf": candidate.as_of,
                        "reason": "duplicate_in_batch",
                    }
                )
            else:
                conflicts.append(
                    {
                        "rowIndex": index,
                        "instrumentId": candidate.instrument_id,
                        "asOf": candidate.as_of,
                        "existingSector": previous.sector,
                        "incomingSector": candidate.sector,
                        "reason": "conflict_in_batch",
                    }
                )
            continue
        seen[key] = candidate
        to_insert.append(candidate)

    return SectorObservationImportPlan(
        to_insert=tuple(to_insert),
        duplicates=tuple(duplicates),
        conflicts=tuple(conflicts),
        rejected=tuple(rejected),
    )

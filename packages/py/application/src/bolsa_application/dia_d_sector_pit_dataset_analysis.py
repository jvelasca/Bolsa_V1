"""Análisis de solo lectura del dataset sectorial PIT (Gate 0 DÍA-D).

Lógica pura y determinista: recibe las observaciones de sector disponibles
(``instrument_sector_observations``) y el universo canónico, y decide si el
dataset está ausente (``NOT_STARTED``), parcial (``IN_PROGRESS``), bloqueado
por conflictos/procedencia inválida (``BLOCKED``) o completo para ``t0``
(``COMPLETE``).

Reutiliza las validaciones del contrato de importación
(``dia_d_sector_pit_import``): fechas ISO, procedencia obligatoria, ausencia de
backdating desde el catálogo actual y clave única ``(instrument_id, as_of)``.
No escribe ni consulta base de datos.

``retrieved_at`` es el instante UTC en que el sistema recibió la información;
``as_of`` es el día de observación (no una fecha de efectividad histórica).
La métrica de frescura mide la antigüedad operativa de la observación frente
al día de referencia (``today``) y es puramente informativa: no altera el
estado fail-closed ni los ``issues`` del dataset.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from bolsa_application.dia_d_sector_pit_import import parse_as_of, parse_retrieved_at
from bolsa_application.dia_d_sim_pit_audit import is_forbidden_sector_source

__all__ = [
    "DATASET_ANALYSIS_SCHEMA_VERSION",
    "analyze_sector_pit_dataset",
]

DATASET_ANALYSIS_SCHEMA_VERSION = "dia-d-sector-pit-dataset-analysis-v2"


@dataclass(frozen=True, slots=True)
class _ParsedObservation:
    row_index: int
    instrument_id: str
    as_of: date
    sector: str
    source: str
    source_reference: str
    source_version: str
    retrieved_at: datetime

    def core(self) -> tuple[str, str, str, str]:
        return (self.sector, self.source, self.source_reference, self.source_version)


def _field(row: object, *names: str) -> object:
    if isinstance(row, Mapping):
        for name in names:
            if name in row and row[name] is not None:
                return row[name]
        return None
    for name in names:
        if hasattr(row, name):
            value = getattr(row, name)
            if value is not None:
                return value
    return None


def _text(row: object, *names: str) -> str:
    return str(_field(row, *names) or "").strip()


def _parse_day(raw: object) -> date | None:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    return parse_as_of(raw)


def _parse_retrieved(raw: object) -> datetime | None:
    if isinstance(raw, datetime):
        if raw.tzinfo is None:
            return raw.replace(tzinfo=UTC)
        return raw.astimezone(UTC)
    if isinstance(raw, date):
        return datetime(raw.year, raw.month, raw.day, tzinfo=UTC)
    return parse_retrieved_at(raw)


def _validate_row(
    row: object,
    *,
    row_index: int,
    today: date,
) -> tuple[_ParsedObservation | None, dict[str, Any] | None]:
    reasons: list[str] = []
    instrument_id = _text(row, "instrumentId", "instrument_id")
    if not instrument_id:
        reasons.append("instrument_id_missing")

    raw_as_of = _field(row, "asOf", "as_of")
    as_of = _parse_day(raw_as_of)
    if as_of is None:
        reasons.append("as_of_invalid")
    elif as_of > today:
        reasons.append("as_of_future")

    sector = _text(row, "sector")
    if not sector:
        reasons.append("sector_missing")

    source = _text(row, "source")
    if not source:
        reasons.append("source_missing")
    elif is_forbidden_sector_source(source):
        reasons.append("backdating_from_current_catalog_forbidden")

    source_reference = _text(row, "sourceReference", "source_reference")
    if not source_reference:
        reasons.append("source_reference_missing")

    source_version = _text(row, "sourceVersion", "source_version")
    if not source_version:
        reasons.append("source_version_missing")

    raw_retrieved = _field(row, "retrievedAt", "retrieved_at")
    retrieved_at = _parse_retrieved(raw_retrieved)
    if retrieved_at is None:
        reasons.append("retrieved_at_invalid")
    else:
        if retrieved_at.date() > today:
            reasons.append("retrieved_at_future")
        if as_of is not None and as_of > retrieved_at.date():
            reasons.append("as_of_after_retrieved_at")

    if reasons:
        return None, {
            "rowIndex": row_index,
            "instrumentId": instrument_id,
            "asOf": str(raw_as_of or "").strip(),
            "reasons": reasons,
        }
    assert as_of is not None and retrieved_at is not None
    return (
        _ParsedObservation(
            row_index=row_index,
            instrument_id=instrument_id,
            as_of=as_of,
            sector=sector,
            source=source,
            source_reference=source_reference,
            source_version=source_version,
            retrieved_at=retrieved_at,
        ),
        None,
    )


def _sorted_counts(values: Sequence[str]) -> dict[str, int]:
    counts = Counter(values)
    return {key: counts[key] for key in sorted(counts)}


def _date_range(days: Sequence[date]) -> dict[str, str | None]:
    if not days:
        return {"min": None, "max": None}
    return {"min": min(days).isoformat(), "max": max(days).isoformat()}


def _datetime_range(values: Sequence[datetime]) -> dict[str, str | None]:
    if not values:
        return {"min": None, "max": None}
    return {"min": min(values).isoformat(), "max": max(values).isoformat()}


def analyze_sector_pit_dataset(
    observations: Sequence[object],
    *,
    universe_ids: Sequence[str],
    t0: str | date,
    today: date | None = None,
    max_age_days: int = 0,
) -> dict[str, Any]:
    """Analiza cobertura, procedencia y conflictos del dataset sectorial PIT.

    - ``observations`` puede ser una secuencia de mappings (claves camelCase o
      snake_case) o de objetos con atributos homónimos.
    - ``universe_ids`` son los ``instruments.id`` canónicos esperados.
    - ``t0`` es la fecha de corte PIT (``as_of <= t0`` es utilizable).
    - ``today`` fija la referencia para detectar fechas futuras; si es ``None``
      se usa la fecha UTC actual.
    - ``max_age_days`` define el umbral de frescura: una observación es
      ``fresh`` si ``(today - as_of).days <= max_age_days`` (por defecto ``0``,
      solo observaciones del mismo día de referencia). La frescura es
      informativa y no modifica ``status`` ni ``issues``.

    El estado es fail-closed: cualquier conflicto o fila con procedencia/fecha
    inválida bloquea (``BLOCKED``); solo hay ``COMPLETE`` cuando los 81 (o el
    tamaño real del universo) tienen observación válida ``<= t0`` sin bloqueos.
    """
    if isinstance(max_age_days, bool) or not isinstance(max_age_days, int):
        raise ValueError(f"max_age_days_invalid:{max_age_days!r}")
    if max_age_days < 0:
        raise ValueError(f"max_age_days_invalid:{max_age_days!r}")
    reference_day = today if today is not None else datetime.now(UTC).date()
    if isinstance(t0, datetime):
        t0_date = t0.date()
    elif isinstance(t0, date):
        t0_date = t0
    else:
        parsed_t0 = parse_as_of(t0)
        if parsed_t0 is None:
            raise ValueError(f"t0_invalid:{t0!r}")
        t0_date = parsed_t0

    rows = list(observations)
    universe = sorted({str(item).strip() for item in universe_ids if str(item).strip()})
    universe_set = set(universe)

    invalid_rows: list[dict[str, Any]] = []
    unique_valid: list[_ParsedObservation] = []
    duplicates: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    seen: dict[tuple[str, str], _ParsedObservation] = {}
    out_of_universe: set[str] = set()

    for row_index, raw in enumerate(rows):
        parsed, rejection = _validate_row(raw, row_index=row_index, today=reference_day)
        if rejection is not None:
            invalid_rows.append(rejection)
            continue
        assert parsed is not None
        if parsed.instrument_id not in universe_set:
            out_of_universe.add(parsed.instrument_id)
        key = (parsed.instrument_id, parsed.as_of.isoformat())
        previous = seen.get(key)
        if previous is not None:
            if previous.core() == parsed.core():
                duplicates.append(
                    {
                        "rowIndex": parsed.row_index,
                        "instrumentId": parsed.instrument_id,
                        "asOf": parsed.as_of.isoformat(),
                        "reason": "duplicate_identical",
                    }
                )
            else:
                conflicts.append(
                    {
                        "rowIndex": parsed.row_index,
                        "instrumentId": parsed.instrument_id,
                        "asOf": parsed.as_of.isoformat(),
                        "existingSector": previous.sector,
                        "incomingSector": parsed.sector,
                        "existingSource": previous.source,
                        "incomingSource": parsed.source,
                        "reason": "conflict_same_day",
                    }
                )
            continue
        seen[key] = parsed
        unique_valid.append(parsed)

    invalid_rows.sort(
        key=lambda item: (item["instrumentId"], item["asOf"], item["rowIndex"])
    )
    duplicates.sort(key=lambda item: (item["instrumentId"], item["asOf"], item["rowIndex"]))
    conflicts.sort(key=lambda item: (item["instrumentId"], item["asOf"], item["rowIndex"]))

    rows_by_instrument: dict[str, list[_ParsedObservation]] = {
        instrument_id: [] for instrument_id in universe
    }
    for parsed in unique_valid:
        if parsed.instrument_id in rows_by_instrument:
            rows_by_instrument[parsed.instrument_id].append(parsed)

    per_instrument: list[dict[str, Any]] = []
    missing: list[str] = []
    future_only: list[str] = []
    observed_rows: list[_ParsedObservation] = []
    universe_row_count = 0

    for instrument_id in universe:
        instrument_rows = rows_by_instrument[instrument_id]
        universe_row_count += len(instrument_rows)
        usable = [item for item in instrument_rows if item.as_of <= t0_date]
        future = [item for item in instrument_rows if item.as_of > t0_date]
        latest = max(usable, key=lambda item: item.as_of) if usable else None
        age_days: int | None = None
        freshness = "not_observed"
        if latest is not None:
            observed_rows.append(latest)
            status = "observed"
            age_days = max(0, (reference_day - latest.as_of).days)
            freshness = "fresh" if age_days <= max_age_days else "stale"
        elif future:
            future_only.append(instrument_id)
            status = "future_only"
        else:
            missing.append(instrument_id)
            status = "missing"
        per_instrument.append(
            {
                "instrumentId": instrument_id,
                "status": status,
                "sector": latest.sector if latest is not None else None,
                "asOf": latest.as_of.isoformat() if latest is not None else None,
                "source": latest.source if latest is not None else None,
                "sourceReference": (
                    latest.source_reference if latest is not None else None
                ),
                "sourceVersion": latest.source_version if latest is not None else None,
                "retrievedAt": (
                    latest.retrieved_at.isoformat() if latest is not None else None
                ),
                "observations": len(instrument_rows),
                "observationsAfterT0": len(future),
                "ageDays": age_days,
                "freshness": freshness,
            }
        )

    expected = len(universe)
    observed = len(observed_rows)

    if not universe:
        status = "BLOCKED"
    elif not rows:
        status = "NOT_STARTED"
    elif conflicts or invalid_rows:
        status = "BLOCKED"
    elif expected > 0 and observed == expected:
        status = "COMPLETE"
    else:
        status = "IN_PROGRESS"

    issues: list[str] = []
    if not universe:
        issues.append("universe_empty")
    if invalid_rows:
        issues.append(f"invalid_rows:{len(invalid_rows)}")
    if conflicts:
        issues.append(f"conflicts:{len(conflicts)}")
    if missing:
        issues.append(f"missing:{len(missing)}")
    if future_only:
        issues.append(f"future_only:{len(future_only)}")
    if out_of_universe:
        issues.append(f"out_of_universe:{len(out_of_universe)}")

    invalid_reason_counts: Counter[str] = Counter()
    for item in invalid_rows:
        for reason in item["reasons"]:
            invalid_reason_counts[str(reason)] += 1

    coverage = {
        "expectedCount": expected,
        "observedCount": observed,
        "missingCount": len(missing),
        "futureOnlyCount": len(future_only),
        "coveragePct": round(observed / expected * 100.0, 2) if expected else 0.0,
        "complete": status == "COMPLETE",
    }

    fresh_entries = [
        item for item in per_instrument if item["freshness"] == "fresh"
    ]
    stale_entries = [
        item for item in per_instrument if item["freshness"] == "stale"
    ]
    stale_count = len(stale_entries)
    observed_days = [item.as_of for item in observed_rows]
    freshness_block = {
        "referenceDay": reference_day.isoformat(),
        "maxAgeDays": max_age_days,
        "freshCount": len(fresh_entries),
        "staleCount": stale_count,
        "stalePct": (
            round(stale_count / observed * 100.0, 2) if observed else 0.0
        ),
        "oldestAsOf": min(observed_days).isoformat() if observed_days else None,
        "newestAsOf": max(observed_days).isoformat() if observed_days else None,
    }
    warnings: list[str] = []
    if stale_count:
        warnings.append(f"stale_instruments:{stale_count}")

    conflict_summary = sorted(
        [
            {
                "instrumentId": item["instrumentId"],
                "asOf": item["asOf"],
                "existingSector": item["existingSector"],
                "incomingSector": item["incomingSector"],
                "existingSource": item["existingSource"],
                "incomingSource": item["incomingSource"],
            }
            for item in conflicts
        ],
        key=lambda item: (item["instrumentId"], item["asOf"]),
    )

    return {
        "schemaVersion": DATASET_ANALYSIS_SCHEMA_VERSION,
        "status": status,
        "t0": t0_date.isoformat(),
        "asOfToday": reference_day.isoformat(),
        "coverage": coverage,
        "counts": {
            "rows": len(rows),
            "universeRows": universe_row_count,
            "validRows": len(unique_valid),
            "outOfUniverseRows": sum(
                1 for item in unique_valid if item.instrument_id not in universe_set
            ),
            "invalidRows": len(invalid_rows),
            "duplicates": len(duplicates),
            "conflicts": len(conflicts),
        },
        "missing": missing,
        "futureOnly": future_only,
        "issues": issues,
        "warnings": warnings,
        "invalidReasonCounts": {
            key: invalid_reason_counts[key] for key in sorted(invalid_reason_counts)
        },
        "invalidRows": invalid_rows,
        "duplicates": duplicates,
        "conflicts": conflicts,
        "conflictSummary": conflict_summary,
        "freshness": freshness_block,
        "distribution": {
            "sectors": _sorted_counts([item.sector for item in observed_rows]),
            "sources": _sorted_counts([item.source for item in observed_rows]),
            "sourceVersions": _sorted_counts(
                [item.source_version for item in observed_rows]
            ),
            "asOfRange": _date_range([item.as_of for item in observed_rows]),
            "retrievedAtRange": _datetime_range(
                [item.retrieved_at for item in observed_rows]
            ),
        },
        "perInstrument": per_instrument,
    }

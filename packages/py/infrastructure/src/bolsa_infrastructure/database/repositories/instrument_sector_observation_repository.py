"""Lectura/escritura PIT de observaciones de sector por instrumento."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_infrastructure.database.models import InstrumentSectorObservationRow
from bolsa_infrastructure.ids import new_id

__all__ = [
    "InstrumentSectorObservation",
    "InstrumentSectorObservationInsert",
    "SqlAlchemyInstrumentSectorObservationRepository",
    "latest_sector_observations",
]


@dataclass(frozen=True, slots=True)
class InstrumentSectorObservation:
    instrument_id: str
    as_of: str
    sector: str
    source: str
    source_reference: str = ""
    source_version: str = ""
    retrieved_at: str = ""


@dataclass(frozen=True, slots=True)
class InstrumentSectorObservationInsert:
    """Fila validada lista para insertar (procedencia obligatoria)."""

    instrument_id: str
    as_of: str
    sector: str
    source: str
    source_reference: str
    source_version: str
    retrieved_at: str


def _iso_datetime(value: object) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC).isoformat()
        return value.astimezone(UTC).isoformat()
    return str(value or "").strip()


def latest_sector_observations(
    rows: Sequence[tuple[str, object, str, str, str, str, object]],
    *,
    as_of: str,
) -> dict[str, InstrumentSectorObservation]:
    """Selecciona por instrumento la observación más reciente con ``as_of <= D``.

    ``rows`` son ``(instrument_id, as_of_date, sector, source, source_reference,
    source_version, retrieved_at)``. Los identificadores conservan su casing
    canónico (``instruments.id``); no se normalizan a mayúsculas. Fail-closed:
    fechas inválidas o sectores vacíos se ignoran; no se rellena con otro dato.
    """
    cut = str(as_of or "").strip()[:10]
    if not cut:
        return {}
    try:
        cut_date = date.fromisoformat(cut)
    except ValueError:
        return {}
    best: dict[str, InstrumentSectorObservation] = {}
    for (
        instrument_id,
        raw_date,
        raw_sector,
        raw_source,
        raw_reference,
        raw_version,
        raw_retrieved_at,
    ) in rows:
        sym = str(instrument_id or "").strip()
        sector = str(raw_sector or "").strip()
        if not sym or not sector:
            continue
        if isinstance(raw_date, date):
            obs_date = raw_date
        else:
            try:
                obs_date = date.fromisoformat(str(raw_date or "")[:10])
            except ValueError:
                continue
        if obs_date > cut_date:
            continue
        source = str(raw_source or "").strip() or "unknown"
        candidate = InstrumentSectorObservation(
            instrument_id=sym,
            as_of=obs_date.isoformat(),
            sector=sector,
            source=source,
            source_reference=str(raw_reference or "").strip(),
            source_version=str(raw_version or "").strip(),
            retrieved_at=_iso_datetime(raw_retrieved_at),
        )
        existing = best.get(sym)
        if existing is None or candidate.as_of > existing.as_of:
            best[sym] = candidate
    return best


class SqlAlchemyInstrumentSectorObservationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def latest_as_of(
        self,
        instrument_ids: Sequence[str],
        *,
        as_of: str,
    ) -> dict[str, InstrumentSectorObservation]:
        """Observación más reciente ``<= as_of`` por ``instrument_id`` canónico."""
        wanted = sorted(
            {str(instrument_id).strip() for instrument_id in instrument_ids if str(instrument_id).strip()}
        )
        if not wanted:
            return {}
        try:
            cut_date = date.fromisoformat(str(as_of or "").strip()[:10])
        except ValueError:
            return {}
        stmt = (
            select(
                InstrumentSectorObservationRow.instrument_id,
                InstrumentSectorObservationRow.as_of,
                InstrumentSectorObservationRow.sector,
                InstrumentSectorObservationRow.source,
                InstrumentSectorObservationRow.source_reference,
                InstrumentSectorObservationRow.source_version,
                InstrumentSectorObservationRow.retrieved_at,
            )
            .where(
                InstrumentSectorObservationRow.instrument_id.in_(wanted),
                InstrumentSectorObservationRow.as_of <= cut_date,
            )
            .order_by(
                InstrumentSectorObservationRow.instrument_id.asc(),
                InstrumentSectorObservationRow.as_of.desc(),
            )
        )
        rows = (await self._session.execute(stmt)).all()
        return latest_sector_observations(
            [
                (r[0], r[1], r[2], r[3], r[4], r[5], r[6])
                for r in rows
            ],
            as_of=as_of,
        )

    async def latest_available(
        self,
        instrument_ids: Sequence[str],
    ) -> dict[str, InstrumentSectorObservation]:
        """Observación más reciente existente por instrumento (sin corte PIT).

        Solo debe usarse en un fallback PIT declarado y visible: conserva la
        fecha real de la observación, nunca la sustituye por ``t0``.
        """
        wanted = sorted(
            {str(instrument_id).strip() for instrument_id in instrument_ids if str(instrument_id).strip()}
        )
        if not wanted:
            return {}
        stmt = (
            select(
                InstrumentSectorObservationRow.instrument_id,
                InstrumentSectorObservationRow.as_of,
                InstrumentSectorObservationRow.sector,
                InstrumentSectorObservationRow.source,
                InstrumentSectorObservationRow.source_reference,
                InstrumentSectorObservationRow.source_version,
                InstrumentSectorObservationRow.retrieved_at,
            )
            .where(InstrumentSectorObservationRow.instrument_id.in_(wanted))
            .order_by(
                InstrumentSectorObservationRow.instrument_id.asc(),
                InstrumentSectorObservationRow.as_of.desc(),
            )
        )
        rows = (await self._session.execute(stmt)).all()
        return latest_sector_observations(
            [
                (r[0], r[1], r[2], r[3], r[4], r[5], r[6])
                for r in rows
            ],
            as_of="9999-12-31",
        )

    async def list_for_instruments(
        self,
        instrument_ids: Sequence[str],
    ) -> list[InstrumentSectorObservation]:
        wanted = sorted(
            {str(instrument_id).strip() for instrument_id in instrument_ids if str(instrument_id).strip()}
        )
        if not wanted:
            return []
        stmt = (
            select(
                InstrumentSectorObservationRow.instrument_id,
                InstrumentSectorObservationRow.as_of,
                InstrumentSectorObservationRow.sector,
                InstrumentSectorObservationRow.source,
                InstrumentSectorObservationRow.source_reference,
                InstrumentSectorObservationRow.source_version,
                InstrumentSectorObservationRow.retrieved_at,
            )
            .where(InstrumentSectorObservationRow.instrument_id.in_(wanted))
            .order_by(
                InstrumentSectorObservationRow.instrument_id.asc(),
                InstrumentSectorObservationRow.as_of.asc(),
            )
        )
        rows = (await self._session.execute(stmt)).all()
        out: list[InstrumentSectorObservation] = []
        for r in rows:
            obs_date = r[1]
            as_of_text = (
                obs_date.isoformat()
                if isinstance(obs_date, date)
                else str(obs_date or "")[:10]
            )
            out.append(
                InstrumentSectorObservation(
                    instrument_id=str(r[0] or "").strip(),
                    as_of=as_of_text,
                    sector=str(r[2] or "").strip(),
                    source=str(r[3] or "").strip(),
                    source_reference=str(r[4] or "").strip(),
                    source_version=str(r[5] or "").strip(),
                    retrieved_at=_iso_datetime(r[6]),
                )
            )
        return out

    async def record_observation(
        self,
        row: InstrumentSectorObservationInsert,
    ) -> str:
        """Registra una captura sin sobrescribir el histórico.

        Devuelve ``"inserted"`` si la clave ``(instrument_id, as_of)`` era nueva,
        ``"duplicate"`` si ya existía una fila idéntica (idempotente) o
        ``"conflict"`` si existía con distinto sector/procedencia (no se escribe).
        El llamante hace el commit atómico.

        La escritura es un único ``INSERT ... ON CONFLICT (instrument_id, as_of)
        DO NOTHING RETURNING id``: dos escritores concurrentes sobre la misma clave
        convergen en una sola fila sin ``IntegrityError`` ni sobrescritura. El
        perdedor de la carrera relee la fila ya confirmada y la clasifica como
        duplicado o conflicto.
        """
        obs_date = date.fromisoformat(row.as_of[:10])
        incoming = (
            row.sector.strip(),
            row.source.strip(),
            row.source_reference.strip(),
            row.source_version.strip(),
        )
        insert_stmt = (
            pg_insert(InstrumentSectorObservationRow)
            .values(
                id=new_id(),
                instrument_id=row.instrument_id,
                as_of=obs_date,
                sector=incoming[0],
                source=incoming[1],
                source_reference=incoming[2],
                source_version=incoming[3],
                retrieved_at=datetime.fromisoformat(row.retrieved_at),
                created_at=datetime.now(UTC),
            )
            .on_conflict_do_nothing(
                index_elements=[
                    InstrumentSectorObservationRow.instrument_id,
                    InstrumentSectorObservationRow.as_of,
                ]
            )
            .returning(InstrumentSectorObservationRow.id)
        )
        inserted = (await self._session.execute(insert_stmt)).first()
        if inserted is not None:
            return "inserted"
        existing_stmt = select(
            InstrumentSectorObservationRow.sector,
            InstrumentSectorObservationRow.source,
            InstrumentSectorObservationRow.source_reference,
            InstrumentSectorObservationRow.source_version,
        ).where(
            InstrumentSectorObservationRow.instrument_id == row.instrument_id,
            InstrumentSectorObservationRow.as_of == obs_date,
        )
        existing = (await self._session.execute(existing_stmt)).first()
        if existing is None:
            # La fila en conflicto desapareció entre el INSERT y la relectura:
            # fail-closed, no se inventa un resultado ni se reintenta silenciosamente.
            raise RuntimeError("sector_observation_conflict_without_row")
        existing_core = tuple(str(value or "").strip() for value in existing)
        return "duplicate" if existing_core == incoming else "conflict"

    async def insert_observations(
        self,
        rows: Sequence[InstrumentSectorObservationInsert],
    ) -> int:
        """Inserta filas ya validadas; devuelve cuántas se insertaron realmente.

        Usa ``ON CONFLICT (instrument_id, as_of) DO NOTHING RETURNING id``: una
        fila que otro proceso concurrente insertó entre el plan y la escritura no
        provoca ``IntegrityError`` ni se sobrescribe; simplemente no se cuenta como
        insertada. El llamante hace el commit atómico.
        """
        if not rows:
            return 0
        now = datetime.now(UTC)
        seen: set[tuple[str, date]] = set()
        values: list[dict[str, object]] = []
        for row in rows:
            obs_date = date.fromisoformat(row.as_of[:10])
            key = (row.instrument_id, obs_date)
            if key in seen:
                continue
            seen.add(key)
            values.append(
                {
                    "id": new_id(),
                    "instrument_id": row.instrument_id,
                    "as_of": obs_date,
                    "sector": row.sector,
                    "source": row.source,
                    "source_reference": row.source_reference,
                    "source_version": row.source_version,
                    "retrieved_at": datetime.fromisoformat(row.retrieved_at),
                    "created_at": now,
                }
            )
        stmt = (
            pg_insert(InstrumentSectorObservationRow)
            .values(values)
            .on_conflict_do_nothing(
                index_elements=[
                    InstrumentSectorObservationRow.instrument_id,
                    InstrumentSectorObservationRow.as_of,
                ]
            )
            .returning(InstrumentSectorObservationRow.id)
        )
        result = await self._session.execute(stmt)
        return len(result.all())

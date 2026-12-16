"""Repositorio de observaciones sectoriales PIT — registro idempotente sin sobrescritura."""

from __future__ import annotations

from typing import Any, cast

import pytest
from sqlalchemy.dialects import postgresql

from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
    InstrumentSectorObservationInsert,
    SqlAlchemyInstrumentSectorObservationRepository,
)


def _insert(**overrides: Any) -> InstrumentSectorObservationInsert:
    values: dict[str, Any] = {
        "instrument_id": "02f4563312794f9a813d60f1a",
        "as_of": "2026-12-16",
        "sector": "consumer cyclical",
        "source": "yahoo_quote_summary",
        "source_reference": "yahoo:quoteSummary/v10/OR.MC",
        "source_version": "yahoo_quote_summary_v10",
        "retrieved_at": "2026-12-16T22:45:00+00:00",
    }
    values.update(overrides)
    return InstrumentSectorObservationInsert(**values)


class _Result:
    def __init__(
        self,
        row: tuple[Any, ...] | None,
        rows: list[tuple[Any, ...]] | None = None,
    ) -> None:
        self._row = row
        self._rows = rows if rows is not None else ([] if row is None else [row])

    def first(self) -> tuple[Any, ...] | None:
        return self._row

    def all(self) -> list[tuple[Any, ...]]:
        return list(self._rows)


class _FakeSession:
    """Simula el INSERT ... ON CONFLICT DO NOTHING y la relectura posterior.

    ``existing`` es la fila ya presente en la clave ``(instrument_id, as_of)``:
    - ``None`` ⇒ el INSERT inserta (RETURNING devuelve un id).
    - no ``None`` ⇒ el INSERT no inserta (ON CONFLICT DO NOTHING) y la relectura
      devuelve la fila existente.
    """

    def __init__(
        self,
        existing: tuple[Any, ...] | None,
        *,
        insert_returns: bool | None = None,
        inserted_rows: list[tuple[Any, ...]] | None = None,
    ) -> None:
        self.existing = existing
        self.insert_returns = (existing is None) if insert_returns is None else insert_returns
        self.inserted_rows = inserted_rows
        self.statements: list[Any] = []
        self.added: list[Any] = []
        self.flushed = 0

    async def execute(self, statement: Any) -> _Result:
        self.statements.append(statement)
        if len(self.statements) == 1:
            if self.inserted_rows is not None:
                return _Result(None, rows=self.inserted_rows)
            return _Result(("new-id",) if self.insert_returns else None)
        return _Result(self.existing)

    def add(self, row: Any) -> None:
        self.added.append(row)

    async def flush(self) -> None:
        self.flushed += 1


_PG_DIALECT: Any = cast(Any, postgresql).dialect()


def _compiled(statement: Any) -> str:
    return str(
        statement.compile(dialect=_PG_DIALECT)
    ).upper()


@pytest.mark.asyncio
async def test_record_observation_inserts_new_row() -> None:
    session = _FakeSession(existing=None)
    repo = SqlAlchemyInstrumentSectorObservationRepository(cast(Any, session))
    outcome = await repo.record_observation(_insert())
    assert outcome == "inserted"
    assert len(session.statements) == 1
    sql = _compiled(session.statements[0])
    assert "ON CONFLICT" in sql
    assert "DO NOTHING" in sql
    assert "RETURNING" in sql
    # La escritura es atómica en SQL: no hay check-then-insert ni flush manual.
    assert session.added == []
    assert session.flushed == 0


@pytest.mark.asyncio
async def test_record_observation_identical_same_day_is_duplicate() -> None:
    existing = (
        "consumer cyclical",
        "yahoo_quote_summary",
        "yahoo:quoteSummary/v10/OR.MC",
        "yahoo_quote_summary_v10",
    )
    session = _FakeSession(existing=existing)
    repo = SqlAlchemyInstrumentSectorObservationRepository(cast(Any, session))
    outcome = await repo.record_observation(_insert())
    assert outcome == "duplicate"
    assert len(session.statements) == 2
    assert "ON CONFLICT" in _compiled(session.statements[0])
    assert session.added == []
    assert session.flushed == 0


@pytest.mark.asyncio
async def test_record_observation_different_sector_same_day_is_conflict() -> None:
    existing = (
        "consumer cyclical",
        "yahoo_quote_summary",
        "yahoo:quoteSummary/v10/OR.MC",
        "yahoo_quote_summary_v10",
    )
    session = _FakeSession(existing=existing)
    repo = SqlAlchemyInstrumentSectorObservationRepository(cast(Any, session))
    outcome = await repo.record_observation(_insert(sector="technology"))
    assert outcome == "conflict"
    assert len(session.statements) == 2
    assert session.added == []
    assert session.flushed == 0


@pytest.mark.asyncio
async def test_record_observation_different_provenance_same_day_is_conflict() -> None:
    existing = (
        "consumer cyclical",
        "external_sector_history",
        "export:2025:row=17",
        "2025.1",
    )
    session = _FakeSession(existing=existing)
    repo = SqlAlchemyInstrumentSectorObservationRepository(cast(Any, session))
    outcome = await repo.record_observation(_insert())
    assert outcome == "conflict"
    assert session.added == []
    assert session.flushed == 0


@pytest.mark.asyncio
async def test_record_observation_losing_race_reports_duplicate_or_conflict() -> None:
    """Carrera: el INSERT no inserta y la relectura clasifica la fila ya confirmada."""
    same = (
        "consumer cyclical",
        "yahoo_quote_summary",
        "yahoo:quoteSummary/v10/OR.MC",
        "yahoo_quote_summary_v10",
    )
    lost_same = _FakeSession(
        existing=same,
        insert_returns=False,
    )
    repo = SqlAlchemyInstrumentSectorObservationRepository(cast(Any, lost_same))
    assert await repo.record_observation(_insert()) == "duplicate"

    lost_other = _FakeSession(
        existing=("technology", "other_source", "ref", "v1"),
        insert_returns=False,
    )
    repo_other = SqlAlchemyInstrumentSectorObservationRepository(cast(Any, lost_other))
    assert await repo_other.record_observation(_insert()) == "conflict"


@pytest.mark.asyncio
async def test_record_observation_fails_closed_if_conflicting_row_vanishes() -> None:
    session = _FakeSession(existing=None, insert_returns=False)
    repo = SqlAlchemyInstrumentSectorObservationRepository(cast(Any, session))
    with pytest.raises(RuntimeError, match="sector_observation_conflict_without_row"):
        await repo.record_observation(_insert())


@pytest.mark.asyncio
async def test_insert_observations_counts_only_rows_actually_inserted() -> None:
    """La importación cuenta solo lo insertado: ON CONFLICT DO NOTHING no duplica ni pisa."""
    session = _FakeSession(
        existing=None,
        inserted_rows=[("row-1",)],
    )
    repo = SqlAlchemyInstrumentSectorObservationRepository(cast(Any, session))
    rows = [
        _insert(),
        _insert(as_of="2026-12-15"),
    ]
    inserted = await repo.insert_observations(rows)
    assert inserted == 1
    assert len(session.statements) == 1
    sql = _compiled(session.statements[0])
    assert "ON CONFLICT" in sql
    assert "DO NOTHING" in sql
    assert "RETURNING" in sql
    assert session.added == []


@pytest.mark.asyncio
async def test_insert_observations_dedupes_repeated_keys_in_batch() -> None:
    session = _FakeSession(existing=None, inserted_rows=[("row-1",)])
    repo = SqlAlchemyInstrumentSectorObservationRepository(cast(Any, session))
    inserted = await repo.insert_observations([_insert(), _insert()])
    assert inserted == 1
    params = session.statements[0].compile(dialect=_PG_DIALECT).params
    # Una sola fila en el VALUES multi-fila (sin placeholder de segunda fila ``_m1``).
    assert params
    assert not any(key.endswith("_m1") for key in params)

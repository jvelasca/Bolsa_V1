"""PIT sectorial contra PostgreSQL real: concurrencia, rollback de captura y contadores.

Cubre los huecos que los dobles herméticos no pueden probar:

* ``(instrument_id, as_of)`` bajo dos escritores concurrentes: una sola fila, sin
  ``IntegrityError`` ni sobrescritura (``ON CONFLICT DO NOTHING`` + relectura).
* Un fallo de la observación PIT revierte el savepoint completo (catálogo +
  observación), registra ERROR y contador ``failed``, y deja la sesión utilizable.
* Si se revierte la transacción exterior desaparecen juntos fundamentales y
  observación.
* En un batch multi-instrumento con un fallo: los demás conservan sus cambios, los
  contadores no cuentan como insertado lo revertido y un reintento no duplica.

GOBIERNO DE HONESTIDAD (patrón del repo): sin PostgreSQL real/credenciales hace
``pytest.skip``; con ``SECTOR_PIT_PG_REQUIRED=1`` un skip silencioso es un FALLO
duro. NUNCA abre el bridge LIVE.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

if sys.platform == "win32":  # psycopg async no soporta ProactorEventLoop.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

_DOTENV = Path(__file__).resolve().parents[3] / ".env"
_REQUIRED_ENV = "SECTOR_PIT_PG_REQUIRED"


def _require_or_skip(exc: Exception) -> None:
    if os.environ.get(_REQUIRED_ENV) == "1":
        raise AssertionError(
            f"PostgreSQL/Alembic requerido para PIT sectorial pero no disponible: {exc}"
        ) from exc
    pytest.skip(f"PostgreSQL/Alembic (PIT sectorial) no disponible: {exc}")


@pytest_asyncio.fixture
async def sector_pit_pg_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    from dotenv import load_dotenv

    load_dotenv(_DOTENV, override=False)
    from bolsa_infrastructure.config import get_settings
    from bolsa_infrastructure.database.migrations import ensure_migrated
    from bolsa_infrastructure.database.session import create_engine, create_session_factory

    get_settings.cache_clear()
    settings = get_settings()
    try:
        await asyncio.to_thread(ensure_migrated)
        engine = create_engine(settings)
    except Exception as exc:  # noqa: BLE001 — skip/fail gate honesto por env.
        _require_or_skip(exc)
        raise
    factory = create_session_factory(engine)
    try:
        yield factory
    finally:
        await engine.dispose()


async def _seed_instrument(
    factory: async_sessionmaker[AsyncSession],
    *,
    symbol: str,
    yahoo_symbol: str | None = None,
    sector: str | None = None,
) -> str:
    from bolsa_infrastructure.database.models.tables import InstrumentRow

    now = datetime.now(UTC)
    instrument_id = f"inst-pit-{uuid.uuid4().hex[:12]}"
    async with factory() as session:
        session.add(
            InstrumentRow(
                id=instrument_id,
                symbol=symbol,
                yahoo_symbol=yahoo_symbol or f"{symbol}.MC",
                name="Sector PIT test",
                exchange="BMAD",
                country="ES",
                currency="EUR",
                type="stock",
                is_active=True,
                sector=sector,
                profile_snapshot=None,
                created_at=now,
                updated_at=now,
            )
        )
        await session.commit()
    return instrument_id


async def _drop_instruments(
    factory: async_sessionmaker[AsyncSession], ids: list[str]
) -> None:
    if not ids:
        return
    from bolsa_infrastructure.database.models.tables import InstrumentRow

    async with factory() as session:
        await session.execute(delete(InstrumentRow).where(InstrumentRow.id.in_(ids)))
        await session.commit()


async def _observation_count(
    factory: async_sessionmaker[AsyncSession], instrument_id: str
) -> int:
    async with factory() as session:
        value = (
            await session.execute(
                text(
                    "SELECT count(*) FROM instrument_sector_observations "
                    "WHERE instrument_id = :i"
                ),
                {"i": instrument_id},
            )
        ).scalar_one()
        return int(value)


async def _stored_sector(
    factory: async_sessionmaker[AsyncSession], instrument_id: str
) -> str | None:
    async with factory() as session:
        row = (
            await session.execute(
                text(
                    "SELECT sector FROM instrument_sector_observations "
                    "WHERE instrument_id = :i AND as_of = '2026-12-16'"
                ),
                {"i": instrument_id},
            )
        ).first()
        return None if row is None else str(row[0])


async def _instrument_state(
    factory: async_sessionmaker[AsyncSession], instrument_id: str
) -> tuple[str | None, dict[str, Any] | None]:
    async with factory() as session:
        row = (
            await session.execute(
                text(
                    "SELECT sector, profile_snapshot FROM instruments WHERE id = :i"
                ),
                {"i": instrument_id},
            )
        ).first()
        assert row is not None
        return row[0], row[1]


def _insert_row(instrument_id: str, **overrides: Any) -> Any:
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        InstrumentSectorObservationInsert,
    )

    values: dict[str, Any] = {
        "instrument_id": instrument_id,
        "as_of": "2026-12-16",
        "sector": "energy",
        "source": "yahoo_quote_summary",
        "source_reference": "yahoo:quoteSummary/v10/TEST.MC",
        "source_version": "yahoo_quote_summary_v10",
        "retrieved_at": "2026-12-16T22:45:00+00:00",
    }
    values.update(overrides)
    return InstrumentSectorObservationInsert(**values)


class _FakeYahooClient:
    def __init__(self, sectors: dict[str, str]) -> None:
        self._sectors = sectors

    async def fetch_quote_summary(self, yahoo_symbol: str) -> dict[str, Any]:
        return {
            "summaryProfile": {
                "longBusinessSummary": "Empresa de prueba",
                "sector": self._sectors.get(yahoo_symbol, "energy"),
            }
        }

    async def fetch_dividend_history(self, yahoo_symbol: str) -> list[dict[str, Any]]:
        return []


class _FailingSectorObservations:
    def __init__(self) -> None:
        self.calls = 0

    async def record_observation(self, row: Any) -> str:
        self.calls += 1
        raise RuntimeError("sector_observation db down")


@pytest.mark.asyncio
async def test_concurrent_record_observation_same_payload_single_row_idempotent(
    sector_pit_pg_factory: async_sessionmaker[AsyncSession],
) -> None:
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        SqlAlchemyInstrumentSectorObservationRepository,
    )

    seeded: list[str] = []
    try:
        instrument_id = await _seed_instrument(sector_pit_pg_factory, symbol="PITSAME")
        seeded.append(instrument_id)
        row = _insert_row(instrument_id)

        async def _record(candidate: Any) -> str:
            async with sector_pit_pg_factory() as session:
                repo = SqlAlchemyInstrumentSectorObservationRepository(session)
                outcome = await repo.record_observation(candidate)
                await session.commit()
                return outcome

        outcomes = await asyncio.gather(_record(row), _record(row))
        assert sorted(outcomes) == ["duplicate", "inserted"]
        assert await _observation_count(sector_pit_pg_factory, instrument_id) == 1
        assert await _stored_sector(sector_pit_pg_factory, instrument_id) == "energy"
    finally:
        await _drop_instruments(sector_pit_pg_factory, seeded)


@pytest.mark.asyncio
async def test_concurrent_record_observation_different_payload_single_row_conflict(
    sector_pit_pg_factory: async_sessionmaker[AsyncSession],
) -> None:
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        SqlAlchemyInstrumentSectorObservationRepository,
    )

    seeded: list[str] = []
    try:
        instrument_id = await _seed_instrument(sector_pit_pg_factory, symbol="PITDIFF")
        seeded.append(instrument_id)
        energy = _insert_row(
            instrument_id, sector="energy", source_reference="ref:energy"
        )
        technology = _insert_row(
            instrument_id, sector="technology", source_reference="ref:technology"
        )

        async def _record(label: str, candidate: Any) -> tuple[str, str]:
            async with sector_pit_pg_factory() as session:
                repo = SqlAlchemyInstrumentSectorObservationRepository(session)
                outcome = await repo.record_observation(candidate)
                await session.commit()
                return label, outcome

        results = dict(
            await asyncio.gather(
                _record("energy", energy),
                _record("technology", technology),
            )
        )
        assert sorted(results.values()) == ["conflict", "inserted"]
        assert await _observation_count(sector_pit_pg_factory, instrument_id) == 1
        winner = "energy" if results["energy"] == "inserted" else "technology"
        assert await _stored_sector(sector_pit_pg_factory, instrument_id) == winner
    finally:
        await _drop_instruments(sector_pit_pg_factory, seeded)


@pytest.mark.asyncio
async def test_concurrent_insert_observations_same_batch_inserts_once_and_conflict_does_not_overwrite(
    sector_pit_pg_factory: async_sessionmaker[AsyncSession],
) -> None:
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        SqlAlchemyInstrumentSectorObservationRepository,
    )

    seeded: list[str] = []
    try:
        instrument_id = await _seed_instrument(sector_pit_pg_factory, symbol="PITIMP")
        seeded.append(instrument_id)

        async def _insert(candidate: Any) -> int:
            async with sector_pit_pg_factory() as session:
                repo = SqlAlchemyInstrumentSectorObservationRepository(session)
                inserted = await repo.insert_observations([candidate])
                await session.commit()
                return inserted

        same = await asyncio.gather(
            _insert(_insert_row(instrument_id)),
            _insert(_insert_row(instrument_id)),
        )
        assert sum(same) == 1
        assert await _observation_count(sector_pit_pg_factory, instrument_id) == 1

        # Otra clave (otro día) con payload distinto: el segundo importador no inserta
        # ni pisa lo que ya existe.
        next_day = _insert_row(
            instrument_id,
            as_of="2026-12-17",
            sector="energy",
            source_reference="ref:first",
            retrieved_at="2026-12-17T10:00:00+00:00",
        )
        colliding = _insert_row(
            instrument_id,
            as_of="2026-12-17",
            sector="technology",
            source_reference="ref:second",
            retrieved_at="2026-12-17T10:00:00+00:00",
        )
        result = await asyncio.gather(_insert(next_day), _insert(colliding))
        assert sum(result) == 1
        async with sector_pit_pg_factory() as session:
            rows = (
                await session.execute(
                    text(
                        "SELECT sector, source_reference FROM instrument_sector_observations "
                        "WHERE instrument_id = :i AND as_of = '2026-12-17'"
                    ),
                    {"i": instrument_id},
                )
            ).all()
        assert len(rows) == 1
        assert rows[0][0] in {"energy", "technology"}
    finally:
        await _drop_instruments(sector_pit_pg_factory, seeded)


@pytest.mark.asyncio
async def test_capture_failure_rolls_back_savepoint_logs_error_and_counts_failed(
    sector_pit_pg_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    from bolsa_application import refresh_instrument_fundamentals as refresh_module
    from bolsa_application.refresh_instrument_fundamentals import (
        RefreshInstrumentFundamentals,
    )
    from bolsa_infrastructure.database.repositories.instrument_repository import (
        SqlAlchemyInstrumentRepository,
    )

    seeded: list[str] = []
    try:
        instrument_id = await _seed_instrument(
            sector_pit_pg_factory, symbol="PITFAIL", yahoo_symbol="FAIL.MC"
        )
        seeded.append(instrument_id)
        client = _FakeYahooClient({"FAIL.MC": "consumer cyclical"})
        monkeypatch.setattr(refresh_module, "get_yahoo_finance_client", lambda: client)
        caplog.set_level(logging.ERROR)
        failing = _FailingSectorObservations()

        async with sector_pit_pg_factory() as session:
            repo = SqlAlchemyInstrumentRepository(session)
            refresher = RefreshInstrumentFundamentals(
                repo,
                sector_observations=failing,  # type: ignore[arg-type]
            )
            with pytest.raises(RuntimeError, match="sector_observation db down"):
                await refresher.execute(instrument_id)
            assert failing.calls == 1
            assert refresher.sector_observation_counts == {
                "inserted": 0,
                "duplicate": 0,
                "conflict": 0,
                "failed": 1,
            }
            assert any(
                "sector_observation_capture_failed" in record.getMessage()
                for record in caplog.records
            )
            # El savepoint revirtió los fundamentals pendientes: la sesión queda
            # utilizable y el commit posterior no persiste cambios huérfanos.
            assert await repo.get_fundamentals(instrument_id) is None
            await session.commit()

        assert await _observation_count(sector_pit_pg_factory, instrument_id) == 0
        sector, snapshot = await _instrument_state(
            sector_pit_pg_factory, instrument_id
        )
        assert sector is None
        assert snapshot is None
    finally:
        await _drop_instruments(sector_pit_pg_factory, seeded)


@pytest.mark.asyncio
async def test_outer_rollback_reverts_catalog_and_observation_together(
    sector_pit_pg_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application import refresh_instrument_fundamentals as refresh_module
    from bolsa_application.refresh_instrument_fundamentals import (
        RefreshInstrumentFundamentals,
    )
    from bolsa_infrastructure.database.repositories.instrument_repository import (
        SqlAlchemyInstrumentRepository,
    )

    seeded: list[str] = []
    try:
        instrument_id = await _seed_instrument(
            sector_pit_pg_factory, symbol="PITOUTER", yahoo_symbol="OUTER.MC"
        )
        seeded.append(instrument_id)
        client = _FakeYahooClient({"OUTER.MC": "energy"})
        monkeypatch.setattr(refresh_module, "get_yahoo_finance_client", lambda: client)

        async with sector_pit_pg_factory() as session:
            repo = SqlAlchemyInstrumentRepository(session)
            refresher = RefreshInstrumentFundamentals(repo)
            result = await refresher.execute(instrument_id)
            assert result is not None
            assert refresher.sector_observation_counts["inserted"] == 1
            # La transacción exterior aún no ha hecho commit: otro observador no ve
            # ni la observación ni el catálogo actualizados.
            async with sector_pit_pg_factory() as observer:
                count = (
                    await observer.execute(
                        text(
                            "SELECT count(*) FROM instrument_sector_observations "
                            "WHERE instrument_id = :i"
                        ),
                        {"i": instrument_id},
                    )
                ).scalar_one()
            assert int(count) == 0
            await session.rollback()

        assert await _observation_count(sector_pit_pg_factory, instrument_id) == 0
        sector, snapshot = await _instrument_state(
            sector_pit_pg_factory, instrument_id
        )
        assert sector is None
        assert snapshot is None
    finally:
        await _drop_instruments(sector_pit_pg_factory, seeded)


@pytest.mark.asyncio
async def test_batch_partial_failure_and_retry_do_not_duplicate_or_count_reverted(
    sector_pit_pg_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    from bolsa_application import refresh_instrument_fundamentals as refresh_module
    from bolsa_application.refresh_instrument_fundamentals import (
        RefreshFundamentalsBatch,
    )
    from bolsa_infrastructure.database.repositories.instrument_repository import (
        SqlAlchemyInstrumentRepository,
    )
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        SqlAlchemyInstrumentSectorObservationRepository,
    )

    seeded: list[str] = []
    try:
        good_id = await _seed_instrument(
            sector_pit_pg_factory, symbol="PITGOOD", yahoo_symbol="GOOD.MC"
        )
        bad_id = await _seed_instrument(
            sector_pit_pg_factory, symbol="PITBAD", yahoo_symbol="BAD.MC"
        )
        seeded.extend([good_id, bad_id])
        client = _FakeYahooClient({"GOOD.MC": "energy", "BAD.MC": "technology"})
        monkeypatch.setattr(refresh_module, "get_yahoo_finance_client", lambda: client)

        failing_ids: set[str] = {bad_id}
        original_record = (
            SqlAlchemyInstrumentSectorObservationRepository.record_observation
        )

        async def flaky_record(self: Any, row: Any) -> str:
            if row.instrument_id in failing_ids:
                raise RuntimeError("sector_observation db down")
            return await original_record(self, row)

        monkeypatch.setattr(
            SqlAlchemyInstrumentSectorObservationRepository,
            "record_observation",
            flaky_record,
        )
        caplog.set_level(logging.ERROR)

        async with sector_pit_pg_factory() as session:
            repo = SqlAlchemyInstrumentRepository(session)
            batch = RefreshFundamentalsBatch(repo, concurrency=2)
            first = await batch.execute([good_id, bad_id], max_age_days=30)
            assert first.refreshed_count == 1
            assert first.skipped_count == 0
            assert first.failed_count == 1
            assert first.sector_observations == {
                "inserted": 1,
                "duplicate": 0,
                "conflict": 0,
                "failed": 1,
            }
            assert any(
                "fundamentals_refresh_failed" in record.getMessage()
                and bad_id in record.getMessage()
                for record in caplog.records
            )
            await session.commit()

        # El instrumento correcto conserva catálogo + observación; el fallido no.
        good_sector, good_snapshot = await _instrument_state(
            sector_pit_pg_factory, good_id
        )
        assert good_sector == "energy"
        assert good_snapshot is not None
        assert await _observation_count(sector_pit_pg_factory, good_id) == 1
        bad_sector, bad_snapshot = await _instrument_state(
            sector_pit_pg_factory, bad_id
        )
        assert bad_sector is None
        assert bad_snapshot is None
        assert await _observation_count(sector_pit_pg_factory, bad_id) == 0

        # Reintento con la causa presente: el fallo sigue reportado y no duplica.
        caplog.clear()
        async with sector_pit_pg_factory() as session:
            repo = SqlAlchemyInstrumentRepository(session)
            batch = RefreshFundamentalsBatch(repo, concurrency=2)
            second = await batch.execute([good_id, bad_id], max_age_days=30)
            assert second.refreshed_count == 0
            assert second.skipped_count == 1
            assert second.failed_count == 1
            assert second.sector_observations == {
                "inserted": 0,
                "duplicate": 0,
                "conflict": 0,
                "failed": 1,
            }
            assert any(
                "fundamentals_refresh_failed" in record.getMessage()
                and bad_id in record.getMessage()
                for record in caplog.records
            )
            await session.commit()

        assert await _observation_count(sector_pit_pg_factory, good_id) == 1
        assert await _observation_count(sector_pit_pg_factory, bad_id) == 0

        # Causa resuelta: el reintento inserta una sola vez y no duplica lo previo.
        failing_ids.clear()
        async with sector_pit_pg_factory() as session:
            repo = SqlAlchemyInstrumentRepository(session)
            batch = RefreshFundamentalsBatch(repo, concurrency=2)
            third = await batch.execute([good_id, bad_id], max_age_days=30)
            assert third.refreshed_count == 1
            assert third.skipped_count == 1
            assert third.failed_count == 0
            assert third.sector_observations == {
                "inserted": 1,
                "duplicate": 0,
                "conflict": 0,
                "failed": 0,
            }
            await session.commit()

        assert await _observation_count(sector_pit_pg_factory, good_id) == 1
        assert await _observation_count(sector_pit_pg_factory, bad_id) == 1
        bad_sector, bad_snapshot = await _instrument_state(
            sector_pit_pg_factory, bad_id
        )
        assert bad_sector == "technology"
        assert bad_snapshot is not None

        # Un último pase no reinserta nada (idempotencia del reintento).
        async with sector_pit_pg_factory() as session:
            repo = SqlAlchemyInstrumentRepository(session)
            batch = RefreshFundamentalsBatch(repo, concurrency=2)
            fourth = await batch.execute([good_id, bad_id], max_age_days=30)
            assert fourth.refreshed_count == 0
            assert fourth.skipped_count == 2
            assert fourth.failed_count == 0
            await session.commit()
        assert await _observation_count(sector_pit_pg_factory, good_id) == 1
        assert await _observation_count(sector_pit_pg_factory, bad_id) == 1
    finally:
        await _drop_instruments(sector_pit_pg_factory, seeded)

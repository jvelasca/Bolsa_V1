"""AUTO 2.0 · P4 — durabilidad REAL del estado V2 sobre PostgreSQL (gated).

Certifica sobre la base de datos real (migración 040) los dos estados que un crash NO
puede perder:

1. **Plan operativo de la posición** (``sim_auto_positions.position_state``): tras el
   reinicio el nuevo worker REHIDRATA el mismo ``PositionState`` (mismo ``tradePlanId``
   y mismo stop), en vez de reconstruir una geometría aproximada.
2. **Señales consumidas** (``sim_consumed_signals``): la señal ya tomada sobre la barra
   corriente sigue vetada tras el reinicio ⇒ no se re-abre la MISMA oportunidad.

GOBIERNO DE HONESTIDAD (patrón del repo): sin PostgreSQL real/credenciales hace
``pytest.skip``; con ``AUTO_V2_DURABLE_PG_REQUIRED=1`` un skip silencioso es un FALLO
duro. NUNCA abre el bridge LIVE (venue simulated).
"""

from __future__ import annotations

import asyncio
import os
import sys
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

if sys.platform == "win32":  # psycopg async no soporta ProactorEventLoop.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

_DOTENV = Path(__file__).resolve().parents[3] / ".env"
_REQUIRED_ENV = "AUTO_V2_DURABLE_PG_REQUIRED"


def _require_or_skip(exc: Exception) -> None:
    if os.environ.get(_REQUIRED_ENV) == "1":
        raise AssertionError(
            f"PostgreSQL requerido para V2 durable pero no disponible: {exc}"
        ) from exc
    pytest.skip(f"PostgreSQL/Alembic (V2 durable) no disponible: {exc}")


@pytest_asyncio.fixture
async def v2_pg_factory() -> async_sessionmaker[AsyncSession]:
    from dotenv import load_dotenv

    load_dotenv(_DOTENV, override=False)
    from bolsa_infrastructure.config import get_settings
    from bolsa_infrastructure.database.migrations import ensure_migrated
    from bolsa_infrastructure.database.session import create_engine, create_session_factory

    get_settings.cache_clear()
    settings = get_settings()
    try:
        await asyncio.to_thread(ensure_migrated)  # auto a head (040 incluida).
        engine = create_engine(settings)
    except Exception as exc:  # noqa: BLE001 — skip/fail gate honesto por env.
        _require_or_skip(exc)
        raise
    factory = create_session_factory(engine)
    try:
        yield factory
    finally:
        await engine.dispose()


async def _seed_account(session: AsyncSession) -> str:
    from bolsa_infrastructure.database.repositories.account_repository import (
        SqlAlchemyAccountRepository,
    )

    scope = await SqlAlchemyAccountRepository(session).create_simulated_account(
        name=f"AUTO-V2D-{uuid.uuid4().hex[:8]}",
        initial_deposit=100_000.0,
    )
    await session.commit()
    return scope.account.id


# ── V2.42 · identidad determinista que LLENA (fin del sorteo de la cola SIM) ─────
#
# El worker deriva el ruido del venue de ``sha256(seed, instrument_id, side, ...)``. El
# ``seed`` fue ``self._minute * 100_003 + sum(ord(symbol)) % 9999`` y es, desde
# ``V2.88.16`` (``W3``), ``fill_seed(bar_tick(moment, timeframe), symbol)``: el ancla es la
# BARRA, no el minuto. Con un id ALEATORIO (``inst-v2d-<10hex>``), medido sobre 5 000 ids
# de esa familia en el minuto de la entrada con el ancla ANTIGUA, el **12,74 %** de las
# ejecuciones se queda sin llenado
# (``noise_reject``/``noise_timeout``/``noise_unavailable``/``noise_unknown``
# o el residual que topa a mitad) y el spine determinista NO vuelve a proponer la
# entrada en ese proceso ⇒ ``_open`` vacío: rojo espurio, sin defecto de producto.
# Es la misma clase de sorteo que el 12,4 % que documentó V2.40.3 para la familia
# ``inst-a9restart-``. ``V2.88.16`` (``W3``) mueve el ancla: el ``seed`` ya NO depende del
# minuto del turno, sino de la BARRA (``fill_seed(bar_tick(moment, timeframe), symbol)``),
# que es constante dentro de ella. La barrida exige por tanto el llenado en la barra REAL
# del run (y en la siguiente: un run puede cruzar la medianoche UTC) y no en una ventana de
# minutos.
# = ``_FILL_CHUNKS`` del worker (solo importa para elegir un id cuya orden llene).
_FILL_CHUNKS = 4


def _bar_ticks() -> tuple[int, ...]:
    """Barras que un run de reloj REAL puede atravesar: la de ahora y la siguiente.

    Mismo ancla temporal que el motor (``fill_seed``/``bar_tick`` sobre la barra D1): el
    id elegido llena en las dos, así que un cruce de medianoche UTC no produce un rojo
    espurio.
    """
    from bolsa_application.closed_bars import bar_tick

    now = datetime.now(UTC)
    return (bar_tick(now, "1d"), bar_tick(now + timedelta(days=1), "1d"))


def _filling_instrument_id(prefix: str, *, side: str = "buy") -> str:
    """Id determinista cuya orden ``side`` LLENA en la barra del run.

    Barrida pura (sin BD, sin proceso) con el MISMO ancla temporal que el motor: mismo id
    en cada ejecución del mismo día. Si ningún candidato llenara, falla con diagnóstico
    propio en vez de dejar el rojo espurio al azar.
    """
    from bolsa_application.simulated_broker import fill_seed, simulated_fill_schedule

    ticks = _bar_ticks()
    for n in range(64):
        candidate = f"{prefix}{n:010d}"
        fills = [
            simulated_fill_schedule(
                instrument_id=candidate,
                side=side,
                quantity=Decimal("100"),
                venue_order_id=f"probe-{candidate}-{tick}",
                seed=fill_seed(tick, candidate),
                fill_chunks=_FILL_CHUNKS,
                base_mid=100.0,
            ).fills
            for tick in ticks
        ]
        if all(fills):
            return candidate
    raise AssertionError(
        f"ningún id determinista de {prefix} llena en las barras {ticks} con la cola SIM "
        f"({side}); revisar draw_queue_noise"
    )


async def _seed_instrument(session: AsyncSession, instrument_id: str) -> None:
    from datetime import UTC, datetime

    from bolsa_infrastructure.database.models.tables import InstrumentRow
    from tests.support.fa_pit import healthy_statement_pack

    # Con identidad determinista (fin del sorteo) el segundo run reusa la MISMA PK; el
    # alta es idempotente y no se borra (posiciones y reservas de runs anteriores la
    # referencian). El ``fetchedAt`` fresco de aquel run sigue dentro de la ventana de
    # frescura del motor.
    if await session.get(InstrumentRow, instrument_id) is not None:
        return

    now = datetime.now(UTC)
    session.add(
        InstrumentRow(
            id=instrument_id,
            symbol=f"V2{uuid.uuid4().hex[:6].upper()}",
            yahoo_symbol=f"V2{uuid.uuid4().hex[:8]}",
            isin=None,
            name="AUTO-V2-Durable",
            exchange="BMAD",
            country="ES",
            currency="EUR",
            type="stock",
            is_active=True,
            # V2.40.1 — gates fail-closed REALES: el instrumento se siembra con sector y
            # fundamentals FRESCOS (ADV + fetchedAt de ahora) porque sin dato el motor
            # veta por ``sector_unknown``/``liquidity_unknown``. Sembrarlos es lo que
            # certifica el camino real de producción, no un atajo del test.
            sector="Technology",
            profile_snapshot={
                "fundamentals": {"advUsd": 50_000_000.0, "fetchedAt": now.isoformat()},
                "statementPack": healthy_statement_pack(),
            },
            created_at=now,
            updated_at=now,
        )
    )
    await session.commit()


async def _seed_edge_report(
    session: AsyncSession, *, account_id: str, strategy_ref: str, edge_score: float = 0.9
) -> str:
    """EdgeReport vigente para la versión: la fuente REAL de ``edge`` del tick.

    V2.40.1 eliminó el ``default_edge``; sin este informe persistido el componente de
    edge vale 0 y el motor veta por ``edge_below_threshold``.
    """
    from datetime import UTC, datetime

    from bolsa_infrastructure.database.models.tables import EdgeReportRow

    report_id = f"edge-v2d-{uuid.uuid4().hex[:10]}"
    session.add(
        EdgeReportRow(
            id=report_id,
            version="v2.40.1-test",
            strategy_or_signal_ref=strategy_ref,
            instrument_universe_ref=None,
            account_id=account_id,
            credibility=Decimal("0.80"),
            edge_score=Decimal(str(edge_score)),
            band="positive",
            suite={},
            notes=[],
            payload=None,
            created_at=datetime.now(UTC),
        )
    )
    await session.commit()
    return report_id


class _BuyOnce:
    """Spine determinista: BUY mientras no haya posición abierta, si no HOLD."""

    def __init__(self, symbol: str, lot: float = 100.0) -> None:
        self._symbol = symbol
        self._lot = lot

    def __call__(self, symbol: str):
        from bolsa_application.decision_contract import DecisionPackage

        if symbol != self._symbol:
            return DecisionPackage(action="HOLD", instrument_id=symbol, quantity=0)
        return DecisionPackage(action="BUY", instrument_id=self._symbol, quantity=self._lot)


class _PresetBuyOnce:
    """Spine determinista con FUENTE versionada (``source`` H1) para la identidad.

    Devuelve BUY declarando ``active-strategy:<v>::<preset>`` (o su forma histórica sin
    sufijo), de modo que el worker REAL selle ``strategyPresetKey`` desde el camino de
    producción, no desde un ciclo sembrado a mano.
    """

    def __init__(self, symbol: str, source: str, lot: float = 100.0) -> None:
        self._symbol = symbol
        self._source = source
        self._lot = lot

    def __call__(self, symbol: str):
        from bolsa_application.decision_contract import DecisionPackage

        if symbol != self._symbol:
            return DecisionPackage(action="HOLD", instrument_id=symbol, quantity=0)
        return DecisionPackage(
            action="BUY",
            instrument_id=self._symbol,
            quantity=self._lot,
            source=self._source,
        )


async def _durable_rows(
    factory: async_sessionmaker[AsyncSession], account_id: str, engine_id: str
) -> tuple[str | None, int]:
    """``(position_state del símbolo, nº de señales consumidas)`` leídos de PG."""
    from bolsa_infrastructure.database.models.tables import (
        SimAutoPositionRow,
        SimConsumedSignalRow,
    )

    async with factory() as session:
        position_state = (
            await session.execute(
                select(SimAutoPositionRow.position_state).where(
                    SimAutoPositionRow.account_id == account_id,
                    SimAutoPositionRow.engine_id == engine_id,
                )
            )
        ).scalar_one_or_none()
        consumed = (
            await session.execute(
                select(func.count())
                .select_from(SimConsumedSignalRow)
                .where(
                    SimConsumedSignalRow.account_id == account_id,
                    SimConsumedSignalRow.engine_id == engine_id,
                )
            )
        ).scalar()
    return position_state, int(consumed or 0)


async def _expire_engine_lease(
    factory: async_sessionmaker[AsyncSession], engine_id: str
) -> None:
    """Simula que el dueño anterior MURIÓ: su lease queda huérfano hasta vencer (P7).

    Un crash no suelta el lease (nadie ejecuta ``close()``), así que el sustituto espera
    al TTL: aquí se mueve el reloj de la FILA (``lease_expires_at`` al pasado), que es la
    columna que decide el CAS de ``acquire_lease`` — no el reloj del proceso. Sin esto el
    runtime nuevo omitiría el tick durante los 180 s del TTL y el test mediría el TTL, no
    la rehidratación.
    """
    from bolsa_infrastructure.database.models.tables import AutoEngineRunRow

    async with factory() as session:
        await session.execute(
            update(AutoEngineRunRow)
            .where(AutoEngineRunRow.engine_id == engine_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await session.commit()



@pytest.mark.asyncio
async def test_v2_durable_plan_and_consumed_signal_survive_real_restart(
    v2_pg_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reinicio REAL (nueva sesión/proceso sobre la misma BD) con V2 activo.

    Tras el crash, el worker nuevo debe (1) rehidratar el plan que el anterior seguía
    —no inventar geometría— y (2) seguir considerando consumida la señal de la barra
    (el BUY del spine no puede reabrir la MISMA oportunidad).
    """
    from bolsa_api.background.auto_simulation_worker import (
        AutoSimRuntime,
        AutoSimulationWorker,
    )

    # Identidad determinista que llena en toda la ventana: con un id aleatorio la
    # entrada se pierde por el sorteo de la cola SIM en ~12,7 % de las ejecuciones.
    instrument_id = _filling_instrument_id("inst-v2d-", side="buy")
    engine_id = f"auto-v2d-{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("AUTO_ENGINE_SIMULATED_VENUE", "simulated")
    monkeypatch.setenv("AUTO_ENGINE_SIMULATED_WATCH", instrument_id)
    monkeypatch.setenv("AUTO_SIMULATION_WORKER_ENABLED", "1")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2", "1")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2_REGIME", "BULL_TREND")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2_EQUITY", "100000")

    account_id: str | None = None
    edge_report_id: str | None = None
    try:
        async with v2_pg_factory() as session:
            account_id = await _seed_account(session)
            await _seed_instrument(session, instrument_id)
            edge_report_id = await _seed_edge_report(
                session, account_id=account_id, strategy_ref="unversioned"
            )

        worker1 = AutoSimulationWorker(
            decider=_BuyOnce(instrument_id, lot=100.0),
            engine_id=engine_id,
            account_id=account_id,
        )
        runtime1 = AutoSimRuntime(
            v2_pg_factory, worker=worker1, engine_id=engine_id, account_id=account_id
        )
        for _ in range(8):
            await runtime1.run_tick()
            if worker1._open.get(instrument_id, Decimal("0")) > 0:
                break
        assert worker1._open.get(instrument_id, Decimal("0")) > 0, "abre en el camino real"
        plan1 = worker1._v2_positions.get(instrument_id)
        assert plan1 is not None, "la apertura V2 crea el PositionState"
        consumed1 = set(worker1._v2_consumed_signals)
        assert len(consumed1) == 1, "el fill consume la señal de la barra"

        # ── Durable en PG: el plan y la marca existen FUERA del proceso ──────────
        stored_state, stored_consumed = await _durable_rows(v2_pg_factory, account_id, engine_id)
        assert stored_state, "el plan operativo quedó persistido en sim_auto_positions"
        assert stored_state.get("tradePlanId") == plan1.trade_plan_id
        assert stored_consumed == 1, "la señal consumida quedó persistida"

        # ── Crash + restart: proceso nuevo (worker nuevo) sobre la MISMA BD ──────
        # El muerto NO soltó el lease (nadie ejecuta ``close()`` en un crash): se deja
        # vencer como en producción y el sustituto toma el motor con generación nueva.
        await _expire_engine_lease(v2_pg_factory, engine_id)
        worker2 = AutoSimulationWorker(
            decider=_BuyOnce(instrument_id, lot=100.0),
            engine_id=engine_id,
            account_id=account_id,
        )
        runtime2 = AutoSimRuntime(
            v2_pg_factory, worker=worker2, engine_id=engine_id, account_id=account_id
        )
        report2 = await runtime2.run_tick()
        assert worker2._open.get(instrument_id, Decimal("0")) > 0, "readopta la posición"
        assert report2 is not None and report2.opened == 0, "no re-abre (señal consumida)"

        plan2 = worker2._v2_positions.get(instrument_id)
        assert plan2 is not None, "la posición sigue gestionada por AUTO 2.0"
        assert plan2.trade_plan_id == plan1.trade_plan_id, (
            "el plan durable se REHIDRATA (no se reconstruye por ATR)"
        )
        assert plan2.current_stop == plan1.current_stop
        assert worker2._v2_consumed_signals == consumed1, (
            "el dedupe de la barra sobrevive al reinicio (no re-emite la señal)"
        )
    finally:
        if account_id is not None:
            from bolsa_infrastructure.database.models.tables import (
                EdgeReportRow,
                SimAutoPositionRow,
                SimConsumedSignalRow,
            )

            async with v2_pg_factory() as session:
                from sqlalchemy import delete

                await session.execute(
                    delete(SimAutoPositionRow).where(SimAutoPositionRow.account_id == account_id)
                )
                await session.execute(
                    delete(SimConsumedSignalRow).where(
                        SimConsumedSignalRow.account_id == account_id
                    )
                )
                if edge_report_id is not None:
                    await session.execute(
                        delete(EdgeReportRow).where(EdgeReportRow.id == edge_report_id)
                    )
                await session.commit()


@pytest.mark.asyncio
async def test_v2_durable_crash_left_captured_blocks_new_entry_after_restart(
    v2_pg_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Crash con un fill ``CAPTURED`` sin materializar ⇒ tras reiniciar, NO se abre.

    El dinero en vuelo del proceso muerto vive en ``execution_events`` (no en la RAM del
    worker nuevo). Al reiniciar, AUTO debe ver ese capital como RESERVADO y vetar la
    entrada nueva (``open_orders_unmeasurable``: ``sim_fill_finance_context`` no lleva
    riesgo, así que el libro no es medible del todo) en vez de gastar dos veces la caja.
    """
    from bolsa_api.background.auto_simulation_worker import (
        AutoSimRuntime,
        AutoSimulationWorker,
    )
    from bolsa_application.execution_event import (
        ExecutionEvent,
        PostgresExecutionEventStore,
    )
    from bolsa_application.sim_durable_store import (
        PostgresSimFillFinanceContextStore,
        SimFillFinanceContext,
    )

    instrument_id = f"inst-v2d-{uuid.uuid4().hex[:10]}"
    engine_id = f"auto-v2d-{uuid.uuid4().hex[:10]}"
    execution_id = f"ex-v2d-{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("AUTO_ENGINE_SIMULATED_VENUE", "simulated")
    monkeypatch.setenv("AUTO_ENGINE_SIMULATED_WATCH", instrument_id)
    monkeypatch.setenv("AUTO_SIMULATION_WORKER_ENABLED", "1")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2", "1")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2_REGIME", "BULL_TREND")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2_EQUITY", "100000")

    account_id: str | None = None
    edge_report_id: str | None = None
    try:
        async with v2_pg_factory() as session:
            account_id = await _seed_account(session)
            await _seed_instrument(session, instrument_id)
            edge_report_id = await _seed_edge_report(
                session, account_id=account_id, strategy_ref="unversioned"
            )
            # La huella del proceso muerto: traza CAPTURED + contexto financiero del fill.
            await PostgresExecutionEventStore(session).capture(
                ExecutionEvent(
                    execution_id=execution_id,
                    order_id=f"lo-{execution_id}",
                    venue="simulated",
                    venue_order_id=f"vo-{execution_id}",
                    fill_seq=1,
                    qty=Decimal("850"),
                    account_id=account_id,
                )
            )
            await PostgresSimFillFinanceContextStore(session).save(
                SimFillFinanceContext(
                    execution_id=execution_id,
                    instrument_id=instrument_id,
                    side="buy",
                    quantity=Decimal("850"),
                    price=Decimal("100"),
                    account_id=account_id,
                )
            )

        # Proceso NUEVO (RAM vacía) sobre la misma BD, con el spine diciendo BUY.
        worker = AutoSimulationWorker(
            decider=_BuyOnce(instrument_id, lot=100.0),
            engine_id=engine_id,
            account_id=account_id,
        )
        runtime = AutoSimRuntime(
            v2_pg_factory, worker=worker, engine_id=engine_id, account_id=account_id
        )
        for _ in range(4):
            await runtime.run_tick()

        assert worker._open.get(instrument_id, Decimal("0")) == 0, (
            "el capital en vuelo del proceso muerto impide abrir de nuevo"
        )
        assert worker._v2_open_orders, "el pendiente durable debe verse en el libro"
        assert worker._v2_open_orders[0].reserved_cash == 85_000.0
        assert worker._v2_order_book_measurement == "UNKNOWN"
        reasons = [
            code
            for entry in worker._v2_journal
            if entry.payload is not None
            for code in entry.payload["reasonCodes"]
        ]
        assert "open_orders_unmeasurable" in reasons, (
            "el journal debe declarar POR QUÉ no se abrió (no un veto silencioso)"
        )
    finally:
        if account_id is not None:
            from sqlalchemy import delete

            from bolsa_infrastructure.database.models.tables import (
                EdgeReportRow,
                ExecutionEventRow,
                SimAutoPositionRow,
                SimConsumedSignalRow,
                SimFillFinanceContextRow,
            )

            async with v2_pg_factory() as session:
                await session.execute(
                    delete(SimAutoPositionRow).where(SimAutoPositionRow.account_id == account_id)
                )
                await session.execute(
                    delete(SimConsumedSignalRow).where(
                        SimConsumedSignalRow.account_id == account_id
                    )
                )
                await session.execute(
                    delete(ExecutionEventRow).where(ExecutionEventRow.execution_id == execution_id)
                )
                await session.execute(
                    delete(SimFillFinanceContextRow).where(
                        SimFillFinanceContextRow.execution_id == execution_id
                    )
                )
                if edge_report_id is not None:
                    await session.execute(
                        delete(EdgeReportRow).where(EdgeReportRow.id == edge_report_id)
                    )
                await session.commit()


@pytest.mark.asyncio
async def test_auto_cycle_regime_trace_is_durable_and_readable_from_another_session(
    v2_pg_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AUTO-10 — la traza del ciclo (``cycleId`` + ``marketRegime``) sobrevive al turno.

    El escritor y el lector se cablean en ``run_tick`` sobre la sesión del tick; lo que aquí se
    certifica es lo que separa "escrito" de "durable": la fila se lee desde una sesión NUEVA
    (la del tick ya está cerrada) por el ``decision_id`` DERIVADO del ciclo, y el lector la
    confirma por ``payload['cycleId']`` antes de devolverla como régimen de ese ciclo. Además,
    el régimen leído es el del turno que DECIDIÓ (``BULL_TREND``), no uno posterior.
    """
    from bolsa_api.background.auto_simulation_worker import (
        AutoSimRuntime,
        AutoSimulationWorker,
        build_cycle_regime_reader,
    )
    from bolsa_application.auto_cycle_journal import AUTO_CYCLE_REGIME_EVENT

    instrument_id = _filling_instrument_id("inst-v2r-", side="buy")
    engine_id = f"auto-v2r-{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("AUTO_ENGINE_SIMULATED_VENUE", "simulated")
    monkeypatch.setenv("AUTO_ENGINE_SIMULATED_WATCH", instrument_id)
    monkeypatch.setenv("AUTO_SIMULATION_WORKER_ENABLED", "1")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2", "1")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2_REGIME", "BULL_TREND")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2_EQUITY", "100000")

    account_id: str | None = None
    edge_report_id: str | None = None
    try:
        async with v2_pg_factory() as session:
            account_id = await _seed_account(session)
            await _seed_instrument(session, instrument_id)
            edge_report_id = await _seed_edge_report(
                session, account_id=account_id, strategy_ref="unversioned"
            )

        worker = AutoSimulationWorker(
            decider=_BuyOnce(instrument_id, lot=100.0),
            engine_id=engine_id,
            account_id=account_id,
        )
        runtime = AutoSimRuntime(
            v2_pg_factory, worker=worker, engine_id=engine_id, account_id=account_id
        )
        for _ in range(8):
            await runtime.run_tick()
            if worker._open.get(instrument_id, Decimal("0")) > 0:
                break
        assert worker._open.get(instrument_id, Decimal("0")) > 0, "abre en el camino real"

        # ── La traza es DURABLE: se lee desde una sesión NUEVA ────────────────────
        from bolsa_infrastructure.database.models.tables import DecisionJournalEntryRow

        async with v2_pg_factory() as session:
            rows = (
                await session.execute(
                    select(
                        DecisionJournalEntryRow.decision_id,
                        DecisionJournalEntryRow.payload,
                    )
                    .where(DecisionJournalEntryRow.account_id == account_id)
                    .where(DecisionJournalEntryRow.event_type == AUTO_CYCLE_REGIME_EVENT)
                )
            ).all()
            assert rows, "el ciclo abierto dejó su traza en el journal durable"
            cycle_ids: list[str] = []
            for row in rows:
                cycle_id = str(row.payload["cycleId"])
                cycle_ids.append(cycle_id)
                # El contrato de identidad, sobre datos REALES: ``cyc-<x>`` ⇒ ``dec-<x>``.
                assert row.decision_id == f"dec-{cycle_id[4:]}"

            reading = await build_cycle_regime_reader(session)(cycle_ids)

        assert reading.confirmed == len(set(cycle_ids)), "el lector confirma cada ciclo pedido"
        assert set(reading.regime_by_cycle.values()) == {"BULL_TREND"}, (
            "el régimen publicado es el del turno que DECIDIÓ, no uno posterior"
        )
        assert reading.gaps == 0, "sin huecos: lo que se escribió se lee"
    finally:
        if account_id is not None:
            from sqlalchemy import delete

            from bolsa_infrastructure.database.models.tables import (
                DecisionJournalEntryRow,
                EdgeReportRow,
                SimAutoPositionRow,
                SimConsumedSignalRow,
            )

            async with v2_pg_factory() as session:
                await session.execute(
                    delete(DecisionJournalEntryRow).where(
                        DecisionJournalEntryRow.account_id == account_id
                    )
                )
                await session.execute(
                    delete(SimAutoPositionRow).where(SimAutoPositionRow.account_id == account_id)
                )
                await session.execute(
                    delete(SimConsumedSignalRow).where(
                        SimConsumedSignalRow.account_id == account_id
                    )
                )
                if edge_report_id is not None:
                    await session.execute(
                        delete(EdgeReportRow).where(EdgeReportRow.id == edge_report_id)
                    )
                await session.commit()


@pytest.mark.asyncio
async def test_auto_entry_decision_strategy_preset_key_is_durable_in_pg(
    v2_pg_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """H1 — el ``strategyPresetKey`` sellado por el worker REAL sobrevive en PostgreSQL.

    El worker corre el camino de producción (``AutoSimRuntime.run_tick`` → ``auto_turn``)
    con el sumidero M2 encendido (``AUTO_OPERATIONAL_AUDIT=1``) y la identidad viaja en la
    FUENTE del ``DecisionPackage`` (``active-strategy:<v>::<preset>``). La prueba lee el
    ``auto_entry_decision`` desde una sesión NUEVA: certifica DURABILIDAD (JSONB en
    ``decision_journal_entries``), no la RAM del proceso. Control negativo: sin sufijo
    ``::<preset>`` la clave se OMITE (la ausencia no se rellena con un valor ficticio).
    """
    from bolsa_api.background.auto_simulation_worker import (
        AutoSimRuntime,
        AutoSimulationWorker,
    )
    from bolsa_application.auto_operational_monitor import AUTO_ENTRY_DECISION_EVENT
    from bolsa_infrastructure.database.models.tables import (
        DecisionJournalEntryRow,
        EdgeReportRow,
        SimAutoPositionRow,
        SimConsumedSignalRow,
    )

    monkeypatch.setenv("AUTO_ENGINE_SIMULATED_VENUE", "simulated")
    monkeypatch.setenv("AUTO_SIMULATION_WORKER_ENABLED", "1")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2", "1")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2_REGIME", "BULL_TREND")
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2_EQUITY", "100000")
    monkeypatch.setenv("AUTO_OPERATIONAL_AUDIT", "1")

    accounts: list[str] = []

    async def _run(source: str, strategy_ref: str, prefix: str) -> tuple[str, str]:
        instrument_id = _filling_instrument_id(prefix, side="buy")
        engine_id = f"auto-v2p-{uuid.uuid4().hex[:10]}"
        monkeypatch.setenv("AUTO_ENGINE_SIMULATED_WATCH", instrument_id)
        async with v2_pg_factory() as session:
            account_id = await _seed_account(session)
            await _seed_instrument(session, instrument_id)
            await _seed_edge_report(session, account_id=account_id, strategy_ref=strategy_ref)
        accounts.append(account_id)

        worker = AutoSimulationWorker(
            decider=_PresetBuyOnce(instrument_id, source),
            engine_id=engine_id,
            account_id=account_id,
        )
        runtime = AutoSimRuntime(
            v2_pg_factory, worker=worker, engine_id=engine_id, account_id=account_id
        )
        for _ in range(8):
            await runtime.run_tick()
            if worker._open.get(instrument_id, Decimal("0")) > 0:
                break
        assert worker._open.get(instrument_id, Decimal("0")) > 0, "abre en el camino real"
        return account_id, engine_id

    async def _durable_approved(account_id: str) -> dict[str, object]:
        async with v2_pg_factory() as session:  # sesión NUEVA: lee lo DURABLE, no la RAM.
            payloads = (
                (
                    await session.execute(
                        select(DecisionJournalEntryRow.payload)
                        .where(DecisionJournalEntryRow.account_id == account_id)
                        .where(DecisionJournalEntryRow.event_type == AUTO_ENTRY_DECISION_EVENT)
                    )
                )
                .scalars()
                .all()
            )
        approved = [p for p in payloads if isinstance(p, dict) and p.get("approved")]
        assert approved, "el turno real dejó una decisión aprobada en el journal durable"
        return approved[0]

    try:
        # Positivo: la identidad EXACTA viaja al payload durable, versión recortada.
        positive = await _run(
            "active-strategy:ver-abc::sma_crossover", "ver-abc", "inst-v2p-"
        )
        positive_account, positive_engine = positive
        payload = await _durable_approved(positive_account)
        assert payload["strategyPresetKey"] == "sma_crossover"
        assert payload["strategyVersion"] == "ver-abc"

        # §6/H1 — el MONITOR reconstruye la MISMA identidad EXACTA desde PostgreSQL
        # (read-only, sin la RAM del worker): el paso ``SIGNAL`` del ciclo producido por el
        # WORKER debe exponer el ``presetKey`` declarado por el sello. Cierra el eslabón
        # «identidad sellada → identidad presentada» sobre el camino V2 real.
        from bolsa_application.auto_operational_monitor import read_operational_monitor

        async with v2_pg_factory() as session:
            dto = await read_operational_monitor(
                session, positive_account, engine_id=positive_engine
            )
        signal_presets = {
            fact.get("value")
            for cycle in (dto.get("cycles") or [])
            for step in (cycle.get("steps") or [])
            if step.get("id") == "SIGNAL"
            for fact in (step.get("facts") or [])
            if fact.get("key") == "strategyPresetKey"
        }
        assert signal_presets == {"sma_crossover"}, (
            "el paso SIGNAL del monitor debe exponer el ``presetKey`` EXACTO del sello "
            f"(real={signal_presets!r})"
        )

        # Negativo: fuente histórica sin ``::<preset>`` ⇒ la clave NO se fabrica.
        negative = await _run("active-strategy:ver-xyz", "ver-xyz", "inst-v2pn-")
        negative_account, _negative_engine = negative
        payload_neg = await _durable_approved(negative_account)
        assert "strategyPresetKey" not in payload_neg
        assert payload_neg["strategyVersion"] == "ver-xyz"
    finally:
        from sqlalchemy import delete

        async with v2_pg_factory() as session:
            for account_id in accounts:
                await session.execute(
                    delete(DecisionJournalEntryRow).where(
                        DecisionJournalEntryRow.account_id == account_id
                    )
                )
                await session.execute(
                    delete(SimAutoPositionRow).where(SimAutoPositionRow.account_id == account_id)
                )
                await session.execute(
                    delete(SimConsumedSignalRow).where(
                        SimConsumedSignalRow.account_id == account_id
                    )
                )
                await session.execute(
                    delete(EdgeReportRow).where(EdgeReportRow.account_id == account_id)
                )
            await session.commit()

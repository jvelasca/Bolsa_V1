"""AUTO-5 / V2.45 — Golden Day 2.0: el DÍA REAL en el PROCESO scheduler + PostgreSQL real.

Es la capa del TAG del gate de dos capas (la capa hermética por commit vive en
``apps/api-python/tests/test_auto_v2_golden_day_evidence.py``). A diferencia de aquélla
—que inyecta reloj, precio y decider—, aquí NO hay ``run_tick()`` manual ni decider
scripteado: el día lo conduce el **proceso real**
``python -m bolsa_api.workers.scheduler_worker`` con el Decision Spine determinista,
sobre PostgreSQL real, y lo que se certifica es lo que el proceso dejó DURABLE.

FASE 1 — apertura real (≥3 señales, `fills > orders`):

* El proceso abre una posición V2 por cada instrumento del watch (3 instrumentos, 3
  sectores distintos), con el camino REAL de fuentes: sector + ADV/fundamentos del
  catálogo, ``statementPack`` PIT as-of y ``EdgeReport`` persistido (sin dato el motor
  veta; aquí hay dato). El gate ``fa_pit_missing`` sigue fail-closed.
* ``fills > orders``: la cola SIM parte la orden en tranchas (``fill_chunks``), así que
  el espejo durable ``sim_fill_finance_context`` tiene MÁS filas que ``venue_order_id``
  distintos — la prueba de que el día no finge un fill de una sola pieza.
* Todos los ``execution_events`` en ``APPLIED`` y cada fill con su transacción.

FASE 2 — cierre real (libro plano) por ``time_exit`` + rehidratación durable:

* El precio del camino SIM real es PLANO (``flat_price_script``) y el horizonte de la
  plantilla de política es de 21–90 días, así que un día V2 NO cierra por T1/trailing
  dentro del presupuesto de un test de certificación. El cierre por GEOMETRÍA
  (T1/trailing/régimen) se certifica en la capa hermética, donde el precio y el reloj
  se inyectan (``test_auto_v2_golden_day_evidence.py``).
* Aquí se dispara el cierre por la vía que SÍ es durable y real: se detiene el proceso,
  se lleva el **techo de mantenimiento** (``holdingDeadlineAt`` del JSONB de
  ``sim_auto_positions``) al pasado —el techo se congela al nacer y sobrevive al
  reinicio, E1— y se reinicia el MISMO engine. El worker nuevo REHIDRATA el plan y
  vende por ``time_exit``; el libro canónico queda plano, todo ``APPLIED`` y cada fill
  con su transacción.

Gobierno de honestidad (patrón del repo): sin PostgreSQL real/credenciales hace
``pytest.skip``; con ``AUTO_GOLDEN_DAY_V2_PG_REQUIRED=1`` un skip silencioso es un
FALLO duro. NUNCA abre el bridge LIVE.

Límite declarado de MÉTODO: el barrido de residuos del conftest
(``purge_all_residuals``; borra toda cuenta ajena y todo instrumento ``inst-%`` al
terminar la SESIÓN de pytest) impide correr esta suite en PARALELO con otra sesión
de pytest contra la misma base: dos sesiones vivas a la vez se borran los datos
entre sí y el motor queda reintentando liquidaciones contra filas que ya no están.
El gate del tag corre el fichero en un paso DEDICADO, que es la forma soportada.
"""

from __future__ import annotations

import asyncio
import os
import subprocess  # noqa: S404 — proceso real del scheduler (objeto del test).
import sys
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from _process_isolation import (
    PROCESS_HEARTBEAT_DIR_ENV,
    assert_process_heartbeat_isolated,
    ensure_process_heartbeat_isolated,
    isolated_process_heartbeat_dir,
    pin_process_heartbeat,
)
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

if sys.platform == "win32":  # psycopg async no soporta ProactorEventLoop.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DOTENV = _REPO_ROOT / ".env"
_REQUIRED_ENV = "AUTO_GOLDEN_DAY_V2_PG_REQUIRED"
#: Base temporal ÚNICA por sesión de pytest para los latidos de proceso de los subprocesos.
#: Nunca dentro del repo: ``logs/agent/`` no está trackeado y el ``autoWorkerEnabled`` del
#: latido de un subproceso de test no debe confundirse con el estado del launcher.
_PROCESS_HEARTBEAT_TEST_BASE = (
    Path(tempfile.gettempdir()) / f"bolsa-process-heartbeat-test-{uuid.uuid4().hex[:8]}"
)
_PROCESS_HEARTBEAT_TEST_DIR = isolated_process_heartbeat_dir(
    _PROCESS_HEARTBEAT_TEST_BASE
)

# Presupuesto de espera para que el subproceso produzca sus ticks. El arranque paga el
# import de la app + bootstrap de BD antes del primer tick, así que se da holgura — pero
# SIN disparar la duración del job: un test de certificación debe fallar de forma
# informativa, no quedarse minutos esperando. Complementariamente se falla al instante
# si el proceso muere (``proc.poll()`` en los bucles).
_STARTUP_GRACE_S = 150.0
# Sondeos consecutivos (0,5 s cada uno) con el día cerrado Y plano antes de certificar.
# Evita certificar una pausa entre tranchas de la misma orden (ver el bucle del día).
_CLOSED_DAY_POLLS = 4
# Presupuesto para el sondeo de progreso de la fase de apertura.
_OPEN_POLLS = 240
# Presupuesto para el cierre tras el reinicio (rehidratación + venta por ``time_exit``).
_CLOSE_POLLS = 240

# ── V2.45/AUTO-5 — identidad DETERMINISTA del día (sin sorteo de la cola SIM) ──────
#
# El venue SIM deriva TODO su ruido de ``sha256(seed, instrument_id, side, ...)``, con el
# ``seed`` anclado a la BARRA desde ``V2.88.16`` (``W3``):
# ``fill_seed(bar_tick(moment, timeframe), symbol)``. Con un id ALEATORIO un porcentaje de
# ejecuciones se queda sin entrada (orden rechazada por la cola noisy o parcial que no
# consume la cantidad) ⇒ rojo espurio, sin defecto de producto. Los ids se eligen con una
# barrida pura y determinista que exige, en la barra REAL del run (y en la siguiente, por si
# el run cruza la medianoche UTC): (a) que la orden BUY llene en ≥2 tranchas (para poder
# afirmar ``fills > orders``) y (b) que la orden SELL llene COMPLETA (el cierre por
# ``time_exit`` ocurre en el 2º proceso recién arrancado).
_SYMBOLS = ("GDPA", "GDPB", "GDPC")
_SECTORS = ("Technology", "Healthcare", "Energy")
_INSTRUMENT_PREFIXES = ("inst-gd2-0-", "inst-gd2-1-", "inst-gd2-2-")
_FILL_CHUNKS = 4
_MIN_BUY_CHUNKS = 2


def _bar_ticks() -> tuple[int, ...]:
    """Barras que un run de reloj REAL puede atravesar: la de ahora y la siguiente.

    Mismo ancla temporal que el motor (``fill_seed``/``bar_tick`` sobre la barra D1): el
    id elegido llena en las dos, así que un cruce de medianoche UTC no produce un rojo
    espurio.
    """
    from bolsa_application.closed_bars import bar_tick

    now = datetime.now(UTC)
    return (bar_tick(now, "1d"), bar_tick(now + timedelta(days=1), "1d"))


def _require_or_skip(exc: Exception) -> None:
    if os.environ.get(_REQUIRED_ENV) == "1":
        raise AssertionError(
            f"PostgreSQL requerido para el Golden Day 2.0 (proceso real) pero no disponible: {exc}"
        ) from exc
    pytest.skip(f"PostgreSQL/Alembic (Golden Day 2.0) no disponible: {exc}")


def _proc_failure(msg: str, log_path: Path) -> str:
    """Mensaje de fallo con la cola del log del proceso scheduler (diagnóstico)."""
    tail = ""
    try:
        if log_path.exists():
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-3000:]
    except OSError:
        pass
    return f"{msg}\n--- scheduler log tail ---\n{tail}"


def _filling_instrument_id(prefix: str) -> str:
    """Id determinista que llena en BUY (≥2 tranchas) y en SELL COMPLETO en la barra.

    Barrida pura (sin BD, sin proceso) con el MISMO ancla temporal que el motor: mismo id
    en cada ejecución del mismo día. Si ningún candidato cumpliera, el test falla con
    diagnóstico propio en vez de dejar el rojo espurio al azar (mismo patrón que
    ``test_a9_scheduler_process_pg_zero_human``).

    El llenado COMPLETO de la SELL es una propiedad del sorteo (``sim_rand(seed, side,
    instrument_id, "partialcut", i)``) y NO de la cantidad: por eso garantizarlo aquí
    asegura que el ``time_exit`` del día cierra la posición entera (libro plano) sea
    cual sea la cantidad viva.
    """
    from bolsa_application.simulated_broker import fill_seed, simulated_fill_schedule

    def _probe(side: str, tick: int, candidate: str) -> Any:
        return simulated_fill_schedule(
            instrument_id=candidate,
            side=side,
            quantity=Decimal("100"),
            venue_order_id=f"probe-{side}-{candidate}-{tick}",
            seed=fill_seed(tick, candidate),
            fill_chunks=_FILL_CHUNKS,
            base_mid=100.0,
        )

    ticks = _bar_ticks()
    for n in range(512):
        candidate = f"{prefix}{n:010d}"
        buy_ok = all(len(_probe("buy", tick, candidate).fills) >= _MIN_BUY_CHUNKS for tick in ticks)
        sell_ok = all(_probe("sell", tick, candidate).status == "filled" for tick in ticks)
        if buy_ok and sell_ok:
            return candidate
    raise AssertionError(
        f"ningún id determinista de {prefix} llena en BUY (≥{_MIN_BUY_CHUNKS} tranchas) y "
        f"en SELL COMPLETO en la barra {ticks} del Golden Day; revisar ``draw_queue_noise``"
    )


@pytest_asyncio.fixture
async def golden_pg_factory() -> async_sessionmaker[AsyncSession]:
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


async def _seed_account(factory: async_sessionmaker[AsyncSession]) -> str:
    from bolsa_infrastructure.database.repositories.account_repository import (
        SqlAlchemyAccountRepository,
    )

    async with factory() as session:
        account_id = (
            await SqlAlchemyAccountRepository(session).create_simulated_account(
                name=f"AUTO-GD2-{uuid.uuid4().hex[:8]}",
                initial_deposit=100_000.0,
            )
        ).account.id
        await session.commit()
    return account_id


async def _seed_instrument(
    factory: async_sessionmaker[AsyncSession],
    *,
    instrument_id: str,
    symbol: str,
    sector: str,
) -> None:
    """Siembra el instrumento (idempotente) con sector y fundamentales FRESCOS.

    V2.40.1 — gates fail-closed REALES: sin sector el motor veta por ``sector_unknown``
    y sin ADV/frescura por ``liquidity_unknown``. Sembrarlos es lo que certifica el
    camino real de producción.

    El ``statementPack`` PIT es el mismo contrato que A9: sin pack as-of el BUY se
    veta por ``fa_pit_missing``. Sembrarlo no relaja el gate; un pack ausente o
    legacy sigue vetando.

    El id es DETERMINISTA (día reproducible) y la barrida que lo elige es PURA (sin BD):
    no depende de que el instrumento exista. El barrido de residuos del conftest
    (``purge_all_residuals``, ``inst-%``) lo borra al terminar la sesión de pytest —
    también a las cuentas—, así que cada corrida vuelve a sembrarlo; por eso la
    idempotencia aquí es un no-op en la práctica y no un contrato de persistencia.
    """
    from bolsa_infrastructure.database.models.tables import InstrumentRow

    from tests.support.fa_pit import healthy_statement_pack

    now = datetime.now(UTC)
    pack = healthy_statement_pack()
    pack["sector"] = sector
    snapshot = {
        "fundamentals": {"advUsd": 50_000_000.0, "fetchedAt": now.isoformat()},
        "statementPack": pack,
    }
    async with factory() as session:
        existing = await session.get(InstrumentRow, instrument_id)
        if existing is not None:
            current = dict(existing.profile_snapshot or {})
            if not isinstance(current.get("statementPack"), dict):
                current.update(snapshot)
                existing.profile_snapshot = current
                existing.sector = existing.sector or sector
                existing.updated_at = now
                await session.commit()
            return
        session.add(
            InstrumentRow(
                id=instrument_id,
                symbol=symbol,
                yahoo_symbol=symbol,
                isin=None,
                name="AUTO-GD2",
                exchange="BMAD",
                country="ES",
                currency="EUR",
                type="stock",
                is_active=True,
                sector=sector,
                profile_snapshot=snapshot,
                created_at=now,
                updated_at=now,
            )
        )
        await session.commit()


async def _seed_edge_report(
    factory: async_sessionmaker[AsyncSession], *, account_id: str, strategy_ref: str
) -> str:
    """``EdgeReport`` vigente de la versión: la fuente REAL de ``edge`` del tick.

    V2.40.1 eliminó el ``default_edge``; sin este informe persistido el componente de
    edge vale 0 y el motor veta por ``edge_below_threshold`` (el spine no declara
    versión ⇒ el ref es ``unversioned``).
    """
    from bolsa_infrastructure.database.models.tables import EdgeReportRow

    report_id = f"edge-gd2-{uuid.uuid4().hex[:10]}"
    async with factory() as session:
        session.add(
            EdgeReportRow(
                id=report_id,
                version="v2.45-test",
                strategy_or_signal_ref=strategy_ref,
                instrument_universe_ref=None,
                account_id=account_id,
                credibility=Decimal("0.80"),
                edge_score=Decimal("0.9"),
                band="positive",
                suite={},
                notes=[],
                payload=None,
                created_at=datetime.now(UTC),
            )
        )
        await session.commit()
    return report_id


# ── Lecturas SCOPED al día (nunca globales: un día solo es válido si ESTE proceso lo
#    produjo). ─────────────────────────────────────────────────────────────────────
async def _count_scoped_ticks(factory: async_sessionmaker[AsyncSession], engine_id: str) -> int:
    from bolsa_infrastructure.database.models.tables import AutoEngineTickRow

    async with factory() as session:
        return int(
            (
                await session.execute(
                    select(func.count())
                    .select_from(AutoEngineTickRow)
                    .where(AutoEngineTickRow.engine_id == engine_id)
                )
            ).scalar()
            or 0
        )


async def _count_buy_orders(factory: async_sessionmaker[AsyncSession], account_id: str) -> int:
    """ÓRDENES BUY distintas (``count(distinct venue_order_id)``).

    ``execution_events`` no tiene columna ``side``: el lado va embebido en
    ``venue_order_id`` (``sim-{engine}-{acct}-{side}-...``), así que se filtra por ese
    patrón. Se cuentan ÓRDENES, no tranchas: varias filas de la MISMA orden son las
    tranchas de su fill (V2.40.3).
    """
    from bolsa_infrastructure.database.models.tables import ExecutionEventRow

    async with factory() as session:
        return int(
            (
                await session.execute(
                    select(func.count(func.distinct(ExecutionEventRow.venue_order_id))).where(
                        ExecutionEventRow.account_id == account_id,
                        ExecutionEventRow.venue_order_id.like("%-buy-%"),
                    )
                )
            ).scalar()
            or 0
        )


async def _count_distinct_orders(factory: async_sessionmaker[AsyncSession], account_id: str) -> int:
    from bolsa_infrastructure.database.models.tables import ExecutionEventRow

    async with factory() as session:
        return int(
            (
                await session.execute(
                    select(func.count(func.distinct(ExecutionEventRow.venue_order_id))).where(
                        ExecutionEventRow.account_id == account_id
                    )
                )
            ).scalar()
            or 0
        )


async def _count_fill_contexts(factory: async_sessionmaker[AsyncSession], account_id: str) -> int:
    from bolsa_infrastructure.database.models.tables import SimFillFinanceContextRow

    async with factory() as session:
        return int(
            (
                await session.execute(
                    select(func.count())
                    .select_from(SimFillFinanceContextRow)
                    .where(SimFillFinanceContextRow.account_id == account_id)
                )
            ).scalar()
            or 0
        )


async def _count_positions(factory: async_sessionmaker[AsyncSession], account_id: str) -> int:
    from bolsa_infrastructure.database.models.tables import SimAutoPositionRow

    async with factory() as session:
        return int(
            (
                await session.execute(
                    select(func.count())
                    .select_from(SimAutoPositionRow)
                    .where(SimAutoPositionRow.account_id == account_id)
                )
            ).scalar()
            or 0
        )


# ── Hechos durables del overlay M2 (``AUTO_OPERATIONAL_AUDIT``) ─────────────────────
#
# Con el flag ON el motor sella en ``decision_journal_entries`` la orden de entrada, la
# liquidación y las transiciones de protección, cada una con su ``dedupe_key``
# determinista. Aquí se leen y se comprueba que NINGÚN hecho queda sin identidad: un
# ``dedupe_key`` nulo volvería a hacer el alta duplicable (el agujero de ``v2.88.27``).
async def _durable_fact_health(
    factory: async_sessionmaker[AsyncSession], account_id: str
) -> dict[str, Any]:
    """Conteo por tipo de hecho durable y cuántos quedan SIN ``dedupe_key``.

    Devuelve además ``duplicates``: las ``dedupe_key`` no nulas que aparecen MÁS DE UNA VEZ.
    Bajo el contrato exactly-once (``ON CONFLICT`` de la 048 + identidad determinista) esa
    lista debe ser SIEMPRE vacía: una clave repetida es un hecho duplicado.
    """
    from bolsa_application.auto_operational_monitor import (
        AUTO_CYCLE_SETTLEMENT_EVENT,
        AUTO_ENTRY_ORDER_EVENT,
        AUTO_PROTECTION_EVENT,
    )
    from bolsa_infrastructure.database.models.tables import DecisionJournalEntryRow

    events = (AUTO_ENTRY_ORDER_EVENT, AUTO_CYCLE_SETTLEMENT_EVENT, AUTO_PROTECTION_EVENT)
    async with factory() as session:
        rows = (
            await session.execute(
                select(
                    DecisionJournalEntryRow.event_type, DecisionJournalEntryRow.dedupe_key
                ).where(
                    DecisionJournalEntryRow.account_id == account_id,
                    DecisionJournalEntryRow.event_type.in_(events),
                )
            )
        ).all()
    counts = {event: 0 for event in events}
    null_keys = 0
    occurrences: dict[str, int] = {}
    for event_type, dedupe_key in rows:
        key = str(event_type)
        if key in counts:
            counts[key] += 1
        if not dedupe_key:
            null_keys += 1
            continue
        text_key = str(dedupe_key)
        occurrences[text_key] = occurrences.get(text_key, 0) + 1
    return {
        "counts": counts,
        "nullKey": null_keys,
        "total": len(rows),
        "duplicates": sorted(key for key, n in occurrences.items() if n > 1),
    }


async def _read_monitor_cycles(
    factory: async_sessionmaker[AsyncSession],
    *,
    account_id: str,
    engine_id: str,
    cycle_id: str | None = None,
) -> list[dict[str, Any]]:
    """Ciclos que el monitor reconstruye del material DURABLE (read-only, sin RAM).

    Con ``cycle_id`` (drill-down) el read-model queda acotado a ESE ciclo: es la misma
    consulta que usa la superficie de detalle, y permite probar que una asociación
    INCORRECTA (un id ajeno al día) no hereda los hechos de otro ciclo.
    """
    from bolsa_application.auto_operational_monitor import read_operational_monitor

    async with factory() as session:
        dto = await read_operational_monitor(
            session, account_id, engine_id=engine_id, grace_seconds=61.0, cycle_id=cycle_id
        )
    return list(dto.get("cycles") or [])


async def _fill_price_sources(
    factory: async_sessionmaker[AsyncSession], account_id: str
) -> list[tuple[Decimal, str, Decimal | None]]:
    """``(price, price_source, reference_mid)`` de cada fill durable de la cuenta."""
    from bolsa_infrastructure.database.models.tables import SimFillFinanceContextRow

    async with factory() as session:
        rows = (
            await session.execute(
                select(
                    SimFillFinanceContextRow.price,
                    SimFillFinanceContextRow.price_source,
                    SimFillFinanceContextRow.reference_mid,
                ).where(SimFillFinanceContextRow.account_id == account_id)
            )
        ).all()
    return [
        (
            Decimal(str(price)),
            str(source or ""),
            None if reference is None else Decimal(str(reference)),
        )
        for price, source, reference in rows
    ]


def _monitor_steps(cycle: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(step.get("id")): step for step in (cycle.get("steps") or [])}


#: §6 — las NUEVE etapas canónicas del ciclo AUTO (``auto_operational_monitor``). El
#: certificado §6 exige que un ciclo PRODUCIDO POR EL WORKER (no sembrado) las encienda
#: TODAS desde hechos durables; un ``unknown``/``absent`` aquí es un hueco real del motor.
_CANONICAL_STEPS = (
    "SIGNAL",
    "TOP_N",
    "RISK",
    "RESERVATION",
    "ORDER",
    "FILL",
    "PROTECTION",
    "SETTLEMENT",
    "CYCLE_CLOSED",
)


async def _count_watch_bars(
    factory: async_sessionmaker[AsyncSession], instrument_ids: list[str]
) -> int:
    """Barras OHLCV durables de los instrumentos del watch (diagnóstico del precio real)."""
    from bolsa_infrastructure.database.models.tables import OhlcvBarRow

    async with factory() as session:
        return int(
            (
                await session.execute(
                    select(func.count())
                    .select_from(OhlcvBarRow)
                    .where(OhlcvBarRow.instrument_id.in_(instrument_ids))
                )
            ).scalar()
            or 0
        )


async def _seed_watch_bars(
    factory: async_sessionmaker[AsyncSession],
    *,
    instrument_ids: list[str],
    bars: list[tuple[str, float, float]],
) -> None:
    """Siembra barras D1 por símbolo para el camino de PRECIO REAL (``W4``).

    ``bars`` es una lista ``(día ISO, open, close)``. En la ventana ``<= B`` el proveedor
    toma el ``close`` de la última barra CERRADA (decisión, ``B-1``) y el ``open`` de la
    barra CORRIENTE (ejecución, ``B``). Se siembran precios distintos de ``100.0`` para que
    un fallback silencioso al ``flat_price_script`` quede cazado por la aserción de precio.
    """
    from bolsa_infrastructure.database.models.tables import OhlcvBarRow
    from bolsa_infrastructure.ids import new_id

    async with factory() as session:
        for instrument_id in instrument_ids:
            for day, open_, close in bars:
                open_d = Decimal(str(open_))
                close_d = Decimal(str(close))
                session.add(
                    OhlcvBarRow(
                        id=new_id(),
                        instrument_id=instrument_id,
                        timeframe="1d",
                        timestamp=datetime.fromisoformat(f"{day}T00:00:00+00:00"),
                        open=open_d,
                        high=max(open_d, close_d) + Decimal("1"),
                        low=min(open_d, close_d) - Decimal("1"),
                        close=close_d,
                        volume=1000,
                        adj_close=close_d,
                        source="yahoo",
                        created_at=datetime.now(UTC),
                    )
                )
        await session.commit()


async def _day_progress(
    factory: async_sessionmaker[AsyncSession], account_id: str
) -> tuple[set[str], int, Decimal]:
    """(lados ya liquidados, trazas que NO están ``APPLIED``, posición canónica viva).

    La posición se lee de la tabla canónica ``positions`` (la que escribe
    ``ExecuteTrade``), no de ``position_states``, que el AUTO SIM nunca escribe.
    """
    from bolsa_infrastructure.database.models.tables import (
        ExecutionEventRow,
        InvestmentPortfolioRow,
        PositionRow,
        SimFillFinanceContextRow,
    )

    async with factory() as session:
        sides = {
            str(s or "").strip().lower()
            for s in (
                await session.execute(
                    select(SimFillFinanceContextRow.side).where(
                        SimFillFinanceContextRow.account_id == account_id
                    )
                )
            ).scalars()
        }
        pending = int(
            (
                await session.execute(
                    select(func.count())
                    .select_from(ExecutionEventRow)
                    .where(
                        ExecutionEventRow.account_id == account_id,
                        ExecutionEventRow.status != "APPLIED",
                    )
                )
            ).scalar()
            or 0
        )
        legacy_ids = [
            legacy
            for legacy in (
                await session.execute(
                    select(InvestmentPortfolioRow.legacy_portfolio_id).where(
                        InvestmentPortfolioRow.account_id == account_id
                    )
                )
            ).scalars()
            if legacy
        ]
        remaining = sum(
            (
                Decimal(str(quantity))
                for quantity in (
                    await session.execute(
                        select(PositionRow.quantity).where(PositionRow.portfolio_id.in_(legacy_ids))
                    )
                ).scalars()
            ),
            Decimal("0"),
        )
    return sides, pending, remaining


async def _expire_holding_deadlines(
    factory: async_sessionmaker[AsyncSession], account_id: str
) -> int:
    """Lleva el techo de mantenimiento de CADA plan durable al PASADO (seam E1).

    El techo se congela al nacer y sobrevive al reinicio (``holdingDeadlineAt`` en el
    JSONB ``position_state``): llevarlo al pasado y reiniciar el MISMO engine es la
    forma REAL —sin tocar producción— de disparar el ``TIME_STOP``/``time_exit`` que en
    un día natural ocurriría al vencer el horizonte (21–90 días).
    """
    from bolsa_infrastructure.database.models.tables import SimAutoPositionRow

    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    updated = 0
    async with factory() as session:
        rows = (
            (
                await session.execute(
                    select(SimAutoPositionRow).where(SimAutoPositionRow.account_id == account_id)
                )
            )
            .scalars()
            .all()
        )
        for row in rows:
            state = dict(row.position_state or {})
            if not state:
                continue
            state["holdingDeadlineAt"] = past
            row.position_state = state  # reasignación: el ORM detecta el cambio en JSON.
            updated += 1
        await session.commit()
    return updated


async def _assert_materialized_and_flat(
    factory: async_sessionmaker[AsyncSession],
    *,
    account_id: str,
) -> None:
    """Cierre REAL del día: ningún fill sin materializar y libro canónico plano.

    Cada fila del espejo durable ``sim_fill_finance_context`` tiene su transacción en el
    ledger (``transactions.idempotency_key``). Un fill que el motor dio por bueno sin
    mover dinero rompe aquí.
    """
    from bolsa_application.auto_daily_journal import (
        LedgerCashMovement,
        reconstruct_accounting_from_state,
    )
    from bolsa_application.simulated_settlement import simulated_idempotency_key
    from bolsa_domain.lifecycle import assert_equity_invariant
    from bolsa_infrastructure.database.models.tables import (
        ExecutionEventRow,
        InvestmentPortfolioRow,
        PositionRow,
        SimFillFinanceContextRow,
        TransactionRow,
    )
    from bolsa_infrastructure.database.repositories.ledger_repository import (
        SqlAlchemyLedgerRepository,
    )

    async with factory() as session:
        entries = await SqlAlchemyLedgerRepository(session).list_for_account(account_id, limit=None)
        legacy_ids = [
            legacy
            for legacy in (
                await session.execute(
                    select(InvestmentPortfolioRow.legacy_portfolio_id).where(
                        InvestmentPortfolioRow.account_id == account_id
                    )
                )
            ).scalars()
            if legacy
        ]
        contexts = (
            (
                await session.execute(
                    select(SimFillFinanceContextRow)
                    .where(SimFillFinanceContextRow.account_id == account_id)
                    .order_by(
                        SimFillFinanceContextRow.created_at,
                        SimFillFinanceContextRow.execution_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        events = (
            (
                await session.execute(
                    select(ExecutionEventRow).where(ExecutionEventRow.account_id == account_id)
                )
            )
            .scalars()
            .all()
        )
        transactions = (
            (
                await session.execute(
                    select(TransactionRow).where(TransactionRow.portfolio_id.in_(legacy_ids))
                )
            )
            .scalars()
            .all()
        )
        position_rows = (
            (
                await session.execute(
                    select(PositionRow).where(PositionRow.portfolio_id.in_(legacy_ids))
                )
            )
            .scalars()
            .all()
        )

        # (1) Ningún fill sin materializar.
        stuck = sorted({str(e.status) for e in events} - {"APPLIED"})
        assert not stuck, (
            f"día Golden con ExecutionEvents fuera de APPLIED: {stuck} "
            "(fills dados por buenos por el motor sin materializar dinero)"
        )
        materialized = {t.idempotency_key for t in transactions if t.idempotency_key}
        unmaterialized = sorted(
            c.execution_id
            for c in contexts
            if (c.idempotency_key or simulated_idempotency_key(c.execution_id)) not in materialized
        )
        assert not unmaterialized, (
            f"fills con contexto durable pero SIN transacción en el ledger: {unmaterialized}"
        )

        # (2) Libro plano: la posición canónica REAL (``positions``) vuelve a cero.
        remaining = sum((Decimal(str(p.quantity)) for p in position_rows), Decimal("0"))
        assert remaining == 0, (
            f"el día Golden debe dejar el libro plano: quedan {remaining} "
            f"({len(position_rows)} filas en positions)"
        )

        # (3) Invariante de equity (dominio) sobre el ledger real.
        movements = [
            LedgerCashMovement(
                category=(entry.type or "").strip().lower(),
                amount=Decimal(str(entry.amount)),
            )
            for entry in entries
        ]
        from tests.applied_fill_equity import realized_notional_from_applied_fills

        closed_pnl = await realized_notional_from_applied_fills(session, account_id)
        accounting = reconstruct_accounting_from_state(
            movements=movements,
            remaining=remaining,
            avg_cost=Decimal("0"),
            last_price=Decimal("0"),
            closed_pnl=closed_pnl,
        )
        assert_equity_invariant(accounting)


def _env_for(
    account_id: str,
    engine_id: str,
    *,
    instrument_ids: list[str],
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "AUTO_SIMULATION_WORKER_ENABLED": "1",
            "AUTO_ENGINE_SIM_SPINE_AUTO": "1",
            # V2 (AUTO 2.0) ON: el día lo conduce el pipeline V2, no el camino legacy.
            "AUTO_ENGINE_SIM_V2": "1",
            "AUTO_ENGINE_SIM_V2_REGIME": "BULL_TREND",
            "AUTO_ENGINE_SIM_V2_EQUITY": "100000",
            "AUTO_ENGINE_SIM_V2_TOP_N": "3",
            "AUTO_ENGINE_SIM_ACCOUNT_ID": account_id,
            "AUTO_ENGINE_SIM_ENGINE_ID": engine_id,
            "AUTO_ENGINE_SIMULATED_VENUE": "simulated",
            "AUTO_ENGINE_SIMULATED_WATCH": ",".join(instrument_ids),
            "AUTO_ENGINE_SIM_INTERVAL_SECONDS": "1.0",
            "AUTO_ENGINE_SIM_LOT_QTY": "100",
            # Régimen de precio DECLARADO en la base: el Golden Day A1 inyecta el
            # ``flat_price_script`` (100.0) y el A2 lo sobreescribe a ``1`` en ``extra``.
            # Sin este pin, el flag del proceso padre (la ventana PAPER exporta
            # ``AUTO_ENGINE_SIM_REAL_PRICE=1``) secuestra la corrida: el hijo compone
            # ``OhlcvPriceSource``, los instrumentos sembrados no tienen barra en A1 y el
            # día entero cae en ``precio AUSENTE`` ⇒ 0 posiciones (medido el 2026-10-23).
            "AUTO_ENGINE_SIM_REAL_PRICE": "0",
            # v2.88.29 — overlay M2 ON: el día sella los HECHOS durables (orden de entrada,
            # liquidación y transiciones de protección) con su ``dedupe_key`` determinista.
            # Sin esto el monitor declaraba ``*_not_durable`` y el exactly-once no se ejercía.
            "AUTO_OPERATIONAL_AUDIT": "1",
            "PYTHONUNBUFFERED": "1",
            # El scheduler arranca `start_window_day_watch` (on-by-default). Sin este pin el
            # hijo reescribe `operability_runs/window-runs/day-watch.json` y añade latidos a
            # `day-watch.jsonl`: un artefacto del repo que `git status` NO detecta porque ese
            # directorio no está trackeado. El estado va a un temporal fuera del repo.
            "WINDOW_DAY_WATCH_ENABLED": "0",
            "WINDOW_DAY_WATCH_DIR": str(
                Path(tempfile.gettempdir()) / "bolsa-window-day-watch-test"
            ),
        }
    )
    if extra:
        env.update({str(key): str(value) for key, value in extra.items()})
    # El scheduler escribe su latido en ``logs/agent/`` del repo si no se fija este
    # override. El ``autoWorkerEnabled`` del latido refleja el entorno de ESTE
    # subproceso de test (``AUTO_SIMULATION_WORKER_ENABLED=1``), no el launcher.
    # Se manda a un temporal fuera del repo para no dejar artefactos ambiguos.
    pin_process_heartbeat(env, _PROCESS_HEARTBEAT_TEST_BASE)
    return env


def _spawn(env: dict[str, str], log_path: Path) -> subprocess.Popen[bytes]:
    # Defensa en profundidad para cualquier llamante que construya su propio ``env``: el
    # vigía de ventana nunca debe escribir su latido en el árbol del repo desde un test.
    env.setdefault("WINDOW_DAY_WATCH_ENABLED", "0")
    env.setdefault(
        "WINDOW_DAY_WATCH_DIR",
        str(Path(tempfile.gettempdir()) / "bolsa-window-day-watch-test"),
    )
    # Igual: el latido del scheduler nunca debe caer en ``logs/agent/`` del repo.
    ensure_process_heartbeat_isolated(env, _PROCESS_HEARTBEAT_TEST_BASE)
    return subprocess.Popen(  # noqa: S603 — comando fijo del repo.
        [sys.executable, "-m", "bolsa_api.workers.scheduler_worker"],
        cwd=str(_REPO_ROOT),
        env=env,
        stdout=open(log_path, "a", encoding="utf-8"),  # noqa: SIM115 — cerrado abajo.
        stderr=subprocess.STDOUT,
    )


def test_env_for_isolates_the_window_day_watch() -> None:
    """El ``env`` del subproceso nunca deja que el vigía escriba en el repo.

    ``scheduler_worker`` arranca ``start_window_day_watch`` y el vigía es on-by-default: sin
    este pin, cada corrida del Golden Day reescribe
    ``operability_runs/window-runs/day-watch.json`` y añade líneas a ``day-watch.jsonl``.
    Ese directorio no está trackeado, así que ``git status`` no lo delata.
    """
    env = _env_for("acc", "eng", instrument_ids=["X"])

    assert env["WINDOW_DAY_WATCH_ENABLED"] == "0"
    state_dir = Path(env["WINDOW_DAY_WATCH_DIR"])
    assert state_dir.is_absolute()
    assert _REPO_ROOT not in state_dir.parents, state_dir
    assert state_dir != _REPO_ROOT


def test_env_for_isolates_process_heartbeat() -> None:
    """El ``env`` del subproceso nunca deja que el latido caiga en ``logs/agent/``.

    El scheduler real escribe su latido de proceso en ``<repo>/logs/agent/`` si
    ``BOLSA_PROCESS_HEARTBEAT_DIR`` no está fijado. Este subproceso de test lleva
    ``AUTO_SIMULATION_WORKER_ENABLED=1``, así que su latido declararía
    ``autoWorkerEnabled=true`` y podría confundirse con el estado del launcher.
    """
    env = _env_for("acc", "eng", instrument_ids=["X"])

    heartbeat_dir = assert_process_heartbeat_isolated(env)
    assert heartbeat_dir == _PROCESS_HEARTBEAT_TEST_DIR, env[PROCESS_HEARTBEAT_DIR_ENV]
    assert heartbeat_dir.is_absolute()


async def _stop(
    proc: subprocess.Popen[bytes],
    *,
    factory: async_sessionmaker[AsyncSession] | None = None,
    engine_id: str | None = None,
) -> None:
    """Para el proceso del scheduler y, si se pide, simula el vencimiento de su lease.

    P7 (auditoría .183): un proceso que MUERE no suelta el lease de ``auto_engine_runs``
    (nadie ejecuta ``close()``); el sustituto espera al TTL. En producción el apagado
    ordenado lo suelta en el ``finally`` del loop, pero ``terminate()`` en Windows es un
    ``TerminateProcess`` que no corre ``finally``: el test declara que el proceso murió
    moviendo ``lease_expires_at`` al pasado, en vez de esperar 180 s con el motor parado.
    """
    proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=10)
    try:
        if proc.stdout is not None:
            proc.stdout.close()
    except OSError:
        pass
    if factory is not None and engine_id is not None:
        await _expire_engine_lease(factory, engine_id)


async def _expire_engine_lease(
    factory: async_sessionmaker[AsyncSession], engine_id: str
) -> None:
    """Da por vencido el lease del motor: es la columna que decide el CAS de P7."""
    from bolsa_infrastructure.database.models.tables import AutoEngineRunRow

    async with factory() as session:
        await session.execute(
            update(AutoEngineRunRow)
            .where(AutoEngineRunRow.engine_id == engine_id)
            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await session.commit()


@pytest.mark.asyncio
async def test_golden_day_v2_real_process_opens_and_closes_the_book_pg(
    golden_pg_factory: async_sessionmaker[AsyncSession],
) -> None:
    """El proceso scheduler real conduce el Golden Day 2.0 (V2) sobre PostgreSQL real.

    FASE 1: abre ≥3 posiciones con fill materializado, planes durables y ``fills >
    orders``. FASE 2: reinicio con el techo de mantenimiento vencido ⇒ cierre por
    ``time_exit``, libro plano y cada fill con su transacción.
    """
    instrument_ids = [_filling_instrument_id(prefix) for prefix in _INSTRUMENT_PREFIXES]
    engine_id = f"auto-gd2-{uuid.uuid4().hex[:8]}"
    log_path = Path(tempfile.gettempdir()) / f"gd2-{engine_id}.log"
    account_id: str | None = None
    edge_report_id: str | None = None
    proc: subprocess.Popen[bytes] | None = None

    try:
        account_id = await _seed_account(golden_pg_factory)
        for instrument_id, symbol, sector in zip(instrument_ids, _SYMBOLS, _SECTORS, strict=True):
            await _seed_instrument(
                golden_pg_factory,
                instrument_id=instrument_id,
                symbol=symbol,
                sector=sector,
            )
        edge_report_id = await _seed_edge_report(
            golden_pg_factory, account_id=account_id, strategy_ref="unversioned"
        )

        env = _env_for(account_id, engine_id, instrument_ids=instrument_ids)
        proc = _spawn(env, log_path)

        # ── FASE 1: apertura real (`≥3` señales, libro con fill materializado) ────
        opened = 0
        for _ in range(_OPEN_POLLS):
            await asyncio.sleep(0.5)
            if proc.poll() is not None:
                raise AssertionError(
                    _proc_failure(
                        f"el proceso scheduler terminó (exit={proc.returncode}) antes de abrir",
                        log_path,
                    )
                )
            opened = await _count_positions(golden_pg_factory, account_id)
            if opened >= len(instrument_ids):
                break

        ticks = await _count_scoped_ticks(golden_pg_factory, engine_id)
        buy_orders = await _count_buy_orders(golden_pg_factory, account_id)
        assert opened >= len(instrument_ids), _proc_failure(
            f"el proceso debe abrir una posición V2 por instrumento del watch "
            f"(abiertas={opened} de {len(instrument_ids)}, buy_orders={buy_orders}, "
            f"ticks={ticks})",
            log_path,
        )
        assert buy_orders >= len(instrument_ids), _proc_failure(
            f"el día Golden debe ver ≥{len(instrument_ids)} señales (órdenes BUY distintas: "
            f"{buy_orders})",
            log_path,
        )

        # ``fills > orders``: la cola SIM parte la orden en tranchas ⇒ el espejo durable
        # tiene más filas que órdenes distintas. Es la prueba de que el día no finge un
        # fill de una sola pieza (requisito explícito del plan AUTO-5).
        fills = await _count_fill_contexts(golden_pg_factory, account_id)
        orders = await _count_distinct_orders(golden_pg_factory, account_id)
        assert fills > orders, _proc_failure(
            f"el día Golden debe materializar MÁS tranchas que órdenes (fills={fills}, "
            f"orders={orders}); con ids deterministas de ≥{_MIN_BUY_CHUNKS} tranchas por BUY "
            "esto es estructural, no un valor afortunado",
            log_path,
        )

        # ── FASE 2: reinicio con el techo VENCIDO ⇒ cierre por ``time_exit`` ─────
        # P7: el proceso muerto conserva su lease hasta el TTL; se da por vencido.
        await _stop(proc, factory=golden_pg_factory, engine_id=engine_id)
        proc = None
        expired = await _expire_holding_deadlines(golden_pg_factory, account_id)
        assert expired >= len(instrument_ids), (
            f"deben vencer los {len(instrument_ids)} techos durables, no {expired}"
        )

        proc = _spawn(env, log_path)
        sides: set[str] = set()
        pending = 1
        remaining = Decimal("0")
        closed_polls = 0
        for _ in range(_CLOSE_POLLS):
            await asyncio.sleep(0.5)
            if proc.poll() is not None:
                raise AssertionError(
                    _proc_failure(
                        f"el proceso terminó (exit={proc.returncode}) durante el cierre",
                        log_path,
                    )
                )
            sides, pending, remaining = await _day_progress(golden_pg_factory, account_id)
            if (
                await _count_positions(golden_pg_factory, account_id) == 0
                and {"buy", "sell"} <= sides
                and pending == 0
                and remaining == 0
            ):
                closed_polls += 1
                if closed_polls >= _CLOSED_DAY_POLLS:
                    break
            else:
                closed_polls = 0

        assert await _count_positions(golden_pg_factory, account_id) == 0, _proc_failure(
            "el día Golden debe cerrar los planes durables (time_exit + rehidratación)",
            log_path,
        )
        assert {"buy", "sell"} <= sides, _proc_failure(
            f"el día Golden debe cerrar el ciclo BUY→SELL (lados={sorted(sides)})",
            log_path,
        )
        assert pending == 0, _proc_failure(
            f"el día Golden deja {pending} ExecutionEvents sin materializar (RETRY/CAPTURED)",
            log_path,
        )
        assert remaining == 0, _proc_failure(
            f"el día Golden no deja el libro plano: quedan {remaining}", log_path
        )
        await _assert_materialized_and_flat(golden_pg_factory, account_id=account_id)

        # ── FASE 3: hechos durables M2 + reconstrucción desde el MONITOR ─────────
        # Con ``AUTO_OPERATIONAL_AUDIT=1`` el día deja en el spine la orden de entrada, la
        # liquidación y las transiciones de protección. Se exige que TODOS lleven su
        # ``dedupe_key`` (un hecho sin identidad volvería a ser duplicable) y que el monitor
        # reconstruya la cadena SIN declarar ``protection_not_durable``/``settlement_not_durable``.
        from bolsa_application.auto_operational_monitor import (
            AUTO_CYCLE_SETTLEMENT_EVENT,
            AUTO_ENTRY_ORDER_EVENT,
            AUTO_PROTECTION_EVENT,
        )

        health = await _durable_fact_health(golden_pg_factory, account_id)
        assert health["counts"][AUTO_ENTRY_ORDER_EVENT] >= len(instrument_ids), (
            "cada orden de ENTRADA del día debe sellar su hecho durable "
            f"(auto_entry_order={health['counts'][AUTO_ENTRY_ORDER_EVENT]} de "
            f"{len(instrument_ids)}); salud={health}"
        )
        assert health["counts"][AUTO_CYCLE_SETTLEMENT_EVENT] >= len(instrument_ids), (
            "cada ciclo cerrado debe sellar su liquidación durable "
            f"(auto_cycle_settlement={health['counts'][AUTO_CYCLE_SETTLEMENT_EVENT]} de "
            f"{len(instrument_ids)}); salud={health}"
        )
        assert health["counts"][AUTO_PROTECTION_EVENT] >= len(instrument_ids), (
            "cada posición debe sellar al menos su hecho de protección de nacimiento "
            f"(auto_protection_event={health['counts'][AUTO_PROTECTION_EVENT]} de "
            f"{len(instrument_ids)}); salud={health}"
        )
        assert health["nullKey"] == 0, (
            "ningún hecho durable puede quedar SIN identidad determinista (``dedupe_key`` "
            f"nulo ⇒ duplicable); salud={health}"
        )

        cycles = await _read_monitor_cycles(
            golden_pg_factory, account_id=account_id, engine_id=engine_id
        )
        assert cycles, "el monitor debe reconstruir al menos un ciclo del material durable"
        reached_protection = reached_settlement = False
        for cycle in cycles:
            steps = _monitor_steps(cycle)
            protection = steps.get("PROTECTION", {})
            settlement = steps.get("SETTLEMENT", {})
            assert protection.get("note") != "protection_not_durable", (
                "el monitor NO puede declarar PROTECTION no durable: el hecho existe "
                f"(ciclo={cycle.get('cycleId')!r})"
            )
            assert settlement.get("note") != "settlement_not_durable", (
                "el monitor NO puede declarar SETTLEMENT no durable: el hecho existe "
                f"(ciclo={cycle.get('cycleId')!r})"
            )
            reached_protection = reached_protection or protection.get("state") == "reached"
            reached_settlement = reached_settlement or settlement.get("state") == "reached"
        assert reached_protection, "algún ciclo debe encender PROTECTION desde el hecho durable"
        assert reached_settlement, "algún ciclo debe encender SETTLEMENT desde el hecho durable"

        # ── §6 — las NUEVE etapas canónicas del ciclo PRODUCIDO POR EL WORKER ──────
        #
        # El ciclo NO se siembra (no hay ``seed_auto_cycle_for_ui.py``): lo conduce el
        # PROCESO scheduler real sobre PostgreSQL. §6 exige recorrer y asertar la cadena
        # canónica completa (``SIGNAL → TOP_N → RISK → RESERVATION → ORDER → FILL →
        # PROTECTION → SETTLEMENT → CYCLE_CLOSED``) leyendo HECHOS DURABLES, no la
        # proyección. Un ``unknown``/``absent`` significa que ese eslabón no tiene hecho
        # durable ⇒ es un hueco del motor, no un artefacto del test.
        #
        # RÉGIMEN DECLARADO (premisa §5.2): este certificado corre el sandbox ``DÍA-D AUTO``
        # con PRECIO INYECTADO (``flat_price_script``); el régimen de PRECIO REAL es otro
        # test (``..._real_price_process_...``, ``AUTO_ENGINE_SIM_REAL_PRICE=1`` con
        # ``price_source == MARKET_CLOSE``).
        closed_cycle = next((c for c in cycles if c.get("closed") is True), None)
        assert closed_cycle is not None, (
            "el monitor debe reconstruir un ciclo CERRADO (BUY→SELL) del día del worker; "
            f"ciclos presentes={[c.get('cycleId') for c in cycles]}"
        )
        cycle_steps = _monitor_steps(closed_cycle)
        not_reached = {
            step_id: (cycle_steps.get(step_id) or {}).get("state")
            for step_id in _CANONICAL_STEPS
            if (cycle_steps.get(step_id) or {}).get("state") != "reached"
        }
        assert not not_reached, (
            "el ciclo producido por el WORKER debe encender las NUEVE etapas canónicas "
            "desde hechos durables; sin encender="
            f"{not_reached} (cycleId={closed_cycle.get('cycleId')!r})"
        )

        # Control NEGATIVO (§6: «debe rechazar una asociación incorrecta»): el drill-down
        # por un ``cycle_id`` AJENO al día NO hereda los hechos de otro ciclo. El read-model
        # devuelve ese ciclo —porque se lo pidieron— pero con las etapas SIN encender.
        foreign_id = "cyc-foreign-does-not-exist-000000"
        foreign = await _read_monitor_cycles(
            golden_pg_factory, account_id=account_id, engine_id=engine_id, cycle_id=foreign_id
        )
        assert [c.get("cycleId") for c in foreign] == [foreign_id], (
            "el drill-down por ciclo debe devolver EL ciclo pedido, no otro"
        )
        foreign_steps = _monitor_steps(foreign[0])
        assert (foreign_steps.get("SIGNAL") or {}).get("state") != "reached", (
            "un ``cycle_id`` ajeno NO puede heredar el SIGNAL de otro ciclo (asociación "
            f"rechazada); cycleId={foreign_id!r} heredó={foreign_steps.get('SIGNAL')}"
        )

        # Zero human / zero LIVE: ninguna traza de ESTA cuenta con venue live.
        from bolsa_infrastructure.database.models.tables import ExecutionEventRow

        async with golden_pg_factory() as session:
            bad = int(
                (
                    await session.execute(
                        select(func.count())
                        .select_from(ExecutionEventRow)
                        .where(
                            ExecutionEventRow.account_id == account_id,
                            func.lower(ExecutionEventRow.venue).in_(
                                ("live", "broker_live", "xtb", "real", "live_bridge")
                            ),
                        )
                    )
                ).scalar()
                or 0
            )
        assert bad == 0, "el proceso Golden Day NUNCA debe publicar al bridge LIVE"
    finally:
        if proc is not None:
            await _stop(proc)
        if account_id is not None:
            from bolsa_infrastructure.database.models.tables import (
                DecisionJournalEntryRow,
                ExecutionEventRow,
                SimAutoPositionRow,
                SimConsumedSignalRow,
                SimFillFinanceContextRow,
            )
            from bolsa_infrastructure.database.repositories.account_repository import (
                SqlAlchemyAccountRepository,
            )

            async with golden_pg_factory() as session:
                await session.execute(
                    delete(SimAutoPositionRow).where(SimAutoPositionRow.account_id == account_id)
                )
                await session.execute(
                    delete(SimConsumedSignalRow).where(
                        SimConsumedSignalRow.account_id == account_id
                    )
                )
                await session.execute(
                    delete(SimFillFinanceContextRow).where(
                        SimFillFinanceContextRow.account_id == account_id
                    )
                )
                await session.execute(
                    delete(ExecutionEventRow).where(ExecutionEventRow.account_id == account_id)
                )
                # v2.88.29 — el overlay M2 escribe hechos en el spine; se retiran por cuenta
                # (``decision_journal_entries`` no está en la purga global del conftest).
                await session.execute(
                    delete(DecisionJournalEntryRow).where(
                        DecisionJournalEntryRow.account_id == account_id
                    )
                )
                if edge_report_id is not None:
                    from bolsa_infrastructure.database.models.tables import EdgeReportRow

                    await session.execute(
                        delete(EdgeReportRow).where(EdgeReportRow.id == edge_report_id)
                    )
                try:
                    await SqlAlchemyAccountRepository(session).close_account(account_id)
                except Exception:  # noqa: BLE001 — cleanup nunca tira el test
                    pass
                await session.commit()


# ── A2 · Golden Day 2.0 con PRECIO REAL (``AUTO_ENGINE_SIM_REAL_PRICE=1``) ──────────
#
# El mismo día que el golden de arriba, pero con el precio del REPOSITORIO de barras en vez
# del ``flat_price_script`` (``100.0``). Se siembran barras D1 y se exige que el fill declare
# su fuente canónica (``MARKET_CLOSE``) y que NINGÚN precio salga del script fabricado.
_RP_SYMBOLS = ("RPA", "RPB", "RPC")
_RP_SECTORS = ("Technology", "Healthcare", "Energy")
_RP_INSTRUMENT_PREFIXES = ("inst-gd2rp-0-", "inst-gd2rp-1-", "inst-gd2rp-2-")
#: Precio de decisión (``close(B-1)``) y de ejecución (``open(B)``) — ninguno es ``100.0``.
#:
#: Se siembran IGUALES a propósito: un hueco decisión↔ejecución (p. ej. ``20``→``30``)
#: deja la posición comprada por encima de sus objetivos calculados con el precio de
#: decisión, dispara T1/T2 en el primer tick y arma el trailing; y como ``TRAIL`` precede a
#: ``TIME_STOP`` en ``EXIT_REASON_PRECEDENCE``, el techo vencido deja de cerrar y el día
#: queda a medias. Eso es un artefacto del hueco, no de la costura de precio real: la
#: frontera ``<= B-1`` / ``open(B)`` la certifica en exclusiva
#: ``test_auto_v2_real_price_production_pg.py``. Aquí lo que se certifica es que el DÍA
#: (apertura → techo vencido → libro plano) corre sobre la fuente REAL y no sobre ``100.0``.
_RP_DECISION_PRICE = 30.0
_RP_EXECUTION_PRICE = 30.0
_RP_NEXT_PRICE = 30.0
#: El precio del ``flat_price_script`` que el camino hermético fabrica: cazado si reaparece.
_RP_FLAT_PRICE = Decimal("100.0")


@pytest.mark.asyncio
async def test_golden_day_v2_real_price_process_opens_and_closes_the_book_pg(
    golden_pg_factory: async_sessionmaker[AsyncSession],
) -> None:
    """El día completo con PRECIO REAL: abre/cierra igual y ningún fill vale ``100.0``.

    Se siembran barras D1 (``close(B-1)``/``open(B)``, más ``B+1`` por si el run cruza la
    medianoche UTC) y se enciende ``AUTO_ENGINE_SIM_REAL_PRICE``. El día debe seguir abriendo
    una posición por instrumento y cerrando plano por ``time_exit``, pero cada fill durable
    debe declarar ``price_source == 'MARKET_CLOSE'`` y ningún precio puede ser el ``100.0``
    fabricado por el script hermético.
    """
    instrument_ids = [_filling_instrument_id(prefix) for prefix in _RP_INSTRUMENT_PREFIXES]
    engine_id = f"auto-gd2rp-{uuid.uuid4().hex[:8]}"
    log_path = Path(tempfile.gettempdir()) / f"gd2rp-{engine_id}.log"
    account_id: str | None = None
    edge_report_id: str | None = None
    proc: subprocess.Popen[bytes] | None = None

    try:
        account_id = await _seed_account(golden_pg_factory)
        for instrument_id, symbol, sector in zip(
            instrument_ids, _RP_SYMBOLS, _RP_SECTORS, strict=True
        ):
            await _seed_instrument(
                golden_pg_factory,
                instrument_id=instrument_id,
                symbol=symbol,
                sector=sector,
            )
        edge_report_id = await _seed_edge_report(
            golden_pg_factory, account_id=account_id, strategy_ref="unversioned"
        )

        today = datetime.now(UTC).date()
        await _seed_watch_bars(
            golden_pg_factory,
            instrument_ids=instrument_ids,
            bars=[
                ((today - timedelta(days=1)).isoformat(), _RP_DECISION_PRICE, _RP_DECISION_PRICE),
                (today.isoformat(), _RP_EXECUTION_PRICE, _RP_EXECUTION_PRICE),
                ((today + timedelta(days=1)).isoformat(), _RP_NEXT_PRICE, _RP_NEXT_PRICE),
            ],
        )

        env = _env_for(
            account_id,
            engine_id,
            instrument_ids=instrument_ids,
            extra={"AUTO_ENGINE_SIM_REAL_PRICE": "1"},
        )
        proc = _spawn(env, log_path)

        # FASE 1 — apertura con precio real.
        opened = 0
        for _ in range(_OPEN_POLLS):
            await asyncio.sleep(0.5)
            if proc.poll() is not None:
                raise AssertionError(
                    _proc_failure(
                        f"el proceso terminó (exit={proc.returncode}) antes de abrir (precio real)",
                        log_path,
                    )
                )
            opened = await _count_positions(golden_pg_factory, account_id)
            if opened >= len(instrument_ids):
                break
        ticks = await _count_scoped_ticks(golden_pg_factory, engine_id)
        buy_orders = await _count_buy_orders(golden_pg_factory, account_id)
        assert opened >= len(instrument_ids), _proc_failure(
            f"con precio real el proceso debe abrir una posición por instrumento "
            f"(abiertas={opened} de {len(instrument_ids)}, buy_orders={buy_orders}, ticks={ticks})",
            log_path,
        )
        fills = await _count_fill_contexts(golden_pg_factory, account_id)
        orders = await _count_distinct_orders(golden_pg_factory, account_id)
        assert fills > orders, _proc_failure(
            f"el día con precio real debe materializar MÁS tranchas que órdenes "
            f"(fills={fills}, orders={orders})",
            log_path,
        )
        phase1_sources = await _fill_price_sources(golden_pg_factory, account_id)
        assert phase1_sources, _proc_failure(
            "el día con precio real debe dejar fills durables ya en la apertura", log_path
        )
        assert all(source == "MARKET_CLOSE" for _price, source, _ref in phase1_sources), (
            "la APERTURA ya debe usar la fuente real (MARKET_CLOSE); fuentes="
            f"{sorted({source for _p, source, _r in phase1_sources})} filas={phase1_sources}"
        )

        # FASE 2 — reinicio con el techo vencido ⇒ cierre por ``time_exit``.
        assert (
            await _count_watch_bars(golden_pg_factory, instrument_ids) == len(instrument_ids) * 3
        ), "diagnóstico: las barras deben seguir presentes al cerrar la FASE 1"
        # P7: el proceso muerto conserva su lease hasta el TTL; se da por vencido.
        await _stop(proc, factory=golden_pg_factory, engine_id=engine_id)
        proc = None
        assert (
            await _count_watch_bars(golden_pg_factory, instrument_ids) == len(instrument_ids) * 3
        ), "diagnóstico: las barras siguen tras parar el proceso de la FASE 1"
        expired = await _expire_holding_deadlines(golden_pg_factory, account_id)
        assert expired >= len(instrument_ids), (
            f"deben vencer los {len(instrument_ids)} techos durables, no {expired}"
        )

        proc = _spawn(env, log_path)
        sides: set[str] = set()
        pending = 1
        remaining = Decimal("0")
        closed_polls = 0
        for _ in range(_CLOSE_POLLS):
            await asyncio.sleep(0.5)
            if proc.poll() is not None:
                raise AssertionError(
                    _proc_failure(
                        f"el proceso terminó (exit={proc.returncode}) durante el cierre (precio real)",
                        log_path,
                    )
                )
            sides, pending, remaining = await _day_progress(golden_pg_factory, account_id)
            if (
                await _count_positions(golden_pg_factory, account_id) == 0
                and {"buy", "sell"} <= sides
                and pending == 0
                and remaining == 0
            ):
                closed_polls += 1
                if closed_polls >= _CLOSED_DAY_POLLS:
                    break
            else:
                closed_polls = 0

        bars_at_close = await _count_watch_bars(golden_pg_factory, instrument_ids)
        assert await _count_positions(golden_pg_factory, account_id) == 0, _proc_failure(
            "el día con precio real debe cerrar los planes durables (time_exit); "
            f"barras presentes al cierre={bars_at_close}",
            log_path,
        )
        await _assert_materialized_and_flat(golden_pg_factory, account_id=account_id)

        # FASE 3 — la FUENTE del precio es real: ``MARKET_CLOSE`` y jamás el ``100.0`` plano.
        sources = await _fill_price_sources(golden_pg_factory, account_id)
        assert sources, "el día con precio real debe dejar fills durables"
        assert all(source == "MARKET_CLOSE" for _price, source, _ref in sources), (
            "cada fill debe declarar su fuente canónica de precio real; fuentes="
            f"{sorted({source for _price, source, _ref in sources})}"
        )
        assert all(price != _RP_FLAT_PRICE for price, _source, _ref in sources), (
            "ningún fill puede salir del ``flat_price_script`` (100.0): "
            f"{[str(price) for price, _s, _r in sources if price == _RP_FLAT_PRICE]}"
        )
        assert all(reference is not None for _price, _source, reference in sources), (
            "el mid de REFERENCIA del fill debe estar medido (NULL delataría un fallback): "
            f"{[str(p) for p, _s, r in sources if r is None]}"
        )
    finally:
        if proc is not None:
            await _stop(proc)
        if account_id is not None:
            from bolsa_infrastructure.database.models.tables import (
                DecisionJournalEntryRow,
                EdgeReportRow,
                ExecutionEventRow,
                OhlcvBarRow,
                SimAutoPositionRow,
                SimConsumedSignalRow,
                SimFillFinanceContextRow,
            )
            from bolsa_infrastructure.database.repositories.account_repository import (
                SqlAlchemyAccountRepository,
            )

            async with golden_pg_factory() as session:
                await session.execute(
                    delete(SimAutoPositionRow).where(SimAutoPositionRow.account_id == account_id)
                )
                await session.execute(
                    delete(SimConsumedSignalRow).where(
                        SimConsumedSignalRow.account_id == account_id
                    )
                )
                await session.execute(
                    delete(SimFillFinanceContextRow).where(
                        SimFillFinanceContextRow.account_id == account_id
                    )
                )
                await session.execute(
                    delete(ExecutionEventRow).where(ExecutionEventRow.account_id == account_id)
                )
                await session.execute(
                    delete(DecisionJournalEntryRow).where(
                        DecisionJournalEntryRow.account_id == account_id
                    )
                )
                for instrument_id in instrument_ids:
                    await session.execute(
                        delete(OhlcvBarRow).where(OhlcvBarRow.instrument_id == instrument_id)
                    )
                if edge_report_id is not None:
                    await session.execute(
                        delete(EdgeReportRow).where(EdgeReportRow.id == edge_report_id)
                    )
                try:
                    await SqlAlchemyAccountRepository(session).close_account(account_id)
                except Exception:  # noqa: BLE001 — cleanup nunca tira el test
                    pass
                await session.commit()

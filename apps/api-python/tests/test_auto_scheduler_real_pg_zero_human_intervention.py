"""V2.23 / A9 (Bloque 6) — CERTIFICACIÓN: AUTO SIM-ONLY end-to-end sobre PG real.

Arranca el camino REAL del scheduler (``AutoSimRuntime`` → sesión por tick →
``PostgresExecutionEventStore`` + ``PostgresAutoEngineStore`` + finanzas SIM reales
con ``ExecuteTrade`` idempotente) con un Decision Spine determinista (sin humano),
y certifica los invariantes de un día AUTO autónomo:

  ``auto_engine_ticks > 0`` · ``execution_events > 0`` · ``orders > 0`` ·
  ``fills > 0`` · ``positions > 0`` · ``ledger_entries > 0`` · ``positions = 0``
  tras el exit · ``LIVE bridge posts = 0``.

Además: un reinicio del runtime a mitad de jornada (nuevo worker sobre la MISMA BD)
readopta la posición durable (``sim_auto_positions``, G7) ⇒ NO segundo BUY, y NO
duplica el efecto financiero (idempotencia por ``simulated_idempotency_key``).

GOBIERNO DE HONESTIDAD (patrón del repo): sin PostgreSQL real/credenciales de dev
hace ``pytest.skip``; con ``AUTO_SCHEDULER_PG_REQUIRED=1`` (job ``lifecycle-pg``)
un skip silencioso es un FALLO duro. NUNCA abre el bridge LIVE.

Modo pineado: Decision Spine A9 histórico con precio determinista.
``AUTO_ENGINE_SIM_V2=0`` y ``AUTO_ENGINE_SIM_REAL_PRICE=0`` se fijan en el
test para que no herede flags del proceso padre.
El instrumento se siembra con ``statementPack`` PIT; el gate ``fa_pit_missing``
sigue fail-closed y no se relaja.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

_DOTENV = Path(__file__).resolve().parents[3] / ".env"
_REQUIRED_ENV = "AUTO_SCHEDULER_PG_REQUIRED"


def _require_or_skip(exc: Exception) -> None:
    if os.environ.get(_REQUIRED_ENV) == "1":
        raise AssertionError(f"AUTO scheduler PG requerido pero no disponible: {exc}") from exc
    pytest.skip(f"PostgreSQL/Alembic (scheduler AUTO real) no disponible: {exc}")


@pytest_asyncio.fixture
async def sched_pg_factory() -> async_sessionmaker[AsyncSession]:
    from dotenv import load_dotenv

    load_dotenv(_DOTENV, override=False)
    from bolsa_infrastructure.config import get_settings
    from bolsa_infrastructure.database.migrations import ensure_migrated
    from bolsa_infrastructure.database.session import create_engine, create_session_factory

    get_settings.cache_clear()
    settings = get_settings()
    try:
        await asyncio.to_thread(ensure_migrated)  # auto a head (028).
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
        name=f"AUTO-CERT-{uuid.uuid4().hex[:8]}",
        initial_deposit=100_000.0,
    )
    await session.commit()
    return scope.account.id


async def _seed_instrument(session: AsyncSession, instrument_id: str) -> None:
    from datetime import UTC, datetime

    from bolsa_infrastructure.database.models.tables import InstrumentRow
    from tests.support.fa_pit import healthy_statement_pack

    # W3 (v2.88.16): identidad DETERMINISTA (``_filling_instrument_id``) en vez de un id
    # aleatorio por corrida. El alta es idempotente: un rerun del mismo día reusa la MISMA
    # PK (posiciones y reservas de runs anteriores la referencian) en vez de chocar.
    # El gate FA PIT no se relaja: se siembra un pack con vintage para que el día A9
    # pueda certificar el spine, igual que el resto de tests PG de AUTO.
    pack = {
        "fundamentals": {"advUsd": 50_000_000.0, "fetchedAt": datetime.now(UTC).isoformat()},
        "statementPack": healthy_statement_pack(),
    }
    existing = await session.get(InstrumentRow, instrument_id)
    if existing is not None:
        snapshot = dict(existing.profile_snapshot or {})
        if not isinstance(snapshot.get("statementPack"), dict):
            snapshot.update(pack)
            existing.profile_snapshot = snapshot
            existing.sector = existing.sector or "Technology"
            existing.updated_at = datetime.now(UTC)
            await session.commit()
        return

    session.add(
        InstrumentRow(
            id=instrument_id,
            symbol=f"AC{uuid.uuid4().hex[:6].upper()}",
            yahoo_symbol=f"AC{uuid.uuid4().hex[:8]}",
            isin=None,
            name="AUTO-Cert",
            exchange="BMAD",
            country="ES",
            currency="EUR",
            type="stock",
            is_active=True,
            sector="Technology",
            profile_snapshot=pack,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
    )
    await session.commit()


# ── W3 (v2.88.16) — identidad DETERMINISTA frente al ancla de BARRA ────────────────
#
# El venue SIM ancla su ruido a la BARRA (``fill_seed(bar_tick(moment, timeframe),
# symbol)``), no al minuto del bucle. Consecuencia buscada: un reintento intra-barra
# (mismo compromiso) reproduce el MISMO sorteo y NO puede rescatar una orden rechazada.
# Un id ALEATORIO deja la entrada/salida al azar de la barra: medido en los arneses
# hermanos, ~12 % de los ids caen en una cola terminal (``noise_reject``/parcial que no
# llena) y el día AUTO jamás cierra ⇒ rojo espurio del test, no defecto del motor. La
# barrida es pura (sin BD, sin proceso) y determinista: mismo id y mismo día en cada
# ejecución (la de ahora y la siguiente, por si el run cruza la medianoche UTC). Se exige
# además que la SELL llene COMPLETA (``status == "filled"``) para que el exit deje el
# libro PLANO sea cual sea la cantidad viva (propiedad del sorteo, no de la cantidad).
_FILL_CHUNKS = 4
_MIN_BUY_CHUNKS = 2


def _bar_ticks() -> tuple[int, ...]:
    """Barras que un run de reloj REAL puede atravesar: la de ahora y la siguiente."""
    from datetime import UTC, datetime, timedelta

    from bolsa_application.closed_bars import bar_tick

    now = datetime.now(UTC)
    return (bar_tick(now, "1d"), bar_tick(now + timedelta(days=1), "1d"))


def _filling_instrument_id(prefix: str) -> str:
    """Id determinista que llena en BUY (≥2 tranchas) y en SELL COMPLETO en la barra."""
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
        buy_ok = all(
            len(_probe("buy", tick, candidate).fills) >= _MIN_BUY_CHUNKS for tick in ticks
        )
        sell_ok = all(_probe("sell", tick, candidate).status == "filled" for tick in ticks)
        if buy_ok and sell_ok:
            return candidate
    raise AssertionError(
        f"ningún id determinista de {prefix} llena en BUY (≥{_MIN_BUY_CHUNKS} tranchas) y "
        f"en SELL COMPLETO en la barra {ticks}; revisar ``draw_queue_noise``"
    )


class _ScriptDecider:
    """Decision Spine determinista scripteado (sin IA, sin humano).

    Propone BUY la primera vez que se le pide un símbolo; una vez abierta la posición
    (el worker ya no la re-compra) propone HOLD; cuando ``close`` se activa, propone
    SELL del total. Es el equivalente del provider scripteado de la Reina.
    """

    def __init__(self, symbol: str, lot: float = 100.0) -> None:
        self._symbol = symbol
        self._lot = lot
        self.sold = False

    def __call__(self, symbol: str):
        from bolsa_application.decision_contract import DecisionPackage

        if symbol != self._symbol:
            return DecisionPackage(action="HOLD", instrument_id=symbol, quantity=0)
        if self.sold:
            return DecisionPackage(action="HOLD", instrument_id=symbol, quantity=0)
        return DecisionPackage(action="BUY", instrument_id=self._symbol, quantity=self._lot)

    def make_exit(self):
        from bolsa_application.decision_contract import DecisionPackage

        def _d(symbol: str):
            if symbol != self._symbol:
                return DecisionPackage(action="HOLD", instrument_id=symbol, quantity=0)
            return DecisionPackage(action="SELL", instrument_id=self._symbol, quantity=self._lot)

        return _d


async def _assert_real_equity_invariant(
    factory: async_sessionmaker[AsyncSession], account_id: str
) -> None:
    """V2.24/A9.1 (P2-05): certifica el invariante de equity sobre el ledger REAL.

    Construye el ``LifecycleAccounting`` desde el estado financiero canónico
    (cash de los portfolios del account + posición abierta) y exige
    ``assert_equity_invariant``. Además exige la igualdad ledger ↔ cash (invariante
    M-2) que ya usan los chaos tests del repo.
    """
    from decimal import Decimal

    from sqlalchemy import select

    from bolsa_application.auto_daily_journal import (
        LedgerCashMovement,
        reconstruct_accounting_from_state,
    )
    from bolsa_domain.lifecycle import assert_equity_invariant
    from bolsa_infrastructure.database.models.tables import (
        InvestmentPortfolioRow,
        PortfolioRow,
    )
    from bolsa_infrastructure.database.repositories.ledger_repository import (
        SqlAlchemyLedgerRepository,
    )
    from bolsa_infrastructure.database.repositories.position_state_repository import (
        SqlAlchemyPositionStateRepository,
    )

    async with factory() as session:
        ledger = SqlAlchemyLedgerRepository(session)
        ledger_cash = Decimal(str(await ledger.sum_cash_amounts(account_id)))
        # El cash vive en ``portfolios`` (legacy) enlazado por el portfolio del account.
        cash_rows = (
            await session.execute(
                select(PortfolioRow.cash)
                .join(
                    InvestmentPortfolioRow,
                    InvestmentPortfolioRow.legacy_portfolio_id == PortfolioRow.id,
                )
                .where(InvestmentPortfolioRow.account_id == account_id)
            )
        ).scalars().all()
        portfolio_cash = sum((Decimal(str(c)) for c in cash_rows), Decimal("0"))
        # M-2: Σ ledger == Σ cash de los portfolios del account (tolerancia céntimo).
        assert abs(ledger_cash - portfolio_cash) <= Decimal("0.01"), (
            f"ledger Σ {ledger_cash} != portfolio cash {portfolio_cash} (M-2)"
        )
        open_positions = await SqlAlchemyPositionStateRepository(
            session
        ).list_open_for_account(account_id)
        remaining = Decimal("0")
        cost_basis = Decimal("0")
        last_price = Decimal("0")
        for pos in open_positions:
            state = pos.position_state
            qty = state.get("remainingQuantity") or state.get("quantity")
            entry = state.get("actualEntry") or state.get("avgCost") or state.get("entryPrice")
            price = state.get("lastPrice") or state.get("marketPrice") or entry
            if qty is not None:
                remaining += Decimal(str(qty))
            if entry is not None:
                cost_basis += Decimal(str(qty or 0)) * Decimal(str(entry))
            if price is not None:
                last_price = Decimal(str(price))
        avg_cost = (cost_basis / remaining) if remaining != 0 else Decimal("0")
        if remaining != 0 and last_price == 0:
            last_price = avg_cost
        # V2.24.2 (P2-A): reconstrucción REAL desde filas del ledger (no tautológica).
        entries = await ledger.list_for_account(account_id, limit=None)
        movements = [
            LedgerCashMovement(
                category=(entry.type or "").strip().lower(),
                amount=Decimal(str(entry.amount)),
            )
            for entry in entries
        ]
        # V2.33 hardening (auditoría): el P&L **cerrado** debe aportarse desde una
        # fuente independiente del ``cash``. Derivarlo del libro de fills
        # (``sim_fill_finance_context``: lado/cantidad/precio) evita el descuadre que
        # provoca asumir ``closed_pnl=0`` cuando el día dejó operaciones en pérdida
        # (``cash`` ya incorpora ese resultado; ``realized_pnl`` debe reflejarlo).
        #
        # AUTO-1A (P0.6): el realizado sale SOLO de ``execution_events.status='APPLIED'``
        # (la identidad financiera), nunca del contexto completo — que incluye chunks
        # planificados en ``RETRY`` (dinero NO movido) y descuadraba el invariante de
        # forma intermitente. Helper compartido con la suite A9 de jornada completa.
        from tests.applied_fill_equity import realized_notional_from_applied_fills

        closed_pnl = await realized_notional_from_applied_fills(session, account_id)
        accounting = reconstruct_accounting_from_state(
            movements=movements,
            remaining=remaining,
            avg_cost=avg_cost,
            last_price=last_price,
            closed_pnl=closed_pnl,
        )
        assert_equity_invariant(accounting)  # lanza si el invariante no se cumple.


async def _counts(
    factory: async_sessionmaker[AsyncSession],
    *table_names: str,
    engine_id: str | None = None,
    account_id: str | None = None,
) -> dict[str, int]:
    """Cuenta filas, con scoping opcional por ``engine_id``/``account_id``.

    V2.24/A9.1 (P1-02): ``sim_auto_positions`` está ahora escopada por cuenta. Un
    conteo GLOBAL dejaría de ser significativo en una BD compartida (otras pruebas
    dejan filas de otros engines/cuentas). Estas pruebas son del engine/cuenta que
    acaban de crear ⇒ sus invariantes de "0 posiciones" deben medirse SOLO sobre
    ese ámbito.
    """
    from bolsa_infrastructure.database.models.tables import (
        AutoEngineTickRow,
        ExecutionEventRow,
        LedgerEntryRow,
        SimAutoPositionRow,
    )

    table_map = {
        "auto_engine_ticks": AutoEngineTickRow,
        "execution_events": ExecutionEventRow,
        "sim_auto_positions": SimAutoPositionRow,
        "ledger_entries": LedgerEntryRow,
    }
    # ``auto_engine_ticks`` y ``sim_auto_positions`` llevan ``engine_id``;
    # ``execution_events`` se identifica por ``account_id`` (no tiene engine_id);
    # ``ledger_entries`` por ``account_id``.
    engine_scoped = {"auto_engine_ticks", "sim_auto_positions"}
    account_scoped = {"execution_events", "sim_auto_positions", "ledger_entries"}
    out: dict[str, int] = {}
    async with factory() as session:
        for name in table_names:
            model = table_map[name]
            stmt = select(func.count()).select_from(model)
            if engine_id is not None and name in engine_scoped:
                stmt = stmt.where(model.engine_id == engine_id)
            if account_id is not None and name in account_scoped:
                stmt = stmt.where(model.account_id == account_id)
            out[name] = int((await session.execute(stmt)).scalar() or 0)
    return out


@pytest.mark.asyncio
async def test_auto_scheduler_real_pg_zero_human_intervention(
    sched_pg_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Día AUTO autónomo real sobre PG: abre, rota, cierra — sin humano, sin LIVE.

    Invariantes del plan §25 (Bloque 6): ticks/execution_events/orders/fills/positions/
    ledger_entries > 0, posiciones a 0 tras el exit, y NINGÚN post al bridge LIVE.
    """
    from bolsa_api.background.auto_simulation_worker import (
        AutoSimRuntime,
        AutoSimulationWorker,
        _compose_real_stores,  # noqa: PLC0415
    )

    # W3 (v2.88.16): identidad DETERMINISTA que LLENA en la barra (BUY ≥2 tranchas y SELL
    # completa); con un id aleatorio el ancla de barra deja el día AUTO sin cierre en ~12 %
    # de los casos (ver ``_filling_instrument_id``).
    instrument_id = _filling_instrument_id("inst-auto-")
    account_id: str | None = None
    engine_id = f"auto-cert-{uuid.uuid4().hex[:10]}"
    # Venue SIM-ONLY (nunca LIVE) y watch acotado al instrumento sembrado.
    monkeypatch.setenv("AUTO_ENGINE_SIMULATED_VENUE", "simulated")
    monkeypatch.setenv("AUTO_ENGINE_SIMULATED_WATCH", instrument_id)
    monkeypatch.setenv("AUTO_SIMULATION_WORKER_ENABLED", "1")
    # Día A9 in-process: Decision Spine scripteado + precio determinista.
    monkeypatch.setenv("AUTO_ENGINE_SIM_V2", "0")
    monkeypatch.setenv("AUTO_ENGINE_SIM_REAL_PRICE", "0")

    try:
        async with sched_pg_factory() as session:
            account_id = await _seed_account(session)
            await _seed_instrument(session, instrument_id)

        spine = _ScriptDecider(instrument_id, lot=100.0)
        worker = AutoSimulationWorker(
            decider=spine,
            engine_id=engine_id,
            account_id=account_id,
        )
        runtime = AutoSimRuntime(
            sched_pg_factory,
            worker=worker,
            engine_id=engine_id,
            account_id=account_id,
        )

        # Tick 1: abre posición (BUY) y persiste tick durable. Un tick BUY puede
        # quedar sin fill por la cola noisy (realista): se reintenta hasta abrir.
        report_open = None
        for _ in range(8):
            report_open = await runtime.run_tick()
            if worker._open.get(instrument_id, Decimal("0")) > 0:
                break
        assert report_open is not None and report_open.opened >= 1, (
            report_open,
            getattr(worker, "_last_gate_reason", None),
        )
        assert worker._open.get(instrument_id, Decimal("0")) > 0

        counts_after_open = await _counts(
            sched_pg_factory,
            "auto_engine_ticks",
            "execution_events",
            "sim_auto_positions",
            "ledger_entries",
            engine_id=engine_id,
            account_id=account_id,
        )
        assert counts_after_open["auto_engine_ticks"] > 0
        assert counts_after_open["execution_events"] > 0
        assert counts_after_open["sim_auto_positions"] > 0, "posición durable espejada"
        assert counts_after_open["ledger_entries"] > 0, "finanzas SIM reales aplicadas"

        # Reinicio a mitad de jornada: nuevo worker/proceso sobre la MISMA BD debe
        # readoptar la posición durable ⇒ un BUY siguiente NO apila (G7) y NO duplica
        # efecto financiero. P7: el proceso anterior se apaga ordenadamente y suelta el
        # lease; sin soltarlo el nuevo runtime no conduciría hasta vencer el TTL.
        await runtime.close()
        events_before_restart = counts_after_open["execution_events"]
        worker2 = AutoSimulationWorker(
            decider=spine,  # sigue proponiendo BUY sobre el mismo símbolo
            engine_id=engine_id,
            account_id=account_id,
        )
        runtime2 = AutoSimRuntime(
            sched_pg_factory,
            worker=worker2,
            engine_id=engine_id,
            account_id=account_id,
        )
        report_restart = await runtime2.run_tick()
        assert worker2._open.get(instrument_id, Decimal("0")) > 0, "readopta posición"
        assert report_restart is not None and report_restart.opened == 0, (
            "NO segundo BUY tras readopción (G7)"
        )
        counts_after_restart = await _counts(
            sched_pg_factory,
            "execution_events",
            "sim_auto_positions",
            engine_id=engine_id,
            account_id=account_id,
        )
        assert counts_after_restart["execution_events"] == events_before_restart, (
            "el reinicio no debe duplicar ejecuciones"
        )

        # Exit determinista: SELL del total ⇒ libro plano, posición durable borrada.
        # W3 (v2.88.16): con el ancla de BARRA el reintento intra-barra es IDEMPOTENTE (mismo
        # sorteo), así que un ``noise_reject`` NO se rescata re-tickeando; por eso el id es
        # determinista y su SELL llena COMPLETA en la barra (ver ``_filling_instrument_id``).
        spine.sold = True
        worker2._decider = spine.make_exit()
        report_close = None
        for _ in range(8):
            report_close = await runtime2.run_tick()
            if report_close is not None and report_close.closed == 1:
                break
        assert report_close is not None and report_close.closed == 1, report_close
        assert worker2._open.get(instrument_id, Decimal("0")) == 0, "libro plano tras exit"
        counts_after_close = await _counts(
            sched_pg_factory,
            "auto_engine_ticks",
            "execution_events",
            "sim_auto_positions",
            "ledger_entries",
            engine_id=engine_id,
            account_id=account_id,
        )
        assert counts_after_close["sim_auto_positions"] == 0, "sin posición durable abierta"
        assert counts_after_close["auto_engine_ticks"] >= 3
        assert counts_after_close["execution_events"] >= counts_after_open["execution_events"]
        assert counts_after_close["ledger_entries"] > 0

        # LIVE bridge posts = 0: ninguna traza durable quedó con venue LIVE.
        from bolsa_infrastructure.database.models.tables import ExecutionEventRow  # noqa: PLC0415

        async with sched_pg_factory() as session:
            bad = (
                await session.execute(
                    select(func.count())
                    .select_from(ExecutionEventRow)
                    .where(
                        func.lower(ExecutionEventRow.venue).in_(
                            ("live", "broker_live", "xtb", "real", "live_bridge")
                        )
                    )
                )
            ).scalar()
        assert int(bad or 0) == 0, "AUTO no debe publicar al bridge LIVE"

        # V2.24/A9.1 (P2-05): invariante de EQUITY sobre el ledger real. Se exige que
        # el día AUTO cierre con un ``LifecycleAccounting`` coherente
        # (``total_equity == initial + realized + unrealized``), no una igualdad
        # trivial de ceros.
        await _assert_real_equity_invariant(sched_pg_factory, account_id)

        # La composición real del scheduler queda ejercitable (sesión por tick).
        async with sched_pg_factory() as session:
            exec_store, auto_store, applier, ctx_store = _compose_real_stores(session)
            assert exec_store is not None and auto_store is not None
            assert applier is not None and ctx_store is not None
    finally:
        if account_id:
            from sqlalchemy import delete  # noqa: PLC0415

            from bolsa_infrastructure.database.models.tables import (  # noqa: PLC0415
                InstrumentRow,
                SimAutoPositionRow,
                SimFillFinanceContextRow,
            )
            from bolsa_infrastructure.database.repositories.account_repository import (  # noqa: PLC0415
                SqlAlchemyAccountRepository,
            )

            async with sched_pg_factory() as session:
                await session.execute(
                    delete(InstrumentRow).where(InstrumentRow.id == instrument_id)
                )
                await session.execute(
                    delete(SimAutoPositionRow).where(SimAutoPositionRow.engine_id == engine_id)
                )
                await session.execute(
                    delete(SimFillFinanceContextRow).where(
                        SimFillFinanceContextRow.instrument_id == instrument_id
                    )
                )
                try:
                    await SqlAlchemyAccountRepository(session).close_account(account_id)
                except Exception:  # noqa: BLE001 — cleanup nunca tira el test
                    pass
                await session.commit()


@pytest.mark.asyncio
async def test_equity_realized_ignores_unapplied_fill_context(
    sched_pg_factory: async_sessionmaker[AsyncSession],
) -> None:
    """AUTO-1A (P0.6) — el realizado NO cuenta el contexto de un fill no aplicado.

    Instrumento determinista de la mutación M3: el contexto financiero se persiste para
    los fills PLANIFICADOS antes de mover dinero, así que sumar la tabla entera
    contabiliza un chunk en ``RETRY`` (dinero NO movido) y hace descuadrar el invariante
    de equity. Aquí se siembra un BUY aplicado + un BUY en ``RETRY`` (mismo importe) y un
    SELL aplicado, y se exige que el realizado sea exactamente el de los aplicados.
    """
    from datetime import UTC, datetime
    from decimal import Decimal

    from bolsa_infrastructure.database.models.tables import (
        ExecutionEventRow,
        SimFillFinanceContextRow,
    )
    from tests.applied_fill_equity import realized_notional_from_applied_fills

    instrument_id = f"inst-eq-{uuid.uuid4().hex[:10]}"
    account_id: str | None = None
    applied_buy, retry_buy, applied_sell = (
        f"{instrument_id}-applied-buy",
        f"{instrument_id}-retry-buy",
        f"{instrument_id}-applied-sell",
    )
    try:
        async with sched_pg_factory() as session:
            account_id = await _seed_account(session)
            now = datetime.now(UTC)
            for execution_id, side, qty, status in (
                (applied_buy, "buy", Decimal("50"), "APPLIED"),
                (retry_buy, "buy", Decimal("50"), "RETRY"),
                (applied_sell, "sell", Decimal("20"), "APPLIED"),
            ):
                session.add(
                    ExecutionEventRow(
                        execution_id=execution_id,
                        order_id=f"ord-{execution_id}",
                        venue="simulated",
                        account_id=account_id,
                        venue_order_id=f"sim-{execution_id}",
                        fill_seq=1,
                        qty=qty,
                        captured_at=now,
                        status=status,
                        applied_at=now if status == "APPLIED" else None,
                    )
                )
                session.add(
                    SimFillFinanceContextRow(
                        execution_id=execution_id,
                        instrument_id=instrument_id,
                        side=side,
                        quantity=qty,
                        price=Decimal("100"),
                        account_id=account_id,
                        venue="simulated",
                        created_at=now,
                    )
                )
            await session.commit()

        async with sched_pg_factory() as session:
            closed_pnl = await realized_notional_from_applied_fills(session, account_id)

        # 20 vendidos × 100 − 50 comprados × 100 = −3.000 (el RETRY de 50 NO entra).
        assert closed_pnl == Decimal("-3000"), (
            f"el realizado debe ignorar el contexto no aplicado (got {closed_pnl})"
        )
    finally:
        if account_id:
            from sqlalchemy import delete

            from bolsa_infrastructure.database.models.tables import (
                ExecutionEventRow as EventRow,
            )
            from bolsa_infrastructure.database.repositories.account_repository import (
                SqlAlchemyAccountRepository,
            )

            async with sched_pg_factory() as session:
                await session.execute(
                    delete(EventRow).where(EventRow.account_id == account_id)
                )
                await session.execute(
                    delete(SimFillFinanceContextRow).where(
                        SimFillFinanceContextRow.account_id == account_id
                    )
                )
                try:
                    await SqlAlchemyAccountRepository(session).close_account(account_id)
                except Exception:  # noqa: BLE001 — cleanup nunca tira el test
                    pass
                await session.commit()

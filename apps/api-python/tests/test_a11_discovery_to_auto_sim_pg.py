"""V2.32 / A12 — CERTIFICACIÓN A11 end-to-end: DISCOVERY → SHADOW → SIM → VIGILANCIA.

Test definitivo del ciclo autónomo sobre PostgreSQL real, sin humano, sin UI y sin
llamar manualmente a ``run_tick`` fuera del runtime:

    ESTUDIO → DISCOVERY → LAB → TOP3 → COACH → FINALISTA → SHADOW
            → PROMOTION → ACTIVE → SIGNAL → SIM BUY → FILL → LEDGER → VIGILANCE

Certifica además los dos cierres de V2.32:

1. **Shadow real**: la promoción exige evidencia ejecutada (``StrategyShadowValidation``
   persistida); sin barras de shadow el ciclo NO promociona (fail-closed).
2. **Atribución tras crash**: un cierre de una posición readoptada conserva
   ``strategy_version_id`` en el ledger (antes quedaba en NULL).

Honestidad (patrón del repo): sin PostgreSQL real hace skip salvo que
``AUTO_ORCHESTRATOR_PG_REQUIRED=1`` (job ``lifecycle-pg``), donde un skip es fallo.
NUNCA abre el bridge LIVE.
"""

from __future__ import annotations

import asyncio
import math
import os
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

_DOTENV = Path(__file__).resolve().parents[3] / ".env"
_REQUIRED_ENV = "AUTO_ORCHESTRATOR_PG_REQUIRED"

pytestmark = pytest.mark.asyncio


def _require_or_skip(exc: Exception) -> None:
    if os.environ.get(_REQUIRED_ENV) == "1":
        raise AssertionError(f"A11 E2E PG requerido pero no disponible: {exc}") from exc
    pytest.skip(f"PostgreSQL/Alembic (A11 E2E) no disponible: {exc}")


@pytest_asyncio.fixture
async def a11_factory() -> async_sessionmaker[AsyncSession]:
    from dotenv import load_dotenv

    load_dotenv(_DOTENV, override=False)
    from bolsa_infrastructure.config import get_settings
    from bolsa_infrastructure.database.migrations import ensure_migrated
    from bolsa_infrastructure.database.session import create_engine, create_session_factory

    get_settings.cache_clear()
    settings = get_settings()
    try:
        await asyncio.to_thread(ensure_migrated)  # auto a head (033).
        engine = create_engine(settings)
    except Exception as exc:  # noqa: BLE001 — gate honesto por env.
        _require_or_skip(exc)
        raise
    factory = create_session_factory(engine)
    try:
        yield factory
    finally:
        await engine.dispose()


# ── V2.88.17.1/W4.1 — el id del certifier NO se sortea (barra anclada) ─────────────
#
# El venue SIM deriva TODO su ruido de ``sim_hash(seed, instrument_id, side, ...)``, con el
# ``seed`` anclado a la BARRA desde ``V2.88.16`` (``W3``):
# ``fill_seed(bar_tick(moment, timeframe), symbol)``. Mientras el id del instrumento lo
# sortee el test (``uuid4``), un porcentaje de ejecuciones acaba con ``fills=()`` en TODA la
# barra; y como el seed es CONSTANTE dentro de ella, el bucle de 12 ticks re-sortea el MISMO
# desenlace ⇒ rojo espurio, **sin defecto de producto** (el motor hizo lo correcto: no
# inventó un fill que el venue no dio). Medido sobre una REJILLA determinista de 20 000 ids
# ``inst-a11-<uuid4hex10>`` equiespaciados en el espacio de 40 bits (reproducible byte a
# byte, ver evidencia ``v2.88.17.1``): **12,30 %** (2 460/20 000) no llenan la pata BUY en
# la barra corriente y **1,59 %** (319/20 000) no llenan en ninguna de las dos barras. Los
# motivos NO son solo canales noisy: **52,0 %** de esos ids quedan en ``submitted``/``ok``
# (el corte de parciales no deja ninguna trancha) y el **48,0 %** restante son canales
# terminales (``noise_timeout`` 21,1 %, ``noise_unavailable`` 9,3 %, ``noise_reject`` 8,1 %,
# ``noise_market_closed`` 4,1 %, ``noise_unknown`` 3,4 %, ``noise_reconnect`` 1,2 %,
# ``noise_duplicate`` 0,8 %) ⇒ la barrida de abajo exige ``fills`` NO vacío, sin clasificar
# el motivo. Resuelve en **≤ 8 sorteos** (p99 = 4) frente al tope declarado de
# ``_A11_FILL_DRAWS = 64``. Es el MISMO patrón que ya declaran
# ``test_a9_scheduler_process_pg_zero_human._filling_instrument_id`` y
# ``test_golden_day_v2_process_pg._filling_instrument_id`` (el rebaseline de ``W3`` pasó
# por 8 arneses y este quedó fuera).
_A11_INSTRUMENT_PREFIX = "inst-a11-"
_A11_FILL_CHUNKS = 4  # = ``_FILL_CHUNKS`` del worker (mismo schedule de parciales).
_A11_LOT_QTY = Decimal("100")
_A11_FILL_DRAWS = 64
#: H1 — ``preset_key`` que declaran las candidatas de DISCOVERY de este certifier.
#:
#: Es DISTINTO del nombre de familia (``sma_crossover``) A PROPÓSITO: así la aserción del
#: sello durable demuestra que el motor propaga la identidad EXACTA declarada y NO la
#: sustituye por el nombre de familia (la fabricación que ``v2.88.108`` eliminó). Espeja el
#: contrato real de discovery, que sella ``preset_key`` desde el ``presetKey`` de la definición.
_A11_CERT_PRESET = "a11_cert_preset"


def _bar_ticks() -> tuple[int, ...]:
    """Barras que un run de reloj REAL puede atravesar: la de ahora y la siguiente.

    Mismo ancla temporal que el motor (``fill_seed``/``bar_tick`` sobre la barra D1): el id
    elegido llena en las DOS, así que un cruce de medianoche UTC no es un rojo espurio.
    """
    from bolsa_application.closed_bars import bar_tick

    now = datetime.now(UTC)
    return (bar_tick(now, "1d"), bar_tick(now + timedelta(days=1), "1d"))


def _buy_fills(instrument_id: str, tick: int) -> bool:
    """¿La cola SIM llena la pata BUY de este id en esta barra? (puro: sin BD ni proceso)."""
    from bolsa_application.simulated_broker import fill_seed, simulated_fill_schedule

    return bool(
        simulated_fill_schedule(
            instrument_id=instrument_id,
            side="buy",
            quantity=_A11_LOT_QTY,
            venue_order_id=f"probe-buy-{instrument_id}-{tick}",
            seed=fill_seed(tick, instrument_id),
            fill_chunks=_A11_FILL_CHUNKS,
            base_mid=100.0,
        ).fills
    )


def _filling_instrument_id() -> str:
    """Id FRESCO por run que la cola SIM llena en BUY en la barra (y en la siguiente).

    Barrida pura y determinista, con el MISMO ancla temporal que el motor. El id sigue
    siendo único por ejecución (el certifier necesita un instrumento NUEVO cada vez: recorre
    DISCOVERY → SHADOW → PROMOCIÓN desde cero), pero deja de ser un sorteo del venue. Si
    ninguno de los ``_A11_FILL_DRAWS`` candidatos llenara, el test falla con diagnóstico
    propio en vez de dejar el rojo al azar.
    """
    for _ in range(_A11_FILL_DRAWS):
        candidate = f"{_A11_INSTRUMENT_PREFIX}{uuid.uuid4().hex[:10]}"
        if all(_buy_fills(candidate, tick) for tick in _bar_ticks()):
            return candidate
    raise AssertionError(
        f"ningún id {_A11_INSTRUMENT_PREFIX}<uuid4hex10> llena en BUY en "
        f"{_A11_FILL_DRAWS} sorteos; revisar los umbrales de draw_queue_noise o la "
        "familia de ids del certifier"
    )


async def _seed_instrument_with_bars(
    session: AsyncSession, instrument_id: str, *, tail_entry_signal: bool = True
) -> None:
    """Instrumento con 700 barras: oscilación periódica limpia (sin deriva).

    V2.32.1 (auditoría P1-02): se siembran más barras que la ventana del LAB para que
    exista un hold-out estricto real, y la oscilación genera cruces de SMA rentables en
    la ventana del LAB (una serie monótona no produce cruces y el campeón in-sample
    puntúa 0 ⇒ el gate ``backtest`` nunca aprobaría y el E2E quedaría en
    ``sin_evidencia_top3``).

    RD-1/P1 (auditoría LAB 2026-11-16): la serie debe **ganar en neto** y **batir al
    buy & hold del mismo modelo de costes**. Una tendencia alcista pura hace que el
    benchmark gane al cruce de medias (el E2E quedaba bloqueado por ``no_bate_benchmark``);
    por eso la oscilación manda y la deriva es cero: el benchmark se queda plano mientras
    el cruce captura cada ciclo. Amplitud 3 sobre base 10 (rango 7–13) con periodo 20
    barras: holgura suficiente frente a los 32 bps de ida y vuelta de ``REFERENCE_COSTS``.

    V2.88.84: ``tail_entry_signal=False`` siembra la MISMA serie sin el declive final ni
    el salto vertical de la última barra. El certifier positivo los necesita para forzar
    ``entry_long`` de la ACTIVE en el SIM; el caso negativo (sin provider de barras
    shadow) **no** tiene frontera de hold-out —``_lab_end_timestamp`` solo existe si hay
    provider— así que su LAB ve la serie COMPLETA y ese salto artificial (``+120``)
    caería dentro de la ventana del LAB, tumbando el ``walk_forward`` y dejando el ciclo
    en ``sin_evidencia_top3`` (nunca llegaría a la compuerta shadow que es lo que el caso
    negativo certifica).
    """
    from bolsa_infrastructure.database.models.tables import InstrumentRow, OhlcvBarRow
    from bolsa_infrastructure.ids import new_id
    from tests.support.fa_pit import healthy_statement_pack

    now = datetime.now(UTC)
    suffix = uuid.uuid4().hex[:8]
    session.add(
        InstrumentRow(
            id=instrument_id,
            symbol=f"A1{suffix.upper()}",
            yahoo_symbol=f"A1{suffix}.MC",
            name=f"A11 E2E {suffix}",
            exchange="MCE",
            country="ES",
            currency="EUR",
            type="stock",
            is_active=True,
            sector="Technology",
            profile_snapshot={
                "fundamentals": {"advUsd": 50_000_000.0, "fetchedAt": now.isoformat()},
                "statementPack": healthy_statement_pack(),
            },
            created_at=now,
            updated_at=now,
        )
    )
    total = 700
    base = Decimal("10.00")
    amplitude = 3.0
    period = 20.0
    for day in range(total):
        wave = Decimal(str(round(amplitude * math.sin(2 * math.pi * day / period), 4)))
        price = base + wave
        # Declive moderado en las ~25 barras previas a la última: deja la SMA rápida por
        # debajo de la lenta y un **salto vertical en la última barra** (×120) que
        # fuerza el cruce al alza justo en ella (``prev_fast <= prev_slow and fast >
        # slow``) para CUALQUIER par (rápida, lenta) del campeón ⇒ ``entry_long`` de la
        # ACTIVE (SIM BUY determinista, sin SKIPPED).
        dip_start = total - 25
        if tail_entry_signal and dip_start <= day <= total - 2:
            # Declive en valor absoluto (no acumulado sobre el nivel): con la oscilación
            # limpia y sin deriva, un declive mayor llevaría el precio a terreno negativo.
            price -= Decimal("0.15") * Decimal(day - dip_start + 1)
        if tail_entry_signal and day >= total - 1:
            price += Decimal("120.0")
        value = price.quantize(Decimal("0.0001"))
        session.add(
            OhlcvBarRow(
                id=new_id(),
                instrument_id=instrument_id,
                timeframe="1d",
                timestamp=now - timedelta(days=total - 1 - day),
                open=value,
                high=value + Decimal("0.10"),
                low=value - Decimal("0.10"),
                close=value,
                volume=1000,
                adj_close=value,
                source="yahoo",
                created_at=now,
            )
        )
    await session.commit()


def _make_shadow_bars_provider(factory: async_sessionmaker[AsyncSession]):
    """Barras reales de PG para el replay shadow (mismo contrato que el worker).

    V2.32.1 (auditoría P1-01): lee ``LAB_BAR_LIMIT_DEFAULT + shadow_window`` barras para
    que exista un hold-out estricto (el orquestador reserva las últimas al shadow).
    """
    from bolsa_api.background.auto_orchestrator_worker import LAB_BAR_LIMIT_DEFAULT

    window = 250

    async def _provider(instrument_id: str) -> tuple[object, ...]:
        from bolsa_api.api.dependencies import get_ohlcv_repository

        async with factory() as session:
            repo = get_ohlcv_repository(session)
            bars = await repo.get_bars(instrument_id, limit=LAB_BAR_LIMIT_DEFAULT + window)
            return tuple(bars or ())

    return _provider


def _make_real_lab_runner(factory: async_sessionmaker[AsyncSession]):
    """LAB real (``RunSmaGridOptimizeAndSave``) por sesión, como el worker."""
    from bolsa_api.api.dependencies import (
        get_cognitive_repository,
        get_hypothesis_belief_repository,
        get_instrument_repository,
        get_ohlcv_repository,
        get_optimization_run_repository,
        get_research_evidence_repository,
        get_research_trial_repository,
    )
    from bolsa_application.optimization_runs import RunSmaGridOptimizeAndSave
    from bolsa_application.optimize import RunSmaGridOptimize
    from bolsa_application.orchestrator_lab_runner import LabOptimizeRunner

    def _build(session: AsyncSession):
        return RunSmaGridOptimizeAndSave(
            RunSmaGridOptimize(
                get_instrument_repository(session),
                get_ohlcv_repository(session),
            ),
            get_optimization_run_repository(session),
            get_research_trial_repository(session),
            get_cognitive_repository(session),
            get_research_evidence_repository(session),
            get_hypothesis_belief_repository(session),
        )

    return LabOptimizeRunner(factory, _build)


def _make_discovery_runner():
    """Discovery determinista para el E2E (familias H0 que sí soportan CPCV/WFE).

    V2.32.1 (auditoría P1-02): el catálogo completo produce familias declarativas que
    el motor CPCV/WFE no soporta (gates ``robustness``/``walk_forward``/``oos``
    NOT_EVALUATED ⇒ nunca promocionan). Para que el E2E **certifique** el camino
    DISCOVERY → LAB → SHADOW → SIM con evidencia real, se descubre la familia H0
    ``sma_crossover`` con varios puntos de la rejilla (mismos candidatos que el
    search space, distinta semilla). El wiring (``discovery=...``) es el real.
    """
    from bolsa_domain.entities.strategy_lifecycle import StrategyCandidate

    # Cada candidata lleva la rejilla COMPLETA (varios periodos): el CPCV/CSCV necesita
    # múltiples estrategias para estimar PBO; una rejilla de un solo punto no produce
    # ``robustness``/``dsr`` y el Promotion Gate (todos los gates PASS) nunca aprobaría.
    grid = {"fast_periods": [10, 20, 30], "slow_periods": [50, 100, 150]}
    structural = {"cpcv_groups": 4, "walk_forward_folds": 3, "max_trials": 60}

    def _discover(instrument_id: str) -> tuple[object, ...]:
        return tuple(
            StrategyCandidate(
                id=f"disc-{instrument_id}-sma-{index}",
                instrument_id=instrument_id,
                strategy_family="sma_crossover",
                # H1: identidad EXACTA declarada por la candidata (distinta del nombre de
                # familia): es la que el lifecycle debe propagar hasta la ACTIVA y el ciclo.
                preset_key=_A11_CERT_PRESET,
                params={**structural, **grid, "seed": index},
            )
            for index in range(3)
        )

    return _discover


class _SessionScopedStore:
    """Store que abre una sesión por operación (mismo patrón que el worker real)."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    def __getattr__(self, name: str):
        async def _call(*args, **kwargs):
            from bolsa_application.strategy_lifecycle_store import (
                PostgresStrategyLifecycleStore,
            )

            async with self._factory() as session:
                store = PostgresStrategyLifecycleStore(session)
                return await getattr(store, name)(*args, **kwargs)

        return _call


async def _build_active_decider(factory: async_sessionmaker[AsyncSession], instrument_id: str):
    """Decisor real de la estrategia ACTIVE (señal propia o HOLD, V2.31/A11)."""
    from bolsa_api.api.dependencies import get_ohlcv_repository
    from bolsa_application.active_strategy_signal_evaluator import make_active_strategy_decider
    from bolsa_application.strategy_lifecycle_store import PostgresStrategyLifecycleStore

    async with factory() as session:
        store = PostgresStrategyLifecycleStore(session)
        record = await store.get_active(instrument_id=instrument_id)
        if record is None:
            return None, None
        repo = get_ohlcv_repository(session)
        bars = await repo.get_bars(instrument_id, limit=400)
        by_symbol = {instrument_id: tuple(bars or ())}
        decider = make_active_strategy_decider(
            active=record.active,
            watch=(instrument_id,),
            bars_by_symbol=by_symbol.__getitem__,
            lot_qty=100.0,
        )
        return record, decider


async def test_a11_discovery_to_auto_sim_pg(
    a11_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ciclo A11 completo: descubre, valida en shadow, promociona, opera y vigila."""
    from bolsa_api.background.auto_simulation_worker import (
        AutoSimRuntime,
        AutoSimulationWorker,
    )
    from bolsa_application.auto_orchestrator import AutoOrchestrator, OrchestratorDeps
    from bolsa_application.strategy_lifecycle_store import (
        PostgresStrategyLifecycleStore,
    )
    from bolsa_application.strategy_shadow_phase import ShadowReplayConfig
    from bolsa_domain.entities.strategy_lifecycle import ShadowPolicy
    from bolsa_infrastructure.database.models.tables import (
        StrategyShadowValidationRow,
        StrategyVersionRow,
    )

    instrument_id = _filling_instrument_id()
    account_id: str | None = None
    engine_id = f"auto-a11-{uuid.uuid4().hex[:10]}"
    monkeypatch.setenv("AUTO_ENGINE_SIMULATED_VENUE", "simulated")
    monkeypatch.setenv("AUTO_ENGINE_SIMULATED_WATCH", instrument_id)
    monkeypatch.setenv("AUTO_SIMULATION_WORKER_ENABLED", "1")

    try:
        async with a11_factory() as session:
            await _seed_instrument_with_bars(session, instrument_id)
            from bolsa_infrastructure.database.repositories.account_repository import (
                SqlAlchemyAccountRepository,
            )

            scope = await SqlAlchemyAccountRepository(session).create_simulated_account(
                name=f"A11-CERT-{uuid.uuid4().hex[:8]}",
                initial_deposit=100_000.0,
            )
            await session.commit()
            account_id = scope.account.id

        # --- Orquestador real: DISCOVERY + LAB + SHADOW (evidencia ejecutada) --------
        # S2: el fixture sintético produce 4 operaciones cerradas, así que se declara el
        # mínimo de muestra del EdgeReport (≥3). A11 certifica la cadena discovery→AUTO,
        # no la calibración; OOS/WFE/PBO/DSR/drawdown quedan en los defaults de producción.
        from bolsa_application.strategy_lab_phase import LabThresholds

        orchestrator = AutoOrchestrator(
            OrchestratorDeps(
                store=_SessionScopedStore(a11_factory),
                run_optimize=_make_real_lab_runner(a11_factory),
                discovery=_make_discovery_runner(),
                lab_thresholds=LabThresholds(min_trades=3),
                shadow_bars=_make_shadow_bars_provider(a11_factory),
                shadow_policy=ShadowPolicy(min_closed_round_trips=1, min_return_pct=-100.0),
                # V2.32.1 (P1-01) + H1: hold-out estricto respecto al LAB (invariante:
                # la ruta de promoción lo fuerza siempre).
                shadow_config=ShadowReplayConfig(window_bars=250, min_bars=30),
                max_candidates=6,
            )
        )
        result = await orchestrator.run_cycle(
            instrument_id=instrument_id,
            data_snapshot_id="a11-e2e",
            run_id="a11-e2e",
        )

        # El ciclo llegó hasta el final del embudo con la estrategia ACTIVA.
        assert result.status == "active", result
        assert result.candidates > 1, f"discovery debe producir >1 candidata: {result}"
        assert result.active_version_id, result

        # Evidencia shadow REAL persistida para la versión activa.
        async with a11_factory() as session:
            store = PostgresStrategyLifecycleStore(session)
            shadows = await store.list_shadow_results(result.active_version_id)
            assert shadows, "la promoción exige evidencia shadow persistida"
            assert any(s.passed for s in shadows), shadows
            assert shadows[-1].trades > 0, "el shadow debe ejecutar operaciones reales"
            # V2.32.1 (P1-01/P2-03): hold-out estricto + fingerprint reproducible.
            evidence = shadows[-1]
            assert evidence.lab_end, "la evidencia debe registrar la frontera del LAB"
            assert evidence.shadow_start and evidence.shadow_start > evidence.lab_end, (
                "el hold-out shadow debe empezar ESTRICTAMENTE después del LAB"
            )
            assert evidence.bars_hash, "el fingerprint del dataset debe persistirse"
            assert evidence.round_trips > 0, "deben registrarse operaciones cerradas"
            active = await store.get_active(instrument_id=instrument_id)
            assert active is not None
            assert active.active.shadow_validated is True
            assert active.active.shadow_validation_id, "enlace auditable a la evidencia"

        # --- SIM: la ACTIVE opera su propia señal; fill atribuido a la versión -------
        record, decider = await _build_active_decider(a11_factory, instrument_id)
        assert record is not None and decider is not None
        version_id = record.active.version_id

        worker = AutoSimulationWorker(
            decider=decider,
            engine_id=engine_id,
            account_id=account_id,
        )
        runtime = AutoSimRuntime(
            a11_factory,
            worker=worker,
            engine_id=engine_id,
            account_id=account_id,
        )
        # V2.32.1 (auditoría P1-02): dataset determinista (cierre alcista sembrado) ⇒ la
        # señal de la ACTIVE debe abrir. Un no-fill es un FALLO duro, nunca SKIPPED: un
        # test de certificación financiera no puede terminar en verde sin certificar.
        report = None
        for _ in range(12):
            report = await runtime.run_tick()
            if worker._open.get(instrument_id, Decimal("0")) > 0:
                break
        assert report is not None
        assert worker._open.get(instrument_id, Decimal("0")) > 0, (
            "la ACTIVE debía abrir posición en el dataset determinista (sin SKIPPED) "
            f"gate={worker._last_gate_reason} fa={worker._v2_fa_gates} report={report}"
        )

        # Atribución del fill de apertura a la versión promocionada.
        from bolsa_application.sim_durable_store import (
            PostgresSimFillFinanceContextStore,
        )

        async with a11_factory() as session:
            ctx_store = PostgresSimFillFinanceContextStore(session)
            fills = await ctx_store.list_for_strategy_version(version_id)
            assert fills, "el fill SIM debe atribuirse a la versión ACTIVE"

        # ── H1 — identidad EXACTA propagada por el lifecycle REAL (§6) ─────────────
        #
        # La identidad declarada por DISCOVERY (``a11_cert_preset``, DISTINTA del nombre de
        # familia ``sma_crossover``) debe propagarse candidata→versión→ACTIVA sin sustituirse
        # por el nombre de familia (la fabricación que ``v2.88.108`` eliminó). Es la mitad de
        # H1 que este E2E prueba sobre el ciclo REAL DISCOVERY→PROMOTION→ACTIVE; el SELLO
        # durable del ``preset_key`` en el spine/monitor lo certifica el camino V2 real en
        # ``test_auto_v2_durable_pg.py``.
        assert record.active.preset_key == _A11_CERT_PRESET, (
            "el lifecycle debe propagar el ``preset_key`` EXACTO de la candidata hasta la "
            f"ACTIVA (esperado={_A11_CERT_PRESET!r}, real={record.active.preset_key!r})"
        )

        # --- Crash/restart: readopción conserva la atribución de la versión ---------
        # P7: el proceso anterior se apaga ORDENADAMENTE y suelta el lease; el nuevo
        # conduce y readopta del espejo durable (la RAM del primero ya no existe).
        await runtime.close()
        worker2 = AutoSimulationWorker(
            decider=decider,
            engine_id=engine_id,
            account_id=account_id,
        )
        runtime2 = AutoSimRuntime(
            a11_factory,
            worker=worker2,
            engine_id=engine_id,
            account_id=account_id,
        )
        await runtime2.run_tick()  # dispara readopt_positions en el camino durable
        assert worker2._open.get(instrument_id, Decimal("0")) > 0, "readopta posición"
        assert worker2._position_version.get(instrument_id) == version_id, (
            "la atribución de la versión debe sobrevivir al crash/readopt"
        )

        # --- Vigilancia: snapshot por versión (no por cuenta) -----------------------
        watch = await orchestrator.watch_active(
            instrument_id=instrument_id,
            as_of="a11-e2e-post",
        )
        assert watch.status in {"active", "degraded"}, watch
        assert watch.active_version_id == version_id

        # La fila de versión existe y es finalista (evidencia del embudo).
        async with a11_factory() as session:
            version_row = (
                await session.execute(
                    select(StrategyVersionRow).where(StrategyVersionRow.id == version_id)
                )
            ).scalar_one_or_none()
            assert version_row is not None

        # LIVE bridge posts = 0 (nunca se publica a un venue real).
        from bolsa_infrastructure.database.models.tables import ExecutionEventRow

        async with a11_factory() as session:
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

        # Limpieza de la evidencia shadow del test (no contaminar otros ciclos).
        async with a11_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(StrategyShadowValidationRow).where(
                            StrategyShadowValidationRow.version_id == version_id
                        )
                    )
                )
                .scalars()
                .all()
            )
            for row in rows:
                await session.delete(row)
            await session.commit()
    finally:
        # Teardown del instrumento sintético y sus barras. Sin esto la BD acumulaba
        # decenas de `inst-a11-*` con 700 barras cada uno, y `_seed_instrument_with_bars`
        # reventaba con UniqueViolation al re-sembrar (rompiendo suites sin relación).
        await _purge_synthetic_instrument(a11_factory, instrument_id)


async def test_a11_instrument_id_comes_from_a_fill_sweep() -> None:
    """El id del certifier NO depende del sorteo del venue (seed anclado a la barra).

    Guarda PURA (sin PG, sin proceso) del contrato que arregla el rojo espurio de
    ``v2.88.17-beta``: el instrumento del E2E se elige por una barrida que exige que la
    pata BUY llene en la barra del run. Sin la barrida, el id vuelve a sortearse y ~12,3 %
    de las ejecuciones no abren posición (con el seed constante dentro de la barra, el
    reintento intra-barra re-sortea el mismo desenlace).
    """
    instrument_id = _filling_instrument_id()
    for tick in _bar_ticks():
        assert _buy_fills(instrument_id, tick), (
            f"el id elegido ({instrument_id}) no llena en BUY en la barra {tick}: el "
            "certifier A11 volvería a ser un sorteo del venue"
        )


async def _purge_synthetic_instrument(
    factory: async_sessionmaker[AsyncSession], instrument_id: str
) -> None:
    """Borra el instrumento sintético del test y todo su grafo (barras incluidas)."""
    from sqlalchemy import text

    if not instrument_id:
        return
    async with factory() as session:
        # Barras primero (FK a instruments).
        await session.execute(
            text("DELETE FROM ohlcv_bars WHERE instrument_id = :iid"), {"iid": instrument_id}
        )
        await session.execute(
            text("DELETE FROM instruments WHERE id = :iid"), {"iid": instrument_id}
        )
        await session.commit()


async def test_a11_promotion_requires_shadow_evidence_pg(
    a11_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Sin provider de barras shadow no hay evidencia ⇒ el gate NO promociona."""
    from bolsa_application.auto_orchestrator import AutoOrchestrator, OrchestratorDeps
    from bolsa_application.strategy_lab_phase import LabThresholds

    instrument_id = f"inst-a11n-{uuid.uuid4().hex[:10]}"
    try:
        async with a11_factory() as session:
            # V2.88.84: sin provider shadow no hay frontera de hold-out ⇒ el LAB ve la
            # serie completa; se siembra sin el salto artificial de la última barra.
            await _seed_instrument_with_bars(session, instrument_id, tail_entry_signal=False)

        orchestrator = AutoOrchestrator(
            OrchestratorDeps(
                store=_SessionScopedStore(a11_factory),
                run_optimize=_make_real_lab_runner(a11_factory),
                discovery=_make_discovery_runner(),
                shadow_bars=None,  # sin evidencia shadow disponible
                # El fixture sintético no está calibrado para el mínimo de muestra de
                # producción (S2, ``min_trades=30``): este caso certifica la compuerta
                # shadow, no la severidad del LAB. Mismo criterio explícito que el caso
                # positivo y que A13.
                lab_thresholds=LabThresholds(min_trades=3),
                max_candidates=6,
            )
        )
        result = await orchestrator.run_cycle(
            instrument_id=instrument_id,
            data_snapshot_id="a11-e2e-negative",
            run_id="a11-e2e-negative",
        )
        assert result.status == "no_promocionada", result
        assert any("shadow_validation_requerida" in r for r in result.reasons), result.reasons
    except Exception:
        raise

"""Proceso separado de workers programados — fuera del `lifespan` de FastAPI (D3).

P0.4: los workers/schedulers/crons vivían embebidos en ``main.lifespan``; con
``uvicorn --workers N`` se duplicaban (una copia por worker del servicio HTTP).
D3 los mueve a **un proceso dedicado** que ejecuta los mismos loops (basados en
los ``start_*`` de ``bolsa_api.background``, que ya gestionan su gate de
configuración), de modo que haya exactamente una instancia de cada cron.

Ejecución:
    python -m bolsa_api.workers.scheduler_worker

R12-SCHED / R-8C.2: este proceso es **solo crons periódicos**. Nunca arranca
scan/optimize. Autoridad de colas:

- ``SCAN_QUEUE_BACKEND=arq`` → ``arq_worker``
- postgres / redis / otros backends no-ARQ → ``queue_poll_worker``
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bolsa_api.background.alert_delivery_worker import start_alert_delivery_worker
from bolsa_api.background.auto_ops_job_worker import start_auto_ops_job_worker
from bolsa_api.background.auto_orchestrator_worker import start_auto_orchestrator
from bolsa_api.background.auto_simulation_worker import (
    EngineIdentityMissingError,
    start_auto_sim_worker,
)
from bolsa_api.background.auto_sync_worker import start_auto_sync_worker
from bolsa_api.background.core_r_cron_worker import start_core_r_cron_worker
from bolsa_api.background.custody_job_worker import start_custody_job_worker
from bolsa_api.background.daily_alert_evaluator import start_daily_alert_evaluator
from bolsa_api.background.dia_d_as_run_scheduler import (
    start_dia_d_as_run_scheduler,
)
from bolsa_api.background.dia_d_sim_run_worker import start_dia_d_sim_run_worker
from bolsa_api.background.estudio_eod_opinion_worker import start_estudio_eod_opinion_worker
from bolsa_api.background.execution_event_reaper_worker import (
    start_execution_event_reaper_worker,
)
from bolsa_api.background.fa_weekly_worker import start_fa_weekly_worker
from bolsa_api.background.index_subscribe_worker import start_index_subscribe_worker
from bolsa_api.background.lifecycle_outbox_worker import start_lifecycle_outbox_worker
from bolsa_api.background.live_order_recovery_worker import (
    start_live_order_recovery_worker,
)
from bolsa_api.background.opportunity_daily_scan_worker import (
    start_opportunity_daily_scan_worker,
)
from bolsa_api.background.paper_auto_engine_worker import start_paper_auto_engine_worker
from bolsa_api.background.paper_evidence_snapshot_worker import (
    start_paper_evidence_snapshot_worker,
)
from bolsa_api.background.scan_queue_health import start_scan_queue_health_worker
from bolsa_api.background.signal_alert_evaluator import start_signal_alert_evaluator
from bolsa_api.background.strategy_verification_scheduler import (
    start_strategy_verification_scheduler,
)
from bolsa_api.background.tracker_schedule_worker import start_tracker_schedule_worker
from bolsa_api.background.window_day_watch_worker import start_window_day_watch
from bolsa_api.logging_redact import install_log_redact
from bolsa_api.process_heartbeat import (
    HEARTBEAT_INTERVAL_SECONDS,
    write_process_heartbeat,
)
from bolsa_infrastructure.config import get_settings
from bolsa_infrastructure.database.migrations import database_bootstrap
from bolsa_infrastructure.database.session import create_engine, create_session_factory

logger = logging.getLogger(__name__)


def _event_loop_starters() -> list[Any]:
    # Workers periódicos que gestionan su propio gate de configuración.
    return [
        start_daily_alert_evaluator,
        start_signal_alert_evaluator,
        # v2.88.137 (AUDITORIA3): drena el OUTBOX de alertas (reintentos + DEAD_LETTER).
        start_alert_delivery_worker,
        start_tracker_schedule_worker,
        start_fa_weekly_worker,
        start_core_r_cron_worker,
        start_custody_job_worker,
        start_estudio_eod_opinion_worker,
        # ADR-049 — encolado diario del DÍA-D as-run (investigación). OFF por defecto:
        # el starter no arranca con DIA_D_AS_RUN_SCHEDULED=0 y no toca el motor.
        start_dia_d_as_run_scheduler,
        # ADR-050 — verificación PERIÓDICA de estrategia (épocas no solapadas). OFF por
        # defecto: con STRATEGY_VERIFICATION_ENABLED=0 no abre sesión ni encola nada.
        start_strategy_verification_scheduler,
        # v2.89 — ejecuta la cola durable ``auto_ops_jobs`` (estudio_daily · dia_d_replay).
        # El encolado diario sale de ESTUDIO_EOD_OPINION (arriba); la UI encola manual.
        start_auto_ops_job_worker,
        # ADR-056 S3 — runs Sim Walk async. OFF por defecto.
        start_dia_d_sim_run_worker,
        start_opportunity_daily_scan_worker,
        start_auto_sync_worker,
        start_index_subscribe_worker,
        start_lifecycle_outbox_worker,
        start_live_order_recovery_worker,
        # V2.21/A8 (M2): reaper autónomo de APPLYING stale (solo tras fencing M1).
        start_execution_event_reaper_worker,
        # V2.21/A8 (M4): AUTO Engine continuo SAFE/dry (nunca ejecuta por sí).
        start_paper_auto_engine_worker,
        # Frente B (ADR-046): driver periódico de la foto durable PAPER
        # (``auto_paper_evidence_snapshot``, idempotente por cuenta y día).
        start_paper_evidence_snapshot_worker,
        # V2.22/A9 (M5): AUTO bucle continuo SIM-ONLY (env-gated, default OFF).
        start_auto_sim_worker,
        # V2.26/A10: orquestador del Strategy Lifecycle (env-gated, default OFF,
        # SIM-only). Promociona solo por Promotion Gate + shadow.
        start_auto_orchestrator,
        # v2.88.140: vigía diario de la ventana PAPER (alerta de "día perdido"),
        # ON por defecto. Read-only sobre el ledger del runner; no toca la ventana.
        start_window_day_watch,
        # DS-1 (auditoría 2.88.179): vigía periódico de ``scan_jobs``. Declara la autoridad de
        # la cola Y recupera los ``processing`` huérfanos que bloqueaban el dedupe del scan
        # diario. Antes se miraba una sola vez, al arrancar. NO drena la cola (R12-SCHED).
        start_scan_queue_health_worker,
    ]


def _start_workers(
    starters: list[Any],
    session_factory: async_sessionmaker[AsyncSession],
) -> list[asyncio.Task[None]]:
    """Arranca los starters y devuelve los tasks vivos.

    R-4 (verificación 2026-10-26 §8): una composición durable de AUTO sin
    ``AUTO_ENGINE_SIM_ENGINE_ID`` es un fallo REAL del motor AUTO, pero no debe tumbar el
    resto del scheduler (alertas, custodia, orquestador…). El fallo se registra con su
    mensaje accionable y AUTO queda deshabilitado en ESTE proceso; los demás starters
    siguen arrancando. Cualquier otra excepción se propaga.
    """
    tasks: list[asyncio.Task[None]] = []
    for starter in starters:
        try:
            task = starter(session_factory)
        except EngineIdentityMissingError as exc:
            logger.error(
                "AUTO SIM no arranca en este proceso (identidad de motor): %s", exc
            )
            continue
        if task is not None:
            tasks.append(task)
    return tasks


async def _run_scheduler(
    session_factory: async_sessionmaker[AsyncSession],
    engine: AsyncEngine,
) -> None:
    # F3b + F3a (P1.2) + R-8A/P0-A: migraciones Alembic + migración de datos de
    # cuentas UNA vez al arranque, serializadas con el resto de procesos (workers
    # FastAPI con --workers N) mediante advisory lock, fuera del path de petición.
    await database_bootstrap(engine=engine, session_factory=session_factory)

    # T-1 / DS-1: este proceso NO drena ``scan_jobs`` (R12-SCHED, una autoridad por
    # concern). El vigía de cola (starter ``start_scan_queue_health_worker``) declara quién
    # lo hace, avisa con motivo accionable si hay atasco y recupera los ``processing``
    # huérfanos en CADA ciclo, no solo al arrancar.

    tasks = _start_workers(_event_loop_starters(), session_factory)
    dia_d_running = any(task.get_name() == "dia_d_sim_run_worker" for task in tasks)

    async def _heartbeat_loop() -> None:
        settings = get_settings()
        while True:
            write_process_heartbeat(
                "scheduler",
                {
                    "diaDWorkerEnabled": bool(settings.dia_d_sim_run_worker_enabled),
                    "diaDWorkerRunning": dia_d_running,
                    "autoWorkerEnabled": bool(
                        __import__(
                            "bolsa_api.auto_runtime", fromlist=["auto_runtime_snapshot"]
                        ).auto_runtime_snapshot()["workerEnabled"]
                    ),
                },
            )
            await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)

    tasks.append(asyncio.create_task(_heartbeat_loop(), name="scheduler_heartbeat"))

    if not tasks:
        logger.warning(
            "Ningún worker programado activo en este proceso — revisa los flags "
            "(TRACKER_SCHEDULE_ENABLED, FA_WEEKLY_CRON_ENABLED, CORE_R_CRON_ENABLED, …)"
        )

    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # pragma: no cover — Windows
            pass

    await stop.wait()
    logger.info("Señal de parada recibida — cancelando workers…")
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await engine.dispose()


def run() -> None:
    logging.basicConfig(level=logging.INFO)
    # F6/G6: este proceso emite por logging.getLogger(__name__); sin instalar el
    # filtro aquí, sus logs saldrían sin redactar (el filtro de logger de main.py
    # no cubre este proceso).
    install_log_redact()
    settings = get_settings()
    engine: AsyncEngine = create_engine(settings)
    session_factory = create_session_factory(engine)

    # En Windows, asyncio.run() usa ProactorEventLoop por defecto, incompatible
    # con psycopg async. Forzar SelectorEventLoop (mismo motivo que win_loop.py,
    # que uvicorn usa en run_dev.py). Ver https://sqlalche.me/e/20/rvf5
    loop: asyncio.AbstractEventLoop
    if sys.platform == "win32":
        loop = asyncio.SelectorEventLoop()
    else:
        loop = asyncio.new_event_loop()

    logger.info("Scheduler worker iniciado (crons only; R12-SCHED)")
    try:
        with asyncio.Runner(loop_factory=lambda: loop) as runner:
            runner.run(_run_scheduler(session_factory, engine))
    finally:
        logger.info("Scheduler worker detenido")


if __name__ == "__main__":
    run()

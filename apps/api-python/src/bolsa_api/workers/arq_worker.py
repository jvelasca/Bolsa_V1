"""RD-2/3b — worker Arq para scan jobs y optimization runs."""

from __future__ import annotations

import logging
from typing import Any

from arq.worker import Worker
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bolsa_api.api.dependencies import (
    get_process_optimization_run_use_case,
    get_process_scan_job_use_case,
)
from bolsa_api.logging_redact import install_log_redact
from bolsa_api.process_heartbeat import write_process_heartbeat
from bolsa_infrastructure.config import get_settings
from bolsa_infrastructure.database.session import create_engine, create_session_factory
from bolsa_infrastructure.queue.scan_job_arq import redis_settings_from_url

logger = logging.getLogger(__name__)


async def process_scan_job(ctx: dict[str, Any], job_id: str) -> dict[str, Any]:
    from bolsa_api.background.scan_job_lease import (
        start_scan_job_lease_heartbeat,
        stop_scan_job_lease_heartbeat,
    )

    session_factory: async_sessionmaker[AsyncSession] = ctx["session_factory"]
    async with session_factory() as session:
        processor = get_process_scan_job_use_case(session)
        # DS-1: mismo contrato que el poller inline — el latido vive mientras el job está
        # reclamado y se cancela antes del commit de la sesión del job.
        lease_task = None

        def _on_claimed(job: Any) -> None:
            nonlocal lease_task
            lease_task = start_scan_job_lease_heartbeat(session_factory, job.id)

        try:
            result = await processor.execute(job_id, on_claimed=_on_claimed)
        finally:
            await stop_scan_job_lease_heartbeat(lease_task)
        await session.commit()

    if result.processed and result.job_id:
        level = logging.INFO if result.status == "completed" else logging.WARNING
        logger.log(
            level,
            "Arq scan job %s → %s%s",
            result.job_id,
            result.status,
            f" ({result.error})" if result.error else "",
        )

    return {
        "processed": result.processed,
        "jobId": result.job_id,
        "status": result.status,
        "error": result.error,
    }


async def process_optimization_job(ctx: dict[str, Any], run_id: str) -> dict[str, Any]:
    session_factory: async_sessionmaker[AsyncSession] = ctx["session_factory"]
    async with session_factory() as session:
        processor = get_process_optimization_run_use_case(session)
        result = await processor.execute(run_id)
        await session.commit()

    if result.processed and result.run_id:
        level = logging.INFO if result.status == "completed" else logging.WARNING
        logger.log(
            level,
            "Arq optimization run %s → %s%s",
            result.run_id,
            result.status,
            f" ({result.error})" if result.error else "",
        )

    return {
        "processed": result.processed,
        "runId": result.run_id,
        "status": result.status,
        "error": result.error,
    }


async def on_startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    engine: AsyncEngine = create_engine(settings)
    ctx["engine"] = engine
    ctx["session_factory"] = create_session_factory(engine)
    from bolsa_infrastructure.queue.worker_heartbeat import touch_arq_heartbeat

    await touch_arq_heartbeat()
    write_process_heartbeat("queue", {"backend": "arq", "alive": True})
    logger.info(
        "Worker Arq research jobs iniciado (scan + optimize, max_jobs=%s)",
        settings.scan_arq_max_jobs,
    )


async def after_job_end(ctx: dict[str, Any]) -> None:
    """OR-Obs: refresca heartbeat tras cada job."""
    from bolsa_infrastructure.queue.worker_heartbeat import touch_arq_heartbeat

    await touch_arq_heartbeat()
    write_process_heartbeat("queue", {"backend": "arq", "alive": True})


async def on_shutdown(ctx: dict[str, Any]) -> None:
    engine: AsyncEngine | None = ctx.get("engine")
    if engine is not None:
        await engine.dispose()
    logger.info("Worker Arq research jobs detenido")


def run() -> None:
    # F6/G6: arq no configura logging por sí mismo; este proceso emite por
    # logging.getLogger(__name__), así que instala el filtro antes de arrancar.
    install_log_redact()
    settings = get_settings()
    worker = Worker(
        functions=[process_scan_job, process_optimization_job],
        redis_settings=redis_settings_from_url(settings.redis_url),
        on_startup=on_startup,
        on_shutdown=on_shutdown,
        after_job_end=after_job_end,
        max_jobs=settings.scan_arq_max_jobs,
        job_timeout=settings.scan_arq_job_timeout_seconds,
    )
    worker.run()


if __name__ == "__main__":
    run()

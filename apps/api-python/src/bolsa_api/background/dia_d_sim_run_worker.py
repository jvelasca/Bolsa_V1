"""Worker — runs async del Sim Walk (``dia_d_sim_runs``).

OFF por defecto (``DIA_D_SIM_RUN_WORKER_ENABLED=false``). Carga pack hermético
del payload o resuelve ``savedPolicyId`` + OHLCV desde BD. Cancel cooperativo
entre días vía ``progress.cancelRequested``.
"""

from __future__ import annotations

import asyncio
import logging
import queue
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bolsa_application.dia_d_sim_runs import execute_sim_walk_pack
from bolsa_domain.entities.dia_d_sim_run import DiaDSimRun
from bolsa_infrastructure.config import get_settings
from bolsa_infrastructure.database.repositories.dia_d_sim_run_repository import (
    SqlAlchemyDiaDSimRunRepository,
)

__all__ = [
    "process_next_dia_d_sim_run",
    "run_dia_d_sim_run",
    "start_dia_d_sim_run_worker",
]

logger = logging.getLogger(__name__)


async def _resolve_pack(
    run: DiaDSimRun,
    session: AsyncSession,
) -> dict[str, Any]:
    pack = dict(run.payload or {})
    saved_id = str(pack.get("savedPolicyId") or "").strip()
    if saved_id and not isinstance(pack.get("policy"), dict):
        from bolsa_infrastructure.database.models.tables import (  # noqa: PLC0415
            PortfolioAutoPolicySavedRow,
        )

        row = (
            await session.execute(
                select(PortfolioAutoPolicySavedRow).where(
                    PortfolioAutoPolicySavedRow.id == saved_id,
                    PortfolioAutoPolicySavedRow.account_id == run.account_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise RuntimeError(f"savedPolicyId no encontrado: {saved_id}")
        pack["policy"] = dict(row.payload or {})

    if isinstance(pack.get("barsBySymbol"), dict) and pack["barsBySymbol"]:
        return pack

    from bolsa_infrastructure.database.models.tables import (  # noqa: PLC0415
        InstrumentRow,
        OhlcvBarRow,
    )

    universe = [
        str(s).strip().upper() for s in (pack.get("universe") or []) if str(s).strip()
    ]
    t0 = str(pack.get("t0") or "")[:10]
    t1 = str(pack.get("t1") or "")[:10]
    start = datetime.fromisoformat(t0).replace(tzinfo=UTC) - timedelta(days=200)
    end = datetime.fromisoformat(t1).replace(tzinfo=UTC) + timedelta(days=1)

    bar_rows = (
        await session.execute(
            select(
                OhlcvBarRow.instrument_id,
                OhlcvBarRow.timestamp,
                OhlcvBarRow.open,
                OhlcvBarRow.high,
                OhlcvBarRow.low,
                OhlcvBarRow.close,
                OhlcvBarRow.volume,
            )
            .where(
                OhlcvBarRow.instrument_id.in_(universe),
                OhlcvBarRow.timeframe == "1d",
                OhlcvBarRow.timestamp >= start,
                OhlcvBarRow.timestamp < end,
            )
            .order_by(OhlcvBarRow.timestamp.asc())
        )
    ).all()
    bars_by_symbol: dict[str, list[dict[str, Any]]] = {s: [] for s in universe}
    for instrument_id, ts, open_, high, low, close, volume in bar_rows:
        day = (
            ts.astimezone(UTC).date().isoformat()
            if isinstance(ts, datetime)
            else str(ts)[:10]
        )
        bars_by_symbol.setdefault(str(instrument_id), []).append(
            {
                "timestamp": f"{day}T00:00:00Z",
                "open": float(open_),
                "high": float(high),
                "low": float(low),
                "close": float(close),
                "volume": float(volume or 0),
            }
        )
    pack["barsBySymbol"] = bars_by_symbol

    sector_rows = (
        await session.execute(
            select(InstrumentRow.id, InstrumentRow.sector).where(
                InstrumentRow.id.in_(universe)
            )
        )
    ).all()
    pack["sectors"] = {
        str(iid): str(sector)
        for iid, sector in sector_rows
        if sector is not None and str(sector).strip()
    }
    return pack


async def run_dia_d_sim_run(
    run: DiaDSimRun,
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, Any]:
    async with session_factory() as session:
        pack = await _resolve_pack(run, session)
        await session.commit()

    cancel_event = threading.Event()
    progress_q: queue.Queue[dict[str, Any]] = queue.Queue()

    async def _watch_cancel_and_progress() -> None:
        while True:
            async with session_factory() as session:
                repo = SqlAlchemyDiaDSimRunRepository(session)
                if await repo.is_cancel_requested(run.id):
                    cancel_event.set()
                drained = False
                while True:
                    try:
                        item = progress_q.get_nowait()
                    except queue.Empty:
                        break
                    drained = True
                    await repo.set_progress(
                        run.id,
                        {
                            **item,
                            "cancelRequested": cancel_event.is_set(),
                        },
                    )
                if drained or cancel_event.is_set():
                    await session.commit()
            await asyncio.sleep(0.5)

    watcher = asyncio.create_task(_watch_cancel_and_progress())
    try:
        async with session_factory() as session:
            if await SqlAlchemyDiaDSimRunRepository(session).is_cancel_requested(run.id):
                cancel_event.set()
                return {
                    "aborted": True,
                    "schemaVersion": None,
                    "notes": ["cancelled_before_start"],
                }

        result = await asyncio.to_thread(
            execute_sim_walk_pack,
            pack,
            account_id=run.account_id,
            should_abort=cancel_event.is_set,
            on_day_progress=lambda p: progress_q.put(dict(p)),
        )
        # Flush remaining progress once.
        async with session_factory() as session:
            repo = SqlAlchemyDiaDSimRunRepository(session)
            while True:
                try:
                    item = progress_q.get_nowait()
                except queue.Empty:
                    break
                await repo.set_progress(
                    run.id,
                    {**item, "cancelRequested": cancel_event.is_set()},
                )
            await session.commit()
        return result
    finally:
        watcher.cancel()
        try:
            await watcher
        except asyncio.CancelledError:
            pass


async def process_next_dia_d_sim_run(
    session_factory: async_sessionmaker[AsyncSession],
) -> bool:
    settings = get_settings()
    async with session_factory() as session:
        repo = SqlAlchemyDiaDSimRunRepository(session)
        claimed = await repo.claim_next(
            stale_after_seconds=int(settings.dia_d_sim_run_stale_seconds),
            max_attempts=int(settings.dia_d_sim_run_max_attempts),
        )
        await session.commit()
    if claimed is None:
        return False

    logger.info("dia_d_sim_run claimed id=%s account=%s", claimed.id, claimed.account_id)
    try:
        result = await run_dia_d_sim_run(claimed, session_factory)
        async with session_factory() as session:
            repo = SqlAlchemyDiaDSimRunRepository(session)
            if result.get("aborted") or await repo.is_cancel_requested(claimed.id):
                await repo.mark_cancelled(claimed.id, result=result)
            else:
                await repo.complete(
                    claimed.id,
                    result,
                    input_hash=str(result.get("inputHash") or "") or None,
                )
            await session.commit()
        logger.info(
            "dia_d_sim_run done id=%s status=%s",
            claimed.id,
            "cancelled" if result.get("aborted") else "completed",
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("dia_d_sim_run failed id=%s", claimed.id)
        async with session_factory() as session:
            repo = SqlAlchemyDiaDSimRunRepository(session)
            await repo.fail(claimed.id, str(exc))
            await session.commit()
    return True


def start_dia_d_sim_run_worker(
    session_factory: async_sessionmaker[AsyncSession],
) -> asyncio.Task[None] | None:
    settings = get_settings()
    if not settings.dia_d_sim_run_worker_enabled:
        logger.info("dia_d_sim_run_worker OFF (DIA_D_SIM_RUN_WORKER_ENABLED=false)")
        return None

    async def _loop() -> None:
        interval = max(1.0, float(settings.dia_d_sim_run_interval_seconds))
        while True:
            try:
                worked = await process_next_dia_d_sim_run(session_factory)
                if not worked:
                    await asyncio.sleep(interval)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                logger.exception("dia_d_sim_run_worker tick failed")
                await asyncio.sleep(interval)

    return asyncio.create_task(_loop(), name="dia_d_sim_run_worker")

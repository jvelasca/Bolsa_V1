"""Worker — runs async del Sim Walk (``dia_d_sim_runs``).

OFF por defecto (``DIA_D_SIM_RUN_WORKER_ENABLED=false``). Carga pack hermético
del payload o resuelve ``savedPolicyId`` / política activa + OHLCV desde BD.
Cancel cooperativo entre días vía ``progress.cancelRequested``.
"""

from __future__ import annotations

import asyncio
import logging
import queue
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bolsa_application.dia_d_sim_lab_pool import (
    LAB_POOL_SOURCE_CLIENT,
    LAB_POOL_SOURCE_RESEARCH_TRIALS,
)
from bolsa_application.dia_d_sim_runs import (
    BARS_SOURCE_CLIENT,
    BARS_SOURCE_POSTGRES,
    MAX_BARS_PER_SYMBOL,
    execute_sim_walk_pack,
    policy_knobs_from_active,
)
from bolsa_domain.entities.dia_d_sim_run import DiaDSimRun
from bolsa_infrastructure.config import get_settings
from bolsa_infrastructure.database.repositories.dia_d_sim_run_repository import (
    SqlAlchemyDiaDSimRunRepository,
)

__all__ = [
    "lease_heartbeat_interval_seconds",
    "process_next_dia_d_sim_run",
    "run_dia_d_sim_run",
    "start_dia_d_sim_run_worker",
]

logger = logging.getLogger(__name__)

_MIN_LEASE_HEARTBEAT_SECONDS = 15.0
_LEASE_DIVISOR = 4.0


def lease_heartbeat_interval_seconds(
    *,
    stale_after_seconds: float | None = None,
) -> float:
    """Cadencia del latido: al menos 15s, como máximo 30s, acotada por stale/4."""
    settings = get_settings()
    stale = (
        float(stale_after_seconds)
        if stale_after_seconds is not None
        else float(settings.dia_d_sim_run_stale_seconds)
    )
    return max(_MIN_LEASE_HEARTBEAT_SECONDS, min(30.0, stale / _LEASE_DIVISOR))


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
        pack["policy"] = policy_knobs_from_active(dict(row.payload or {}))
    elif not isinstance(pack.get("policy"), dict):
        from bolsa_application.portfolio_auto_policy import (  # noqa: PLC0415
            PostgresPortfolioAutoPolicyStore,
        )

        active = await PostgresPortfolioAutoPolicyStore(session).load(run.account_id)
        pack["policy"] = policy_knobs_from_active(active)

    if isinstance(pack.get("barsBySymbol"), dict) and pack["barsBySymbol"]:
        pack["barsSource"] = BARS_SOURCE_CLIENT
        await _maybe_attach_mode_b_lab_pool(pack, session)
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
    # Defensa en profundidad (ventana t0/t1 ya acota; no sustituye límites de POST).
    for sym, rows in bars_by_symbol.items():
        if len(rows) > MAX_BARS_PER_SYMBOL:
            raise RuntimeError(
                f"OHLCV {sym} supera tope defensivo de {MAX_BARS_PER_SYMBOL} barras"
            )
    pack["barsBySymbol"] = bars_by_symbol
    pack["barsSource"] = BARS_SOURCE_POSTGRES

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
    await _maybe_attach_mode_b_lab_pool(pack, session)
    return pack


def _pack_has_multi_lab_candidates(pack: dict[str, Any]) -> bool:
    from bolsa_application.dia_d_sim_lab_pool import (  # noqa: PLC0415
        max_lab_pool_cardinality_per_symbol,
        parse_lab_candidates_payload,
    )

    parsed = parse_lab_candidates_payload(
        pack.get("labCandidates"),
        universe=pack.get("universe") or (),
    )
    return max_lab_pool_cardinality_per_symbol(parsed) > 1


async def _maybe_attach_mode_b_lab_pool(
    pack: dict[str, Any],
    session: AsyncSession,
) -> None:
    """Mode B: resuelve top-K research_trials server-side si el pack no trae multi-pool."""
    mode = str(pack.get("mode") or "A").strip().upper()
    if mode != "B":
        return
    if _pack_has_multi_lab_candidates(pack):
        # Client / hermetic multi-pool: never claim research_trials.
        pack["labPoolSource"] = LAB_POOL_SOURCE_CLIENT
        return

    from bolsa_application.dia_d_sim_lab_pool import (  # noqa: PLC0415
        DEFAULT_LAB_POOL_TOP_K,
        build_sim_lab_pool_from_research_trials,
        clamp_lab_pool_top_k,
        lab_candidates_to_payload,
    )
    from bolsa_infrastructure.database.repositories.research_trial_repository import (  # noqa: PLC0415
        SqlAlchemyResearchTrialRepository,
    )

    universe = [
        str(s).strip().upper() for s in (pack.get("universe") or []) if str(s).strip()
    ]
    if not universe:
        return
    as_of = str(pack.get("t0") or "")[:10]
    if not as_of:
        return
    top_k = clamp_lab_pool_top_k(
        pack.get("labPoolTopK"), default=DEFAULT_LAB_POOL_TOP_K
    )
    repo = SqlAlchemyResearchTrialRepository(session)
    date_to_iso = f"{as_of}T23:59:59+00:00"
    fetch_limit = min(30, max(top_k * 3, top_k))
    # Prefetch async (application builder is sync + DI callable).
    # Rank by is_score in SQL (top-K membership); buffer for fail/conversion skips.
    listed: dict[str, list[Any]] = {}
    for sym in universe:
        trials, _total = await repo.list_trials(
            instrument_id=sym,
            date_to=date_to_iso,
            sort="is_score",
            sort_dir="desc",
            limit=fetch_limit,
            offset=0,
        )
        listed[sym] = list(trials)

    def list_trials_for_symbol(
        instrument_id: str,
        *,
        date_to: str,
        limit: int,
        sort: str = "is_score",
    ) -> list[Any]:
        del date_to, limit, sort
        return list(listed.get(str(instrument_id).strip().upper()) or ())

    built = build_sim_lab_pool_from_research_trials(
        universe,
        list_trials_for_symbol=list_trials_for_symbol,
        date_to=as_of,
        top_k=top_k,
    )
    if not built.candidates:
        return
    pack["labCandidates"] = lab_candidates_to_payload(built.candidates)
    pack["labPoolSource"] = LAB_POOL_SOURCE_RESEARCH_TRIALS
    pack["labPoolTopK"] = built.top_k
    logger.info(
        "dia_d_sim_run Mode B lab pool attached symbols=%s candidates=%s topK=%s skipped=%s",
        len(universe),
        len(built.candidates),
        built.top_k,
        built.skipped,
    )


async def run_dia_d_sim_run(
    run: DiaDSimRun,
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, Any]:
    cancel_event = threading.Event()
    progress_q: queue.Queue[dict[str, Any]] = queue.Queue()
    hb_interval = lease_heartbeat_interval_seconds()

    async def _watch_cancel_and_progress() -> None:
        last_hb = time.monotonic()
        while True:
            try:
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
                        applied = await repo.set_progress(
                            run.id,
                            {
                                **item,
                                "cancelRequested": cancel_event.is_set(),
                            },
                            expected_attempt=run.attempt,
                        )
                        if not applied:
                            # Lease stale / attempt fence: stop work.
                            cancel_event.set()
                            await session.commit()
                            return
                    now_m = time.monotonic()
                    need_hb = (now_m - last_hb) >= hb_interval
                    if need_hb and not drained:
                        hb_ok = await repo.touch_heartbeat(
                            run.id, expected_attempt=run.attempt
                        )
                        if not hb_ok:
                            cancel_event.set()
                            await session.commit()
                            return
                    if drained or cancel_event.is_set() or need_hb:
                        await session.commit()
                        if need_hb:
                            last_hb = now_m
            except Exception:  # noqa: BLE001
                logger.exception("dia_d_sim_run watcher error id=%s", run.id)
                await asyncio.sleep(1.0)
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

        # Latido activo durante resolve OHLCV (puede superar un día de sim).
        async with session_factory() as session:
            pack = await _resolve_pack(run, session)
            await session.commit()

        bars_source = str(pack.get("barsSource") or BARS_SOURCE_CLIENT)
        pack_lab = str(pack.get("labPoolSource") or "").strip()
        result = await asyncio.to_thread(
            execute_sim_walk_pack,
            pack,
            account_id=run.account_id,
            bars_source=bars_source,
            lab_pool_source=(
                pack_lab if pack_lab == LAB_POOL_SOURCE_RESEARCH_TRIALS else None
            ),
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
                applied = await repo.set_progress(
                    run.id,
                    {**item, "cancelRequested": cancel_event.is_set()},
                    expected_attempt=run.attempt,
                )
                if not applied:
                    cancel_event.set()
                    break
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
    stale = int(settings.dia_d_sim_run_stale_seconds)
    attempts = int(settings.dia_d_sim_run_max_attempts)
    async with session_factory() as session:
        repo = SqlAlchemyDiaDSimRunRepository(session)
        # Antes de reclamar: cerrar abandonados que agotaron el tope (libera índice activo).
        await repo.fail_exhausted(
            max_attempts=attempts,
            stale_after_seconds=stale,
        )
        claimed = await repo.claim_next(
            stale_after_seconds=stale,
            max_attempts=attempts,
        )
        await session.commit()
    if claimed is None:
        return False

    logger.info("dia_d_sim_run claimed id=%s account=%s", claimed.id, claimed.account_id)
    try:
        result = await run_dia_d_sim_run(claimed, session_factory)
        async with session_factory() as session:
            repo = SqlAlchemyDiaDSimRunRepository(session)
            expected = claimed.attempt
            if result.get("aborted"):
                applied = await repo.mark_cancelled(
                    claimed.id, result=result, expected_attempt=expected
                )
            else:
                applied = await repo.complete(
                    claimed.id,
                    result,
                    input_hash=str(result.get("inputHash") or "") or None,
                    expected_attempt=expected,
                )
            if not applied:
                logger.warning(
                    "dia_d_sim_run attempt_mismatch id=%s attempt=%s",
                    claimed.id,
                    expected,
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
            applied = await repo.fail(
                claimed.id, str(exc), expected_attempt=claimed.attempt
            )
            if not applied:
                logger.warning(
                    "dia_d_sim_run attempt_mismatch on fail id=%s attempt=%s",
                    claimed.id,
                    claimed.attempt,
                )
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

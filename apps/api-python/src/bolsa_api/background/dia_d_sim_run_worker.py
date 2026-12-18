"""Worker — runs async del Sim Walk (``dia_d_sim_runs``).

OFF por defecto (``DIA_D_SIM_RUN_WORKER_ENABLED=false``). Carga pack hermético
del payload o resuelve ``savedPolicyId`` / política activa + OHLCV desde BD.
Cancel cooperativo entre días vía ``progress.cancelRequested``.

``DIA_D_SIM_RUN_WORKER_ENABLED=true`` solo habilita este worker de simulación
DÍA-D por valor: es un control independiente de ``AUTO_SIMULATION_WORKER_ENABLED``
y de los workers PAPER, y no autoriza ejecución real (``activationAllowed=false``
se mantiene).
"""

from __future__ import annotations

import asyncio
import logging
import queue
import threading
import time
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bolsa_application.dia_d_sim_lab_pool import (
    DEFAULT_LAB_POOL_TOP_K,
    LAB_POOL_SOURCE_CLIENT,
    LAB_POOL_SOURCE_RESEARCH_TRIALS,
    SimLabPoolBuildResult,
    build_sim_lab_pool_from_research_trials,
    clamp_lab_pool_top_k,
    lab_candidates_to_payload,
)
from bolsa_application.dia_d_sim_runs import (
    BARS_SOURCE_CLIENT,
    BARS_SOURCE_POSTGRES,
    MAX_BARS_PER_SYMBOL,
    compute_ohlcv_liquidity_context,
    execute_sim_walk_pack,
    normalize_currency_code,
    policy_knobs_from_active,
    strategy_identity_from_binding,
    strategy_identity_from_executable,
    strategy_identity_gaps,
)
from bolsa_domain.entities.dia_d_sim_run import DiaDSimRun
from bolsa_infrastructure.config import get_settings
from bolsa_infrastructure.database.repositories.dia_d_sim_run_repository import (
    SqlAlchemyDiaDSimRunRepository,
)
from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
    CanonicalInstrument,
    resolve_canonical_instruments,
)
from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
    SqlAlchemyInstrumentSectorObservationRepository,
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


async def _freeze_pit_binding_context(
    pack: dict[str, Any],
    session: AsyncSession,
    *,
    universe: list[str],
    t0: str,
    bars_by_symbol: dict[str, list[Any]],
    instruments: Mapping[str, CanonicalInstrument] | None = None,
) -> None:
    """Congela sector y liquidez PIT (``<= t0``) o falla el run explícitamente.

    Las consultas usan el ``instrument_id`` canónico de ``instruments`` (ObjectId
    en minúsculas); las claves del pack/binding conservan la clave lógica en
    mayúsculas enviada en ``universe``.
    """
    cut = str(t0 or "").strip()[:10]
    if not cut:
        raise RuntimeError("pit_context_missing:t0")
    logical_universe = [
        str(raw_symbol or "").strip().upper()
        for raw_symbol in universe
        if str(raw_symbol or "").strip()
    ]
    resolved: dict[str, CanonicalInstrument]
    if instruments is not None:
        resolved = dict(instruments)
    else:
        resolved = await resolve_canonical_instruments(session, logical_universe)
    for sym in logical_universe:
        if sym not in resolved:
            raise RuntimeError(f"pit_instrument_missing:{sym}")
    canonical_ids = sorted(
        {resolved[sym].instrument_id for sym in logical_universe}
    )
    repo = SqlAlchemyInstrumentSectorObservationRepository(session)
    observations = await repo.latest_as_of(canonical_ids, as_of=cut)
    context: dict[str, dict[str, Any]] = {}
    currencies: dict[str, str] = {}
    for raw_symbol in universe:
        sym = str(raw_symbol or "").strip().upper()
        if not sym:
            continue
        instrument = resolved[sym]
        observation = observations.get(instrument.instrument_id)
        if observation is None or not str(observation.sector or "").strip():
            raise RuntimeError(f"pit_sector_missing:{sym}")
        currency = normalize_currency_code(instrument.currency)
        if currency is None:
            raise RuntimeError(f"pit_currency_unknown:{sym}")
        currencies[sym] = currency
        bars = bars_by_symbol.get(sym) or bars_by_symbol.get(raw_symbol) or []
        liquidity = compute_ohlcv_liquidity_context(
            bars,
            as_of=cut,
            currency=currency,
        )
        if liquidity is None:
            raise RuntimeError(f"pit_liquidity_missing:{sym}")
        context[sym] = {
            "sector": str(observation.sector).strip(),
            "sectorAsOf": str(observation.as_of),
            "sectorSource": str(observation.source or "").strip(),
            "sectorReference": str(
                getattr(observation, "source_reference", "") or ""
            ).strip(),
            "sectorSourceVersion": str(
                getattr(observation, "source_version", "") or ""
            ).strip(),
            "sectorRetrievedAt": str(
                getattr(observation, "retrieved_at", "") or ""
            ).strip(),
            "currency": currency,
            **liquidity,
        }
    unique_currencies = sorted(set(currencies.values()))
    if len(unique_currencies) > 1:
        raise RuntimeError(
            "pit_currency_mixed:" + ",".join(unique_currencies)
        )
    pack["bindingContext"] = context
    pack["sectors"] = {sym: row["sector"] for sym, row in context.items()}


def _universe_calendar_venue(
    instruments: Mapping[str, Any],
    universe: list[str],
) -> tuple[str | None, str | None]:
    """Resuelve el venue de calendario del run desde los instrumentos canónicos."""
    from bolsa_market.market_calendar import (  # noqa: PLC0415
        CalendarError,
        canonical_calendar_venue,
    )

    venues: set[str] = set()
    for sym in universe:
        instrument = instruments.get(sym)
        if instrument is None:
            return None, f"instrument_missing:{sym}"
        exchange = str(getattr(instrument, "exchange", "") or "").strip()
        if not exchange:
            return None, f"instrument_exchange_missing:{sym}"
        try:
            venues.add(
                canonical_calendar_venue(
                    exchange,
                    yahoo_symbol=getattr(instrument, "yahoo_symbol", None),
                    symbol=getattr(instrument, "symbol", None),
                    country=getattr(instrument, "country", None),
                )
            )
        except CalendarError as exc:
            return None, f"{exc}:{sym}"
    if len(venues) != 1:
        return None, "mixed_venues:" + ",".join(sorted(venues))
    return next(iter(venues)), None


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

    value_symbol = str(pack.get("valueSymbol") or "").strip().upper()
    if isinstance(pack.get("barsBySymbol"), dict) and pack["barsBySymbol"]:
        pack["barsSource"] = BARS_SOURCE_CLIENT
        if value_symbol:
            # Un run por valor siempre resuelve barras y estrategia en servidor.
            raise RuntimeError(
                "valueSymbol requiere OHLCV del servidor: barsBySymbol no admitido"
            )
        universe = [
            str(s).strip().upper()
            for s in (pack.get("universe") or [])
            if str(s).strip()
        ]
        t0 = str(pack.get("t0") or "")[:10]
        bars_by_symbol = {
            str(symbol).strip().upper(): list(rows or ())
            for symbol, rows in pack["barsBySymbol"].items()
            if str(symbol).strip()
        }
        await _freeze_pit_binding_context(
            pack,
            session,
            universe=universe,
            t0=t0,
            bars_by_symbol=bars_by_symbol,
        )
        await _maybe_attach_mode_b_lab_pool(pack, session)
        return pack

    from bolsa_infrastructure.database.models.tables import OhlcvBarRow  # noqa: PLC0415

    universe = [
        str(s).strip().upper() for s in (pack.get("universe") or []) if str(s).strip()
    ]
    t0 = str(pack.get("t0") or "")[:10]
    t1 = str(pack.get("t1") or "")[:10]
    instruments = await resolve_canonical_instruments(session, universe)
    calendar_venue, calendar_venue_error = _universe_calendar_venue(instruments, universe)
    if calendar_venue:
        pack["_calendarVenue"] = calendar_venue
    elif calendar_venue_error:
        pack["_calendarVenueError"] = calendar_venue_error
    canonical_ids = sorted(
        {instruments[sym].instrument_id for sym in universe if sym in instruments}
    )
    logical_by_canonical = {
        instruments[sym].instrument_id: sym
        for sym in universe
        if sym in instruments
    }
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
                OhlcvBarRow.instrument_id.in_(canonical_ids),
                OhlcvBarRow.timeframe == "1d",
                OhlcvBarRow.timestamp >= start,
                OhlcvBarRow.timestamp < end,
            )
            .order_by(OhlcvBarRow.timestamp.asc())
        )
    ).all()
    pg_bars_by_symbol: dict[str, list[dict[str, Any]]] = {s: [] for s in universe}
    for instrument_id, ts, open_, high, low, close, volume in bar_rows:
        logical = logical_by_canonical.get(str(instrument_id))
        if logical is None:
            continue
        day = (
            ts.astimezone(UTC).date().isoformat()
            if isinstance(ts, datetime)
            else str(ts)[:10]
        )
        pg_bars_by_symbol.setdefault(logical, []).append(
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
    for sym, rows in pg_bars_by_symbol.items():
        if len(rows) > MAX_BARS_PER_SYMBOL:
            raise RuntimeError(
                f"OHLCV {sym} supera tope defensivo de {MAX_BARS_PER_SYMBOL} barras"
            )
    pack["barsBySymbol"] = pg_bars_by_symbol
    pack["barsSource"] = BARS_SOURCE_POSTGRES

    await _freeze_pit_binding_context(
        pack,
        session,
        universe=universe,
        t0=t0,
        bars_by_symbol=pg_bars_by_symbol,
        instruments=instruments,
    )
    canonical_ids_by_key = {
        sym: instruments[sym].instrument_id
        for sym in universe
        if sym in instruments
    }
    if value_symbol:
        await _resolve_value_strategy(
            pack,
            session,
            value_symbol,
            account_id=run.account_id,
            canonical_ids=canonical_ids_by_key,
        )
    else:
        await _maybe_attach_mode_b_lab_pool(
            pack,
            session,
            instrument_ids=canonical_ids_by_key,
        )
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


class ValueStrategyNotResolvedError(RuntimeError):
    """Run por valor sin estrategia resoluble: falla cerrado con motivo."""


async def _fetch_research_trials_candidates(
    *,
    session: AsyncSession,
    symbols: list[str],
    as_of: str,
    top_k: int,
    instrument_ids: Mapping[str, str] | None = None,
) -> SimLabPoolBuildResult:
    """Candidatos PIT research_trials as-of ``as_of`` (datos ≤ D, sin lookahead)."""
    if not symbols or not as_of:
        return build_sim_lab_pool_from_research_trials(
            symbols,
            list_trials_for_symbol=lambda *_a, **_k: [],
            date_to=as_of,
            top_k=top_k,
        )
    from bolsa_infrastructure.database.repositories.research_trial_repository import (  # noqa: PLC0415
        SqlAlchemyResearchTrialRepository,
    )

    repo = SqlAlchemyResearchTrialRepository(session)
    date_to_iso = f"{as_of}T23:59:59+00:00"
    fetch_limit = min(30, max(top_k * 3, top_k))
    # Prefetch async (application builder is sync + DI callable).
    # Rank by is_score in SQL (top-K membership); buffer for fail/conversion skips.
    listed: dict[str, list[Any]] = {}
    canonical = dict(instrument_ids or {})
    for sym in symbols:
        lookup_id = canonical.get(sym, sym)
        trials, _total = await repo.list_trials(
            instrument_id=lookup_id,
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

    return build_sim_lab_pool_from_research_trials(
        symbols,
        list_trials_for_symbol=list_trials_for_symbol,
        date_to=as_of,
        top_k=top_k,
    )


async def _maybe_attach_mode_b_lab_pool(
    pack: dict[str, Any],
    session: AsyncSession,
    *,
    instrument_ids: Mapping[str, str] | None = None,
) -> None:
    """Mode B: resuelve top-K research_trials server-side si el pack no trae multi-pool."""
    mode = str(pack.get("mode") or "A").strip().upper()
    if mode != "B":
        return
    if _pack_has_multi_lab_candidates(pack):
        # Client / hermetic multi-pool: never claim research_trials.
        pack["labPoolSource"] = LAB_POOL_SOURCE_CLIENT
        return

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
    built = await _fetch_research_trials_candidates(
        session=session,
        symbols=universe,
        as_of=as_of,
        top_k=top_k,
        instrument_ids=instrument_ids,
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


async def _resolve_durable_value_executable(
    *,
    session: AsyncSession,
    account_id: str,
    symbol: str,
    as_of: str,
    instrument_id: str | None = None,
) -> tuple[dict[str, Any], str] | None:
    """Estrategia durable del valor (propuesta ESTUDIO as-of) si existe."""
    from sqlalchemy import or_, select  # noqa: PLC0415

    from bolsa_analytics.signals.preset_catalog import (  # noqa: PLC0415
        is_valid_preset_key,
        strategy_definition_from_preset,
    )
    from bolsa_infrastructure.database.models.tables import (  # noqa: PLC0415
        EstudioDailyProposalRow,
        StrategyDefinitionRow,
    )

    stmt = (
        select(EstudioDailyProposalRow)
        .where(
            EstudioDailyProposalRow.account_id == account_id,
            EstudioDailyProposalRow.day <= as_of,
            or_(
                EstudioDailyProposalRow.instrument_id == (instrument_id or symbol),
                EstudioDailyProposalRow.symbol == symbol,
            ),
            or_(
                EstudioDailyProposalRow.strategy_definition_id.isnot(None),
                EstudioDailyProposalRow.preset_key.isnot(None),
            ),
        )
        .order_by(
            EstudioDailyProposalRow.day.desc(),
            EstudioDailyProposalRow.created_at.desc(),
        )
        .limit(1)
    )
    result = await session.execute(stmt)
    row = result.scalars().first()
    if row is None:
        return None

    preset_key = str(row.preset_key or "").strip()
    def_id = str(row.strategy_definition_id or "").strip() or None
    version = row.strategy_version
    def_row = (
        await session.get(StrategyDefinitionRow, def_id) if def_id else None
    )
    executable: dict[str, Any] | None = None
    source = ""
    definition = (
        dict(def_row.definition)
        if def_row is not None and isinstance(def_row.definition, dict)
        else None
    )
    if definition and any(
        key in definition for key in ("entries", "indicatorSpecs", "kind")
    ):
        executable = definition
        source = "durable_value_strategy_definition"
        if def_id and not executable.get("id"):
            executable["id"] = def_id
        if version is not None and executable.get("version") is None:
            executable["version"] = str(version)
        resolved_preset = (
            preset_key
            or str(getattr(def_row, "preset_key", None) or "").strip()
            or str(executable.get("presetKey") or "").strip()
        )
        if resolved_preset:
            executable["presetKey"] = resolved_preset
    if executable is None:
        resolved_preset = (
            preset_key
            or (
                str(getattr(def_row, "preset_key", None) or "").strip()
                if def_row is not None
                else ""
            )
        )
        if resolved_preset and is_valid_preset_key(resolved_preset):
            executable = strategy_definition_from_preset(
                resolved_preset, [symbol]
            )
            source = (
                "durable_value_strategy_definition"
                if def_id
                else "durable_value_proposal_preset"
            )
            if def_id:
                executable["id"] = def_id
            if version is not None:
                executable["version"] = str(version)
    if executable is None:
        return None
    if not executable.get("universe"):
        executable["universe"] = {"instrumentIds": [symbol]}
    return executable, source


def _value_candidate_identity(binding: Any, symbol: str) -> dict[str, Any]:
    return strategy_identity_from_binding(binding, symbol)


async def _resolve_value_strategy(
    pack: dict[str, Any],
    session: AsyncSession,
    symbol: str,
    *,
    account_id: str = "",
    canonical_ids: Mapping[str, str] | None = None,
) -> None:
    """Resuelve estrategia/pool de UN valor en servidor; fail-closed si no hay."""
    canonical_symbol = (canonical_ids or {}).get(symbol, symbol)
    mode = str(pack.get("mode") or "A").strip().upper()
    as_of = str(pack.get("t0") or "")[:10]
    if not as_of:
        raise ValueStrategyNotResolvedError(
            f"strategy_not_resolved: {symbol} sin t0 para resolver estrategia"
        )
    # Nunca se confía estrategia/pool declarados por el cliente en un run por valor.
    for key in ("executables", "labCandidates", "labPoolSource"):
        pack.pop(key, None)

    top_k = (
        clamp_lab_pool_top_k(
            pack.get("labPoolTopK"), default=DEFAULT_LAB_POOL_TOP_K
        )
        if mode == "B"
        else 1
    )
    candidates: tuple[Any, ...] = ()
    try:
        built = await _fetch_research_trials_candidates(
            session=session,
            symbols=[symbol],
            as_of=as_of,
            top_k=top_k,
            instrument_ids={symbol: canonical_symbol},
        )
        candidates = tuple(built.candidates)
    except Exception:  # noqa: BLE001 — fail-open solo para probar siguiente fuente
        logger.warning(
            "dia_d_sim_run value research_trials lookup failed symbol=%s",
            symbol,
            exc_info=True,
        )
        candidates = ()

    if mode == "B" and candidates:
        pack["labCandidates"] = lab_candidates_to_payload(candidates)
        pack["labPoolSource"] = LAB_POOL_SOURCE_RESEARCH_TRIALS
        pack["labPoolTopK"] = top_k
        top = candidates[0]
        pack["executables"] = {symbol: dict(top.binding.executable)}
        identity: dict[str, Any] = {
            "mode": "B",
            "source": LAB_POOL_SOURCE_RESEARCH_TRIALS,
            "symbol": symbol,
            "asOf": as_of,
            "topK": len(candidates),
            "selection": "weekly_pit_rescore",
            "seed": _value_candidate_identity(top.binding, symbol),
            "candidates": [
                _value_candidate_identity(cand.binding, symbol)
                for cand in candidates
            ],
        }
        pack["strategyIdentity"] = identity
        pack["declaredGaps"] = strategy_identity_gaps(identity)
        return

    durable: tuple[dict[str, Any], str] | None = None
    try:
        durable = await _resolve_durable_value_executable(
            session=session,
            account_id=account_id,
            symbol=symbol,
            as_of=as_of,
            instrument_id=canonical_symbol,
        )
    except Exception:  # noqa: BLE001 — sin identidad durable se continúa al fallback
        logger.warning(
            "dia_d_sim_run durable value strategy lookup failed symbol=%s",
            symbol,
            exc_info=True,
        )
        durable = None
    if durable is not None:
        executable, source = durable
        pack["executables"] = {symbol: executable}
        if mode == "B":
            # Sin research_trials PIT: Mode B arranca con la identidad durable (N=1).
            pack.pop("labCandidates", None)
            pack.pop("labPoolSource", None)
        identity = {
            "mode": mode,
            "source": source,
            "symbol": symbol,
            "asOf": as_of,
            "selection": "frozen_durable_identity",
            "candidates": [
                strategy_identity_from_executable(executable, symbol)
            ],
        }
        selected = identity["candidates"][0]
        identity["strategyDefinitionId"] = selected["strategyDefinitionId"]
        identity["strategyVersion"] = selected["strategyVersion"]
        identity["presetKey"] = selected["presetKey"]
        pack["strategyIdentity"] = identity
        gaps = strategy_identity_gaps(identity)
        if mode == "B":
            gaps.append("mode_b_without_research_trials")
        pack["declaredGaps"] = sorted(set(gaps))
        return

    if mode == "A" and candidates:
        top = candidates[0]
        pack["executables"] = {symbol: dict(top.binding.executable)}
        identity = {
            "mode": "A",
            "source": "research_trials_top_1",
            "symbol": symbol,
            "asOf": as_of,
            "selection": "top_pit_trial_as_of_t0",
            "candidates": [_value_candidate_identity(top.binding, symbol)],
        }
        selected = identity["candidates"][0]
        identity["strategyDefinitionId"] = selected["strategyDefinitionId"]
        identity["strategyVersion"] = selected["strategyVersion"]
        identity["presetKey"] = selected["presetKey"]
        pack["strategyIdentity"] = identity
        pack["declaredGaps"] = strategy_identity_gaps(identity)
        return

    raise ValueStrategyNotResolvedError(
        f"strategy_not_resolved: {symbol} sin trial PIT research_trials ni "
        f"identidad durable del valor a {as_of}"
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
        calendar_venue = str(pack.pop("_calendarVenue", "") or "").strip()
        calendar_venue_error = str(pack.pop("_calendarVenueError", "") or "").strip()

        def _run_calendar_resolver() -> Any:
            if calendar_venue_error:
                from bolsa_market.market_calendar import CalendarError  # noqa: PLC0415

                raise CalendarError(
                    f"dia_d_calendar_venue_unresolved:{calendar_venue_error}"
                )
            if not calendar_venue:
                from bolsa_market.market_calendar import CalendarError  # noqa: PLC0415

                raise CalendarError("dia_d_calendar_venue_required")
            return _resolve_runtime_calendar_manifest(calendar_venue)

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
            calendar_manifest_resolver=_run_calendar_resolver,
        )
        return result
    finally:
        # El watcher debe terminar antes de devolver el resultado: ningún
        # set_progress tardío puede competir con el cierre terminal.
        watcher.cancel()
        try:
            await watcher
        except asyncio.CancelledError:
            pass


def _resolve_runtime_calendar_manifest(venue: str | None = None) -> Any:
    from bolsa_infrastructure import market_calendar_catalog

    if venue:
        return market_calendar_catalog.resolve_runtime_calendar_manifest(venue)
    return market_calendar_catalog.resolve_runtime_calendar_manifest_default()


def _validate_curve_progress(result: dict[str, Any]) -> None:
    """Fail-closed: el contador final debe representar la curva persistida."""
    curve = result.get("dailyCurve")
    if not isinstance(curve, list):
        return
    raw_used = result.get("usedTradingDays")
    if raw_used is None:
        raise RuntimeError(
            "progress_inconsistent:usedTradingDays_missing_for_dailyCurve"
        )
    try:
        used = int(raw_used)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("progress_inconsistent:usedTradingDays_invalid") from exc
    if used != len(curve):
        raise RuntimeError(
            "progress_inconsistent:"
            f"usedTradingDays={used},dailyCurve={len(curve)}"
        )


def _terminal_progress_from_result(result: dict[str, Any]) -> dict[str, Any]:
    """Progreso terminal derivado del resultado/curva, no de la cola."""
    curve_raw = result.get("dailyCurve")
    curve = curve_raw if isinstance(curve_raw, list) else []
    raw_used = result.get("usedTradingDays")
    try:
        used = int(raw_used) if raw_used is not None else len(curve)
    except (TypeError, ValueError):
        used = len(curve)
    progress: dict[str, Any] = {
        "usedTradingDays": used,
        "aborted": bool(result.get("aborted")),
        "terminal": True,
    }
    raw_requested = result.get("requestedTradingDays")
    if raw_requested is not None:
        try:
            progress["requestedTradingDays"] = int(raw_requested)
        except (TypeError, ValueError):
            pass
    if curve:
        last = curve[-1]
        if isinstance(last, Mapping):
            day = str(last.get("day") or "").strip()
            if day:
                progress["day"] = day
        progress["index"] = len(curve) - 1
    else:
        progress["index"] = -1
    return progress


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
        _validate_curve_progress(result)
        terminal_progress = _terminal_progress_from_result(result)
        async with session_factory() as session:
            repo = SqlAlchemyDiaDSimRunRepository(session)
            expected = claimed.attempt
            if result.get("aborted"):
                applied = await repo.mark_cancelled(
                    claimed.id,
                    result=result,
                    expected_attempt=expected,
                    progress=terminal_progress,
                )
            else:
                applied = await repo.complete(
                    claimed.id,
                    result,
                    input_hash=str(result.get("inputHash") or "") or None,
                    expected_attempt=expected,
                    progress=terminal_progress,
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

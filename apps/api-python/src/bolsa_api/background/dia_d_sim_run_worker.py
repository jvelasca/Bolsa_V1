"""Worker — runs async del Sim Walk (``dia_d_sim_runs``).

OFF por defecto (``DIA_D_SIM_RUN_WORKER_ENABLED=false``). Carga pack hermético
del payload o resuelve ``savedPolicyId`` / política activa + OHLCV desde BD.
Cancel cooperativo entre días vía ``progress.cancelRequested``.

``DIA_D_SIM_RUN_WORKER_ENABLED=true`` solo habilita este worker de simulación
DÍA-D por valor: es un control independiente de ``AUTO_SIMULATION_WORKER_ENABLED``
y de los workers PAPER, y no autoriza ejecución real (``activationAllowed=false``
se mantiene).

El worker SIM puede escribir OHLCV en Postgres cuando hace falta backfill de la
ventana solicitada (capacidad ``CAPABILITY_OHLCV`` habilitada). Cada intento
queda trazado por símbolo (proveedor, ``bars_added``, estado y ventana) en
``windowFallback.backfill`` y en ``result.inputProvenance``; si el backfill se
intenta, su resumen entra en la derivación de ``inputHash``.
"""

from __future__ import annotations

import asyncio
import logging
import queue
import threading
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bolsa_application.dia_d_sim_lab_pool import (
    DEFAULT_LAB_POOL_TOP_K,
    LAB_POOL_SOURCE_CLIENT,
    LAB_POOL_SOURCE_RESEARCH_TRIALS,
    LAB_POOL_SOURCE_STUDY_FUNNEL,
    SimLabPoolBuildResult,
    build_sim_lab_pool_from_research_trials,
    clamp_lab_pool_top_k,
    lab_candidates_to_payload,
)
from bolsa_application.dia_d_sim_runs import (
    BARS_SOURCE_CLIENT,
    BARS_SOURCE_POSTGRES,
    MAX_DIA_D_SIM_TRADING_DAYS,
    MAX_SERVER_BARS_PER_SYMBOL,
    MIN_LIQUIDITY_ADV_SESSIONS,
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
    resolve_canonical_instrument_by_id,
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
    allow_sector_as_of_fallback: bool = False,
) -> None:
    """Congela sector y liquidez PIT (``<= t0``) o falla el run explícitamente.

    Las consultas usan el ``instrument_id`` canónico de ``instruments`` (ObjectId
    en minúsculas); las claves del pack/binding conservan la clave lógica en
    mayúsculas enviada en ``universe``.

    Con ``allow_sector_as_of_fallback=True`` (opt-in explícito del run), si no
    hay observación sectorial ``<= t0`` se usa la última disponible conservando
    su ``sectorAsOf`` real y se declara el hueco
    ``pit_sector_missing_as_of_fallback``. El resto del contexto (liquidez)
    sigue siendo estrictamente PIT ``<= t0``.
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
    fallback_observations: dict[str, Any] = {}
    needs_sector_fallback = any(
        (obs := observations.get(resolved[sym].instrument_id)) is None
        or not str(obs.sector or "").strip()
        for sym in logical_universe
    )
    if allow_sector_as_of_fallback and needs_sector_fallback:
        fallback_observations = await repo.latest_available(canonical_ids)
    context: dict[str, dict[str, Any]] = {}
    currencies: dict[str, str] = {}
    used_sector_fallback = False
    for raw_symbol in universe:
        sym = str(raw_symbol or "").strip().upper()
        if not sym:
            continue
        instrument = resolved[sym]
        observation = observations.get(instrument.instrument_id)
        if observation is not None and not str(observation.sector or "").strip():
            observation = None
        if observation is None and allow_sector_as_of_fallback:
            candidate = fallback_observations.get(instrument.instrument_id)
            if candidate is not None and str(candidate.sector or "").strip():
                observation = candidate
                used_sector_fallback = True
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
    if used_sector_fallback:
        gaps = [
            str(gap).strip()
            for gap in (pack.get("declaredGaps") or [])
            if str(gap).strip()
        ]
        gaps.append("pit_sector_missing_as_of_fallback")
        pack["declaredGaps"] = sorted(set(gaps))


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


# Lookback de liquidez/indicadores antes del inicio de la ventana efectiva.
_WINDOW_LOOKBACK_DAYS = 200


def _manifest_coverage(manifest: Any) -> tuple[date | None, date | None]:
    if manifest is None:
        return None, None
    if isinstance(manifest, Mapping):
        raw_start = manifest.get("coverageStart") or manifest.get("coverage_start")
        raw_end = manifest.get("coverageEnd") or manifest.get("coverage_end")
    else:
        raw_start = getattr(manifest, "coverage_start", None)
        raw_end = getattr(manifest, "coverage_end", None)
    try:
        start = date.fromisoformat(str(raw_start)[:10]) if raw_start else None
    except ValueError:
        start = None
    try:
        end = date.fromisoformat(str(raw_end)[:10]) if raw_end else None
    except ValueError:
        end = None
    return start, end


def _calendar_sessions(
    start: date,
    end: date,
    manifest: Any | None,
) -> list[date]:
    """Sesiones esperadas en ``[start, end]``; sin manifiesto usa L-V."""

    if start > end:
        return []
    coverage_start, coverage_end = _manifest_coverage(manifest)
    if manifest is None or coverage_start is None or coverage_end is None:
        out: list[date] = []
        cursor = start
        while cursor <= end:
            if cursor.weekday() < 5:
                out.append(cursor)
            cursor += timedelta(days=1)
        return out

    out = []
    # Fuera de cobertura del manifiesto solo hay semana laboral (sin festivos
    # inventados); dentro de cobertura manda el calendario versionado.
    prefix_end = min(end, coverage_start - timedelta(days=1))
    cursor = start
    while cursor <= prefix_end:
        if cursor.weekday() < 5:
            out.append(cursor)
        cursor += timedelta(days=1)
    middle_start = max(start, coverage_start)
    middle_end = min(end, coverage_end)
    if middle_start <= middle_end:
        out.extend(manifest.trading_days(middle_start, middle_end))
    suffix_start = max(start, coverage_end + timedelta(days=1))
    cursor = suffix_start
    while cursor <= end:
        if cursor.weekday() < 5:
            out.append(cursor)
        cursor += timedelta(days=1)
    return out


def _bar_days(rows: Sequence[Any]) -> set[date]:
    days: set[date] = set()
    for row in rows:
        raw: Any
        if isinstance(row, Mapping):
            raw = row.get("timestamp") or row.get("day") or ""
        else:
            raw = getattr(row, "timestamp", "")
        if isinstance(raw, datetime):
            day = raw.astimezone(UTC).date() if raw.tzinfo else raw.date()
        elif isinstance(raw, date):
            day = raw
        else:
            text = str(raw or "")[:10]
            try:
                day = date.fromisoformat(text)
            except ValueError:
                continue
        days.add(day)
    return days


async def _load_ohlcv_bars_for_window(
    session: AsyncSession,
    *,
    canonical_ids: list[str],
    logical_by_canonical: Mapping[str, str],
    start_date: date,
    end_date: date,
) -> dict[str, list[dict[str, Any]]]:
    from bolsa_infrastructure.database.models.tables import OhlcvBarRow  # noqa: PLC0415

    start_dt = datetime.fromisoformat(start_date.isoformat()).replace(tzinfo=UTC)
    end_dt = datetime.fromisoformat(end_date.isoformat()).replace(tzinfo=UTC) + timedelta(
        days=1
    )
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
                OhlcvBarRow.timestamp >= start_dt,
                OhlcvBarRow.timestamp < end_dt,
            )
            .order_by(OhlcvBarRow.timestamp.asc())
        )
    ).all()
    out: dict[str, list[dict[str, Any]]] = {
        logical: [] for logical in logical_by_canonical.values()
    }
    for instrument_id, ts, open_, high, low, close, volume in bar_rows:
        logical = logical_by_canonical.get(str(instrument_id))
        if logical is None:
            continue
        day = (
            ts.astimezone(UTC).date().isoformat()
            if isinstance(ts, datetime)
            else str(ts)[:10]
        )
        try:
            day_date = date.fromisoformat(day)
        except ValueError:
            continue
        if day_date < start_date or day_date > end_date:
            continue
        out.setdefault(logical, []).append(
            {
                "timestamp": f"{day}T00:00:00Z",
                "open": float(open_),
                "high": float(high),
                "low": float(low),
                "close": float(close),
                "volume": float(volume or 0),
            }
        )
    return out


async def _earliest_pit_strategy_date(
    session: AsyncSession,
    *,
    canonical_id: str,
    account_id: str,
    symbol: str,
) -> date | None:
    """Fecha mínima con estrategia PIT resoluble (trials o propuesta durable).

    Devuelve ``None`` si no hay ninguna fuente o si la sesión no permite
    consultarla (tests con sesiones fake): en ese caso no se recorta por PIT y
    se mantiene el fail-closed posterior ``strategy_not_resolved``.
    """
    scalar = getattr(session, "scalar", None)
    if scalar is None:
        return None
    try:
        from sqlalchemy import func, or_  # noqa: PLC0415

        from bolsa_infrastructure.database.models.tables import (  # noqa: PLC0415
            EstudioDailyProposalRow,
            ResearchTrialRow,
        )

        trial_min = await scalar(
            select(func.min(ResearchTrialRow.created_at)).where(
                ResearchTrialRow.instrument_id == canonical_id,
                or_(
                    ResearchTrialRow.strategy_definition_id.isnot(None),
                    ResearchTrialRow.preset_key.isnot(None),
                ),
            )
        )
        proposal_min = await scalar(
            select(func.min(EstudioDailyProposalRow.day)).where(
                EstudioDailyProposalRow.account_id == account_id,
                or_(
                    EstudioDailyProposalRow.instrument_id == canonical_id,
                    EstudioDailyProposalRow.symbol == symbol,
                ),
                or_(
                    EstudioDailyProposalRow.strategy_definition_id.isnot(None),
                    EstudioDailyProposalRow.preset_key.isnot(None),
                ),
            )
        )
    except Exception:  # noqa: BLE001 — no bloquear por lookup auxiliar
        logger.warning(
            "dia_d_sim_run earliest PIT strategy lookup failed symbol=%s",
            symbol,
            exc_info=True,
        )
        return None

    candidates: list[date] = []
    if isinstance(trial_min, datetime):
        tz = trial_min.tzinfo
        candidates.append(
            trial_min.astimezone(UTC).date() if tz is not None else trial_min.date()
        )
    elif isinstance(trial_min, date):
        candidates.append(trial_min)
    elif trial_min:
        try:
            candidates.append(date.fromisoformat(str(trial_min)[:10]))
        except ValueError:
            pass
    if isinstance(proposal_min, datetime):
        tz = proposal_min.tzinfo
        candidates.append(
            proposal_min.astimezone(UTC).date() if tz is not None else proposal_min.date()
        )
    elif isinstance(proposal_min, date):
        candidates.append(proposal_min)
    elif proposal_min:
        try:
            candidates.append(date.fromisoformat(str(proposal_min)[:10]))
        except ValueError:
            pass
    return min(candidates) if candidates else None


async def _backfill_instrument_bars(
    session: AsyncSession,
    instrument: CanonicalInstrument,
    *,
    from_date: date,
    to_date: date,
) -> dict[str, Any]:
    """Backfill inyectable de barras diarias para un instrumento del universo.

    Respeta el interruptor de proveedor OHLCV (``CAPABILITY_OHLCV``) y nunca
    tumba el run: devuelve ``{attempted, provider, bars_added, window, status,
    detail}`` con estados ``completed`` / ``failed`` / ``unavailable``.
    """
    window = {"from": from_date.isoformat(), "to": to_date.isoformat()}
    provider_id: str | None = None
    try:
        from bolsa_api.api.dependencies import (  # noqa: PLC0415
            get_market_provider_config_resolver,
        )
        from bolsa_domain.entities.market_provider import CAPABILITY_OHLCV  # noqa: PLC0415

        resolution = await get_market_provider_config_resolver(
            session
        ).resolve_capability(CAPABILITY_OHLCV)
        if resolution.provider is None:
            return {
                "attempted": True,
                "provider": None,
                "bars_added": 0,
                "window": window,
                "status": "unavailable",
                "detail": str(resolution.reason or "provider_unavailable"),
            }
        provider_id = str(getattr(resolution.provider, "id", "") or "").strip() or None
    except Exception as exc:  # noqa: BLE001 — sesión fake o configuración ilegible
        return {
            "attempted": True,
            "provider": provider_id,
            "bars_added": 0,
            "window": window,
            "status": "unavailable",
            "detail": f"provider_config_error:{type(exc).__name__}",
        }
    if not str(getattr(instrument, "yahoo_symbol", "") or "").strip():
        return {
            "attempted": True,
            "provider": provider_id,
            "bars_added": 0,
            "window": window,
            "status": "unavailable",
            "detail": "yahoo_symbol_missing",
        }
    try:
        from bolsa_application.sync_instrument import (  # noqa: PLC0415
            BackfillInstrumentDailyBars,
        )
        from bolsa_infrastructure.database.repositories.instrument_repository import (  # noqa: PLC0415
            SqlAlchemyInstrumentRepository,
        )
        from bolsa_infrastructure.database.repositories.ohlcv_repository import (  # noqa: PLC0415
            SqlAlchemyOhlcvRepository,
        )

        use_case = BackfillInstrumentDailyBars(
            SqlAlchemyInstrumentRepository(session),
            SqlAlchemyOhlcvRepository(session),
        )
        result = await use_case.execute(
            instrument.instrument_id,
            from_date=from_date,
            to_date=to_date,
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "attempted": True,
            "provider": provider_id or "yahoo",
            "bars_added": 0,
            "window": window,
            "status": "failed",
            "detail": f"{type(exc).__name__}: {exc}",
        }
    if result is None:
        return {
            "attempted": True,
            "provider": provider_id or "yahoo",
            "bars_added": 0,
            "window": window,
            "status": "failed",
            "detail": "instrument_not_found",
        }
    if result.status == "success":
        return {
            "attempted": True,
            "provider": provider_id or "yahoo",
            "bars_added": int(result.bars_added),
            "window": window,
            "status": "completed",
            "detail": f"bars_added={result.bars_added}",
        }
    return {
        "attempted": True,
        "provider": provider_id or "yahoo",
        "bars_added": int(result.bars_added or 0),
        "window": window,
        "status": "failed",
        "detail": str(result.error or f"sync_status={result.status}"),
    }


def _combine_backfill_results(
    per_symbol: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    if not per_symbol:
        return {
            "attempted": False,
            "status": "not_needed",
            "detail": "",
            "perSymbol": {},
        }
    statuses = [str(row.get("status") or "") for row in per_symbol.values()]
    if all(status == "completed" for status in statuses):
        status = "completed"
    elif any(status == "failed" for status in statuses):
        status = "failed"
    else:
        status = "unavailable"
    detail = "; ".join(
        f"{sym}:{row.get('status')}:{row.get('detail') or ''}"
        for sym, row in sorted(per_symbol.items())
    )
    return {
        "attempted": True,
        "status": status,
        "detail": detail,
        "perSymbol": {
            str(sym): dict(row) for sym, row in sorted(per_symbol.items())
        },
    }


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
    value_instrument_id = str(pack.get("valueInstrumentId") or "").strip()
    allow_sector_as_of_fallback = pack.get("allowSectorAsOfFallback") is True
    if isinstance(pack.get("barsBySymbol"), dict) and pack["barsBySymbol"]:
        pack["barsSource"] = BARS_SOURCE_CLIENT
        if value_symbol or value_instrument_id:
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
            allow_sector_as_of_fallback=allow_sector_as_of_fallback,
        )
        await _maybe_attach_mode_b_lab_pool(pack, session)
        return pack

    universe = [
        str(s).strip().upper() for s in (pack.get("universe") or []) if str(s).strip()
    ]
    t0 = str(pack.get("t0") or "")[:10]
    t1 = str(pack.get("t1") or "")[:10]
    if value_instrument_id:
        canonical = await resolve_canonical_instrument_by_id(
            session, value_instrument_id
        )
        canonical_symbol = str(canonical.symbol or "").strip().upper()
        if not canonical_symbol:
            raise RuntimeError(
                f"pit_instrument_symbol_missing:{value_instrument_id}"
            )
        requested_symbol = value_symbol or (
            universe[0] if len(universe) == 1 else ""
        )
        if requested_symbol and canonical_symbol != requested_symbol:
            # Identidad canónica por id manda; el ticker solicitado era obsoleto.
            pack["valueSymbol"] = canonical_symbol
            pack["universe"] = [canonical_symbol]
            universe = [canonical_symbol]
            value_symbol = canonical_symbol
            gaps = [
                str(gap).strip()
                for gap in (pack.get("declaredGaps") or [])
                if str(gap).strip()
            ]
            gaps.append("pit_instrument_symbol_mismatch")
            pack["declaredGaps"] = sorted(set(gaps))
        logical_key = canonical_symbol
        if not universe:
            universe = [logical_key]
            pack["universe"] = [logical_key]
            if value_symbol:
                pack["valueSymbol"] = logical_key
                value_symbol = logical_key
        if universe[0] != logical_key:
            raise RuntimeError(
                f"pit_instrument_symbol_mismatch:{universe[0]}->{logical_key}"
            )
        instruments = {
            logical_key: CanonicalInstrument(
                key=logical_key,
                instrument_id=canonical.instrument_id,
                symbol=canonical.symbol,
                currency=canonical.currency,
                exchange=canonical.exchange,
                country=canonical.country,
                yahoo_symbol=canonical.yahoo_symbol,
            )
        }
    else:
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
    manifest: Any | None = None
    if calendar_venue:
        try:
            manifest = _resolve_runtime_calendar_manifest(calendar_venue)
        except Exception:  # noqa: BLE001 — execute fallará cerrado después
            logger.warning(
                "dia_d_sim_run calendar manifest unavailable venue=%s",
                calendar_venue,
                exc_info=True,
            )
            manifest = None

    requested_start = date.fromisoformat(t0)
    requested_end = date.fromisoformat(t1)
    reasons: set[str] = set()
    candidate_start = requested_start
    candidate_end = requested_end
    coverage_start, coverage_end = _manifest_coverage(manifest)
    if coverage_start is not None and candidate_start < coverage_start:
        candidate_start = coverage_start
        reasons.add("calendar_coverage_start")
    if coverage_end is not None and candidate_end > coverage_end:
        candidate_end = coverage_end
        reasons.add("calendar_coverage_end")
    # El recorte por fecha de trial no aplica al estudio por valor: el horizonte
    # lo limita el mercado certificado. El ledger solo acota walks de cartera
    # basados en trials (no reconstruyen el embudo).
    if value_symbol:
        pack["studyExperiment"] = (
            "walk_forward"
            if str(pack.get("mode") or "A").strip().upper() == "B"
            else "counterfactual"
        )
    if candidate_start > candidate_end:
        raise RuntimeError(
            f"effective_window_empty:{t0}..{t1}:"
            f"disponible {candidate_start.isoformat()}..{candidate_end.isoformat()}"
        )

    lookback_start = candidate_start - timedelta(days=_WINDOW_LOOKBACK_DAYS)
    pg_bars_by_symbol = await _load_ohlcv_bars_for_window(
        session,
        canonical_ids=canonical_ids,
        logical_by_canonical=logical_by_canonical,
        start_date=lookback_start,
        end_date=candidate_end,
    )

    # Backfill si faltan sesiones esperadas o histórico mínimo de liquidez.
    expected_sessions = _calendar_sessions(candidate_start, candidate_end, manifest)
    days_by_symbol = {
        sym: _bar_days(pg_bars_by_symbol.get(sym, [])) for sym in universe
    }
    missing_symbols: list[str] = []
    min_liquidity = int(MIN_LIQUIDITY_ADV_SESSIONS)
    for sym in universe:
        sym_days = days_by_symbol.get(sym, set())
        missing_expected = any(day not in sym_days for day in expected_sessions)
        prior_count = sum(1 for day in sym_days if day <= candidate_start)
        if missing_expected or prior_count < min_liquidity:
            missing_symbols.append(sym)

    if missing_symbols:
        backfill_per_symbol: dict[str, dict[str, Any]] = {}
        for sym in missing_symbols:
            instrument = instruments.get(sym)
            backfill_window = {
                "from": lookback_start.isoformat(),
                "to": candidate_end.isoformat(),
            }
            if instrument is None:
                backfill_per_symbol[sym] = {
                    "attempted": True,
                    "provider": None,
                    "bars_added": 0,
                    "window": backfill_window,
                    "status": "unavailable",
                    "detail": "instrument_missing",
                }
                continue
            try:
                backfill_per_symbol[sym] = await _backfill_instrument_bars(
                    session,
                    instrument,
                    from_date=lookback_start,
                    to_date=candidate_end,
                )
            except Exception as exc:  # noqa: BLE001 — backfill nunca tumba el run
                backfill_per_symbol[sym] = {
                    "attempted": True,
                    "provider": None,
                    "bars_added": 0,
                    "window": backfill_window,
                    "status": "failed",
                    "detail": f"{type(exc).__name__}: {exc}",
                }
        backfill = _combine_backfill_results(backfill_per_symbol)
        if backfill.get("attempted"):
            backfill_status = str(backfill.get("status") or "")
            if backfill_status == "failed":
                reasons.add("backfill_failed")
            elif backfill_status == "unavailable":
                reasons.add("backfill_unavailable")
        pg_bars_by_symbol = await _load_ohlcv_bars_for_window(
            session,
            canonical_ids=canonical_ids,
            logical_by_canonical=logical_by_canonical,
            start_date=lookback_start,
            end_date=candidate_end,
        )
        days_by_symbol = {
            sym: _bar_days(pg_bars_by_symbol.get(sym, [])) for sym in universe
        }
    else:
        backfill = {
            "attempted": False,
            "status": "not_needed",
            "detail": "",
            "perSymbol": {},
        }

    # Defensa en profundidad: tope servidor (6000) vs tope cliente (800).
    for sym, rows in pg_bars_by_symbol.items():
        if len(rows) > MAX_SERVER_BARS_PER_SYMBOL:
            raise RuntimeError(
                f"OHLCV {sym} supera tope defensivo de "
                f"{MAX_SERVER_BARS_PER_SYMBOL} barras"
            )

    common_days: set[date] | None = None
    for sym in universe:
        sym_days = {
            day
            for day in days_by_symbol.get(sym, set())
            if candidate_start <= day <= candidate_end
        }
        common_days = sym_days if common_days is None else (common_days & sym_days)
    common_days = common_days or set()

    if not expected_sessions:
        expected_sessions = sorted(common_days)
    if not expected_sessions:
        raise RuntimeError(
            f"bars_history_missing:{','.join(universe)}:"
            f"{candidate_start.isoformat()}..{candidate_end.isoformat()}"
        )
    expected_end_session = expected_sessions[-1]
    if expected_end_session in common_days:
        effective_end = expected_end_session
    else:
        available_before_end = [day for day in common_days if day <= expected_end_session]
        if not available_before_end:
            raise RuntimeError(
                f"bars_history_missing:{','.join(universe)}:"
                f"{candidate_start.isoformat()}..{candidate_end.isoformat()}"
            )
        effective_end = max(available_before_end)
        reasons.add("bars_history_end")

    usable_sessions = [day for day in expected_sessions if day <= effective_end]
    missing_indices = [
        idx for idx, day in enumerate(usable_sessions) if day not in common_days
    ]
    start_idx = (missing_indices[-1] + 1) if missing_indices else 0
    if start_idx >= len(usable_sessions):
        raise RuntimeError(
            f"bars_gap_skipped_all:{','.join(universe)}:"
            f"{candidate_start.isoformat()}..{effective_end.isoformat()}"
        )
    while start_idx < len(usable_sessions):
        start_day = usable_sessions[start_idx]
        has_liquidity = all(
            sum(1 for day in days_by_symbol.get(sym, set()) if day <= start_day)
            >= min_liquidity
            for sym in universe
        )
        if has_liquidity:
            break
        start_idx += 1
    if start_idx >= len(usable_sessions):
        raise RuntimeError(f"bars_liquidity_unavailable:{','.join(universe)}")

    effective_start = usable_sessions[start_idx]
    expected_first_session = usable_sessions[0]
    if effective_start > expected_first_session:
        if missing_indices:
            reasons.add("bars_gap_skipped")
            if expected_first_session == candidate_start and (
                candidate_start not in common_days
            ):
                reasons.add("bars_history_start")
        else:
            reasons.add("liquidity_lookback_min_sessions")

    effective_session_days = usable_sessions[start_idx:]
    if len(effective_session_days) > MAX_DIA_D_SIM_TRADING_DAYS:
        effective_session_days = effective_session_days[-MAX_DIA_D_SIM_TRADING_DAYS:]
        effective_start = effective_session_days[0]
        reasons.add("max_trading_days_safety_cap")

    effective_t0 = effective_start.isoformat()
    effective_t1 = effective_end.isoformat()
    limited = bool(reasons)
    window_resolution: dict[str, Any] = {
        "requestedWindow": {"t0": t0, "t1": t1},
        "effectiveWindow": {
            "t0": effective_t0,
            "t1": effective_t1,
            "sessions": len(effective_session_days),
        },
        "windowFallback": {
            "limited": limited,
            "reasons": sorted(reasons),
            "backfill": backfill,
        },
    }
    pack["_windowResolution"] = window_resolution
    pack["t0"] = effective_t0
    pack["t1"] = effective_t1

    # Auto-expansión de maxTradingDays: nunca truncar por el default 260.
    try:
        requested_max_days = int(pack.get("maxTradingDays") or 0)
    except (TypeError, ValueError):
        requested_max_days = 0
    effective_max_days = min(
        MAX_DIA_D_SIM_TRADING_DAYS,
        max(requested_max_days, len(effective_session_days)),
    )
    if effective_max_days > 0:
        pack["maxTradingDays"] = effective_max_days

    pack["barsBySymbol"] = pg_bars_by_symbol
    pack["barsSource"] = BARS_SOURCE_POSTGRES
    t0 = effective_t0
    t1 = effective_t1
    if value_symbol:
        quality = await _evaluate_pack_quality(
            session,
            pack,
            symbol=value_symbol,
            instruments=instruments,
            requested_start=requested_start.isoformat(),
        )
        pack["qualityGate"] = quality
        if not quality.get("passed"):
            raise RuntimeError(
                "quality_gate_failed:"
                + ",".join(str(r) for r in (quality.get("reasons") or []))
            )
        if str(pack.get("mode") or "A").strip().upper() == "B":
            _shift_walk_forward_t0_for_funnel_warmup(
                pack,
                bars=pg_bars_by_symbol.get(value_symbol) or [],
                reasons=reasons,
            )
            t0 = str(pack.get("t0") or t0)
            window_resolution = pack.get("_windowResolution") or window_resolution
        await _attach_study_fa_by_day(
            session,
            pack,
            symbol=value_symbol,
            instruments=instruments,
            bars=pg_bars_by_symbol.get(value_symbol) or [],
        )

    await _freeze_pit_binding_context(
        pack,
        session,
        universe=universe,
        t0=t0,
        bars_by_symbol=pg_bars_by_symbol,
        instruments=instruments,
        allow_sector_as_of_fallback=allow_sector_as_of_fallback,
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


def _shift_walk_forward_t0_for_funnel_warmup(
    pack: dict[str, Any],
    *,
    bars: Sequence[Mapping[str, Any]],
    reasons: set[str],
) -> None:
    """El embudo pide 60 barras ≤ D. Si t0 no las tiene, se avanza y se declara."""
    t0 = str(pack.get("t0") or "")[:10]
    t1 = str(pack.get("t1") or "")[:10]
    if not t0 or not t1:
        return
    days = sorted(
        {
            str(bar.get("timestamp") or "")[:10]
            for bar in bars
            if str(bar.get("timestamp") or "")[:10]
        }
    )
    warmup: str | None = None
    for day in days:
        if day < t0 or day > t1:
            continue
        if sum(1 for prior in days if prior <= day) >= 60:
            warmup = day
            break
    if warmup is None or warmup <= t0:
        return
    pack["t0"] = warmup
    reasons.add("funnel_warmup_sessions")
    resolution = pack.get("_windowResolution")
    if isinstance(resolution, dict):
        effective = dict(resolution.get("effectiveWindow") or {})
        effective["t0"] = warmup
        resolution["effectiveWindow"] = effective
        fallback = dict(resolution.get("windowFallback") or {})
        fallback_reasons = set(fallback.get("reasons") or [])
        fallback_reasons.add("funnel_warmup_sessions")
        fallback["reasons"] = sorted(fallback_reasons)
        fallback["limited"] = True
        resolution["windowFallback"] = fallback
        pack["_windowResolution"] = resolution
    _extend_declared_gaps(pack, ["funnel_warmup_sessions"])


def _extend_declared_gaps(pack: dict[str, Any], gaps: list[str]) -> None:
    """Añade huecos declarados sin borrar los ya acumulados en el pack."""
    existing = [
        str(gap).strip()
        for gap in (pack.get("declaredGaps") or [])
        if str(gap).strip()
    ]
    existing.extend(str(gap).strip() for gap in gaps if str(gap).strip())
    pack["declaredGaps"] = sorted(set(existing))


async def _evaluate_pack_quality(
    session: AsyncSession,
    pack: dict[str, Any],
    *,
    symbol: str,
    instruments: Mapping[str, Any],
    requested_start: str,
) -> dict[str, Any]:
    """Carga barras con adj_close y evalúa el gate de calidad del valor."""
    from bolsa_application.dia_d_study_quality import evaluate_value_quality
    from bolsa_infrastructure.database.models.tables import OhlcvBarRow

    instrument = instruments.get(symbol)
    instrument_id = getattr(instrument, "instrument_id", None) if instrument else None
    bars: list[dict[str, Any]] = []
    if instrument_id:
        rows = (
            await session.execute(
                select(
                    OhlcvBarRow.timestamp,
                    OhlcvBarRow.open,
                    OhlcvBarRow.high,
                    OhlcvBarRow.low,
                    OhlcvBarRow.close,
                    OhlcvBarRow.volume,
                    OhlcvBarRow.adj_close,
                )
                .where(
                    OhlcvBarRow.instrument_id == instrument_id,
                    OhlcvBarRow.timeframe == "1d",
                )
                .order_by(OhlcvBarRow.timestamp.asc())
            )
        ).all()
        for ts, open_, high, low, close, volume, adj in rows:
            day = (
                ts.astimezone(UTC).date().isoformat()
                if isinstance(ts, datetime)
                else str(ts)[:10]
            )
            bars.append(
                {
                    "timestamp": f"{day}T00:00:00Z",
                    "open": float(open_),
                    "high": float(high),
                    "low": float(low),
                    "close": float(close),
                    "volume": float(volume or 0),
                    "adj_close": float(adj) if adj is not None else None,
                }
            )
    if not bars:
        bars = list((pack.get("barsBySymbol") or {}).get(symbol) or [])
    report = evaluate_value_quality(
        instrument_id=str(instrument_id or ""),
        symbol=symbol,
        exchange=getattr(instrument, "exchange", None) if instrument else None,
        yahoo_symbol=getattr(instrument, "yahoo_symbol", None) if instrument else None,
        country=getattr(instrument, "country", None) if instrument else None,
        bars=bars,
        requested_start=requested_start,
    )
    return report.as_dict()


async def _attach_study_fa_by_day(
    session: AsyncSession,
    pack: dict[str, Any],
    *,
    symbol: str,
    instruments: Mapping[str, Any],
    bars: Sequence[Mapping[str, Any]],
) -> None:
    """Precalcula FA as-of cada sesión del pack. Sin pack de estados: missing."""
    from bolsa_application.dia_d_study_fa import evaluate_fa_as_of
    from bolsa_infrastructure.database.models.tables import InstrumentRow

    instrument = instruments.get(symbol)
    instrument_id = str(getattr(instrument, "instrument_id", "") or "")
    snapshot = None
    if instrument_id:
        row = await session.get(InstrumentRow, instrument_id)
        if row is not None and isinstance(row.profile_snapshot, dict):
            snapshot = row.profile_snapshot
    close_by_day: dict[str, float] = {}
    days: list[str] = []
    for bar in bars:
        day = str(bar.get("timestamp") or "")[:10]
        if not day:
            continue
        days.append(day)
        try:
            close_by_day[day] = float(bar.get("close") or 0)
        except (TypeError, ValueError):
            continue
    t0 = str(pack.get("t0") or "")[:10]
    t1 = str(pack.get("t1") or "")[:10]
    fa_by_day: dict[str, Any] = {}
    for day in days:
        if t0 and day < t0:
            continue
        if t1 and day > t1:
            continue
        decision = evaluate_fa_as_of(
            instrument_id=instrument_id or symbol,
            ticker=symbol,
            as_of=day,
            profile_snapshot=snapshot,
            close_price=close_by_day.get(day),
        )
        fa_by_day[day] = decision.as_dict()
    pack["studyFaByDay"] = fa_by_day


async def _resolve_counterfactual_finalist(
    session: AsyncSession,
    *,
    instrument_id: str,
    symbol: str,
) -> dict[str, Any] | None:
    """Finalista #1 actual (F-hoy) para el contrafactual congelado."""
    from bolsa_analytics.signals.preset_catalog import (
        is_valid_preset_key,
        strategy_definition_from_preset,
    )
    from bolsa_infrastructure.database.models.tables import StrategyDefinitionRow
    from bolsa_infrastructure.database.repositories.instrument_strategy_top_repository import (
        SqlAlchemyInstrumentStrategyTopRepository,
    )

    try:
        top = await SqlAlchemyInstrumentStrategyTopRepository(session).get(
            instrument_id, "1d"
        )
    except Exception:  # noqa: BLE001 — sesión hermética: se continúa al fallback
        return None
    if top is None or not top.slots:
        return None
    slot = None
    for raw in top.slots:
        if isinstance(raw, dict) and int(raw.get("rank") or 0) == 1:
            slot = raw
            break
    if slot is None and isinstance(top.slots[0], dict):
        slot = top.slots[0]
    if not isinstance(slot, dict):
        return None
    def_id = str(slot.get("strategyDefinitionId") or slot.get("strategy_definition_id") or "").strip()
    preset = str(slot.get("presetKey") or slot.get("preset_key") or slot.get("strategyType") or "").strip()
    executable = None
    if def_id:
        def_row = await session.get(StrategyDefinitionRow, def_id)
        if def_row is not None and isinstance(def_row.definition, dict):
            executable = dict(def_row.definition)
            executable.setdefault("id", def_id)
    if executable is None and preset and is_valid_preset_key(preset):
        executable = strategy_definition_from_preset(preset, [symbol])
        if def_id:
            executable["id"] = def_id
    return executable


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

    bars = list((pack.get("barsBySymbol") or {}).get(symbol) or [])
    if mode == "B":
        from bolsa_application.dia_d_sim_lab_pool import lab_candidates_to_payload
        from bolsa_application.dia_d_study_funnel import run_study_funnel_as_of

        funnel = run_study_funnel_as_of(symbol=symbol, bars=bars, as_of=as_of)
        pack["studyFunnel"] = funnel.as_dict()
        pack["studyFunnelWalk"] = True
        if funnel.operating and funnel.candidates:
            pack["labCandidates"] = lab_candidates_to_payload(funnel.candidates)
            pack["labPoolSource"] = LAB_POOL_SOURCE_STUDY_FUNNEL
            pack["labPoolTopK"] = max(1, len(funnel.candidates))
            operating_exe = dict(funnel.operating.get("executable") or {})
            pack["executables"] = {symbol: operating_exe}
            operating_version = (
                funnel.operating.get("strategyVersion")
                or operating_exe.get("version")
            )
            pack["strategyIdentity"] = {
                "mode": "B",
                "source": LAB_POOL_SOURCE_STUDY_FUNNEL,
                "symbol": symbol,
                "asOf": as_of,
                "selection": "headless_funnel_as_of_d",
                "presetKey": funnel.operating.get("presetKey"),
                "strategyDefinitionId": funnel.operating.get("strategyDefinitionId"),
                "strategyVersion": (
                    str(operating_version).strip()
                    if operating_version is not None and str(operating_version).strip()
                    else None
                ),
                "top3": list(funnel.top3),
            }
            _extend_declared_gaps(pack, list(funnel.gaps))
            return
        _extend_declared_gaps(pack, list(funnel.gaps) or ["funnel_no_scored_presets"])
        raise ValueStrategyNotResolvedError(
            f"strategy_not_resolved: {symbol} embudo headless sin TOP-3 a {as_of}"
        )

    if mode == "A":
        finalist = await _resolve_counterfactual_finalist(
            session, instrument_id=canonical_symbol, symbol=symbol
        )
        if finalist is not None:
            pack["executables"] = {symbol: finalist}
            finalist_version = finalist.get("version")
            pack["strategyIdentity"] = {
                "mode": "A",
                "source": "finalist_hoy",
                "symbol": symbol,
                "asOf": as_of,
                "selection": "frozen_finalist_hoy",
                "presetKey": finalist.get("presetKey"),
                "strategyDefinitionId": finalist.get("id"),
                "strategyVersion": (
                    str(finalist_version).strip()
                    if finalist_version is not None and str(finalist_version).strip()
                    else None
                ),
            }
            return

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
        _extend_declared_gaps(pack, strategy_identity_gaps(identity))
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
        _extend_declared_gaps(pack, gaps)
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
        _extend_declared_gaps(pack, strategy_identity_gaps(identity))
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
        window_resolution = pack.pop("_windowResolution", None)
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
                pack_lab
                if pack_lab
                in {LAB_POOL_SOURCE_RESEARCH_TRIALS, LAB_POOL_SOURCE_STUDY_FUNNEL}
                else None
            ),
            should_abort=cancel_event.is_set,
            on_day_progress=lambda p: progress_q.put(dict(p)),
            calendar_manifest_resolver=_run_calendar_resolver,
            window_resolution=(
                window_resolution if isinstance(window_resolution, Mapping) else None
            ),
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
            # Fencing transaccional: solo el dueño del attempt escribe feedback/estado.
            locked = await repo.lock_attempt(claimed.id, expected_attempt=expected)
            if not locked:
                await session.rollback()
                logger.warning(
                    "dia_d_sim_run attempt_mismatch id=%s attempt=%s",
                    claimed.id,
                    expected,
                )
                applied = False
            elif result.get("aborted"):
                applied = await repo.mark_cancelled(
                    claimed.id,
                    result=result,
                    expected_attempt=expected,
                    progress=terminal_progress,
                )
            else:
                payload = claimed.payload if isinstance(claimed.payload, dict) else {}
                value_symbol = str(
                    result.get("valueSymbol") or payload.get("valueSymbol") or ""
                ).strip()
                instrument_id = str(payload.get("valueInstrumentId") or "").strip()
                if value_symbol and not result.get("aborted"):
                    try:
                        from bolsa_application.dia_d_study_feedback import (
                            persist_study_feedback_after_run,
                        )

                        if not instrument_id:
                            instrument_id = value_symbol
                        # Savepoint: si falla el diario se revierte solo el feedback,
                        # sin asientos parciales, y el run puede completarse igual.
                        async with session.begin_nested():
                            await persist_study_feedback_after_run(
                                session,
                                run_id=claimed.id,
                                account_id=claimed.account_id,
                                instrument_id=instrument_id,
                                symbol=value_symbol,
                                experiment=str(
                                    result.get("studyExperiment") or ""
                                ).strip(),
                                result=result,
                            )
                    except Exception:  # noqa: BLE001 — el run no se pierde si el diario falla
                        logger.exception(
                            "dia_d_study_feedback failed id=%s", claimed.id
                        )
                        result["feedbackApplied"] = False
                        result["feedbackJournalRecorded"] = False
                        result["feedbackSkipReason"] = "journal_write_failed"
                applied = await repo.complete(
                    claimed.id,
                    result,
                    input_hash=str(result.get("inputHash") or "") or None,
                    expected_attempt=expected,
                    progress=terminal_progress,
                )
            if not applied:
                if locked:
                    logger.warning(
                        "dia_d_sim_run attempt_mismatch id=%s attempt=%s",
                        claimed.id,
                        expected,
                    )
                    await session.rollback()
            else:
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

"""Servicio de aplicación: preflight PIT de Sim Walk (solo lectura).

Recoge inputs reales de BD (resolución canónica, observaciones de sector PIT,
barras OHLCV y ``profile_snapshot`` con FA PIT) y construye el informe con el
motor puro ``build_pit_preflight_report``. Lo reutilizan tanto la ruta API
``GET /api/v1/dia-d-sim/pit-preflight`` como el CLI
``apps/api-python/scripts/dia_d_sim_pit_preflight.py`` sin duplicar lógica.

No escribe en base de datos ni ejecuta migraciones.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_application.dia_d_sim_pit_preflight import (
    PitPreflightInstrument,
    build_pit_preflight_report,
    empty_preflight_report,
    gap_message,
    summarize_fa_pit,
)

__all__ = ["blocked_pit_preflight_report", "collect_pit_preflight_report"]


def _blocked_report(
    *,
    t0: str,
    gaps: Sequence[str],
    universe_mode: str | None,
    universe_source: str | None,
) -> dict[str, Any]:
    report = empty_preflight_report(t0=t0)
    codes = [str(gap) for gap in gaps if str(gap).strip()]
    report["gaps"] = codes
    report["blockingGaps"] = list(codes)
    report["gapMessages"] = [gap_message(code) for code in codes]
    if universe_mode is not None:
        report["universeMode"] = universe_mode
    if universe_source is not None:
        report["universeSource"] = universe_source
    return report


def blocked_pit_preflight_report(
    *,
    t0: str,
    gaps: Sequence[str],
    universe_mode: str | None = None,
    universe_source: str | None = None,
) -> dict[str, Any]:
    """Informe bloqueado para fallos previos a la consulta de instrumentos."""
    return _blocked_report(
        t0=t0,
        gaps=gaps,
        universe_mode=universe_mode,
        universe_source=universe_source,
    )


def _finite_positive(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value <= 0 or value != value or value in (float("inf"), float("-inf")):
        return None
    return value


def _last_close_as_of(
    bars: Sequence[Mapping[str, Any]], *, t0: str
) -> float | None:
    best_day = ""
    best_close: float | None = None
    for bar in bars:
        day = str(bar.get("timestamp") or "")[:10]
        if not day or day > t0 or day < best_day:
            continue
        close = _finite_positive(bar.get("close"))
        if close is None:
            continue
        best_day = day
        best_close = close
    return best_close


async def collect_pit_preflight_report(
    session: AsyncSession,
    *,
    identifiers: Sequence[str],
    t0: str,
    allow_sector_as_of_fallback: bool = False,
    universe_mode: str | None = None,
    universe_source: str | None = None,
) -> dict[str, Any]:
    """Construye el informe de preflight PIT para ``identifiers`` en ``t0``."""
    from bolsa_infrastructure.database.models.tables import (
        InstrumentRow,
        OhlcvBarRow,
    )
    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        InstrumentResolutionError,
        resolve_canonical_instruments,
    )
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        SqlAlchemyInstrumentSectorObservationRepository,
    )

    t0_text = str(t0 or "").strip()[:10]
    try:
        date.fromisoformat(t0_text)
    except ValueError:
        return _blocked_report(
            t0=t0_text,
            gaps=["t0_invalid"],
            universe_mode=universe_mode,
            universe_source=universe_source,
        )

    cleaned = [
        str(item).strip() for item in identifiers if str(item or "").strip()
    ]
    cleaned = list(dict.fromkeys(cleaned))
    if not cleaned:
        return _blocked_report(
            t0=t0_text,
            gaps=["universe_empty"],
            universe_mode=universe_mode,
            universe_source=universe_source,
        )

    try:
        resolved_map = await resolve_canonical_instruments(session, cleaned)
    except InstrumentResolutionError as exc:
        return _blocked_report(
            t0=t0_text,
            gaps=[str(exc)],
            universe_mode=universe_mode,
            universe_source=universe_source,
        )

    resolved_list = sorted(resolved_map.values(), key=lambda item: item.key)
    if not resolved_list:
        return _blocked_report(
            t0=t0_text,
            gaps=["universe_empty"],
            universe_mode=universe_mode,
            universe_source=universe_source,
        )
    canonical_ids = sorted({item.instrument_id for item in resolved_list})
    logical_by_canonical = {
        item.instrument_id: str(item.key or "").strip().upper()
        for item in resolved_list
    }

    repo = SqlAlchemyInstrumentSectorObservationRepository(session)
    observations = await repo.latest_as_of(canonical_ids, as_of=t0_text)
    if allow_sector_as_of_fallback:
        missing_ids = [
            instrument_id
            for instrument_id in canonical_ids
            if instrument_id not in observations
        ]
        if missing_ids:
            fallback = await repo.latest_available(missing_ids)
            for instrument_id, obs in fallback.items():
                observations.setdefault(instrument_id, obs)
    observations_payload = {
        instrument_id: {
            "sector": obs.sector,
            "asOf": obs.as_of,
            "source": obs.source,
            "sourceReference": obs.source_reference,
            "sourceVersion": obs.source_version,
            "retrievedAt": obs.retrieved_at,
        }
        for instrument_id, obs in observations.items()
    }

    resolved_metadata = {
        str(row_id): (str(exchange or ""), profile_snapshot)
        for row_id, exchange, profile_snapshot in (
            await session.execute(
                select(
                    InstrumentRow.id,
                    InstrumentRow.exchange,
                    InstrumentRow.profile_snapshot,
                ).where(InstrumentRow.id.in_(canonical_ids))
            )
        ).all()
    }

    # Se leen todas las barras del instrumento: la liquidez y la cobertura se
    # evalúan en t0 dentro del motor puro (que excluye barras > t0), mientras
    # que ``earliestCertifiableDate`` necesita los primeros 60 días válidos.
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
            )
            .order_by(OhlcvBarRow.timestamp.asc())
        )
    ).all()
    bars_by_symbol: dict[str, list[dict[str, Any]]] = {
        str(item.key or "").strip().upper(): [] for item in resolved_list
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
        bars_by_symbol.setdefault(logical, []).append(
            {
                "timestamp": f"{day}T00:00:00Z",
                "open": float(open_),
                "high": float(high),
                "low": float(low),
                "close": float(close),
                "volume": float(volume or 0),
            }
        )

    instruments = [
        PitPreflightInstrument(
            key=str(item.key or "").strip().upper(),
            instrument_id=item.instrument_id,
            symbol=item.symbol,
            currency=item.currency,
            exchange=item.exchange,
        )
        for item in resolved_list
    ]

    fa_by_instrument: dict[str, dict[str, Any]] = {}
    for item in resolved_list:
        _exchange, profile_snapshot = resolved_metadata.get(
            item.instrument_id, ("", None)
        )
        logical = str(item.key or "").strip().upper()
        fa_by_instrument[item.instrument_id] = summarize_fa_pit(
            profile_snapshot,
            t0=t0_text,
            instrument_id=item.instrument_id,
            ticker=item.symbol,
            close_price=_last_close_as_of(
                bars_by_symbol.get(logical, []), t0=t0_text
            ),
        )

    report = build_pit_preflight_report(
        t0=t0_text,
        instruments=instruments,
        observations=observations_payload,
        bars_by_symbol=bars_by_symbol,
        fa_by_instrument=fa_by_instrument,
        allow_sector_as_of_fallback=allow_sector_as_of_fallback,
    )
    if universe_mode is not None:
        report["universeMode"] = universe_mode
    if universe_source is not None:
        report["universeSource"] = universe_source
    report["allowSectorAsOfFallback"] = bool(allow_sector_as_of_fallback)
    return report

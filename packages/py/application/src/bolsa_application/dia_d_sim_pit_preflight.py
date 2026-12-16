"""Compuerta de cobertura PIT previa al E2E del Sim Walk (sector + ADV + divisa).

Construye un informe JSON verificable por instrumento reutilizando la misma
resolución canónica de IDs que el worker y ``compute_ohlcv_liquidity_context``.
Cualquier hueco (sin observación de sector <= t0, sin procedencia, menos de 20
sesiones válidas, divisa desconocida o universo con divisas mixtas) hace que
``ok`` sea ``False`` y el CLI salga con código distinto de cero.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from bolsa_application.dia_d_sim_runs import (
    compute_ohlcv_liquidity_context,
    normalize_currency_code,
)

__all__ = [
    "PitPreflightInstrument",
    "build_pit_preflight_report",
]

PREFLIGHT_SCHEMA_VERSION = "dia-d-sim-pit-preflight-v1"


@dataclass(frozen=True, slots=True)
class PitPreflightInstrument:
    key: str
    instrument_id: str
    symbol: str
    currency: str | None


def _field(row: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in row and row[key] is not None:
            return row[key]
    return None


def _bar_day(bar: Any) -> str:
    raw = bar.get("timestamp") if isinstance(bar, Mapping) else getattr(bar, "timestamp", None)
    return str(raw or "").strip()[:10]


def _bar_close_volume(bar: Any) -> tuple[Any, Any]:
    if isinstance(bar, Mapping):
        return bar.get("close"), bar.get("volume")
    return getattr(bar, "close", None), getattr(bar, "volume", None)


def _finite_positive(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value != value or value <= 0:
        return None
    if value in (float("inf"), float("-inf")):
        return None
    return value


def _valid_sessions_and_bars(
    bars: Sequence[Any],
    *,
    t0: date,
) -> tuple[int, int]:
    days: set[str] = set()
    available = 0
    for bar in bars:
        day_text = _bar_day(bar)
        try:
            day_value = date.fromisoformat(day_text)
        except ValueError:
            continue
        if day_value > t0:
            continue
        available += 1
        close, volume = _bar_close_volume(bar)
        if _finite_positive(close) is None or _finite_positive(volume) is None:
            continue
        days.add(day_text)
    return available, len(days)


def build_pit_preflight_report(
    *,
    t0: str,
    instruments: Sequence[PitPreflightInstrument],
    observations: Mapping[str, Mapping[str, Any]],
    bars_by_symbol: Mapping[str, Sequence[Any]],
) -> dict[str, Any]:
    """Informe de cobertura PIT; nunca rellena huecos ni usa valores por defecto."""
    global_gaps: list[str] = []
    t0_text = str(t0 or "").strip()[:10]
    try:
        t0_date: date | None = date.fromisoformat(t0_text)
    except ValueError:
        t0_date = None
        global_gaps.append("t0_invalid")
    if not instruments:
        global_gaps.append("universe_empty")

    rows: list[dict[str, Any]] = []
    known_currencies: set[str] = set()
    ordered = sorted(instruments, key=lambda item: item.key)
    for instrument in ordered:
        gaps: list[str] = []
        key = str(instrument.key or "").strip().upper()
        instrument_id = str(instrument.instrument_id or "").strip()
        currency = normalize_currency_code(instrument.currency)
        if currency is None:
            gaps.append("currency_unknown")
        else:
            known_currencies.add(currency)

        observation = observations.get(instrument_id)
        if observation is None:
            observation = observations.get(key)
        sector = ""
        sector_as_of = ""
        sector_source = ""
        sector_reference = ""
        sector_version = ""
        sector_retrieved_at = ""
        if not isinstance(observation, Mapping):
            gaps.append("sector_missing")
        else:
            sector = str(_field(observation, "sector") or "").strip()
            sector_as_of = str(
                _field(observation, "asOf", "as_of") or ""
            ).strip()[:10]
            sector_source = str(_field(observation, "source") or "").strip()
            sector_reference = str(
                _field(observation, "sourceReference", "source_reference") or ""
            ).strip()
            sector_version = str(
                _field(observation, "sourceVersion", "source_version") or ""
            ).strip()
            sector_retrieved_at = str(
                _field(observation, "retrievedAt", "retrieved_at") or ""
            ).strip()
            if not sector:
                gaps.append("sector_missing")
            try:
                obs_date = date.fromisoformat(sector_as_of)
            except ValueError:
                obs_date = None
                gaps.append("sector_as_of_invalid")
            if t0_date is not None and obs_date is not None and obs_date > t0_date:
                gaps.append("sector_after_t0")
            if not sector_source or not sector_reference:
                gaps.append("sector_provenance_missing")
            if not sector_version:
                gaps.append("sector_provenance_missing")

        bars = bars_by_symbol.get(key) or bars_by_symbol.get(instrument_id) or []
        if t0_date is not None:
            bars_available, valid_sessions = _valid_sessions_and_bars(
                bars, t0=t0_date
            )
        else:
            bars_available, valid_sessions = 0, 0
        liquidity: dict[str, Any] | None = None
        if currency is not None and t0_date is not None:
            liquidity = compute_ohlcv_liquidity_context(
                bars,
                as_of=t0_text,
                currency=currency,
            )
        if liquidity is None and "currency_unknown" not in gaps:
            gaps.append("liquidity_missing")

        rows.append(
            {
                "key": key,
                "instrumentId": instrument_id,
                "symbol": str(instrument.symbol or "").strip(),
                "currency": currency,
                "sector": sector or None,
                "sectorAsOf": sector_as_of or None,
                "sectorSource": sector_source or None,
                "sectorReference": sector_reference or None,
                "sectorSourceVersion": sector_version or None,
                "sectorRetrievedAt": sector_retrieved_at or None,
                "barsAvailable": bars_available,
                "validSessions": valid_sessions,
                "liquidityNotional": (
                    float(liquidity["liquidityNotional"])
                    if liquidity is not None
                    else None
                ),
                "liquidityAsOf": (
                    str(liquidity["liquidityAsOf"])
                    if liquidity is not None
                    else None
                ),
                "liquidityBasis": (
                    str(liquidity["liquidityBasis"])
                    if liquidity is not None
                    else None
                ),
                "liquiditySessions": (
                    int(liquidity["liquiditySessions"])
                    if liquidity is not None
                    else 0
                ),
                "liquidityCurrency": (
                    str(liquidity["liquidityCurrency"])
                    if liquidity is not None and "liquidityCurrency" in liquidity
                    else None
                ),
                "gaps": gaps,
            }
        )

    if len(known_currencies) > 1:
        mixed = "currency_mixed:" + ",".join(sorted(known_currencies))
        global_gaps.append(mixed)
        for row in rows:
            row["gaps"].append("currency_mixed")

    ok = (
        bool(rows)
        and not global_gaps
        and all(not row["gaps"] for row in rows)
    )
    return {
        "schemaVersion": PREFLIGHT_SCHEMA_VERSION,
        "ok": ok,
        "t0": t0_text,
        "gaps": global_gaps,
        "instruments": rows,
    }

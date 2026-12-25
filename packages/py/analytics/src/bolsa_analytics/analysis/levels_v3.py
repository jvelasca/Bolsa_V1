"""Contrato v3 de trazabilidad de pivots (BK-PACK-03).

No modifica ``levels_v1`` ni el contrato congelado ``analysis_pack_v2``. Publica
OHLC de la vela de referencia, su sesión de mercado y ``availableAt``; una vela
no disponible en el corte as-of no genera nivel.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any

from bolsa_analytics.analysis.levels_v1 import PriceLevel, resolve_targets
from bolsa_analytics.indicators.compute import OhlcvBar

PIVOT_LEVEL_VERSION_V3 = "pivot_level_v3"


def _parse_iso(value: str) -> datetime:
    text = value.strip()
    if len(text) == 10:
        return datetime.combine(date.fromisoformat(text), time.min, tzinfo=UTC)
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def is_available_at(timestamp: str, as_of: str | None) -> bool:
    """True si la vela está disponible en el corte as-of (fecha civil o instante ISO)."""
    if as_of is None:
        return True
    limit_text = as_of.strip()
    if len(limit_text) == 10:
        limit = datetime.combine(
            date.fromisoformat(limit_text),
            time(23, 59, 59, 999999),
            tzinfo=UTC,
        )
    else:
        limit = _parse_iso(limit_text)
    return _parse_iso(timestamp) <= limit


@dataclass(frozen=True, slots=True)
class PivotTraceV3:
    """Vela de referencia del pivote con procedencia temporal explícita."""

    timestamp: str
    open: float
    high: float
    low: float
    close: float
    session: str
    available_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "open": round(self.open, 6),
            "high": round(self.high, 6),
            "low": round(self.low, 6),
            "close": round(self.close, 6),
            "session": self.session,
            "availableAt": self.available_at,
        }


@dataclass(frozen=True, slots=True)
class PriceLevelV3:
    """Nivel de precio v3 con trazabilidad de la vela anterior."""

    price: float
    method: str
    family: str
    reference_bar: PivotTraceV3

    def to_dict(self) -> dict[str, Any]:
        trace = self.reference_bar
        return {
            "contract": PIVOT_LEVEL_VERSION_V3,
            "price": round(self.price, 6),
            "method": self.method,
            "family": self.family,
            "referenceTimestamp": trace.timestamp,
            "referenceOpen": round(trace.open, 6),
            "referenceHigh": round(trace.high, 6),
            "referenceLow": round(trace.low, 6),
            "referenceClose": round(trace.close, 6),
            "session": trace.session,
            "availableAt": trace.available_at,
        }


def reference_trace_v3(bar: OhlcvBar) -> PivotTraceV3:
    """Procedencia temporal de una barra cerrada: sesión UTC y su instante de disponibilidad."""
    return PivotTraceV3(
        timestamp=bar.timestamp,
        open=bar.open,
        high=bar.high,
        low=bar.low,
        close=bar.close,
        session=_parse_iso(bar.timestamp).date().isoformat(),
        available_at=bar.timestamp,
    )


def _wrap(level: PriceLevel, trace: PivotTraceV3) -> PriceLevelV3:
    return PriceLevelV3(
        price=level.price,
        method=level.method,
        family=level.family,
        reference_bar=trace,
    )


def resolve_targets_v3(
    bars: list[OhlcvBar],
    direction: str,
    *,
    as_of: str | None = None,
) -> tuple[PriceLevelV3 | None, PriceLevelV3 | None]:
    """Objetivos 1 y 2 con pivots de la vela anterior y trazabilidad temporal.

    Si ``as_of`` se informa, solo se usan barras disponibles en ese corte. Si
    faltan barras disponibles o la vela anterior no está disponible, no se
    genera nivel. Las fórmulas y la selección de T1/T2 son las de ``levels_v1``.
    """
    available = (
        bars if as_of is None else [bar for bar in bars if is_available_at(bar.timestamp, as_of)]
    )
    if len(available) < 2 or direction not in {"bullish", "bearish"}:
        return None, None
    first, second = resolve_targets(available, direction)
    if first is None:
        return None, None
    trace = reference_trace_v3(available[-2])
    return _wrap(first, trace), (None if second is None else _wrap(second, trace))

"""Contrato versionado ``analysis_pack_v3`` (BK-PACK-01/02/03).

Versión nueva y aislada: no modifica ``analysis_pack_v2``, ``card_v1``,
``levels_v1`` ni sus goldens. Añade la convención de RSI en serie plana, la
fecha de confirmación de ZigZag y la trazabilidad temporal de pivots.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any

from bolsa_analytics.analysis.levels_v3 import is_available_at
from bolsa_analytics.indicators.compute import OhlcvBar
from bolsa_analytics.indicators.validation import invalid_period, is_positive_finite

ANALYSIS_PACK_VERSION_V3 = "analysis_pack_v3"
ZIGZAG_PIVOT_VERSION_V3 = "zigzag_pivot_v3"
RSI_FLAT_SERIES_CONVENTION_V3 = 50.0
FROZEN_V2_RSI_FLAT_SERIES_VALUE = 100.0


def _parse_iso(value: str) -> datetime:
    text = value.strip()
    if len(text) == 10:
        return datetime.combine(date.fromisoformat(text), time.min, tzinfo=UTC)
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def compute_rsi_v3(closes: list[float], period: int) -> list[float | None]:
    """RSI Wilder v3: serie completamente plana → 50.0 neutro; subida pura → 100.0.

    El resto de la serie conserva la misma media Wilder que ``compute_rsi`` v2.
    Una serie plana no inventa sentimiento: publica el valor neutro declarado.
    """
    if invalid_period(period):
        return [None] * len(closes)
    if not closes:
        return []
    result: list[float | None] = [None]
    avg_gain = 0.0
    avg_loss = 0.0
    for index in range(1, len(closes)):
        change = closes[index] - closes[index - 1]
        gain = change if change > 0 else 0.0
        loss = -change if change < 0 else 0.0
        if index < period:
            avg_gain += gain
            avg_loss += loss
            result.append(None)
            continue
        if index == period:
            avg_gain = (avg_gain + gain) / period
            avg_loss = (avg_loss + loss) / period
        else:
            avg_gain = (avg_gain * (period - 1) + gain) / period
            avg_loss = (avg_loss * (period - 1) + loss) / period
        if avg_loss == 0:
            result.append(100.0 if avg_gain > 0 else RSI_FLAT_SERIES_CONVENTION_V3)
        else:
            result.append(100 - 100 / (1 + avg_gain / avg_loss))
    return result


@dataclass(frozen=True, slots=True)
class ZigzagPivotV3:
    """Pivote ZigZag confirmado con fecha de confirmación y disponibilidad."""

    extreme_index: int
    extreme_timestamp: str
    extreme_date: str
    price: float
    confirmation_index: int
    confirmation_timestamp: str
    confirmation_date: str
    available_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": ZIGZAG_PIVOT_VERSION_V3,
            "extremeIndex": self.extreme_index,
            "extremeTimestamp": self.extreme_timestamp,
            "extremeDate": self.extreme_date,
            "price": self.price,
            "confirmationIndex": self.confirmation_index,
            "confirmationTimestamp": self.confirmation_timestamp,
            "confirmationDate": self.confirmation_date,
            "availableAt": self.available_at,
        }


def compute_zigzag_v3(
    bars: list[OhlcvBar],
    reversal_pct: float = 10.0,
    *,
    as_of: str | None = None,
) -> list[ZigzagPivotV3]:
    """ZigZag v3: solo pivotes confirmados; un pivote no confirmado no entra en as-of.

    ``confirmationIndex`` es la barra que completa el retroceso; el extremo
    conserva su índice y fecha originales. ``availableAt`` es el timestamp de la
    barra de confirmación (cierre en que el pivote ya es conocido).
    """
    available = (
        bars if as_of is None else [bar for bar in bars if is_available_at(bar.timestamp, as_of)]
    )
    n = len(available)
    if n == 0 or not is_positive_finite(reversal_pct):
        return []
    threshold = float(reversal_pct) / 100.0
    candidate_index = 0
    candidate_price = available[0].close
    direction = 0
    confirmed: list[ZigzagPivotV3] = []
    for index in range(1, n):
        high = available[index].high
        low = available[index].low
        if direction >= 0 and high >= candidate_price:
            candidate_index = index
            candidate_price = high
            direction = 1
        elif direction <= 0 and low <= candidate_price:
            candidate_index = index
            candidate_price = low
            direction = -1
        reversed_up = (
            direction == 1
            and candidate_price > 0
            and (candidate_price - low) / candidate_price >= threshold
        )
        reversed_down = (
            direction == -1
            and candidate_price > 0
            and (high - candidate_price) / candidate_price >= threshold
        )
        if reversed_up or reversed_down:
            extreme_ts = available[candidate_index].timestamp
            confirmation_ts = available[index].timestamp
            confirmed.append(
                ZigzagPivotV3(
                    extreme_index=candidate_index,
                    extreme_timestamp=extreme_ts,
                    extreme_date=_parse_iso(extreme_ts).date().isoformat(),
                    price=candidate_price,
                    confirmation_index=index,
                    confirmation_timestamp=confirmation_ts,
                    confirmation_date=_parse_iso(confirmation_ts).date().isoformat(),
                    available_at=confirmation_ts,
                )
            )
            if reversed_up:
                direction = -1
                candidate_index = index
                candidate_price = low
            else:
                direction = 1
                candidate_index = index
                candidate_price = high
    return confirmed


def build_pack_v3_contract(
    bars: list[OhlcvBar],
    *,
    as_of: str | None = None,
    rsi_period: int = 14,
    zigzag_reversal_pct: float = 10.0,
) -> dict[str, Any]:
    """Bloque v3 mínimo y determinista. No altera la ficha v2."""
    available = (
        bars if as_of is None else [bar for bar in bars if is_available_at(bar.timestamp, as_of)]
    )
    gaps: list[str] = []
    if not available:
        gaps.append("Sin barras cerradas disponibles en el corte as-of.")
    closes = [bar.close for bar in available]
    rsi_series = compute_rsi_v3(closes, rsi_period)
    rsi_value = rsi_series[-1] if rsi_series else None
    if rsi_value is None:
        gaps.append("RSI sin dato suficiente en el corte as-of.")
    pivots = compute_zigzag_v3(available, zigzag_reversal_pct, as_of=as_of)
    if not pivots:
        gaps.append("ZigZag sin pivotes confirmados en el corte as-of.")
    return {
        "pack": ANALYSIS_PACK_VERSION_V3,
        "asOf": as_of,
        "rsi": {
            "period": rsi_period,
            "flatSeriesConvention": RSI_FLAT_SERIES_CONVENTION_V3,
            "value": rsi_value,
        },
        "zigzag": {
            "reversalPct": zigzag_reversal_pct,
            "pivots": [pivot.to_dict() for pivot in pivots],
        },
        "frozenV2": {
            "pack": "analysis_pack_v2",
            "rsiFlatSeriesValue": FROZEN_V2_RSI_FLAT_SERIES_VALUE,
            "modified": False,
        },
        "gaps": gaps,
    }

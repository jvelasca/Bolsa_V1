"""Referencia numérica independiente del contrato analysis_pack_v3.

No importa ``bolsa_analytics``. Repite las fórmulas desde la convención
declarada del contrato v3 para comparar contra el motor.
"""

from __future__ import annotations

from typing import Any

Bar = dict[str, float | str]
Series = list[float | None]


def rsi_v3(values: list[float], period: int) -> Series:
    """Wilder v3: plano perfecto (ganancia y pérdida medias 0) → 50.0."""
    if period < 1 or not values:
        return [None] * len(values)
    out: Series = [None]
    avg_gain = 0.0
    avg_loss = 0.0
    for index in range(1, len(values)):
        change = values[index] - values[index - 1]
        gain = change if change > 0 else 0.0
        loss = -change if change < 0 else 0.0
        if index < period:
            avg_gain += gain
            avg_loss += loss
            out.append(None)
            continue
        if index == period:
            avg_gain = (avg_gain + gain) / period
            avg_loss = (avg_loss + loss) / period
        else:
            avg_gain = (avg_gain * (period - 1) + gain) / period
            avg_loss = (avg_loss * (period - 1) + loss) / period
        if avg_loss == 0:
            out.append(100.0 if avg_gain > 0 else 50.0)
        else:
            out.append(100 - 100 / (1 + avg_gain / avg_loss))
    return out


def zigzag_pivots_v3(
    bars: list[Bar],
    reversal_pct: float = 10.0,
    *,
    as_of: str | None = None,
) -> list[dict[str, Any]]:
    """Pivotes ZigZag con confirmación explícita y corte as-of por timestamp."""
    available = [
        bar
        for bar in bars
        if as_of is None or str(bar["timestamp"])[:10] <= as_of[:10]
    ]
    n = len(available)
    if n == 0 or reversal_pct <= 0:
        return []
    threshold = float(reversal_pct) / 100.0
    candidate_index = 0
    candidate_price = float(available[0]["close"])
    direction = 0
    confirmed: list[dict[str, Any]] = []
    for index in range(1, n):
        high = float(available[index]["high"])
        low = float(available[index]["low"])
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
            extreme_ts = str(available[candidate_index]["timestamp"])
            confirmation_ts = str(available[index]["timestamp"])
            confirmed.append(
                {
                    "extremeIndex": candidate_index,
                    "extremeTimestamp": extreme_ts,
                    "extremeDate": extreme_ts[:10],
                    "price": candidate_price,
                    "confirmationIndex": index,
                    "confirmationTimestamp": confirmation_ts,
                    "confirmationDate": confirmation_ts[:10],
                    "availableAt": confirmation_ts,
                }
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


def pivot_sets_v3(bar: Bar) -> dict[str, dict[str, float]]:
    high = float(bar["high"])
    low = float(bar["low"])
    close = float(bar["close"])
    span = high - low
    standard_p = (high + low + close) / 3
    woodie_p = (high + low + 2 * close) / 4
    return {
        "standard": {
            "r1": 2 * standard_p - low,
            "r2": standard_p + span,
            "s1": 2 * standard_p - high,
            "s2": standard_p - span,
        },
        "woodie": {
            "r1": 2 * woodie_p - low,
            "r2": woodie_p + span,
            "s1": 2 * woodie_p - high,
            "s2": woodie_p - span,
        },
        "camarilla": {
            "r1": close + span * 1.1 / 12,
            "r2": close + span * 1.1 / 6,
            "s1": close - span * 1.1 / 12,
            "s2": close - span * 1.1 / 6,
        },
        "fibonacci": {
            "r1": standard_p + 0.382 * span,
            "r2": standard_p + 0.618 * span,
            "s1": standard_p - 0.382 * span,
            "s2": standard_p - 0.618 * span,
        },
    }


def expected_targets_v3(
    bars: list[Bar],
    direction: str,
    *,
    as_of: str | None = None,
) -> list[dict[str, Any]]:
    """T1/T2 esperados con trazabilidad de la vela anterior (corte as-of por fecha)."""
    available = [
        bar
        for bar in bars
        if as_of is None or str(bar["timestamp"])[:10] <= as_of[:10]
    ]
    if len(available) < 2 or direction not in {"bullish", "bearish"}:
        return []
    reference = available[-2]
    close = float(available[-1]["close"])
    sets = pivot_sets_v3(reference)
    candidates: list[tuple[float, str, str]] = []
    for family, levels in sets.items():
        names = ("r1", "r2") if direction == "bullish" else ("s1", "s2")
        for name in names:
            price = levels[name]
            if (direction == "bullish" and price > close) or (
                direction == "bearish" and price < close
            ):
                candidates.append((price, name, family))
    if direction == "bullish":
        candidates.sort(key=lambda item: item[0])
    else:
        candidates.sort(key=lambda item: item[0], reverse=True)
    if not candidates:
        return []
    first = candidates[0]
    second = next((item for item in candidates[1:] if item[0] != first[0]), None)
    chosen = [first] + ([second] if second is not None else [])
    reference_ts = str(reference["timestamp"])
    return [
        {
            "price": round(price, 6),
            "method": method,
            "family": family,
            "referenceTimestamp": reference_ts,
            "referenceOpen": round(float(reference["open"]), 6),
            "referenceHigh": round(float(reference["high"]), 6),
            "referenceLow": round(float(reference["low"]), 6),
            "referenceClose": round(float(reference["close"]), 6),
            "session": reference_ts[:10],
            "availableAt": reference_ts,
        }
        for price, method, family in chosen
    ]

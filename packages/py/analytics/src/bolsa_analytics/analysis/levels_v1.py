"""Umbral de invalidación y objetivos por pivots. Sin nivel honesto, no hay número."""

from __future__ import annotations

from dataclasses import dataclass

from bolsa_analytics.indicators.compute import OhlcvBar, compute_psar, compute_supertrend


@dataclass(frozen=True, slots=True)
class PriceLevel:
    """Nivel de precio con el método que lo produjo."""

    price: float
    method: str
    family: str

    def to_dict(self) -> dict[str, float | str]:
        return {"price": round(self.price, 6), "method": self.method, "family": self.family}


def _pivot_sets(prev: OhlcvBar) -> dict[str, dict[str, float]]:
    high, low, close = prev.high, prev.low, prev.close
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


def resolve_invalidation(bars: list[OhlcvBar], direction: str) -> PriceLevel | None:
    """Umbral estructural. None si ningún candidato queda al lado correcto del cierre."""
    if len(bars) < 12 or direction not in {"bullish", "bearish"}:
        return None
    close = bars[-1].close
    window = bars[-11:-1]
    supertrend = compute_supertrend(bars, 10, 3.0)[-1]
    psar = compute_psar(bars, 0.02, 0.2)[-1]
    if direction == "bullish":
        swing = min(bar.low for bar in window)
        candidates: list[PriceLevel] = []
        if swing < close:
            candidates.append(PriceLevel(swing, "swing_low_10", "structure"))
        if supertrend is not None and supertrend < close:
            candidates.append(PriceLevel(supertrend, "supertrend", "trend"))
        if psar is not None and psar < close:
            candidates.append(PriceLevel(psar, "psar", "trend"))
        if not candidates:
            return None
        # El umbral operativo es el más cercano por debajo: invalida antes una tesis rota.
        return max(candidates, key=lambda level: level.price)
    swing_high = max(bar.high for bar in window)
    candidates = []
    if swing_high > close:
        candidates.append(PriceLevel(swing_high, "swing_high_10", "structure"))
    if supertrend is not None and supertrend > close:
        candidates.append(PriceLevel(supertrend, "supertrend", "trend"))
    if psar is not None and psar > close:
        candidates.append(PriceLevel(psar, "psar", "trend"))
    if not candidates:
        return None
    return min(candidates, key=lambda level: level.price)


def resolve_targets(bars: list[OhlcvBar], direction: str) -> tuple[PriceLevel | None, PriceLevel | None]:
    """Objetivo 1 y 2: pivots de la vela anterior, el más cercano más allá del cierre."""
    if len(bars) < 2 or direction not in {"bullish", "bearish"}:
        return None, None
    close = bars[-1].close
    sets = _pivot_sets(bars[-2])
    found: list[PriceLevel] = []
    if direction == "bullish":
        for family, levels in sets.items():
            for name in ("r1", "r2"):
                price = levels[name]
                if price > close:
                    found.append(PriceLevel(price, name, family))
        found.sort(key=lambda level: level.price)
    else:
        for family, levels in sets.items():
            for name in ("s1", "s2"):
                price = levels[name]
                if price < close:
                    found.append(PriceLevel(price, name, family))
        found.sort(key=lambda level: level.price, reverse=True)
    if not found:
        return None, None
    first = found[0]
    second = next((level for level in found[1:] if level.price != first.price), None)
    return first, second

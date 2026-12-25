"""Publicación de la ficha de análisis técnico. Los números no los fija un LLM."""

from __future__ import annotations

import hashlib
from typing import Any

from bolsa_analytics.analysis.levels_v1 import resolve_invalidation, resolve_targets
from bolsa_analytics.analysis.outcome_v1 import WINDOW_BARS
from bolsa_analytics.analysis.votes_v1 import compute_analysis_votes, family_percent
from bolsa_analytics.indicators.compute import OhlcvBar, compute_zigzag

ANALYSIS_ENGINE_VERSION = "analysis_engine_v2"
INDICATOR_PACK_ID = "analysis_pack_v2"
BULLISH_MIN_PCT = 60.0
BEARISH_MAX_PCT = 40.0
MIN_BARS = 60
CLOSE_TARGET_RR = 0.5

STATUS_LABELS = {
    "in_progress": "EN CURSO",
    "target_hit": "OBJETIVO ALCANZADO",
    "threshold_held": "UMBRAL CONSERVADO",
    "threshold_pierced": "UMBRAL PERFORADO",
    "inconclusive": "INCONCLUSIVE",
    "neutral": "NEUTRO",
    "no_target": "SIN OBJETIVO",
    "no_invalidation": "SIN UMBRAL DE INVALIDACIÓN",
    "invalidated": "INVALIDADO",
}


def bars_fingerprint(bars: list[OhlcvBar]) -> str:
    """Huella determinista de las barras usadas para publicar la ficha."""
    payload = "|".join(
        f"{bar.timestamp}:{bar.open}:{bar.high}:{bar.low}:{bar.close}:{bar.volume}" for bar in bars
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_technical_analysis_card(
    bars: list[OhlcvBar],
    *,
    bullish_min_pct: float = BULLISH_MIN_PCT,
    bearish_max_pct: float = BEARISH_MAX_PCT,
) -> dict[str, Any]:
    """Construye la ficha con la última vela cerrada de ``bars``.

    No mira velas posteriores: el seguimiento es otra función. Si faltan barras
    o una familia no puede votar, declara el hueco.
    """
    gaps: list[str] = []
    if len(bars) < MIN_BARS:
        return {
            "engineVersion": ANALYSIS_ENGINE_VERSION,
            "indicatorPack": INDICATOR_PACK_ID,
            "measured": False,
            "status": None,
            "statusLabel": None,
            "gaps": ["Sin análisis todavía: faltan barras cerradas."],
            "windowBars": WINDOW_BARS,
            "barsFingerprint": bars_fingerprint(bars) if bars else None,
        }

    ma_votes, indicator_votes, ratios = compute_analysis_votes(bars)
    ma_pct = family_percent(ma_votes)
    indicator_pct = family_percent(indicator_votes)
    if ma_pct is None:
        gaps.append("Sin dato todavía: ninguna media pudo votar.")
    if indicator_pct is None:
        gaps.append("Sin dato todavía: ningún indicador pudo votar.")

    direction = _direction_with_thresholds(ma_pct, indicator_pct, bullish_min_pct, bearish_max_pct)
    last = bars[-1]
    invalidation = None
    target1 = None
    target2 = None
    reward_risk = None
    close_target = False
    status: str | None = "neutral"
    if direction is None:
        status = None
        gaps.append("Sin dirección: falta una familia de votos.")
    elif direction == "neutral":
        status = "neutral"
    else:
        invalidation_level = resolve_invalidation(bars, direction)
        if invalidation_level is None:
            status = "no_invalidation"
        else:
            invalidation = invalidation_level
            first, second = resolve_targets(bars, direction)
            if first is None:
                status = "no_target"
            else:
                target1 = first
                target2 = second
                status = "in_progress"
                risk = abs(last.close - invalidation.price)
                reward = abs(target1.price - last.close)
                if risk > 0:
                    reward_risk = round(reward / risk, 4)
                    close_target = reward_risk < CLOSE_TARGET_RR
                    if close_target:
                        gaps.append(
                            "Objetivo cercano: la relación objetivo/riesgo es menor que 0,5 R."
                        )

    zigzag = compute_zigzag(bars, 10.0)
    confirmed = [
        {"timestamp": bars[index].timestamp, "price": price}
        for index, price in enumerate(zigzag)
        if price is not None
    ]

    return {
        "engineVersion": ANALYSIS_ENGINE_VERSION,
        "indicatorPack": INDICATOR_PACK_ID,
        "barsFingerprint": bars_fingerprint(bars),
        "measured": direction is not None,
        "asOfTimestamp": last.timestamp,
        "referenceClose": last.close,
        "direction": direction,
        "mediasMovilesPct": ma_pct,
        "indicadoresTecnicosPct": indicator_pct,
        "maVotes": [vote.to_dict() for vote in ma_votes],
        "indicatorVotes": [vote.to_dict() for vote in indicator_votes],
        "priceMaRatios": ratios,
        "invalidation": None if invalidation is None else invalidation.to_dict(),
        "target1": None if target1 is None else target1.to_dict(),
        "target2": None if target2 is None else target2.to_dict(),
        "rewardRiskR": reward_risk,
        "closeTarget": close_target,
        "status": status,
        "statusLabel": None if status is None else STATUS_LABELS[status],
        "windowBars": WINDOW_BARS,
        "zigzagConfirmed": confirmed[-6:],
        "gaps": gaps,
        "thresholds": {
            "bullishMinPct": bullish_min_pct,
            "bearishMaxPct": bearish_max_pct,
        },
        "percentDenominator": "familias alcistas / familias medidas",
    }


def _direction_with_thresholds(
    ma_pct: float | None,
    indicator_pct: float | None,
    bullish_min_pct: float,
    bearish_max_pct: float,
) -> str | None:
    if ma_pct is None or indicator_pct is None:
        return None
    if ma_pct >= bullish_min_pct and indicator_pct >= bullish_min_pct:
        return "bullish"
    if ma_pct <= bearish_max_pct and indicator_pct <= bearish_max_pct:
        return "bearish"
    return "neutral"

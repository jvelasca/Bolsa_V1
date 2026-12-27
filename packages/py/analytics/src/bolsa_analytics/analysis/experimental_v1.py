"""Catálogo experimental ADR-059.2 y compilador de fichas.

``analysis_engine_v2`` y ``analysis_pack_v2`` permanecen congelados. Este módulo
declara los parámetros experimentables, valida la configuración y compila
fichas. La configuración base (60/40, sin pesos, periodos v2, pack v2) delega
en :func:`build_technical_analysis_card` y produce exactamente la misma ficha.
Cualquier cambio de pack, pesos o periodos se identifica con motor y pack
experimentales propios, nunca como ``analysis_engine_v2``.

T1/T2, la ventana de 20 velas y el contrato de medición no son parámetros
experimentables.
"""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from typing import Any

from bolsa_analytics.analysis.card_v1 import (
    ANALYSIS_ENGINE_VERSION,
    BEARISH_MAX_PCT,
    BULLISH_MIN_PCT,
    CLOSE_TARGET_RR,
    INDICATOR_PACK_ID,
    MIN_BARS,
    STATUS_LABELS,
    bars_fingerprint,
    build_technical_analysis_card,
)
from bolsa_analytics.analysis.levels_v1 import resolve_invalidation, resolve_targets
from bolsa_analytics.analysis.outcome_v1 import WINDOW_BARS
from bolsa_analytics.analysis.pack_v3 import ANALYSIS_PACK_VERSION_V3, compute_rsi_v3
from bolsa_analytics.analysis.votes_v1 import (
    IndicatorVote,
    compute_analysis_votes,
    family_percent,
)
from bolsa_analytics.indicators.compute import (
    OhlcvBar,
    compute_cmo,
    compute_rsi,
    compute_williams_r,
    compute_zigzag,
)

EXPERIMENT_ENGINE_VERSION = "analysis_experiment_engine_v1"
PARAMETER_REGISTRY_VERSION = "experiment_parameter_registry_v1"
BASELINE_CONFIG: dict[str, Any] = {
    "thresholds": [BULLISH_MIN_PCT, BEARISH_MAX_PCT],
    "familyWeights": {},
    "indicatorPeriods": {},
    "packVersion": INDICATOR_PACK_ID,
}

_ALLOWED_GROUP_WEIGHTS = frozenset(
    {
        "ma_7",
        "ma_20",
        "ma_50",
        "ma_100",
        "ma_smooth",
        "momentum",
        "trend",
        "dynamic_trend",
        "structure",
        "cycles",
    }
)
_ALLOWED_THRESHOLDS: tuple[tuple[float, float], ...] = (
    (60.0, 40.0),
    (55.0, 45.0),
    (65.0, 35.0),
    (70.0, 30.0),
    (50.0, 50.0),
)
_ALLOWED_PERIODS: dict[str, tuple[int, ...]] = {
    "rsi": (7, 14, 21),
    "williamsR": (7, 14, 21),
    "cmo": (10, 14, 20),
}
_ALLOWED_PACKS = ("analysis_pack_v2", ANALYSIS_PACK_VERSION_V3)
_FORBIDDEN_KEYS = frozenset(
    {
        "target1",
        "target2",
        "T1",
        "T2",
        "windowBars",
        "window_bars",
        "measurementContract",
        "t1",
        "t2",
    }
)

# Registro versionado de parámetros experimentables y combinaciones
# predeclaradas. Los valores son discretos para que todo intento sea auditable.
PARAMETER_REGISTRY: dict[str, Any] = {
    "registryVersion": PARAMETER_REGISTRY_VERSION,
    "frozenContract": {
        "engineVersion": ANALYSIS_ENGINE_VERSION,
        "indicatorPack": INDICATOR_PACK_ID,
        "windowBars": WINDOW_BARS,
        "minBars": MIN_BARS,
        "targets": "T1/T2 fuera del espacio de búsqueda",
        "measurementContract": "ADR-058 congelado",
    },
    "parameters": {
        "thresholds": {
            "values": [list(pair) for pair in _ALLOWED_THRESHOLDS],
            "default": list(BASELINE_CONFIG["thresholds"]),
            "description": "Par (bullishMinPct, bearishMaxPct) de dirección.",
        },
        "familyWeights": {
            "groups": sorted(_ALLOWED_GROUP_WEIGHTS),
            "allowedMultipliers": [0.75, 1.0, 1.25, 1.5, 2.0],
            "default": {},
            "description": "Multiplicador por grupo de familia; ausente = 1.0.",
        },
        "indicatorPeriods": {
            "rsi": list(_ALLOWED_PERIODS["rsi"]),
            "williamsR": list(_ALLOWED_PERIODS["williamsR"]),
            "cmo": list(_ALLOWED_PERIODS["cmo"]),
            "default": {},
            "description": "Periodos de indicadores concretos.",
        },
        "packVersion": {
            "values": list(_ALLOWED_PACKS),
            "default": INDICATOR_PACK_ID,
            "description": "Selección explícita de pack; v2 es la línea base congelada.",
        },
    },
    "predeclaredCombinations": {
        "baseline_v2": deepcopy(BASELINE_CONFIG),
        "thresholds_55_45": {
            **BASELINE_CONFIG,
            "thresholds": [55.0, 45.0],
        },
        "thresholds_65_35": {
            **BASELINE_CONFIG,
            "thresholds": [65.0, 35.0],
        },
        "thresholds_70_30": {
            **BASELINE_CONFIG,
            "thresholds": [70.0, 30.0],
        },
        "weight_trend_1_5": {
            **BASELINE_CONFIG,
            "familyWeights": {"trend": 1.5},
        },
        "weight_momentum_1_5": {
            **BASELINE_CONFIG,
            "familyWeights": {"momentum": 1.5},
        },
        "weight_structure_1_25": {
            **BASELINE_CONFIG,
            "familyWeights": {"structure": 1.25},
        },
        "rsi_period_7": {
            **BASELINE_CONFIG,
            "indicatorPeriods": {"rsi": 7},
        },
        "rsi_period_21": {
            **BASELINE_CONFIG,
            "indicatorPeriods": {"rsi": 21},
        },
        "williams_period_7": {
            **BASELINE_CONFIG,
            "indicatorPeriods": {"williamsR": 7},
        },
        "cmo_period_14": {
            **BASELINE_CONFIG,
            "indicatorPeriods": {"cmo": 14},
        },
        "pack_v3": {
            **BASELINE_CONFIG,
            "packVersion": ANALYSIS_PACK_VERSION_V3,
        },
        "pack_v3_rsi_7": {
            **BASELINE_CONFIG,
            "packVersion": ANALYSIS_PACK_VERSION_V3,
            "indicatorPeriods": {"rsi": 7},
        },
    },
}


def _canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def _sha256(payload: Any) -> str:
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def normalize_experiment_config(config: dict[str, Any] | None) -> dict[str, Any]:
    """Valida y normaliza una configuración; rechaza campos congelados."""
    raw = dict(config or {})
    forbidden = sorted(key for key in raw if key in _FORBIDDEN_KEYS)
    if forbidden:
        raise ValueError(
            "Parámetros fuera del espacio experimental ADR-059.2: " + ", ".join(forbidden)
        )
    unknown = sorted(key for key in raw if key not in BASELINE_CONFIG)
    if unknown:
        raise ValueError("Parámetros experimentales desconocidos: " + ", ".join(unknown))

    thresholds_raw = raw.get("thresholds", BASELINE_CONFIG["thresholds"])
    if not isinstance(thresholds_raw, (list, tuple)) or len(thresholds_raw) != 2:
        raise ValueError("thresholds debe ser un par [bullishMinPct, bearishMaxPct].")
    thresholds = (float(thresholds_raw[0]), float(thresholds_raw[1]))
    if thresholds not in _ALLOWED_THRESHOLDS:
        raise ValueError(f"thresholds no predeclarado: {thresholds!r}.")
    if thresholds[1] >= thresholds[0]:
        raise ValueError("bearishMaxPct debe ser menor que bullishMinPct.")

    weights_raw = raw.get("familyWeights") or {}
    if not isinstance(weights_raw, dict):
        raise ValueError("familyWeights debe ser un objeto grupo -> multiplicador.")
    weights: dict[str, float] = {}
    for group, multiplier in weights_raw.items():
        if str(group) not in _ALLOWED_GROUP_WEIGHTS:
            raise ValueError(f"Grupo de familia no experimentable: {group!r}.")
        value = float(multiplier)
        if value not in {0.75, 1.0, 1.25, 1.5, 2.0}:
            raise ValueError(f"Multiplicador no predeclarado para {group!r}: {value!r}.")
        if value != 1.0:
            weights[str(group)] = value
    weights = dict(sorted(weights.items()))

    periods_raw = raw.get("indicatorPeriods") or {}
    if not isinstance(periods_raw, dict):
        raise ValueError("indicatorPeriods debe ser un objeto indicador -> periodo.")
    periods: dict[str, int] = {}
    for name, period in periods_raw.items():
        key = str(name)
        if key not in _ALLOWED_PERIODS:
            raise ValueError(f"Indicador sin periodo experimentable: {name!r}.")
        value = int(period)
        if value != float(period) or value not in _ALLOWED_PERIODS[key]:
            raise ValueError(f"Periodo no predeclarado para {key!r}: {period!r}.")
        default_period = {"rsi": 14, "williamsR": 14, "cmo": 20}[key]
        if value != default_period:
            periods[key] = value
    periods = dict(sorted(periods.items()))

    pack = str(raw.get("packVersion", INDICATOR_PACK_ID))
    if pack not in _ALLOWED_PACKS:
        raise ValueError(f"Pack no experimental: {pack!r}.")
    if pack == INDICATOR_PACK_ID and not periods and not weights:
        # Un pack distinto de v2 no puede quedar etiquetado como v2.
        pass
    return {
        "thresholds": [thresholds[0], thresholds[1]],
        "familyWeights": weights,
        "indicatorPeriods": periods,
        "packVersion": pack,
    }


def experiment_config_hash(config: dict[str, Any]) -> str:
    return _sha256(normalize_experiment_config(config))


def is_baseline_config(config: dict[str, Any]) -> bool:
    return normalize_experiment_config(config) == normalize_experiment_config(BASELINE_CONFIG)


def experimental_identity(config: dict[str, Any]) -> dict[str, str]:
    """Identidad explícita: solo threshold-only permanece en engine v2."""
    normalized = normalize_experiment_config(config)
    customized = bool(normalized["familyWeights"] or normalized["indicatorPeriods"])
    pack_changed = normalized["packVersion"] != INDICATOR_PACK_ID
    if not customized and not pack_changed:
        return {
            "engineVersion": ANALYSIS_ENGINE_VERSION,
            "indicatorPack": INDICATOR_PACK_ID,
            "configHash": experiment_config_hash(normalized),
        }
    if pack_changed:
        pack = str(normalized["packVersion"])
    elif customized:
        pack = f"{INDICATOR_PACK_ID}+experiment_v1"
    else:
        pack = INDICATOR_PACK_ID
    return {
        "engineVersion": EXPERIMENT_ENGINE_VERSION,
        "indicatorPack": pack,
        "configHash": experiment_config_hash(normalized),
    }


def weighted_family_percent(
    votes: list[IndicatorVote],
    weights: dict[str, float] | None,
) -> float | None:
    """Porcentaje ponderado de familias alcistas entre familias medidas."""
    if not weights:
        return family_percent(votes)
    grouped: dict[str, list[str]] = {}
    for vote in votes:
        if vote.vote is None:
            continue
        grouped.setdefault(vote.group or vote.key, []).append(vote.vote)
    total_weight = 0.0
    bullish_weight = 0.0
    for group, sides in grouped.items():
        weight = float(weights.get(group, 1.0))
        total_weight += weight
        bullish = sum(1 for side in sides if side == "bullish")
        bearish = sum(1 for side in sides if side == "bearish")
        if bullish > bearish:
            bullish_weight += weight
    if total_weight <= 0:
        return None
    return round(100.0 * bullish_weight / total_weight, 2)


def _replace_vote(
    votes: list[IndicatorVote],
    *,
    key_prefix: str,
    new_key: str,
    label: str,
    value: float | None,
    side: str | None,
    group: str,
) -> list[IndicatorVote]:
    replacement = IndicatorVote(
        key=new_key,
        family="indicator",
        label=label,
        value=value,
        vote=side,
        gap="Sin dato todavía" if value is None or side is None else None,
        group=group,
    )
    output: list[IndicatorVote] = []
    replaced = False
    for vote in votes:
        if vote.key == key_prefix or vote.key.startswith(key_prefix + "_") or vote.key == key_prefix:
            if not replaced:
                output.append(replacement)
                replaced = True
        else:
            output.append(vote)
    if not replaced:
        output.append(replacement)
    return output


def _experimental_votes(
    bars: list[OhlcvBar],
    *,
    pack_version: str,
    periods: dict[str, int],
) -> tuple[list[IndicatorVote], list[IndicatorVote], list[dict[str, float | str | None]]]:
    ma_votes, indicator_votes, ratios = compute_analysis_votes(bars)
    closes = [bar.close for bar in bars]
    price = closes[-1]
    rsi_period = int(periods.get("rsi", 14))
    if rsi_period != 14 or pack_version == ANALYSIS_PACK_VERSION_V3:
        series = (
            compute_rsi_v3(closes, rsi_period)
            if pack_version == ANALYSIS_PACK_VERSION_V3
            else compute_rsi(closes, rsi_period)
        )
        now = series[-1] if series else None
        prev = series[-2] if len(series) >= 2 else None
        side: str | None = None
        if now is not None and prev is not None:
            if now < 30 and now > prev:
                side = "bullish"
            elif now > 70 and now < prev:
                side = "bearish"
            else:
                side = "neutral"
        existing = next((v for v in indicator_votes if v.key.startswith("rsi_")), None)
        new_key = f"rsi_{rsi_period}"
        if existing is not None and existing.key == new_key and pack_version != ANALYSIS_PACK_VERSION_V3:
            pass
        indicator_votes = _replace_vote(
            indicator_votes,
            key_prefix="rsi",
            new_key=new_key,
            label=f"RSI ({rsi_period})",
            value=now,
            side=side,
            group="momentum",
        )

    williams_period = int(periods.get("williamsR", 14))
    if williams_period != 14:
        willr = compute_williams_r(bars, williams_period)
        value = willr[-1] if willr else None
        side = None
        if value is not None:
            if value < -80:
                side = "bullish"
            elif value > -20:
                side = "bearish"
            else:
                side = "neutral"
        indicator_votes = _replace_vote(
            indicator_votes,
            key_prefix="willr",
            new_key=f"willr_{williams_period}",
            label=f"Williams %R ({williams_period})",
            value=value,
            side=side,
            group="momentum",
        )

    cmo_period = int(periods.get("cmo", 20))
    if cmo_period != 20:
        cmo = compute_cmo(closes, cmo_period)
        value = cmo[-1] if cmo else None
        side = None
        if value is not None:
            side = "bullish" if value > 0 else "bearish" if value < 0 else "neutral"
        indicator_votes = _replace_vote(
            indicator_votes,
            key_prefix="cmo",
            new_key=f"cmo_{cmo_period}",
            label=f"Chande Momentum Oscillator ({cmo_period})",
            value=value,
            side=side,
            group="momentum",
        )
    return ma_votes, indicator_votes, ratios


def _direction(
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


def build_experimental_card(
    bars: list[OhlcvBar],
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compila una ficha con configuración declarativa.

    La configuración base llama a ``build_technical_analysis_card`` y es
    bit-a-bit idéntica a la ficha v2 congelada.
    """
    normalized = normalize_experiment_config(config)
    if is_baseline_config(normalized):
        return build_technical_analysis_card(bars)
    thresholds = normalized["thresholds"]
    bullish_min_pct = float(thresholds[0])
    bearish_max_pct = float(thresholds[1])
    identity = experimental_identity(normalized)
    if identity["engineVersion"] == ANALYSIS_ENGINE_VERSION:
        # Solo cambian umbrales de dirección: sigue siendo motor de medición v2.
        card = build_technical_analysis_card(
            bars,
            bullish_min_pct=bullish_min_pct,
            bearish_max_pct=bearish_max_pct,
        )
        card["experimentConfigHash"] = identity["configHash"]
        return card

    gaps: list[str] = []
    if len(bars) < MIN_BARS:
        return {
            "engineVersion": identity["engineVersion"],
            "indicatorPack": identity["indicatorPack"],
            "experimentConfigHash": identity["configHash"],
            "measured": False,
            "status": None,
            "statusLabel": None,
            "gaps": ["Sin análisis todavía: faltan barras cerradas."],
            "windowBars": WINDOW_BARS,
            "barsFingerprint": bars_fingerprint(bars) if bars else None,
            "thresholds": {
                "bullishMinPct": bullish_min_pct,
                "bearishMaxPct": bearish_max_pct,
            },
        }

    ma_votes, indicator_votes, ratios = _experimental_votes(
        bars,
        pack_version=str(normalized["packVersion"]),
        periods=dict(normalized["indicatorPeriods"]),
    )
    weights = dict(normalized["familyWeights"])
    ma_pct = weighted_family_percent(ma_votes, weights)
    indicator_pct = weighted_family_percent(indicator_votes, weights)
    if ma_pct is None:
        gaps.append("Sin dato todavía: ninguna media pudo votar.")
    if indicator_pct is None:
        gaps.append("Sin dato todavía: ningún indicador pudo votar.")
    direction = _direction(ma_pct, indicator_pct, bullish_min_pct, bearish_max_pct)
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
        "engineVersion": identity["engineVersion"],
        "indicatorPack": identity["indicatorPack"],
        "experimentConfigHash": identity["configHash"],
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


# Alias explícitos del contrato experimental.
compile_experiment_config = normalize_experiment_config
compile_experimental_card = build_experimental_card
PREDECLARED_COMBINATIONS = PARAMETER_REGISTRY["predeclaredCombinations"]
EXPERIMENT_PARAMETER_REGISTRY = PARAMETER_REGISTRY

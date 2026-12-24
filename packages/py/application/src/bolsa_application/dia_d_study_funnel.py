"""Embudo LAB headless as-of D para el viaje DÍA-D por valor.

Reconstruye Probar → ranking → Lab ligero (grid SMA/RSI/MACD) → TOP-3 con
barras ≤ D. Opera #1; #2 y #3 quedan de sucesión. No lee trials posteriores
a D ni Finalistas de hoy.

Esto no es el Play UI de 21 estrellas Coach; declara ``funnel=headless_pit_v1``.
El CPCV-lite de Mode B **no** se presenta como este embudo.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from hashlib import sha256
from typing import Any

from bolsa_analytics.backtest import REFERENCE_COSTS
from bolsa_analytics.optimize.rules_grid import _simulate_rules_strategy
from bolsa_analytics.signals.preset_catalog import (
    PRESET_STRATEGY_KEYS,
    load_preset_catalog,
    preset_catalog_version,
    preset_definition,
    strategy_definition_from_preset,
)

from bolsa_application.closed_bars import clamp_bars_as_of
from bolsa_application.dia_d_sim_lab_reselect import SimLabCandidate
from bolsa_application.dia_d_sim_lab_score import (
    LAB_SCORE_INITIAL_CASH_DEFAULT,
    _as_backtest_bar,
    score_sim_lab_candidates_on_pit_bars,
)
from bolsa_application.dia_d_sim_signal_provider import FrozenExecutableBinding

__all__ = [
    "FUNNEL_ID",
    "PIT_CATALOG_BASIS",
    "StudyFunnelResult",
    "apply_study_funnel_selection_scores",
    "funnel_catalog_identity",
    "measure_pit_participation",
    "run_study_funnel_as_of",
    "study_selection_score",
]

FUNNEL_ID = "headless_pit_v1"
#: El embudo evalúa el catálogo actual con datos ≤ D; no reconstruye la APP
#: histórica ni una versión histórica de definiciones/grids.
PIT_CATALOG_BASIS = "current_catalog_evaluated_historically"
_LAB_FAMILIES = frozenset({"sma_crossover", "rsi_mean_reversion", "macd_signal_cross"})
_SMA_GRID = ((10, 50), (20, 50), (20, 100), (30, 150))
_RSI_GRID = ((7, 30.0, 70.0), (14, 30.0, 70.0), (14, 20.0, 80.0), (21, 30.0, 70.0))
_MACD_GRID = ((12, 26, 9), (8, 21, 5))
_RANKING_RULES = (
    "seed_all_preset_catalog_definitions",
    "score_pit_bars_as_of_day",
    "measure_pit_excess_and_time_in_market",
    "rank_desc_excess_then_time_in_market_then_cpcv_then_diversify_category",
    "lab_grid_rescore_sma_rsi_macd_families",
    "select_top3_operates_rank_1_succession_2_3",
)
_SELECTION_FAIL_BASE = -1e18


def funnel_catalog_identity() -> dict[str, str]:
    """Versión/hash deterministas del catálogo y reglas del embudo actual.

    El hash cubre catálogo de presets, definiciones, grids Lab, ``FUNNEL_ID`` y
    reglas de ranking: cualquier cambio en ellos cambia el sello.
    """
    catalog = load_preset_catalog()
    preset_keys = sorted((catalog.get("presets") or {}).keys())
    definitions = {key: preset_definition(key) for key in preset_keys}
    payload = {
        "funnelId": FUNNEL_ID,
        "presetCatalog": catalog,
        "definitions": definitions,
        "labFamilies": sorted(_LAB_FAMILIES),
        "labGrids": {
            "sma": [list(row) for row in _SMA_GRID],
            "rsi": [list(row) for row in _RSI_GRID],
            "macd": [list(row) for row in _MACD_GRID],
        },
        "rankingRules": list(_RANKING_RULES),
    }
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    digest = sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "catalogVersion": f"{preset_catalog_version()}+{FUNNEL_ID}",
        "catalogHash": digest,
        "pitCatalogBasis": PIT_CATALOG_BASIS,
    }


@dataclass(frozen=True, slots=True)
class StudyFunnelResult:
    """TOP-3 as-of D + pool puntuado para el rebind semanal."""

    as_of: str
    symbol: str
    top3: tuple[dict[str, Any], ...]
    operating: dict[str, Any] | None
    candidates: tuple[SimLabCandidate, ...]
    gaps: tuple[str, ...]
    notes: tuple[str, ...]
    catalog_version: str = ""
    catalog_hash: str = ""
    pit_catalog_basis: str = PIT_CATALOG_BASIS

    def as_dict(self) -> dict[str, Any]:
        identity = (
            {
                "catalogVersion": self.catalog_version,
                "catalogHash": self.catalog_hash,
            }
            if self.catalog_version and self.catalog_hash
            else funnel_catalog_identity()
        )
        return {
            "funnelId": FUNNEL_ID,
            "asOf": self.as_of,
            "symbol": self.symbol,
            "top3": [dict(row) for row in self.top3],
            "operating": dict(self.operating) if self.operating else None,
            "gaps": list(self.gaps),
            "notes": list(self.notes),
            "catalogVersion": identity["catalogVersion"],
            "catalogHash": identity["catalogHash"],
            "pitCatalogBasis": self.pit_catalog_basis or PIT_CATALOG_BASIS,
        }


def _category(preset_key: str) -> str:
    try:
        return str(preset_definition(preset_key).get("category") or preset_key)
    except KeyError:
        return preset_key


def _candidate_from_executable(
    symbol: str,
    executable: Mapping[str, Any],
    *,
    score: float | None = None,
) -> SimLabCandidate:
    exe = dict(executable)
    preset = str(exe.get("presetKey") or "").strip() or None
    def_id = str(exe.get("id") or "").strip() or None
    binding = FrozenExecutableBinding(
        executable=exe,
        strategy_definition_id=def_id,
        strategy_preset_key=preset,
        strategy_version=str(exe.get("version") or "1"),
    )
    return SimLabCandidate(symbol=symbol, binding=binding, score=score)


def _with_params(executable: Mapping[str, Any], params: Mapping[str, Any]) -> dict[str, Any]:
    out = dict(executable)
    specs = []
    for spec in list(out.get("indicatorSpecs") or []):
        if not isinstance(spec, Mapping):
            continue
        row = dict(spec)
        kind = str(row.get("kind") or row.get("type") or "").lower()
        if "sma" in kind or str(row.get("id") or "").startswith("sma"):
            if "fast" in params and "fast" in str(row.get("id") or "").lower():
                row["period"] = params["fast"]
            if "slow" in params and "slow" in str(row.get("id") or "").lower():
                row["period"] = params["slow"]
        specs.append(row)
    if specs:
        out["indicatorSpecs"] = specs
    out["labParams"] = dict(params)
    out["id"] = f"{out.get('id') or 'preset'}:lab"
    return out


def _finite_or_none(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def study_selection_score(
    *,
    cpcv_score: float,
    excess_return_pct: float | None,
    time_in_market_pct: float | None,
) -> float:
    """Clave de ranking PIT: exceso vs B&H, luego permanencia, luego CPCV.

    Un candidato sin medición de participación queda detrás de cualquiera
    medido; entre no medidos se conserva el orden CPCV. Fail-closed de
    elegibilidad sigue siendo ``score is None`` del CPCV.
    """
    cpcv = float(cpcv_score)
    excess = _finite_or_none(excess_return_pct)
    tim = _finite_or_none(time_in_market_pct)
    if excess is None or tim is None:
        return _SELECTION_FAIL_BASE + cpcv
    return (excess * 1e12) + (tim * 1e6) + cpcv


def measure_pit_participation(
    bars: Sequence[Any],
    executable: Mapping[str, Any],
    *,
    initial_cash: float,
) -> dict[str, float | None]:
    """Exceso vs B&H y tiempo invertido sobre barras ya clampeadas ≤ D."""
    empty: dict[str, float | None] = {
        "excessReturnPct": None,
        "timeInMarketPct": None,
        "netReturnPct": None,
    }
    try:
        prepared = [_as_backtest_bar(bar) for bar in bars]
        metrics = _simulate_rules_strategy(
            prepared,
            dict(executable),
            initial_cash=float(initial_cash),
            costs=REFERENCE_COSTS,
        )
    except Exception:  # noqa: BLE001 — sin medición no se inventa permanencia
        return empty
    return {
        "excessReturnPct": _finite_or_none(metrics.get("excessReturnPct")),
        "timeInMarketPct": _finite_or_none(metrics.get("timeInMarketPct")),
        "netReturnPct": _finite_or_none(metrics.get("netReturnPct")),
    }


def apply_study_funnel_selection_scores(
    pool: Sequence[SimLabCandidate],
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    as_of: str,
    initial_cash: float = LAB_SCORE_INITIAL_CASH_DEFAULT,
) -> tuple[SimLabCandidate, ...]:
    """Sustituye el score CPCV por la clave de selección del embudo de estudio.

    Conserva fail-closed: si el CPCV es ``None``, el candidato sigue inelegible.
    """
    day = str(as_of or "").strip()[:10]
    ranked: list[SimLabCandidate] = []
    for cand in pool:
        if cand.score is None:
            ranked.append(cand)
            continue
        sym = str(cand.symbol or "").strip().upper()
        raw = bars_by_symbol.get(sym) or bars_by_symbol.get(str(cand.symbol or "").strip()) or ()
        pit = clamp_bars_as_of(raw, day)
        part = measure_pit_participation(
            pit,
            cand.binding.executable,
            initial_cash=initial_cash,
        )
        ranked.append(
            replace(
                cand,
                score=study_selection_score(
                    cpcv_score=float(cand.score),
                    excess_return_pct=part["excessReturnPct"],
                    time_in_market_pct=part["timeInMarketPct"],
                ),
            )
        )
    return tuple(ranked)


def _rank_scored_candidates(
    candidates: Sequence[SimLabCandidate],
    *,
    bars: Sequence[Any],
    as_of: str,
    initial_cash: float,
) -> tuple[list[SimLabCandidate], dict[str, dict[str, float | None]]]:
    participation: dict[str, dict[str, float | None]] = {}
    ranked: list[SimLabCandidate] = []
    day = str(as_of or "").strip()[:10]
    pit = clamp_bars_as_of(bars, day)
    for cand in candidates:
        if cand.score is None:
            continue
        part = measure_pit_participation(
            pit,
            cand.binding.executable,
            initial_cash=initial_cash,
        )
        key = str(cand.binding.executable.get("id") or cand.binding.strategy_definition_id or "")
        participation[key] = {**part, "cpcvScore": float(cand.score)}
        ranked.append(
            replace(
                cand,
                score=study_selection_score(
                    cpcv_score=float(cand.score),
                    excess_return_pct=part["excessReturnPct"],
                    time_in_market_pct=part["timeInMarketPct"],
                ),
            )
        )
    ranked.sort(key=lambda c: float(c.score or 0.0), reverse=True)
    return ranked, participation


def _lab_variants(symbol: str, preset_key: str) -> list[dict[str, Any]]:
    base = strategy_definition_from_preset(preset_key, [symbol])
    variants = [base]
    if preset_key == "sma_crossover":
        for fast, slow in _SMA_GRID:
            variants.append(_with_params(base, {"fast": fast, "slow": slow}))
    elif preset_key == "rsi_mean_reversion":
        for period, oversold, overbought in _RSI_GRID:
            variants.append(
                _with_params(
                    base,
                    {
                        "period": period,
                        "oversold": oversold,
                        "overbought": overbought,
                    },
                )
            )
    elif preset_key == "macd_signal_cross":
        for fast, slow, signal in _MACD_GRID:
            variants.append(
                _with_params(base, {"fast": fast, "slow": slow, "signal": signal})
            )
    return variants


def run_study_funnel_as_of(
    *,
    symbol: str,
    bars: Sequence[Any],
    as_of: str,
    initial_cash: float = LAB_SCORE_INITIAL_CASH_DEFAULT,
) -> StudyFunnelResult:
    """Puntúa el catálogo ≤ ``as_of``, optimiza familias Lab y elige TOP-3 diverso."""
    day = str(as_of or "").strip()[:10]
    sym = str(symbol or "").strip().upper()
    pit = clamp_bars_as_of(bars, day)
    identity = funnel_catalog_identity()
    gaps: list[str] = []
    notes = [
        f"funnel={FUNNEL_ID}",
        "ranking=pit_excess_then_time_in_market_then_cpcv",
        "lab=grid_sma_rsi_macd_then_rescore",
        "operates_rank_1_top3_succession",
        f"catalogVersion={identity['catalogVersion']}",
        f"catalogHash={identity['catalogHash']}",
        f"pitCatalogBasis={identity['pitCatalogBasis']}",
        "catálogo actual evaluado históricamente (no reproduce la versión histórica de la APP)",
    ]
    if len(pit) < 60:
        return StudyFunnelResult(
            as_of=day,
            symbol=sym,
            top3=(),
            operating=None,
            candidates=(),
            gaps=("funnel_insufficient_bars",),
            notes=tuple(notes),
            catalog_version=identity["catalogVersion"],
            catalog_hash=identity["catalogHash"],
            pit_catalog_basis=identity["pitCatalogBasis"],
        )

    seed_pool = [
        _candidate_from_executable(
            sym, strategy_definition_from_preset(key, [sym])
        )
        for key in sorted(PRESET_STRATEGY_KEYS)
    ]
    scored = score_sim_lab_candidates_on_pit_bars(
        seed_pool,
        bars_by_symbol={sym: pit},
        as_of=day,
        initial_cash=initial_cash,
        pool_k=len(seed_pool),
    )
    ranked, participation = _rank_scored_candidates(
        scored.candidates,
        bars=pit,
        as_of=day,
        initial_cash=initial_cash,
    )
    if not ranked:
        return StudyFunnelResult(
            as_of=day,
            symbol=sym,
            top3=(),
            operating=None,
            candidates=(),
            gaps=("funnel_no_scored_presets",),
            notes=tuple(notes),
            catalog_version=identity["catalogVersion"],
            catalog_hash=identity["catalogHash"],
            pit_catalog_basis=identity["pitCatalogBasis"],
        )

    picked: list[SimLabCandidate] = []
    used_categories: set[str] = set()
    for cand in ranked:
        preset = str(cand.binding.strategy_preset_key or "")
        cat = _category(preset)
        if cat in used_categories:
            continue
        used_categories.add(cat)
        winner = cand
        if preset in _LAB_FAMILIES:
            lab_pool = [
                _candidate_from_executable(sym, exe)
                for exe in _lab_variants(sym, preset)
            ]
            lab_scored = score_sim_lab_candidates_on_pit_bars(
                lab_pool,
                bars_by_symbol={sym: pit},
                as_of=day,
                initial_cash=initial_cash,
                pool_k=len(lab_pool),
            )
            lab_ranked, lab_part = _rank_scored_candidates(
                lab_scored.candidates,
                bars=pit,
                as_of=day,
                initial_cash=initial_cash,
            )
            participation.update(lab_part)
            if lab_ranked:
                winner = lab_ranked[0]
        picked.append(winner)
        if len(picked) >= 3:
            break

    if len(picked) < 3:
        gaps.append("funnel_top3_incomplete")

    top3: list[dict[str, Any]] = []
    for index, cand in enumerate(picked, start=1):
        key = str(cand.binding.executable.get("id") or cand.binding.strategy_definition_id or "")
        part = participation.get(key) or {}
        top3.append(
            {
                "rank": index,
                "presetKey": cand.binding.strategy_preset_key,
                "strategyDefinitionId": cand.binding.strategy_definition_id,
                "strategyVersion": cand.binding.strategy_version,
                "score": cand.score,
                "cpcvScore": part.get("cpcvScore"),
                "excessReturnPct": part.get("excessReturnPct"),
                "timeInMarketPct": part.get("timeInMarketPct"),
                "executable": dict(cand.binding.executable),
            }
        )
    operating = dict(top3[0]) if top3 else None
    return StudyFunnelResult(
        as_of=day,
        symbol=sym,
        top3=tuple(top3),
        operating=operating,
        candidates=tuple(picked),
        gaps=tuple(gaps),
        notes=tuple(notes),
        catalog_version=identity["catalogVersion"],
        catalog_hash=identity["catalogHash"],
        pit_catalog_basis=identity["pitCatalogBasis"],
    )

"""Sim Walk S5.1/S5.2 — productor de ``SimLabCandidate.score`` sobre barras PIT.

Evalúa cada candidato con el mismo motor de reglas del LAB
(``_simulate_rules_strategy`` + ``REFERENCE_COSTS``) sobre barras clampeadas
``<= as_of``. Fail-closed: fallo / ValueError / barras insuficientes →
``score=None``. El ``binding.edge`` **nunca** rankea ni rellena el score.

Score primario: ``trial_score_cpcv_v1`` — media OOS de paths CPCV ligeros
(``cpcv_groups=4``, mismos mínimos que LAB). Si no hay barras suficientes
para CPCV, fallback fail-closed a holdout OOS (25%) / IS PIT. Esto materializa
scores para el reselector ``score-on-pit-bars-v2``; ≠ LAB optimize completo
(sin grid search / PBO CSCV).

Cache process-local (``_LAB_SCORE_CACHE``): workers AUTO OFF en Mode B, así
que no hay invalidación cross-process; limpiar con ``clear_lab_score_cache``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from bolsa_analytics.backtest import REFERENCE_COSTS, BacktestBarInput

from bolsa_application.closed_bars import clamp_bars_as_of
from bolsa_application.dia_d_sim_lab_reselect import SimLabCandidate

__all__ = [
    "LAB_SCORE_CPCV_GROUPS",
    "LAB_SCORE_HOLDOUT_OOS_PCT",
    "LAB_SCORE_INITIAL_CASH_DEFAULT",
    "LAB_SCORE_METHOD",
    "LAB_SCORE_METHOD_NOTE",
    "SELECTION_K_PENALTY_ALPHA",
    "SimLabScoreFailure",
    "SimLabScoreBatch",
    "apply_selection_k_penalty",
    "build_sim_lab_candidates_scored_on_pit_bars",
    "clear_lab_score_cache",
    "lab_score_cost_notes",
    "lab_score_digest_fields",
    "score_sim_lab_candidates_on_pit_bars",
    "trial_score_cpcv_v1",
]

LAB_SCORE_INITIAL_CASH_DEFAULT = 10_000.0
LAB_SCORE_METHOD = "trial_score_cpcv_v1"
LAB_SCORE_CPCV_GROUPS = 4  # LAB default (orchestrator_lab_runner)
LAB_SCORE_HOLDOUT_OOS_PCT = 0.25
SELECTION_K_PENALTY_ALPHA = 0.25
LAB_SCORE_METHOD_NOTE = (
    "LAB score = mean OOS trial_score across CPCV paths "
    f"(cpcv_groups={LAB_SCORE_CPCV_GROUPS}) when bars suffice; "
    "else holdout OOS (25%) / IS PIT fallback (fail-closed). "
    "Ranking applies selection K penalty "
    "(alpha=0.25*log K) when N>1. Sim Walk CPCV score ≠ full LAB "
    "optimize CPCV (no grid search/PBO)."
)

# Process-local score memo: (executable_id, as_of, initial_cash, method) → raw.
# Workers AUTO OFF in Mode B — no cross-process invalidation; use clear_lab_score_cache.
_LAB_SCORE_CACHE: dict[tuple[str, str, float, str], float | None] = {}


@dataclass(frozen=True, slots=True)
class SimLabScoreFailure:
    """Fallo de puntuación por candidato (fail-closed → score=None)."""

    symbol: str
    strategy_definition_id: str | None
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "strategyDefinitionId": self.strategy_definition_id,
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class SimLabScoreBatch:
    """Resultado del productor: candidatos + fallos + metadatos de digest."""

    candidates: tuple[SimLabCandidate, ...]
    failures: tuple[SimLabScoreFailure, ...]
    as_of: str
    initial_cash: float

    def score_failures_payload(self) -> list[dict[str, Any]]:
        return [row.as_dict() for row in self.failures]


def clear_lab_score_cache() -> None:
    """Vacía el cache process-local de scores PIT (tests / reinicio de walk)."""
    _LAB_SCORE_CACHE.clear()


def apply_selection_k_penalty(
    score: float,
    k: int,
    *,
    alpha: float = SELECTION_K_PENALTY_ALPHA,
) -> float:
    """Penaliza score por tamaño de pool: ``score - alpha * log(max(k, 1))``."""
    raw = float(score)
    if not math.isfinite(raw):
        return raw
    adjusted = raw - float(alpha) * math.log(max(int(k), 1))
    return adjusted if math.isfinite(adjusted) else raw


def lab_score_cost_notes(*, initial_cash: float) -> tuple[str, ...]:
    """Notas honestas de cash/costes (entran en artefacto / digest notes)."""
    costs = REFERENCE_COSTS
    return (
        LAB_SCORE_METHOD_NOTE,
        f"labScoreInitialCash={float(initial_cash)}",
        (
            "labScoreCosts="
            f"commission_bps={float(costs.commission_bps)};"
            f"slippage_bps={float(costs.slippage_bps)};"
            f"spread_bps={float(costs.spread_bps)}"
        ),
    )


def lab_score_digest_fields(*, initial_cash: float) -> dict[str, Any]:
    """Campos estables para ``hash_extra`` / notes de reproducibilidad.

    ``labScoreMethod`` = ``trial_score_cpcv_v1`` (CPCV mean OOS cuando hay
    barras; holdout/IS fallback). Penalización K cuando ``pool_k > 1``.
    """
    costs = REFERENCE_COSTS
    return {
        "labScoreInitialCash": float(initial_cash),
        "labScoreCosts": {
            "commissionBps": float(costs.commission_bps),
            "slippageBps": float(costs.slippage_bps),
            "spreadBps": float(costs.spread_bps),
        },
        "labScoreMethod": LAB_SCORE_METHOD,
        "labScoreCpcvGroups": int(LAB_SCORE_CPCV_GROUPS),
        "labScoreHoldoutOosPct": float(LAB_SCORE_HOLDOUT_OOS_PCT),
        "selectionKPenaltyAlpha": float(SELECTION_K_PENALTY_ALPHA),
    }


def build_sim_lab_candidates_scored_on_pit_bars(
    pool: Sequence[SimLabCandidate],
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    as_of: str,
    initial_cash: float = LAB_SCORE_INITIAL_CASH_DEFAULT,
    pool_k: int | None = None,
) -> tuple[SimLabCandidate, ...]:
    """Materializa ``score`` por simulación PIT; conserva symbol/binding/min_close.

    Por candidato: clampea barras del símbolo a ``as_of``, convierte a
    ``BacktestBarInput``, simula ``dict(binding.executable)`` con
    ``REFERENCE_COSTS``. Fallo → ``score=None`` (fail-closed).
    Si ``pool_k`` no es None y ``> 1``, aplica ``apply_selection_k_penalty``.
    """
    return score_sim_lab_candidates_on_pit_bars(
        pool,
        bars_by_symbol=bars_by_symbol,
        as_of=as_of,
        initial_cash=initial_cash,
        pool_k=pool_k,
    ).candidates


def score_sim_lab_candidates_on_pit_bars(
    pool: Sequence[SimLabCandidate],
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    as_of: str,
    initial_cash: float = LAB_SCORE_INITIAL_CASH_DEFAULT,
    pool_k: int | None = None,
) -> SimLabScoreBatch:
    """Como ``build_…`` pero también devuelve ``scoreFailures`` tipados.

    Cache process-local keyed by ``(executable_id, as_of, initial_cash, method)``
    → raw score (antes de K penalty). Workers AUTO OFF en Mode B — sin
    invalidación cross-process; ``clear_lab_score_cache()`` para tests.
    """
    day_key = str(as_of or "").strip()[:10]
    cash = float(initial_cash)
    k_eff = 1
    apply_k = False
    if pool_k is not None:
        k_eff = int(pool_k)
        apply_k = k_eff > 1
    scored: list[SimLabCandidate] = []
    failures: list[SimLabScoreFailure] = []
    for cand in pool:
        sym = str(cand.symbol or "").strip().upper()
        sid = cand.binding.strategy_definition_id
        raw_bars: Sequence[Any] = ()
        if sym:
            raw_bars = (
                bars_by_symbol.get(sym)
                or bars_by_symbol.get(str(cand.symbol or "").strip())
                or ()
            )
        pit = clamp_bars_as_of(raw_bars, day_key)
        score, reason = _score_on_pit_bars_with_reason(
            pit,
            dict(cand.binding.executable),
            initial_cash=cash,
            as_of=day_key,
        )
        if score is not None and apply_k:
            score = apply_selection_k_penalty(score, k_eff)
        if score is None:
            failures.append(
                SimLabScoreFailure(
                    symbol=sym or str(cand.symbol or ""),
                    strategy_definition_id=sid,
                    reason=reason or "score_unavailable",
                )
            )
        scored.append(
            SimLabCandidate(
                symbol=cand.symbol,
                binding=cand.binding,
                score=score,
                min_close=cand.min_close,
            )
        )
    return SimLabScoreBatch(
        candidates=tuple(scored),
        failures=tuple(failures),
        as_of=day_key,
        initial_cash=cash,
    )


def trial_score_cpcv_v1(
    bars: Sequence[BacktestBarInput],
    executable: dict[str, Any],
    *,
    initial_cash: float = LAB_SCORE_INITIAL_CASH_DEFAULT,
    n_groups: int = LAB_SCORE_CPCV_GROUPS,
) -> float | None:
    """Mean OOS ``trial_score`` across CPCV paths for a fixed candidate.

    Uses ``split_cpcv_paths`` + ``aggregate_cpcv_metrics`` (LAB mins /
    purge/embargo defaults). Returns ``None`` when bars are insufficient for
    CPCV or no path yields a finite OOS score (caller may fall back to
    holdout/IS). Does **not** run grid search or PBO.
    """
    from bolsa_analytics.optimize.cpcv import (  # noqa: PLC0415
        aggregate_cpcv_metrics,
        split_cpcv_paths,
    )
    from bolsa_analytics.optimize.rules_grid import (  # noqa: PLC0415
        _simulate_rules_strategy,
    )

    prepared = list(bars)
    try:
        paths = split_cpcv_paths(prepared, n_groups)
    except ValueError:
        return None
    if not paths:
        return None

    oos_scores: list[float] = []
    for path in paths:
        oos = _simulate_score_or_none(
            path.test_bars,
            executable,
            initial_cash=initial_cash,
            simulate=_simulate_rules_strategy,
        )
        if oos is not None:
            oos_scores.append(oos)
    if not oos_scores:
        return None

    metrics = aggregate_cpcv_metrics(is_scores=[], oos_scores=oos_scores)
    mean_oos = metrics.get("meanOosScore")
    if mean_oos is None:
        return None
    raw = float(mean_oos)
    return raw if math.isfinite(raw) else None


def _simulate_score_or_none(
    bars: Sequence[BacktestBarInput],
    executable: dict[str, Any],
    *,
    initial_cash: float,
    simulate: Any,
) -> float | None:
    if not bars:
        return None
    try:
        metrics = simulate(
            list(bars),
            executable,
            initial_cash=initial_cash,
            costs=REFERENCE_COSTS,
        )
        raw = float(metrics["score"])
        return raw if math.isfinite(raw) else None
    except (TypeError, ValueError, KeyError, AttributeError):
        return None


def _score_holdout_or_is(
    prepared: list[BacktestBarInput],
    executable: dict[str, Any],
    *,
    initial_cash: float,
    simulate: Any,
) -> float | None:
    """Holdout OOS (25%) when split ok; else full PIT IS. Fail → None."""
    from bolsa_analytics.optimize.holdout import (  # noqa: PLC0415
        split_holdout_bars,
    )

    try:
        split = split_holdout_bars(prepared, LAB_SCORE_HOLDOUT_OOS_PCT)
    except ValueError:
        split = None
    if split is not None and split.oos_bars:
        oos = _simulate_score_or_none(
            split.oos_bars,
            executable,
            initial_cash=initial_cash,
            simulate=simulate,
        )
        if oos is not None:
            return oos
        # OOS window too thin / no trades → fall back to full PIT IS.
    return _simulate_score_or_none(
        prepared,
        executable,
        initial_cash=initial_cash,
        simulate=simulate,
    )


def _score_on_pit_bars_with_reason(
    bars: Sequence[Any],
    executable: dict[str, Any],
    *,
    initial_cash: float,
    as_of: str = "",
) -> tuple[float | None, str | None]:
    """Simula y devuelve ``(score, reason)``; fail-closed → ``(None, reason)``.

    Memoiza por ``(executable_id, as_of, initial_cash, method)``. Cache is
    process-local (workers AUTO OFF); call ``clear_lab_score_cache`` between
    isolated runs.
    """
    exe_id = str(executable.get("id") or "").strip()
    day_key = str(as_of or "").strip()[:10]
    cache_key = (exe_id, day_key, float(initial_cash), LAB_SCORE_METHOD)
    if exe_id and day_key and cache_key in _LAB_SCORE_CACHE:
        cached = _LAB_SCORE_CACHE[cache_key]
        if cached is None:
            return None, "score_unavailable"
        return float(cached), None

    if not bars:
        score, reason = None, "empty_bars"
    else:
        try:
            prepared = [_as_backtest_bar(bar) for bar in bars]
            from bolsa_analytics.optimize.rules_grid import (  # noqa: PLC0415
                _simulate_rules_strategy,
            )

            cpcv_score = trial_score_cpcv_v1(
                prepared,
                executable,
                initial_cash=initial_cash,
                n_groups=LAB_SCORE_CPCV_GROUPS,
            )
            if cpcv_score is not None:
                score, reason = float(cpcv_score), None
            else:
                # Fail-closed CPCV (bars insufficient / no path scores) → holdout/IS.
                fallback = _score_holdout_or_is(
                    prepared,
                    executable,
                    initial_cash=initial_cash,
                    simulate=_simulate_rules_strategy,
                )
                if fallback is not None:
                    score, reason = float(fallback), None
                else:
                    score, reason = None, "score_unavailable"
        except (TypeError, ValueError, KeyError, AttributeError) as exc:
            score, reason = None, type(exc).__name__
        except Exception as exc:  # noqa: BLE001 — sin evidencia no se inventa.
            score, reason = None, type(exc).__name__

    if exe_id and day_key:
        _LAB_SCORE_CACHE[cache_key] = score
    return score, reason


def _as_backtest_bar(bar: Any) -> BacktestBarInput:
    """Adapta barra ORM/dict/``BacktestBarInput`` (mismo contrato que optimize/shadow)."""
    if isinstance(bar, BacktestBarInput):
        return bar

    def _get(name: str, default: Any = None) -> Any:
        if isinstance(bar, Mapping):
            return bar.get(name, default)
        return getattr(bar, name, default)

    timestamp = _get("timestamp", _get("bar_time", _get("date", "")))
    return BacktestBarInput(
        timestamp=str(timestamp),
        close=float(_get("close")),
        open=_optional_float(_get("open")),
        high=_optional_float(_get("high")),
        low=_optional_float(_get("low")),
        volume=_optional_float(_get("volume")) or 0.0,
    )


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None

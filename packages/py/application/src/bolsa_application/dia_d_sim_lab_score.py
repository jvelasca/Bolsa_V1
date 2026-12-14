"""Sim Walk S5.1/S5.2 — productor de ``SimLabCandidate.score`` sobre barras PIT.

Evalúa cada candidato con el mismo motor de reglas del LAB
(``_simulate_rules_strategy`` + ``REFERENCE_COSTS``) sobre barras clampeadas
``<= as_of``. Fail-closed: fallo / ValueError / barras insuficientes →
``score=None``. El ``binding.edge`` **nunca** rankea ni rellena el score.

Esto ≠ CPCV/LAB completo de producción; solo materializa scores para el
reselector ``score-on-pit-bars-v2``. El score es ``trial_score`` in-sample
hasta D — no medir calidad de selección OOS.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from bolsa_analytics.backtest import REFERENCE_COSTS, BacktestBarInput
from bolsa_application.closed_bars import clamp_bars_as_of
from bolsa_application.dia_d_sim_lab_reselect import SimLabCandidate

__all__ = [
    "LAB_SCORE_INITIAL_CASH_DEFAULT",
    "LAB_SCORE_METHOD_NOTE",
    "SimLabScoreFailure",
    "SimLabScoreBatch",
    "build_sim_lab_candidates_scored_on_pit_bars",
    "lab_score_cost_notes",
    "lab_score_digest_fields",
    "score_sim_lab_candidates_on_pit_bars",
]

LAB_SCORE_INITIAL_CASH_DEFAULT = 10_000.0
LAB_SCORE_METHOD_NOTE = (
    "LAB score = trial_score in-sample sobre barras PIT ≤ as_of "
    "(≠ CPCV / OOS; no es calidad de selección out-of-sample)"
)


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
    """Campos estables para ``hash_extra`` / notes de reproducibilidad."""
    costs = REFERENCE_COSTS
    return {
        "labScoreInitialCash": float(initial_cash),
        "labScoreCosts": {
            "commissionBps": float(costs.commission_bps),
            "slippageBps": float(costs.slippage_bps),
            "spreadBps": float(costs.spread_bps),
        },
        "labScoreMethod": "trial_score_pit_in_sample_v1",
    }


def build_sim_lab_candidates_scored_on_pit_bars(
    pool: Sequence[SimLabCandidate],
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    as_of: str,
    initial_cash: float = LAB_SCORE_INITIAL_CASH_DEFAULT,
) -> tuple[SimLabCandidate, ...]:
    """Materializa ``score`` por simulación PIT; conserva symbol/binding/min_close.

    Por candidato: clampea barras del símbolo a ``as_of``, convierte a
    ``BacktestBarInput``, simula ``dict(binding.executable)`` con
    ``REFERENCE_COSTS``. Fallo → ``score=None`` (fail-closed).
    """
    return score_sim_lab_candidates_on_pit_bars(
        pool,
        bars_by_symbol=bars_by_symbol,
        as_of=as_of,
        initial_cash=initial_cash,
    ).candidates


def score_sim_lab_candidates_on_pit_bars(
    pool: Sequence[SimLabCandidate],
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    as_of: str,
    initial_cash: float = LAB_SCORE_INITIAL_CASH_DEFAULT,
) -> SimLabScoreBatch:
    """Como ``build_…`` pero también devuelve ``scoreFailures`` tipados."""
    day_key = str(as_of or "").strip()[:10]
    cash = float(initial_cash)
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
        )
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


def _score_on_pit_bars_with_reason(
    bars: Sequence[Any],
    executable: dict[str, Any],
    *,
    initial_cash: float,
) -> tuple[float | None, str | None]:
    """Simula y devuelve ``(score, reason)``; fail-closed → ``(None, reason)``."""
    if not bars:
        return None, "empty_bars"
    try:
        prepared = [_as_backtest_bar(bar) for bar in bars]
        from bolsa_analytics.optimize.rules_grid import (  # noqa: PLC0415
            _simulate_rules_strategy,
        )

        metrics = _simulate_rules_strategy(
            prepared,
            executable,
            initial_cash=initial_cash,
            costs=REFERENCE_COSTS,
        )
        return float(metrics["score"]), None
    except (TypeError, ValueError, KeyError, AttributeError) as exc:
        return None, type(exc).__name__
    except Exception as exc:  # noqa: BLE001 — sin evidencia no se inventa.
        return None, type(exc).__name__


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

"""Sim Walk S5.1 — productor headless de ``SimLabCandidate.score`` sobre barras PIT.

Evalúa cada candidato con el mismo motor de reglas del LAB
(``_simulate_rules_strategy`` + ``REFERENCE_COSTS``) sobre barras clampeadas
``<= as_of``. Fail-closed: fallo / ValueError / barras insuficientes →
``score=None``. El ``binding.edge`` **nunca** rankea ni rellena el score.

Esto ≠ CPCV/LAB completo de producción; solo materializa scores para el
reselector ``score-on-pit-bars-v2``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from bolsa_analytics.backtest import REFERENCE_COSTS, BacktestBarInput
from bolsa_application.closed_bars import clamp_bars_as_of
from bolsa_application.dia_d_sim_lab_reselect import SimLabCandidate

__all__ = [
    "build_sim_lab_candidates_scored_on_pit_bars",
]


def build_sim_lab_candidates_scored_on_pit_bars(
    pool: Sequence[SimLabCandidate],
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    as_of: str,
    initial_cash: float = 10_000.0,
) -> tuple[SimLabCandidate, ...]:
    """Materializa ``score`` por simulación PIT; conserva symbol/binding/min_close.

    Por candidato: clampea barras del símbolo a ``as_of``, convierte a
    ``BacktestBarInput``, simula ``dict(binding.executable)`` con
    ``REFERENCE_COSTS``. Fallo → ``score=None`` (fail-closed).
    """
    day_key = str(as_of or "").strip()[:10]
    cash = float(initial_cash)
    scored: list[SimLabCandidate] = []
    for cand in pool:
        sym = str(cand.symbol or "").strip().upper()
        raw_bars: Sequence[Any] = ()
        if sym:
            raw_bars = (
                bars_by_symbol.get(sym)
                or bars_by_symbol.get(str(cand.symbol or "").strip())
                or ()
            )
        pit = clamp_bars_as_of(raw_bars, day_key)
        score = _score_on_pit_bars(
            pit,
            dict(cand.binding.executable),
            initial_cash=cash,
        )
        scored.append(
            SimLabCandidate(
                symbol=cand.symbol,
                binding=cand.binding,
                score=score,
                min_close=cand.min_close,
            )
        )
    return tuple(scored)


def _score_on_pit_bars(
    bars: Sequence[Any],
    executable: dict[str, Any],
    *,
    initial_cash: float,
) -> float | None:
    """Simula y devuelve ``metrics['score']``; fail-closed → ``None``."""
    if not bars:
        return None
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
        return float(metrics["score"])
    except (TypeError, ValueError, KeyError, AttributeError):
        return None
    except Exception:  # noqa: BLE001 — sin evidencia no se inventa: fail-closed.
        return None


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

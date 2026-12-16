"""Capital de referencia y reinversión híbrida de la cartera AUTO (ADR-057).

Funciones puras y deterministas: ``C_ref`` es la base del riesgo y ``D_t`` la
base de exposición y pesos. Los beneficios realizados netos solo desbloquean
``D_t`` cuando la reinversión opt-in está activa y el umbral se cruza; nunca
incrementan el riesgo por operación ni el presupuesto global de riesgo.

Cualquier magnitud no finita o política inválida falla cerrado con
``ValueError`` (el llamante debe vetar aperturas, nunca asumir cero).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

__all__ = [
    "PortfolioCapitalState",
    "EffectivePortfolioLimits",
    "compute_capital_state",
    "compute_effective_limits",
]


@dataclass(frozen=True, slots=True)
class PortfolioCapitalState:
    c_ref: float
    r_t: float
    equity_t: float
    reinvest_enabled: bool
    reinvest_active: bool
    unlocked_profit: float
    d_t: float
    reinvest_deactivated: bool
    new_exposure_frozen: bool


@dataclass(frozen=True, slots=True)
class EffectivePortfolioLimits:
    c_ref: float
    d_t: float
    r_t: float
    unlocked_profit: float
    reinvest_active: bool
    max_risk_per_trade: float
    risk_budget: float
    gross_cap: float
    single_name_cap: float
    sector_cap: float
    correlation_cluster_cap: float
    target_weight_pct: float
    new_exposure_frozen: bool


def _require_finite(name: str, value: Any, *, minimum: float | None = None) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{name}:not_a_number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name}:not_a_number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name}:not_finite")
    if minimum is not None and number < minimum:
        raise ValueError(f"{name}:below_minimum")
    return number


def compute_capital_state(
    *,
    c_ref: float,
    equity_t: float,
    r_t: float,
    gross_t: float,
    reinvest_enabled: bool,
    threshold_pct: float,
    hysteresis_pct: float,
    max_increment_pct: float,
    prev_reinvest_active: bool = False,
) -> PortfolioCapitalState:
    """Calcula ``D_t`` y el desbloqueo de beneficio realizado acumulado.

    - ``reinvest_enabled=False`` ⇒ ``D_t = C_ref`` (política histórica).
    - Activación: ``R_t >= threshold_pct % de C_ref`` desbloquea TODO ``R_t``
      positivo acumulado, topado a ``max_increment_pct % de C_ref``.
    - Histéresis: el estado activo se conserva si
      ``R_t >= (threshold_pct - hysteresis_pct) % de C_ref`` y nunca se activa
      por sí sola.
    - ``D_t = min(equity_t, C_ref + unlockedProfit_t)``.
    """
    c_ref_f = _require_finite("C_ref", c_ref, minimum=0.0)
    if c_ref_f <= 0.0:
        raise ValueError("C_ref:must_be_positive")
    equity_f = _require_finite("equity_t", equity_t)
    r_f = _require_finite("R_t", r_t)
    gross_f = _require_finite("gross_t", gross_t)
    threshold = _require_finite("threshold_pct", threshold_pct, minimum=0.0)
    hysteresis = _require_finite("hysteresis_pct", hysteresis_pct, minimum=0.0)
    max_inc = _require_finite("max_increment_pct", max_increment_pct, minimum=0.0)
    if hysteresis > threshold + 1e-9:
        raise ValueError("hysteresis_pct:gt_threshold_pct")
    if threshold > 100.0 or max_inc > 100.0:
        raise ValueError("percentage:out_of_range")

    if not reinvest_enabled:
        active = False
        unlocked = 0.0
    else:
        activation = threshold / 100.0 * c_ref_f
        keep = (threshold - hysteresis) / 100.0 * c_ref_f
        activated = r_f >= activation - 1e-9
        retained = bool(prev_reinvest_active and r_f >= keep - 1e-9)
        active = bool(activated or retained)
        unlocked = min(max(r_f, 0.0), max_inc / 100.0 * c_ref_f) if active else 0.0

    d_t = min(equity_f, c_ref_f + unlocked)
    deactivated = bool(prev_reinvest_active and not active)
    frozen = bool(deactivated and gross_f > d_t + 1e-9)
    return PortfolioCapitalState(
        c_ref=c_ref_f,
        r_t=r_f,
        equity_t=equity_f,
        reinvest_enabled=bool(reinvest_enabled),
        reinvest_active=active,
        unlocked_profit=unlocked,
        d_t=d_t,
        reinvest_deactivated=deactivated,
        new_exposure_frozen=frozen,
    )


def compute_effective_limits(
    policy: Any,
    *,
    equity_t: float,
    realized_net_profit: float,
    gross_t: float,
    prev_reinvest_active: bool = False,
) -> EffectivePortfolioLimits:
    """Límites efectivos del día derivados de la política y del estado de capital."""
    state = compute_capital_state(
        c_ref=float(getattr(policy, "reference_capital", 100_000.0)),
        equity_t=equity_t,
        r_t=realized_net_profit,
        gross_t=gross_t,
        reinvest_enabled=bool(getattr(policy, "profit_reinvest_enabled", False)),
        threshold_pct=float(getattr(policy, "profit_reinvest_threshold_pct", 25.0)),
        hysteresis_pct=float(getattr(policy, "profit_reinvest_hysteresis_pct", 5.0)),
        max_increment_pct=float(
            getattr(policy, "profit_reinvest_max_increment_pct", 50.0)
        ),
        prev_reinvest_active=prev_reinvest_active,
    )
    max_risk_pct = _require_finite(
        "maxRiskPerTradePct", getattr(policy, "max_risk_per_trade_pct", 1.0), minimum=0.0
    )
    risk_budget_pct = _require_finite(
        "riskBudgetPct", getattr(policy, "risk_budget_pct", 6.0), minimum=0.0
    )
    max_single_pct = _require_finite(
        "maxSingleNamePct", getattr(policy, "max_single_name_pct", 20.0), minimum=0.0
    )
    max_sector_pct = _require_finite(
        "maxSectorExposurePct",
        getattr(policy, "max_sector_exposure_pct", 40.0),
        minimum=0.0,
    )
    cluster_pct = _require_finite(
        "maxCorrelationClusterExposurePct",
        getattr(policy, "max_correlation_cluster_exposure_pct", 40.0),
        minimum=0.0,
    )
    target_positions = int(getattr(policy, "target_positions", 6) or 6)
    if target_positions <= 0:
        raise ValueError("targetPositions:must_be_positive")
    target_weight_pct = min(max_single_pct, 100.0 / target_positions)
    gross_cap = state.d_t
    configured_gross = getattr(policy, "portfolio_gross_max", None)
    if configured_gross is not None:
        configured = _require_finite("portfolioGrossMax", configured_gross, minimum=0.0)
        gross_cap = min(gross_cap, configured)
    return EffectivePortfolioLimits(
        c_ref=state.c_ref,
        d_t=state.d_t,
        r_t=state.r_t,
        unlocked_profit=state.unlocked_profit,
        reinvest_active=state.reinvest_active,
        max_risk_per_trade=max_risk_pct / 100.0 * state.c_ref,
        risk_budget=risk_budget_pct / 100.0 * state.c_ref,
        gross_cap=gross_cap,
        single_name_cap=max_single_pct / 100.0 * state.d_t,
        sector_cap=max_sector_pct / 100.0 * state.d_t,
        correlation_cluster_cap=cluster_pct / 100.0 * state.d_t,
        target_weight_pct=target_weight_pct,
        new_exposure_frozen=state.new_exposure_frozen,
    )

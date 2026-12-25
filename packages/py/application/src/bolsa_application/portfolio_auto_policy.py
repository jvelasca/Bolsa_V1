"""Política de cartera AUTO por cuenta (SoT servidor) — bandas € + % + diversificación.

Sello A (cartera AUTO completa): sustituye las preferencias DemoBook en localStorage
como fuente de verdad para sizing y gates de apertura. Sin fila ⇒ defaults conservadores
con ``is_default=True`` (fail-closed: no relaja techos).

Convenciones: Protocol + gemelo in-memory, imports de fila perezosos, ON CONFLICT.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Literal, Protocol

from bolsa_analytics.cognitive.risk_allocator import RiskAllocatorConfig

__all__ = [
    "PortfolioAutoPolicy",
    "PortfolioAutoPolicyStore",
    "InMemoryPortfolioAutoPolicyStore",
    "PostgresPortfolioAutoPolicyStore",
    "default_portfolio_auto_policy",
    "policy_from_dict",
    "validate_portfolio_auto_policy",
    "to_risk_allocator_config",
    "risk_budget_pct_for_snapshot",
]

FeedbackMode = Literal["off", "advisory", "governed"]


@dataclass(frozen=True, slots=True)
class PortfolioAutoPolicy:
    account_id: str
    enabled: bool = False
    # Capital y reinversión híbrida (Fase 1 · ADR-057 · aprobado 2026-12-15)
    reference_capital: float = 100_000.0
    profit_reinvest_enabled: bool = False
    profit_reinvest_threshold_pct: float = 25.0
    profit_reinvest_hysteresis_pct: float = 5.0
    profit_reinvest_max_increment_pct: float = 50.0
    # Motor %
    max_risk_per_trade_pct: float = 1.0
    max_position_pct: float = 20.0
    risk_budget_pct: float = 6.0
    # Bandas EUR (duras)
    buy_notional_min: float = 100.0
    buy_notional_max: float = 5000.0
    sell_notional_min: float = 50.0
    sell_notional_max: float | None = None  # None = sin techo para venta discrecional
    portfolio_gross_max: float | None = None  # None = sin techo absoluto
    cash_reserve_min: float = 0.0
    # Cupos de deploy BUY (Fase 1 · 2.11.210): None = desactivado
    buy_notional_day_max: float | None = None
    buy_notional_week_max: float | None = None
    # Diversificación y distribución conjunta
    max_open_positions: int = 10
    target_positions: int = 6
    max_sector_exposure_pct: float = 40.0
    max_single_name_pct: float = 20.0
    min_names_target: int = 3
    # Correlación y concentración por grupos (Fase 1 · §5.1)
    max_pairwise_correlation: float = 0.80
    correlation_lookback_days: int = 60
    correlation_min_observations: int = 40
    correlation_cluster_threshold: float = 0.60
    max_correlation_cluster_exposure_pct: float = 40.0
    # Rebalanceo y rotación (Fase 2)
    rebalance_band_pct: float = 5.0
    min_rebalance_notional: float = 50.0
    rotation_min_edge_bps: float = 20.0
    max_rotations_per_day: int = 2
    # Mandatos
    auto_adopt_top_rank: int = 1
    auto_rotate_on_degrade: bool = True
    require_lab_validated: bool = True
    # Bucle
    feedback_mode: FeedbackMode = "governed"
    # Meta
    armed_at: str | None = None
    updated_at: str | None = None
    actor: str | None = None
    version: int = 1
    is_default: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "accountId": self.account_id,
            "enabled": self.enabled,
            "referenceCapital": self.reference_capital,
            "profitReinvestEnabled": self.profit_reinvest_enabled,
            "profitReinvestThresholdPct": self.profit_reinvest_threshold_pct,
            "profitReinvestHysteresisPct": self.profit_reinvest_hysteresis_pct,
            "profitReinvestMaxIncrementPct": self.profit_reinvest_max_increment_pct,
            "maxRiskPerTradePct": self.max_risk_per_trade_pct,
            "maxPositionPct": self.max_position_pct,
            "riskBudgetPct": self.risk_budget_pct,
            "buyNotionalMin": self.buy_notional_min,
            "buyNotionalMax": self.buy_notional_max,
            "sellNotionalMin": self.sell_notional_min,
            "sellNotionalMax": self.sell_notional_max,
            "portfolioGrossMax": self.portfolio_gross_max,
            "cashReserveMin": self.cash_reserve_min,
            "buyNotionalDayMax": self.buy_notional_day_max,
            "buyNotionalWeekMax": self.buy_notional_week_max,
            "maxOpenPositions": self.max_open_positions,
            "targetPositions": self.target_positions,
            "maxSectorExposurePct": self.max_sector_exposure_pct,
            "maxSingleNamePct": self.max_single_name_pct,
            "minNamesTarget": self.min_names_target,
            "maxPairwiseCorrelation": self.max_pairwise_correlation,
            "correlationLookbackDays": self.correlation_lookback_days,
            "correlationMinObservations": self.correlation_min_observations,
            "correlationClusterThreshold": self.correlation_cluster_threshold,
            "maxCorrelationClusterExposurePct": self.max_correlation_cluster_exposure_pct,
            "rebalanceBandPct": self.rebalance_band_pct,
            "minRebalanceNotional": self.min_rebalance_notional,
            "rotationMinEdgeBps": self.rotation_min_edge_bps,
            "maxRotationsPerDay": self.max_rotations_per_day,
            "autoAdoptTopRank": self.auto_adopt_top_rank,
            "autoRotateOnDegrade": self.auto_rotate_on_degrade,
            "requireLabValidated": self.require_lab_validated,
            "feedbackMode": self.feedback_mode,
            "armedAt": self.armed_at,
            "updatedAt": self.updated_at,
            "actor": self.actor,
            "version": self.version,
            "isDefault": self.is_default,
        }


def default_portfolio_auto_policy(account_id: str) -> PortfolioAutoPolicy:
    return PortfolioAutoPolicy(account_id=account_id, is_default=True)


_NUM_FIELDS: dict[str, tuple[str, float, float, bool]] = {
    # name → (alias, low, high, integer)
    "reference_capital": ("referenceCapital", 1.0, 1_000_000_000.0, False),
    "profit_reinvest_threshold_pct": (
        "profitReinvestThresholdPct",
        0.0,
        100.0,
        False,
    ),
    "profit_reinvest_hysteresis_pct": (
        "profitReinvestHysteresisPct",
        0.0,
        100.0,
        False,
    ),
    "profit_reinvest_max_increment_pct": (
        "profitReinvestMaxIncrementPct",
        0.0,
        100.0,
        False,
    ),
    "max_risk_per_trade_pct": ("maxRiskPerTradePct", 0.05, 10.0, False),
    "max_position_pct": ("maxPositionPct", 1.0, 100.0, False),
    "risk_budget_pct": ("riskBudgetPct", 0.5, 50.0, False),
    "buy_notional_min": ("buyNotionalMin", 1.0, 1_000_000.0, False),
    "buy_notional_max": ("buyNotionalMax", 1.0, 10_000_000.0, False),
    "sell_notional_min": ("sellNotionalMin", 1.0, 1_000_000.0, False),
    "cash_reserve_min": ("cashReserveMin", 0.0, 10_000_000.0, False),
    "max_open_positions": ("maxOpenPositions", 1, 40, True),
    "target_positions": ("targetPositions", 1, 40, True),
    "max_sector_exposure_pct": ("maxSectorExposurePct", 5.0, 100.0, False),
    "max_single_name_pct": ("maxSingleNamePct", 1.0, 100.0, False),
    "min_names_target": ("minNamesTarget", 1, 40, True),
    "max_pairwise_correlation": ("maxPairwiseCorrelation", 0.0, 1.0, False),
    "correlation_lookback_days": ("correlationLookbackDays", 2, 504, True),
    "correlation_min_observations": ("correlationMinObservations", 2, 504, True),
    "correlation_cluster_threshold": ("correlationClusterThreshold", 0.0, 1.0, False),
    "max_correlation_cluster_exposure_pct": (
        "maxCorrelationClusterExposurePct",
        0.0,
        100.0,
        False,
    ),
    "rebalance_band_pct": ("rebalanceBandPct", 0.0, 100.0, False),
    "min_rebalance_notional": ("minRebalanceNotional", 1.0, 1_000_000.0, False),
    "rotation_min_edge_bps": ("rotationMinEdgeBps", 0.0, 10_000.0, False),
    "max_rotations_per_day": ("maxRotationsPerDay", 0, 100, True),
    "auto_adopt_top_rank": ("autoAdoptTopRank", 1, 3, True),
}


def validate_portfolio_auto_policy(policy: PortfolioAutoPolicy) -> list[str]:
    problems: list[str] = []
    for name, (alias, low, high, integer) in _NUM_FIELDS.items():
        value = getattr(policy, name)
        if isinstance(value, bool) or not isinstance(value, int | float):
            problems.append(f"{alias}:not_a_number")
            continue
        if not math.isfinite(float(value)):
            problems.append(f"{alias}:not_finite")
            continue
        if integer and int(value) != value:
            problems.append(f"{alias}:not_integer")
            continue
        if float(value) < low or float(value) > high:
            problems.append(f"{alias}:out_of_range[{low},{high}]")
    if policy.portfolio_gross_max is not None:
        g = policy.portfolio_gross_max
        if not isinstance(g, int | float) or isinstance(g, bool) or not math.isfinite(float(g)):
            problems.append("portfolioGrossMax:not_finite")
        elif float(g) < 1.0:
            problems.append("portfolioGrossMax:out_of_range[1,]")
    if policy.sell_notional_max is not None:
        smax = policy.sell_notional_max
        if (
            isinstance(smax, bool)
            or not isinstance(smax, int | float)
            or not math.isfinite(float(smax))
        ):
            problems.append("sellNotionalMax:not_finite")
        elif float(smax) < 1.0:
            problems.append("sellNotionalMax:out_of_range[1,]")
        elif float(smax) + 1e-9 < float(policy.sell_notional_min):
            problems.append("sellNotionalMax:lt_sellNotionalMin")
    if policy.profit_reinvest_hysteresis_pct > policy.profit_reinvest_threshold_pct + 1e-9:
        problems.append("profitReinvestHysteresisPct:gt_profitReinvestThresholdPct")
    if policy.profit_reinvest_threshold_pct > 0 and policy.profit_reinvest_max_increment_pct <= 0:
        problems.append("profitReinvestMaxIncrementPct:must_be_positive")
    if policy.correlation_min_observations > policy.correlation_lookback_days:
        problems.append("correlationMinObservations:gt_correlationLookbackDays")
    if policy.target_positions > policy.max_open_positions:
        problems.append("targetPositions:gt_maxOpenPositions")
    for opt_name, opt_alias in (
        ("buy_notional_day_max", "buyNotionalDayMax"),
        ("buy_notional_week_max", "buyNotionalWeekMax"),
    ):
        opt = getattr(policy, opt_name)
        if opt is None:
            continue
        if not isinstance(opt, int | float) or isinstance(opt, bool) or not math.isfinite(
            float(opt)
        ):
            problems.append(f"{opt_alias}:not_finite")
        elif float(opt) <= 0.0:
            problems.append(f"{opt_alias}:out_of_range(0,]")
        elif float(opt) > 50_000_000.0:
            problems.append(f"{opt_alias}:out_of_range(0,50000000]")
    if (
        policy.buy_notional_day_max is not None
        and policy.buy_notional_week_max is not None
        and float(policy.buy_notional_day_max) > float(policy.buy_notional_week_max) + 1e-9
    ):
        problems.append("buyNotionalDayMax:gt_buyNotionalWeekMax")
    if policy.buy_notional_min > policy.buy_notional_max:
        problems.append("buyNotionalMin:gt_buyNotionalMax")
    if policy.max_single_name_pct > policy.max_position_pct + 1e-9:
        # Single-name cap should not exceed position pct (soft consistency).
        pass
    if policy.feedback_mode not in ("off", "advisory", "governed"):
        problems.append("feedbackMode:invalid")
    if policy.min_names_target > policy.max_open_positions:
        problems.append("minNamesTarget:gt_maxOpenPositions")
    return problems


def policy_from_dict(account_id: str, data: dict[str, Any]) -> PortfolioAutoPolicy:
    base = default_portfolio_auto_policy(account_id)
    changes: dict[str, Any] = {}
    for name, (alias, _low, _high, integer) in _NUM_FIELDS.items():
        if alias in data and data[alias] is not None:
            raw = data[alias]
            if integer and isinstance(raw, float) and raw.is_integer():
                raw = int(raw)
            changes[name] = raw
    if "enabled" in data and data["enabled"] is not None:
        changes["enabled"] = bool(data["enabled"])
    if "portfolioGrossMax" in data:
        raw = data["portfolioGrossMax"]
        changes["portfolio_gross_max"] = None if raw is None else float(raw)
    if "sellNotionalMax" in data:
        raw = data["sellNotionalMax"]
        changes["sell_notional_max"] = None if raw is None else float(raw)
    if "buyNotionalDayMax" in data:
        raw = data["buyNotionalDayMax"]
        changes["buy_notional_day_max"] = None if raw is None else float(raw)
    if "buyNotionalWeekMax" in data:
        raw = data["buyNotionalWeekMax"]
        changes["buy_notional_week_max"] = None if raw is None else float(raw)
    for flag_name, alias in (
        ("profit_reinvest_enabled", "profitReinvestEnabled"),
        ("auto_rotate_on_degrade", "autoRotateOnDegrade"),
        ("require_lab_validated", "requireLabValidated"),
    ):
        if alias in data and data[alias] is not None:
            changes[flag_name] = bool(data[alias])
    if "feedbackMode" in data and data["feedbackMode"] is not None:
        changes["feedback_mode"] = str(data["feedbackMode"])
    if "armedAt" in data:
        changes["armed_at"] = data["armedAt"]
    if (
        "targetPositions" not in data
        and "max_open_positions" in changes
        and "target_positions" not in changes
    ):
        try:
            max_open = int(changes["max_open_positions"])
            if max_open > 0 and int(base.target_positions) > max_open:
                changes["target_positions"] = max_open
        except (TypeError, ValueError):
            pass
    policy = replace(base, is_default=False, **changes)
    problems = validate_portfolio_auto_policy(policy)
    if problems:
        raise ValueError("invalid portfolio auto policy: " + ", ".join(problems))
    return policy


def to_risk_allocator_config(policy: PortfolioAutoPolicy) -> RiskAllocatorConfig:
    """Traduce la política de cuenta al config del RiskAllocator (% + bandas €)."""
    return RiskAllocatorConfig(
        max_risk_per_trade_pct=policy.max_risk_per_trade_pct,
        max_position_pct=min(policy.max_position_pct, policy.max_single_name_pct),
        max_position_value=policy.buy_notional_max,
        buy_notional_min=policy.buy_notional_min,
        buy_notional_max=policy.buy_notional_max,
        cash_reserve_min=policy.cash_reserve_min,
        portfolio_gross_max=policy.portfolio_gross_max,
    )


def risk_budget_pct_for_snapshot(
    fallback_pct: float,
    policy: PortfolioAutoPolicy | None = None,
) -> float:
    """Pct del presupuesto de riesgo de la foto del worker (Fase 1 · ADR-054).

    Con política ``enabled`` ⇒ ``policy.risk_budget_pct`` (no env/tunables).
    ``None`` o ``enabled=False`` ⇒ ``fallback_pct`` (Δ = 0 frente al histórico).
    """
    if policy is not None and bool(getattr(policy, "enabled", False)):
        return float(policy.risk_budget_pct)
    return float(fallback_pct)


def _to_iso(value: Any) -> str | None:
    if value is None:
        return None
    return value if isinstance(value, str) else str(value.isoformat())


def _to_instant(value: Any) -> Any:
    from datetime import UTC, datetime

    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _row_to_policy(row: Any) -> PortfolioAutoPolicy:
    mode = str(getattr(row, "feedback_mode", None) or "governed")
    if mode not in ("off", "advisory", "governed"):
        mode = "governed"
    return PortfolioAutoPolicy(
        account_id=str(row.account_id),
        enabled=bool(row.enabled),
        reference_capital=float(getattr(row, "reference_capital", 100_000.0)),
        profit_reinvest_enabled=bool(
            getattr(row, "profit_reinvest_enabled", False)
        ),
        profit_reinvest_threshold_pct=float(
            getattr(row, "profit_reinvest_threshold_pct", 25.0)
        ),
        profit_reinvest_hysteresis_pct=float(
            getattr(row, "profit_reinvest_hysteresis_pct", 5.0)
        ),
        profit_reinvest_max_increment_pct=float(
            getattr(row, "profit_reinvest_max_increment_pct", 50.0)
        ),
        max_risk_per_trade_pct=float(row.max_risk_per_trade_pct),
        max_position_pct=float(row.max_position_pct),
        risk_budget_pct=float(row.risk_budget_pct),
        buy_notional_min=float(row.buy_notional_min),
        buy_notional_max=float(row.buy_notional_max),
        sell_notional_min=float(row.sell_notional_min),
        sell_notional_max=(
            None
            if getattr(row, "sell_notional_max", None) is None
            else float(row.sell_notional_max)
        ),
        portfolio_gross_max=(
            None
            if row.portfolio_gross_max is None
            else float(row.portfolio_gross_max)
        ),
        cash_reserve_min=float(row.cash_reserve_min),
        buy_notional_day_max=(
            None
            if getattr(row, "buy_notional_day_max", None) is None
            else float(row.buy_notional_day_max)
        ),
        buy_notional_week_max=(
            None
            if getattr(row, "buy_notional_week_max", None) is None
            else float(row.buy_notional_week_max)
        ),
        max_open_positions=int(row.max_open_positions),
        target_positions=int(getattr(row, "target_positions", 6)),
        max_sector_exposure_pct=float(row.max_sector_exposure_pct),
        max_single_name_pct=float(row.max_single_name_pct),
        min_names_target=int(row.min_names_target),
        max_pairwise_correlation=float(
            getattr(row, "max_pairwise_correlation", 0.80)
        ),
        correlation_lookback_days=int(
            getattr(row, "correlation_lookback_days", 60)
        ),
        correlation_min_observations=int(
            getattr(row, "correlation_min_observations", 40)
        ),
        correlation_cluster_threshold=float(
            getattr(row, "correlation_cluster_threshold", 0.60)
        ),
        max_correlation_cluster_exposure_pct=float(
            getattr(row, "max_correlation_cluster_exposure_pct", 40.0)
        ),
        rebalance_band_pct=float(getattr(row, "rebalance_band_pct", 5.0)),
        min_rebalance_notional=float(
            getattr(row, "min_rebalance_notional", 50.0)
        ),
        rotation_min_edge_bps=float(
            getattr(row, "rotation_min_edge_bps", 20.0)
        ),
        max_rotations_per_day=int(getattr(row, "max_rotations_per_day", 2)),
        auto_adopt_top_rank=int(row.auto_adopt_top_rank),
        auto_rotate_on_degrade=bool(row.auto_rotate_on_degrade),
        require_lab_validated=bool(row.require_lab_validated),
        feedback_mode=mode,  # type: ignore[arg-type]
        armed_at=_to_iso(row.armed_at),
        updated_at=_to_iso(row.updated_at),
        actor=row.actor,
        version=int(row.version or 1),
    )


class PortfolioAutoPolicyStore(Protocol):
    async def load(self, account_id: str) -> PortfolioAutoPolicy: ...

    async def save(self, policy: PortfolioAutoPolicy) -> bool: ...


class InMemoryPortfolioAutoPolicyStore:
    def __init__(self) -> None:
        self._rows: dict[str, PortfolioAutoPolicy] = {}

    async def load(self, account_id: str) -> PortfolioAutoPolicy:
        return self._rows.get(account_id) or default_portfolio_auto_policy(account_id)

    async def save(self, policy: PortfolioAutoPolicy) -> bool:
        problems = validate_portfolio_auto_policy(policy)
        if problems:
            raise ValueError("invalid portfolio auto policy: " + ", ".join(problems))
        existing = self._rows.get(policy.account_id)
        version = 1 if existing is None else existing.version + 1
        self._rows[policy.account_id] = replace(policy, version=version, is_default=False)
        return existing is None


class PostgresPortfolioAutoPolicyStore:
    def __init__(self, session: Any, *, autocommit: bool = True) -> None:
        self._session = session
        self._autocommit = autocommit

    @property
    def session(self) -> Any:
        """Sesión SQLAlchemy compartida (p. ej. carga de feedback en el worker)."""
        return self._session

    async def load(self, account_id: str) -> PortfolioAutoPolicy:
        import sqlalchemy as sa

        from bolsa_infrastructure.database.models.tables import PortfolioAutoPolicyRow

        row = (
            await self._session.execute(
                sa.select(PortfolioAutoPolicyRow).where(
                    PortfolioAutoPolicyRow.account_id == account_id
                )
            )
        ).scalar_one_or_none()
        return (
            default_portfolio_auto_policy(account_id)
            if row is None
            else _row_to_policy(row)
        )

    async def save(self, policy: PortfolioAutoPolicy) -> bool:
        import sqlalchemy as sa
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        from bolsa_infrastructure.database.models.tables import PortfolioAutoPolicyRow

        problems = validate_portfolio_auto_policy(policy)
        if problems:
            raise ValueError("invalid portfolio auto policy: " + ", ".join(problems))
        values = {
            "account_id": policy.account_id,
            "enabled": policy.enabled,
            "reference_capital": policy.reference_capital,
            "profit_reinvest_enabled": policy.profit_reinvest_enabled,
            "profit_reinvest_threshold_pct": policy.profit_reinvest_threshold_pct,
            "profit_reinvest_hysteresis_pct": policy.profit_reinvest_hysteresis_pct,
            "profit_reinvest_max_increment_pct": policy.profit_reinvest_max_increment_pct,
            "max_risk_per_trade_pct": policy.max_risk_per_trade_pct,
            "max_position_pct": policy.max_position_pct,
            "risk_budget_pct": policy.risk_budget_pct,
            "buy_notional_min": policy.buy_notional_min,
            "buy_notional_max": policy.buy_notional_max,
            "sell_notional_min": policy.sell_notional_min,
            "sell_notional_max": policy.sell_notional_max,
            "portfolio_gross_max": policy.portfolio_gross_max,
            "cash_reserve_min": policy.cash_reserve_min,
            "buy_notional_day_max": policy.buy_notional_day_max,
            "buy_notional_week_max": policy.buy_notional_week_max,
            "max_open_positions": policy.max_open_positions,
            "target_positions": policy.target_positions,
            "max_sector_exposure_pct": policy.max_sector_exposure_pct,
            "max_single_name_pct": policy.max_single_name_pct,
            "min_names_target": policy.min_names_target,
            "max_pairwise_correlation": policy.max_pairwise_correlation,
            "correlation_lookback_days": policy.correlation_lookback_days,
            "correlation_min_observations": policy.correlation_min_observations,
            "correlation_cluster_threshold": policy.correlation_cluster_threshold,
            "max_correlation_cluster_exposure_pct": (
                policy.max_correlation_cluster_exposure_pct
            ),
            "rebalance_band_pct": policy.rebalance_band_pct,
            "min_rebalance_notional": policy.min_rebalance_notional,
            "rotation_min_edge_bps": policy.rotation_min_edge_bps,
            "max_rotations_per_day": policy.max_rotations_per_day,
            "auto_adopt_top_rank": policy.auto_adopt_top_rank,
            "auto_rotate_on_degrade": policy.auto_rotate_on_degrade,
            "require_lab_validated": policy.require_lab_validated,
            "feedback_mode": policy.feedback_mode,
            "armed_at": _to_instant(policy.armed_at),
            "updated_at": _to_instant(policy.updated_at),
            "actor": policy.actor,
            "version": 1,
        }
        result = await self._session.execute(
            pg_insert(PortfolioAutoPolicyRow)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["account_id"])
            .returning(PortfolioAutoPolicyRow.account_id)
        )
        inserted = result.scalars().first() is not None
        if not inserted:
            update_values = {
                k: v for k, v in values.items() if k not in ("account_id", "version")
            }
            update_values["version"] = PortfolioAutoPolicyRow.version + 1
            await self._session.execute(
                sa.update(PortfolioAutoPolicyRow)
                .where(PortfolioAutoPolicyRow.account_id == policy.account_id)
                .values(**update_values)
            )
        if self._autocommit:
            await self._session.commit()
        return inserted

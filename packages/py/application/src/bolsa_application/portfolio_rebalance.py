"""Rebalanceo y rotación deterministas de la cartera AUTO (ADR-057 §9).

Reglas puras:

- Peso objetivo derivado de la política/asignador (``targetWeightPct =
  min(maxSingleNamePct, 100 / targetPositions)`` salvo peso explícito).
- Banda de histéresis ``rebalanceBandPct`` (puntos porcentuales) y mínimo
  económico ``minRebalanceNotional``.
- Rotación solo si la mejora esperada bruta supera coste de ida y vuelta +
  ``rotationMinEdgeBps`` y no se ha agotado ``maxRotationsPerDay``.
- Decisiones deterministas: ``keep/add/reduce/rotate/do_nothing``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

__all__ = [
    "RebalanceAction",
    "RebalancePosition",
    "RotationCandidate",
    "RebalanceConfig",
    "RebalanceDecision",
    "effective_target_weight_pct",
    "plan_rebalance",
]

RebalanceAction = Literal["keep", "add", "reduce", "rotate", "do_nothing"]


@dataclass(frozen=True, slots=True)
class RebalanceConfig:
    target_positions: int = 6
    max_single_name_pct: float = 20.0
    rebalance_band_pct: float = 5.0
    min_rebalance_notional: float = 50.0
    rotation_min_edge_bps: float = 20.0
    max_rotations_per_day: int = 2
    allow_add: bool = True
    allow_reduce: bool = True
    allow_rotation: bool = True


@dataclass(frozen=True, slots=True)
class RebalancePosition:
    instrument_id: str
    market_value: float
    target_weight_pct: float | None = None
    expected_edge_bps: float | None = None

    @property
    def weight_override(self) -> float | None:
        return self.target_weight_pct


@dataclass(frozen=True, slots=True)
class RotationCandidate:
    from_instrument_id: str
    to_instrument_id: str
    expected_edge_bps: float | None
    round_trip_cost_bps: float | None
    to_notional: float | None = None


@dataclass(frozen=True, slots=True)
class RebalanceDecision:
    action: RebalanceAction
    instrument_id: str
    current_weight_pct: float
    target_weight_pct: float
    deviation_pct: float
    notional: float
    reason_codes: tuple[str, ...] = ()
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "instrumentId": self.instrument_id,
            "currentWeightPct": self.current_weight_pct,
            "targetWeightPct": self.target_weight_pct,
            "deviationPct": self.deviation_pct,
            "notional": self.notional,
            "reasonCodes": list(self.reason_codes),
            "detail": dict(self.detail),
        }


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def effective_target_weight_pct(config: RebalanceConfig) -> float:
    """Peso objetivo por nombre: ``min(maxSingleNamePct, 100/targetPositions)``."""
    target_positions = max(1, int(config.target_positions))
    max_single = max(0.0, float(config.max_single_name_pct))
    return min(max_single, 100.0 / target_positions)


def plan_rebalance(
    *,
    d_t: float,
    positions: Sequence[RebalancePosition],
    config: RebalanceConfig,
    rotations: Sequence[RotationCandidate] = (),
    rotations_today: int = 0,
) -> tuple[RebalanceDecision, ...]:
    """Calcula decisiones de rebalanceo/rotación ordenadas por instrumento."""
    d = _finite(d_t)
    if d is None or d <= 0.0:
        return tuple(
            RebalanceDecision(
                action="do_nothing",
                instrument_id=str(p.instrument_id),
                current_weight_pct=0.0,
                target_weight_pct=0.0,
                deviation_pct=0.0,
                notional=0.0,
                reason_codes=("d_t_unmeasured",),
            )
            for p in sorted(positions, key=lambda x: str(x.instrument_id))
        )
    default_target = effective_target_weight_pct(config)
    band = max(0.0, float(config.rebalance_band_pct))
    min_notional = max(0.0, float(config.min_rebalance_notional))
    ordered = sorted(positions, key=lambda p: str(p.instrument_id))
    current_by_id: dict[str, RebalancePosition] = {}
    decisions: dict[str, RebalanceDecision] = {}
    for pos in ordered:
        iid = str(pos.instrument_id)
        mv = _finite(pos.market_value) or 0.0
        if mv < 0:
            mv = 0.0
        current_by_id[iid] = pos
        current_weight = mv / d * 100.0
        target = (
            _finite(pos.target_weight_pct)
            if pos.target_weight_pct is not None
            else default_target
        )
        if target is None or target < 0:
            target = default_target
        target = min(target, max(0.0, float(config.max_single_name_pct)))
        deviation = current_weight - target
        target_notional = target / 100.0 * d
        delta = target_notional - mv
        if abs(deviation) + 1e-9 < band:
            decisions[iid] = RebalanceDecision(
                action="keep",
                instrument_id=iid,
                current_weight_pct=current_weight,
                target_weight_pct=target,
                deviation_pct=deviation,
                notional=0.0,
                reason_codes=("rebalance_band_not_reached",),
                detail={"bandPct": band},
            )
            continue
        if delta < 0:
            amount = min(mv, -delta)
            if not config.allow_reduce or amount + 1e-9 < min_notional:
                decisions[iid] = RebalanceDecision(
                    action="keep",
                    instrument_id=iid,
                    current_weight_pct=current_weight,
                    target_weight_pct=target,
                    deviation_pct=deviation,
                    notional=0.0,
                    reason_codes=("rebalance_below_min_notional",),
                    detail={"requiredNotional": amount, "minRebalanceNotional": min_notional},
                )
            else:
                decisions[iid] = RebalanceDecision(
                    action="reduce",
                    instrument_id=iid,
                    current_weight_pct=current_weight,
                    target_weight_pct=target,
                    deviation_pct=deviation,
                    notional=amount,
                    reason_codes=("rebalance_overweight",),
                    detail={"bandPct": band},
                )
        else:
            if not config.allow_add or delta + 1e-9 < min_notional:
                decisions[iid] = RebalanceDecision(
                    action="keep",
                    instrument_id=iid,
                    current_weight_pct=current_weight,
                    target_weight_pct=target,
                    deviation_pct=deviation,
                    notional=0.0,
                    reason_codes=(
                        ("add_not_allowed",)
                        if not config.allow_add
                        else ("rebalance_below_min_notional",)
                    ),
                    detail={"requiredNotional": delta, "minRebalanceNotional": min_notional},
                )
            else:
                decisions[iid] = RebalanceDecision(
                    action="add",
                    instrument_id=iid,
                    current_weight_pct=current_weight,
                    target_weight_pct=target,
                    deviation_pct=deviation,
                    notional=delta,
                    reason_codes=("rebalance_underweight",),
                    detail={"bandPct": band},
                )

    # Rotaciones: se evalúan en orden canónico del instrumento origen.
    rotations_today_value = max(0, int(rotations_today))
    hurdle = max(0.0, float(config.rotation_min_edge_bps))
    max_rotations = max(0, int(config.max_rotations_per_day))
    rotated_out: set[str] = set()
    for cand in sorted(rotations, key=lambda r: (str(r.from_instrument_id), str(r.to_instrument_id))):
        source_id = str(cand.from_instrument_id)
        target_id = str(cand.to_instrument_id)
        source_pos = current_by_id.get(source_id)
        source_mv = 0.0 if source_pos is None else max(0.0, _finite(source_pos.market_value) or 0.0)
        source_target = default_target
        if source_pos is not None and source_pos.target_weight_pct is not None:
            source_target = _finite(source_pos.target_weight_pct) or default_target
        source_target = min(source_target, max(0.0, float(config.max_single_name_pct)))
        source_weight = source_mv / d * 100.0
        reasons: list[str] = []
        if not config.allow_rotation:
            reasons.append("rotation_disabled")
        edge = _finite(cand.expected_edge_bps)
        cost = _finite(cand.round_trip_cost_bps)
        if edge is None or cost is None:
            reasons.append("rotation_edge_unmeasured")
            total_hurdle = None
        else:
            total_hurdle = cost + hurdle
            if edge + 1e-9 < total_hurdle:
                reasons.append("rotation_not_worth_cost")
        if rotations_today_value >= max_rotations:
            reasons.append("max_rotations_per_day_reached")
        if target_id == source_id:
            reasons.append("rotation_same_instrument")
        if source_mv <= 0.0:
            reasons.append("rotation_source_empty")
        if reasons:
            decisions[source_id] = RebalanceDecision(
                action="keep",
                instrument_id=source_id,
                current_weight_pct=source_weight,
                target_weight_pct=source_target,
                deviation_pct=source_weight - source_target,
                notional=0.0,
                reason_codes=tuple(reasons),
                detail={
                    "rotationTo": target_id,
                    "expectedEdgeBps": edge,
                    "roundTripCostBps": cost,
                    "rotationMinEdgeBps": hurdle,
                    "rotationHurdleBps": total_hurdle,
                    "rotationsToday": rotations_today_value,
                    "maxRotationsPerDay": max_rotations,
                },
            )
            continue
        if source_id in rotated_out:
            continue
        rotated_out.add(source_id)
        rotations_today_value += 1
        amount = source_mv
        to_notional = _finite(cand.to_notional)
        if to_notional is not None and to_notional > 0:
            amount = min(amount, to_notional)
        decisions[source_id] = RebalanceDecision(
            action="rotate",
            instrument_id=source_id,
            current_weight_pct=source_weight,
            target_weight_pct=source_target,
            deviation_pct=source_weight - source_target,
            notional=amount,
            reason_codes=("rotation_worth_cost",),
            detail={
                "rotationTo": target_id,
                "expectedEdgeBps": edge,
                "roundTripCostBps": cost,
                "rotationMinEdgeBps": hurdle,
                "rotationHurdleBps": total_hurdle,
                "rotationsTodayAfter": rotations_today_value,
                "maxRotationsPerDay": max_rotations,
                "buyNotional": amount,
            },
        )
        # La entrada rotada se representa de forma determinista como ``add`` en destino.
        target_current_mv = 0.0
        target_pos = current_by_id.get(target_id)
        if target_pos is not None:
            target_current_mv = max(0.0, _finite(target_pos.market_value) or 0.0)
        target_weight = target_current_mv / d * 100.0
        already = decisions.get(target_id)
        if already is None or already.action in ("do_nothing", "keep"):
            decisions[target_id] = RebalanceDecision(
                action="add",
                instrument_id=target_id,
                current_weight_pct=target_weight,
                target_weight_pct=default_target,
                deviation_pct=target_weight - default_target,
                notional=amount,
                reason_codes=("rotation_entry",),
                detail={"rotationFrom": source_id, "expectedEdgeBps": edge},
            )
    return tuple(decisions[key] for key in sorted(decisions))

"""Gate común de ventas de la cartera AUTO (ADR-057 §8).

Única puerta de política para toda salida:

- Categoría A ``mandatory_protection``: allowlist explícita de motivos de
  protección/cierre forzado, precedencia absoluta, exenta de mínimos/máximos y
  de reglas de rebalanceo, siempre reduce-only. Nunca se degrada a HOLD.
- Categoría B ``discretionary_rebalance``: cualquier motivo desconocido cae
  aquí fail-closed. Sujeta a ``sellNotionalMin``, ``sellNotionalMax``,
  ``minRebalanceNotional``, banda de rebalanceo y hurdle de rotación según los
  datos que aporte el intent.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

__all__ = [
    "MANDATORY_PROTECTION_REASONS",
    "SellCategory",
    "SellGatePolicy",
    "SellIntent",
    "SellGateDecision",
    "is_mandatory_protection_reason",
    "classify_sell_reason",
    "evaluate_sell_intent",
]

SellCategory = Literal["mandatory_protection", "discretionary_rebalance"]

#: Allowlist explícita de motivos de protección. Incluye los ``ExitReason``
#: canónicos de ``exit_plan.PROTECTIVE_EXIT_REASONS`` y alias operativos.
MANDATORY_PROTECTION_REASONS: frozenset[str] = frozenset(
    {
        # ExitReason canónicos (normalizados por ``_norm``)
        "structural_stop",
        "trail",
        "trailing",
        "trailing_stop",
        "trail_stop",
        "portfolio_risk",
        "risk_exit",
        "regime_exit",
        "kill_switch",
        "kill",
        "hard_kill",
        "thesis_invalidation",
        "thesis_exit",
        "thesis",
        # Alias de stop / protección / cierres forzados
        "stop",
        "stop_loss",
        "protection",
        "protect",
        "protection_exit",
        "forced_exit",
        "full_close",
        "lifecycle_exit",
        "mandatory_protection",
        "mandatory_exit",
        "protect_full_exit",
        "reduce_only_protection",
        "day_exit",
        "time_exit",
    }
)


def _norm(value: Any) -> str:
    return (
        str(value or "")
        .strip()
        .lower()
        .replace("-", "_")
        .replace(" ", "_")
    )


def is_mandatory_protection_reason(value: Any) -> bool:
    key = _norm(value)
    if not key:
        return False
    if key in MANDATORY_PROTECTION_REASONS:
        return True
    # Prefijos inequívocos (``stop_loss``, ``protection_exit``, …).
    prefixes = (
        "stop_",
        "structural_stop",
        "trail_",
        "trailing_",
        "protection_",
        "protect_",
        "forced_",
        "lifecycle_",
        "kill_",
        "thesis_",
    )
    return any(key.startswith(prefix) for prefix in prefixes)


def classify_sell_reason(
    reason_code: Any,
    *,
    signal_kind: Any = None,
    declared_category: str | None = None,
) -> tuple[SellCategory, bool, str]:
    """Clasificación fail-closed.

    Devuelve ``(categoría_efectiva, degradada, motivo)``. Solo una allowlist
    explícita de protección (en ``reasonCode`` o ``signalKind``) habilita la
    categoría A. Un motivo desconocido —aunque se declare protección— pasa a
    discrecional (``degradada=True``).
    """
    reason = _norm(reason_code)
    signal = _norm(signal_kind)
    if is_mandatory_protection_reason(reason) or is_mandatory_protection_reason(
        signal
    ):
        return "mandatory_protection", False, "mandatory_protection_allowlist"
    declared = _norm(declared_category)
    downgraded = declared in ("mandatory_protection", "mandatory", "protection")
    return "discretionary_rebalance", downgraded, "unknown_reason_fail_closed"


@dataclass(frozen=True, slots=True)
class SellGatePolicy:
    sell_notional_min: float = 50.0
    sell_notional_max: float | None = None
    min_rebalance_notional: float = 50.0
    rebalance_band_pct: float = 5.0
    rotation_min_edge_bps: float = 20.0
    max_rotations_per_day: int = 2


@dataclass(frozen=True, slots=True)
class SellIntent:
    reason_code: str
    signal_kind: str
    instrument_id: str
    quantity: float
    price: float
    position_quantity: float | None = None
    category: str | None = None
    is_full_exit: bool = False
    # Datos discrecionales opcionales (rebalanceo / rotación)
    weight_deviation_pct: float | None = None
    rotation_edge_bps: float | None = None
    round_trip_cost_bps: float | None = None
    rotations_today: int = 0
    # Barrera externa que impide ejecutar la protección (p. ej. sin posición)
    barrier_reason: str | None = None

    @property
    def notional(self) -> float:
        return float(self.quantity) * float(self.price)


@dataclass(frozen=True, slots=True)
class SellGateDecision:
    verdict: Literal["ALLOW", "DENY"]
    category: SellCategory
    reason_codes: tuple[str, ...]
    effective_quantity: float
    effective_notional: float
    exempt_from_limits: bool
    planned_partial: bool = False
    downgraded_to_discretionary: bool = False
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def allowed(self) -> bool:
        return self.verdict == "ALLOW"

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "category": self.category,
            "reasonCodes": list(self.reason_codes),
            "effectiveQuantity": self.effective_quantity,
            "effectiveNotional": self.effective_notional,
            "exemptFromLimits": self.exempt_from_limits,
            "plannedPartial": self.planned_partial,
            "downgradedToDiscretionary": self.downgraded_to_discretionary,
            "detail": dict(self.detail),
        }


def _finite_positive(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number <= 0.0:
        return None
    return number


def evaluate_sell_intent(
    intent: SellIntent,
    policy: SellGatePolicy | Any | None,
) -> SellGateDecision:
    """Evalúa una venta y devuelve ALLOW/DENY con motivo y cantidad efectiva."""
    category, downgraded, class_reason = classify_sell_reason(
        intent.reason_code,
        signal_kind=intent.signal_kind,
        declared_category=intent.category,
    )
    qty = _finite_positive(intent.quantity)
    price = _finite_positive(intent.price)
    if qty is None or price is None:
        return SellGateDecision(
            verdict="DENY",
            category=category,
            reason_codes=("sell_notional_unmeasured",),
            effective_quantity=0.0,
            effective_notional=0.0,
            exempt_from_limits=False,
            downgraded_to_discretionary=downgraded,
            detail={"classification": class_reason},
        )
    notional = qty * price

    if intent.position_quantity is not None:
        pos_qty = _finite_positive(intent.position_quantity)
        if pos_qty is None:
            return SellGateDecision(
                verdict="DENY",
                category=category,
                reason_codes=("sell_position_quantity_unmeasured",),
                effective_quantity=0.0,
                effective_notional=0.0,
                exempt_from_limits=False,
                downgraded_to_discretionary=downgraded,
                detail={"classification": class_reason},
            )
        if qty > pos_qty + 1e-9:
            return SellGateDecision(
                verdict="DENY",
                category=category,
                reason_codes=("sell_exceeds_position_reduce_only",),
                effective_quantity=0.0,
                effective_notional=0.0,
                exempt_from_limits=False,
                downgraded_to_discretionary=downgraded,
                detail={
                    "classification": class_reason,
                    "requestedQuantity": qty,
                    "positionQuantity": pos_qty,
                },
            )

    if category == "mandatory_protection":
        if intent.barrier_reason:
            return SellGateDecision(
                verdict="DENY",
                category=category,
                reason_codes=("mandatory_exit_blocked",),
                effective_quantity=0.0,
                effective_notional=0.0,
                exempt_from_limits=True,
                downgraded_to_discretionary=False,
                detail={
                    "classification": class_reason,
                    "barrier": str(intent.barrier_reason),
                    "reasonCode": intent.reason_code,
                    "signalKind": intent.signal_kind,
                },
            )
        return SellGateDecision(
            verdict="ALLOW",
            category=category,
            reason_codes=("mandatory_protection_allowed", "limits_exempt"),
            effective_quantity=qty,
            effective_notional=notional,
            exempt_from_limits=True,
            downgraded_to_discretionary=False,
            detail={
                "classification": class_reason,
                "reasonCode": intent.reason_code,
                "signalKind": intent.signal_kind,
                "fullExitExempt": bool(intent.is_full_exit),
            },
        )

    # Categoría B (discrecional): límites económicos y de rebalanceo.
    sell_min = max(0.0, float(getattr(policy, "sell_notional_min", 0.0) or 0.0))
    raw_sell_max = getattr(policy, "sell_notional_max", None)
    sell_max = (
        None
        if raw_sell_max is None
        else max(0.0, float(raw_sell_max))
    )
    min_rebalance = max(
        0.0,
        float(
            getattr(policy, "min_rebalance_notional", 0.0)
            or getattr(policy, "sell_notional_min", 0.0)
            or 0.0
        ),
    )
    band = max(0.0, float(getattr(policy, "rebalance_band_pct", 0.0) or 0.0))
    rotation_hurdle = max(
        0.0, float(getattr(policy, "rotation_min_edge_bps", 0.0) or 0.0)
    )
    max_rotations = int(getattr(policy, "max_rotations_per_day", 0) or 0)

    reasons: list[str] = []
    detail: dict[str, Any] = {
        "classification": class_reason,
        "reasonCode": intent.reason_code,
        "signalKind": intent.signal_kind,
        "sellNotionalMin": sell_min,
        "sellNotionalMax": sell_max,
        "minRebalanceNotional": min_rebalance,
    }
    if downgraded:
        reasons.append("unknown_reason_treated_as_discretionary")

    effective_notional = notional
    effective_qty = qty
    planned_partial = False
    if sell_min > 0.0 and notional + 1e-9 < sell_min:
        return SellGateDecision(
            verdict="DENY",
            category=category,
            reason_codes=tuple([*reasons, "sell_below_min_notional"]),
            effective_quantity=0.0,
            effective_notional=0.0,
            exempt_from_limits=False,
            downgraded_to_discretionary=downgraded,
            detail=detail,
        )
    if sell_max is not None and notional > sell_max + 1e-9:
        effective_notional = sell_max
        effective_qty = sell_max / price
        planned_partial = True
        detail["plannedPartialReduction"] = {
            "requestedNotional": notional,
            "cappedNotional": sell_max,
            "cappedQuantity": effective_qty,
        }

    # Banda de rebalanceo: solo si el motivo es ajuste de peso/rebalanceo y se
    # aporta una desviación medible. Sin medición se aplica el mínimo de rebalanceo.
    is_rotation = "rotation" in _norm(intent.reason_code) or "rotate" in _norm(
        intent.reason_code
    )
    if is_rotation:
        if intent.rotation_edge_bps is None or intent.round_trip_cost_bps is None:
            reasons.append("rotation_edge_unmeasured")
        else:
            hurdle = float(intent.round_trip_cost_bps) + rotation_hurdle
            detail["rotationHurdleBps"] = hurdle
            detail["rotationEdgeBps"] = float(intent.rotation_edge_bps)
            if float(intent.rotation_edge_bps) + 1e-9 < hurdle:
                reasons.append("rotation_not_worth_cost")
        if max_rotations <= 0 or int(intent.rotations_today) >= max_rotations:
            reasons.append("max_rotations_per_day_reached")
    if intent.weight_deviation_pct is not None and band > 0.0:
        if abs(float(intent.weight_deviation_pct)) + 1e-9 < band:
            reasons.append("rebalance_band_not_met")
    if effective_notional + 1e-9 < min_rebalance:
        reasons.append("rebalance_below_min_notional")

    if reasons:
        return SellGateDecision(
            verdict="DENY",
            category=category,
            reason_codes=tuple(reasons),
            effective_quantity=0.0,
            effective_notional=0.0,
            exempt_from_limits=False,
            planned_partial=False,
            downgraded_to_discretionary=downgraded,
            detail=detail,
        )
    return SellGateDecision(
        verdict="ALLOW",
        category=category,
        reason_codes=(
            ("discretionary_allowed", "planned_partial_reduction")
            if planned_partial
            else ("discretionary_allowed",)
        ),
        effective_quantity=effective_qty,
        effective_notional=effective_notional,
        exempt_from_limits=False,
        planned_partial=planned_partial,
        downgraded_to_discretionary=downgraded,
        detail=detail,
    )

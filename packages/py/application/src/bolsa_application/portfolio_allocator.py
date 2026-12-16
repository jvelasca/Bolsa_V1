"""Asignador v1 determinista de cartera AUTO (ADR-057 §7).

Reparte el capital de compra de forma conjunta y proporcional a los pesos
objetivo, en céntimos exactos (``Decimal``), con clave canónica independiente
del orden de entrada, normalización de prioridad global/excluyente, mínimos de
compra sin subir el tamaño, restricciones de cartera y correlación fail-closed.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_FLOOR, Decimal
from typing import Any

from bolsa_application.portfolio_correlation import (
    build_correlation_clusters,
    evaluate_entry_correlation,
    pit_pair_correlation,
)

__all__ = [
    "AllocatorCandidate",
    "AllocatorPolicyParams",
    "AllocatorSnapshot",
    "AllocatorVeto",
    "BuyOrder",
    "PortfolioPlan",
    "AllocatorTraceStep",
    "ASIGNADOR_VERSION",
    "run_allocator_v1",
]

ASIGNADOR_VERSION = "asignador_v1"
_CENT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class AllocatorPolicyParams:
    version: int = 1
    target_positions: int = 6
    max_open_positions: int = 10
    buy_notional_min: float = 100.0
    buy_notional_max: float = 5_000.0
    max_single_name_pct: float = 20.0
    max_sector_exposure_pct: float = 40.0
    max_risk_per_trade: float = 1_000.0
    max_pairwise_correlation: float = 0.80
    correlation_lookback_days: int = 60
    correlation_min_observations: int = 40
    correlation_cluster_threshold: float = 0.60
    max_correlation_cluster_exposure_pct: float = 40.0


@dataclass(frozen=True, slots=True)
class AllocatorSnapshot:
    c_ref: float
    d_t: float
    cash_available_buy: float
    gross_t: float
    gross_cap: float
    risk_remaining: float
    exposures: Mapping[str, float] = field(default_factory=dict)
    sector_exposures: Mapping[str, float] = field(default_factory=dict)
    open_positions_count: int = 0
    period_day_remaining: float | None = None
    period_week_remaining: float | None = None
    pending_sale_cash: float = 0.0
    data_version: str = ""
    risk_used: float = 0.0


@dataclass(frozen=True, slots=True)
class AllocatorCandidate:
    instrument_id: str
    strategy_key: str
    strategy_version: str
    signal_id: str
    price: float
    stop_distance_pct: float
    sector: str
    priority: float | None = None
    normalization_id: str | None = None
    normalization_version: str | None = None
    normalization_spec_hash: str | None = None
    target_weight_pct: float | None = None
    cost_estimated: bool = True
    expected_edge_bps: float | None = None

    def stable_key(self) -> tuple[str, str, str, str]:
        return (
            str(self.strategy_key),
            str(self.strategy_version),
            str(self.instrument_id),
            str(self.signal_id),
        )


@dataclass(frozen=True, slots=True)
class AllocatorVeto:
    instrument_id: str
    signal_id: str
    reason: str
    detail: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "instrumentId": self.instrument_id,
            "signalId": self.signal_id,
            "reason": self.reason,
            "detail": dict(self.detail),
        }


@dataclass(frozen=True, slots=True)
class AllocatorTraceStep:
    step: str
    instrument_id: str | None
    detail: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "instrumentId": self.instrument_id,
            "detail": dict(self.detail),
        }


@dataclass(frozen=True, slots=True)
class BuyOrder:
    instrument_id: str
    signal_id: str
    strategy_key: str
    strategy_version: str
    notional: float
    quantity: float
    price: float
    stop_distance_pct: float
    risk_amount: float
    weight_pct: float
    sector: str
    canonical_key: tuple[Any, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "instrumentId": self.instrument_id,
            "signalId": self.signal_id,
            "strategyKey": self.strategy_key,
            "strategyVersion": self.strategy_version,
            "notional": self.notional,
            "quantity": self.quantity,
            "price": self.price,
            "stopDistancePct": self.stop_distance_pct,
            "riskAmount": self.risk_amount,
            "weightPct": self.weight_pct,
            "sector": self.sector,
            "canonicalKey": list(self.canonical_key),
        }


@dataclass(frozen=True, slots=True)
class PortfolioPlan:
    buy_orders: tuple[BuyOrder, ...]
    vetoes: tuple[AllocatorVeto, ...]
    cash_after: float
    risk_after: float
    allocation_trace: tuple[AllocatorTraceStep, ...]
    order_mode: str
    policy_version: int
    input_hash: str
    target_portfolio: tuple[dict[str, Any], ...]
    order_mode_reason: str = ""

    def allocation_by_instrument(self) -> dict[str, float]:
        return {order.instrument_id: order.notional for order in self.buy_orders}

    def veto_reason_for(self, instrument_id: str) -> str | None:
        for veto in self.vetoes:
            if veto.instrument_id == instrument_id:
                return veto.reason
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "asignadorVersion": ASIGNADOR_VERSION,
            "buyOrders": [o.to_dict() for o in self.buy_orders],
            "sellOrders": [],
            "vetoes": [v.to_dict() for v in self.vetoes],
            "cashAfter": self.cash_after,
            "riskAfter": self.risk_after,
            "allocationTrace": [t.to_dict() for t in self.allocation_trace],
            "orderMode": self.order_mode,
            "orderModeReason": self.order_mode_reason,
            "policyVersion": self.policy_version,
            "inputHash": self.input_hash,
            "targetPortfolio": list(self.target_portfolio),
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


def _to_cents(amount: Decimal) -> Decimal:
    if amount <= 0:
        return Decimal("0.00")
    return (amount * 100).to_integral_value(rounding=ROUND_FLOOR) / 100


def _money(value: float) -> Decimal:
    return Decimal(str(float(value))).quantize(_CENT)


def _canonical_mode(
    candidates: Sequence[AllocatorCandidate],
) -> tuple[str, str, tuple[Any, ...] | None]:
    """Determina modo global y contrato de normalización común."""
    if not candidates:
        return "priority_not_normalized", "empty_set", None
    contracts: set[tuple[str, str, str]] = set()
    priorities_ok = True
    missing_contract = False
    for c in candidates:
        nid = str(c.normalization_id or "").strip()
        nver = str(c.normalization_version or "").strip()
        nhash = str(c.normalization_spec_hash or "").strip()
        if not (nid and nver and nhash):
            missing_contract = True
            priorities_ok = False
            continue
        contracts.add((nid, nver, nhash))
        if c.priority is None or not math.isfinite(float(c.priority)):
            priorities_ok = False
    if not missing_contract and len(contracts) == 1 and priorities_ok:
        return "normalized", "common_normalization_contract", next(iter(contracts))
    if missing_contract:
        reason = "candidate_without_normalization_contract"
    elif len(contracts) > 1:
        reason = "incompatible_normalization_contracts"
    else:
        reason = "priority_not_finite"
    return "priority_not_normalized", reason, None


def _canonical_key(
    candidate: AllocatorCandidate,
    *,
    mode: str,
) -> tuple[Any, ...]:
    stable = candidate.stable_key()
    if mode == "normalized":
        return (-float(candidate.priority or 0.0), *stable)
    return stable


def _input_hash(
    snapshot: AllocatorSnapshot,
    policy: AllocatorPolicyParams,
    candidates: Sequence[AllocatorCandidate],
    *,
    correlation_series: Mapping[str, Mapping[Any, float]] | None = None,
    enforce_correlation: bool = True,
    as_of: Any | None = None,
) -> str:
    payload = {
        "asignadorVersion": ASIGNADOR_VERSION,
        "policy": {
            "version": policy.version,
            "targetPositions": policy.target_positions,
            "maxOpenPositions": policy.max_open_positions,
            "buyNotionalMin": policy.buy_notional_min,
            "buyNotionalMax": policy.buy_notional_max,
            "maxSingleNamePct": policy.max_single_name_pct,
            "maxSectorExposurePct": policy.max_sector_exposure_pct,
            "maxRiskPerTrade": policy.max_risk_per_trade,
            "maxPairwiseCorrelation": policy.max_pairwise_correlation,
            "correlationLookbackDays": policy.correlation_lookback_days,
            "correlationMinObservations": policy.correlation_min_observations,
            "correlationClusterThreshold": policy.correlation_cluster_threshold,
            "maxCorrelationClusterExposurePct": (
                policy.max_correlation_cluster_exposure_pct
            ),
        },
        "snapshot": {
            "cRef": snapshot.c_ref,
            "dT": snapshot.d_t,
            "cashAvailableBuy": snapshot.cash_available_buy,
            "grossT": snapshot.gross_t,
            "grossCap": snapshot.gross_cap,
            "riskRemaining": snapshot.risk_remaining,
            "riskUsed": snapshot.risk_used,
            "exposures": dict(sorted(snapshot.exposures.items())),
            "sectorExposures": dict(sorted(snapshot.sector_exposures.items())),
            "openPositionsCount": snapshot.open_positions_count,
            "periodDayRemaining": snapshot.period_day_remaining,
            "periodWeekRemaining": snapshot.period_week_remaining,
            "pendingSaleCash": snapshot.pending_sale_cash,
            "dataVersion": snapshot.data_version,
        },
        "enforceCorrelation": bool(enforce_correlation),
        "asOf": str(as_of) if as_of is not None else None,
        "correlationSeries": {
            str(symbol): {
                str(day): value
                for day, value in sorted(
                    series.items(), key=lambda item: str(item[0])
                )
            }
            for symbol, series in sorted(
                (correlation_series or {}).items(), key=lambda item: str(item[0])
            )
        },
        "candidates": sorted(
            [
                {
                    "instrumentId": c.instrument_id,
                    "strategyKey": c.strategy_key,
                    "strategyVersion": c.strategy_version,
                    "signalId": c.signal_id,
                    "price": c.price,
                    "stopDistancePct": c.stop_distance_pct,
                    "sector": c.sector,
                    "priority": c.priority,
                    "normalizationId": c.normalization_id,
                    "normalizationVersion": c.normalization_version,
                    "normalizationSpecHash": c.normalization_spec_hash,
                    "targetWeightPct": c.target_weight_pct,
                    "costEstimated": c.cost_estimated,
                }
                for c in candidates
            ],
            key=lambda row: (
                str(row["strategyKey"]),
                str(row["strategyVersion"]),
                str(row["instrumentId"]),
                str(row["signalId"]),
            ),
        ),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _proportional_allocate(
    active: list[AllocatorCandidate],
    caps: dict[str, Decimal],
    weights: dict[str, Decimal],
    budget: Decimal,
) -> dict[str, Decimal]:
    """Reparte ``budget`` proporcional a pesos, con topes, céntimos y residuo canónico."""
    if not active or budget <= 0:
        return {c.instrument_id: Decimal("0.00") for c in active}
    remaining = {c.instrument_id: caps[c.instrument_id] for c in active}
    total_weight = sum((weights[c.instrument_id] for c in active), Decimal("0"))
    if total_weight <= 0:
        total_weight = Decimal(len(active))
        w = {c.instrument_id: Decimal("1") for c in active}
    else:
        w = weights
    # Presupuesto efectivo: nunca más que la suma de topes individuales.
    spend_budget = min(budget, sum(remaining.values(), Decimal("0")))
    alloc: dict[str, Decimal] = {c.instrument_id: Decimal("0.00") for c in active}
    unassigned = set(remaining)
    pending_budget = spend_budget
    # Water-filling: los que alcanzan su tope salen y el resto se reparte.
    for _ in range(len(active) + 2):
        if pending_budget <= 0 or not unassigned:
            break
        tw = sum((w[i] for i in unassigned), Decimal("0"))
        if tw <= 0:
            break
        capped_any = False
        for c in active:
            iid = c.instrument_id
            if iid not in unassigned:
                continue
            target = _to_cents(pending_budget * w[iid] / tw)
            room = remaining[iid] - alloc[iid]
            add = min(target, room)
            alloc[iid] += add
            if alloc[iid] >= remaining[iid]:
                unassigned.discard(iid)
                capped_any = True
        spent = sum((alloc.values()), Decimal("0"))
        pending_budget = max(Decimal("0.00"), spend_budget - spent)
        if not capped_any:
            break
    # Residuo determinista por orden canónico (ya ordenado en ``active``).
    residual = spend_budget - sum(alloc.values(), Decimal("0"))
    if residual >= _CENT:
        cents = int((residual * 100).to_integral_value(rounding=ROUND_FLOOR))
        idx = 0
        while cents > 0:
            progressed = False
            for c in active:
                if cents <= 0:
                    break
                iid = c.instrument_id
                if alloc[iid] + _CENT <= remaining[iid] + Decimal("1e-9"):
                    alloc[iid] += _CENT
                    cents -= 1
                    progressed = True
            if not progressed:
                break
            idx += 1
    return alloc


def run_allocator_v1(
    *,
    snapshot: AllocatorSnapshot,
    policy: AllocatorPolicyParams,
    candidates: Sequence[AllocatorCandidate],
    correlation_series: Mapping[str, Mapping[Any, float]] | None = None,
    enforce_correlation: bool = True,
    as_of: Any | None = None,
) -> PortfolioPlan:
    """Ejecuta el Asignador v1 determinista y devuelve ``PortfolioPlan``."""
    input_hash = _input_hash(
        snapshot,
        policy,
        candidates,
        correlation_series=correlation_series,
        enforce_correlation=enforce_correlation,
        as_of=as_of,
    )
    trace: list[AllocatorTraceStep] = []
    vetoes: list[AllocatorVeto] = []

    if snapshot.d_t <= 0 or snapshot.c_ref <= 0:
        for c in candidates:
            vetoes.append(
                AllocatorVeto(c.instrument_id, c.signal_id, "capital_unmeasured")
            )
        return PortfolioPlan(
            buy_orders=(),
            vetoes=tuple(vetoes),
            cash_after=float(snapshot.cash_available_buy),
            risk_after=float(snapshot.risk_remaining),
            allocation_trace=(
                AllocatorTraceStep("capital_unmeasured", None, {}),
            ),
            order_mode="priority_not_normalized",
            policy_version=policy.version,
            input_hash=input_hash,
            target_portfolio=(),
            order_mode_reason="invalid_capital",
        )

    raw_candidates = list(candidates)
    order_mode, mode_reason, contract = _canonical_mode(raw_candidates)
    trace.append(
        AllocatorTraceStep(
            "order_mode",
            None,
            {
                "orderMode": order_mode,
                "reason": mode_reason,
                "normalizationId": contract[0] if contract else None,
                "normalizationVersion": contract[1] if contract else None,
                "normalizationSpecHash": contract[2] if contract else None,
            },
        )
    )
    if order_mode != "normalized":
        trace.append(
            AllocatorTraceStep("priority_not_normalized", None, {"reason": mode_reason})
        )

    # 1) Consolidación y orden canónico.
    keyed = sorted(
        raw_candidates,
        key=lambda c: _canonical_key(c, mode=order_mode),
    )
    consolidated: list[AllocatorCandidate] = []
    seen_instruments: set[str] = set()
    canonical_keys: dict[str, tuple[Any, ...]] = {}
    for c in keyed:
        iid = str(c.instrument_id)
        if iid in seen_instruments:
            vetoes.append(
                AllocatorVeto(
                    iid,
                    c.signal_id,
                    "duplicate_instrument",
                    {"kept": "lower_canonical_key"},
                )
            )
            trace.append(
                AllocatorTraceStep(
                    "deduplicate",
                    iid,
                    {"droppedSignalId": c.signal_id, "reason": "duplicate_instrument"},
                )
            )
            continue
        seen_instruments.add(iid)
        consolidated.append(c)
        canonical_keys[iid] = _canonical_key(c, mode=order_mode)

    # 2) Elegibilidad individual previa al reparto.
    max_single_pct = float(policy.max_single_name_pct)
    max_sector_pct = float(policy.max_sector_exposure_pct)
    max_target_pct = min(max_single_pct, 100.0 / max(1, int(policy.target_positions)))
    single_cap_global = Decimal(str(max_single_pct / 100.0 * snapshot.d_t))
    sector_cap_global = Decimal(str(max_sector_pct / 100.0 * snapshot.d_t))
    cluster_cap_global = Decimal(
        str(policy.max_correlation_cluster_exposure_pct / 100.0 * snapshot.d_t)
    )
    buy_max = Decimal(str(policy.buy_notional_max))
    buy_min = Decimal(str(policy.buy_notional_min))
    risk_remaining = max(0.0, float(snapshot.risk_remaining))
    risk_cap_total = Decimal(str(risk_remaining))

    slots = max(0, int(policy.max_open_positions) - int(snapshot.open_positions_count))
    active: list[AllocatorCandidate] = []
    caps: dict[str, Decimal] = {}
    weights: dict[str, Decimal] = {}
    cluster_refs: dict[str, tuple[str, ...]] = {}
    corr_cache: dict[tuple[str, str], float | None] = {}

    def pair_corr(left: str, right: str) -> float | None:
        key = (left, right) if left <= right else (right, left)
        if key not in corr_cache:
            series = correlation_series or {}
            if key[0] not in series or key[1] not in series:
                corr_cache[key] = None
            else:
                corr_cache[key] = pit_pair_correlation(
                    series[key[0]],
                    series[key[1]],
                    as_of=as_of,
                    lookback_days=policy.correlation_lookback_days,
                    min_observations=policy.correlation_min_observations,
                )
        return corr_cache[key]

    for c in consolidated:
        iid = str(c.instrument_id)
        price = _finite_positive(c.price)
        stop_pct = _finite_positive(c.stop_distance_pct)
        sector = str(c.sector or "").strip()
        reason: str | None = None
        detail: dict[str, Any] = {}
        if not str(c.strategy_key).strip() or not str(c.strategy_version).strip():
            reason = "strategy_unidentified"
        elif not str(c.instrument_id).strip() or not str(c.signal_id).strip():
            reason = "signal_unidentified"
        elif price is None:
            reason = "invalid_price"
        elif stop_pct is None:
            reason = "stop_unmeasured"
        elif not sector:
            reason = "sector_unknown"
        elif not c.cost_estimated:
            reason = "cost_unmeasured"
        elif float(snapshot.exposures.get(iid, 0.0) or 0.0) > 0.0:
            reason = "instrument_already_open"
        if reason is not None:
            vetoes.append(AllocatorVeto(iid, c.signal_id, reason, detail))
            trace.append(
                AllocatorTraceStep("eligibility", iid, {"reason": reason, **detail})
            )
            continue

        assert price is not None and stop_pct is not None
        target_weight_pct = max_target_pct
        if c.target_weight_pct is not None:
            try:
                tw = float(c.target_weight_pct)
            except (TypeError, ValueError):
                tw = -1.0
            if not math.isfinite(tw) or tw <= 0:
                vetoes.append(
                    AllocatorVeto(iid, c.signal_id, "target_weight_invalid")
                )
                continue
            target_weight_pct = min(tw, max_target_pct)

        desired = Decimal(str(target_weight_pct / 100.0 * snapshot.d_t))
        single_room = single_cap_global - Decimal(
            str(float(snapshot.exposures.get(iid, 0.0) or 0.0))
        )
        sector_room = sector_cap_global - Decimal(
            str(float(snapshot.sector_exposures.get(sector, 0.0) or 0.0))
        )
        risk_per_trade_cap = (
            Decimal(str(float(policy.max_risk_per_trade))) / Decimal(str(stop_pct))
            if policy.max_risk_per_trade > 0
            else Decimal("0")
        )
        # Capacidad de correlación y grupo (fail-closed si se exige).
        corr_cap: Decimal | None = None
        if enforce_correlation:
            corr_result = evaluate_entry_correlation(
                candidate_symbol=iid,
                candidate_notional=0.0,
                exposures=snapshot.exposures,
                series_by_symbol=correlation_series or {},
                max_pairwise=policy.max_pairwise_correlation,
                lookback_days=policy.correlation_lookback_days,
                min_observations=policy.correlation_min_observations,
                cluster_threshold=policy.correlation_cluster_threshold,
                cluster_cap_notional=float(cluster_cap_global),
                as_of=as_of,
            )
            cluster_refs[iid] = corr_result.cluster_symbols
            if not corr_result.allowed:
                # Si el motivo es sólo tope de grupo con exposición existente, la
                # capacidad aún puede ser positiva si el grupo no está lleno; el
                # gate con notional 0 ya declara exceso si existing >= cap.
                reason = corr_result.reason_codes[0]
                vetoes.append(
                    AllocatorVeto(iid, c.signal_id, reason, corr_result.to_dict())
                )
                trace.append(
                    AllocatorTraceStep(
                        "correlation_gate", iid, corr_result.to_dict()
                    )
                )
                continue
            existing_cluster = float(corr_result.candidate_cluster_exposure)
            corr_cap = max(
                Decimal("0"), cluster_cap_global - Decimal(str(existing_cluster))
            )
            trace.append(
                AllocatorTraceStep(
                    "correlation_gate",
                    iid,
                    {
                        "allowed": True,
                        "clusterSymbols": list(corr_result.cluster_symbols),
                        "capacity": float(corr_cap),
                    },
                )
            )

        cap = min(
            desired,
            buy_max,
            max(Decimal("0"), single_room),
            max(Decimal("0"), sector_room),
            max(Decimal("0"), risk_per_trade_cap),
        )
        if corr_cap is not None:
            cap = min(cap, max(Decimal("0"), corr_cap))
        cap = _to_cents(cap)
        if cap < buy_min:
            # Si la restricción dominante es caja y hay una venta pendiente D+1 no
            # confirmada, el motivo específico es cash_pending_sale_unavailable.
            liquid_budget = max(0.0, float(snapshot.cash_available_buy))
            if (
                snapshot.pending_sale_cash > 0.0
                and cap < buy_min
                and desired > Decimal(str(liquid_budget))
                and Decimal(str(liquid_budget + snapshot.pending_sale_cash))
                >= buy_min
            ):
                reason = "cash_pending_sale_unavailable"
            else:
                reason = "buy_below_min_notional"
                if snapshot.pending_sale_cash > 0.0 and liquid_budget <= 0.0 and cap == 0:
                    reason = "cash_pending_sale_unavailable"
            vetoes.append(
                AllocatorVeto(
                    iid,
                    c.signal_id,
                    reason,
                    {
                        "capacity": float(cap),
                        "buyNotionalMin": float(buy_min),
                        "liquidCash": liquid_budget,
                        "pendingSaleCash": float(snapshot.pending_sale_cash),
                    },
                )
            )
            trace.append(
                AllocatorTraceStep(
                    "capacity",
                    iid,
                    {"reason": reason, "capacity": float(cap)},
                )
            )
            continue
        active.append(c)
        caps[iid] = cap
        weights[iid] = Decimal(str(target_weight_pct))

    # Límite de plazas nuevas: se conservan las mejor situadas (primeras en orden).
    if len(active) > slots:
        for dropped in active[slots:]:
            iid = dropped.instrument_id
            vetoes.append(
                AllocatorVeto(iid, dropped.signal_id, "max_open_positions_reached")
            )
            trace.append(
                AllocatorTraceStep(
                    "open_positions_limit",
                    iid,
                    {"reason": "max_open_positions_reached", "slots": slots},
                )
            )
        active = active[:slots]

    # Presupuesto compartido de caja/gross/cupos (sólo caja liquidada).
    shared_budget = max(0.0, float(snapshot.cash_available_buy))
    gross_room = max(0.0, float(snapshot.gross_cap) - float(snapshot.gross_t))
    shared_budget = min(shared_budget, gross_room)
    if snapshot.period_day_remaining is not None:
        shared_budget = min(shared_budget, max(0.0, float(snapshot.period_day_remaining)))
    if snapshot.period_week_remaining is not None:
        shared_budget = min(shared_budget, max(0.0, float(snapshot.period_week_remaining)))
    budget = _money(shared_budget)
    trace.append(
        AllocatorTraceStep(
            "shared_budget",
            None,
            {"budget": float(budget), "cashAvailableBuy": snapshot.cash_available_buy},
        )
    )

    # 3) Reparto iterativo con eliminaciones y recortes deterministas.
    allocations: dict[str, Decimal] = {}
    removed: set[str] = set()
    for _ in range(128):
        if not active:
            allocations = {}
            break
        current = [c for c in active if c.instrument_id not in removed]
        active = current
        if not active:
            allocations = {}
            break
        # Límite de riesgo total repartido: si el riesgo excede el remanente, se
        # reduce la peor situada (mayor clave) antes de asignar.
        allocations = _proportional_allocate(active, caps, weights, budget)
        changed = False

        # a) Mínimo de compra: eliminar y redistribuir.
        for c in list(active):
            iid = c.instrument_id
            if allocations.get(iid, Decimal("0")) < buy_min:
                elim_reason = "buy_below_min_notional"
                if (
                    snapshot.pending_sale_cash > 0.0
                    and float(snapshot.cash_available_buy) < float(buy_min)
                    and float(snapshot.cash_available_buy + snapshot.pending_sale_cash)
                    >= float(buy_min)
                ):
                    elim_reason = "cash_pending_sale_unavailable"
                vetoes.append(
                    AllocatorVeto(
                        iid,
                        c.signal_id,
                        elim_reason,
                        {
                            "allocated": float(allocations.get(iid, Decimal("0"))),
                            "buyNotionalMin": float(buy_min),
                        },
                    )
                )
                trace.append(
                    AllocatorTraceStep(
                        "below_min_removed",
                        iid,
                        {"allocated": float(allocations.get(iid, Decimal("0")))},
                    )
                )
                active = [x for x in active if x.instrument_id != iid]
                changed = True
                break
        if changed:
            continue

        # b) Restricción de sector con el reparto conjunto.
        by_sector: dict[str, list[AllocatorCandidate]] = defaultdict(list)
        for c in active:
            by_sector[str(c.sector)].append(c)
        for sector, members in sorted(by_sector.items()):
            used = Decimal(str(float(snapshot.sector_exposures.get(sector, 0.0) or 0.0)))
            total = used + sum((allocations[m.instrument_id] for m in members), Decimal("0"))
            excess = total - sector_cap_global
            if excess > 0:
                # Cae primero la peor situada (mayor clave): members está en orden.
                worst = members[-1]
                iid = worst.instrument_id
                new_alloc = max(Decimal("0.00"), allocations[iid] - excess)
                new_alloc = _to_cents(new_alloc)
                trace.append(
                    AllocatorTraceStep(
                        "sector_trim",
                        iid,
                        {
                            "sector": sector,
                            "excess": float(excess),
                            "newAllocation": float(new_alloc),
                        },
                    )
                )
                if new_alloc < buy_min:
                    vetoes.append(
                        AllocatorVeto(
                            iid,
                            worst.signal_id,
                            "sector_exposure_exceeded",
                            {"sector": sector, "excess": float(excess)},
                        )
                    )
                    active = [x for x in active if x.instrument_id != iid]
                else:
                    caps[iid] = min(caps[iid], new_alloc)
                changed = True
                break
        if changed:
            continue

        # c) Riesgo total remanente.
        risk_used_new = sum(
            (
                allocations[c.instrument_id] * Decimal(str(float(c.stop_distance_pct)))
                for c in active
            ),
            Decimal("0"),
        )
        if risk_used_new > risk_cap_total:
            excess = risk_used_new - risk_cap_total
            worst = active[-1]
            iid = worst.instrument_id
            stop_dec = Decimal(str(float(worst.stop_distance_pct)))
            reduce_notional = excess / stop_dec
            new_alloc = _to_cents(max(Decimal("0"), allocations[iid] - reduce_notional))
            trace.append(
                AllocatorTraceStep(
                    "risk_trim",
                    iid,
                    {
                        "excessRisk": float(excess),
                        "newAllocation": float(new_alloc),
                    },
                )
            )
            if new_alloc < buy_min:
                vetoes.append(
                    AllocatorVeto(
                        iid,
                        worst.signal_id,
                        "risk_budget_exceeded",
                        {"excessRisk": float(excess)},
                    )
                )
                active = [x for x in active if x.instrument_id != iid]
            else:
                caps[iid] = min(caps[iid], new_alloc)
            changed = True
            continue

        # d) Correlación entre candidatas y tope de grupo conjunto.
        if enforce_correlation and len(active) > 1:
            pair_violation: tuple[AllocatorCandidate, AllocatorCandidate] | None = None
            for idx, left in enumerate(active):
                for right in active[idx + 1 :]:
                    corr = pair_corr(left.instrument_id, right.instrument_id)
                    if corr is None:
                        # Se resuelve fail-closed en el bloque de grupos, que veta
                        # ``correlation_unmeasured`` (no se disfraza de exceso de par).
                        continue
                    if corr > float(policy.max_pairwise_correlation) + 1e-12:
                        pair_violation = (left, right)
                        break
                if pair_violation:
                    break
            if pair_violation is not None:
                left, right = pair_violation
                # Cae la peor situada (mayor clave) de las dos.
                worst = left if canonical_keys[left.instrument_id] > canonical_keys[right.instrument_id] else right
                vetoes.append(
                    AllocatorVeto(
                        worst.instrument_id,
                        worst.signal_id,
                        "correlation_pair_exceeded",
                        {"other": (right if worst is left else left).instrument_id},
                    )
                )
                active = [x for x in active if x.instrument_id != worst.instrument_id]
                trace.append(
                    AllocatorTraceStep(
                        "correlation_pair_trim", worst.instrument_id, {}
                    )
                )
                continue

            all_symbols = sorted(
                {*snapshot.exposures.keys(), *(c.instrument_id for c in active)}
            )
            clusters = build_correlation_clusters(
                all_symbols,
                pair_corr,
                cluster_threshold=policy.correlation_cluster_threshold,
            )
            # Si algún par necesario no es medible, fail-closed para candidatas afectadas.
            unmeasured_symbols: set[str] = set()
            for idx, sym_left in enumerate(all_symbols):
                for sym_right in all_symbols[idx + 1 :]:
                    if pair_corr(sym_left, sym_right) is None:
                        unmeasured_symbols.update((sym_left, sym_right))
            active_unmeasured = [
                c for c in active if c.instrument_id in unmeasured_symbols
            ]
            if active_unmeasured:
                for c in active_unmeasured:
                    vetoes.append(
                        AllocatorVeto(
                            c.instrument_id,
                            c.signal_id,
                            "correlation_unmeasured",
                        )
                    )
                    trace.append(
                        AllocatorTraceStep(
                            "correlation_unmeasured", c.instrument_id, {}
                        )
                    )
                active = [
                    c for c in active if c.instrument_id not in unmeasured_symbols
                ]
                continue
            for cluster in clusters:
                if cluster_cap_global <= 0:
                    continue
                existing = sum(
                    (
                        Decimal(str(float(snapshot.exposures.get(sym, 0.0) or 0.0)))
                        for sym in cluster
                        if sym in snapshot.exposures
                    ),
                    Decimal("0"),
                )
                new_total = existing + sum(
                    (
                        allocations[c.instrument_id]
                        for c in active
                        if c.instrument_id in cluster
                    ),
                    Decimal("0"),
                )
                excess = new_total - cluster_cap_global
                if excess > 0:
                    members = [c for c in active if c.instrument_id in cluster]
                    if not members:
                        continue
                    worst = members[-1]
                    iid = worst.instrument_id
                    new_alloc = _to_cents(
                        max(Decimal("0"), allocations[iid] - excess)
                    )
                    trace.append(
                        AllocatorTraceStep(
                            "correlation_cluster_trim",
                            iid,
                            {
                                "cluster": list(cluster),
                                "excess": float(excess),
                                "newAllocation": float(new_alloc),
                            },
                        )
                    )
                    if new_alloc < buy_min:
                        vetoes.append(
                            AllocatorVeto(
                                iid,
                                worst.signal_id,
                                "correlation_cluster_exceeded",
                                {"cluster": list(cluster)},
                            )
                        )
                        active = [x for x in active if x.instrument_id != iid]
                    else:
                        caps[iid] = min(caps[iid], new_alloc)
                    changed = True
                    break
            if changed:
                continue
        break

    # 4) Resultado y traza final.
    buy_orders: list[BuyOrder] = []
    target_portfolio: list[dict[str, Any]] = []
    for c in sorted(active, key=lambda x: canonical_keys[x.instrument_id]):
        iid = c.instrument_id
        notional = allocations.get(iid, Decimal("0.00"))
        if notional < buy_min:
            continue
        notional_f = float(notional)
        price = float(c.price)
        stop_pct = float(c.stop_distance_pct)
        risk_amount = notional_f * stop_pct
        weight_pct = (notional_f / snapshot.d_t * 100.0) if snapshot.d_t > 0 else 0.0
        order = BuyOrder(
            instrument_id=iid,
            signal_id=c.signal_id,
            strategy_key=c.strategy_key,
            strategy_version=c.strategy_version,
            notional=notional_f,
            quantity=round(notional_f / price, 8) if price > 0 else 0.0,
            price=price,
            stop_distance_pct=stop_pct,
            risk_amount=round(risk_amount, 8),
            weight_pct=round(weight_pct, 8),
            sector=c.sector,
            canonical_key=canonical_keys[iid],
        )
        buy_orders.append(order)
        target_portfolio.append(
            {
                "instrumentId": iid,
                "weightPct": order.weight_pct,
                "notional": order.notional,
                "sector": c.sector,
                "strategyKey": c.strategy_key,
                "strategyVersion": c.strategy_version,
            }
        )
        trace.append(
            AllocatorTraceStep(
                "allocated",
                iid,
                {
                    "notional": notional_f,
                    "weightPct": order.weight_pct,
                    "riskAmount": order.risk_amount,
                },
            )
        )

    committed_notional = sum((o.notional for o in buy_orders), 0.0)
    committed_risk = sum((o.risk_amount for o in buy_orders), 0.0)
    cash_after = max(0.0, float(snapshot.cash_available_buy) - committed_notional)
    risk_after = max(0.0, float(snapshot.risk_remaining) - committed_risk)
    return PortfolioPlan(
        buy_orders=tuple(buy_orders),
        vetoes=tuple(vetoes),
        cash_after=round(cash_after, 4),
        risk_after=round(risk_after, 8),
        allocation_trace=tuple(trace),
        order_mode=order_mode,
        policy_version=int(policy.version),
        input_hash=input_hash,
        target_portfolio=tuple(target_portfolio),
        order_mode_reason=mode_reason,
    )

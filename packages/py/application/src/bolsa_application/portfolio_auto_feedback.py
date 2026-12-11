"""Writer gobernado de realimentación cartera AUTO (sello C).

Convierte señales de vigilancia / DÍA-D / self-eval en acciones tipadas y
auditables. En ``feedbackMode=governed`` aplica un subset fail-closed
(re-LAB, rotar mandato, reweight, buy-freeze). En ``advisory`` solo registra.
Nunca muta LabThresholds globales ni amplía ``buyNotionalMax``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from bolsa_application.auto_adopt_mandate import (
    MandateMutator,
    TopSlotCandidate,
    auto_adopt_top_mandate,
)
from bolsa_application.portfolio_auto_policy import PortfolioAutoPolicy

FeedbackSignal = Literal[
    "vigilance_degraded",
    "dia_d_refuted",
    "dia_d_confirmed",
    "self_eval_negative",
    "cash_below_reserve",
    "gross_above_max",
]

FeedbackActionKind = Literal[
    "relab",
    "rotate_mandate",
    "reweight_down",
    "reweight_up",
    "buy_freeze",
    "noop",
]


@dataclass(frozen=True, slots=True)
class FeedbackSignalEvent:
    kind: FeedbackSignal
    instrument_id: str
    strategy_definition_id: str | None = None
    evidence_count: int = 1
    detail: str | None = None
    # Slot TOP opcional para rotación
    top_slot: TopSlotCandidate | None = None


@dataclass(frozen=True, slots=True)
class FeedbackAction:
    kind: FeedbackActionKind
    applied: bool
    reason: str
    instrument_id: str | None = None
    weight_multiplier: float | None = None
    audit_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "applied": self.applied,
            "reason": self.reason,
            "instrumentId": self.instrument_id,
            "weightMultiplier": self.weight_multiplier,
            "auditId": self.audit_id,
        }


@dataclass
class FeedbackAuditLog:
    """Registro append-only en memoria (tests / proceso); persistencia opcional."""

    entries: list[dict[str, Any]] = field(default_factory=list)

    def append(self, entry: dict[str, Any]) -> str:
        audit_id = str(entry.get("id") or f"fb_{uuid4().hex[:16]}")
        row = {**entry, "id": audit_id, "at": datetime.now(UTC).isoformat()}
        self.entries.append(row)
        return audit_id


@dataclass
class PortfolioFeedbackState:
    """Estado mutable del bucle: pesos por estrategia y buy-freeze set."""

    weights: dict[str, float] = field(default_factory=dict)
    buy_frozen: set[str] = field(default_factory=set)
    pending_relab: set[str] = field(default_factory=set)

    def weight_for(self, strategy_definition_id: str) -> float:
        return float(self.weights.get(strategy_definition_id, 1.0))


_MIN_EVIDENCE = 3
_REWEIGHT_STEP = 0.15
_WEIGHT_FLOOR = 0.25
_WEIGHT_CEILING = 1.5


def _audit(
    log: FeedbackAuditLog,
    *,
    signal: FeedbackSignalEvent,
    action: FeedbackActionKind,
    applied: bool,
    reason: str,
    extra: dict[str, Any] | None = None,
) -> str:
    return log.append(
        {
            "signal": signal.kind,
            "instrumentId": signal.instrument_id,
            "strategyDefinitionId": signal.strategy_definition_id,
            "action": action,
            "applied": applied,
            "reason": reason,
            **(extra or {}),
        }
    )


async def apply_feedback_signal(
    *,
    policy: PortfolioAutoPolicy,
    signal: FeedbackSignalEvent,
    state: PortfolioFeedbackState,
    audit: FeedbackAuditLog,
    mutator: MandateMutator | None = None,
) -> list[FeedbackAction]:
    """Aplica una señal según ``policy.feedback_mode``. Devuelve acciones emitidas."""
    mode = policy.feedback_mode
    if mode == "off":
        aid = _audit(
            audit, signal=signal, action="noop", applied=False, reason="feedback_off"
        )
        return [
            FeedbackAction("noop", False, "feedback_off", signal.instrument_id, audit_id=aid)
        ]

    governed = mode == "governed"
    actions: list[FeedbackAction] = []

    if signal.kind == "vigilance_degraded":
        aid = _audit(
            audit,
            signal=signal,
            action="relab",
            applied=governed,
            reason="vigilance_degraded",
        )
        if governed:
            state.pending_relab.add(signal.instrument_id)
        actions.append(
            FeedbackAction(
                "relab", governed, "vigilance_degraded", signal.instrument_id, audit_id=aid
            )
        )
        if governed and policy.auto_rotate_on_degrade and signal.top_slot and mutator:
            result = await auto_adopt_top_mandate(
                account_id=policy.account_id,
                slot=signal.top_slot,
                policy=policy,
                mutator=mutator,
                rotate=True,
            )
            aid2 = _audit(
                audit,
                signal=signal,
                action="rotate_mandate",
                applied=result.applied,
                reason=result.reason,
                extra={"tenureId": result.tenure_id},
            )
            actions.append(
                FeedbackAction(
                    "rotate_mandate",
                    result.applied,
                    result.reason,
                    signal.instrument_id,
                    audit_id=aid2,
                )
            )
        return actions

    if signal.kind == "dia_d_refuted":
        if signal.evidence_count < _MIN_EVIDENCE:
            aid = _audit(
                audit,
                signal=signal,
                action="noop",
                applied=False,
                reason=f"evidence_below_threshold:{signal.evidence_count}<{_MIN_EVIDENCE}",
            )
            return [
                FeedbackAction(
                    "noop",
                    False,
                    f"evidence_below_threshold:{signal.evidence_count}",
                    signal.instrument_id,
                    audit_id=aid,
                )
            ]
        sid = signal.strategy_definition_id or signal.instrument_id
        current = state.weight_for(sid)
        new_w = max(_WEIGHT_FLOOR, current - _REWEIGHT_STEP)
        aid = _audit(
            audit,
            signal=signal,
            action="reweight_down",
            applied=governed,
            reason="dia_d_refuted",
            extra={"from": current, "to": new_w},
        )
        if governed:
            state.weights[sid] = new_w
        actions.append(
            FeedbackAction(
                "reweight_down",
                governed,
                "dia_d_refuted",
                signal.instrument_id,
                weight_multiplier=new_w if governed else current,
                audit_id=aid,
            )
        )
        if governed and policy.auto_rotate_on_degrade and signal.top_slot and mutator:
            result = await auto_adopt_top_mandate(
                account_id=policy.account_id,
                slot=signal.top_slot,
                policy=policy,
                mutator=mutator,
                rotate=True,
            )
            aid2 = _audit(
                audit,
                signal=signal,
                action="rotate_mandate",
                applied=result.applied,
                reason=result.reason,
            )
            actions.append(
                FeedbackAction(
                    "rotate_mandate",
                    result.applied,
                    result.reason,
                    signal.instrument_id,
                    audit_id=aid2,
                )
            )
        return actions

    if signal.kind == "dia_d_confirmed":
        if signal.evidence_count < _MIN_EVIDENCE:
            aid = _audit(
                audit,
                signal=signal,
                action="noop",
                applied=False,
                reason=f"evidence_below_threshold:{signal.evidence_count}",
            )
            return [
                FeedbackAction(
                    "noop",
                    False,
                    f"evidence_below_threshold:{signal.evidence_count}",
                    signal.instrument_id,
                    audit_id=aid,
                )
            ]
        sid = signal.strategy_definition_id or signal.instrument_id
        current = state.weight_for(sid)
        new_w = min(_WEIGHT_CEILING, current + _REWEIGHT_STEP)
        aid = _audit(
            audit,
            signal=signal,
            action="reweight_up",
            applied=governed,
            reason="dia_d_confirmed",
            extra={"from": current, "to": new_w},
        )
        if governed:
            state.weights[sid] = new_w
        return [
            FeedbackAction(
                "reweight_up",
                governed,
                "dia_d_confirmed",
                signal.instrument_id,
                weight_multiplier=new_w if governed else current,
                audit_id=aid,
            )
        ]

    if signal.kind == "self_eval_negative":
        sid = signal.strategy_definition_id or signal.instrument_id
        aid = _audit(
            audit,
            signal=signal,
            action="buy_freeze",
            applied=governed,
            reason="self_eval_negative",
        )
        if governed:
            state.buy_frozen.add(sid)
        return [
            FeedbackAction(
                "buy_freeze", governed, "self_eval_negative", signal.instrument_id, audit_id=aid
            )
        ]

    if signal.kind in ("cash_below_reserve", "gross_above_max"):
        aid = _audit(
            audit,
            signal=signal,
            action="buy_freeze",
            applied=governed,
            reason=signal.kind,
        )
        if governed:
            state.buy_frozen.add("__portfolio__")
        return [
            FeedbackAction(
                "buy_freeze", governed, signal.kind, signal.instrument_id, audit_id=aid
            )
        ]

    aid = _audit(audit, signal=signal, action="noop", applied=False, reason="unknown_signal")
    return [FeedbackAction("noop", False, "unknown_signal", signal.instrument_id, audit_id=aid)]


def is_buy_frozen(state: PortfolioFeedbackState, strategy_definition_id: str | None) -> bool:
    if "__portfolio__" in state.buy_frozen:
        return True
    if strategy_definition_id and strategy_definition_id in state.buy_frozen:
        return True
    return False


def entry_is_buy_frozen(
    state: PortfolioFeedbackState,
    *,
    strategy_id: str | None,
    instrument_id: str | None = None,
) -> bool:
    """True si la estrategia o el instrumento (o el portfolio) están congelados."""
    if is_buy_frozen(state, strategy_id):
        return True
    if instrument_id and str(instrument_id).strip() in state.buy_frozen:
        return True
    return False


def rehydrate_feedback_state(events: list[dict[str, Any]]) -> PortfolioFeedbackState:
    """Reconstruye pesos / freeze / relab a partir de eventos auditados (orden cronológico).

    Solo aplica filas con ``applied=True``. Las claves de peso/freeze usan
    ``strategyDefinitionId`` o, en su defecto, ``instrumentId``; las señales de
    caja/gross congelan ``__portfolio__``.
    """
    state = PortfolioFeedbackState()
    ordered = sorted(
        events,
        key=lambda row: (
            str(row.get("createdAt") or ""),
            str(row.get("id") or ""),
        ),
    )
    for row in ordered:
        if not bool(row.get("applied")):
            continue
        action = str(row.get("action") or "").strip()
        signal = str(row.get("signal") or "").strip()
        instrument_id = str(row.get("instrumentId") or "").strip() or None
        strategy_id = str(row.get("strategyDefinitionId") or "").strip() or None
        sid = strategy_id or instrument_id
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}

        if action == "buy_freeze":
            if signal in ("cash_below_reserve", "gross_above_max"):
                state.buy_frozen.add("__portfolio__")
            elif sid:
                state.buy_frozen.add(sid)
            continue

        if action in ("reweight_down", "reweight_up") and sid:
            raw = payload.get("weightMultiplier")
            try:
                weight = float(raw) if raw is not None else None
            except (TypeError, ValueError):
                weight = None
            if weight is not None and weight == weight and weight > 0:
                state.weights[sid] = weight
            continue

        if action == "relab" and instrument_id:
            state.pending_relab.add(instrument_id)

    return state


async def list_feedback_events_chronological(
    session: Any, *, account_id: str, limit: int = 5_000
) -> list[dict[str, Any]]:
    """Eventos de auditoría en orden ASC (para rehidratación determinista)."""
    import sqlalchemy as sa

    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackEventRow

    rows = (
        await session.execute(
            sa.select(PortfolioAutoFeedbackEventRow)
            .where(PortfolioAutoFeedbackEventRow.account_id == account_id)
            .order_by(
                PortfolioAutoFeedbackEventRow.created_at.asc(),
                PortfolioAutoFeedbackEventRow.id.asc(),
            )
            .limit(max(1, min(int(limit), 20_000)))
        )
    ).scalars().all()
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "id": row.id,
                "accountId": row.account_id,
                "signal": row.signal,
                "action": row.action,
                "applied": bool(row.applied),
                "reason": row.reason,
                "instrumentId": row.instrument_id,
                "strategyDefinitionId": row.strategy_definition_id,
                "payload": row.payload,
                "createdAt": row.created_at.isoformat() if row.created_at else None,
            }
        )
    return out


async def load_feedback_state(
    session: Any, *, account_id: str, limit: int = 5_000
) -> PortfolioFeedbackState:
    """Carga eventos ASC y rehidrata el estado consumible por el motor."""
    events = await list_feedback_events_chronological(
        session, account_id=account_id, limit=limit
    )
    return rehydrate_feedback_state(events)


async def persist_feedback_actions(
    session: Any,
    *,
    account_id: str,
    signal: FeedbackSignalEvent,
    actions: list[FeedbackAction],
) -> None:
    """Persiste las acciones emitidas (append-only) en ``portfolio_auto_feedback_events``."""
    import sqlalchemy as sa

    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackEventRow

    for action in actions:
        await session.execute(
            sa.insert(PortfolioAutoFeedbackEventRow).values(
                id=action.audit_id or f"fb_{uuid4().hex[:16]}",
                account_id=account_id,
                signal=signal.kind,
                action=action.kind,
                applied=bool(action.applied),
                reason=action.reason,
                instrument_id=action.instrument_id or signal.instrument_id,
                strategy_definition_id=signal.strategy_definition_id,
                payload={
                    "weightMultiplier": action.weight_multiplier,
                    "detail": signal.detail,
                },
            )
        )


async def list_feedback_events(
    session: Any, *, account_id: str, limit: int = 50
) -> list[dict[str, Any]]:
    import sqlalchemy as sa

    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackEventRow

    rows = (
        await session.execute(
            sa.select(PortfolioAutoFeedbackEventRow)
            .where(PortfolioAutoFeedbackEventRow.account_id == account_id)
            .order_by(PortfolioAutoFeedbackEventRow.created_at.desc())
            .limit(max(1, min(limit, 200)))
        )
    ).scalars().all()
    out: list[dict[str, Any]] = []
    for row in rows:
        out.append(
            {
                "id": row.id,
                "accountId": row.account_id,
                "signal": row.signal,
                "action": row.action,
                "applied": bool(row.applied),
                "reason": row.reason,
                "instrumentId": row.instrument_id,
                "strategyDefinitionId": row.strategy_definition_id,
                "payload": row.payload,
                "createdAt": row.created_at.isoformat() if row.created_at else None,
            }
        )
    return out

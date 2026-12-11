"""Writer gobernado de realimentación cartera AUTO (sello C + correctivo 2.11.201).

Convierte señales de vigilancia / DÍA-D / self-eval en acciones tipadas y
auditables. En ``feedbackMode=governed`` aplica un subset fail-closed
(re-LAB, rotar mandato, reweight, buy-freeze / buy-unfreeze). En ``advisory``
solo registra. Nunca muta LabThresholds globales ni amplía ``buyNotionalMax``.

``2.11.201``: descongelado reversible, identidad anclada a
``strategy_definition_id`` (OR con ``strategy_version`` / instrumento) y
snapshot compacto ``071`` para el hot path del worker.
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
    "self_eval_recovered",
    "cash_below_reserve",
    "cash_restored",
    "gross_above_max",
    "gross_restored",
    "portfolio_limits_ok",
]

FeedbackActionKind = Literal[
    "relab",
    "rotate_mandate",
    "reweight_down",
    "reweight_up",
    "buy_freeze",
    "buy_unfreeze",
    "noop",
]

_PORTFOLIO_KEY = "__portfolio__"
_PORTFOLIO_FREEZE_SIGNALS = frozenset({"cash_below_reserve", "gross_above_max"})
_PORTFOLIO_UNFREEZE_SIGNALS = frozenset(
    {"cash_restored", "gross_restored", "portfolio_limits_ok"}
)


@dataclass(frozen=True, slots=True)
class FeedbackSignalEvent:
    kind: FeedbackSignal
    instrument_id: str
    strategy_definition_id: str | None = None
    #: Versión AUTO 2.0 (atributo del motor). Dual-write en freeze/unfreeze/peso
    #: cuando acompaña a ``strategy_definition_id``.
    strategy_version: str | None = None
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

    def weight_for(self, *candidates: str | None) -> float:
        """Primera clave presente en ``weights``; default 1.0."""
        for raw in candidates:
            key = str(raw or "").strip()
            if key and key in self.weights:
                return float(self.weights[key])
        return 1.0

    def to_snapshot(self) -> dict[str, Any]:
        return {
            "buyFrozen": sorted(self.buy_frozen),
            "weights": {str(k): float(v) for k, v in self.weights.items()},
            "pendingRelab": sorted(self.pending_relab),
        }

    @classmethod
    def from_snapshot(cls, data: dict[str, Any] | None) -> PortfolioFeedbackState:
        if not isinstance(data, dict):
            return cls()
        frozen_raw = data.get("buyFrozen") or data.get("buy_frozen") or []
        weights_raw = data.get("weights") or {}
        relab_raw = data.get("pendingRelab") or data.get("pending_relab") or []
        weights: dict[str, float] = {}
        if isinstance(weights_raw, dict):
            for key, value in weights_raw.items():
                try:
                    weights[str(key)] = float(value)
                except (TypeError, ValueError):
                    continue
        return cls(
            weights=weights,
            buy_frozen={str(x).strip() for x in frozen_raw if str(x).strip()},
            pending_relab={str(x).strip() for x in relab_raw if str(x).strip()},
        )


_MIN_EVIDENCE = 3
_REWEIGHT_STEP = 0.15
_WEIGHT_FLOOR = 0.25
_WEIGHT_CEILING = 1.5


def feedback_entity_keys(
    *,
    strategy_definition_id: str | None = None,
    strategy_version: str | None = None,
    instrument_id: str | None = None,
) -> list[str]:
    """Claves de lookup/escritura (orden: definición → versión → instrumento)."""
    keys: list[str] = []
    for raw in (strategy_definition_id, strategy_version, instrument_id):
        key = str(raw or "").strip()
        if key and key not in keys:
            keys.append(key)
    return keys


def _write_keys(signal: FeedbackSignalEvent) -> list[str]:
    """Claves a mutar: definición (o instrumento) + versión si es distinta."""
    primary = str(signal.strategy_definition_id or signal.instrument_id or "").strip()
    keys: list[str] = []
    if primary:
        keys.append(primary)
    version = str(signal.strategy_version or "").strip()
    if version and version not in keys:
        keys.append(version)
    return keys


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
            "strategyVersion": signal.strategy_version,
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
        keys = _write_keys(signal)
        sid = keys[0] if keys else signal.instrument_id
        current = state.weight_for(*keys) if keys else state.weight_for(sid)
        new_w = max(_WEIGHT_FLOOR, current - _REWEIGHT_STEP)
        aid = _audit(
            audit,
            signal=signal,
            action="reweight_down",
            applied=governed,
            reason="dia_d_refuted",
            extra={"from": current, "to": new_w, "keys": keys},
        )
        if governed:
            for key in keys:
                state.weights[key] = new_w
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
        keys = _write_keys(signal)
        sid = keys[0] if keys else signal.instrument_id
        current = state.weight_for(*keys) if keys else state.weight_for(sid)
        new_w = min(_WEIGHT_CEILING, current + _REWEIGHT_STEP)
        aid = _audit(
            audit,
            signal=signal,
            action="reweight_up",
            applied=governed,
            reason="dia_d_confirmed",
            extra={"from": current, "to": new_w, "keys": keys},
        )
        if governed:
            for key in keys:
                state.weights[key] = new_w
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
        keys = _write_keys(signal)
        aid = _audit(
            audit,
            signal=signal,
            action="buy_freeze",
            applied=governed,
            reason="self_eval_negative",
            extra={"keys": keys},
        )
        if governed:
            for key in keys:
                state.buy_frozen.add(key)
        return [
            FeedbackAction(
                "buy_freeze", governed, "self_eval_negative", signal.instrument_id, audit_id=aid
            )
        ]

    if signal.kind == "self_eval_recovered":
        keys = _write_keys(signal)
        aid = _audit(
            audit,
            signal=signal,
            action="buy_unfreeze",
            applied=governed,
            reason="self_eval_recovered",
            extra={"keys": keys},
        )
        if governed:
            for key in keys:
                state.buy_frozen.discard(key)
        return [
            FeedbackAction(
                "buy_unfreeze",
                governed,
                "self_eval_recovered",
                signal.instrument_id,
                audit_id=aid,
            )
        ]

    if signal.kind in _PORTFOLIO_FREEZE_SIGNALS:
        aid = _audit(
            audit,
            signal=signal,
            action="buy_freeze",
            applied=governed,
            reason=signal.kind,
        )
        if governed:
            state.buy_frozen.add(_PORTFOLIO_KEY)
        return [
            FeedbackAction(
                "buy_freeze", governed, signal.kind, signal.instrument_id, audit_id=aid
            )
        ]

    if signal.kind in _PORTFOLIO_UNFREEZE_SIGNALS:
        aid = _audit(
            audit,
            signal=signal,
            action="buy_unfreeze",
            applied=governed,
            reason=signal.kind,
        )
        if governed:
            state.buy_frozen.discard(_PORTFOLIO_KEY)
        return [
            FeedbackAction(
                "buy_unfreeze", governed, signal.kind, signal.instrument_id, audit_id=aid
            )
        ]

    aid = _audit(audit, signal=signal, action="noop", applied=False, reason="unknown_signal")
    return [FeedbackAction("noop", False, "unknown_signal", signal.instrument_id, audit_id=aid)]


def portfolio_limits_healthy(
    *,
    cash: float,
    cash_reserve_min: float,
    portfolio_gross: float | None,
    portfolio_gross_max: float | None,
) -> bool:
    """True si caja ≥ reserva y gross ≤ tope (tope ``None`` = sin tope)."""
    try:
        cash_ok = float(cash) >= float(cash_reserve_min)
    except (TypeError, ValueError):
        return False
    if portfolio_gross_max is None:
        return cash_ok
    if portfolio_gross is None:
        return False
    try:
        return cash_ok and float(portfolio_gross) <= float(portfolio_gross_max)
    except (TypeError, ValueError):
        return False


async def maybe_auto_unfreeze_portfolio(
    *,
    policy: PortfolioAutoPolicy,
    state: PortfolioFeedbackState,
    audit: FeedbackAuditLog,
    cash: float,
    portfolio_gross: float | None,
) -> list[FeedbackAction]:
    """Libera ``__portfolio__`` cuando caja y gross están dentro de la política."""
    if _PORTFOLIO_KEY not in state.buy_frozen:
        return []
    if not portfolio_limits_healthy(
        cash=cash,
        cash_reserve_min=float(policy.cash_reserve_min or 0.0),
        portfolio_gross=portfolio_gross,
        portfolio_gross_max=policy.portfolio_gross_max,
    ):
        return []
    return await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="portfolio_limits_ok",
            instrument_id=_PORTFOLIO_KEY,
            detail="auto_lift_portfolio_freeze",
        ),
        state=state,
        audit=audit,
    )


def is_buy_frozen(state: PortfolioFeedbackState, strategy_definition_id: str | None) -> bool:
    if _PORTFOLIO_KEY in state.buy_frozen:
        return True
    if strategy_definition_id and strategy_definition_id in state.buy_frozen:
        return True
    return False


def entry_is_buy_frozen(
    state: PortfolioFeedbackState,
    *,
    strategy_id: str | None = None,
    strategy_definition_id: str | None = None,
    strategy_version: str | None = None,
    instrument_id: str | None = None,
) -> bool:
    """True si alguna clave de identidad (definición / versión / instrumento) o portfolio."""
    if _PORTFOLIO_KEY in state.buy_frozen:
        return True
    keys = feedback_entity_keys(
        strategy_definition_id=strategy_definition_id or strategy_id,
        strategy_version=strategy_version,
        instrument_id=instrument_id,
    )
    # ``strategy_id`` legacy: si no se pasó como definición, también se prueba solo.
    if strategy_id and str(strategy_id).strip() and str(strategy_id).strip() not in keys:
        keys.append(str(strategy_id).strip())
    return any(key in state.buy_frozen for key in keys)


def rehydrate_feedback_state(events: list[dict[str, Any]]) -> PortfolioFeedbackState:
    """Reconstruye pesos / freeze / relab a partir de eventos auditados (orden cronológico).

    Solo aplica filas con ``applied=True``. Las claves de peso/freeze usan
    ``strategyDefinitionId`` (+ ``strategyVersion`` del payload si existe) o, en su
    defecto, ``instrumentId``; caja/gross congelan ``__portfolio__``; ``buy_unfreeze``
    las libera.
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
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        strategy_version = (
            str(payload.get("strategyVersion") or row.get("strategyVersion") or "").strip()
            or None
        )
        keys = feedback_entity_keys(
            strategy_definition_id=strategy_id,
            strategy_version=strategy_version,
            instrument_id=instrument_id if not strategy_id else None,
        )
        # Con definición presente, el instrumento no es clave de freeze (salvo dual version).
        if strategy_id and strategy_version and strategy_version not in keys:
            keys.append(strategy_version)

        if action == "buy_freeze":
            if signal in _PORTFOLIO_FREEZE_SIGNALS:
                state.buy_frozen.add(_PORTFOLIO_KEY)
            else:
                for key in keys:
                    state.buy_frozen.add(key)
            continue

        if action == "buy_unfreeze":
            if signal in _PORTFOLIO_UNFREEZE_SIGNALS:
                state.buy_frozen.discard(_PORTFOLIO_KEY)
            else:
                for key in keys:
                    state.buy_frozen.discard(key)
            continue

        if action in ("reweight_down", "reweight_up") and keys:
            raw = payload.get("weightMultiplier")
            try:
                weight = float(raw) if raw is not None else None
            except (TypeError, ValueError):
                weight = None
            if weight is not None and weight == weight and weight > 0:
                for key in keys:
                    state.weights[key] = weight
            continue

        if action == "relab" and instrument_id:
            state.pending_relab.add(instrument_id)

    return state


async def list_feedback_events_chronological(
    session: Any, *, account_id: str, limit: int = 5_000
) -> list[dict[str, Any]]:
    """Eventos de auditoría en orden ASC (bootstrap de snapshot / auditoría)."""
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


async def load_feedback_state_snapshot(
    session: Any, *, account_id: str
) -> PortfolioFeedbackState | None:
    """Lee el snapshot compacto ``071``; ``None`` si aún no existe fila."""
    import sqlalchemy as sa

    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackStateRow

    row = (
        await session.execute(
            sa.select(PortfolioAutoFeedbackStateRow).where(
                PortfolioAutoFeedbackStateRow.account_id == account_id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    return PortfolioFeedbackState.from_snapshot(
        row.state if isinstance(row.state, dict) else {}
    )


async def upsert_feedback_state_snapshot(
    session: Any,
    *,
    account_id: str,
    state: PortfolioFeedbackState,
    folded_through_event_id: str | None = None,
) -> None:
    """Upsert del estado plegado (una fila por cuenta)."""
    import sqlalchemy as sa
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackStateRow

    payload = state.to_snapshot()
    now = datetime.now(UTC)
    stmt = pg_insert(PortfolioAutoFeedbackStateRow).values(
        account_id=account_id,
        state=payload,
        folded_through_event_id=folded_through_event_id,
        updated_at=now,
        version=1,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[PortfolioAutoFeedbackStateRow.account_id],
        set_={
            "state": payload,
            "folded_through_event_id": folded_through_event_id,
            "updated_at": now,
            "version": PortfolioAutoFeedbackStateRow.version + 1,
        },
    )
    await session.execute(stmt)


async def load_feedback_state(
    session: Any, *, account_id: str, limit: int = 5_000
) -> PortfolioFeedbackState:
    """Carga el snapshot ``071``; si falta, fold de eventos + backfill del snapshot."""
    snap = await load_feedback_state_snapshot(session, account_id=account_id)
    if snap is not None:
        return snap
    events = await list_feedback_events_chronological(
        session, account_id=account_id, limit=limit
    )
    state = rehydrate_feedback_state(events)
    last_id = str(events[-1]["id"]) if events else None
    await upsert_feedback_state_snapshot(
        session,
        account_id=account_id,
        state=state,
        folded_through_event_id=last_id,
    )
    return state


async def persist_feedback_actions(
    session: Any,
    *,
    account_id: str,
    signal: FeedbackSignalEvent,
    actions: list[FeedbackAction],
    state: PortfolioFeedbackState | None = None,
) -> None:
    """Persiste acciones (append-only) y, si hay estado, upsert del snapshot ``071``."""
    import sqlalchemy as sa

    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackEventRow

    last_id: str | None = None
    for action in actions:
        event_id = action.audit_id or f"fb_{uuid4().hex[:16]}"
        last_id = event_id
        await session.execute(
            sa.insert(PortfolioAutoFeedbackEventRow).values(
                id=event_id,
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
                    "strategyVersion": signal.strategy_version,
                },
            )
        )
    if state is not None:
        await upsert_feedback_state_snapshot(
            session,
            account_id=account_id,
            state=state,
            folded_through_event_id=last_id,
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

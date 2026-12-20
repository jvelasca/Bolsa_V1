"""Writer gobernado de realimentación cartera AUTO (sello C + productores 2b).

Convierte señales de vigilancia / DÍA-D / self-eval en acciones tipadas y
auditables. En ``feedbackMode=governed`` aplica un subset fail-closed
(re-LAB, rotar mandato, reweight, buy-freeze / buy-unfreeze). En ``advisory``
solo registra las señales automáticas. Excepción (P1): ``manual_portfolio_*``
muta el snapshot también en ``advisory`` (``applied=True``); en ``off`` se
rechaza con ``manual_ignored_feedback_off``. Nunca muta LabThresholds globales
ni amplía ``buyNotionalMax``.

``2.11.201``: descongelado reversible, identidad anclada a
``strategy_definition_id`` (OR con ``strategy_version`` / instrumento) y
snapshot compacto ``071`` para el hot path del worker.

``2.11.202``: autolift fail-closed si gross no medido (N1), snapshot bajo
``SELECT … FOR UPDATE`` (N2), bootstrap paginado (N3), histéresis de
liberación 5% (N4).

``2.11.203``: bootstrap unlocked sin ``DO UPDATE`` (M1), hold manual sticky
(M3) que el autolift no libera.

``2.11.204``: hold manual efectivo en ``advisory``; rechazo explícito en ``off``.

``2.11.205``: productores automáticos (2b) — helper ``emit_feedback_for_account``,
predicados de transición e mapper DÍA-D → señal. ``pending_relab`` se anota
también en ``advisory`` (idempotencia del productor; ``applied`` sigue
siendo solo ``governed``).

``2.11.206``: consumidor residual de ``pending_relab`` — ``clear_pending_relab`` /
``consume_pending_relab_one`` (señal ``relab_enqueued``) y cableado en el
orquestador (un instrumento por ciclo → ``run_cycle_once``; sin adopt/rotate).

``2.11.208``: gates del drain (solo ``enabled`` + ``feedbackMode=governed``);
``max_phase=finalista``; contador durable ``pendingRelabFailures`` anti
head-of-line (peek omite ids con fallos ≥ N).

``2.11.209``: drain clear solo si ``status=finalista`` (soft-fail ⇒ bump);
ids agotados (≥ N fallos) pueden reabrirse con nueva ``vigilance_degraded``
(reset del contador en apply + rehidratación).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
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

logger = logging.getLogger(__name__)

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
    "manual_portfolio_freeze",
    "manual_portfolio_unfreeze",
    "relab_enqueued",
    "relab_lab_failed",
]

FeedbackActionKind = Literal[
    "relab",
    "rotate_mandate",
    "reweight_down",
    "reweight_up",
    "buy_freeze",
    "buy_unfreeze",
    "clear_pending_relab",
    "relab_lab_failed",
    "noop",
]

#: Veredictos DÍA-D que el closed-loop sim-walk mapea a señales (strings, no Enum).
ClosedLoopVerdict = Literal["REFUTED", "OOS_SUPPORTED"]

_PORTFOLIO_KEY = "__portfolio__"
_PORTFOLIO_FREEZE_SIGNALS = frozenset({"cash_below_reserve", "gross_above_max"})
_PORTFOLIO_UNFREEZE_SIGNALS = frozenset(
    {"cash_restored", "gross_restored", "portfolio_limits_ok"}
)
_MANUAL_PORTFOLIO_FREEZE = "manual_portfolio_freeze"
_MANUAL_PORTFOLIO_UNFREEZE = "manual_portfolio_unfreeze"
#: Margen de liberación (autolift): evita oscilar en el borde de freeze.
_RESTORE_CASH_FACTOR = 1.05
_RESTORE_GROSS_FACTOR = 0.95
_BOOTSTRAP_PAGE_SIZE = 5_000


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
    #: Contador durable de fallos LAB por instrumento (anti head-of-line).
    pending_relab_failures: dict[str, int] = field(default_factory=dict)
    #: Hold operador: el autolift y unfreeze auto no liberan ``__portfolio__``.
    manual_hold: bool = False

    def weight_for(self, *candidates: str | None) -> float:
        """Primera clave presente en ``weights``; default 1.0 (clip 0.25–1.5)."""
        for raw in candidates:
            key = str(raw or "").strip()
            if key and key in self.weights:
                clipped = clip_feedback_weight(self.weights[key])
                return clipped if clipped is not None else 1.0
        return 1.0

    def to_snapshot(self) -> dict[str, Any]:
        return {
            "buyFrozen": sorted(self.buy_frozen),
            "weights": {str(k): float(v) for k, v in self.weights.items()},
            "pendingRelab": sorted(self.pending_relab),
            "pendingRelabFailures": {
                str(k): int(v) for k, v in self.pending_relab_failures.items() if int(v) > 0
            },
            "manualHold": bool(self.manual_hold),
        }

    def assign_from(self, other: PortfolioFeedbackState) -> None:
        """Copia el contenido de ``other`` in-place (p.ej. tras persist OK)."""
        self.weights = dict(other.weights)
        self.buy_frozen = set(other.buy_frozen)
        self.pending_relab = set(other.pending_relab)
        self.pending_relab_failures = dict(other.pending_relab_failures)
        self.manual_hold = bool(other.manual_hold)

    def copy(self) -> PortfolioFeedbackState:
        return PortfolioFeedbackState(
            weights=dict(self.weights),
            buy_frozen=set(self.buy_frozen),
            pending_relab=set(self.pending_relab),
            pending_relab_failures=dict(self.pending_relab_failures),
            manual_hold=bool(self.manual_hold),
        )

    @classmethod
    def from_snapshot(cls, data: dict[str, Any] | None) -> PortfolioFeedbackState:
        if not isinstance(data, dict):
            return cls()
        frozen_raw = data.get("buyFrozen") or data.get("buy_frozen") or []
        weights_raw = data.get("weights") or {}
        relab_raw = data.get("pendingRelab") or data.get("pending_relab") or []
        failures_raw = (
            data.get("pendingRelabFailures") or data.get("pending_relab_failures") or {}
        )
        hold_raw = data.get("manualHold")
        if hold_raw is None:
            hold_raw = data.get("manual_hold")
        weights: dict[str, float] = {}
        if isinstance(weights_raw, dict):
            for key, value in weights_raw.items():
                try:
                    clipped = clip_feedback_weight(float(value))
                except (TypeError, ValueError):
                    clipped = None
                if clipped is not None:
                    weights[str(key)] = clipped
        failures: dict[str, int] = {}
        if isinstance(failures_raw, dict):
            for key, value in failures_raw.items():
                k = str(key).strip()
                if not k:
                    continue
                try:
                    n = int(value)
                except (TypeError, ValueError):
                    continue
                if n > 0:
                    failures[k] = n
        return cls(
            weights=weights,
            buy_frozen={str(x).strip() for x in frozen_raw if str(x).strip()},
            pending_relab={str(x).strip() for x in relab_raw if str(x).strip()},
            pending_relab_failures=failures,
            manual_hold=bool(hold_raw),
        )


_MIN_EVIDENCE = 3
_REWEIGHT_STEP = 0.15
_WEIGHT_FLOOR = 0.25
_WEIGHT_CEILING = 1.5
#: Tras N fallos LAB consecutivos el peek omite el id (anti head-of-line).
PENDING_RELAB_MAX_FAILURES = 3


def clip_feedback_weight(value: float) -> float | None:
    """Clip a banda 0.25–1.5; ``None`` si no es un peso finito usable."""
    try:
        w = float(value)
    except (TypeError, ValueError):
        return None
    if w != w or w in (float("inf"), float("-inf")) or w <= 0.0:
        return None
    if w < _WEIGHT_FLOOR:
        return _WEIGHT_FLOOR
    if w > _WEIGHT_CEILING:
        return _WEIGHT_CEILING
    return w


def peek_pending_relab_one(state: PortfolioFeedbackState) -> str | None:
    """Elige UN instrumento elegible de ``pending_relab`` (menor lex; omitiendo agotados)."""
    pending = sorted(str(x).strip() for x in state.pending_relab if str(x).strip())
    for key in pending:
        failures = int(state.pending_relab_failures.get(key, 0) or 0)
        if failures < PENDING_RELAB_MAX_FAILURES:
            return key
    return None


def clear_pending_relab(state: PortfolioFeedbackState, instrument_id: str) -> bool:
    """Quita ``instrument_id`` de ``pending_relab``. ``True`` si estaba presente."""
    key = str(instrument_id or "").strip()
    if not key or key not in state.pending_relab:
        return False
    state.pending_relab.discard(key)
    state.pending_relab_failures.pop(key, None)
    return True


def bump_pending_relab_failure(
    state: PortfolioFeedbackState, instrument_id: str
) -> int | None:
    """Incrementa el contador de fallos LAB. ``None`` si el id no está pendiente."""
    key = str(instrument_id or "").strip()
    if not key or key not in state.pending_relab:
        return None
    n = int(state.pending_relab_failures.get(key, 0) or 0) + 1
    state.pending_relab_failures[key] = n
    return n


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


def apply_feedback_signal_sync(
    *,
    policy: PortfolioAutoPolicy,
    signal: FeedbackSignalEvent,
    state: PortfolioFeedbackState,
    audit: FeedbackAuditLog | None = None,
) -> list[FeedbackAction]:
    """Apply in-memory sync (Sim Walk S5.1). Sin mutator / sin persist PG.

    Envuelve :func:`apply_feedback_signal` con ``mutator=None`` vía ``asyncio.run``.
    """
    import asyncio

    log = audit if audit is not None else FeedbackAuditLog()
    return asyncio.run(
        apply_feedback_signal(
            policy=policy,
            signal=signal,
            state=state,
            audit=log,
            mutator=None,
        )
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

    # P1: hold manual aplica en advisory+governed; en off se ignora con razón explícita.
    if signal.kind == _MANUAL_PORTFOLIO_FREEZE:
        if mode == "off":
            aid = _audit(
                audit,
                signal=signal,
                action="noop",
                applied=False,
                reason="manual_ignored_feedback_off",
            )
            return [
                FeedbackAction(
                    "noop",
                    False,
                    "manual_ignored_feedback_off",
                    signal.instrument_id,
                    audit_id=aid,
                )
            ]
        aid = _audit(
            audit,
            signal=signal,
            action="buy_freeze",
            applied=True,
            reason=signal.kind,
        )
        state.buy_frozen.add(_PORTFOLIO_KEY)
        state.manual_hold = True
        return [
            FeedbackAction(
                "buy_freeze", True, signal.kind, signal.instrument_id, audit_id=aid
            )
        ]

    if signal.kind == _MANUAL_PORTFOLIO_UNFREEZE:
        if mode == "off":
            aid = _audit(
                audit,
                signal=signal,
                action="noop",
                applied=False,
                reason="manual_ignored_feedback_off",
            )
            return [
                FeedbackAction(
                    "noop",
                    False,
                    "manual_ignored_feedback_off",
                    signal.instrument_id,
                    audit_id=aid,
                )
            ]
        aid = _audit(
            audit,
            signal=signal,
            action="buy_unfreeze",
            applied=True,
            reason=signal.kind,
        )
        state.manual_hold = False
        state.buy_frozen.discard(_PORTFOLIO_KEY)
        return [
            FeedbackAction(
                "buy_unfreeze", True, signal.kind, signal.instrument_id, audit_id=aid
            )
        ]

    # 2.11.206: clear durable de pending_relab (bookkeeping; todos los modos).
    if signal.kind == "relab_enqueued":
        cleared = clear_pending_relab(state, signal.instrument_id)
        reason = "relab_enqueued" if cleared else "pending_relab_miss"
        aid = _audit(
            audit,
            signal=signal,
            action="clear_pending_relab",
            applied=cleared,
            reason=reason,
        )
        return [
            FeedbackAction(
                "clear_pending_relab",
                cleared,
                reason,
                signal.instrument_id,
                audit_id=aid,
            )
        ]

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
        # Idempotencia 2b: anotar pending_relab también en advisory (sin mutar
        # pesos/freeze). ``applied`` del action sigue siendo solo governed.
        # 2.11.209: nueva degradación reinicia el contador anti HoL (ids agotados).
        state.pending_relab.add(signal.instrument_id)
        if signal.instrument_id:
            state.pending_relab_failures.pop(signal.instrument_id, None)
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
        # REFUTED exige efectos reales coherentes con el diario: congelar compras
        # del valor y encolar re-Lab (governed). En advisory/off quedan suprimidos.
        aid_freeze = _audit(
            audit,
            signal=signal,
            action="buy_freeze",
            applied=governed,
            reason="dia_d_refuted",
            extra={"keys": keys},
        )
        if governed:
            for key in keys:
                state.buy_frozen.add(key)
        actions.append(
            FeedbackAction(
                "buy_freeze",
                governed,
                "dia_d_refuted",
                signal.instrument_id,
                audit_id=aid_freeze,
            )
        )
        aid_relab = _audit(
            audit,
            signal=signal,
            action="relab",
            applied=governed,
            reason="dia_d_refuted",
        )
        if governed and signal.instrument_id:
            state.pending_relab.add(signal.instrument_id)
            state.pending_relab_failures.pop(signal.instrument_id, None)
        actions.append(
            FeedbackAction(
                "relab",
                governed,
                "dia_d_refuted",
                signal.instrument_id,
                audit_id=aid_relab,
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
        # M3: hold manual sticky — solo ``manual_portfolio_unfreeze`` libera.
        if state.manual_hold:
            aid = _audit(
                audit,
                signal=signal,
                action="noop",
                applied=False,
                reason="manual_hold",
            )
            return [
                FeedbackAction(
                    "noop", False, "manual_hold", signal.instrument_id, audit_id=aid
                )
            ]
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


def measure_portfolio_gross(positions: Any) -> float | None:
    """Suma ``|market_value|``; ``None`` si alguna posición abierta no está valorada.

    Fail-closed para autolift: no tratar MV ausente como 0 (N1).
    Cartera vacía ⇒ ``0.0``.
    """
    items = tuple(positions or ())
    if not items:
        return 0.0
    total = 0.0
    for pos in items:
        mv = getattr(pos, "market_value", None)
        if mv is None:
            return None
        try:
            total += abs(float(mv))
        except (TypeError, ValueError):
            return None
    return total


def portfolio_limits_healthy(
    *,
    cash: float,
    cash_reserve_min: float,
    portfolio_gross: float | None,
    portfolio_gross_max: float | None,
    restore_margin: bool = False,
) -> bool:
    """True si caja y gross están sanos.

    Con ``restore_margin=True`` (solo autolift) exige caja ≥ reserva×1.05 y
    gross ≤ tope×0.95 para no oscilar en el borde (N4). Sin margen usa los
    umbrales de política tal cual (freeze / gates de entrada).
    """
    try:
        cash_floor = float(cash_reserve_min)
        if restore_margin:
            cash_floor *= _RESTORE_CASH_FACTOR
        cash_ok = float(cash) >= cash_floor
    except (TypeError, ValueError):
        return False
    if portfolio_gross_max is None:
        return cash_ok
    if portfolio_gross is None:
        return False
    try:
        gross_cap = float(portfolio_gross_max)
        if restore_margin:
            gross_cap *= _RESTORE_GROSS_FACTOR
        return cash_ok and float(portfolio_gross) <= gross_cap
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
    """Libera ``__portfolio__`` cuando caja y gross están restaurados (con histéresis).

    M3: con ``manual_hold`` no autolibera (hace falta ``manual_portfolio_unfreeze``).
    """
    if _PORTFOLIO_KEY not in state.buy_frozen:
        return []
    if state.manual_hold:
        return []
    if not portfolio_limits_healthy(
        cash=cash,
        cash_reserve_min=float(policy.cash_reserve_min or 0.0),
        portfolio_gross=portfolio_gross,
        portfolio_gross_max=policy.portfolio_gross_max,
        restore_margin=True,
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
        action = str(row.get("action") or "").strip()
        signal = str(row.get("signal") or "").strip()
        instrument_id = str(row.get("instrumentId") or "").strip() or None
        # 2b: pending_relab es bookkeeping también con applied=False (advisory).
        if action == "relab" and instrument_id:
            state.pending_relab.add(instrument_id)
            # 2.11.209: un relab posterior (nueva vigilancia) reinicia fallos.
            state.pending_relab_failures.pop(instrument_id, None)
        # 2.11.206: clear durable (también con applied=False por simetría bookkeeping).
        if action == "clear_pending_relab" and instrument_id:
            state.pending_relab.discard(instrument_id)
            state.pending_relab_failures.pop(instrument_id, None)
        # 2.11.208: fallos LAB durables (bookkeeping; también con applied=False).
        if action == "relab_lab_failed" and instrument_id:
            state.pending_relab_failures[instrument_id] = (
                int(state.pending_relab_failures.get(instrument_id, 0) or 0) + 1
            )
        if not bool(row.get("applied")):
            continue
        strategy_id = str(row.get("strategyDefinitionId") or "").strip() or None
        raw_payload = row.get("payload")
        payload: dict[str, Any] = raw_payload if isinstance(raw_payload, dict) else {}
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
            if signal == _MANUAL_PORTFOLIO_FREEZE:
                state.buy_frozen.add(_PORTFOLIO_KEY)
                state.manual_hold = True
            elif signal in _PORTFOLIO_FREEZE_SIGNALS:
                state.buy_frozen.add(_PORTFOLIO_KEY)
            else:
                for key in keys:
                    state.buy_frozen.add(key)
            continue

        if action == "buy_unfreeze":
            if signal == _MANUAL_PORTFOLIO_UNFREEZE:
                state.manual_hold = False
                state.buy_frozen.discard(_PORTFOLIO_KEY)
            elif signal in _PORTFOLIO_UNFREEZE_SIGNALS:
                if not state.manual_hold:
                    state.buy_frozen.discard(_PORTFOLIO_KEY)
            else:
                for key in keys:
                    state.buy_frozen.discard(key)
            continue

        if action in ("reweight_down", "reweight_up") and keys:
            raw = payload.get("weightMultiplier")
            try:
                weight = (
                    clip_feedback_weight(float(raw)) if raw is not None else None
                )
            except (TypeError, ValueError):
                weight = None
            if weight is not None:
                for key in keys:
                    state.weights[key] = weight
            continue

    return state


def _feedback_event_row_to_dict(row: Any) -> dict[str, Any]:
    return {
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


async def list_feedback_events_chronological(
    session: Any,
    *,
    account_id: str,
    limit: int = 5_000,
    after_created_at: datetime | None = None,
    after_id: str | None = None,
) -> list[dict[str, Any]]:
    """Eventos de auditoría en orden ASC (una página; keyset opcional)."""
    import sqlalchemy as sa

    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackEventRow

    page = max(1, min(int(limit), 20_000))
    stmt = sa.select(PortfolioAutoFeedbackEventRow).where(
        PortfolioAutoFeedbackEventRow.account_id == account_id
    )
    if after_created_at is not None and after_id is not None:
        stmt = stmt.where(
            sa.tuple_(
                PortfolioAutoFeedbackEventRow.created_at,
                PortfolioAutoFeedbackEventRow.id,
            )
            > sa.tuple_(after_created_at, after_id)  # type: ignore[arg-type]

        )
    stmt = stmt.order_by(
        PortfolioAutoFeedbackEventRow.created_at.asc(),
        PortfolioAutoFeedbackEventRow.id.asc(),
    ).limit(page)
    rows = (await session.execute(stmt)).scalars().all()
    return [_feedback_event_row_to_dict(row) for row in rows]


def _parse_feedback_event_created_at(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return raw
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


async def list_all_feedback_events_chronological(
    session: Any,
    *,
    account_id: str,
    page_size: int = _BOOTSTRAP_PAGE_SIZE,
) -> list[dict[str, Any]]:
    """Pagina ASC hasta agotar eventos (bootstrap one-shot; N3)."""
    out: list[dict[str, Any]] = []
    after_created_at: datetime | None = None
    after_id: str | None = None
    size = max(1, min(int(page_size), 20_000))
    while True:
        page = await list_feedback_events_chronological(
            session,
            account_id=account_id,
            limit=size,
            after_created_at=after_created_at,
            after_id=after_id,
        )
        if not page:
            break
        out.extend(page)
        if len(page) < size:
            break
        last = page[-1]
        after_created_at = _parse_feedback_event_created_at(last.get("createdAt"))
        after_id = str(last.get("id") or "") or None
        if after_created_at is None or after_id is None:
            break
    return out


async def _fetch_feedback_state_row(
    session: Any, *, account_id: str, for_update: bool = False
) -> Any | None:
    """Fila ORM del snapshot; opcionalmente bajo ``FOR UPDATE``."""
    import sqlalchemy as sa

    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackStateRow

    stmt = sa.select(PortfolioAutoFeedbackStateRow).where(
        PortfolioAutoFeedbackStateRow.account_id == account_id
    )
    if for_update:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def load_feedback_state_snapshot(
    session: Any, *, account_id: str, for_update: bool = False
) -> PortfolioFeedbackState | None:
    """Lee el snapshot compacto ``071``; ``None`` si aún no existe fila.

    Con ``for_update=True`` bloquea la fila (``SELECT … FOR UPDATE``, N2).
    """
    row = await _fetch_feedback_state_row(
        session, account_id=account_id, for_update=for_update
    )
    if row is None:
        return None
    return PortfolioFeedbackState.from_snapshot(
        row.state if isinstance(row.state, dict) else {}
    )


async def ensure_feedback_state_row(session: Any, *, account_id: str) -> None:
    """Garantiza la fila del snapshot (INSERT … ON CONFLICT DO NOTHING).

    Sin esto, ``FOR UPDATE`` sobre cero filas no bloquea y el bootstrap concurrente
    compite (N2). No sobrescribe un snapshot ya escrito.
    """
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackStateRow

    empty = PortfolioFeedbackState().to_snapshot()
    now = datetime.now(UTC)
    stmt = (
        pg_insert(PortfolioAutoFeedbackStateRow)
        .values(
            account_id=account_id,
            state=empty,
            folded_through_event_id=None,
            updated_at=now,
            version=1,
        )
        .on_conflict_do_nothing(index_elements=[PortfolioAutoFeedbackStateRow.account_id])
    )
    await session.execute(stmt)


async def upsert_feedback_state_snapshot(
    session: Any,
    *,
    account_id: str,
    state: PortfolioFeedbackState,
    folded_through_event_id: str | None = None,
) -> None:
    """Upsert del estado plegado (una fila por cuenta)."""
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


async def _bootstrap_feedback_state_locked(
    session: Any,
    *,
    account_id: str,
    limit: int,
) -> PortfolioFeedbackState:
    """Fold + upsert asumiendo que la fila del snapshot ya está bloqueada en esta TX."""
    events = await list_all_feedback_events_chronological(
        session, account_id=account_id, page_size=limit
    )
    state = rehydrate_feedback_state(events)
    # Cursor vacío ⇒ marca de bootstrap hecho (evita re-fold eterno sin eventos).
    last_id = str(events[-1]["id"]) if events else ""
    await upsert_feedback_state_snapshot(
        session,
        account_id=account_id,
        state=state,
        folded_through_event_id=last_id,
    )
    return state


async def load_feedback_state(
    session: Any,
    *,
    account_id: str,
    limit: int = _BOOTSTRAP_PAGE_SIZE,
    for_update: bool = False,
) -> PortfolioFeedbackState:
    """Carga el snapshot ``071``; si falta, fold paginado de eventos + backfill.

    ``for_update=True``: asegura fila → ``FOR UPDATE`` → bootstrap bajo lock (N2).
    El bloqueo se mantiene hasta ``commit``/``rollback`` de la sesión del caller.
    ``limit`` se interpreta como tamaño de página del bootstrap (N3).

    ``for_update=False`` (M1): solo lee si el snapshot ya está bootstrapped
    (``folded_through_event_id`` no nulo). Si falta fila o es placeholder de
    ``ensure``, delega en la ruta locked — nunca ``ON CONFLICT DO UPDATE``.
    """
    if not for_update:
        row = await _fetch_feedback_state_row(
            session, account_id=account_id, for_update=False
        )
        if row is not None and row.folded_through_event_id is not None:
            return PortfolioFeedbackState.from_snapshot(
                row.state if isinstance(row.state, dict) else {}
            )
        # Sin snapshot usable: bootstrap bajo lock (sin DO UPDATE unlocked).
        return await load_feedback_state(
            session, account_id=account_id, limit=limit, for_update=True
        )

    await ensure_feedback_state_row(session, account_id=account_id)
    row = await _fetch_feedback_state_row(
        session, account_id=account_id, for_update=True
    )
    if row is None:
        # Defensa: ensure debería haber insertado; no mutar sin lock.
        return PortfolioFeedbackState()
    if row.folded_through_event_id is not None:
        return PortfolioFeedbackState.from_snapshot(
            row.state if isinstance(row.state, dict) else {}
        )
    return await _bootstrap_feedback_state_locked(
        session, account_id=account_id, limit=limit
    )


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


# ── Productores 2b: predicados de transición + emit/persist ─────────────────

#: Umbrales Adaptive (espejo de ``ADAPTIVE_PROFIT_FACTOR_*``) para no acoplar
#: el productor self-eval al módulo analytics en el hot path de tests unitarios.
SELF_EVAL_PF_PAUSE_DEFAULT = 1.0
SELF_EVAL_PF_REACTIVATE_DEFAULT = 1.10


def should_emit_vigilance_degraded(
    state: PortfolioFeedbackState,
    instrument_id: str,
    *,
    degraded: bool,
) -> bool:
    """True si hay degradación y el instrumento no está pendiente, o está agotado.

    Un id con fallos ≥ ``PENDING_RELAB_MAX_FAILURES`` puede re-emitirse para
    reiniciar el contador (evita el bucle muerto anti HoL).
    """
    key = str(instrument_id or "").strip()
    if not degraded or not key:
        return False
    if key not in state.pending_relab:
        return True
    failures = int(state.pending_relab_failures.get(key, 0) or 0)
    return failures >= PENDING_RELAB_MAX_FAILURES


def self_eval_row_is_negative(
    *,
    decisive: bool,
    expectancy_currency: float | None,
    profit_factor: float | None,
    pf_pause: float = SELF_EVAL_PF_PAUSE_DEFAULT,
) -> bool:
    """Predicado Adaptive de «salud mala» (pause): decisive + expectancy≤0 o PF bajo."""
    if not decisive:
        return False
    expectancy_bad = expectancy_currency is not None and expectancy_currency <= 0.0
    pf_bad = profit_factor is not None and profit_factor < pf_pause
    return bool(expectancy_bad or pf_bad)


def self_eval_row_is_recovered(
    *,
    decisive: bool,
    expectancy_currency: float | None,
    profit_factor: float | None,
    pf_reactivate: float = SELF_EVAL_PF_REACTIVATE_DEFAULT,
) -> bool:
    """Predicado Adaptive de reactivación (histéresis): decisive + expectancy>0 + PF ok."""
    if not decisive:
        return False
    expectancy_ok = expectancy_currency is not None and expectancy_currency > 0.0
    pf_ok = profit_factor is None or profit_factor >= pf_reactivate
    return bool(expectancy_ok and pf_ok)


def should_emit_self_eval_negative(
    state: PortfolioFeedbackState,
    keys: Sequence[str],
    *,
    unhealthy: bool,
) -> bool:
    """Emitir freeze solo si unhealthy y ninguna clave está ya congelada."""
    clean = [str(k).strip() for k in keys if str(k).strip()]
    if not unhealthy or not clean:
        return False
    return not any(k in state.buy_frozen for k in clean)


def should_emit_self_eval_recovered(
    state: PortfolioFeedbackState,
    keys: Sequence[str],
    *,
    recovered: bool,
) -> bool:
    """Emitir unfreeze solo si recovered y alguna clave sigue congelada."""
    clean = [str(k).strip() for k in keys if str(k).strip()]
    if not recovered or not clean:
        return False
    return any(k in state.buy_frozen for k in clean)


def should_emit_dia_d_refuted(state: PortfolioFeedbackState, keys: Sequence[str]) -> bool:
    """Emitir reweight_down solo si todas las claves siguen en baseline (≥ 1.0)."""
    clean = [str(k).strip() for k in keys if str(k).strip()]
    if not clean:
        return False
    return all(state.weight_for(k) >= 1.0 - 1e-12 for k in clean)


def should_emit_dia_d_confirmed(state: PortfolioFeedbackState, keys: Sequence[str]) -> bool:
    """Emitir reweight_up solo si todas las claves siguen en baseline (≤ 1.0)."""
    clean = [str(k).strip() for k in keys if str(k).strip()]
    if not clean:
        return False
    return all(state.weight_for(k) <= 1.0 + 1e-12 for k in clean)


def dia_d_verdict_to_signal(
    *,
    verdict: ClosedLoopVerdict | str,
    instrument_id: str,
    evidence_count: int,
    detail: str | None = None,
    strategy_definition_id: str | None = None,
    strategy_version: str | None = None,
    top_slot: TopSlotCandidate | None = None,
) -> FeedbackSignalEvent | None:
    """Mapper puro veredicto DÍA-D → señal. ``CONFIRMED`` PAPER no se emite aquí.

    ``OOS_SUPPORTED`` → ``dia_d_confirmed`` (reweight_up; el nombre del kind es
    histórico; no afirma evidencia PAPER). ``REFUTED`` → ``dia_d_refuted``.
    ``MIXED`` / ``NOT_MEASURED`` / desconocidos → ``None``.
    """
    symbol = str(instrument_id or "").strip()
    if not symbol:
        return None
    kind: FeedbackSignal | None = None
    raw = str(verdict or "").strip().upper()
    if raw == "REFUTED":
        kind = "dia_d_refuted"
    elif raw == "OOS_SUPPORTED":
        kind = "dia_d_confirmed"
    if kind is None:
        return None
    return FeedbackSignalEvent(
        kind=kind,
        instrument_id=symbol,
        strategy_definition_id=strategy_definition_id,
        strategy_version=strategy_version,
        evidence_count=max(0, int(evidence_count)),
        detail=detail,
        top_slot=top_slot,
    )


def feedback_signals_from_dia_d_artifact(
    artifact: dict[str, Any],
) -> list[FeedbackSignalEvent]:
    """Construye señales desde un artefacto ``dia-d-feedback-v*`` (values + cycles)."""
    values = artifact.get("values") if isinstance(artifact, dict) else None
    if not isinstance(values, list):
        return []
    raw_cycles = artifact.get("cycles")
    cycles: list[Any] = raw_cycles if isinstance(raw_cycles, list) else []
    version_by_symbol: dict[str, str] = {}
    for row in cycles:
        if not isinstance(row, dict):
            continue
        sym = str(row.get("symbol") or "").strip()
        ver = str(row.get("strategyVersion") or row.get("strategy_version") or "").strip()
        if sym and ver and sym not in version_by_symbol:
            version_by_symbol[sym] = ver
    out: list[FeedbackSignalEvent] = []
    for row in values:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or row.get("instrumentId") or "").strip()
        verdict = str(row.get("verdict") or "").strip()
        try:
            raw_n = row.get("measuredCycles")
            n = int(raw_n) if raw_n is not None else 0
        except (TypeError, ValueError):
            n = 0
        detail = str(row.get("verdictReason") or row.get("detail") or "").strip() or None
        quality = str(row.get("evidenceQuality") or "").strip()
        if detail and quality:
            detail = f"{detail}|{quality}"
        elif quality and not detail:
            detail = quality
        signal = dia_d_verdict_to_signal(
            verdict=verdict,
            instrument_id=symbol,
            evidence_count=n,
            detail=detail,
            strategy_version=version_by_symbol.get(symbol),
        )
        if signal is not None:
            out.append(signal)
    return out


@dataclass(frozen=True, slots=True)
class EmitFeedbackResult:
    actions: list[FeedbackAction]
    state: PortfolioFeedbackState


@dataclass(frozen=True, slots=True)
class ConsumePendingRelabResult:
    """Resultado del consumidor: instrumento tomado + estado tras el clear."""

    instrument_id: str
    state: PortfolioFeedbackState
    action: FeedbackAction


@dataclass(frozen=True, slots=True)
class RecordPendingRelabFailureResult:
    """Resultado tras registrar un fallo LAB sin sacar el id de la cola."""

    instrument_id: str
    failures: int
    state: PortfolioFeedbackState
    action: FeedbackAction


async def consume_pending_relab_one(
    session: Any,
    *,
    account_id: str,
    state: PortfolioFeedbackState | None = None,
    instrument_id: str | None = None,
    audit: FeedbackAuditLog | None = None,
    persist: bool = True,
) -> ConsumePendingRelabResult | None:
    """Toma UN id de ``pending_relab``, lo limpia y persiste auditoría.

    Determinista: si ``instrument_id`` es ``None``, elige el menor elegible
    (lex; omite agotados por fallos). Si el set está vacío o el id concreto no
    está pendiente ⇒ ``None``. No invoca LAB ni adopt/rotate — solo el clear
    durable (``relab_enqueued``). El caller debe ``commit``/``rollback`` la
    sesión. Con ``persist=False`` solo muta en memoria (tests sin BD).
    """
    locked = state
    if locked is None:
        locked = await load_feedback_state(
            session, account_id=account_id, for_update=True
        )
    target = str(instrument_id or "").strip() or peek_pending_relab_one(locked)
    if not target or target not in locked.pending_relab:
        return None

    clear_pending_relab(locked, target)
    log = audit if audit is not None else FeedbackAuditLog()
    signal = FeedbackSignalEvent(kind="relab_enqueued", instrument_id=target)
    aid = _audit(
        log,
        signal=signal,
        action="clear_pending_relab",
        applied=True,
        reason="relab_enqueued",
    )
    action = FeedbackAction(
        "clear_pending_relab",
        True,
        "relab_enqueued",
        target,
        audit_id=aid,
    )
    if persist and session is not None:
        await persist_feedback_actions(
            session,
            account_id=account_id,
            signal=signal,
            actions=[action],
            state=locked,
        )
    return ConsumePendingRelabResult(
        instrument_id=target, state=locked, action=action
    )


async def record_pending_relab_failure(
    session: Any,
    *,
    account_id: str,
    instrument_id: str,
    state: PortfolioFeedbackState | None = None,
    audit: FeedbackAuditLog | None = None,
    persist: bool = True,
    detail: str | None = None,
) -> RecordPendingRelabFailureResult | None:
    """Incrementa fallos LAB del id pendiente y persiste snapshot + auditoría.

    No saca el instrumento de ``pending_relab``. Si el id no está pendiente ⇒
    ``None``. El caller debe ``commit``/``rollback``. Con ``persist=False`` solo
    muta en memoria (tests sin BD).
    """
    locked = state
    if locked is None:
        locked = await load_feedback_state(
            session, account_id=account_id, for_update=True
        )
    target = str(instrument_id or "").strip()
    failures = bump_pending_relab_failure(locked, target)
    if failures is None:
        return None

    log = audit if audit is not None else FeedbackAuditLog()
    signal = FeedbackSignalEvent(
        kind="relab_lab_failed",
        instrument_id=target,
        detail=detail,
    )
    aid = _audit(
        log,
        signal=signal,
        action="relab_lab_failed",
        applied=True,
        reason="relab_lab_failed",
        extra={"failures": failures},
    )
    action = FeedbackAction(
        "relab_lab_failed",
        True,
        "relab_lab_failed",
        target,
        audit_id=aid,
    )
    if persist and session is not None:
        await persist_feedback_actions(
            session,
            account_id=account_id,
            signal=signal,
            actions=[action],
            state=locked,
        )
    return RecordPendingRelabFailureResult(
        instrument_id=target,
        failures=failures,
        state=locked,
        action=action,
    )


async def emit_feedback_for_account(
    session: Any,
    *,
    account_id: str,
    policy: PortfolioAutoPolicy,
    signal: FeedbackSignalEvent,
    state: PortfolioFeedbackState | None = None,
    mutator: MandateMutator | None = None,
    audit: FeedbackAuditLog | None = None,
    persist: bool = True,
) -> EmitFeedbackResult:
    """Carga estado bajo ``FOR UPDATE`` → apply → persist. Helper de productores 2b.

    Si ``state`` es ``None``, lee el snapshot con lock. El caller debe
    ``commit``/``rollback`` la sesión. Con ``persist=False`` solo muta en memoria
    (tests sin BD).
    """
    locked = state
    if locked is None:
        locked = await load_feedback_state(
            session, account_id=account_id, for_update=True
        )
    log = audit if audit is not None else FeedbackAuditLog()
    actions = await apply_feedback_signal(
        policy=policy,
        signal=signal,
        state=locked,
        audit=log,
        mutator=mutator,
    )
    if persist and session is not None:
        await persist_feedback_actions(
            session,
            account_id=account_id,
            signal=signal,
            actions=actions,
            state=locked,
        )
    return EmitFeedbackResult(actions=actions, state=locked)


@dataclass(frozen=True, slots=True)
class DiaDArtifactFeedbackSummary:
    """Resumen del productor DÍA-D → cartera (2b Track C)."""

    signals: int
    emitted: int
    skipped: int
    failed: int
    actions: tuple[FeedbackAction, ...] = ()


def _should_emit_dia_d_signal(
    state: PortfolioFeedbackState, signal: FeedbackSignalEvent
) -> bool:
    keys = feedback_entity_keys(
        strategy_definition_id=signal.strategy_definition_id,
        strategy_version=signal.strategy_version,
        instrument_id=signal.instrument_id,
    )
    if signal.kind == "dia_d_refuted":
        return should_emit_dia_d_refuted(state, keys)
    if signal.kind == "dia_d_confirmed":
        return should_emit_dia_d_confirmed(state, keys)
    return False


async def apply_dia_d_artifact_feedback(
    session: Any,
    *,
    account_id: str,
    policy: PortfolioAutoPolicy,
    artifact: dict[str, Any],
    state: PortfolioFeedbackState | None = None,
    mutator: MandateMutator | None = None,
    audit: FeedbackAuditLog | None = None,
    persist: bool = True,
) -> DiaDArtifactFeedbackSummary:
    """Emite ``dia_d_refuted`` / ``dia_d_confirmed`` desde un artefacto DÍA-D.

    Carga el snapshot ``FOR UPDATE`` una vez, aplica cada señal mapeada con
    predicados de transición y reutiliza el mismo estado bloqueado. Fail-soft
    por señal (log + continúa). El caller hace ``commit``/``rollback``.
    Con ``persist=False`` solo muta en memoria (tests sin BD).
    """
    signals = feedback_signals_from_dia_d_artifact(artifact)
    locked = state
    if locked is None:
        if persist and session is not None:
            locked = await load_feedback_state(
                session, account_id=account_id, for_update=True
            )
        else:
            locked = PortfolioFeedbackState()
    log = audit if audit is not None else FeedbackAuditLog()
    emitted = 0
    skipped = 0
    failed = 0
    all_actions: list[FeedbackAction] = []

    for signal in signals:
        if not _should_emit_dia_d_signal(locked, signal):
            skipped += 1
            continue
        try:
            result = await emit_feedback_for_account(
                session,
                account_id=account_id,
                policy=policy,
                signal=signal,
                state=locked,
                mutator=mutator,
                audit=log,
                persist=persist,
            )
            locked = result.state
            all_actions.extend(result.actions)
            emitted += 1
        except Exception:  # noqa: BLE001 — productor 2b: no tumbar el lote.
            failed += 1
            logger.exception(
                "dia_d_artifact_feedback_signal_failed account=%s signal=%s instrument=%s",
                account_id,
                signal.kind,
                signal.instrument_id,
            )

    return DiaDArtifactFeedbackSummary(
        signals=len(signals),
        emitted=emitted,
        skipped=skipped,
        failed=failed,
        actions=tuple(all_actions),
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

"""V1.46–V1.50 — PaperDeskCycle: EntryTick + PositionTick (sesión PAPER).

V1.47: OperationalContext es la fuente de mark/session/freshness/drift/riesgo.
V1.49: EntryTick = EstudioPaperDeskEntry (Estudio → TradePlan → Router).
V1.50: EntryTick transporta CandidateSnapshot (decisionId, TradePlan, reasonCode).
dry_run default true. PAPER_D_EXECUTE default off; execute real solo si env + !dry_run.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol

from bolsa_analytics.cognitive.exit_plan import ExitPlan, build_exit_plan_from_position
from bolsa_analytics.cognitive.operating_policy import (
    OperatingPolicy,
    resolve_operating_policy,
)
from bolsa_analytics.cognitive.position_state import (
    PositionState,
    position_state_from_dict,
)
from bolsa_application.execute_position_policy_auto import (
    ExecutePositionPolicyAuto,
    ExecutePositionPolicyAutoInput,
    ExecutePositionPolicyAutoResult,
)
from bolsa_application.operational_context import (
    OperationalContext,
    OperationalContextBuilder,
    PaperDeskDecisionAction,
    PaperDeskExecutedAction,
    PaperDeskNextAction,
    PortfolioSnapshot,
    PositionOperatingState,
    resolve_decision_action,
    resolve_executed_action,
    resolve_paper_desk_next_action,
    resolve_position_operating_state,
)
from bolsa_application.persist_position_from_exit import row_position_state
from bolsa_application.risk_runtime import effective_kill_switch
from bolsa_market.market_calendar import SessionState

PaperDeskEntryStatus = Literal[
    "proposed",
    "executed",
    "blocked",
    "skipped",
    "dry_run",
    "unavailable",
]

EntryReasonCode = Literal[
    "ENTRY_NO_TRIGGER",
    "ENTRY_INVALID_STOP",
    "ENTRY_RISK_LIMIT",
    "ENTRY_STALE_DATA",
    "ENTRY_MANDATE_BLOCK",
    "ENTRY_POLICY_MISSING",
    "ENTRY_MARKET_CLOSED",
    "ENTRY_DUPLICATE",
    "ENTRY_ENV_BLOCKED",
    "ENTRY_UNIVERSE_EMPTY",
    "ENTRY_UNIVERSE_UNAVAILABLE",
    "ENTRY_INFRA_UNAVAILABLE",
]

PaperDeskPositionRowStatus = Literal[
    "held",
    "denied",
    "protected",
    "reduced",
    "exited",
    "sell_skipped",
    "error",
    "no_plan",
    "skipped",
]


@dataclass(frozen=True, slots=True)
class CandidateSnapshot:
    """Decisión de entrada completa (transporte; persistir con Position = V1.51)."""

    decision_id: str
    instrument_id: str
    rank: int
    score: float
    symbol: str | None = None
    auto_source: str | None = None
    template_id: str | None = None
    analysis_as_of: str | None = None
    market_as_of: str | None = None
    execution_as_of: str | None = None
    trade_plan: dict[str, Any] | None = None
    entry: float | None = None
    structural_stop: float | None = None
    target1: float | None = None
    target2: float | None = None
    risk_amount: float | None = None
    expected_rr: float | None = None
    mandate: str = "not_evaluated"
    freshness: str = "not_evaluated"
    vetoes: tuple[str, ...] = ()
    reason_code: EntryReasonCode | None = None
    human_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "decisionId": self.decision_id,
            "instrumentId": self.instrument_id,
            "symbol": self.symbol,
            "rank": self.rank,
            "score": self.score,
            "autoSource": self.auto_source,
            "templateId": self.template_id,
            "analysisAsOf": self.analysis_as_of,
            "marketAsOf": self.market_as_of,
            "executionAsOf": self.execution_as_of,
            "tradePlan": self.trade_plan,
            "entry": self.entry,
            "structuralStop": self.structural_stop,
            "target1": self.target1,
            "target2": self.target2,
            "riskAmount": self.risk_amount,
            "expectedRr": self.expected_rr,
            "mandate": self.mandate,
            "freshness": self.freshness,
            "vetoes": list(self.vetoes),
            "reasonCode": self.reason_code,
            "humanMessage": self.human_message,
        }


@dataclass(frozen=True, slots=True)
class PaperDeskEntryTickResult:
    status: PaperDeskEntryStatus
    proposed_count: int = 0
    executed_count: int = 0
    skipped_count: int = 0
    reason: str | None = None
    reason_code: EntryReasonCode | None = None
    notes: tuple[str, ...] = ()
    candidates: tuple[CandidateSnapshot, ...] = ()
    skipped: tuple[CandidateSnapshot, ...] = ()
    template_id: str | None = None
    operating_policy: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "proposedCount": self.proposed_count,
            "executedCount": self.executed_count,
            "skippedCount": self.skipped_count,
            "reason": self.reason,
            "reasonCode": self.reason_code,
            "notes": list(self.notes),
            "candidates": [c.to_dict() for c in self.candidates],
            "skipped": [s.to_dict() for s in self.skipped],
            "templateId": self.template_id,
            "operatingPolicy": self.operating_policy,
        }


@dataclass(frozen=True, slots=True)
class PaperDeskPositionTickRow:
    instrument_id: str
    status: PaperDeskPositionRowStatus
    reason: str | None = None
    decision_verdict: str | None = None
    permission_reasons: tuple[str, ...] = ()
    next_action: PaperDeskNextAction = "MANTENER"
    decision_action: PaperDeskDecisionAction = "UNKNOWN"
    executed_action: PaperDeskExecutedAction = "NONE"
    operating_state: PositionOperatingState | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "instrumentId": self.instrument_id,
            "status": self.status,
            "reason": self.reason,
            "decisionVerdict": self.decision_verdict,
            "permissionReasons": list(self.permission_reasons),
            "nextAction": self.next_action,
            "decisionAction": self.decision_action,
            "executedAction": self.executed_action,
            "operatingState": self.operating_state,
        }


@dataclass(frozen=True, slots=True)
class PaperDeskCycleResult:
    account_id: str
    as_of: str | None
    dry_run: bool
    paper_d_execute: bool
    entry: PaperDeskEntryTickResult
    positions: tuple[PaperDeskPositionTickRow, ...]
    notes: tuple[str, ...] = ()
    blocked: bool = False
    block_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "accountId": self.account_id,
            "asOf": self.as_of,
            "dryRun": self.dry_run,
            "paperDExecute": self.paper_d_execute,
            "blocked": self.blocked,
            "blockReason": self.block_reason,
            "entry": self.entry.to_dict(),
            "positions": [p.to_dict() for p in self.positions],
            "counts": {
                "held": sum(1 for p in self.positions if p.status == "held"),
                "denied": sum(1 for p in self.positions if p.status == "denied"),
                "protected": sum(1 for p in self.positions if p.status == "protected"),
                "reduced": sum(1 for p in self.positions if p.status == "reduced"),
                "exited": sum(1 for p in self.positions if p.status == "exited"),
                "sellSkipped": sum(
                    1 for p in self.positions if p.status == "sell_skipped"
                ),
                "error": sum(1 for p in self.positions if p.status == "error"),
                "noPlan": sum(1 for p in self.positions if p.status == "no_plan"),
            },
            "notes": list(self.notes),
        }


class PaperDeskEntryPort(Protocol):
    """Puerto EntryTick — Estudio AUTO / Paper-D propose (dry-run por defecto)."""

    async def run_entry_tick(
        self,
        *,
        account_id: str,
        as_of: str | None,
        dry_run: bool,
        paper_d_execute: bool,
        execution_policy_id: str | None,
        template_id: str | None,
    ) -> PaperDeskEntryTickResult: ...


class PaperDeskOpenPositionsPort(Protocol):
    async def list_open(self, account_id: str) -> list[Any]: ...


@dataclass(frozen=True, slots=True)
class PaperDeskCycleInput:
    account_id: str
    as_of: str | None = None
    dry_run: bool = True
    execution_policy_id: str | None = None
    template_id: str | None = "moderate"
    context: OperationalContext | None = None
    # Si True y dry_run=False sin env → result blocked (HTTP 403 en capa ruta).
    require_env_for_execute: bool = True


class HonestStubPaperDeskEntry:
    """EntryTick honesto cuando no hay Estudio/Paper-D cableado en el ciclo."""

    async def run_entry_tick(
        self,
        *,
        account_id: str,
        as_of: str | None,
        dry_run: bool,
        paper_d_execute: bool,
        execution_policy_id: str | None,
        template_id: str | None,
    ) -> PaperDeskEntryTickResult:
        _ = account_id, as_of, execution_policy_id, template_id
        if not dry_run and not paper_d_execute:
            return PaperDeskEntryTickResult(
                status="blocked",
                reason="paper_auto_env_blocked",
                reason_code="ENTRY_ENV_BLOCKED",
                notes=("EntryTick blocked: PAPER_D_EXECUTE off.",),
            )
        if dry_run:
            return PaperDeskEntryTickResult(
                status="dry_run",
                notes=(
                    "EntryTick dry_run: propose Estudio/Paper-D no muta ledger.",
                    "Stub: 0 propuestas (wire ProposeEstudioAuto / Paper-D para counts).",
                ),
            )
        return PaperDeskEntryTickResult(
            status="skipped",
            notes=("EntryTick execute path stub — wire Estudio/Paper-D.",),
        )


def _instrument_id_from_row(row: Any) -> str | None:
    if isinstance(row, dict):
        raw = row.get("instrument_id") or row.get("instrumentId")
    else:
        raw = getattr(row, "instrument_id", None)
    if raw is None:
        return None
    s = str(raw).strip()
    return s or None


def _position_from_row(row: Any) -> PositionState | None:
    blob = row_position_state(row) if not isinstance(row, PositionState) else None
    if isinstance(row, PositionState):
        return row
    if blob is None and isinstance(row, dict):
        blob = row.get("position_state") or row.get("positionState")
        if isinstance(blob, dict):
            return position_state_from_dict(blob)
        return None
    if isinstance(blob, dict):
        return position_state_from_dict(blob)
    return None


def _row_with_next(
    instrument_id: str,
    status: PaperDeskPositionRowStatus,
    *,
    reason: str | None = None,
    decision_verdict: str | None = None,
    permission_reasons: tuple[str, ...] = (),
    session: SessionState = "OPEN",
    position: PositionState | None = None,
    recon_status: str = "clean",
    has_unresolved_exit: bool = False,
) -> PaperDeskPositionTickRow:
    executed = resolve_executed_action(status=status, reason=reason)
    next_action = resolve_paper_desk_next_action(
        status=status,
        decision_verdict=decision_verdict,
        permission_reasons=permission_reasons,
        reason=reason,
        session=session,
        executed_action=executed,
    )
    has_trail = False
    has_protect = False
    if position is not None:
        for rev in position.revisions:
            if rev.origin == "trail":
                has_trail = True
            if rev.origin == "protect":
                has_protect = True
    operating = None
    if position is not None:
        operating = resolve_position_operating_state(
            position_status=position.status,
            remaining_quantity=float(position.remaining_quantity),
            quantity=float(position.quantity),
            has_trail_revision=has_trail,
            has_protect_revision=has_protect,
            recon_status=recon_status,  # type: ignore[arg-type]
            has_unresolved_exit=has_unresolved_exit,
            current_stop=position.current_stop,
            initial_stop=position.initial_stop,
        )
    return PaperDeskPositionTickRow(
        instrument_id=instrument_id,
        status=status,
        reason=reason,
        decision_verdict=decision_verdict,
        permission_reasons=permission_reasons,
        next_action=next_action,
        decision_action=resolve_decision_action(decision_verdict),
        executed_action=executed,
        operating_state=operating,
    )


def _row_from_auto_result(
    instrument_id: str,
    result: ExecutePositionPolicyAutoResult,
    *,
    session: SessionState,
    position: PositionState | None = None,
    recon_status: str = "clean",
    has_unresolved_exit: bool = False,
) -> PaperDeskPositionTickRow:
    verdict = result.decision.verdict if result.decision else None
    perm_reasons: tuple[str, ...] = ()
    if result.permission is not None:
        perm_reasons = tuple(result.permission.reasons)
    status: PaperDeskPositionRowStatus
    if result.status in (
        "held",
        "denied",
        "protected",
        "reduced",
        "exited",
        "sell_skipped",
        "error",
    ):
        status = result.status
    else:
        status = "error"
    pos = position
    if result.position_row is not None:
        blob = row_position_state(result.position_row)
        if isinstance(blob, dict):
            hydrated = position_state_from_dict(blob)
            if hydrated is not None:
                pos = hydrated
    return _row_with_next(
        instrument_id,
        status,
        reason=result.reason,
        decision_verdict=verdict,
        permission_reasons=perm_reasons,
        session=session,
        position=pos,
        recon_status=recon_status,
        has_unresolved_exit=has_unresolved_exit,
    )


def _dry_run_position_row(
    instrument_id: str,
    position: PositionState,
    exit_plan: ExitPlan,
    policy: OperatingPolicy,
    *,
    paper_d_execute: bool,
    data_stale: bool,
    market_closed: bool,
    portfolio_drift: bool,
    immediate_risk: bool,
    session: SessionState,
    kill_switch: bool = False,
) -> PaperDeskPositionTickRow:
    from bolsa_analytics.cognitive.position_policy_decision import decide_position_policy
    from bolsa_application.evaluate_exit_plan import auto_exit_permission

    session_flag: Literal["open", "closed"] = (
        "closed" if (market_closed or session != "OPEN") else "open"
    )
    decision = decide_position_policy(
        position,
        exit_plan,
        policy,
        session=session_flag,
        stale=data_stale,
        stop_touched=immediate_risk,
    )
    if decision.verdict == "HOLD":
        return _row_with_next(
            instrument_id,
            "held",
            reason=decision.defer_reason,
            decision_verdict=decision.verdict,
            session=session,
        )
    perm = auto_exit_permission(
        exit_plan,
        paper_d_execute=paper_d_execute,
        data_stale=data_stale,
        market_closed=market_closed,
        portfolio_drift=portfolio_drift,
        immediate_risk=immediate_risk,
        position_closed=position.status == "CLOSED",
        kill_switch=kill_switch,
    )
    if not perm.allowed:
        return _row_with_next(
            instrument_id,
            "denied",
            reason=",".join(perm.reasons) or "denied",
            decision_verdict=decision.verdict,
            permission_reasons=tuple(perm.reasons),
            session=session,
        )
    mapped: PaperDeskPositionRowStatus
    if decision.verdict in ("PROTECT", "TRAIL"):
        mapped = "protected"
    elif decision.verdict == "REDUCE":
        mapped = "reduced"
    elif decision.verdict == "EXIT":
        mapped = "exited"
    else:
        mapped = "held"
    return _row_with_next(
        instrument_id,
        mapped,
        reason="dry_run",
        decision_verdict=decision.verdict,
        permission_reasons=tuple(perm.reasons),
        session=session,
    )


class PaperDeskCycle:
    """Orquestador de un ciclo de sesión PAPER (Entry + Position)."""

    def __init__(
        self,
        *,
        entry: PaperDeskEntryPort,
        open_positions: PaperDeskOpenPositionsPort,
        execute_auto: ExecutePositionPolicyAuto | None = None,
        context_builder: OperationalContextBuilder | None = None,
        recover_orphans: Any | None = None,
        accounts: Any | None = None,
    ) -> None:
        self._entry = entry
        self._open = open_positions
        self._execute_auto = execute_auto
        self._builder = context_builder
        self._recover_orphans = recover_orphans
        self._accounts = accounts

    async def execute(self, inp: PaperDeskCycleInput) -> PaperDeskCycleResult:
        account_id = (inp.account_id or "").strip()
        from bolsa_application.paper_auto_http_gate import (
            load_account_operating_context,
            read_kill_switch_for_gate,
        )
        from bolsa_application.virtual_auto_execute import (
            evaluate_layer_g,
            evaluate_virtual_auto_execute,
        )

        acct, settings = await load_account_operating_context(
            self._accounts, account_id or None
        )
        kill_on, kill_verified = await read_kill_switch_for_gate()
        layer_g = evaluate_layer_g(
            kill_switch_on=kill_on,
            kill_switch_verified=kill_verified,
        )
        entry_decision = evaluate_virtual_auto_execute(
            acct,
            settings,
            kill_switch_on=kill_on,
            kill_switch_verified=kill_verified,
        )
        env_ok = entry_decision.allowed
        notes: list[str] = []
        if inp.dry_run:
            notes.append("dryRun=true — no ledger mutate.")
        if not layer_g.allowed:
            notes.append(
                "PAPER_D_EXECUTE off."
                if layer_g.legacy or layer_g.reason == "legacy_env_off"
                else "AUTO virtual off."
            )
        elif not env_ok:
            notes.append("AUTO virtual off.")

        if (
            not inp.dry_run
            and inp.require_env_for_execute
            and not layer_g.allowed
        ):
            entry = PaperDeskEntryTickResult(
                status="blocked",
                reason="paper_auto_env_blocked",
                notes=("paper_auto_env_blocked",),
            )
            return PaperDeskCycleResult(
                account_id=account_id,
                as_of=inp.as_of,
                dry_run=False,
                paper_d_execute=False,
                entry=entry,
                positions=(),
                notes=tuple(notes + ["paper_auto_env_blocked"]),
                blocked=True,
                block_reason="paper_auto_env_blocked",
            )

        recovered = 0
        if self._recover_orphans is not None:
            try:
                recovered = int(await self._recover_orphans.recover(account_id) or 0)
            except Exception:  # noqa: BLE001 — fail-closed: no inventar Position
                recovered = 0
                notes.append("orphan_recovery_failed")
            if recovered:
                notes.append(f"orphan_opening_recovered={recovered}")

        open_rows = await self._open.list_open(account_id)
        iids = [i for i in (_instrument_id_from_row(r) for r in open_rows) if i]
        ctx = inp.context
        if ctx is None and self._builder is not None:
            ctx = await self._builder.build(account_id, iids, as_of=inp.as_of)
        if ctx is None:
            ctx = OperationalContext(
                account_id=account_id,
                as_of=inp.as_of,
                session="OPEN",
                portfolio=PortfolioSnapshot(account_id=account_id, drift=False),
                markets={},
            )
            notes.append("operational_context_missing — fail-closed marks.")

        recon_status = getattr(ctx.portfolio, "recon_status", None) or (
            "drift" if ctx.portfolio.drift else "clean"
        )
        if recon_status == "drift" or ctx.portfolio.drift:
            notes.append("portfolio_drift")
        elif recon_status == "unavailable":
            notes.append("recon_unavailable")

        entry_blocked = (not inp.dry_run) and (
            ctx.portfolio.drift or recon_status in ("drift", "unavailable")
        )
        if entry_blocked:
            block_reason = (
                "recon_unavailable" if recon_status == "unavailable" else "portfolio_drift"
            )
            entry = PaperDeskEntryTickResult(
                status="blocked",
                reason=block_reason,
                notes=(f"EntryTick blocked: {block_reason} (OR-4).",),
            )
        else:
            if (not inp.dry_run) and (not env_ok):
                entry = PaperDeskEntryTickResult(
                    status="blocked",
                    reason="paper_auto_env_blocked",
                    notes=("EntryTick blocked: Capa B (libro/cuenta AUTO).",),
                )
            else:
                entry = await self._entry.run_entry_tick(
                    account_id=account_id,
                    as_of=inp.as_of,
                    dry_run=inp.dry_run,
                    paper_d_execute=env_ok,
                    execution_policy_id=inp.execution_policy_id,
                    template_id=inp.template_id,
                )

        policy = resolve_operating_policy(inp.template_id)
        session = ctx.session
        market_closed = ctx.market_closed()
        session_flag: Literal["open", "closed"] = (
            "closed" if market_closed else "open"
        )
        kill_on = await effective_kill_switch()
        rows_out: list[PaperDeskPositionTickRow] = []

        for row in open_rows:
            iid = _instrument_id_from_row(row)
            if not iid:
                continue
            pos = _position_from_row(row)
            if pos is None:
                rows_out.append(
                    _row_with_next(
                        iid,
                        "error",
                        reason="position_state_invalid",
                        session=session,
                        recon_status=recon_status,
                    )
                )
                continue

            mark = ctx.mark_price(iid)
            snap = ctx.market_for(iid)
            if mark is None:
                rows_out.append(
                    _row_with_next(
                        iid,
                        "denied",
                        reason="data_unavailable",
                        permission_reasons=("data_unavailable",),
                        session=session,
                        position=pos,
                        recon_status=recon_status,
                    )
                )
                continue

            data_stale = snap.is_stale() if snap is not None else True
            immediate_risk = ctx.stop_touched(iid, pos)
            portfolio_drift = ctx.portfolio.drift

            exit_plan = build_exit_plan_from_position(
                pos,
                mark_price=float(mark),
                exit_policy=policy.exit,
                trail_hint=ctx.trail_hint,
                trail_stop=ctx.trail_stop,
            )
            if exit_plan is None:
                rows_out.append(
                    _row_with_next(
                        iid,
                        "no_plan",
                        reason="no_exit_plan",
                        decision_verdict="HOLD",
                        session=session,
                        position=pos,
                        recon_status=recon_status,
                    )
                )
                continue

            from bolsa_application.virtual_auto_execute import (
                is_protective_paper_auto_exit,
            )

            protective_exit = is_protective_paper_auto_exit(
                signal_kind="exit",
                exit_reason=str(exit_plan.primary_reason or ""),
                immediate_risk=immediate_risk,
            )
            exit_execute_ok = bool(layer_g.allowed) and (
                protective_exit or env_ok
            )

            if inp.dry_run or self._execute_auto is None:
                rows_out.append(
                    _dry_run_position_row(
                        iid,
                        pos,
                        exit_plan,
                        policy,
                        paper_d_execute=exit_execute_ok,
                        data_stale=data_stale,
                        market_closed=market_closed,
                        portfolio_drift=portfolio_drift,
                        immediate_risk=immediate_risk,
                        session=session,
                        kill_switch=kill_on,
                    )
                )
                continue

            result = await self._execute_auto.execute(
                ExecutePositionPolicyAutoInput(
                    account_id=account_id,
                    instrument_id=iid,
                    position=pos,
                    exit_plan=exit_plan,
                    operating_policy=policy,
                    mark_price=float(mark),
                    paper_d_execute=exit_execute_ok,
                    data_stale=data_stale,
                    market_closed=market_closed,
                    portfolio_drift=portfolio_drift,
                    immediate_risk=immediate_risk,
                    session=session_flag,
                    stale=data_stale,
                    stop_touched=immediate_risk,
                    as_of=inp.as_of,
                    existing_intent_keys=ctx.execution.existing_intent_keys,
                    kill_switch=kill_on,
                )
            )
            rows_out.append(
                _row_from_auto_result(
                    iid,
                    result,
                    session=session,
                    position=pos,
                    recon_status=recon_status,
                    has_unresolved_exit=bool(ctx.execution.unresolved_executions),
                )
            )

        return PaperDeskCycleResult(
            account_id=account_id,
            as_of=inp.as_of,
            dry_run=inp.dry_run,
            paper_d_execute=env_ok,
            entry=entry,
            positions=tuple(rows_out),
            notes=tuple(notes),
        )

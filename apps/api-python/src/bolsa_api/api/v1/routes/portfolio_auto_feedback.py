"""API: realimentación gobernada de cartera AUTO + auditoría.

``GET  /api/portfolio-auto-feedback`` — últimos eventos auditados.
``GET  /api/portfolio-auto-feedback/state`` — snapshot plegado (freeze / pesos).
``POST /api/portfolio-auto-feedback/apply`` — aplica una señal tipada (tests / workers).
``POST /api/portfolio-auto-feedback/auto-adopt`` — adopta TOP slots elegibles.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_api.api.dependencies import (
    get_account_id_header,
    get_db_session,
    resolve_account_scope_or_default,
)
from bolsa_application.auto_adopt_mandate import (
    InMemoryMandateMutator,
    TopSlotCandidate,
    auto_adopt_slots,
)
from bolsa_application.portfolio_auto_feedback import (
    FeedbackAuditLog,
    FeedbackSignalEvent,
    apply_feedback_signal,
    list_feedback_events,
    load_feedback_state,
    persist_feedback_actions,
)
from bolsa_application.portfolio_auto_policy import PostgresPortfolioAutoPolicyStore

router = APIRouter()

_FEEDBACK_SIGNAL_KINDS = Literal[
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
]


class FeedbackEventDto(BaseModel):
    id: str
    accountId: str
    signal: str
    action: str
    applied: bool
    reason: str
    instrumentId: str | None = None
    strategyDefinitionId: str | None = None
    payload: dict[str, Any] | None = None
    createdAt: str | None = None


class FeedbackStateDto(BaseModel):
    buyFrozen: list[str]
    weights: dict[str, float]
    pendingRelab: list[str]
    portfolioFrozen: bool
    manualHold: bool = False


class ApplyFeedbackBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    kind: _FEEDBACK_SIGNAL_KINDS
    instrumentId: str = Field(min_length=1)
    strategyDefinitionId: str | None = None
    strategyVersion: str | None = None
    evidenceCount: int = 1
    detail: str | None = None
    topSlot: dict[str, Any] | None = None


class AutoAdoptBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    slots: list[dict[str, Any]] = Field(default_factory=list)


async def _scope(request: Request, account_id: str | None) -> str:
    scope = await resolve_account_scope_or_default(request, account_id)
    if scope is None:
        raise HTTPException(status_code=404, detail="no_account_scope")
    return str(scope)


@router.get("/portfolio-auto-feedback", response_model=list[FeedbackEventDto])
async def get_portfolio_auto_feedback(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
    limit: int = 50,
) -> list[FeedbackEventDto]:
    account = await _scope(request, account_id)
    rows = await list_feedback_events(session, account_id=account, limit=limit)
    return [FeedbackEventDto(**row) for row in rows]


@router.get("/portfolio-auto-feedback/state", response_model=FeedbackStateDto)
async def get_portfolio_auto_feedback_state(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> FeedbackStateDto:
    """Estado plegado desde snapshot ``071`` (SoT BD; sin caché de proceso)."""
    account = await _scope(request, account_id)
    try:
        state = await load_feedback_state(session, account_id=account)
        # Bootstrap del snapshot puede haber escrito; consolidar.
        await session.commit()
    except Exception as exc:  # noqa: BLE001 — la UI declara ilegible
        raise HTTPException(
            status_code=503, detail="portfolio_auto_feedback_unavailable"
        ) from exc
    return FeedbackStateDto(
        buyFrozen=sorted(state.buy_frozen),
        weights={str(k): float(v) for k, v in state.weights.items()},
        pendingRelab=sorted(state.pending_relab),
        portfolioFrozen="__portfolio__" in state.buy_frozen,
        manualHold=bool(state.manual_hold),
    )


@router.post("/portfolio-auto-feedback/apply")
async def apply_portfolio_auto_feedback(
    body: ApplyFeedbackBody,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> dict[str, Any]:
    account = await _scope(request, account_id)
    policy = await PostgresPortfolioAutoPolicyStore(session).load(account)
    top_slot = None
    if body.topSlot:
        top_slot = TopSlotCandidate(
            instrument_id=str(body.topSlot.get("instrumentId") or body.instrumentId),
            strategy_definition_id=str(
                body.topSlot.get("strategyDefinitionId")
                or body.strategyDefinitionId
                or ""
            ),
            strategy_label=body.topSlot.get("strategyLabel"),
            rank=int(body.topSlot.get("rank") or 1),
            evidence_level=body.topSlot.get("evidenceLevel"),
            source_top_id=body.topSlot.get("sourceTopId"),
            source_top_version=body.topSlot.get("sourceTopVersion"),
            timeframe=body.topSlot.get("timeframe"),
        )
    signal = FeedbackSignalEvent(
        kind=body.kind,
        instrument_id=body.instrumentId,
        strategy_definition_id=body.strategyDefinitionId,
        strategy_version=body.strategyVersion,
        evidence_count=int(body.evidenceCount),
        detail=body.detail,
        top_slot=top_slot,
    )
    audit = FeedbackAuditLog()
    mutator = InMemoryMandateMutator()
    # Siempre desde BD (snapshot); sin caché de proceso (H6).
    # N2: bloquear la fila del snapshot durante load→mutate→persist.
    state = await load_feedback_state(session, account_id=account, for_update=True)
    actions = await apply_feedback_signal(
        policy=policy,
        signal=signal,
        state=state,
        audit=audit,
        mutator=mutator,
    )
    await persist_feedback_actions(
        session,
        account_id=account,
        signal=signal,
        actions=actions,
        state=state,
    )
    await session.commit()
    return {
        "actions": [a.to_dict() for a in actions],
        "buyFrozen": sorted(state.buy_frozen),
        "pendingRelab": sorted(state.pending_relab),
        "weights": dict(state.weights),
        "manualHold": bool(state.manual_hold),
    }


@router.post("/portfolio-auto-feedback/auto-adopt")
async def post_auto_adopt(
    body: AutoAdoptBody,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> dict[str, Any]:
    account = await _scope(request, account_id)
    policy = await PostgresPortfolioAutoPolicyStore(session).load(account)
    slots: list[TopSlotCandidate] = []
    for raw in body.slots:
        slots.append(
            TopSlotCandidate(
                instrument_id=str(raw.get("instrumentId") or ""),
                strategy_definition_id=str(raw.get("strategyDefinitionId") or ""),
                strategy_label=raw.get("strategyLabel"),
                rank=int(raw.get("rank") or 1),
                evidence_level=raw.get("evidenceLevel"),
                source_top_id=raw.get("sourceTopId"),
                source_top_version=raw.get("sourceTopVersion"),
                timeframe=raw.get("timeframe"),
            )
        )
    mutator = InMemoryMandateMutator()
    results = await auto_adopt_slots(
        account_id=account,
        slots=slots,
        policy=policy,
        mutator=mutator,
    )
    return {"results": [r.to_dict() for r in results]}


__all__ = ["router"]

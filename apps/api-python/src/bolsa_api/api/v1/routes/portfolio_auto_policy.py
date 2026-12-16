"""API: política de cartera AUTO por cuenta (bandas € + % + diversificación).

``GET``/``PUT /api/portfolio-auto-policy`` (cuenta por cabecera ``X-Account-Id``).

Sin fila, ``GET`` devuelve defaults conservadores con ``isDefault=true``.
``PUT`` valida rangos y responde 422 con violaciones (nunca corrige en silencio).

Fase 3 esqueleto (``2.11.213``): biblioteca ``/saved`` + promote + simulate.
Promote (``2.11.215``): siempre deja la política activa con ``enabled=False``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_api.api.dependencies import (
    get_account_id_header,
    get_db_session,
    resolve_account_scope_or_default,
)
from bolsa_application.portfolio_auto_policy import (
    PostgresPortfolioAutoPolicyStore,
    policy_from_dict,
)
from bolsa_application.portfolio_auto_policy_saved import (
    PostgresSavedPortfolioAutoPolicyStore,
    promote_saved_policy,
    simulate_saved_policy,
)

router = APIRouter()


class PortfolioAutoPolicyBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    enabled: bool | None = None
    referenceCapital: float | None = None
    profitReinvestEnabled: bool | None = None
    profitReinvestThresholdPct: float | None = None
    profitReinvestHysteresisPct: float | None = None
    profitReinvestMaxIncrementPct: float | None = None
    maxRiskPerTradePct: float | None = None
    maxPositionPct: float | None = None
    riskBudgetPct: float | None = None
    buyNotionalMin: float | None = None
    buyNotionalMax: float | None = None
    sellNotionalMin: float | None = None
    sellNotionalMax: float | None = None
    portfolioGrossMax: float | None = None
    cashReserveMin: float | None = None
    buyNotionalDayMax: float | None = None
    buyNotionalWeekMax: float | None = None
    maxOpenPositions: int | None = None
    targetPositions: int | None = None
    maxSectorExposurePct: float | None = None
    maxSingleNamePct: float | None = None
    minNamesTarget: int | None = None
    maxPairwiseCorrelation: float | None = None
    correlationLookbackDays: int | None = None
    correlationMinObservations: int | None = None
    correlationClusterThreshold: float | None = None
    maxCorrelationClusterExposurePct: float | None = None
    rebalanceBandPct: float | None = None
    minRebalanceNotional: float | None = None
    rotationMinEdgeBps: float | None = None
    maxRotationsPerDay: int | None = None
    autoAdoptTopRank: int | None = None
    autoRotateOnDegrade: bool | None = None
    requireLabValidated: bool | None = None
    feedbackMode: Literal["off", "advisory", "governed"] | None = None
    armedAt: str | None = None
    actor: str | None = Field(default=None, max_length=200)


class PortfolioAutoPolicyDto(BaseModel):
    accountId: str
    enabled: bool
    referenceCapital: float
    profitReinvestEnabled: bool
    profitReinvestThresholdPct: float
    profitReinvestHysteresisPct: float
    profitReinvestMaxIncrementPct: float
    maxRiskPerTradePct: float
    maxPositionPct: float
    riskBudgetPct: float
    buyNotionalMin: float
    buyNotionalMax: float
    sellNotionalMin: float
    sellNotionalMax: float | None = None
    portfolioGrossMax: float | None = None
    cashReserveMin: float
    buyNotionalDayMax: float | None = None
    buyNotionalWeekMax: float | None = None
    maxOpenPositions: int
    targetPositions: int
    maxSectorExposurePct: float
    maxSingleNamePct: float
    minNamesTarget: int
    maxPairwiseCorrelation: float
    correlationLookbackDays: int
    correlationMinObservations: int
    correlationClusterThreshold: float
    maxCorrelationClusterExposurePct: float
    rebalanceBandPct: float
    minRebalanceNotional: float
    rotationMinEdgeBps: float
    maxRotationsPerDay: int
    autoAdoptTopRank: int
    autoRotateOnDegrade: bool
    requireLabValidated: bool
    feedbackMode: str
    armedAt: str | None = None
    updatedAt: str | None = None
    actor: str | None = None
    version: int
    isDefault: bool


async def _scope(request: Request, account_id: str | None) -> str:
    scope = await resolve_account_scope_or_default(request, account_id)
    if scope is None:
        raise HTTPException(status_code=404, detail="no_account_scope")
    return str(scope)


@router.get("/portfolio-auto-policy", response_model=PortfolioAutoPolicyDto)
async def get_portfolio_auto_policy(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> PortfolioAutoPolicyDto:
    account = await _scope(request, account_id)
    policy = await PostgresPortfolioAutoPolicyStore(session).load(account)
    return PortfolioAutoPolicyDto(**policy.to_dict())


@router.put("/portfolio-auto-policy", response_model=PortfolioAutoPolicyDto)
async def put_portfolio_auto_policy(
    body: PortfolioAutoPolicyBody,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> PortfolioAutoPolicyDto:
    account = await _scope(request, account_id)
    store = PostgresPortfolioAutoPolicyStore(session)
    current = await store.load(account)
    dump: dict[str, Any] = body.model_dump(exclude_none=True, exclude={"actor"})
    # Allow clearing nullable caps by sending null explicitly.
    raw = body.model_dump(exclude={"actor"})
    for key in (
        "portfolioGrossMax",
        "buyNotionalDayMax",
        "buyNotionalWeekMax",
        "sellNotionalMax",
    ):
        if key in raw and raw[key] is None:
            dump[key] = None
    merged = {**current.to_dict(), **dump}
    try:
        policy = policy_from_dict(account, merged)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    from dataclasses import replace

    await store.save(
        replace(
            policy,
            actor=body.actor,
            updated_at=datetime.now(UTC).isoformat(),
        )
    )
    return PortfolioAutoPolicyDto(**(await store.load(account)).to_dict())


class SavedPolicyCreateBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    payload: dict[str, Any]
    actor: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    cloneActive: bool = False


class SavedPolicyUpdateBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    payload: dict[str, Any] | None = None
    actor: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)


class SavedPolicyDto(BaseModel):
    id: str
    accountId: str
    name: str
    payload: dict[str, Any]
    createdAt: str
    updatedAt: str | None = None
    actor: str | None = None
    notes: str | None = None


class SimulateSummaryDto(BaseModel):
    approvedBuys: int
    vetoReasonCodes: list[str]
    policyEnabled: bool
    policyVersion: int
    decisions: int


class PromoteBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor: str | None = Field(default=None, max_length=200)


class PromoteSavedPolicyDto(PortfolioAutoPolicyDto):
    """Política activa tras promote + aviso de desarme (fail-closed)."""

    armed: bool = False
    message: str


@router.get("/portfolio-auto-policy/saved", response_model=list[SavedPolicyDto])
async def list_saved_policies(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> list[SavedPolicyDto]:
    account = await _scope(request, account_id)
    rows = await PostgresSavedPortfolioAutoPolicyStore(session).list(account)
    return [SavedPolicyDto(**r.to_dict()) for r in rows]


@router.post("/portfolio-auto-policy/saved", response_model=SavedPolicyDto)
async def create_saved_policy(
    body: SavedPolicyCreateBody,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> SavedPolicyDto:
    account = await _scope(request, account_id)
    payload = dict(body.payload)
    if body.cloneActive:
        active = await PostgresPortfolioAutoPolicyStore(session).load(account)
        payload = {**active.to_dict(), **payload}
        payload.pop("accountId", None)
        payload.pop("isDefault", None)
        payload.pop("version", None)
    store = PostgresSavedPortfolioAutoPolicyStore(session)
    try:
        row = await store.create(
            account_id=account,
            name=body.name,
            payload=payload,
            actor=body.actor,
            notes=body.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return SavedPolicyDto(**row.to_dict())


@router.get("/portfolio-auto-policy/saved/{saved_id}", response_model=SavedPolicyDto)
async def get_saved_policy(
    saved_id: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> SavedPolicyDto:
    account = await _scope(request, account_id)
    row = await PostgresSavedPortfolioAutoPolicyStore(session).get(account, saved_id)
    if row is None:
        raise HTTPException(status_code=404, detail="saved_policy_not_found")
    return SavedPolicyDto(**row.to_dict())


@router.put("/portfolio-auto-policy/saved/{saved_id}", response_model=SavedPolicyDto)
async def update_saved_policy(
    saved_id: str,
    body: SavedPolicyUpdateBody,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> SavedPolicyDto:
    account = await _scope(request, account_id)
    store = PostgresSavedPortfolioAutoPolicyStore(session)
    try:
        row = await store.update(
            account_id=account,
            saved_id=saved_id,
            name=body.name,
            payload=body.payload,
            actor=body.actor,
            notes=body.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="saved_policy_not_found")
    return SavedPolicyDto(**row.to_dict())


@router.delete("/portfolio-auto-policy/saved/{saved_id}", status_code=204)
async def delete_saved_policy(
    saved_id: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> None:
    account = await _scope(request, account_id)
    ok = await PostgresSavedPortfolioAutoPolicyStore(session).delete(account, saved_id)
    if not ok:
        raise HTTPException(status_code=404, detail="saved_policy_not_found")


@router.post(
    "/portfolio-auto-policy/saved/{saved_id}/promote",
    response_model=PromoteSavedPolicyDto,
)
async def promote_saved_policy_route(
    saved_id: str,
    body: PromoteBody,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> PromoteSavedPolicyDto:
    account = await _scope(request, account_id)
    saved_store = PostgresSavedPortfolioAutoPolicyStore(session)
    saved = await saved_store.get(account, saved_id)
    if saved is None:
        raise HTTPException(status_code=404, detail="saved_policy_not_found")
    active = PostgresPortfolioAutoPolicyStore(session)
    try:
        result = await promote_saved_policy(
            saved=saved, active_store=active, actor=body.actor
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return PromoteSavedPolicyDto(**result.to_dict())


@router.post(
    "/portfolio-auto-policy/saved/{saved_id}/simulate",
    response_model=SimulateSummaryDto,
)
async def simulate_saved_policy_route(
    saved_id: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> SimulateSummaryDto:
    account = await _scope(request, account_id)
    saved = await PostgresSavedPortfolioAutoPolicyStore(session).get(account, saved_id)
    if saved is None:
        raise HTTPException(status_code=404, detail="saved_policy_not_found")
    active_before = await PostgresPortfolioAutoPolicyStore(session).load(account)
    try:
        summary = await simulate_saved_policy(
            account_id=account, payload=saved.payload
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    active_after = await PostgresPortfolioAutoPolicyStore(session).load(account)
    if active_after.to_dict() != active_before.to_dict():
        raise HTTPException(status_code=500, detail="simulate_mutated_active_policy")
    return SimulateSummaryDto(**summary.to_dict())


__all__ = ["router"]

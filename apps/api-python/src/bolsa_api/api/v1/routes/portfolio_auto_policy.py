"""API: política de cartera AUTO por cuenta (bandas € + % + diversificación).

``GET``/``PUT /api/portfolio-auto-policy`` (cuenta por cabecera ``X-Account-Id``).

Sin fila, ``GET`` devuelve defaults conservadores con ``isDefault=true``.
``PUT`` valida rangos y responde 422 con violaciones (nunca corrige en silencio).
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

router = APIRouter()


class PortfolioAutoPolicyBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    enabled: bool | None = None
    maxRiskPerTradePct: float | None = None
    maxPositionPct: float | None = None
    riskBudgetPct: float | None = None
    buyNotionalMin: float | None = None
    buyNotionalMax: float | None = None
    sellNotionalMin: float | None = None
    portfolioGrossMax: float | None = None
    cashReserveMin: float | None = None
    buyNotionalDayMax: float | None = None
    buyNotionalWeekMax: float | None = None
    maxOpenPositions: int | None = None
    maxSectorExposurePct: float | None = None
    maxSingleNamePct: float | None = None
    minNamesTarget: int | None = None
    autoAdoptTopRank: int | None = None
    autoRotateOnDegrade: bool | None = None
    requireLabValidated: bool | None = None
    feedbackMode: Literal["off", "advisory", "governed"] | None = None
    armedAt: str | None = None
    actor: str | None = Field(default=None, max_length=200)


class PortfolioAutoPolicyDto(BaseModel):
    accountId: str
    enabled: bool
    maxRiskPerTradePct: float
    maxPositionPct: float
    riskBudgetPct: float
    buyNotionalMin: float
    buyNotionalMax: float
    sellNotionalMin: float
    portfolioGrossMax: float | None = None
    cashReserveMin: float
    buyNotionalDayMax: float | None = None
    buyNotionalWeekMax: float | None = None
    maxOpenPositions: int
    maxSectorExposurePct: float
    maxSingleNamePct: float
    minNamesTarget: int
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
    for key in ("portfolioGrossMax", "buyNotionalDayMax", "buyNotionalWeekMax"):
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


__all__ = ["router"]

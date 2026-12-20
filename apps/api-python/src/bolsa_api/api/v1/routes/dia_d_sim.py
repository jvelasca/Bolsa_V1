"""API — Sim Walk runs async (ADR-056 S3).

Familia ``/dia-d-sim/runs``: create / list / get / cancel.
Fail-closed por cuenta: ajena ≡ inexistente (404). Dinero VIRTUAL.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_api.api.dependencies import (
    get_account_id_header,
    get_db_session,
    resolve_account_scope_or_default,
)
from bolsa_application.dia_d_sim_runs import (
    CancelDiaDSimRun,
    EnqueueDiaDSimRun,
    GetDiaDSimRun,
    ListDiaDSimRuns,
    normalize_value_symbol,
    policy_knobs_from_active,
)
from bolsa_domain.entities.dia_d_sim_run import DiaDSimRun
from bolsa_infrastructure.database.repositories.dia_d_sim_run_repository import (
    SqlAlchemyDiaDSimRunRepository,
)

router = APIRouter()
logger = logging.getLogger(__name__)


class DiaDSimRunDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    account_id: str = Field(alias="accountId")
    status: str
    payload: dict[str, Any] = Field(default_factory=dict)
    progress: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    input_hash: str | None = Field(default=None, alias="inputHash")
    attempt: int = 0
    created_at: str | None = Field(default=None, alias="createdAt")
    started_at: str | None = Field(default=None, alias="startedAt")
    finished_at: str | None = Field(default=None, alias="finishedAt")
    heartbeat_at: str | None = Field(default=None, alias="heartbeatAt")
    created: bool | None = None


class DiaDSimRunListDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    runs: list[DiaDSimRunDto] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class DiaDSimRunCreateDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    t0: str
    t1: str
    universe: list[str] = Field(default_factory=list)
    policy: dict[str, Any] | None = None
    saved_policy_id: str | None = Field(default=None, alias="savedPolicyId")
    initial_capital: float | None = Field(default=None, alias="initialCapital")
    slippage_bps: float | None = Field(default=None, alias="slippageBps")
    seed: int | None = None
    max_trading_days: int | None = Field(default=None, alias="maxTradingDays")
    mode: str | None = None
    value_symbol: str | None = Field(default=None, alias="valueSymbol")
    value_instrument_id: str | None = Field(default=None, alias="valueInstrumentId")
    allow_sector_as_of_fallback: bool = Field(
        default=False, alias="allowSectorAsOfFallback"
    )
    preset: str | None = None
    executables: dict[str, Any] | None = None
    bars_by_symbol: dict[str, Any] | None = Field(default=None, alias="barsBySymbol")
    compute_contrast: bool = Field(default=False, alias="computeContrast")
    sectors: dict[str, str] | None = None
    fills: list[dict[str, Any]] | None = None
    lab_pool_top_k: int | None = Field(default=None, alias="labPoolTopK")
    lab_candidates: list[dict[str, Any]] | None = Field(
        default=None, alias="labCandidates"
    )


def run_to_dto(run: DiaDSimRun, *, created: bool | None = None) -> DiaDSimRunDto:
    return DiaDSimRunDto(
        id=run.id,
        account_id=run.account_id,
        status=run.status,
        payload=dict(run.payload or {}),
        progress=dict(run.progress or {}),
        result=dict(run.result or {}),
        error=run.error,
        input_hash=run.input_hash,
        attempt=run.attempt,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        heartbeat_at=run.heartbeat_at,
        created=created,
    )


def _no_scope() -> HTTPException:
    return HTTPException(
        status_code=404, detail="no_account_scope: no hay cuenta activa del principal"
    )


def _create_payload(body: DiaDSimRunCreateDto) -> dict[str, Any]:
    value_symbol = (
        normalize_value_symbol(body.value_symbol) if body.value_symbol else ""
    )
    mode = body.mode or ("B" if value_symbol else "A")
    payload: dict[str, Any] = {
        "t0": body.t0,
        "t1": body.t1,
        "universe": list(body.universe or []),
        "mode": mode,
        "computeContrast": bool(body.compute_contrast),
    }
    if value_symbol:
        universe = [s.strip().upper() for s in (body.universe or []) if s.strip()]
        if universe and universe != [value_symbol]:
            raise ValueError(
                "universe debe ser exactamente [valueSymbol] en un run por valor"
            )
        if (
            body.preset
            or body.executables
            or body.bars_by_symbol
            or body.lab_candidates
        ):
            raise ValueError(
                "valueSymbol resuelve estrategia y barras en servidor: no admite "
                "preset, executables, barsBySymbol ni labCandidates"
            )
        payload["valueSymbol"] = value_symbol
        payload["universe"] = [value_symbol]
        value_instrument_id = str(body.value_instrument_id or "").strip()
        if value_instrument_id:
            payload["valueInstrumentId"] = value_instrument_id
    else:
        if str(body.value_instrument_id or "").strip():
            raise ValueError("valueInstrumentId requiere valueSymbol")
    if body.allow_sector_as_of_fallback:
        payload["allowSectorAsOfFallback"] = True
    if body.policy is not None:
        payload["policy"] = body.policy
    if body.saved_policy_id:
        payload["savedPolicyId"] = body.saved_policy_id
    if body.initial_capital is not None:
        payload["initialCapital"] = body.initial_capital
    if body.slippage_bps is not None:
        payload["slippageBps"] = body.slippage_bps
    if body.seed is not None:
        payload["seed"] = body.seed
    if body.max_trading_days is not None:
        payload["maxTradingDays"] = body.max_trading_days
    if body.preset and not value_symbol:
        payload["preset"] = body.preset
    if body.executables and not value_symbol:
        payload["executables"] = body.executables
    if body.bars_by_symbol and not value_symbol:
        payload["barsBySymbol"] = body.bars_by_symbol
    if body.sectors:
        payload["sectors"] = body.sectors
    if body.fills:
        payload["fills"] = body.fills
    if body.lab_pool_top_k is not None:
        payload["labPoolTopK"] = body.lab_pool_top_k
    if body.lab_candidates and not value_symbol:
        payload["labCandidates"] = body.lab_candidates
    return payload


@router.post("/dia-d-sim/runs", response_model=DiaDSimRunDto)
async def create_dia_d_sim_run(
    body: DiaDSimRunCreateDto,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> DiaDSimRunDto:
    scope = await resolve_account_scope_or_default(request, account_id)
    if scope is None:
        raise _no_scope()
    try:
        payload = _create_payload(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if body.saved_policy_id:
        from bolsa_application.portfolio_auto_policy_saved import (  # noqa: PLC0415
            PostgresSavedPortfolioAutoPolicyStore,
        )

        saved = await PostgresSavedPortfolioAutoPolicyStore(session).get(
            scope, body.saved_policy_id
        )
        if saved is None:
            raise HTTPException(status_code=404, detail="saved_policy_not_found")
        # Congela knobs al encolar (no relee el saved al ejecutar).
        if not isinstance(payload.get("policy"), dict):
            payload["policy"] = policy_knobs_from_active(dict(saved.payload or {}))
    elif not isinstance(payload.get("policy"), dict):
        from bolsa_application.portfolio_auto_policy import (  # noqa: PLC0415
            PostgresPortfolioAutoPolicyStore,
        )

        active = await PostgresPortfolioAutoPolicyStore(session).load(scope)
        payload["policy"] = policy_knobs_from_active(active)
    repo = SqlAlchemyDiaDSimRunRepository(session)
    try:
        outcome = await EnqueueDiaDSimRun(repo).execute_with_outcome(
            account_id=scope,
            payload=payload,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await session.commit()
    logger.info(
        "dia_d_sim_run %s %s (cuenta %s)",
        "encolado" if outcome.created else "ya activo",
        outcome.run.id,
        scope,
    )
    return run_to_dto(outcome.run, created=outcome.created)


@router.get("/dia-d-sim/runs", response_model=DiaDSimRunListDto)
async def list_dia_d_sim_runs(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> DiaDSimRunListDto:
    scope = await resolve_account_scope_or_default(request, account_id)
    if scope is None:
        return DiaDSimRunListDto(runs=[], notes=["no_account_scope"])
    runs = await ListDiaDSimRuns(SqlAlchemyDiaDSimRunRepository(session)).execute(
        account_id=scope, limit=limit
    )
    return DiaDSimRunListDto(runs=[run_to_dto(r) for r in runs])


@router.get("/dia-d-sim/runs/{run_id}", response_model=DiaDSimRunDto)
async def get_dia_d_sim_run(
    run_id: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> DiaDSimRunDto:
    scope = await resolve_account_scope_or_default(request, account_id)
    if scope is None:
        raise _no_scope()
    run = await GetDiaDSimRun(SqlAlchemyDiaDSimRunRepository(session)).execute(
        run_id, account_id=scope
    )
    if run is None:
        raise HTTPException(status_code=404, detail="run_not_found")
    return run_to_dto(run)


@router.post("/dia-d-sim/runs/{run_id}/cancel", response_model=DiaDSimRunDto)
async def cancel_dia_d_sim_run(
    run_id: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> DiaDSimRunDto:
    scope = await resolve_account_scope_or_default(request, account_id)
    if scope is None:
        raise _no_scope()
    run = await CancelDiaDSimRun(SqlAlchemyDiaDSimRunRepository(session)).execute(
        run_id, account_id=scope
    )
    if run is None:
        raise HTTPException(status_code=404, detail="run_not_found")
    await session.commit()
    return run_to_dto(run)

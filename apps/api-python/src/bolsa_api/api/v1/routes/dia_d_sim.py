"""API — Sim Walk runs async (ADR-056 S3).

Familia ``/dia-d-sim/runs``: create / list / get / cancel.
Fail-closed por cuenta: ajena ≡ inexistente (404). Dinero VIRTUAL.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_api.api.dependencies import (
    get_account_id_header,
    get_db_session,
    resolve_account_scope_or_default,
)
from bolsa_api.process_heartbeat import dia_d_sim_worker_status
from bolsa_application.dia_d_sim_runs import (
    CancelDiaDSimRun,
    EnqueueDiaDSimRun,
    GetDiaDSimRun,
    ListDiaDSimRuns,
    normalize_value_symbol,
    policy_knobs_from_active,
    sanitize_policy_knobs,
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


class DiaDSimWorkerStatusDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    schema_version: str = Field(alias="schemaVersion")
    worker_enabled: bool = Field(alias="workerEnabled")
    scheduler_alive: bool = Field(alias="schedulerAlive")
    worker_running: bool = Field(alias="workerRunning")
    can_process: bool = Field(alias="canProcess")
    reason: str
    message: str
    scheduler_heartbeat_at: str | None = Field(default=None, alias="schedulerHeartbeatAt")
    activation_allowed: bool = Field(default=False, alias="activationAllowed")


class ValueFeedbackLatestDto(BaseModel):
    """Resumen ligero del último viaje DÍA-D por valor (sin ``dailyCurve``)."""

    model_config = ConfigDict(populate_by_name=True)

    run_id: str = Field(alias="runId")
    symbol: str | None = None
    instrument_id: str | None = Field(default=None, alias="instrumentId")
    dia_d: str | None = Field(default=None, alias="diaD")
    today: str | None = None
    study_experiment: str | None = Field(default=None, alias="studyExperiment")
    created_at: str | None = Field(default=None, alias="createdAt")
    finished_at: str | None = Field(default=None, alias="finishedAt")
    value_verdict: dict[str, Any] | None = Field(default=None, alias="valueVerdict")
    feedback_applied: bool | None = Field(default=None, alias="feedbackApplied")
    feedback_journal_recorded: bool | None = Field(
        default=None, alias="feedbackJournalRecorded"
    )
    feedback_skip_reason: str | None = Field(default=None, alias="feedbackSkipReason")
    feedback_journal: list[dict[str, Any]] = Field(
        default_factory=list, alias="feedbackJournal"
    )
    dictamen_review: dict[str, Any] | None = Field(
        default=None, alias="dictamenReview"
    )
    requested_window: dict[str, Any] | None = Field(
        default=None, alias="requestedWindow"
    )
    effective_window: dict[str, Any] | None = Field(
        default=None, alias="effectiveWindow"
    )
    open_position_recommendation: dict[str, Any] | None = Field(
        default=None, alias="openPositionRecommendation"
    )
    activation_allowed: bool = Field(default=False, alias="activationAllowed")


class ValueFeedbackLatestResponseDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    data: ValueFeedbackLatestDto | None = None
    notes: list[str] = Field(default_factory=list)


class PitPreflightSummaryDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    total: int = 0
    ready: int = 0
    blocked: int = 0
    ready_symbols: list[str] = Field(default_factory=list, alias="readySymbols")


class PitPreflightResponseDto(BaseModel):
    """Informe de preflight PIT (solo lectura) para bloquear/explicar en UI."""

    model_config = ConfigDict(populate_by_name=True)

    schema_version: str = Field(alias="schemaVersion")
    ok: bool
    t0: str
    gaps: list[str] = Field(default_factory=list)
    blocking_gaps: list[str] = Field(default_factory=list, alias="blockingGaps")
    warnings: list[str] = Field(default_factory=list)
    gap_messages: list[str] = Field(default_factory=list, alias="gapMessages")
    summary: PitPreflightSummaryDto = Field(default_factory=PitPreflightSummaryDto)
    instruments: list[dict[str, Any]] = Field(default_factory=list)
    universe_mode: str | None = Field(default=None, alias="universeMode")
    universe_source: str | None = Field(default=None, alias="universeSource")
    allow_sector_as_of_fallback: bool = Field(
        default=False, alias="allowSectorAsOfFallback"
    )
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
        knobs = sanitize_policy_knobs(body.policy)
        if not knobs:
            raise ValueError("policy debe incluir al menos un knob válido")
        payload["policy"] = knobs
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
    value_symbol = str(payload.get("valueSymbol") or "").strip()
    if value_symbol:
        # Mismo preflight que GET /dia-d-sim/pit-preflight, fail-closed: el
        # servidor tampoco encola un run por valor si el PIT no es certificable.
        from bolsa_api.services.dia_d_sim_pit_preflight import (  # noqa: PLC0415
            collect_pit_preflight_report,
        )

        value_instrument_id = str(payload.get("valueInstrumentId") or "").strip()
        report = await collect_pit_preflight_report(
            session,
            identifiers=[value_instrument_id or value_symbol],
            t0=body.t0,
            allow_sector_as_of_fallback=bool(body.allow_sector_as_of_fallback),
            universe_mode="value",
            universe_source=(
                "argument:valueInstrumentId"
                if value_instrument_id
                else "argument:valueSymbol"
            ),
        )
        if report.get("ok") is not True:
            blocking_gaps = list(report.get("blockingGaps") or [])
            gaps = list(report.get("gaps") or [])
            gap_messages = list(report.get("gapMessages") or [])
            detail_gaps = blocking_gaps or gaps
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "pit_preflight_blocked",
                    "message": (
                        "; ".join(str(item) for item in gap_messages if str(item).strip())
                        or "Preflight PIT bloqueado: el run por valor no es certificable."
                    ),
                    "t0": str(report.get("t0") or body.t0),
                    "gaps": detail_gaps,
                    "messages": gap_messages,
                    "blockingGaps": detail_gaps,
                    "gapMessages": gap_messages,
                },
            )
    worker_status = dia_d_sim_worker_status()
    if worker_status.get("canProcess") is not True:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "dia_d_worker_unavailable",
                "message": str(
                    worker_status.get("message")
                    or "El worker DIA-D no puede procesar el run."
                ),
                "reason": str(worker_status.get("reason") or "unavailable"),
                "workerEnabled": bool(worker_status.get("workerEnabled")),
                "schedulerAlive": bool(worker_status.get("schedulerAlive")),
                "workerRunning": bool(worker_status.get("workerRunning")),
            },
        )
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


@router.get("/dia-d-sim/worker-status", response_model=DiaDSimWorkerStatusDto)
async def get_dia_d_sim_worker_status() -> DiaDSimWorkerStatusDto:
    """Estado del consumidor de runs. Independiente del preflight PIT."""
    return DiaDSimWorkerStatusDto.model_validate(dia_d_sim_worker_status())


@router.get("/dia-d-sim/pit-preflight", response_model=PitPreflightResponseDto)
async def get_pit_preflight(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    t0: Annotated[str, Query(min_length=10, max_length=32)],
    symbol: Annotated[str | None, Query(max_length=32)] = None,
    instrument_id: Annotated[
        str | None, Query(alias="instrumentId", max_length=128)
    ] = None,
    allow_sector_as_of_fallback: Annotated[
        bool, Query(alias="allowSectorAsOfFallback")
    ] = False,
    universe: Annotated[str | None, Query(max_length=32)] = None,
    estudio: Annotated[bool, Query()] = False,
) -> PitPreflightResponseDto:
    """Preflight PIT de solo lectura para valor único o lista ESTUDIO.

    Bloquea en UI cuando ``ok=false`` con motivos legibles y fecha mínima
    certificable. No escribe en BD ni lanza runs.
    """
    from bolsa_api.services.dia_d_sim_pit_preflight import (  # noqa: PLC0415
        blocked_pit_preflight_report,
        collect_pit_preflight_report,
    )

    t0_text = str(t0 or "").strip()[:10]
    try:
        date.fromisoformat(t0_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="t0 inválido (YYYY-MM-DD)") from exc

    wants_estudio = bool(estudio) or bool(universe and universe.strip())
    if universe and universe.strip().lower() != "estudio":
        raise HTTPException(
            status_code=400, detail="universe solo admite 'estudio'"
        )
    if wants_estudio and (symbol and symbol.strip() or instrument_id and instrument_id.strip()):
        raise HTTPException(
            status_code=400,
            detail="symbol/instrumentId no se combinan con universe=estudio",
        )

    if wants_estudio:
        from bolsa_infrastructure.database.repositories.list_repository import (  # noqa: PLC0415
            SqlAlchemyListRepository,
        )

        detail = await SqlAlchemyListRepository(session).get_by_id("estudio")
        if detail is None:
            report = blocked_pit_preflight_report(
                t0=t0_text,
                gaps=["estudio_list_missing"],
                universe_mode="estudio",
                universe_source="lista:estudio",
            )
            return PitPreflightResponseDto(**report)
        identifiers = [
            str(item).strip()
            for item in detail.instrument_ids
            if str(item or "").strip()
        ]
        if not identifiers:
            report = blocked_pit_preflight_report(
                t0=t0_text,
                gaps=["estudio_list_empty"],
                universe_mode="estudio",
                universe_source="lista:estudio",
            )
            return PitPreflightResponseDto(**report)
        report = await collect_pit_preflight_report(
            session,
            identifiers=identifiers,
            t0=t0_text,
            allow_sector_as_of_fallback=bool(allow_sector_as_of_fallback),
            universe_mode="estudio",
            universe_source="lista:estudio",
        )
        return PitPreflightResponseDto(**report)

    raw_identifier = str(instrument_id or "").strip() or str(symbol or "").strip()
    if not raw_identifier:
        raise HTTPException(
            status_code=400,
            detail="symbol, instrumentId o universe=estudio es requerido",
        )
    report = await collect_pit_preflight_report(
        session,
        identifiers=[raw_identifier],
        t0=t0_text,
        allow_sector_as_of_fallback=bool(allow_sector_as_of_fallback),
        universe_mode="value",
        universe_source=(
            "argument:instrumentId" if instrument_id else "argument:symbol"
        ),
    )
    return PitPreflightResponseDto(**report)


@router.get(
    "/dia-d-sim/value-feedback/latest",
    response_model=ValueFeedbackLatestResponseDto,
)
async def get_latest_value_feedback(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    instrument_id: Annotated[
        str | None, Query(alias="instrumentId", max_length=128)
    ] = None,
    symbol: Annotated[str | None, Query(max_length=32)] = None,
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> ValueFeedbackLatestResponseDto:
    """Último run completado por valor con su realimentación (fail-closed por cuenta)."""
    scope = await resolve_account_scope_or_default(request, account_id)
    if scope is None:
        return ValueFeedbackLatestResponseDto(data=None, notes=["no_account_scope"])
    target_instrument = str(instrument_id or "").strip() or None
    target_symbol: str | None = None
    if symbol and symbol.strip():
        try:
            target_symbol = normalize_value_symbol(symbol)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not target_instrument and not target_symbol:
        raise HTTPException(
            status_code=400, detail="instrumentId o symbol es requerido"
        )
    row = await SqlAlchemyDiaDSimRunRepository(session).latest_value_feedback(
        account_id=scope,
        instrument_id=target_instrument,
        symbol=target_symbol,
    )
    if row is None:
        return ValueFeedbackLatestResponseDto(data=None, notes=[])
    row.setdefault("activation_allowed", False)
    return ValueFeedbackLatestResponseDto(
        data=ValueFeedbackLatestDto(**row),
        notes=[],
    )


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

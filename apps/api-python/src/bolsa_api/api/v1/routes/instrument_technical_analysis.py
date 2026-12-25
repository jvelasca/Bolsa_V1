"""API: ficha de análisis técnico (ADR-058). No es una orden."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_api.api.dependencies import (
    get_db_session,
    get_instrument_repository,
    get_ohlcv_repository,
)
from bolsa_application.technical_analysis_service import TechnicalAnalysisService
from bolsa_infrastructure.database.repositories.technical_analysis_repository import (
    SqlAlchemyTechnicalAnalysisRepository,
)
from bolsa_infrastructure.market_calendar_catalog import (
    runtime_calendar_resolver_optional,
)

router = APIRouter()


def _service(session: AsyncSession) -> TechnicalAnalysisService:
    return TechnicalAnalysisService(
        SqlAlchemyTechnicalAnalysisRepository(session),
        get_ohlcv_repository(session),
        get_instrument_repository(session),
        calendar_manifest_resolver=runtime_calendar_resolver_optional(),
    )


@router.get("/instruments/{instrument_id}/technical-analysis")
async def get_technical_analysis(
    instrument_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    timeframe: Annotated[str, Query()] = "1d",
    reanalyze: Annotated[bool, Query()] = False,
) -> dict[str, Any]:
    """Publica o sigue la ficha. ``reanalyze`` crea una ficha nueva."""
    try:
        payload = await _service(session).get_or_publish(
            instrument_id,
            timeframe=timeframe,
            reanalyze=reanalyze,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Instrumento no encontrado") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}


@router.get("/instruments/{instrument_id}/technical-analysis/diagnosis")
async def get_technical_analysis_diagnosis(
    instrument_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    timeframe: Annotated[str, Query()] = "1d",
    diagnosis_as_of: Annotated[date | None, Query(alias="diagnosisAsOf")] = None,
) -> dict[str, Any]:
    """Diagnóstico ADR-059.1. No modifica la ficha ni promociona mejoras."""
    try:
        payload = await _service(session).diagnose(
            instrument_id,
            timeframe=timeframe,
            diagnosis_as_of=diagnosis_as_of,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Instrumento no encontrado") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}


@router.get("/instruments/{instrument_id}/technical-analysis/outcomes")
async def list_technical_analysis_outcomes(
    instrument_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    timeframe: Annotated[str, Query()] = "1d",
) -> dict[str, Any]:
    """Ledger de desenlaces alimentados. No reescribe publicaciones."""
    try:
        payload = await _service(session).list_outcome_feed(
            instrument_id,
            timeframe=timeframe,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Instrumento no encontrado") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}


@router.post("/technical-analysis/improvements/{proposal_id}/ack")
async def acknowledge_improvement(
    proposal_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Integra una propuesta solo tras ACK humano."""
    try:
        payload = await _service(session).acknowledge(proposal_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Propuesta no encontrada") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}


@router.post("/technical-analysis/improvements/{proposal_id}/veto")
async def veto_improvement(
    proposal_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Veta una propuesta o restaura la versión anterior si ya se había integrado."""
    try:
        payload = await _service(session).veto(proposal_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Propuesta no encontrada") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}


class ProfileRollbackRequest(BaseModel):
    """Solicitud de rollback gobernado a una versión anterior del perfil."""

    targetVersionId: str
    reason: str | None = None


@router.get("/technical-analysis/profile/versions")
async def list_profile_versions(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Historial inmutable de versiones del perfil del motor de análisis."""
    payload = await _service(session).list_profile_versions()
    await session.commit()
    return {"data": payload}


@router.post("/technical-analysis/profile/rollback")
async def rollback_profile(
    body: ProfileRollbackRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Activa una versión anterior del perfil sin borrar el historial."""
    try:
        payload = await _service(session).rollback_profile(
            body.targetVersionId,
            reason=body.reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Versión de perfil no encontrada") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}

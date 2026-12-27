"""API: ficha de análisis técnico (ADR-058). No es una orden."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from bolsa_application.learning_research_service import LearningResearchService
from bolsa_application.technical_analysis_service import TechnicalAnalysisService
from bolsa_infrastructure.database.repositories.learning_research_repository import (
    SqlAlchemyLearningResearchRepository,
)
from bolsa_infrastructure.database.repositories.technical_analysis_repository import (
    SqlAlchemyTechnicalAnalysisRepository,
)
from bolsa_infrastructure.market_calendar_catalog import (
    runtime_calendar_resolver_optional,
)
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_api.api.dependencies import (
    get_db_session,
    get_instrument_repository,
    get_ohlcv_repository,
)
from bolsa_api.auth.request_principal import get_request_principal

router = APIRouter()


def _service(session: AsyncSession) -> TechnicalAnalysisService:
    return TechnicalAnalysisService(
        SqlAlchemyTechnicalAnalysisRepository(session),
        get_ohlcv_repository(session),
        get_instrument_repository(session),
        calendar_manifest_resolver=runtime_calendar_resolver_optional(),
        research=SqlAlchemyLearningResearchRepository(session),
    )


def _research_service(session: AsyncSession) -> LearningResearchService:
    return LearningResearchService(SqlAlchemyLearningResearchRepository(session))


@router.get("/instruments/{instrument_id}/technical-analysis")
async def get_technical_analysis(
    instrument_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    timeframe: Annotated[str, Query()] = "1d",
    reanalyze: Annotated[bool, Query()] = False,
    include_fundamentals: Annotated[bool, Query(alias="includeFundamentals")] = True,
    fundamental_mode: Annotated[
        str, Query(alias="fundamentalMode")
    ] = "complete",
) -> dict[str, Any]:
    """Publica o sigue la ficha. ``reanalyze`` crea una ficha nueva."""
    service = _service(session)
    try:
        payload = await service.get_or_publish(
            instrument_id,
            timeframe=timeframe,
            reanalyze=reanalyze,
            include_fundamentals=include_fundamentals,
            fundamental_mode=fundamental_mode,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Instrumento no encontrado") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await session.commit()
    # ADR-059.2: el planificador se avisa solo después del commit confirmado.
    notifier = getattr(service, "notify_committed", None)
    if callable(notifier):
        notifier(payload)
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
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Veta una propuesta o restaura la versión anterior si ya se había integrado."""
    try:
        payload = await _service(session).veto(
            proposal_id,
            actor=get_request_principal(request),
            reason="human_veto",
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Propuesta no encontrada") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}


@router.get("/technical-analysis/learning/overview")
async def learning_overview(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    corpus_id: Annotated[str | None, Query(alias="corpusId")] = None,
) -> dict[str, Any]:
    """Panel de aprendizaje: cobertura, propuestas y resultado de puertas."""
    try:
        payload = await _research_service(session).overview(corpus_id=corpus_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}


@router.get("/technical-analysis/learning/diagnosis")
async def learning_diagnosis_global(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    diagnosis_as_of: Annotated[date | None, Query(alias="diagnosisAsOf")] = None,
) -> dict[str, Any]:
    """Diagnóstico agregado del ledger vivo; el replay se muestra aparte."""
    payload = await _service(session).global_diagnosis(
        diagnosis_as_of=diagnosis_as_of,
        corpus_kind="live",
    )
    await session.commit()
    return {"data": payload}


@router.get("/technical-analysis/learning/corpora")
async def learning_list_corpora(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    payload = await _research_service(session).list_corpora()
    await session.commit()
    return {"data": payload}


@router.get("/technical-analysis/learning/corpora/{corpus_id}")
async def learning_get_corpus(
    corpus_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    try:
        payload = await _research_service(session).get_corpus(corpus_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Corpus no encontrado") from exc
    await session.commit()
    return {"data": payload}


@router.get("/technical-analysis/learning/corpora/{corpus_id}/diagnosis")
async def learning_corpus_diagnosis(
    corpus_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    diagnosis_as_of: Annotated[date | None, Query(alias="diagnosisAsOf")] = None,
) -> dict[str, Any]:
    try:
        payload = await _research_service(session).build_diagnosis(
            corpus_id,
            diagnosis_as_of=diagnosis_as_of,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Corpus no encontrado") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}


@router.get("/technical-analysis/learning/hypotheses")
async def learning_list_hypotheses(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    corpus_id: Annotated[str | None, Query(alias="corpusId")] = None,
) -> dict[str, Any]:
    payload = await _research_service(session).list_hypotheses(corpus_id=corpus_id)
    await session.commit()
    return {"data": payload}


@router.get("/technical-analysis/learning/experiments")
async def learning_list_experiments(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    hypothesis_id: Annotated[str | None, Query(alias="hypothesisId")] = None,
    corpus_id: Annotated[str | None, Query(alias="corpusId")] = None,
) -> dict[str, Any]:
    payload = await _research_service(session).list_experiments(
        hypothesis_id=hypothesis_id,
        corpus_id=corpus_id,
    )
    await session.commit()
    return {"data": payload}


@router.get("/technical-analysis/learning/experiments/{experiment_id}")
async def learning_get_experiment(
    experiment_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    try:
        payload = await _research_service(session).get_experiment(experiment_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Experimento no encontrado") from exc
    await session.commit()
    return {"data": payload}


@router.get("/technical-analysis/learning/experiments/{experiment_id}/gates")
async def learning_experiment_gates(
    experiment_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Comparación de puertas y motivos de rechazo del experimento."""
    try:
        experiment = await _research_service(session).get_experiment(experiment_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Experimento no encontrado") from exc
    await session.commit()
    return {
        "data": {
            "experimentId": experiment.get("experimentId"),
            "status": experiment.get("status"),
            "decision": experiment.get("decision"),
            "gates": experiment.get("gates"),
            "reasons": experiment.get("reasons") or [],
            "ackEligible": bool(experiment.get("ackEligible")),
            "waitingForAck": bool(experiment.get("waitingForAck")),
            "integratesAutomatically": False,
            "activationAllowed": False,
            "development": {
                "status": (experiment.get("development") or {}).get("status"),
                "gates": (experiment.get("development") or {}).get("gates"),
                "reasons": (experiment.get("development") or {}).get("reasons") or [],
            },
            "holdout": {
                "status": (experiment.get("holdoutEvaluation") or {}).get("status"),
                "gates": (experiment.get("holdoutEvaluation") or {}).get("gates"),
                "reasons": (experiment.get("holdoutEvaluation") or {}).get("reasons") or [],
            },
        }
    }


@router.get("/technical-analysis/learning/holdout/accesses")
async def learning_holdout_accesses(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    corpus_id: Annotated[str | None, Query(alias="corpusId")] = None,
) -> dict[str, Any]:
    payload = await _research_service(session).list_holdout_accesses(corpus_id=corpus_id)
    await session.commit()
    return {"data": payload}


@router.post("/technical-analysis/learning/experiments/{experiment_id}/ack")
async def learning_ack_experiment(
    experiment_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """ACK humano de un experimento validado; crea versión inmutable."""
    try:
        payload = await _service(session).acknowledge(experiment_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Experimento no encontrado") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}


@router.post("/technical-analysis/learning/experiments/{experiment_id}/veto")
async def learning_veto_experiment(
    experiment_id: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    try:
        payload = await _service(session).veto(
            experiment_id,
            actor=get_request_principal(request),
            reason="human_veto",
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Experimento no encontrado") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}


class ProfileRollbackRequest(BaseModel):
    """Solicitud de rollback gobernado a una versión anterior del perfil."""

    fromVersionId: str
    targetVersionId: str
    reason: str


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
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Recupera una versión promovida anterior con auditoría (no es promoción)."""
    try:
        payload = await _service(session).rollback_profile(
            body.fromVersionId,
            body.targetVersionId,
            actor=get_request_principal(request),
            reason=body.reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Versión de perfil no encontrada") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return {"data": payload}

"""Contrato HTTP de la ficha de análisis técnico (ADR-058).

El endpoint devuelve siempre ``{"data": { ... }}`` con ``publication`` como
objeto (incluido el estado ``unmeasured``). ``{"data": []}`` no forma parte del
contrato: es el fallback de los mocks E2E cuando no conocen la ruta.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from bolsa_api.api.dependencies import get_db_session
from bolsa_api.api.v1.routes import instrument_technical_analysis as route

pytestmark = pytest.mark.asyncio


class _Session:
    commits = 0

    async def commit(self) -> None:
        type(self).commits += 1


class _StubService:
    def __init__(self, payload: dict[str, Any] | Exception) -> None:
        self._payload = payload
        self.calls: list[dict[str, Any]] = []

    async def get_or_publish(
        self,
        instrument_id: str,
        *,
        timeframe: str = "1d",
        reanalyze: bool = False,
        include_fundamentals: bool = True,
        fundamental_mode: str = "complete",
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "instrument_id": instrument_id,
                "timeframe": timeframe,
                "reanalyze": reanalyze,
                "include_fundamentals": include_fundamentals,
                "fundamental_mode": fundamental_mode,
            }
        )
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


@pytest.fixture
def app() -> FastAPI:
    application = FastAPI()
    application.include_router(route.router, prefix="/api")

    async def _session() -> Any:
        yield _Session()

    application.dependency_overrides[get_db_session] = _session
    return application


@pytest.fixture
def client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _payload(status: str, publication: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "ta-1",
        "instrumentId": "i1",
        "timeframe": "1d",
        "asOfBarDate": "2026-12-20",
        "engineVersion": "analysis_engine_v1",
        "status": status,
        "publication": publication,
        "outcome": None,
        "news": {"gap": "Sin noticias todavía.", "items": []},
        "improvement": None,
        "scorecard": {"closedOperable": 0, "hitRate": None},
        "scorecardSegmented": None,
        "activeThresholds": {"bullishMinPct": 60.0, "bearishMaxPct": 40.0},
    }


def _stub(monkeypatch: pytest.MonkeyPatch, service: _StubService) -> None:
    monkeypatch.setattr(route, "_service", lambda _session: service)


async def test_technical_analysis_measured_contract_is_data_object(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    _Session.commits = 0
    service = _StubService(
        _payload(
            "threshold_held",
            {
                "measured": True,
                "direction": "bullish",
                "mediasMovilesPct": 66.7,
                "indicadoresTecnicosPct": 60.0,
                "statusLabel": "UMBRAL CONSERVADO",
                "gaps": [],
            },
        )
    )
    _stub(monkeypatch, service)

    response = await client.get("/api/instruments/i1/technical-analysis?timeframe=1d")

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["data"], dict)
    assert not isinstance(body["data"], list)
    assert body["data"]["status"] == "threshold_held"
    assert isinstance(body["data"]["publication"], dict)
    assert body["data"]["publication"]["direction"] == "bullish"
    assert service.calls == [
        {
            "instrument_id": "i1",
            "timeframe": "1d",
            "reanalyze": False,
            "include_fundamentals": True,
            "fundamental_mode": "complete",
        }
    ]
    assert _Session.commits == 1


async def test_technical_analysis_unmeasured_keeps_publication_object(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    service = _StubService(
        _payload(
            "unmeasured",
            {
                "measured": False,
                "status": None,
                "statusLabel": None,
                "windowBars": 20,
                "gaps": ["Sin análisis todavía: faltan barras cerradas."],
            },
        )
    )
    _stub(monkeypatch, service)

    response = await client.get("/api/instruments/i1/technical-analysis?timeframe=1wk")

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["data"], dict)
    assert body["data"]["status"] == "unmeasured"
    assert isinstance(body["data"]["publication"], dict)
    assert body["data"]["publication"]["gaps"] == [
        "Sin análisis todavía: faltan barras cerradas."
    ]
    assert service.calls == [
        {
            "instrument_id": "i1",
            "timeframe": "1wk",
            "reanalyze": False,
            "include_fundamentals": True,
            "fundamental_mode": "complete",
        }
    ]


async def test_technical_analysis_reanalyze_query_reaches_service(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    service = _StubService(_payload("neutral", {"measured": True, "direction": "neutral"}))
    _stub(monkeypatch, service)

    response = await client.get(
        "/api/instruments/i1/technical-analysis?timeframe=1d&reanalyze=true"
    )

    assert response.status_code == 200
    assert service.calls == [
        {
            "instrument_id": "i1",
            "timeframe": "1d",
            "reanalyze": True,
            "include_fundamentals": True,
            "fundamental_mode": "complete",
        }
    ]


async def test_technical_analysis_missing_instrument_returns_404(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    _stub(monkeypatch, _StubService(KeyError("i-missing")))

    response = await client.get("/api/instruments/i-missing/technical-analysis")

    assert response.status_code == 404
    assert response.json()["detail"] == "Instrumento no encontrado"


async def test_technical_analysis_invalid_timeframe_returns_422(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    _stub(monkeypatch, _StubService(ValueError("La ficha solo se publica en diario o semanal.")))

    response = await client.get("/api/instruments/i1/technical-analysis?timeframe=1h")

    assert response.status_code == 422
    assert response.json()["detail"] == "La ficha solo se publica en diario o semanal."


class _GovernanceStub:
    def __init__(self, outcome: dict[str, Any] | Exception | None = None) -> None:
        self._outcome = outcome
        self.calls: list[dict[str, Any]] = []

    async def rollback_profile(
        self,
        from_version_id: str,
        target_version_id: str,
        *,
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "from": from_version_id,
                "target": target_version_id,
                "actor": actor,
                "reason": reason,
            }
        )
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome or {"versionId": target_version_id}

    async def veto(
        self,
        proposal_or_experiment_id: str,
        *,
        actor: str,
        reason: str,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "id": proposal_or_experiment_id,
                "actor": actor,
                "reason": reason,
            }
        )
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome or {"id": proposal_or_experiment_id}


async def test_profile_rollback_requires_from_target_and_reason(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    service = _GovernanceStub()
    _stub(monkeypatch, service)  # type: ignore[arg-type]

    response = await client.post(
        "/api/technical-analysis/profile/rollback",
        json={"targetVersionId": "pv-1", "reason": "manual"},
    )

    assert response.status_code == 422
    assert service.calls == []


async def test_profile_rollback_passes_principal_actor_and_commits(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    _Session.commits = 0
    service = _GovernanceStub({"versionId": "pv-1"})
    _stub(monkeypatch, service)  # type: ignore[arg-type]
    monkeypatch.setattr(route, "get_request_principal", lambda _request: "auditor-jwt")

    response = await client.post(
        "/api/technical-analysis/profile/rollback",
        json={
            "fromVersionId": "pv-3",
            "targetVersionId": "pv-1",
            "reason": "restaurar version estable",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"data": {"versionId": "pv-1"}}
    assert service.calls == [
        {
            "from": "pv-3",
            "target": "pv-1",
            "actor": "auditor-jwt",
            "reason": "restaurar version estable",
        }
    ]
    assert _Session.commits == 1


async def test_profile_rollback_maps_value_error_to_409_and_key_error_to_404(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    _stub(
        monkeypatch,
        _GovernanceStub(ValueError("La versión destino no es antepasada.")),  # type: ignore[arg-type]
    )
    response = await client.post(
        "/api/technical-analysis/profile/rollback",
        json={"fromVersionId": "pv-3", "targetVersionId": "pv-x", "reason": "r"},
    )
    assert response.status_code == 409
    assert "antepasada" in response.json()["detail"]

    _stub(monkeypatch, _GovernanceStub(KeyError("pv-missing")))  # type: ignore[arg-type]
    response = await client.post(
        "/api/technical-analysis/profile/rollback",
        json={"fromVersionId": "pv-3", "targetVersionId": "pv-missing", "reason": "r"},
    )
    assert response.status_code == 404


async def test_veto_routes_pass_principal_actor_with_explicit_reason(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    service = _GovernanceStub({"status": "vetoed"})
    _stub(monkeypatch, service)  # type: ignore[arg-type]
    monkeypatch.setattr(route, "get_request_principal", lambda _request: "operador-1")

    response = await client.post(
        "/api/technical-analysis/learning/experiments/exp-1/veto"
    )

    assert response.status_code == 200
    assert service.calls == [
        {"id": "exp-1", "actor": "operador-1", "reason": "human_veto"}
    ]

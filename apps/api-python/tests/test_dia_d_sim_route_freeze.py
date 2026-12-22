"""S4.2 — POST congela política activa / saved en el payload al encolar."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

import bolsa_api.api.v1.routes.dia_d_sim as route
from bolsa_application.portfolio_auto_policy import PortfolioAutoPolicy
from bolsa_domain.entities.dia_d_sim_run import SIM_RUN_STATUS_QUEUED, DiaDSimRun


@pytest.fixture(autouse=True)
def _dia_d_worker_available(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        route,
        "dia_d_sim_worker_status",
        lambda: {"canProcess": True, "reason": "ok"},
    )


@pytest.mark.asyncio
async def test_create_freezes_active_policy_into_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    async def _scope(*_a: Any, **_k: Any) -> str:
        return "acc-1"

    class _Store:
        def __init__(self, _session: Any) -> None:
            pass

        async def load(self, account_id: str) -> PortfolioAutoPolicy:
            return PortfolioAutoPolicy(
                account_id=account_id,
                enabled=True,
                max_risk_per_trade_pct=2.0,
                armed_at="2026-01-01T00:00:00Z",
                updated_at="2026-01-02T00:00:00Z",
                actor="ops",
                version=3,
            )

    class _Enqueue:
        def __init__(self, _repo: Any) -> None:
            pass

        async def execute_with_outcome(
            self, *, account_id: str, payload: dict[str, Any]
        ) -> Any:
            captured["account_id"] = account_id
            captured["payload"] = dict(payload)
            run = DiaDSimRun(
                id="run-1",
                account_id=account_id,
                status=SIM_RUN_STATUS_QUEUED,
                payload=dict(payload),
            )
            return SimpleNamespace(run=run, created=True)

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _Store,
    )
    monkeypatch.setattr(route, "EnqueueDiaDSimRun", _Enqueue)
    monkeypatch.setattr(route, "SqlAlchemyDiaDSimRunRepository", lambda _s: object())

    body = route.DiaDSimRunCreateDto(
        t0="2026-01-01",
        t1="2026-01-10",
        universe=["AAA"],
        mode="A",
    )
    session = MagicMock()
    session.commit = AsyncMock()
    dto = await route.create_dia_d_sim_run(
        body,
        request=MagicMock(),
        session=session,
        account_id="acc-1",
    )
    assert dto.created is True
    policy = captured["payload"]["policy"]
    assert policy["enabled"] is True
    assert policy["maxRiskPerTradePct"] == 2.0
    for key in (
        "accountId",
        "isDefault",
        "version",
        "armedAt",
        "updatedAt",
        "actor",
    ):
        assert key not in policy


@pytest.mark.asyncio
async def test_create_freezes_saved_policy_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    async def _scope(*_a: Any, **_k: Any) -> str:
        return "acc-1"

    class _SavedStore:
        def __init__(self, _session: Any) -> None:
            pass

        async def get(self, account_id: str, saved_id: str) -> Any:
            assert account_id == "acc-1"
            assert saved_id == "saved-9"
            return SimpleNamespace(
                payload={
                    "enabled": True,
                    "maxRiskPerTradePct": 1.25,
                    "actor": "should-strip",
                    "version": 99,
                }
            )

    class _Enqueue:
        def __init__(self, _repo: Any) -> None:
            pass

        async def execute_with_outcome(
            self, *, account_id: str, payload: dict[str, Any]
        ) -> Any:
            captured["payload"] = dict(payload)
            run = DiaDSimRun(
                id="run-2",
                account_id=account_id,
                status=SIM_RUN_STATUS_QUEUED,
                payload=dict(payload),
            )
            return SimpleNamespace(run=run, created=True)

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy_saved.PostgresSavedPortfolioAutoPolicyStore",
        _SavedStore,
    )
    monkeypatch.setattr(route, "EnqueueDiaDSimRun", _Enqueue)
    monkeypatch.setattr(route, "SqlAlchemyDiaDSimRunRepository", lambda _s: object())

    body = route.DiaDSimRunCreateDto(
        t0="2026-01-01",
        t1="2026-01-10",
        universe=["AAA"],
        savedPolicyId="saved-9",
    )
    session = MagicMock()
    session.commit = AsyncMock()
    await route.create_dia_d_sim_run(
        body,
        request=MagicMock(),
        session=session,
        account_id="acc-1",
    )
    assert captured["payload"]["savedPolicyId"] == "saved-9"
    policy = captured["payload"]["policy"]
    assert policy["enabled"] is True
    assert policy["maxRiskPerTradePct"] == 1.25
    assert "actor" not in policy
    assert "version" not in policy


@pytest.mark.asyncio
async def test_create_keeps_inline_study_policy_and_does_not_touch_stores(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    async def _scope(*_a: Any, **_k: Any) -> str:
        return "acc-1"

    class _ForbiddenStore:
        def __init__(self, *_session: Any) -> None:
            raise AssertionError("no debe leer ni mutar la política de cuenta")

    class _ForbiddenSavedStore:
        def __init__(self, *_session: Any) -> None:
            raise AssertionError("no debe leer políticas guardadas")

    class _Enqueue:
        def __init__(self, _repo: Any) -> None:
            pass

        async def execute_with_outcome(
            self, *, account_id: str, payload: dict[str, Any]
        ) -> Any:
            captured["payload"] = dict(payload)
            run = DiaDSimRun(
                id="run-study",
                account_id=account_id,
                status=SIM_RUN_STATUS_QUEUED,
                payload=dict(payload),
            )
            return SimpleNamespace(run=run, created=True)

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _ForbiddenStore,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy_saved.PostgresSavedPortfolioAutoPolicyStore",
        _ForbiddenSavedStore,
    )
    monkeypatch.setattr(route, "EnqueueDiaDSimRun", _Enqueue)
    monkeypatch.setattr(route, "SqlAlchemyDiaDSimRunRepository", lambda _s: object())

    async def _preflight_ok(*_a: Any, **_k: Any) -> dict[str, Any]:
        return {"ok": True, "t0": "2021-12-21", "gaps": [], "blockingGaps": [], "gapMessages": []}

    monkeypatch.setattr(
        "bolsa_api.services.dia_d_sim_pit_preflight.collect_pit_preflight_report",
        _preflight_ok,
    )

    inline_policy = {
        "enabled": True,
        "buyNotionalMax": 100000.0,
        "maxPositionPct": 100.0,
        "maxSingleNamePct": 100.0,
        "riskBudgetPct": 10.0,
        "maxRiskPerTradePct": 10.0,
        "maxOpenPositions": 1,
        "cashReserveMin": 0.0,
        "accountId": "should-strip",
        "version": 99,
    }
    body = route.DiaDSimRunCreateDto(
        t0="2021-12-21",
        t1="2026-12-21",
        universe=["BBVA"],
        valueSymbol="BBVA",
        mode="A",
        policy=inline_policy,
    )
    session = MagicMock()
    session.commit = AsyncMock()
    await route.create_dia_d_sim_run(
        body,
        request=MagicMock(),
        session=session,
        account_id="acc-1",
    )
    policy = captured["payload"]["policy"]
    assert policy["enabled"] is True
    assert policy["buyNotionalMax"] == 100000.0
    assert policy["maxPositionPct"] == 100.0
    assert policy["maxOpenPositions"] == 1
    for key in ("accountId", "version", "isDefault", "armedAt", "updatedAt", "actor"):
        assert key not in policy
    assert "savedPolicyId" not in captured["payload"]

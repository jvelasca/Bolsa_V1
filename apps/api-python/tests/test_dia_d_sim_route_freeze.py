"""S4.2 — POST congela política activa / saved en el payload al encolar."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

import bolsa_api.api.v1.routes.dia_d_sim as route
from bolsa_application.portfolio_auto_policy import PortfolioAutoPolicy
from bolsa_domain.entities.dia_d_sim_run import SIM_RUN_STATUS_QUEUED, DiaDSimRun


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

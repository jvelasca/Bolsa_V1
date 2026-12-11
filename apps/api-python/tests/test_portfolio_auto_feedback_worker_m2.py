"""M2: worker no toma FOR UPDATE si ``__portfolio__`` no está congelado."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_api.background.auto_simulation_worker import AutoSimulationWorker
from bolsa_application.portfolio_auto_feedback import PortfolioFeedbackState


@pytest.mark.asyncio
async def test_worker_auto_unfreeze_skips_lock_when_not_frozen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker = object.__new__(AutoSimulationWorker)
    worker._account_id = "acc-m2"
    session = SimpleNamespace()
    store = SimpleNamespace(session=session, _autocommit=True)
    worker._portfolio_auto_policy_store = store

    called: list[str] = []

    async def _load(*_a: Any, **_k: Any) -> PortfolioFeedbackState:
        called.append("load")
        raise AssertionError("M2: must not load with FOR UPDATE when not frozen")

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load,
    )

    await worker._v2_maybe_auto_unfreeze_portfolio(
        portfolio_policy=SimpleNamespace(),
        portfolio_feedback=PortfolioFeedbackState(buy_frozen={"st-1"}),
        snapshot=SimpleNamespace(cash=10_000.0, positions=()),
    )
    assert called == []


@pytest.mark.asyncio
async def test_worker_auto_unfreeze_locks_when_portfolio_frozen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker = object.__new__(AutoSimulationWorker)
    worker._account_id = "acc-m2"
    session = SimpleNamespace(commit=lambda: None)

    async def _commit() -> None:
        return None

    session.commit = _commit  # type: ignore[method-assign]
    store = SimpleNamespace(session=session, _autocommit=True)
    worker._portfolio_auto_policy_store = store

    loads: list[bool] = []

    async def _fake_load(
        sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        loads.append(for_update)
        return PortfolioFeedbackState(buy_frozen={"__portfolio__"})

    async def _fake_unfreeze(**_k: Any) -> list[Any]:
        return []

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _fake_load,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.maybe_auto_unfreeze_portfolio",
        _fake_unfreeze,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.measure_portfolio_gross",
        lambda _p: 0.0,
    )

    await worker._v2_maybe_auto_unfreeze_portfolio(
        portfolio_policy=SimpleNamespace(
            cash_reserve_min=0.0, portfolio_gross_max=None
        ),
        portfolio_feedback=PortfolioFeedbackState(buy_frozen={"__portfolio__"}),
        snapshot=SimpleNamespace(cash=10_000.0, positions=()),
    )
    assert loads == [True]

"""M2: worker no toma FOR UPDATE si ``__portfolio__`` no está congelado.

Track A (2b): productor self-eval — skip lock sin transición, freeze+assign,
fail-soft sin assign, idempotencia governed.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_api.background.auto_simulation_worker import AutoSimulationWorker
from bolsa_application.portfolio_auto_feedback import (
    EmitFeedbackResult,
    FeedbackAction,
    PortfolioFeedbackState,
)
from bolsa_application.portfolio_auto_policy import policy_from_dict


def _worker_with_store(*, account_id: str = "acc-m2") -> tuple[Any, Any]:
    worker = object.__new__(AutoSimulationWorker)
    worker._account_id = account_id
    worker._v2_self_eval_advisory_emitted = set()
    worker._v2_bar_self_eval_rows = None

    async def _commit() -> None:
        return None

    session = SimpleNamespace()
    session.commit = _commit  # type: ignore[method-assign]
    session.rollback = _commit  # type: ignore[method-assign]
    store = SimpleNamespace(session=session, _autocommit=True)
    worker._portfolio_auto_policy_store = store
    return worker, session


def _unhealthy_row(version: str = "sv-1") -> SimpleNamespace:
    return SimpleNamespace(
        strategy_version=version,
        decisive=True,
        expectancy_currency=-1.0,
        profit_factor=0.5,
    )


def _recovered_row(version: str = "sv-1") -> SimpleNamespace:
    return SimpleNamespace(
        strategy_version=version,
        decisive=True,
        expectancy_currency=2.0,
        profit_factor=1.2,
    )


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


@pytest.mark.asyncio
async def test_worker_self_eval_skips_lock_when_no_transition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker, _session = _worker_with_store()
    worker._v2_bar_self_eval_rows = (_unhealthy_row("sv-1"),)
    # Ya congelada ⇒ should_emit_negative False; no recovered (sigue unhealthy).
    feedback = PortfolioFeedbackState(buy_frozen={"sv-1"})
    policy = policy_from_dict("acc-m2", {"enabled": True, "feedbackMode": "governed"})

    called: list[str] = []

    async def _load(*_a: Any, **_k: Any) -> PortfolioFeedbackState:
        called.append("load")
        raise AssertionError("must not FOR UPDATE without transition")

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load,
    )

    await worker._v2_maybe_self_eval_feedback(policy, feedback, adaptive=None)
    assert called == []


@pytest.mark.asyncio
async def test_worker_self_eval_negative_locks_persists_and_assigns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker, _session = _worker_with_store()
    worker._v2_bar_self_eval_rows = (_unhealthy_row("sv-neg"),)
    feedback = PortfolioFeedbackState()
    policy = policy_from_dict("acc-m2", {"enabled": True, "feedbackMode": "governed"})

    loads: list[bool] = []
    emits: list[str] = []

    async def _fake_load(
        sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        loads.append(for_update)
        return PortfolioFeedbackState()

    async def _fake_emit(
        sess: Any,
        *,
        account_id: str,
        policy: Any,
        signal: Any,
        state: PortfolioFeedbackState | None = None,
        persist: bool = True,
        **_k: Any,
    ) -> EmitFeedbackResult:
        assert state is not None
        emits.append(signal.kind)
        state.buy_frozen.add(str(signal.instrument_id))
        return EmitFeedbackResult(
            actions=[
                FeedbackAction(
                    "buy_freeze", True, "self_eval_negative", signal.instrument_id
                )
            ],
            state=state,
        )

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _fake_load,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.emit_feedback_for_account",
        _fake_emit,
    )

    await worker._v2_maybe_self_eval_feedback(policy, feedback, adaptive=None)
    assert loads == [True]
    assert emits == ["self_eval_negative"]
    assert "sv-neg" in feedback.buy_frozen


@pytest.mark.asyncio
async def test_worker_self_eval_fail_soft_no_assign_on_persist_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker, session = _worker_with_store()
    worker._v2_bar_self_eval_rows = (_unhealthy_row("sv-fail"),)
    feedback = PortfolioFeedbackState()
    policy = policy_from_dict("acc-m2", {"enabled": True, "feedbackMode": "governed"})
    rollbacks: list[str] = []

    async def _rollback() -> None:
        rollbacks.append("rollback")

    session.rollback = _rollback  # type: ignore[method-assign]

    async def _fake_load(
        sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        return PortfolioFeedbackState()

    async def _fake_emit(*_a: Any, **_k: Any) -> EmitFeedbackResult:
        raise RuntimeError("persist boom")

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _fake_load,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.emit_feedback_for_account",
        _fake_emit,
    )

    await worker._v2_maybe_self_eval_feedback(policy, feedback, adaptive=None)
    assert feedback.buy_frozen == set()
    assert rollbacks == ["rollback"]


@pytest.mark.asyncio
async def test_worker_self_eval_second_tick_idempotent_governed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker, _session = _worker_with_store()
    worker._v2_bar_self_eval_rows = (_unhealthy_row("sv-id"),)
    policy = policy_from_dict("acc-m2", {"enabled": True, "feedbackMode": "governed"})
    feedback = PortfolioFeedbackState()

    loads: list[bool] = []
    emits: list[str] = []

    async def _fake_load(
        sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        loads.append(for_update)
        # Espejo del estado del tick tras el primer assign (idempotencia bajo lock).
        return feedback.copy()

    async def _fake_emit(
        sess: Any,
        *,
        account_id: str,
        policy: Any,
        signal: Any,
        state: PortfolioFeedbackState | None = None,
        persist: bool = True,
        **_k: Any,
    ) -> EmitFeedbackResult:
        assert state is not None
        emits.append(signal.kind)
        state.buy_frozen.add(str(signal.instrument_id))
        return EmitFeedbackResult(
            actions=[
                FeedbackAction(
                    "buy_freeze", True, "self_eval_negative", signal.instrument_id
                )
            ],
            state=state,
        )

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _fake_load,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.emit_feedback_for_account",
        _fake_emit,
    )

    await worker._v2_maybe_self_eval_feedback(policy, feedback, adaptive=None)
    assert emits == ["self_eval_negative"]
    assert loads == [True]
    assert "sv-id" in feedback.buy_frozen

    await worker._v2_maybe_self_eval_feedback(policy, feedback, adaptive=None)
    assert emits == ["self_eval_negative"]
    assert loads == [True]


@pytest.mark.asyncio
async def test_worker_self_eval_recovered_unfreezes_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker, _session = _worker_with_store()
    worker._v2_bar_self_eval_rows = (_recovered_row("sv-ok"),)
    feedback = PortfolioFeedbackState(buy_frozen={"sv-ok"})
    policy = policy_from_dict("acc-m2", {"enabled": True, "feedbackMode": "governed"})

    async def _fake_load(
        sess: Any, *, account_id: str, for_update: bool = False, **_k: Any
    ) -> PortfolioFeedbackState:
        return PortfolioFeedbackState(buy_frozen={"sv-ok"})

    async def _fake_emit(
        sess: Any,
        *,
        account_id: str,
        policy: Any,
        signal: Any,
        state: PortfolioFeedbackState | None = None,
        persist: bool = True,
        **_k: Any,
    ) -> EmitFeedbackResult:
        assert state is not None
        assert signal.kind == "self_eval_recovered"
        state.buy_frozen.discard(str(signal.instrument_id))
        return EmitFeedbackResult(
            actions=[
                FeedbackAction(
                    "buy_unfreeze", True, "self_eval_recovered", signal.instrument_id
                )
            ],
            state=state,
        )

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _fake_load,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.emit_feedback_for_account",
        _fake_emit,
    )

    await worker._v2_maybe_self_eval_feedback(policy, feedback, adaptive=None)
    assert "sv-ok" not in feedback.buy_frozen

"""Bucle de realimentación gobernado (sello C)."""

from __future__ import annotations

import pytest

from bolsa_application.auto_adopt_mandate import InMemoryMandateMutator, TopSlotCandidate
from bolsa_application.portfolio_auto_feedback import (
    FeedbackAuditLog,
    FeedbackSignalEvent,
    PortfolioFeedbackState,
    apply_feedback_signal,
    entry_is_buy_frozen,
    is_buy_frozen,
    rehydrate_feedback_state,
)
from bolsa_application.portfolio_auto_policy import policy_from_dict


@pytest.mark.asyncio
async def test_feedback_off_is_noop() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "off"})
    actions = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(kind="vigilance_degraded", instrument_id="i1"),
        state=PortfolioFeedbackState(),
        audit=FeedbackAuditLog(),
    )
    assert actions[0].kind == "noop"
    assert actions[0].applied is False


@pytest.mark.asyncio
async def test_governed_refuted_reweights_and_can_rotate() -> None:
    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "feedbackMode": "governed",
            "autoRotateOnDegrade": True,
            "requireLabValidated": True,
        },
    )
    state = PortfolioFeedbackState()
    mutator = InMemoryMandateMutator()
    # Pre-adopt old strategy
    from bolsa_application.auto_adopt_mandate import auto_adopt_top_mandate

    await auto_adopt_top_mandate(
        account_id="acc",
        slot=TopSlotCandidate(
            instrument_id="i1",
            strategy_definition_id="st-old",
            strategy_label="old",
            rank=1,
            evidence_level="lab_validated",
        ),
        policy=policy,
        mutator=mutator,
        kill_switch=False,
    )
    actions = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="dia_d_refuted",
            instrument_id="i1",
            strategy_definition_id="st-old",
            evidence_count=5,
            top_slot=TopSlotCandidate(
                instrument_id="i1",
                strategy_definition_id="st-new",
                strategy_label="new",
                rank=1,
                evidence_level="lab_validated",
            ),
        ),
        state=state,
        audit=FeedbackAuditLog(),
        mutator=mutator,
    )
    kinds = {a.kind for a in actions}
    assert "reweight_down" in kinds
    assert state.weight_for("st-old") < 1.0


@pytest.mark.asyncio
async def test_self_eval_negative_freezes_buys() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    state = PortfolioFeedbackState()
    await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="self_eval_negative",
            instrument_id="i1",
            strategy_definition_id="st-1",
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert is_buy_frozen(state, "st-1") is True


@pytest.mark.asyncio
async def test_confirmed_below_threshold_noop() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    actions = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="dia_d_confirmed",
            instrument_id="i1",
            strategy_definition_id="st-1",
            evidence_count=1,
        ),
        state=PortfolioFeedbackState(),
        audit=FeedbackAuditLog(),
    )
    assert actions[0].kind == "noop"


def test_rehydrate_folds_freeze_weights_and_relab() -> None:
    state = rehydrate_feedback_state(
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "relab",
                "applied": True,
                "signal": "vigilance_degraded",
                "instrumentId": "i1",
                "strategyDefinitionId": None,
                "payload": {},
            },
            {
                "id": "e2",
                "createdAt": "2026-01-01T11:00:00+00:00",
                "action": "reweight_down",
                "applied": True,
                "signal": "dia_d_refuted",
                "instrumentId": "i1",
                "strategyDefinitionId": "st-1",
                "payload": {"weightMultiplier": 0.85},
            },
            {
                "id": "e3",
                "createdAt": "2026-01-01T12:00:00+00:00",
                "action": "buy_freeze",
                "applied": True,
                "signal": "self_eval_negative",
                "instrumentId": "i1",
                "strategyDefinitionId": "st-1",
                "payload": {},
            },
            {
                "id": "e4",
                "createdAt": "2026-01-01T09:00:00+00:00",
                "action": "buy_freeze",
                "applied": False,
                "signal": "self_eval_negative",
                "instrumentId": "i2",
                "strategyDefinitionId": "st-skip",
                "payload": {},
            },
            {
                "id": "e5",
                "createdAt": "2026-01-01T13:00:00+00:00",
                "action": "buy_freeze",
                "applied": True,
                "signal": "cash_below_reserve",
                "instrumentId": "i3",
                "strategyDefinitionId": None,
                "payload": {},
            },
        ]
    )
    assert "i1" in state.pending_relab
    assert state.weight_for("st-1") == pytest.approx(0.85)
    assert is_buy_frozen(state, "st-1") is True
    assert is_buy_frozen(state, "st-skip") is True  # portfolio freeze
    assert entry_is_buy_frozen(state, strategy_id="other", instrument_id="x") is True
    assert "st-skip" not in state.buy_frozen


def test_rehydrate_empty_is_identity() -> None:
    state = rehydrate_feedback_state([])
    assert state.weights == {}
    assert state.buy_frozen == set()
    assert state.pending_relab == set()
    assert state.weight_for("any") == 1.0


@pytest.mark.asyncio
async def test_cash_restored_unfreezes_portfolio() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    state = PortfolioFeedbackState(buy_frozen={"__portfolio__", "st-1"})
    actions = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(kind="cash_restored", instrument_id="__portfolio__"),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert actions[0].kind == "buy_unfreeze"
    assert actions[0].applied is True
    assert "__portfolio__" not in state.buy_frozen
    assert "st-1" in state.buy_frozen


@pytest.mark.asyncio
async def test_self_eval_recovered_unfreezes_strategy_keys() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    state = PortfolioFeedbackState()
    await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="self_eval_negative",
            instrument_id="i1",
            strategy_definition_id="def-1",
            strategy_version="v42",
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert "def-1" in state.buy_frozen
    assert "v42" in state.buy_frozen
    await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="self_eval_recovered",
            instrument_id="i1",
            strategy_definition_id="def-1",
            strategy_version="v42",
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert "def-1" not in state.buy_frozen
    assert "v42" not in state.buy_frozen


@pytest.mark.asyncio
async def test_maybe_auto_unfreeze_when_limits_ok() -> None:
    from bolsa_application.portfolio_auto_feedback import maybe_auto_unfreeze_portfolio

    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "feedbackMode": "governed",
            "cashReserveMin": 1_000.0,
            "portfolioGrossMax": 50_000.0,
        },
    )
    state = PortfolioFeedbackState(buy_frozen={"__portfolio__"})
    actions = await maybe_auto_unfreeze_portfolio(
        policy=policy,
        state=state,
        audit=FeedbackAuditLog(),
        cash=5_000.0,
        portfolio_gross=10_000.0,
    )
    assert actions and actions[0].applied
    assert "__portfolio__" not in state.buy_frozen


@pytest.mark.asyncio
async def test_maybe_auto_unfreeze_keeps_freeze_when_cash_low() -> None:
    from bolsa_application.portfolio_auto_feedback import maybe_auto_unfreeze_portfolio

    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "feedbackMode": "governed",
            "cashReserveMin": 10_000.0,
            "portfolioGrossMax": 50_000.0,
        },
    )
    state = PortfolioFeedbackState(buy_frozen={"__portfolio__"})
    actions = await maybe_auto_unfreeze_portfolio(
        policy=policy,
        state=state,
        audit=FeedbackAuditLog(),
        cash=500.0,
        portfolio_gross=1_000.0,
    )
    assert actions == []
    assert "__portfolio__" in state.buy_frozen


def test_rehydrate_buy_unfreeze_and_dual_version_keys() -> None:
    state = rehydrate_feedback_state(
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "buy_freeze",
                "applied": True,
                "signal": "self_eval_negative",
                "instrumentId": "i1",
                "strategyDefinitionId": "def-1",
                "payload": {"strategyVersion": "v42"},
            },
            {
                "id": "e2",
                "createdAt": "2026-01-01T11:00:00+00:00",
                "action": "buy_freeze",
                "applied": True,
                "signal": "cash_below_reserve",
                "instrumentId": "i1",
                "strategyDefinitionId": None,
                "payload": {},
            },
            {
                "id": "e3",
                "createdAt": "2026-01-01T12:00:00+00:00",
                "action": "buy_unfreeze",
                "applied": True,
                "signal": "portfolio_limits_ok",
                "instrumentId": "__portfolio__",
                "strategyDefinitionId": None,
                "payload": {},
            },
            {
                "id": "e4",
                "createdAt": "2026-01-01T13:00:00+00:00",
                "action": "buy_unfreeze",
                "applied": True,
                "signal": "self_eval_recovered",
                "instrumentId": "i1",
                "strategyDefinitionId": "def-1",
                "payload": {"strategyVersion": "v42"},
            },
        ]
    )
    assert "__portfolio__" not in state.buy_frozen
    assert "def-1" not in state.buy_frozen
    assert "v42" not in state.buy_frozen


def test_entry_is_buy_frozen_matches_definition_or_version() -> None:
    state = PortfolioFeedbackState(buy_frozen={"def-uuid"})
    assert (
        entry_is_buy_frozen(
            state,
            strategy_definition_id="def-uuid",
            strategy_version="v42",
        )
        is True
    )
    assert (
        entry_is_buy_frozen(
            state,
            strategy_definition_id=None,
            strategy_version="v42",
        )
        is False
    )
    state2 = PortfolioFeedbackState(buy_frozen={"v42"})
    assert (
        entry_is_buy_frozen(
            state2,
            strategy_definition_id="def-uuid",
            strategy_version="v42",
        )
        is True
    )


def test_snapshot_roundtrip() -> None:
    state = PortfolioFeedbackState(
        buy_frozen={"st-1", "__portfolio__"},
        weights={"st-1": 0.7},
        pending_relab={"i1"},
    )
    restored = PortfolioFeedbackState.from_snapshot(state.to_snapshot())
    assert restored.buy_frozen == state.buy_frozen
    assert restored.weights == state.weights
    assert restored.pending_relab == state.pending_relab

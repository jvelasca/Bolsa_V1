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

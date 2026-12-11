"""Auto-adopción / rotación de mandatos (sello B)."""

from __future__ import annotations

import pytest

from bolsa_application.auto_adopt_mandate import (
    InMemoryMandateMutator,
    TopSlotCandidate,
    auto_adopt_top_mandate,
)
from bolsa_application.portfolio_auto_policy import policy_from_dict


@pytest.mark.asyncio
async def test_auto_adopt_requires_enabled_policy() -> None:
    policy = policy_from_dict("acc", {"enabled": False})
    slot = TopSlotCandidate(
        instrument_id="inst-1",
        strategy_definition_id="st-1",
        strategy_label="SMA",
        rank=1,
        evidence_level="lab_validated",
    )
    result = await auto_adopt_top_mandate(
        account_id="acc",
        slot=slot,
        policy=policy,
        mutator=InMemoryMandateMutator(),
        kill_switch=False,
    )
    assert result.applied is False
    assert result.reason == "policy_disabled"


@pytest.mark.asyncio
async def test_auto_adopt_opens_tenure_when_lab_validated() -> None:
    policy = policy_from_dict(
        "acc",
        {"enabled": True, "autoAdoptTopRank": 1, "requireLabValidated": True},
    )
    mutator = InMemoryMandateMutator()
    slot = TopSlotCandidate(
        instrument_id="inst-1",
        strategy_definition_id="st-1",
        strategy_label="SMA",
        rank=1,
        evidence_level="lab_validated",
        source_top_id="top-1",
    )
    result = await auto_adopt_top_mandate(
        account_id="acc",
        slot=slot,
        policy=policy,
        mutator=mutator,
        kill_switch=False,
    )
    assert result.applied is True
    assert result.reason == "auto_adopt"
    open_row = await mutator.get_open_tenure("acc", "inst-1")
    assert open_row is not None
    assert open_row["strategy_definition_id"] == "st-1"
    assert open_row["actor"] == "system_auto"


@pytest.mark.asyncio
async def test_auto_adopt_rejects_rank_above_cap() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "autoAdoptTopRank": 1})
    result = await auto_adopt_top_mandate(
        account_id="acc",
        slot=TopSlotCandidate(
            instrument_id="inst-1",
            strategy_definition_id="st-1",
            strategy_label=None,
            rank=2,
            evidence_level="lab_validated",
        ),
        policy=policy,
        mutator=InMemoryMandateMutator(),
        kill_switch=False,
    )
    assert result.applied is False
    assert "rank_out_of_range" in result.reason


@pytest.mark.asyncio
async def test_auto_rotate_replaces_strategy() -> None:
    policy = policy_from_dict(
        "acc",
        {"enabled": True, "autoRotateOnDegrade": True, "requireLabValidated": True},
    )
    mutator = InMemoryMandateMutator()
    first = TopSlotCandidate(
        instrument_id="inst-1",
        strategy_definition_id="st-old",
        strategy_label="old",
        rank=1,
        evidence_level="lab_validated",
    )
    await auto_adopt_top_mandate(
        account_id="acc",
        slot=first,
        policy=policy,
        mutator=mutator,
        kill_switch=False,
    )
    second = TopSlotCandidate(
        instrument_id="inst-1",
        strategy_definition_id="st-new",
        strategy_label="new",
        rank=1,
        evidence_level="lab_validated",
    )
    result = await auto_adopt_top_mandate(
        account_id="acc",
        slot=second,
        policy=policy,
        mutator=mutator,
        kill_switch=False,
        rotate=True,
    )
    assert result.applied is True
    assert result.previous_tenure_id is not None
    open_row = await mutator.get_open_tenure("acc", "inst-1")
    assert open_row is not None
    assert open_row["strategy_definition_id"] == "st-new"

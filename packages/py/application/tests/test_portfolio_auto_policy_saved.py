"""Fase 3 esqueleto — políticas guardadas, promote y simulate hermético."""

from __future__ import annotations

import pytest

from bolsa_application.portfolio_auto_policy import InMemoryPortfolioAutoPolicyStore
from bolsa_application.portfolio_auto_policy_saved import (
    PROMOTE_DISARM_MESSAGE,
    InMemorySavedPortfolioAutoPolicyStore,
    promote_saved_policy,
    simulate_saved_policy,
)


@pytest.mark.asyncio
async def test_saved_create_list_and_delete() -> None:
    store = InMemorySavedPortfolioAutoPolicyStore()
    row = await store.create(
        account_id="acc-1",
        name="conservadora",
        payload={"enabled": True, "buyNotionalMax": 1000},
        actor="tester",
    )
    assert row.id
    listed = await store.list("acc-1")
    assert len(listed) == 1
    assert listed[0].name == "conservadora"
    assert await store.delete("acc-1", row.id) is True
    assert await store.list("acc-1") == []


@pytest.mark.asyncio
async def test_promote_overwrites_active_policy() -> None:
    from bolsa_application.portfolio_auto_policy import policy_from_dict

    saved_store = InMemorySavedPortfolioAutoPolicyStore()
    active = InMemoryPortfolioAutoPolicyStore()
    await active.save(
        policy_from_dict("acc-1", {"enabled": False, "buyNotionalMax": 500})
    )
    before = await active.load("acc-1")
    assert before.enabled is False
    saved = await saved_store.create(
        account_id="acc-1",
        name="agresiva",
        payload={"enabled": True, "buyNotionalMax": 2500, "maxRiskPerTradePct": 2.0},
    )
    result = await promote_saved_policy(saved=saved, active_store=active, actor="op")
    promoted = result.policy
    # Fail-closed: payload enabled=true never arms AUTO on promote.
    assert promoted.enabled is False
    assert result.armed is False
    assert result.message == PROMOTE_DISARM_MESSAGE
    assert "activar" in result.message.lower() or "PUT" in result.message
    assert promoted.buy_notional_max == 2500
    assert promoted.version == before.version + 1
    assert promoted.actor == "op"
    payload = result.to_dict()
    assert payload["armed"] is False
    assert payload["enabled"] is False
    assert payload["message"] == PROMOTE_DISARM_MESSAGE


@pytest.mark.asyncio
async def test_promote_keeps_enabled_false_when_payload_disabled() -> None:
    from bolsa_application.portfolio_auto_policy import policy_from_dict

    saved_store = InMemorySavedPortfolioAutoPolicyStore()
    active = InMemoryPortfolioAutoPolicyStore()
    await active.save(
        policy_from_dict("acc-1", {"enabled": True, "buyNotionalMax": 500})
    )
    saved = await saved_store.create(
        account_id="acc-1",
        name="conservadora",
        payload={"enabled": False, "buyNotionalMax": 1200},
    )
    result = await promote_saved_policy(saved=saved, active_store=active, actor="op")
    promoted = result.policy
    assert promoted.enabled is False
    assert result.armed is False
    assert promoted.buy_notional_max == 1200


@pytest.mark.asyncio
async def test_simulate_enabled_vs_disabled_without_touching_active() -> None:
    active = InMemoryPortfolioAutoPolicyStore()
    from bolsa_application.portfolio_auto_policy import policy_from_dict

    await active.save(
        policy_from_dict("acc-1", {"enabled": True, "buyNotionalMax": 5000})
    )
    active_before = (await active.load("acc-1")).to_dict()

    on = await simulate_saved_policy(
        account_id="acc-1",
        payload={
            "enabled": True,
            "buyNotionalMin": 10,
            "buyNotionalMax": 100_000,
            "maxRiskPerTradePct": 5.0,
            "maxPositionPct": 50,
            "maxSingleNamePct": 50,
            "maxSectorExposurePct": 100,
            "maxOpenPositions": 10,
            "minNamesTarget": 1,
        },
    )
    off = await simulate_saved_policy(
        account_id="acc-1",
        payload={
            "enabled": False,
            "buyNotionalMin": 10,
            "buyNotionalMax": 100_000,
            "maxRiskPerTradePct": 5.0,
        },
    )
    # S1.1: simulate_saved_policy no inventa BULL — regime=None ⇒ UNKNOWN / 0 buys.
    assert on.approved_buys == 0
    assert "regime_invalid" in on.veto_reason_codes
    assert off.approved_buys == 0 or off.policy_enabled is False
    assert on.policy_enabled is True
    assert off.policy_enabled is False

    active_after = (await active.load("acc-1")).to_dict()
    assert active_after == active_before

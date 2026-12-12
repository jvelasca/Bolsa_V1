"""opening_decision respeta PortfolioAutoPolicy (book max + bandas €)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from bolsa_application.opening_permission import opening_decision
from bolsa_application.portfolio_auto_policy import (
    InMemoryPortfolioAutoPolicyStore,
    policy_from_dict,
)
from bolsa_application.portfolio_buy_period_budget import BuyPeriodBudgetSnapshot


class _Summary:
    def __init__(self) -> None:
        self._summary = SimpleNamespace(
            total_equity=10_000.0,
            cash=10_000.0,
            positions=[],
        )

    async def execute(self, *, account_id: str) -> SimpleNamespace:
        return self._summary


@pytest.mark.asyncio
async def test_opening_vetoes_buy_below_notional_min() -> None:
    store = InMemoryPortfolioAutoPolicyStore()
    await store.save(
        policy_from_dict(
            "acc",
            {
                "enabled": True,
                "buyNotionalMin": 1000,
                "buyNotionalMax": 5000,
            },
        )
    )
    decision = await opening_decision(
        portfolio_summary=_Summary(),  # type: ignore[arg-type]
        account_id="acc",
        instrument_id="inst-1",
        symbol="SAN.MC",
        trade_type="buy",
        quantity=1,
        price=10.0,
        signal_kind="recommend_long",
        portfolio_auto_policy=store,
    )
    assert decision.allowed is False
    assert any("buy_notional_min" in r for r in decision.reasons)


@pytest.mark.asyncio
async def test_opening_vetoes_when_book_max_reached() -> None:
    store = InMemoryPortfolioAutoPolicyStore()
    await store.save(
        policy_from_dict(
            "acc",
            {
                "enabled": True,
                "maxOpenPositions": 1,
                "minNamesTarget": 1,
                "buyNotionalMin": 10,
                "buyNotionalMax": 50_000,
            },
        )
    )
    summary = _Summary()
    summary._summary.positions = [
        SimpleNamespace(instrument_id="other", market_value=100.0, sector=None)
    ]
    decision = await opening_decision(
        portfolio_summary=summary,  # type: ignore[arg-type]
        account_id="acc",
        instrument_id="inst-1",
        symbol="SAN.MC",
        trade_type="buy",
        quantity=10,
        price=10.0,
        signal_kind="recommend_long",
        portfolio_auto_policy=store,
    )
    assert decision.allowed is False
    assert any("book_max_open_positions" in r for r in decision.reasons)


@pytest.mark.asyncio
async def test_opening_vetoes_buy_when_day_budget_exceeded() -> None:
    store = InMemoryPortfolioAutoPolicyStore()
    await store.save(
        policy_from_dict(
            "acc",
            {
                "enabled": True,
                "buyNotionalMin": 10,
                "buyNotionalMax": 50_000,
                "buyNotionalDayMax": 1000,
            },
        )
    )
    decision = await opening_decision(
        portfolio_summary=_Summary(),  # type: ignore[arg-type]
        account_id="acc",
        instrument_id="inst-1",
        symbol="SAN.MC",
        trade_type="buy",
        quantity=10,
        price=10.0,
        signal_kind="recommend_long",
        portfolio_auto_policy=store,
        buy_period_budget=BuyPeriodBudgetSnapshot(day_spent=1000.0, week_spent=1000.0),
    )
    assert decision.allowed is False
    assert any("day_budget_exceeded" in r for r in decision.reasons)


@pytest.mark.asyncio
async def test_opening_vetoes_buy_when_spent_plus_candidate_exceeds() -> None:
    """S2: gasto bajo el techo pero qty×price lo sobrepasa."""
    store = InMemoryPortfolioAutoPolicyStore()
    await store.save(
        policy_from_dict(
            "acc",
            {
                "enabled": True,
                "buyNotionalMin": 10,
                "buyNotionalMax": 50_000,
                "buyNotionalDayMax": 100,
            },
        )
    )
    decision = await opening_decision(
        portfolio_summary=_Summary(),  # type: ignore[arg-type]
        account_id="acc",
        instrument_id="inst-1",
        symbol="SAN.MC",
        trade_type="buy",
        quantity=5,
        price=20.0,  # notional 100; spent 90 ⇒ 190 > 100
        signal_kind="recommend_long",
        portfolio_auto_policy=store,
        buy_period_budget=BuyPeriodBudgetSnapshot(day_spent=90.0, week_spent=90.0),
    )
    assert decision.allowed is False
    assert any("day_budget_exceeded" in r for r in decision.reasons)


@pytest.mark.asyncio
async def test_opening_fill_path_zero_candidate_uses_reserved_spent_only() -> None:
    """Fill: candidate=0; reserva ya en spent no doble-cuenta el notional."""
    from policy_metrics_fakes import MeasuredInstruments

    store = InMemoryPortfolioAutoPolicyStore()
    await store.save(
        policy_from_dict(
            "acc",
            {
                "enabled": True,
                "buyNotionalMin": 10,
                "buyNotionalMax": 50_000,
                "buyNotionalDayMax": 100,
            },
        )
    )
    # spent=100 por reserva viva; candidate 0 ⇒ no supera techo (spent+0 no > max).
    decision = await opening_decision(
        portfolio_summary=_Summary(),  # type: ignore[arg-type]
        account_id="acc",
        instrument_id="inst-1",
        symbol="SAN.MC",
        trade_type="buy",
        quantity=10,
        price=10.0,
        signal_kind="recommend_long",
        instruments=MeasuredInstruments(),  # type: ignore[arg-type]
        portfolio_auto_policy=store,
        buy_period_budget=BuyPeriodBudgetSnapshot(day_spent=100.0, week_spent=100.0),
        period_budget_candidate_notional=0.0,
    )
    assert decision.allowed is True


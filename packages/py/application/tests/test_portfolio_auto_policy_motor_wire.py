"""Fase 0 — PortfolioAutoPolicy cableada al motor AUTO (B1/B2/B3/G1)."""

from __future__ import annotations

import pytest

from bolsa_analytics.cognitive.opportunity_ranker import OpportunityScore
from bolsa_application.auto_reason_codes import (
    PORTFOLIO_AUTO_POLICY_DISABLED,
    PORTFOLIO_AUTO_POLICY_UNAVAILABLE,
    PORTFOLIO_BUY_BUDGET_UNMEASURED,
    PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED,
)
from bolsa_application.auto_v2_entry import (
    V2Tunables,
    _decision_config_for_tick,
    _prefer_new_names_for_diversify,
    build_worker_snapshot,
    plan_v2_tick,
)
from bolsa_application.opening_permission import opening_decision
from bolsa_application.portfolio_auto_policy import (
    InMemoryPortfolioAutoPolicyStore,
    PortfolioAutoPolicy,
    policy_from_dict,
    risk_budget_pct_for_snapshot,
)
from bolsa_application.portfolio_buy_period_budget import BuyPeriodBudgetSnapshot


def _snapshot(*, open_positions: dict[str, float] | None = None):
    return build_worker_snapshot(
        account_id="acc-1",
        equity=100_000.0,
        cash=80_000.0,
        open_positions=open_positions or {},
        entry_prices={k: 100.0 for k in (open_positions or {})},
        marks={k: 100.0 for k in (open_positions or {})},
        regime="BULL_TREND",
        risk_budget_pct=6.0,
    )


def _signal(symbol: str, *, edge: float = 0.9, sector: str = "tech"):
    from datetime import UTC, datetime

    from bolsa_application.auto_v2_entry import V2Signal

    now = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    bar = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    return V2Signal(
        symbol,
        "BUY",
        price=100.0,
        atr=2.0,
        edge=edge,
        sector=sector,
        liquidity_notional=1_000_000.0,
        strategy_version="v42",
        signal_id=f"sig-{symbol}",
        bar_timestamp=bar,
        valid_until="2099-01-01T00:00:00Z",
    )


def test_risk_budget_pct_for_snapshot_enabled_overrides_fallback() -> None:
    """Fase 1: enabled ⇒ pct de política; None/disabled ⇒ fallback (Δ = 0)."""
    assert risk_budget_pct_for_snapshot(6.0, None) == 6.0
    disabled = PortfolioAutoPolicy(
        account_id="acc", enabled=False, risk_budget_pct=3.0
    )
    assert risk_budget_pct_for_snapshot(6.0, disabled) == 6.0
    enabled = PortfolioAutoPolicy(
        account_id="acc", enabled=True, risk_budget_pct=3.0
    )
    assert risk_budget_pct_for_snapshot(6.0, enabled) == 3.0


def test_build_worker_snapshot_lower_policy_pct_smaller_budget() -> None:
    """Falsable: riskBudgetPct más bajo ⇒ risk_budget monetario menor (equity conocida)."""
    equity = 100_000.0
    low_pct = risk_budget_pct_for_snapshot(
        6.0,
        PortfolioAutoPolicy(account_id="acc", enabled=True, risk_budget_pct=3.0),
    )
    high_pct = risk_budget_pct_for_snapshot(
        6.0,
        PortfolioAutoPolicy(account_id="acc", enabled=True, risk_budget_pct=12.0),
    )
    low = build_worker_snapshot(
        account_id="acc-1",
        equity=equity,
        cash=80_000.0,
        open_positions={},
        entry_prices={},
        risk_budget_pct=low_pct,
    )
    high = build_worker_snapshot(
        account_id="acc-1",
        equity=equity,
        cash=80_000.0,
        open_positions={},
        entry_prices={},
        risk_budget_pct=high_pct,
    )
    assert low.risk_budget == pytest.approx(3_000.0)
    assert high.risk_budget == pytest.approx(12_000.0)
    assert low.risk_budget < high.risk_budget


def test_build_worker_snapshot_disabled_policy_keeps_tunables_budget() -> None:
    fallback = 6.0
    equity = 100_000.0
    pct = risk_budget_pct_for_snapshot(
        fallback,
        PortfolioAutoPolicy(account_id="acc", enabled=False, risk_budget_pct=2.0),
    )
    snap = build_worker_snapshot(
        account_id="acc-1",
        equity=equity,
        cash=80_000.0,
        open_positions={},
        entry_prices={},
        risk_budget_pct=pct,
    )
    assert pct == fallback
    assert snap.risk_budget == pytest.approx(6_000.0)


def test_decision_config_merges_enabled_policy_bands() -> None:
    cfg = V2Tunables(max_risk_per_trade_pct=1.0, max_position_pct=25.0, max_sector_pct=50.0)
    policy = PortfolioAutoPolicy(
        account_id="acc",
        enabled=True,
        max_risk_per_trade_pct=0.5,
        max_position_pct=10.0,
        max_single_name_pct=8.0,
        max_sector_exposure_pct=30.0,
        buy_notional_min=200.0,
        buy_notional_max=1500.0,
    )
    merged = _decision_config_for_tick(cfg, portfolio_policy=policy)
    assert merged.allocator.buy_notional_min == 200.0
    assert merged.allocator.buy_notional_max == 1500.0
    assert merged.allocator.max_position_pct == 8.0  # min(position, single_name)
    assert merged.max_sector_pct == 30.0


def test_decision_config_env_when_policy_none_or_disabled() -> None:
    cfg = V2Tunables(max_risk_per_trade_pct=1.0, max_position_pct=20.0)
    env_cfg = _decision_config_for_tick(cfg, portfolio_policy=None)
    assert env_cfg.allocator.buy_notional_max is None
    disabled = PortfolioAutoPolicy(account_id="acc", enabled=False, buy_notional_max=500.0)
    # enabled=false ⇒ no merge; sigue el entorno
    still_env = _decision_config_for_tick(cfg, portfolio_policy=disabled)
    assert still_env.allocator.buy_notional_max is None


def test_plan_v2_tick_policy_none_still_approves() -> None:
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=None,
    )
    assert any(d.approved for d in plan.decisions)


def test_plan_v2_tick_enabled_false_vetoes_buy() -> None:
    policy = PortfolioAutoPolicy(account_id="acc-1", enabled=False)
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=policy,
    )
    assert not any(d.approved for d in plan.decisions)
    reasons = [
        code
        for entry in plan.journal_entries
        for code in (entry.payload or {}).get("reasonCodes", [])
    ]
    assert PORTFOLIO_AUTO_POLICY_DISABLED in reasons


def test_plan_v2_tick_load_failed_vetoes_with_unavailable() -> None:
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=None,
        portfolio_policy_load_failed=True,
    )
    assert not any(d.approved for d in plan.decisions)
    reasons = [
        code
        for entry in plan.journal_entries
        for code in (entry.payload or {}).get("reasonCodes", [])
    ]
    assert PORTFOLIO_AUTO_POLICY_UNAVAILABLE in reasons


def test_plan_v2_tick_enabled_caps_buy_notional_max() -> None:
    """Con política enabled, el allocator recorta al techo € (no inventa tamaño mayor)."""
    policy = PortfolioAutoPolicy(
        account_id="acc-1",
        enabled=True,
        buy_notional_min=10.0,
        buy_notional_max=500.0,
        max_risk_per_trade_pct=5.0,
        max_position_pct=50.0,
        max_single_name_pct=50.0,
        max_open_positions=10,
        min_names_target=1,
    )
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=policy,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    approved = [d for d in plan.decisions if d.approved]
    assert approved, "con enabled=true debe poder aprobar"
    for decision in approved:
        alloc = decision.allocation or {}
        value = alloc.get("positionValue")
        assert value is not None
        assert float(value) <= 500.0 + 1e-6


def test_prefer_new_names_for_diversify_reorders() -> None:
    scores = [
        OpportunityScore(instrument_id="OLD", combined=0.9, rank=1),
        OpportunityScore(instrument_id="NEW", combined=0.8, rank=2),
    ]
    ranked, applied = _prefer_new_names_for_diversify(
        scores, open_ids={"OLD"}, min_names_target=3
    )
    assert applied is True
    assert [s.instrument_id for s in ranked] == ["NEW", "OLD"]


class _Summary:
    def __init__(self) -> None:
        from types import SimpleNamespace

        self._summary = SimpleNamespace(
            total_equity=10_000.0,
            cash=10_000.0,
            positions=[],
        )

    async def execute(self, *, account_id: str):
        return self._summary


@pytest.mark.asyncio
async def test_sell_notional_min_exempts_stop() -> None:
    store = InMemoryPortfolioAutoPolicyStore()
    await store.save(
        policy_from_dict(
            "acc",
            {
                "enabled": True,
                "sellNotionalMin": 500,
                "buyNotionalMin": 10,
                "buyNotionalMax": 50_000,
            },
        )
    )
    decision = await opening_decision(
        portfolio_summary=_Summary(),  # type: ignore[arg-type]
        account_id="acc",
        instrument_id="inst-1",
        symbol="SAN.MC",
        trade_type="sell",
        quantity=1,
        price=10.0,  # notional 10 << 500
        signal_kind="stop",
        portfolio_auto_policy=store,
    )
    assert decision.allowed is True


@pytest.mark.asyncio
async def test_sell_notional_min_blocks_discretionary() -> None:
    store = InMemoryPortfolioAutoPolicyStore()
    await store.save(
        policy_from_dict(
            "acc",
            {
                "enabled": True,
                "sellNotionalMin": 500,
                "buyNotionalMin": 10,
                "buyNotionalMax": 50_000,
            },
        )
    )
    decision = await opening_decision(
        portfolio_summary=_Summary(),  # type: ignore[arg-type]
        account_id="acc",
        instrument_id="inst-1",
        symbol="SAN.MC",
        trade_type="sell",
        quantity=1,
        price=10.0,
        signal_kind="recommend_long",
        portfolio_auto_policy=store,
    )
    assert decision.allowed is False
    assert any("sell_notional_min" in r for r in decision.reasons)


def test_plan_v2_tick_day_budget_exceeded_vetoes_buy() -> None:
    policy = PortfolioAutoPolicy(
        account_id="acc-1",
        enabled=True,
        buy_notional_day_max=1000.0,
        buy_notional_min=10.0,
        buy_notional_max=50_000.0,
        min_names_target=1,
    )
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=policy,
        buy_period_budget=BuyPeriodBudgetSnapshot(day_spent=1000.0, week_spent=1000.0),
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    assert not any(d.approved for d in plan.decisions)
    reasons = [
        code
        for entry in plan.journal_entries
        for code in (entry.payload or {}).get("reasonCodes", [])
    ]
    assert PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED in reasons


def test_plan_v2_tick_budget_unmeasured_fail_closed() -> None:
    policy = PortfolioAutoPolicy(
        account_id="acc-1",
        enabled=True,
        buy_notional_week_max=5000.0,
        buy_notional_min=10.0,
        buy_notional_max=50_000.0,
        min_names_target=1,
    )
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=policy,
        buy_period_budget=None,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    reasons = [
        code
        for entry in plan.journal_entries
        for code in (entry.payload or {}).get("reasonCodes", [])
    ]
    assert PORTFOLIO_BUY_BUDGET_UNMEASURED in reasons
    assert not any(d.approved for d in plan.decisions)


def test_plan_v2_tick_budget_ok_still_approves() -> None:
    policy = PortfolioAutoPolicy(
        account_id="acc-1",
        enabled=True,
        buy_notional_day_max=50_000.0,
        buy_notional_min=10.0,
        buy_notional_max=50_000.0,
        min_names_target=1,
    )
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=policy,
        buy_period_budget=BuyPeriodBudgetSnapshot(day_spent=100.0, week_spent=100.0),
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    assert any(d.approved for d in plan.decisions)


def test_plan_v2_tick_intra_tick_budget_deducts_approved() -> None:
    """S2: dos BUY que caben solos; el segundo ve el notional del primero."""
    policy = PortfolioAutoPolicy(
        account_id="acc-1",
        enabled=True,
        buy_notional_day_max=100.0,
        buy_notional_min=10.0,
        buy_notional_max=80.0,
        min_names_target=1,
    )
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA", edge=0.95), _signal("BBB", edge=0.9)],
        regime="BULL_TREND",
        portfolio_policy=policy,
        buy_period_budget=BuyPeriodBudgetSnapshot(day_spent=0.0, week_spent=0.0),
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    approved = [d for d in plan.decisions if d.approved]
    # Con cupo 100 y buy_notional_max 80, como máximo una compra cabe en el tick.
    assert len(approved) == 1
    reasons = [
        code
        for entry in plan.journal_entries
        for code in (entry.payload or {}).get("reasonCodes", [])
    ]
    assert PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED in reasons

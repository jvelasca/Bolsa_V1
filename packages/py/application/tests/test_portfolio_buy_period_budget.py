"""Cupos BUY día/semana (Fase 1 · 2.11.210)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from bolsa_application.auto_reason_codes import (
    PORTFOLIO_BUY_BUDGET_UNMEASURED,
    PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED,
    PORTFOLIO_BUY_WEEK_BUDGET_EXCEEDED,
)
from bolsa_application.portfolio_auto_policy import PortfolioAutoPolicy, policy_from_dict
from bolsa_application.portfolio_buy_period_budget import (
    BuyFillNotional,
    BuyPeriodBudgetSnapshot,
    build_buy_period_budget_snapshot,
    period_budget_gate,
    period_caps_active,
    sum_buy_notional,
    utc_day_window,
    utc_iso_week_window,
)


def test_utc_day_and_iso_week_windows() -> None:
    # Wednesday 2026-12-09
    as_of = datetime(2026, 12, 9, 15, 30, tzinfo=UTC)
    day_start, day_end = utc_day_window(as_of)
    assert day_start == datetime(2026, 12, 9, tzinfo=UTC)
    assert day_end == datetime(2026, 12, 10, tzinfo=UTC)
    week_start, week_end = utc_iso_week_window(as_of)
    assert week_start == datetime(2026, 12, 7, tzinfo=UTC)  # Monday
    assert week_end == datetime(2026, 12, 14, tzinfo=UTC)


def test_sum_buy_notional_filters_side_and_window() -> None:
    start = datetime(2026, 12, 9, tzinfo=UTC)
    end = start + timedelta(days=1)
    fills = [
        BuyFillNotional("buy", 10, 100, start + timedelta(hours=1)),
        BuyFillNotional("sell", 10, 100, start + timedelta(hours=2)),
        BuyFillNotional("buy", 5, 50, end),  # exclusive end
        BuyFillNotional("buy", 1, 10, start - timedelta(seconds=1)),
    ]
    assert sum_buy_notional(fills, start=start, end=end) == 1000.0


def test_period_budget_gate_null_off_and_exceeded() -> None:
    assert period_budget_gate(
        day_max=None, week_max=None, day_spent=999, week_spent=999
    ) is None
    # Techo duro: spent + candidate > max (exacto al techo sin candidato pasa).
    assert (
        period_budget_gate(
            day_max=1000, week_max=None, day_spent=1000, week_spent=0
        )
        is None
    )
    assert (
        period_budget_gate(
            day_max=1000,
            week_max=None,
            day_spent=1000,
            week_spent=0,
            candidate_notional=1.0,
        )
        == PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED
    )
    assert (
        period_budget_gate(
            day_max=None,
            week_max=5000,
            day_spent=0,
            week_spent=5000,
            candidate_notional=1.0,
        )
        == PORTFOLIO_BUY_WEEK_BUDGET_EXCEEDED
    )
    assert (
        period_budget_gate(
            day_max=1000, week_max=5000, day_spent=10, week_spent=10, unmeasured=True
        )
        == PORTFOLIO_BUY_BUDGET_UNMEASURED
    )


def test_period_budget_gate_candidate_soft_overflow() -> None:
    """S2: 90 gastados + compra 50 con max 100 debe vetar (antes pasaba)."""
    assert (
        period_budget_gate(
            day_max=100,
            week_max=None,
            day_spent=90,
            week_spent=90,
            candidate_notional=50,
        )
        == PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED
    )
    assert (
        period_budget_gate(
            day_max=100,
            week_max=None,
            day_spent=90,
            week_spent=90,
            candidate_notional=10,
        )
        is None
    )


def test_build_snapshot_adds_reserved() -> None:
    as_of = datetime(2026, 12, 9, 12, tzinfo=UTC)
    fills = [
        BuyFillNotional("buy", 2, 100, as_of),
    ]
    snap = build_buy_period_budget_snapshot(
        fills, as_of=as_of, reserved_buy_notional=50
    )
    assert snap.day_spent == 250.0
    assert snap.week_spent == 250.0
    assert snap.unmeasured is False


def test_period_caps_active_requires_enabled() -> None:
    assert period_caps_active(None) is False
    assert (
        period_caps_active(
            PortfolioAutoPolicy(account_id="a", enabled=False, buy_notional_day_max=1000)
        )
        is False
    )
    assert (
        period_caps_active(
            PortfolioAutoPolicy(account_id="a", enabled=True, buy_notional_day_max=1000)
        )
        is True
    )


def test_policy_from_dict_round_trip_period_caps() -> None:
    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "buyNotionalDayMax": 2500,
            "buyNotionalWeekMax": 10000,
        },
    )
    assert policy.buy_notional_day_max == 2500
    assert policy.buy_notional_week_max == 10000
    dumped = policy.to_dict()
    assert dumped["buyNotionalDayMax"] == 2500
    cleared = policy_from_dict(
        "acc", {**dumped, "buyNotionalDayMax": None, "buyNotionalWeekMax": None}
    )
    assert cleared.buy_notional_day_max is None
    assert cleared.buy_notional_week_max is None


def test_policy_rejects_day_gt_week() -> None:
    import pytest

    with pytest.raises(ValueError, match="buyNotionalDayMax:gt_buyNotionalWeekMax"):
        policy_from_dict(
            "acc",
            {
                "enabled": True,
                "buyNotionalDayMax": 5000,
                "buyNotionalWeekMax": 1000,
            },
        )


def test_sum_live_buy_reserved_skips_sells_and_dead() -> None:
    from types import SimpleNamespace

    from bolsa_application.portfolio_buy_period_budget import (
        sum_live_buy_reserved_notional,
    )

    rows = [
        SimpleNamespace(
            side="buy", remaining_qty=2.0, reserved_cash=200.0, is_live=True
        ),
        SimpleNamespace(
            side="sell", remaining_qty=5.0, reserved_cash=0.0, is_live=True
        ),
        SimpleNamespace(
            side="buy", remaining_qty=0.0, reserved_cash=999.0, is_live=False
        ),
    ]
    assert sum_live_buy_reserved_notional(rows) == 200.0


def test_unmeasured_snapshot_factory() -> None:
    assert BuyPeriodBudgetSnapshot(unmeasured=True).unmeasured is True


def test_s4_sum_buy_notional_is_gross_qty_times_price_only() -> None:
    """S4: el cupo cuenta nocional bruto; BuyFillNotional no tiene comisión."""
    start = datetime(2026, 12, 9, tzinfo=UTC)
    end = start + timedelta(days=1)
    # Aunque el fill real llevara fee en otro ledger, el lector de cupo solo
    # ve qty×price → 10×100 = 1000 (sin sumar comisiones).
    fills = [BuyFillNotional("buy", 10, 100, start + timedelta(hours=1))]
    assert sum_buy_notional(fills, start=start, end=end) == 1000.0
    assert not hasattr(BuyFillNotional, "commission")


def test_s3_fifo_second_candidate_hits_day_cap() -> None:
    """S3: ranking FIFO — tras consumir el cupo, el siguiente candidato veta."""
    # Primer BUY 600 aprobado deja spent efectivo 600; segundo 500 con max 1000 veta.
    assert (
        period_budget_gate(
            day_max=1000,
            week_max=None,
            day_spent=600,
            week_spent=600,
            candidate_notional=500,
        )
        == PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED
    )


def test_s6_reserved_cash_gross_not_fee_adjusted() -> None:
    """S6: reserved_cash entra tal cual (bruto); no hay campo commission."""
    from types import SimpleNamespace

    from bolsa_application.portfolio_buy_period_budget import (
        sum_live_buy_reserved_notional,
    )

    rows = [
        SimpleNamespace(
            side="buy",
            remaining_qty=1.0,
            reserved_cash=1000.0,  # bruto qty×entry
            is_live=True,
            commission=15.0,  # ignorado por el sumatorio de cupo
        )
    ]
    assert sum_live_buy_reserved_notional(rows) == 1000.0

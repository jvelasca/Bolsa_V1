"""PortfolioAutoPolicy — bandas €, validación y traducción a RiskAllocator."""

from __future__ import annotations

import pytest

from bolsa_analytics.cognitive.risk_allocator import (
    CAP_BUY_NOTIONAL_MAX,
    CAP_BUY_NOTIONAL_MIN,
    CAP_CASH_RESERVE,
    CAP_POSITION_VALUE,
    compute_allocation,
)
from bolsa_application.portfolio_auto_policy import (
    default_portfolio_auto_policy,
    policy_from_dict,
    to_risk_allocator_config,
    validate_portfolio_auto_policy,
)


def test_default_policy_is_disabled_and_valid() -> None:
    p = default_portfolio_auto_policy("acc-1")
    assert p.enabled is False
    assert p.is_default is True
    assert validate_portfolio_auto_policy(p) == []


def test_policy_from_dict_rejects_inverted_buy_band() -> None:
    with pytest.raises(ValueError, match="buyNotionalMin"):
        policy_from_dict(
            "acc-1",
            {"buyNotionalMin": 5000, "buyNotionalMax": 100},
        )


def test_to_risk_allocator_maps_eur_bands() -> None:
    p = policy_from_dict(
        "acc-1",
        {
            "enabled": True,
            "buyNotionalMin": 200,
            "buyNotionalMax": 1500,
            "maxRiskPerTradePct": 1.0,
            "maxPositionPct": 25,
            "cashReserveMin": 500,
        },
    )
    cfg = to_risk_allocator_config(p)
    assert cfg.buy_notional_min == 200
    assert cfg.buy_notional_max == 1500
    assert cfg.max_position_value == 1500
    assert cfg.cash_reserve_min == 500


def test_allocator_vetoes_below_buy_min() -> None:
    p = policy_from_dict(
        "acc-1",
        {"buyNotionalMin": 2000, "buyNotionalMax": 5000, "maxRiskPerTradePct": 0.1},
    )
    cfg = to_risk_allocator_config(p)
    # risk_budget 5 / stop 1 ⇒ qty 5 × entry 100 = 500 € < min 2000 ⇒ veto
    result = compute_allocation(
        equity=10_000,
        entry=100.0,
        stop=99.0,
        risk_budget=5.0,
        config=cfg,
        buying_power=10_000,
    )
    assert result.approved is False
    assert CAP_BUY_NOTIONAL_MIN in result.capped_reasons


def test_allocator_caps_buy_max() -> None:
    p = policy_from_dict(
        "acc-1",
        {
            "buyNotionalMin": 100,
            "buyNotionalMax": 500,
            "maxRiskPerTradePct": 5.0,
            "maxPositionPct": 50,
        },
    )
    cfg = to_risk_allocator_config(p)
    result = compute_allocation(
        equity=100_000,
        entry=10.0,
        stop=9.0,
        risk_budget=5_000,
        config=cfg,
        buying_power=100_000,
    )
    assert result.approved is True
    assert result.position_value is not None
    assert result.position_value <= 500 + 1e-6
    # ``max_position_value`` se iguala a ``buyNotionalMax`` en la traducción.
    assert (
        CAP_BUY_NOTIONAL_MAX in result.capped_reasons
        or CAP_POSITION_VALUE in result.capped_reasons
    )


def test_allocator_respects_cash_reserve() -> None:
    p = policy_from_dict(
        "acc-1",
        {
            "buyNotionalMin": 10,
            "buyNotionalMax": 50_000,
            "cashReserveMin": 9_500,
            "maxRiskPerTradePct": 5.0,
            "maxPositionPct": 50,
        },
    )
    cfg = to_risk_allocator_config(p)
    result = compute_allocation(
        equity=10_000,
        entry=10.0,
        stop=9.0,
        risk_budget=2_000,
        config=cfg,
        buying_power=10_000,
    )
    # Solo 500 € gastables → o bien capped por reserve o por min notional
    assert CAP_CASH_RESERVE in result.capped_reasons or result.approved is False

"""Fase 2 slice A — PortfolioFeedback cableado al motor AUTO (freeze + pesos)."""

from __future__ import annotations

from bolsa_application.auto_reason_codes import (
    PORTFOLIO_AUTO_FEEDBACK_UNAVAILABLE,
    PORTFOLIO_BUY_FROZEN,
)
from bolsa_application.auto_v2_entry import V2Tunables, build_worker_snapshot, plan_v2_tick
from bolsa_application.portfolio_auto_feedback import PortfolioFeedbackState
from bolsa_application.portfolio_auto_policy import PortfolioAutoPolicy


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


def _signal(
    symbol: str,
    *,
    edge: float = 0.9,
    strategy_version: str = "st-1",
    strategy_definition_id: str | None = None,
):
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
        sector="tech",
        liquidity_notional=1_000_000.0,
        strategy_version=strategy_version,
        strategy_definition_id=strategy_definition_id,
        signal_id=f"sig-{symbol}",
        bar_timestamp=bar,
        valid_until="2099-01-01T00:00:00Z",
    )


def _enabled_policy(*, feedback_mode: str = "governed") -> PortfolioAutoPolicy:
    return PortfolioAutoPolicy(
        account_id="acc-1",
        enabled=True,
        feedback_mode=feedback_mode,  # type: ignore[arg-type]
        buy_notional_min=10.0,
        buy_notional_max=500.0,
        max_risk_per_trade_pct=5.0,
        max_position_pct=50.0,
        max_single_name_pct=50.0,
        max_sector_exposure_pct=100.0,
        max_open_positions=10,
        min_names_target=1,
    )


def test_plan_v2_tick_feedback_none_still_approves() -> None:
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=_enabled_policy(),
        portfolio_feedback=None,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    assert any(d.approved for d in plan.decisions)


def test_plan_v2_tick_buy_frozen_vetoes() -> None:
    state = PortfolioFeedbackState(buy_frozen={"st-1"})
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA", strategy_version="st-1")],
        regime="BULL_TREND",
        portfolio_policy=_enabled_policy(),
        portfolio_feedback=state,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    assert not any(d.approved for d in plan.decisions)
    reasons = [
        code
        for entry in plan.journal_entries
        for code in (entry.payload or {}).get("reasonCodes", [])
    ]
    assert PORTFOLIO_BUY_FROZEN in reasons


def test_plan_v2_tick_portfolio_freeze_vetoes_all() -> None:
    state = PortfolioFeedbackState(buy_frozen={"__portfolio__"})
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA", strategy_version="other")],
        regime="BULL_TREND",
        portfolio_policy=_enabled_policy(),
        portfolio_feedback=state,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    assert not any(d.approved for d in plan.decisions)
    reasons = [
        code
        for entry in plan.journal_entries
        for code in (entry.payload or {}).get("reasonCodes", [])
    ]
    assert PORTFOLIO_BUY_FROZEN in reasons


def test_plan_v2_tick_feedback_load_failed_vetoes() -> None:
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=_enabled_policy(),
        portfolio_feedback=None,
        portfolio_feedback_load_failed=True,
    )
    assert not any(d.approved for d in plan.decisions)
    reasons = [
        code
        for entry in plan.journal_entries
        for code in (entry.payload or {}).get("reasonCodes", [])
    ]
    assert PORTFOLIO_AUTO_FEEDBACK_UNAVAILABLE in reasons


def test_plan_v2_tick_feedback_mode_off_ignores_freeze() -> None:
    state = PortfolioFeedbackState(buy_frozen={"st-1"})
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA", strategy_version="st-1")],
        regime="BULL_TREND",
        portfolio_policy=_enabled_policy(feedback_mode="off"),
        portfolio_feedback=state,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    assert any(d.approved for d in plan.decisions)


def test_plan_v2_tick_advisory_honors_portfolio_freeze() -> None:
    """P1: advisory consume el snapshot (hold manual aplicado fuera del motor)."""
    state = PortfolioFeedbackState(buy_frozen={"__portfolio__"}, manual_hold=True)
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=_enabled_policy(feedback_mode="advisory"),
        portfolio_feedback=state,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    assert not any(d.approved for d in plan.decisions)
    reasons = [
        code
        for entry in plan.journal_entries
        for code in (entry.payload or {}).get("reasonCodes", [])
    ]
    assert PORTFOLIO_BUY_FROZEN in reasons


def test_plan_v2_tick_freeze_by_definition_id_not_version_alone() -> None:
    """H2: freeze bajo definition_id no coincide con solo strategy_version distinta."""
    state = PortfolioFeedbackState(buy_frozen={"def-uuid"})
    missed = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA", strategy_version="v42")],
        regime="BULL_TREND",
        portfolio_policy=_enabled_policy(),
        portfolio_feedback=state,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    assert any(d.approved for d in missed.decisions)

    hit = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[
            _signal(
                "AAA",
                strategy_version="v42",
                strategy_definition_id="def-uuid",
            )
        ],
        regime="BULL_TREND",
        portfolio_policy=_enabled_policy(),
        portfolio_feedback=state,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    assert not any(d.approved for d in hit.decisions)
    reasons = [
        code
        for entry in hit.journal_entries
        for code in (entry.payload or {}).get("reasonCodes", [])
    ]
    assert PORTFOLIO_BUY_FROZEN in reasons


def test_plan_v2_tick_freeze_by_version_secondary_key() -> None:
    state = PortfolioFeedbackState(buy_frozen={"v42"})
    plan = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA", strategy_version="v42")],
        regime="BULL_TREND",
        portfolio_policy=_enabled_policy(),
        portfolio_feedback=state,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    assert not any(d.approved for d in plan.decisions)


def test_plan_v2_tick_weight_scales_notional_down() -> None:
    """Peso < 1 reduce el notional frente a peso 1.0 (mismo tick / política)."""
    # Riesgo/op moderado + techo € holgado: el sizing no se clipa al max € y el
    # multiplicador de feedback es visible en positionValue.
    policy = PortfolioAutoPolicy(
        account_id="acc-1",
        enabled=True,
        feedback_mode="governed",
        buy_notional_min=10.0,
        buy_notional_max=100_000.0,
        max_risk_per_trade_pct=1.0,
        max_position_pct=50.0,
        max_single_name_pct=50.0,
        max_sector_exposure_pct=100.0,
        max_open_positions=10,
        min_names_target=1,
    )
    baseline = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=policy,
        portfolio_feedback=None,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    weighted = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=policy,
        portfolio_feedback=PortfolioFeedbackState(weights={"st-1": 0.5}),
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    base_approved = [d for d in baseline.decisions if d.approved]
    weight_approved = [d for d in weighted.decisions if d.approved]
    assert base_approved and weight_approved
    base_val = float((base_approved[0].allocation or {}).get("positionValue") or 0)
    weight_val = float((weight_approved[0].allocation or {}).get("positionValue") or 0)
    assert base_val > 0
    assert weight_val < base_val * 0.75


def _sizing_policy() -> PortfolioAutoPolicy:
    return PortfolioAutoPolicy(
        account_id="acc-1",
        enabled=True,
        feedback_mode="governed",
        buy_notional_min=10.0,
        buy_notional_max=100_000.0,
        max_risk_per_trade_pct=1.0,
        max_position_pct=50.0,
        max_single_name_pct=50.0,
        max_sector_exposure_pct=100.0,
        max_open_positions=10,
        min_names_target=1,
    )


def test_plan_v2_tick_weight_scales_notional_up() -> None:
    """Peso > 1 aumenta el notional frente a peso 1.0 (techo € holgado)."""
    policy = _sizing_policy()
    baseline = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=policy,
        portfolio_feedback=None,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    weighted = plan_v2_tick(
        snapshot=_snapshot(),
        signals=[_signal("AAA")],
        regime="BULL_TREND",
        portfolio_policy=policy,
        portfolio_feedback=PortfolioFeedbackState(weights={"st-1": 1.5}),
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    base_approved = [d for d in baseline.decisions if d.approved]
    weight_approved = [d for d in weighted.decisions if d.approved]
    assert base_approved and weight_approved
    base_val = float((base_approved[0].allocation or {}).get("positionValue") or 0)
    weight_val = float((weight_approved[0].allocation or {}).get("positionValue") or 0)
    assert base_val > 0
    assert weight_val > base_val * 1.25


def test_from_snapshot_clips_weight_floor_and_ceiling() -> None:
    state = PortfolioFeedbackState.from_snapshot(
        {"weights": {"lo": 0.01, "hi": 9.0, "ok": 1.0}}
    )
    assert state.weights["lo"] == 0.25
    assert state.weights["hi"] == 1.5
    assert state.weights["ok"] == 1.0
    assert state.weight_for("lo") == 0.25
    assert state.weight_for("hi") == 1.5

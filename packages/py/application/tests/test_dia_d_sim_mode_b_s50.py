"""S5.0 — Modo B skeleton: rebind semanal stub + feedback in-memory."""

from __future__ import annotations

from typing import Any

from bolsa_application.auto_v2_entry import V2Signal, build_worker_snapshot
from bolsa_application.dia_d_sim_signal_provider import (
    FrozenExecutableBinding,
    RebindingExecutableSimSignalProvider,
    RebindScheduleEntry,
    apply_weekly_rebind_stub,
    iso_week_key,
    rebind_schedule_digest,
    select_rebind_entry,
)
from bolsa_application.dia_d_sim_walk import (
    make_sim_run_inputs,
    run_mode_a,
    run_mode_b,
)
from bolsa_application.portfolio_auto_feedback import PortfolioFeedbackState


def _bar(
    day: str,
    *,
    close: float = 100.0,
    open_: float | None = None,
) -> dict[str, float | str]:
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": open_ if open_ is not None else close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 1_000.0,
    }


def _policy(**extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "enabled": True,
        "buyNotionalMin": 10,
        "buyNotionalMax": 100_000,
        "maxRiskPerTradePct": 5.0,
        "maxPositionPct": 50,
        "maxSingleNamePct": 50,
        "maxSectorExposurePct": 100,
        "maxOpenPositions": 10,
        "minNamesTarget": 1,
        "riskBudgetPct": 6.0,
        "feedbackMode": "governed",
    }
    payload.update(extra)
    return payload


def _binding(*, edge: float = 0.9, def_id: str = "st-sim") -> FrozenExecutableBinding:
    return FrozenExecutableBinding(
        executable={
            "id": def_id,
            "version": 1,
            "presetKey": "fixture",
        },
        strategy_definition_id=def_id,
        strategy_version="1",
        strategy_preset_key="fixture",
        sector="tech",
        liquidity_notional=1_000_000.0,
        edge=edge,
    )


class _AlwaysBuyProvider:
    """Señales herméticas con ``rebind`` no-op (tests de feedback)."""

    def __init__(self, *, symbols: tuple[str, ...] = ("SIM",)) -> None:
        self.symbols = symbols
        self.rebind_calls = 0

    def rebind(self, _bindings: Any) -> None:
        self.rebind_calls += 1

    def signals_for_day(
        self,
        day: str,
        *,
        bars_by_symbol: dict[str, list[Any]],
        universe: tuple[str, ...],
        next_day: str | None,
    ) -> list[V2Signal]:
        del next_day
        out: list[V2Signal] = []
        for symbol in self.symbols:
            if symbol not in universe:
                continue
            bars = bars_by_symbol.get(symbol) or []
            if not bars:
                continue
            close = float(bars[-1]["close"])
            out.append(
                V2Signal(
                    symbol,
                    "BUY",
                    price=close,
                    edge=0.9,
                    sector="tech",
                    liquidity_notional=1_000_000.0,
                    strategy_definition_id=f"st-{symbol.lower()}",
                    strategy_version="1",
                    strategy_preset_key="fixture",
                    signal_id=f"fix-{symbol}-{day}",
                    bar_timestamp=str(bars[-1]["timestamp"]),
                    valid_until="2099-01-01T00:00:00Z",
                    execution_price=None,
                )
            )
        return out


def _snap(**kwargs: Any) -> Any:
    open_pos = kwargs.get("open_positions") or {}
    kwargs.setdefault("sectors", {str(sym): "tech" for sym in open_pos})
    return build_worker_snapshot(**kwargs)


def test_iso_week_key_and_select_rebind_fail_closed() -> None:
    assert iso_week_key("2026-01-05") == "2026-W02"  # lunes
    assert iso_week_key("2026-01-11") == "2026-W02"
    assert iso_week_key("2026-01-12") == "2026-W03"

    early = RebindScheduleEntry(as_of="2026-01-05", bindings={"AAA": _binding()})
    future = RebindScheduleEntry(as_of="2026-01-20", bindings={"BBB": _binding()})
    chosen = select_rebind_entry([early, future], day="2026-01-10")
    assert chosen is early
    assert select_rebind_entry([future], day="2026-01-10") is None


def test_apply_weekly_rebind_only_on_week_boundary() -> None:
    provider = RebindingExecutableSimSignalProvider(
        bindings={"AAA": _binding(def_id="week1")}
    )
    schedule = (
        RebindScheduleEntry(as_of="2026-01-05", bindings={"AAA": _binding(def_id="week1")}),
        RebindScheduleEntry(as_of="2026-01-12", bindings={"AAA": _binding(def_id="week2")}),
    )
    week, rebound = apply_weekly_rebind_stub(
        provider, schedule, day="2026-01-05", last_week_key=None
    )
    assert week == "2026-W02"
    assert rebound is True
    assert provider.bindings["AAA"].strategy_definition_id == "week1"

    week2, rebound2 = apply_weekly_rebind_stub(
        provider, schedule, day="2026-01-06", last_week_key=week
    )
    assert week2 == "2026-W02"
    assert rebound2 is False

    week3, rebound3 = apply_weekly_rebind_stub(
        provider, schedule, day="2026-01-12", last_week_key=week2
    )
    assert week3 == "2026-W03"
    assert rebound3 is True
    assert provider.bindings["AAA"].strategy_definition_id == "week2"


def test_run_mode_b_honesty_and_feedback_freeze() -> None:
    days = [f"2026-01-{d:02d}" for d in range(5, 10)]
    bars = {"SIM": [_bar(d) for d in days]}
    inputs = make_sim_run_inputs(
        policy=_policy(),
        mode="B",
        t0="2026-01-05",
        t1="2026-01-09",
        universe=["SIM"],
        seed=7,
    )
    control = run_mode_b(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_AlwaysBuyProvider(),
        rebind_schedule=(),
        initial_feedback=PortfolioFeedbackState(),
        build_snapshot=_snap,
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    control_buys = sum(len(row.get("approvedBuys") or []) for row in control.daily_curve)
    assert control_buys > 0

    feedback = PortfolioFeedbackState()
    feedback.buy_frozen.add("SIM")
    artifact = run_mode_b(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_AlwaysBuyProvider(),
        rebind_schedule=(),
        initial_feedback=feedback,
        build_snapshot=_snap,
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    assert artifact.honesty_label == "walk-forward"
    assert artifact.portfolio_feedback is not None
    assert "SIM" in artifact.portfolio_feedback["buyFrozen"]
    assert any("STUB" in n or "stub" in n for n in artifact.notes)
    frozen_buys = sum(
        len(row.get("approvedBuys") or []) for row in artifact.daily_curve
    )
    assert frozen_buys == 0, "buy_freeze in-memory debe bloquear approvedBuys"


def _first_queued_buy_qty(artifact: Any) -> float:
    for row in artifact.daily_curve:
        for fill in row.get("queuedFills") or []:
            if str(fill.get("side") or "").upper() != "BUY":
                continue
            if str(fill.get("status") or "") != "queued_open_d1":
                continue
            qty = float(fill.get("quantity") or 0.0)
            if qty > 0:
                return qty
    return 0.0


def test_run_mode_b_feedback_weights_scale_queued_qty() -> None:
    """Hallazgo 2: pesos in-memory cambian sizing vía plan_v2_tick en el walk."""
    days = [f"2026-01-{d:02d}" for d in range(5, 10)]
    bars = {"SIM": [_bar(d) for d in days]}
    # Riesgo/op moderado + techo € holgado: el multiplicador de feedback es visible.
    inputs = make_sim_run_inputs(
        policy=_policy(maxRiskPerTradePct=1.0),
        mode="B",
        t0="2026-01-05",
        t1="2026-01-09",
        universe=["SIM"],
        seed=11,
    )
    sid = "st-sim"  # strategy_definition_id de _AlwaysBuyProvider

    control = run_mode_b(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_AlwaysBuyProvider(),
        rebind_schedule=(),
        initial_feedback=PortfolioFeedbackState(),
        build_snapshot=_snap,
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    down = run_mode_b(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_AlwaysBuyProvider(),
        rebind_schedule=(),
        initial_feedback=PortfolioFeedbackState(weights={sid: 0.5}),
        build_snapshot=_snap,
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    up = run_mode_b(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_AlwaysBuyProvider(),
        rebind_schedule=(),
        initial_feedback=PortfolioFeedbackState(weights={sid: 1.5}),
        build_snapshot=_snap,
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)

    qty_control = _first_queued_buy_qty(control)
    qty_down = _first_queued_buy_qty(down)
    qty_up = _first_queued_buy_qty(up)
    assert qty_control > 0
    assert qty_down > 0
    assert qty_up > 0
    assert qty_down < qty_control * 0.75
    assert qty_up > qty_control * 1.25
    assert down.portfolio_feedback is not None
    assert down.portfolio_feedback["weights"].get(sid) == 0.5
    assert up.portfolio_feedback is not None
    assert up.portfolio_feedback["weights"].get(sid) == 1.5


class _RebindAwareBuyProvider:
    """BUY hermético que refleja el binding activo tras rebind stub."""

    def __init__(self) -> None:
        self.bindings: dict[str, FrozenExecutableBinding] = {
            "SIM": _binding(def_id="w1", edge=0.8)
        }
        self.seen_def_ids: list[str] = []

    def rebind(self, bindings: Any) -> None:
        self.bindings = {
            str(k).strip().upper(): v for k, v in dict(bindings or {}).items()
        }

    def signals_for_day(
        self,
        day: str,
        *,
        bars_by_symbol: dict[str, list[Any]],
        universe: tuple[str, ...],
        next_day: str | None,
    ) -> list[V2Signal]:
        del next_day
        binding = self.bindings.get("SIM")
        if binding is None or "SIM" not in universe:
            return []
        bars_list = bars_by_symbol.get("SIM") or []
        if not bars_list:
            return []
        def_id = str(binding.strategy_definition_id or "")
        self.seen_def_ids.append(f"{day}:{def_id}")
        close = float(bars_list[-1]["close"])
        return [
            V2Signal(
                "SIM",
                "BUY",
                price=close,
                edge=float(binding.edge),
                sector="tech",
                liquidity_notional=1_000_000.0,
                strategy_definition_id=def_id,
                strategy_version="1",
                strategy_preset_key="fixture",
                signal_id=f"fx-{day}",
                bar_timestamp=str(bars_list[-1]["timestamp"]),
                valid_until="2099-01-01T00:00:00Z",
                execution_price=None,
            )
        ]


def test_run_mode_b_determinism_includes_rebind_digest() -> None:
    from bolsa_application.dia_d_sim_walk import input_hash

    days = [f"2026-01-{d:02d}" for d in range(5, 16)]
    bars = {"SIM": [_bar(d, close=100.0 + i) for i, d in enumerate(days)]}
    schedule = (
        RebindScheduleEntry(
            as_of="2026-01-05",
            bindings={"SIM": _binding(def_id="w1", edge=0.8)},
        ),
        RebindScheduleEntry(
            as_of="2026-01-12",
            bindings={"SIM": _binding(def_id="w2", edge=0.7)},
        ),
    )
    digest = rebind_schedule_digest(schedule)
    inputs = make_sim_run_inputs(
        policy=_policy(),
        mode="B",
        t0="2026-01-05",
        t1="2026-01-15",
        universe=["SIM"],
        seed=3,
    )

    def _run() -> Any:
        return run_mode_b(
            inputs,
            bars_by_symbol=bars,
            signal_provider=_RebindAwareBuyProvider(),
            rebind_schedule=schedule,
            build_snapshot=_snap,
            regime="BULL_TREND",
                    allow_legacy_calendar=True,
)

    a1 = _run()
    a2 = _run()
    assert a1.input_hash == a2.input_hash
    assert a1.daily_curve == a2.daily_curve
    assert digest in "".join(a1.notes)
    assert a1.honesty_label == "walk-forward"
    assert a1.input_hash == input_hash(inputs, extra={"rebindDigest": digest})
    provider = _RebindAwareBuyProvider()
    run_mode_b(
        inputs,
        bars_by_symbol=bars,
        signal_provider=provider,
        rebind_schedule=schedule,
        build_snapshot=_snap,
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    assert any(item.endswith(":w1") for item in provider.seen_def_ids)
    assert any(item.endswith(":w2") for item in provider.seen_def_ids)


def test_run_mode_a_unchanged_hindsight_null_feedback() -> None:
    days = [f"2026-01-{d:02d}" for d in range(5, 9)]
    bars = {"SIM": [_bar(d) for d in days]}
    inputs = make_sim_run_inputs(
        policy=_policy(),
        mode="A",
        t0="2026-01-05",
        t1="2026-01-08",
        universe=["SIM"],
    )
    artifact = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_AlwaysBuyProvider(),
        build_snapshot=_snap,
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    assert artifact.honesty_label == "hindsight"
    assert artifact.portfolio_feedback is None

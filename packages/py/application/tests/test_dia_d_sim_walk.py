"""S0/S1/S1.1 Sim Walk — no-lookahead, hash, Modo A, cupos, SELL, régimen, cash."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_analytics.backtest import REFERENCE_COSTS, buy_fill_price, commission_for
from bolsa_application.auto_reason_codes import (
    PORTFOLIO_BUY_BUDGET_UNMEASURED,
    PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED,
)
from bolsa_application.auto_v2_entry import (
    V2Signal,
    V2Tunables,
    build_worker_snapshot,
    plan_v2_tick,
)
from bolsa_application.dia_d_sim_walk import (
    EDGE_BASIS_NOTE,
    SCHEMA_VERSION,
    SCORE_FAILURES_MAX,
    SimClock,
    SimRunInputs,
    VirtualBook,
    accumulate_score_failures,
    bars_as_of,
    empty_artifact,
    honesty_label_for,
    input_hash,
    make_sim_run_inputs,
    normalize_universe,
    resolve_code_version,
    run_mode_a,
    validate_sim_run_inputs,
)
from bolsa_application.portfolio_auto_policy import (
    InMemoryPortfolioAutoPolicyStore,
    policy_from_dict,
    risk_budget_pct_for_snapshot,
)


def _bar(
    day: str,
    *,
    close: float = 100.0,
    open_: float | None = None,
    low: float | None = None,
    high: float | None = None,
) -> dict[str, float | str]:
    row: dict[str, float | str] = {
        "timestamp": f"{day}T00:00:00Z",
        "open": open_ if open_ is not None else close,
        "close": close,
    }
    if low is not None:
        row["low"] = low
    if high is not None:
        row["high"] = high
    return row


def _policy_payload(*, enabled: bool = True, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "enabled": enabled,
        "buyNotionalMin": 10,
        "buyNotionalMax": 100_000,
        "maxRiskPerTradePct": 5.0,
        "maxPositionPct": 50,
        "maxSingleNamePct": 50,
        "maxSectorExposurePct": 100,
        "maxOpenPositions": 10,
        "minNamesTarget": 1,
        "riskBudgetPct": 6.0,
    }
    payload.update(extra)
    return payload


def _snap_with_sectors(**kwargs: Any) -> Any:
    """Snapshot con sector conocido para posiciones abiertas (evita sector_unverifiable)."""
    open_pos = kwargs.get("open_positions") or {}
    kwargs.setdefault("sectors", {str(sym): "tech" for sym in open_pos})
    return build_worker_snapshot(**kwargs)


class _FixtureSignalProvider:
    """Señales herméticas: BUY en symbols con close(D); execution_price=open(D+1)."""

    def __init__(self, *, symbols: tuple[str, ...] = ("SIM",), edge: float = 0.9) -> None:
        self.symbols = symbols
        self.edge = edge

    def signals_for_day(
        self,
        day: str,
        *,
        bars_by_symbol: dict[str, list[Any]],
        universe: tuple[str, ...],
        next_day: str | None,
    ) -> list[V2Signal]:
        out: list[V2Signal] = []
        for symbol in self.symbols:
            if symbol not in universe:
                continue
            bars = bars_by_symbol.get(symbol, [])
            if not bars:
                continue
            last = bars[-1]
            close = float(last["close"])
            exec_px = None
            if next_day is not None:
                # open(D+1) si el provider lo conoce vía barras PIT (no debería: next
                # no está en PIT). En tests lo inyectamos desde el calendario del bucle
                # solo como precio de ejecución declarado en la señal (contrato motor).
                # El bucle pasa next_day; el provider de fixture mira bars_by_symbol
                # ya clampados — así que open D+1 NO está. Usamos close como proxy
                # en la señal y el fill real del bucle usa open de la barra completa.
                exec_px = close
            bar_ts = f"{day}T00:00:00Z"
            out.append(
                V2Signal(
                    symbol,
                    "BUY",
                    price=close,
                    atr=2.0,
                    edge=self.edge,
                    sector="tech",
                    liquidity_notional=1_000_000.0,
                    strategy_version="st-sim",
                    strategy_definition_id="st-sim",
                    signal_id=f"sig-{symbol}-{day}",
                    bar_timestamp=bar_ts,
                    valid_until="2099-01-01T00:00:00Z",
                    execution_price=exec_px,
                )
            )
        return out


def test_honesty_labels() -> None:
    assert honesty_label_for("A") == "hindsight"
    assert honesty_label_for("B") == "walk-forward"


def test_sim_clock_allows_only_leq_d() -> None:
    clock = SimClock.from_day("2026-06-01")
    assert clock.allows("2026-06-01")
    assert clock.allows("2026-05-31")
    assert not clock.allows("2026-06-02")
    assert not clock.allows("")


def test_no_lookahead_future_bar_does_not_change_window() -> None:
    """Inyectar una barra D+k no altera el conjunto visible en D."""
    as_of = "2026-06-01"
    past = [_bar("2026-05-30", close=90.0), _bar("2026-06-01", close=100.0)]
    with_future = [*past, _bar("2026-06-02", close=999.0), _bar("2026-12-01", close=1.0)]

    baseline = bars_as_of(past, as_of)
    polluted = bars_as_of(with_future, as_of)

    assert [b["timestamp"][:10] for b in baseline] == ["2026-05-30", "2026-06-01"]
    assert [b["timestamp"][:10] for b in polluted] == ["2026-05-30", "2026-06-01"]
    assert [b["close"] for b in baseline] == [b["close"] for b in polluted]
    assert baseline[-1]["close"] == polluted[-1]["close"] == 100.0


def test_bars_as_of_accepts_sim_clock() -> None:
    bars = [_bar("2026-01-01"), _bar("2026-01-03")]
    clock = SimClock.from_day("2026-01-02")
    kept = bars_as_of(bars, clock)
    assert len(kept) == 1
    assert kept[0]["timestamp"][:10] == "2026-01-01"


def test_input_hash_deterministic_and_order_insensitive_policy_keys() -> None:
    a = SimRunInputs(
        policy={"enabled": True, "buyNotionalMax": 1000, "maxOpenPositions": 5},
        mode="A",
        t0="2025-06-01",
        t1="2026-06-01",
        universe=("AAA", "BBB"),
        seed=7,
    )
    b = SimRunInputs(
        policy={"maxOpenPositions": 5, "buyNotionalMax": 1000, "enabled": True},
        mode="A",
        t0="2025-06-01",
        t1="2026-06-01",
        universe=("AAA", "BBB"),
        seed=7,
    )
    assert input_hash(a) == input_hash(b)
    assert len(input_hash(a)) == 64


def test_input_hash_changes_when_seed_or_mode_changes() -> None:
    base = SimRunInputs(
        policy={"enabled": False},
        mode="A",
        t0="2025-01-01",
        t1="2025-12-31",
        universe=("X",),
        seed=1,
    )
    other_seed = SimRunInputs(
        policy={"enabled": False},
        mode="A",
        t0="2025-01-01",
        t1="2025-12-31",
        universe=("X",),
        seed=2,
    )
    mode_b = SimRunInputs(
        policy={"enabled": False},
        mode="B",
        t0="2025-01-01",
        t1="2025-12-31",
        universe=("X",),
        seed=1,
    )
    assert input_hash(base) != input_hash(other_seed)
    assert input_hash(base) != input_hash(mode_b)


def test_input_hash_changes_when_code_version_changes() -> None:
    base = make_sim_run_inputs(
        policy={"enabled": False},
        mode="A",
        t0="2025-01-01",
        t1="2025-12-31",
        universe=("X",),
        code_version="pkg-1",
    )
    other = make_sim_run_inputs(
        policy={"enabled": False},
        mode="A",
        t0="2025-01-01",
        t1="2025-12-31",
        universe=("X",),
        code_version="pkg-2",
    )
    assert input_hash(base) != input_hash(other)


def test_universe_normalized_order_and_dedupe() -> None:
    assert normalize_universe(("BBB", "AAA", "BBB", " aaa ")) == ("AAA", "BBB", "aaa")
    a = make_sim_run_inputs(
        policy={"enabled": False},
        mode="A",
        t0="2025-01-01",
        t1="2025-06-01",
        universe=("BBB", "AAA"),
        code_version="fixed",
    )
    b = make_sim_run_inputs(
        policy={"enabled": False},
        mode="A",
        t0="2025-01-01",
        t1="2025-06-01",
        universe=("AAA", "BBB"),
        code_version="fixed",
    )
    assert a.universe == ("AAA", "BBB")
    assert input_hash(a) == input_hash(b)


def test_validate_sim_run_inputs_rejects_bad_window_and_capital() -> None:
    with pytest.raises(ValueError, match="t0"):
        validate_sim_run_inputs(
            SimRunInputs(
                policy={},
                mode="A",
                t0="2026-06-02",
                t1="2026-06-01",
                universe=("X",),
            )
        )
    with pytest.raises(ValueError, match="initial_capital"):
        validate_sim_run_inputs(
            SimRunInputs(
                policy={},
                mode="A",
                t0="2026-01-01",
                t1="2026-06-01",
                universe=("X",),
                initial_capital=0,
            )
        )
    with pytest.raises(ValueError, match="slippage"):
        validate_sim_run_inputs(
            SimRunInputs(
                policy={},
                mode="A",
                t0="2026-01-01",
                t1="2026-06-01",
                universe=("X",),
                slippage_bps=-1,
            )
        )


def test_empty_artifact_carries_hash_and_hindsight_label() -> None:
    inputs = SimRunInputs(
        policy={"enabled": True, "buyNotionalMax": 500},
        mode="A",
        t0="2025-06-13",
        t1="2026-06-13",
        universe=("SIM",),
    )
    art = empty_artifact(inputs)
    assert art.schema_version == SCHEMA_VERSION
    assert art.input_hash == input_hash(inputs)
    assert art.honesty_label == "hindsight"
    assert art.daily_curve == ()
    assert art.portfolio_feedback is None


def test_resolve_code_version_non_empty() -> None:
    assert resolve_code_version()
    assert isinstance(resolve_code_version(), str)


def test_virtual_book_buy_sell_equity() -> None:
    book = VirtualBook(cash=10_000.0)
    assert book.apply_buy("AAA", 10, 100.0) is True
    assert book.cash == pytest.approx(9_000.0)
    assert book.positions["AAA"] == 10
    book.mark_to_market({"AAA": 110.0})
    assert book.equity() == pytest.approx(9_000.0 + 1_100.0)
    book.apply_sell("AAA", 10, 110.0)
    assert "AAA" not in book.positions
    assert book.cash == pytest.approx(10_100.0)


def test_virtual_book_apply_buy_fail_closed_insufficient_cash() -> None:
    book = VirtualBook(cash=100.0)
    assert book.apply_buy("AAA", 2, 100.0) is False
    assert book.cash == pytest.approx(100.0)
    assert book.positions == {}


def test_run_mode_a_parity_with_plan_v2_tick() -> None:
    """Mismos inputs ⇒ mismas aprobaciones que un tick hermético directo."""
    day = "2026-06-01"
    next_day = "2026-06-02"
    bars = {
        "SIM": [
            _bar("2026-05-30", close=98.0, open_=97.0),
            _bar(day, close=100.0, open_=99.0),
            _bar(next_day, close=101.0, open_=100.5),
        ]
    }
    payload = _policy_payload(enabled=True)
    inputs = make_sim_run_inputs(
        policy=payload,
        mode="A",
        t0=day,
        t1=next_day,
        universe=("SIM",),
        code_version="parity-test",
        slippage_bps=0.0,
    )
    provider = _FixtureSignalProvider(symbols=("SIM",))
    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=provider,
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    assert art.honesty_label == "hindsight"
    assert len(art.daily_curve) == 2

    # Tick hermético equivalente al primer día (libro vacío, close=100).
    policy = policy_from_dict("sim-walk", payload)
    signal = provider.signals_for_day(
        day,
        bars_by_symbol={"SIM": bars_as_of(bars["SIM"], day)},
        universe=("SIM",),
        next_day=next_day,
    )[0]
    snap = build_worker_snapshot(
        account_id="sim-walk",
        equity=inputs.initial_capital,
        cash=inputs.initial_capital,
        open_positions={},
        entry_prices={},
        marks={},
        regime="BULL_TREND",
        risk_budget_pct=risk_budget_pct_for_snapshot(6.0, policy),
    )
    direct = plan_v2_tick(
        snapshot=snap,
        signals=[signal],
        regime="BULL_TREND",
        as_of=f"{day}T23:59:59Z",
        actor="sim-walk-mode-a",
        portfolio_policy=policy,
        tunables=V2Tunables(top_n=5, min_edge=0.1),
    )
    day0 = art.daily_curve[0]
    assert set(day0["approvedBuys"]) == set(direct.approved_symbols)
    assert day0["decisions"] == len(direct.decisions)


def test_no_lookahead_future_bar_does_not_change_decision() -> None:
    """Barras futuras no cambian la decisión de plan_v2_tick en D."""
    day = "2026-06-01"
    next_day = "2026-06-02"
    past = [
        _bar("2026-05-30", close=98.0, open_=97.0),
        _bar(day, close=100.0, open_=99.0),
        _bar(next_day, close=101.0, open_=100.5),
    ]
    polluted = [
        *past,
        _bar("2026-06-03", close=999.0, open_=998.0),
        _bar("2026-12-01", close=1.0, open_=1.0),
    ]
    payload = _policy_payload(enabled=True)
    inputs = make_sim_run_inputs(
        policy=payload,
        mode="A",
        t0=day,
        t1=next_day,
        universe=("SIM",),
        code_version="nolook-test",
        slippage_bps=0.0,
    )
    provider = _FixtureSignalProvider(symbols=("SIM",))
    clean = run_mode_a(
        inputs,
        bars_by_symbol={"SIM": past},
        signal_provider=provider,
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    dirty = run_mode_a(
        inputs,
        bars_by_symbol={"SIM": polluted},
        signal_provider=provider,
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    assert clean.daily_curve[0]["approvedBuys"] == dirty.daily_curve[0]["approvedBuys"]
    assert clean.daily_curve[0]["decisions"] == dirty.daily_curve[0]["decisions"]
    assert clean.daily_curve[0]["vetoReasonCodes"] == dirty.daily_curve[0]["vetoReasonCodes"]


def test_fill_at_open_d1_not_close_d() -> None:
    """Cash/posición cambian en D+1 open, no en close D; REFERENCE_COSTS aplicado."""
    d0, d1 = "2026-06-01", "2026-06-02"
    open_d1 = 100.0
    bars = {
        "SIM": [
            _bar(d0, close=100.0, open_=99.0),
            _bar(d1, close=105.0, open_=open_d1),
        ]
    }
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0=d0,
        t1=d1,
        universe=("SIM",),
        code_version="fill-test",
        initial_capital=100_000.0,
        slippage_bps=float(REFERENCE_COSTS.slippage_bps),
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_FixtureSignalProvider(symbols=("SIM",)),
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    day0, day1 = art.daily_curve[0], art.daily_curve[1]
    # Decisión en D0; sin fill aún → cash intacto, posición vacía.
    assert day0["approvedBuys"] == ["SIM"]
    assert day0["positions"] == {}
    assert day0["cash"] == pytest.approx(100_000.0)
    assert day0["queuedFills"]
    assert day0["queuedFills"][0]["fillDay"] == d1
    assert day0["queuedFills"][0]["status"] == "queued_open_d1"
    # Fill en open D1 con REFERENCE_COSTS (slip+spread/2 + comisión).
    assert day1["fills"]
    fill = day1["fills"][0]
    assert fill["status"] == "filled"
    assert fill["open"] == pytest.approx(open_d1)
    expected_fill = buy_fill_price(open_d1, REFERENCE_COSTS)
    assert fill["fillPrice"] == pytest.approx(expected_fill)
    qty = float(fill["quantity"])
    expected_commission = commission_for(qty * expected_fill, REFERENCE_COSTS)
    assert fill["commission"] == pytest.approx(expected_commission)
    assert "SIM" in day1["positions"]
    assert day1["cash"] == pytest.approx(
        100_000.0 - qty * expected_fill - expected_commission
    )


@pytest.mark.asyncio
async def test_run_mode_a_isolation_active_policy_unchanged() -> None:
    active = InMemoryPortfolioAutoPolicyStore()
    await active.save(
        policy_from_dict("acc-1", {"enabled": True, "buyNotionalMax": 777})
    )
    before = (await active.load("acc-1")).to_dict()
    d0, d1 = "2026-06-01", "2026-06-02"
    bars = {
        "SIM": [
            _bar(d0, close=100.0, open_=99.0),
            _bar(d1, close=101.0, open_=100.0),
        ]
    }
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0=d0,
        t1=d1,
        universe=("SIM",),
        code_version="iso-async",
    )
    run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_FixtureSignalProvider(symbols=("SIM",)),
        account_id="acc-1",
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    after = (await active.load("acc-1")).to_dict()
    assert after == before


def test_run_mode_a_deterministic_curve_and_hash() -> None:
    d0, d1 = "2026-06-01", "2026-06-02"
    bars = {
        "SIM": [
            _bar(d0, close=100.0, open_=99.0),
            _bar(d1, close=101.0, open_=100.0),
        ]
    }
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0=d0,
        t1=d1,
        universe=("SIM",),
        code_version="det-test",
        seed=42,
    )
    provider = _FixtureSignalProvider(symbols=("SIM",))
    a = run_mode_a(
        inputs, bars_by_symbol=bars, signal_provider=provider, regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    b = run_mode_a(
        inputs, bars_by_symbol=bars, signal_provider=provider, regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    assert a.input_hash == b.input_hash == input_hash(inputs)
    assert a.daily_curve == b.daily_curve
    assert a.metrics is not None and b.metrics is not None
    assert a.metrics == b.metrics
    assert a.schema_version == b.schema_version == "dia-d-sim-walk-v6"


def test_run_mode_a_rejects_mode_b() -> None:
    inputs = make_sim_run_inputs(
        policy=_policy_payload(),
        mode="B",
        t0="2026-06-01",
        t1="2026-06-02",
        universe=("SIM",),
        code_version="mode-b",
    )
    with pytest.raises(ValueError, match="mode A"):
        run_mode_a(
            inputs,
            bars_by_symbol={"SIM": [_bar("2026-06-01"), _bar("2026-06-02")]},
            signal_provider=_FixtureSignalProvider(),
            regime="BULL_TREND",
                    allow_legacy_calendar=True,
)


def test_schema_version_is_v6() -> None:
    assert SCHEMA_VERSION == "dia-d-sim-walk-v6"


def test_artifact_honesty_portfolio_feedback_null() -> None:
    d0, d1 = "2026-06-01", "2026-06-02"
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0=d0,
        t1=d1,
        universe=("SIM",),
        code_version="honesty",
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol={
            "SIM": [_bar(d0, close=100.0, open_=99.0), _bar(d1, close=101.0, open_=100.0)]
        },
        signal_provider=_FixtureSignalProvider(symbols=("SIM",)),
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    assert art.schema_version == "dia-d-sim-walk-v6"
    assert art.portfolio_feedback is None
    assert art.honesty_label == "hindsight"
    assert art.metrics is not None
    assert art.metrics["returnBasis"] == "net_reference_costs"
    assert art.metrics["curveBasis"] == "mark_to_market_virtual_book"
    assert art.metrics["costModel"]["tradingCost"] is True
    assert art.metrics["costModel"]["commissions"] is True
    assert art.metrics["costModel"]["model"] == "REFERENCE_COSTS"
    assert art.contrast is None
    notes_blob = " ".join(art.notes).lower()
    assert "cost" in notes_blob or "slippage" in notes_blob or "reference_costs" in notes_blob
    assert "señal" in notes_blob or "signal" in notes_blob
    assert EDGE_BASIS_NOTE in art.notes
    assert "edge_basis=constant_binding" in " ".join(art.notes)


def test_run_mode_a_should_abort_stops_between_days() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 6)]
    bars = {
        "SIM": [
            _bar(day, close=100.0 + i, open_=99.0 + i) for i, day in enumerate(days)
        ]
    }
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0=days[0],
        t1=days[-1],
        universe=("SIM",),
        code_version="abort",
    )
    calls = {"n": 0}

    def _abort() -> bool:
        calls["n"] += 1
        return calls["n"] > 2

    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_FixtureSignalProvider(symbols=("SIM",)),
        regime="BULL_TREND",
        should_abort=_abort,
            allow_legacy_calendar=True,
)
    assert art.aborted is True
    assert art.used_trading_days is not None
    assert art.used_trading_days < 5
    assert any("abortado" in note.lower() for note in art.notes)


def test_run_mode_a_cupo_veto_after_buy_fill_same_utc_day() -> None:
    """Con buyNotionalDayMax bajo: tras un fill BUY, otro BUY el mismo día UTC ⇒ cupo."""
    payload = _policy_payload(
        enabled=True,
        buyNotionalMax=80,
        buyNotionalDayMax=100,
    )
    bars = {
        "AAA": [
            _bar("2026-06-01", close=100.0, open_=99.0),
            _bar("2026-06-02", close=100.0, open_=100.0),
            _bar("2026-06-03", close=101.0, open_=100.0),
        ],
        "BBB": [
            _bar("2026-06-01", close=100.0, open_=99.0),
            _bar("2026-06-02", close=100.0, open_=100.0),
            _bar("2026-06-03", close=101.0, open_=100.0),
        ],
    }

    class _SeqProvider:
        def signals_for_day(
            self,
            day: str,
            *,
            bars_by_symbol: dict[str, list[Any]],
            universe: tuple[str, ...],
            next_day: str | None,
        ) -> list[V2Signal]:
            if day == "2026-06-01":
                symbols: tuple[str, ...] = ("AAA",)
            elif day == "2026-06-02":
                symbols = ("BBB",)
            else:
                return []
            return _FixtureSignalProvider(symbols=symbols).signals_for_day(
                day,
                bars_by_symbol=bars_by_symbol,
                universe=universe,
                next_day=next_day,
            )

    inputs = make_sim_run_inputs(
        policy=payload,
        mode="A",
        t0="2026-06-01",
        t1="2026-06-03",
        universe=("AAA", "BBB"),
        code_version="cupo-test",
        slippage_bps=0.0,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_SeqProvider(),
        regime="BULL_TREND",
        build_snapshot=_snap_with_sectors,
            allow_legacy_calendar=True,
)
    day0, day1 = art.daily_curve[0], art.daily_curve[1]
    assert day0["approvedBuys"] == ["AAA"]
    assert day1["fills"] and day1["fills"][0]["status"] == "filled"
    assert day1["approvedBuys"] == []
    assert PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED in day1["vetoReasonCodes"]
    assert PORTFOLIO_BUY_BUDGET_UNMEASURED not in day1["vetoReasonCodes"]
    assert day1.get("daySpent", 0) > 0


def test_run_mode_a_without_cupos_no_unmeasured() -> None:
    """Sin cupos día/semana el veto unmeasured de presupuesto no aparece."""
    payload = _policy_payload(enabled=True)
    assert "buyNotionalDayMax" not in payload
    bars = {
        "SIM": [
            _bar("2026-06-01", close=100.0, open_=99.0),
            _bar("2026-06-02", close=101.0, open_=100.0),
        ]
    }
    inputs = make_sim_run_inputs(
        policy=payload,
        mode="A",
        t0="2026-06-01",
        t1="2026-06-02",
        universe=("SIM",),
        code_version="no-cupo",
        slippage_bps=0.0,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_FixtureSignalProvider(symbols=("SIM",)),
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    for row in art.daily_curve:
        assert PORTFOLIO_BUY_BUDGET_UNMEASURED not in row["vetoReasonCodes"]
    assert art.daily_curve[0]["approvedBuys"] == ["SIM"]


def test_run_mode_a_sell_on_stop_cross_and_hold_without() -> None:
    """close(D) cruza stop ⇒ approvedSells + fill open(D+1); sin cruce ⇒ no SELL."""
    payload = _policy_payload(enabled=True)

    class _BuyOnce(_FixtureSignalProvider):
        def signals_for_day(
            self,
            day: str,
            *,
            bars_by_symbol: dict[str, list[Any]],
            universe: tuple[str, ...],
            next_day: str | None,
        ) -> list[V2Signal]:
            if day != "2026-06-01":
                return []
            return super().signals_for_day(
                day,
                bars_by_symbol=bars_by_symbol,
                universe=universe,
                next_day=next_day,
            )

    # Stop ~ entry−1.5·ATR = 97 con atr=2; close 90 + low 89 dispara structural_stop.
    stop_bars = {
        "SIM": [
            _bar("2026-06-01", close=100.0, open_=99.0),
            _bar("2026-06-02", close=100.0, open_=100.0),
            _bar("2026-06-03", close=90.0, open_=100.0, low=89.0, high=101.0),
            _bar("2026-06-04", close=91.0, open_=90.0),
        ]
    }
    stop_inputs = make_sim_run_inputs(
        policy=payload,
        mode="A",
        t0="2026-06-01",
        t1="2026-06-04",
        universe=("SIM",),
        code_version="sell-stop",
        slippage_bps=0.0,
    )
    stop_art = run_mode_a(
        stop_inputs,
        bars_by_symbol=stop_bars,
        signal_provider=_BuyOnce(symbols=("SIM",)),
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    d2, d3 = stop_art.daily_curve[2], stop_art.daily_curve[3]
    cash_before_sell = stop_art.daily_curve[2]["cash"]
    qty_before = stop_art.daily_curve[2]["positions"]["SIM"]
    assert d2["approvedSells"] == ["SIM"]
    assert "structural_stop" in d2["exitReasonCodes"]
    assert d3["fills"]
    sell = d3["fills"][0]
    assert sell["side"] == "SELL"
    assert sell["status"] == "filled"
    assert "SIM" not in d3["positions"]
    assert d3["cash"] > cash_before_sell
    assert sell["quantity"] == pytest.approx(qty_before)

    # Hold: marcas cerca de entry, sin extremos que activen stop/T1.
    hold_bars = {
        "SIM": [
            _bar("2026-06-01", close=100.0, open_=99.0),
            _bar("2026-06-02", close=100.0, open_=100.0, low=99.5, high=100.5),
            _bar("2026-06-03", close=100.2, open_=100.0, low=99.5, high=100.5),
            _bar("2026-06-04", close=100.3, open_=100.2, low=99.5, high=100.5),
        ]
    }
    hold_inputs = make_sim_run_inputs(
        policy=payload,
        mode="A",
        t0="2026-06-01",
        t1="2026-06-04",
        universe=("SIM",),
        code_version="sell-hold",
        slippage_bps=0.0,
    )
    hold_art = run_mode_a(
        hold_inputs,
        bars_by_symbol=hold_bars,
        signal_provider=_BuyOnce(symbols=("SIM",)),
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    for row in hold_art.daily_curve[2:]:
        assert row["approvedSells"] == []
        assert not any(f.get("side") == "SELL" for f in row["fills"])
    assert "SIM" in hold_art.daily_curve[-1]["positions"]


def test_run_mode_a_pit_regime_differs_from_forced_bull() -> None:
    """Sin override, historial corto ⇒ UNKNOWN / regime_invalid; con BULL hay BUY."""
    bars = {
        "SIM": [
            _bar("2026-06-01", close=100.0, open_=99.0),
            _bar("2026-06-02", close=101.0, open_=100.0),
        ]
    }
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0="2026-06-01",
        t1="2026-06-02",
        universe=("SIM",),
        code_version="regime-pit",
        slippage_bps=0.0,
    )
    provider = _FixtureSignalProvider(symbols=("SIM",))
    forced = run_mode_a(
        inputs, bars_by_symbol=bars, signal_provider=provider, regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    pit = run_mode_a(inputs, bars_by_symbol=bars, signal_provider=provider, allow_legacy_calendar=True)
    assert forced.daily_curve[0]["regime"] == "BULL_TREND"
    assert forced.daily_curve[0]["approvedBuys"] == ["SIM"]
    assert pit.daily_curve[0]["regime"] != "BULL_TREND"
    assert pit.daily_curve[0]["regime"] == "UNKNOWN"
    assert pit.daily_curve[0]["approvedBuys"] == []
    assert "regime_invalid" in pit.daily_curve[0]["vetoReasonCodes"]


def test_run_mode_a_fill_skipped_insufficient_cash() -> None:
    """Fill path: qty inasequible ⇒ skipped_insufficient_cash; cash/qty intactos."""
    emitted = {"once": False}

    def _oversized_plan(**_kwargs: Any) -> Any:
        class _Plan:
            def __init__(self, decisions: list[Any]) -> None:
                self.decisions = decisions
                self.journal_entries: list[Any] = []

        if emitted["once"]:
            return _Plan([])
        emitted["once"] = True
        trade_plan = SimpleNamespace(
            quantity=50.0,
            entry=100.0,
            to_dict=lambda: {
                "quantity": 50.0,
                "entry": 100.0,
                "structuralStop": 97.0,
                "direction": "long",
                "instrumentId": "SIM",
                "status": "TRIGGERED",
            },
        )
        decision = SimpleNamespace(
            approved=True,
            instrument_id="SIM",
            reason_codes=(),
            trade_plan=trade_plan,
            allocation={"quantity": 50.0},
        )
        return _Plan([decision])

    class _SilentProvider:
        def signals_for_day(self, day: str, **_kwargs: Any) -> list[V2Signal]:
            return []

    bars = {
        "SIM": [
            _bar("2026-06-01", close=100.0, open_=99.0),
            _bar("2026-06-02", close=100.0, open_=100.0),
        ]
    }
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0="2026-06-01",
        t1="2026-06-02",
        universe=("SIM",),
        code_version="cash-skip",
        initial_capital=1_000.0,
        slippage_bps=0.0,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_SilentProvider(),
        regime="BULL_TREND",
        plan_tick=_oversized_plan,
            allow_legacy_calendar=True,
)
    day1 = art.daily_curve[1]
    assert day1["fills"]
    assert day1["fills"][0]["status"] == "skipped_insufficient_cash"
    assert day1["cash"] == pytest.approx(1_000.0)
    assert day1["positions"] == {}


def test_run_mode_a_truncates_when_max_trading_days_smaller() -> None:
    bars = {
        "SIM": [_bar(f"2026-06-{day:02d}") for day in range(1, 8)]
    }
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0="2026-06-01",
        t1="2026-06-07",
        universe=("SIM",),
        code_version="trunc",
        max_trading_days=3,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_FixtureSignalProvider(symbols=("SIM",)),
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    assert art.truncated is True
    assert art.requested_trading_days == 7
    assert art.used_trading_days == 3
    assert len(art.daily_curve) == 3
    assert art.portfolio_feedback is None


def test_accumulate_score_failures_dedupes_and_caps() -> None:
    dest: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    counters: dict[str, int] = {"total": 0, "truncated": 0}
    row_a = {
        "symbol": "AAA",
        "strategyDefinitionId": "st-1",
        "reason": "no_bars",
    }
    row_b = {
        "symbol": "BBB",
        "strategyDefinitionId": "st-2",
        "reason": "score_error",
    }
    accumulate_score_failures(
        dest,
        seen,
        [row_a, row_a, row_b],
        max_rows=1,
        counters=counters,
    )
    assert counters["total"] == 3
    assert len(dest) == 1
    assert dest[0]["symbol"] == "AAA"
    assert counters["truncated"] == 1
    # Second batch: duplicate of kept + new unique beyond cap.
    accumulate_score_failures(
        dest,
        seen,
        [row_a, {"symbol": "CCC", "strategyDefinitionId": "st-3", "reason": "x"}],
        max_rows=1,
        counters=counters,
    )
    assert counters["total"] == 5
    assert len(dest) == 1
    assert counters["truncated"] == 2
    assert SCORE_FAILURES_MAX >= 1


class _BuyOnFirstDay(_FixtureSignalProvider):
    def __init__(self, *, day: str = "2026-06-01", **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._day = day

    def signals_for_day(
        self,
        day: str,
        *,
        bars_by_symbol: dict[str, list[Any]],
        universe: tuple[str, ...],
        next_day: str | None,
    ) -> list[V2Signal]:
        if day != self._day:
            return []
        return super().signals_for_day(
            day,
            bars_by_symbol=bars_by_symbol,
            universe=universe,
            next_day=next_day,
        )


def _target_bars() -> dict[str, list[dict[str, Any]]]:
    """Trayectoria con T1 (≈103) y T2 (≈106) y cierre siempre por encima de targets."""
    return {
        "SIM": [
            _bar("2026-06-01", close=100.0, open_=99.0, low=98.5, high=100.5),
            _bar("2026-06-02", close=100.0, open_=100.0, low=99.5, high=100.5),
            _bar("2026-06-03", close=104.0, open_=100.0, low=99.5, high=104.5),
            _bar("2026-06-04", close=104.2, open_=104.0, low=103.5, high=104.8),
            _bar("2026-06-05", close=107.0, open_=104.5, low=104.0, high=107.5),
            _bar("2026-06-06", close=106.5, open_=107.0, low=105.5, high=107.2),
            _bar("2026-06-07", close=108.0, open_=106.8, low=106.0, high=108.2),
            _bar("2026-06-08", close=108.5, open_=108.0, low=107.5, high=108.8),
        ]
    }


def test_run_mode_a_targets_execute_once_moderate_policy() -> None:
    """T1 (30%) y T2 (30% del resto) se ejecutan UNA vez; sin ventas repetidas."""
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0="2026-06-01",
        t1="2026-06-08",
        universe=("SIM",),
        code_version="targets-once-moderate",
        slippage_bps=0.0,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=_target_bars(),
        signal_provider=_BuyOnFirstDay(symbols=("SIM",)),
        regime="BULL_TREND",
        tunables=V2Tunables(top_n=5, min_edge=0.1, exit_template="moderate"),
        allow_legacy_calendar=True,
    )
    curve = art.daily_curve
    initial_qty = curve[1]["positions"]["SIM"]
    assert initial_qty > 0

    assert curve[2]["approvedSells"] == ["SIM"]
    assert "target_1" in curve[2]["exitReasonCodes"]
    sell_t1 = next(f for f in curve[3]["fills"] if f["side"] == "SELL")
    assert sell_t1["exitReasonCodes"][0] == "target_1"
    assert sell_t1["quantity"] == pytest.approx(initial_qty * 0.30, abs=1e-3)
    assert curve[3]["positions"]["SIM"] == pytest.approx(initial_qty * 0.70, abs=1e-3)
    assert curve[3]["approvedSells"] == []

    assert curve[4]["approvedSells"] == ["SIM"]
    assert "target_2" in curve[4]["exitReasonCodes"]
    sell_t2 = next(f for f in curve[5]["fills"] if f["side"] == "SELL")
    assert sell_t2["exitReasonCodes"][0] == "target_2"
    remaining_after_t1 = curve[3]["positions"]["SIM"]
    assert sell_t2["quantity"] == pytest.approx(remaining_after_t1 * 0.30, abs=1e-3)
    assert curve[5]["positions"]["SIM"] == pytest.approx(initial_qty * 0.49, abs=1e-3)

    for row in curve[6:]:
        assert row["approvedSells"] == []
        assert not any(f.get("side") == "SELL" for f in row["fills"])
        assert "target_1" not in row["exitReasonCodes"]
        assert "target_2" not in row["exitReasonCodes"]
    assert "SIM" in curve[-1]["positions"]


def test_run_mode_a_holds_full_book_while_thesis_valid() -> None:
    """En el viaje DÍA-D, T1/T2 no recortan si la tesis sigue válida."""
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0="2026-06-01",
        t1="2026-06-08",
        universe=("SIM",),
        code_version="hold-while-thesis-valid",
        slippage_bps=0.0,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=_target_bars(),
        signal_provider=_BuyOnFirstDay(symbols=("SIM",)),
        regime="BULL_TREND",
        tunables=V2Tunables(top_n=5, min_edge=0.1, exit_template="moderate"),
        allow_legacy_calendar=True,
        hold_while_thesis_valid=True,
    )
    curve = art.daily_curve
    initial_qty = curve[1]["positions"]["SIM"]
    assert initial_qty > 0
    for row in curve[2:]:
        assert "target_1" not in row["exitReasonCodes"]
        assert "target_2" not in row["exitReasonCodes"]
        assert not any(f.get("side") == "SELL" for f in row["fills"])
        assert row["positions"]["SIM"] == pytest.approx(initial_qty, abs=1e-3)
    assert any("T1/T2" in note for note in art.notes)


def test_run_mode_a_targets_close_full_conservative_without_dust() -> None:
    """Conservative: T1 50%, T2 100% del resto ⇒ cierre completo sin polvo."""
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0="2026-06-01",
        t1="2026-06-08",
        universe=("SIM",),
        code_version="targets-once-conservative",
        slippage_bps=0.0,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=_target_bars(),
        signal_provider=_BuyOnFirstDay(symbols=("SIM",)),
        regime="BULL_TREND",
        tunables=V2Tunables(top_n=5, min_edge=0.1, exit_template="conservative"),
        allow_legacy_calendar=True,
    )
    curve = art.daily_curve
    initial_qty = curve[1]["positions"]["SIM"]
    assert curve[2]["approvedSells"] == ["SIM"]
    sell_t1 = next(f for f in curve[3]["fills"] if f["side"] == "SELL")
    assert sell_t1["exitReasonCodes"][0] == "target_1"
    assert sell_t1["quantity"] == pytest.approx(initial_qty * 0.50, abs=1e-3)
    assert curve[3]["positions"]["SIM"] == pytest.approx(initial_qty * 0.50, abs=1e-3)

    assert curve[4]["approvedSells"] == ["SIM"]
    sell_t2 = next(f for f in curve[5]["fills"] if f["side"] == "SELL")
    assert sell_t2["exitReasonCodes"][0] == "target_2"
    assert sell_t2["quantity"] == pytest.approx(curve[3]["positions"]["SIM"], abs=1e-3)
    assert "SIM" not in curve[5]["positions"]
    for row in curve[6:]:
        assert "SIM" not in row["positions"]
        assert row["approvedSells"] == []
        assert not any(f.get("side") == "SELL" for f in row["fills"])


def test_run_mode_a_stop_after_partial_target_still_closes_rest() -> None:
    """Tras T1 parcial, el stop estructural sigue cerrando el resto sin residuo."""
    bars = {
        "SIM": [
            _bar("2026-06-01", close=100.0, open_=99.0, low=98.5, high=100.5),
            _bar("2026-06-02", close=100.0, open_=100.0, low=99.5, high=100.5),
            _bar("2026-06-03", close=104.0, open_=100.0, low=99.5, high=104.5),
            _bar("2026-06-04", close=96.0, open_=104.0, low=95.0, high=104.8),
            _bar("2026-06-05", close=97.0, open_=96.0, low=96.0, high=98.0),
        ]
    }
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0="2026-06-01",
        t1="2026-06-05",
        universe=("SIM",),
        code_version="stop-after-t1",
        slippage_bps=0.0,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_BuyOnFirstDay(symbols=("SIM",)),
        regime="BULL_TREND",
        tunables=V2Tunables(top_n=5, min_edge=0.1, exit_template="moderate"),
        allow_legacy_calendar=True,
    )
    curve = art.daily_curve
    initial_qty = curve[1]["positions"]["SIM"]
    fill_t1 = next(f for f in curve[3]["fills"] if f["side"] == "SELL")
    assert fill_t1["exitReasonCodes"][0] == "target_1"
    remaining = curve[3]["positions"]["SIM"]
    assert remaining == pytest.approx(initial_qty * 0.70, abs=1e-3)

    assert curve[3]["approvedSells"] == ["SIM"]
    assert "structural_stop" in curve[3]["exitReasonCodes"]
    fill_stop = next(f for f in curve[4]["fills"] if f["side"] == "SELL")
    assert fill_stop["exitReasonCodes"][0] == "structural_stop"
    assert fill_stop["quantity"] == pytest.approx(remaining, abs=1e-3)
    assert "SIM" not in curve[4]["positions"]
    assert curve[-1]["positions"] == {}


def test_run_mode_a_strategy_exit_fires_thesis_invalidation() -> None:
    """La regla de salida de la estrategia que abrió la posición cierra con thesis_invalidation."""
    executable = {
        "id": "preset:sma_crossover_exit",
        "version": 1,
        "presetKey": "sma_crossover",
        "indicatorSpecs": [
            {"definitionId": "sma", "parameters": {"period": 2}},
            {"definitionId": "sma", "parameters": {"period": 4}},
        ],
        "entries": {
            "operator": "all",
            "rules": [
                {
                    "type": "indicator_cross",
                    "leftSpec": {"definitionId": "sma", "parameters": {"period": 2}},
                    "rightSpec": {"definitionId": "sma", "parameters": {"period": 4}},
                    "direction": "bullish",
                    "signalKind": "entry_long",
                }
            ],
        },
        "exits": {
            "operator": "all",
            "rules": [
                {
                    "type": "indicator_cross",
                    "leftSpec": {"definitionId": "sma", "parameters": {"period": 2}},
                    "rightSpec": {"definitionId": "sma", "parameters": {"period": 4}},
                    "direction": "bearish",
                    "signalKind": "exit",
                }
            ],
        },
    }

    class _StrategyExitProvider(_BuyOnFirstDay):
        def executable_for_symbol(self, symbol: str) -> dict[str, Any] | None:
            return executable if symbol == "SIM" else None

    closes = [10.0, 10.02, 10.04, 10.06, 10.08, 10.06, 10.02, 9.98, 9.95]
    bars = {
        "SIM": [
            _bar(
                f"2026-06-{i:02d}",
                close=px,
                open_=px,
                low=px - 0.02,
                high=px + 0.02,
            )
            for i, px in enumerate(closes, start=1)
        ]
    }
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0="2026-06-01",
        t1="2026-06-09",
        universe=("SIM",),
        code_version="strategy-exit-thesis-invalidation",
        slippage_bps=0.0,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_StrategyExitProvider(symbols=("SIM",)),
        regime="BULL_TREND",
        tunables=V2Tunables(top_n=5, min_edge=0.1, exit_template="moderate"),
        allow_legacy_calendar=True,
    )
    curve = art.daily_curve
    assert curve[1]["positions"]["SIM"] > 0
    # Cruce bajista SMA2/SMA4 en 2026-06-07 ⇒ venta aprobada ese día, fill D+1.
    assert "SIM" not in curve[2]["approvedSells"]
    assert "SIM" in curve[6]["approvedSells"]
    assert "thesis_invalidation" in curve[6]["exitReasonCodes"]
    sell = next(f for f in curve[7]["fills"] if f["side"] == "SELL")
    assert "thesis_invalidation" in sell["exitReasonCodes"]
    assert "SIM" not in curve[7]["positions"]


def test_run_mode_a_dust_residual_is_liquidated_and_removed() -> None:
    """Residuo ≤ tolerancia se liquida y se elimina del libro y del estado."""
    emitted = {"once": False}

    def _tiny_plan(**_kwargs: Any) -> Any:
        class _Plan:
            def __init__(self, decisions: list[Any]) -> None:
                self.decisions = decisions
                self.journal_entries: list[Any] = []

        if emitted["once"]:
            return _Plan([])
        emitted["once"] = True
        trade_plan = SimpleNamespace(
            quantity=0.0002,
            entry=100.0,
            to_dict=lambda: {
                "decisionId": "dec-dust-1",
                "tradePlanId": "tp-dust-1",
                "quantity": 0.0002,
                "entry": 100.0,
                "structuralStop": 97.0,
                "target1": 103.0,
                "target2": 106.0,
                "direction": "long",
                "instrumentId": "SIM",
                "status": "TRIGGERED",
            },
        )
        decision = SimpleNamespace(
            approved=True,
            instrument_id="SIM",
            reason_codes=(),
            trade_plan=trade_plan,
            allocation={"quantity": 0.0002},
        )
        return _Plan([decision])

    class _SilentProvider:
        def signals_for_day(self, day: str, **_kwargs: Any) -> list[V2Signal]:
            return []

    bars = {
        "SIM": [
            _bar("2026-06-01", close=100.0, open_=99.0, low=98.5, high=100.5),
            _bar("2026-06-02", close=100.0, open_=100.0, low=99.5, high=100.5),
            _bar("2026-06-03", close=104.0, open_=100.0, low=99.5, high=104.5),
            _bar("2026-06-04", close=104.0, open_=104.0, low=103.5, high=104.5),
            _bar("2026-06-05", close=106.5, open_=104.5, low=104.0, high=107.0),
        ]
    }
    inputs = make_sim_run_inputs(
        policy=_policy_payload(enabled=True),
        mode="A",
        t0="2026-06-01",
        t1="2026-06-05",
        universe=("SIM",),
        code_version="dust-cleanup",
        initial_capital=1_000.0,
        slippage_bps=0.0,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_SilentProvider(),
        regime="BULL_TREND",
        tunables=V2Tunables(top_n=5, min_edge=0.1, exit_template="conservative"),
        plan_tick=_tiny_plan,
        allow_legacy_calendar=True,
    )
    curve = art.daily_curve
    assert curve[2]["approvedSells"] == ["SIM"]
    sell = next(f for f in curve[3]["fills"] if f["side"] == "SELL")
    assert sell["exitReasonCodes"] == ["target_1"]
    assert "SIM" not in curve[3]["positions"]
    assert curve[-1]["positions"] == {}
    for row in curve[4:]:
        assert row["approvedSells"] == []
        assert not any(f.get("side") == "SELL" for f in row["fills"])

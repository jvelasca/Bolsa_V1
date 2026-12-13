"""S0/S1 Sim Walk — no-lookahead, hash, Modo A loop, fill D+1, aislamiento."""

from __future__ import annotations

from typing import Any

import pytest

from bolsa_application.auto_v2_entry import V2Signal, V2Tunables, build_worker_snapshot, plan_v2_tick
from bolsa_application.dia_d_sim_walk import (
    SCHEMA_VERSION,
    SimClock,
    SimRunInputs,
    VirtualBook,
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


def _bar(day: str, *, close: float = 100.0, open_: float | None = None) -> dict[str, float | str]:
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": open_ if open_ is not None else close,
        "close": close,
    }


def _policy_payload(*, enabled: bool = True) -> dict[str, Any]:
    return {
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


def test_resolve_code_version_non_empty() -> None:
    assert resolve_code_version()
    assert isinstance(resolve_code_version(), str)


def test_virtual_book_buy_sell_equity() -> None:
    book = VirtualBook(cash=10_000.0)
    book.apply_buy("AAA", 10, 100.0)
    assert book.cash == pytest.approx(9_000.0)
    assert book.positions["AAA"] == 10
    book.mark_to_market({"AAA": 110.0})
    assert book.equity() == pytest.approx(9_000.0 + 1_100.0)
    book.apply_sell("AAA", 10, 110.0)
    assert "AAA" not in book.positions
    assert book.cash == pytest.approx(10_100.0)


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
    art = run_mode_a(inputs, bars_by_symbol=bars, signal_provider=provider)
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
        inputs, bars_by_symbol={"SIM": past}, signal_provider=provider
    )
    dirty = run_mode_a(
        inputs, bars_by_symbol={"SIM": polluted}, signal_provider=provider
    )
    assert clean.daily_curve[0]["approvedBuys"] == dirty.daily_curve[0]["approvedBuys"]
    assert clean.daily_curve[0]["decisions"] == dirty.daily_curve[0]["decisions"]
    assert clean.daily_curve[0]["vetoReasonCodes"] == dirty.daily_curve[0]["vetoReasonCodes"]


def test_fill_at_open_d1_not_close_d() -> None:
    """Cash/posición cambian en D+1 open, no en close D; slippage aplicado."""
    d0, d1 = "2026-06-01", "2026-06-02"
    open_d1 = 100.0
    slippage_bps = 10.0  # 0.1%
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
        slippage_bps=slippage_bps,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_FixtureSignalProvider(symbols=("SIM",)),
    )
    day0, day1 = art.daily_curve[0], art.daily_curve[1]
    # Decisión en D0; sin fill aún → cash intacto, posición vacía.
    assert day0["approvedBuys"] == ["SIM"]
    assert day0["positions"] == {}
    assert day0["cash"] == pytest.approx(100_000.0)
    assert day0["queuedFills"]
    assert day0["queuedFills"][0]["fillDay"] == d1
    assert day0["queuedFills"][0]["status"] == "queued_open_d1"
    # Fill en open D1.
    assert day1["fills"]
    fill = day1["fills"][0]
    assert fill["status"] == "filled"
    assert fill["open"] == pytest.approx(open_d1)
    expected_fill = open_d1 * (1.0 + slippage_bps / 10_000.0)
    assert fill["fillPrice"] == pytest.approx(expected_fill)
    assert "SIM" in day1["positions"]
    assert day1["cash"] < 100_000.0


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
    a = run_mode_a(inputs, bars_by_symbol=bars, signal_provider=provider)
    b = run_mode_a(inputs, bars_by_symbol=bars, signal_provider=provider)
    assert a.input_hash == b.input_hash == input_hash(inputs)
    assert a.daily_curve == b.daily_curve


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
        )


def test_schema_version_is_v1() -> None:
    assert SCHEMA_VERSION == "dia-d-sim-walk-v1"

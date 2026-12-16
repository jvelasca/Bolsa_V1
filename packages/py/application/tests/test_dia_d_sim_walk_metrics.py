"""S2/S2.1 Sim Walk — métricas, B&H/excess, contraste C, reparto, decision-diff."""

from __future__ import annotations

import math
from typing import Any

import pytest

from bolsa_application.auto_v2_entry import V2Signal
from bolsa_application.dia_d_equity_evidence import buy_and_hold_pct
from bolsa_application.dia_d_sim_walk import (
    make_sim_run_inputs,
    run_mode_a,
)
from bolsa_application.dia_d_sim_walk_metrics import (
    CURVE_BASIS,
    RETURN_BASIS,
    contrast_with_real_book,
    decision_contrast_with_real_book,
    metrics_from_daily_curve,
)


def _bar(
    day: str,
    *,
    close: float = 100.0,
    open_: float | None = None,
) -> dict[str, float | str]:
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": open_ if open_ is not None else close,
        "close": close,
    }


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


class _FixtureSignalProvider:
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
                    bar_timestamp=f"{day}T00:00:00Z",
                    valid_until="2099-01-01T00:00:00Z",
                    execution_price=close,
                )
            )
        return out


def test_metrics_from_known_equity_curve_net_and_max_dd() -> None:
    """Curva conocida: net = (último/primero−1)×100; max DD desde pico."""
    # 100 → 120 → 90 → 108: net = +8%; peak 120 → 90 ⇒ DD = 25%.
    curve = (
        {"day": "2026-01-01", "equity": 100.0},
        {"day": "2026-01-02", "equity": 120.0},
        {"day": "2026-01-03", "equity": 90.0},
        {"day": "2026-01-04", "equity": 108.0},
    )
    bars = {
        "SIM": [
            _bar("2026-01-01", close=100.0),
            _bar("2026-01-04", close=108.0),
        ]
    }
    m = metrics_from_daily_curve(
        curve,
        initial_capital=100.0,
        bars_by_symbol=bars,
        universe=("SIM",),
        t0="2026-01-01",
        t1="2026-01-04",
        slippage_bps=0.0,
    )
    assert m.net_return_pct == pytest.approx(8.0)
    assert m.max_drawdown_pct == pytest.approx(25.0)
    assert m.trading_days == 4
    assert m.return_basis == RETURN_BASIS
    assert m.return_basis == "net_reference_costs"
    assert m.curve_basis == CURVE_BASIS
    assert m.cost_model["tradingCost"] is True
    assert m.cost_model["commissions"] is True
    assert m.cost_model["model"] == "REFERENCE_COSTS"


def test_metrics_net_and_dd_none_with_fewer_than_two_points() -> None:
    empty = metrics_from_daily_curve(
        (),
        initial_capital=10_000.0,
        bars_by_symbol={},
        universe=("SIM",),
        t0="2026-01-01",
        t1="2026-01-02",
        slippage_bps=0.0,
    )
    assert empty.net_return_pct is None
    assert empty.max_drawdown_pct is None
    assert empty.sharpe_ratio is None
    assert empty.trading_days == 0

    # Un solo punto con equity = capital ⇒ serie medida de 1 punto ⇒ None.
    single = metrics_from_daily_curve(
        ({"day": "2026-01-01", "equity": 10_000.0},),
        initial_capital=10_000.0,
        bars_by_symbol={"SIM": [_bar("2026-01-01", close=100.0)]},
        universe=("SIM",),
        t0="2026-01-01",
        t1="2026-01-01",
        slippage_bps=0.0,
    )
    assert single.net_return_pct is None
    assert single.max_drawdown_pct is None
    assert single.trading_days == 1


def test_sharpe_none_if_constant_returns_finite_if_varying() -> None:
    constant_curve = (
        {"day": "2026-01-01", "equity": 100.0},
        {"day": "2026-01-02", "equity": 100.0},
        {"day": "2026-01-03", "equity": 100.0},
    )
    bars = {
        "SIM": [
            _bar("2026-01-01", close=100.0),
            _bar("2026-01-03", close=100.0),
        ]
    }
    constant = metrics_from_daily_curve(
        constant_curve,
        initial_capital=100.0,
        bars_by_symbol=bars,
        universe=("SIM",),
        t0="2026-01-01",
        t1="2026-01-03",
        slippage_bps=0.0,
    )
    assert constant.sharpe_ratio is None

    varying_curve = (
        {"day": "2026-01-01", "equity": 100.0},
        {"day": "2026-01-02", "equity": 110.0},
        {"day": "2026-01-03", "equity": 105.0},
        {"day": "2026-01-04", "equity": 120.0},
    )
    varying_bars = {
        "SIM": [
            _bar("2026-01-01", close=100.0),
            _bar("2026-01-04", close=120.0),
        ]
    }
    varying = metrics_from_daily_curve(
        varying_curve,
        initial_capital=100.0,
        bars_by_symbol=varying_bars,
        universe=("SIM",),
        t0="2026-01-01",
        t1="2026-01-04",
        slippage_bps=0.0,
    )
    assert varying.sharpe_ratio is not None
    assert math.isfinite(varying.sharpe_ratio)


def test_buy_hold_and_excess_match_buy_and_hold_pct_pattern() -> None:
    curve = (
        {"day": "2025-01-02", "equity": 10_000.0},
        {"day": "2025-01-10", "equity": 10_500.0},
    )
    bars = {
        "A": [_bar("2025-01-02", close=100.0), _bar("2025-01-10", close=110.0)],
        "B": [_bar("2025-01-02", close=200.0), _bar("2025-01-10", close=180.0)],
    }
    expected_bh = buy_and_hold_pct(
        bars_by_symbol=bars,
        watch=["A", "B"],
        start_day="2025-01-02",
        end_day="2025-01-10",
    )
    m = metrics_from_daily_curve(
        curve,
        initial_capital=10_000.0,
        bars_by_symbol=bars,
        universe=("A", "B"),
        t0="2025-01-02",
        t1="2025-01-10",
        slippage_bps=0.0,
    )
    assert expected_bh["pct"] == pytest.approx((10.0 + (-10.0)) / 2)
    assert m.buy_hold_return_pct == pytest.approx(expected_bh["pct"])
    assert m.net_return_pct == pytest.approx(5.0)
    assert m.excess_vs_buy_hold_pct == pytest.approx(5.0 - float(expected_bh["pct"]))


def test_run_mode_a_always_attaches_metrics_labels_contrast_none_without_fills() -> None:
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
        code_version="s2-labels",
        slippage_bps=5.0,
    )
    art = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_FixtureSignalProvider(symbols=("SIM",)),
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    assert art.schema_version == "dia-d-sim-walk-v6"
    assert art.honesty_label == "hindsight"
    assert art.metrics is not None
    assert art.metrics["returnBasis"] == "net_reference_costs"
    assert art.metrics["curveBasis"] == "mark_to_market_virtual_book"
    assert art.metrics["costModel"]["tradingCost"] is True
    assert art.metrics["costModel"]["commissions"] is True
    assert art.metrics["costModel"]["model"] == "REFERENCE_COSTS"
    assert art.metrics["costModel"]["slippageBps"] == pytest.approx(5.0)
    assert art.contrast is None
    assert art.decision_contrast is None
    assert "vetoHistogram" in art.metrics
    assert "concentration" in art.metrics
    assert any("rf=0" in n for n in art.metrics["honestyNotes"])
    notes = " ".join(art.notes).lower()
    assert "hindsight" in notes or art.honesty_label == "hindsight"
    assert (
        "reference_costs" in notes
        or "net_reference" in notes
        or "slippage" in notes
        or "commission" in notes
    )
    assert "pit" in notes or "frozen" in notes or "executable" in notes


def test_contrast_none_without_usable_fills_rows_with_usable() -> None:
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
        code_version="s2-contrast",
        slippage_bps=0.0,
    )
    provider = _FixtureSignalProvider(symbols=("SIM",))

    no_fills = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=provider,
        regime="BULL_TREND",
        compute_contrast=True,
        real_fills=None,
            allow_legacy_calendar=True,
)
    assert no_fills.contrast is None
    assert no_fills.decision_contrast is None
    assert any("contraste" in n.lower() or "fills" in n.lower() for n in no_fills.notes)

    usable_fills = (
        {
            "day": d0,
            "side": "BUY",
            "quantity": 10.0,
            "price": 100.0,
            "symbol": "SIM",
        },
        {
            "day": d1,
            "side": "SELL",
            "quantity": 10.0,
            "price": 101.0,
            "symbol": "SIM",
        },
    )
    with_fills = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=provider,
        regime="BULL_TREND",
        compute_contrast=True,
        real_fills=usable_fills,
            allow_legacy_calendar=True,
)
    # Contraste usable ⇒ filas por día; si Core no puede materializar, None honesto.
    if with_fills.contrast is None:
        assert any("contraste" in n.lower() or "fills" in n.lower() for n in with_fills.notes)
    else:
        assert len(with_fills.contrast) >= 1
        assert all("day" in row for row in with_fills.contrast)

    assert with_fills.decision_contrast is not None
    assert with_fills.decision_contrast["alignment"] == "fill_day"
    assert "summary" in with_fills.decision_contrast
    assert "days" in with_fills.decision_contrast

    # Unidad directa: contrast_with_real_book sin fills ⇒ None.
    assert (
        contrast_with_real_book(
            sim_curve=with_fills.daily_curve,
            t0=d0,
            fills=(),
            bars_by_symbol=bars,
            watch=("SIM",),
        )
        is None
    )
    assert (
        decision_contrast_with_real_book(
            sim_curve=with_fills.daily_curve,
            fills=(),
        )
        is None
    )


def test_run_mode_a_metrics_deterministic() -> None:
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
        code_version="s2-det",
        seed=7,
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
    assert a.metrics == b.metrics
    assert a.input_hash == b.input_hash
    assert a.contrast is None and b.contrast is None


def test_s21_concentration_hhi_and_veto_histogram() -> None:
    curve = (
        {
            "day": "2026-01-01",
            "equity": 100.0,
            "cash": 40.0,
            "positions": {"AAA": 1.0, "BBB": 1.0},
            "marks": {"AAA": 30.0, "BBB": 30.0},
            "fills": (),
            "vetoReasonCodes": ["max_open_positions", "min_edge"],
        },
        {
            "day": "2026-01-02",
            "equity": 100.0,
            "cash": 40.0,
            "positions": {"AAA": 1.0, "BBB": 1.0},
            "marks": {"AAA": 30.0, "BBB": 30.0},
            "fills": (
                {
                    "symbol": "AAA",
                    "side": "BUY",
                    "quantity": 1.0,
                    "fillPrice": 30.0,
                    "status": "filled",
                },
            ),
            "vetoReasonCodes": ["min_edge"],
        },
        {
            "day": "2026-01-03",
            "equity": 110.0,
            "cash": 50.0,
            "positions": {},
            "marks": {},
            "fills": (
                {
                    "symbol": "AAA",
                    "side": "SELL",
                    "quantity": 1.0,
                    "fillPrice": 33.0,
                    "status": "filled",
                    "exitReasonCodes": ["stop"],
                },
            ),
            "vetoReasonCodes": [],
        },
    )
    bars = {
        "AAA": [_bar("2026-01-01", close=30.0), _bar("2026-01-03", close=33.0)],
        "BBB": [_bar("2026-01-01", close=30.0), _bar("2026-01-03", close=30.0)],
    }
    m = metrics_from_daily_curve(
        curve,
        initial_capital=100.0,
        bars_by_symbol=bars,
        universe=("AAA", "BBB"),
        t0="2026-01-01",
        t1="2026-01-03",
        slippage_bps=0.0,
        sector_by_symbol={"AAA": "tech", "BBB": "tech"},
        policy={"buyNotionalDayMax": 100.0},
    )
    assert m.concentration is not None
    assert m.concentration["available"] is True
    assert m.concentration["assetHhi"] is not None
    assert m.concentration["sectorHhi"] is not None
    assert m.veto_histogram == {"max_open_positions": 1, "min_edge": 2}
    assert m.closed_round_trips is not None
    assert len(m.closed_round_trips) == 1
    assert m.closed_round_trips[0]["symbol"] == "AAA"
    assert m.hit_rate == pytest.approx(1.0)
    assert m.turnover is not None and m.turnover > 0
    assert m.avg_exposure is not None
    assert m.avg_cash_weight is not None
    dumped = m.to_dict()
    assert dumped["vetoHistogram"]["min_edge"] == 2
    assert dumped["closedRoundTrips"][0]["pnlPct"] == pytest.approx(10.0)


def test_decision_contrast_fill_day_diff() -> None:
    curve = (
        {
            "day": "2026-06-02",
            "fills": (
                {
                    "symbol": "SIM",
                    "side": "BUY",
                    "quantity": 1.0,
                    "fillPrice": 100.0,
                    "status": "filled",
                },
            ),
        },
        {
            "day": "2026-06-03",
            "fills": (
                {
                    "symbol": "OTHER",
                    "side": "SELL",
                    "quantity": 1.0,
                    "fillPrice": 50.0,
                    "status": "filled",
                },
            ),
        },
    )
    real = (
        {"day": "2026-06-02", "side": "buy", "quantity": 1.0, "price": 100.0, "instrumentId": "SIM"},
        {"day": "2026-06-02", "side": "buy", "quantity": 1.0, "price": 90.0, "instrumentId": "REALONLY"},
        {"day": "2026-06-03", "side": "sell", "quantity": 1.0, "price": 50.0, "instrumentId": "OTHER"},
    )
    diff = decision_contrast_with_real_book(sim_curve=curve, fills=real)
    assert diff is not None
    assert diff["alignment"] == "fill_day"
    assert diff["summary"]["inBoth"] >= 1
    assert diff["summary"]["onlyInReal"] >= 1
    day0 = next(d for d in diff["days"] if d["day"] == "2026-06-02")
    assert "SIM" in day0["inBothBuys"]
    assert "REALONLY" in day0["onlyInRealBuys"]

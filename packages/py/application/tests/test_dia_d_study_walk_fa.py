"""Walk DÍA-D: FA missing/distress veta compras; con posición, reduce."""

from __future__ import annotations

from typing import Any

from bolsa_application.auto_v2_entry import V2Signal
from bolsa_application.dia_d_sim_walk import make_sim_run_inputs, run_mode_a


def _bar(day: str, *, close: float = 100.0, open_: float | None = None) -> dict[str, float | str]:
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": open_ if open_ is not None else close,
        "close": close,
        "high": close,
        "low": close,
    }


def _policy() -> dict[str, Any]:
    return {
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
    }


class _BuyProvider:
    def signals_for_day(
        self,
        day: str,
        *,
        bars_by_symbol: dict[str, list[Any]],
        universe: tuple[str, ...],
        next_day: str | None,
    ) -> list[V2Signal]:
        del universe, next_day
        bars = bars_by_symbol.get("SIM") or []
        if not bars:
            return []
        close = float(bars[-1]["close"])
        return [
            V2Signal(
                "SIM",
                "BUY",
                price=close,
                atr=2.0,
                edge=0.9,
                sector="tech",
                liquidity_notional=1_000_000.0,
                strategy_version="st-sim",
                strategy_definition_id="st-sim",
                signal_id=f"sig-SIM-{day}",
                bar_timestamp=f"{day}T00:00:00Z",
                valid_until="2099-01-01T00:00:00Z",
                execution_price=close,
            )
        ]


def _run(*, fa_gate):
    days = ["2026-06-01", "2026-06-02", "2026-06-03"]
    inputs = make_sim_run_inputs(
        policy=_policy(),
        mode="A",
        t0=days[0],
        t1=days[-1],
        universe=("SIM",),
        code_version="fa-walk",
    )
    return run_mode_a(
        inputs,
        bars_by_symbol={
            "SIM": [_bar(day, close=100.0 + i, open_=99.0 + i) for i, day in enumerate(days)]
        },
        signal_provider=_BuyProvider(),
        regime="BULL_TREND",
        allow_legacy_calendar=True,
        fa_gate=fa_gate,
    )


def _buy_fills(artifact) -> list[dict[str, Any]]:
    fills: list[dict[str, Any]] = []
    for row in artifact.daily_curve:
        for fill in row.get("fills") or []:
            if str(fill.get("side") or "").upper() == "BUY":
                fills.append(dict(fill))
    return fills


def test_fa_pit_missing_blocks_new_buys() -> None:
    art = _run(fa_gate=lambda _day, _sym: {"missing": True, "distress": False})
    assert _buy_fills(art) == []
    assert any("fa_pit_missing" in (row.get("faVetoes") or []) for row in art.daily_curve)
    assert any("fa_pit_missing" in (row.get("vetoReasonCodes") or []) for row in art.daily_curve)


def test_fa_distress_blocks_new_buys() -> None:
    art = _run(fa_gate=lambda _day, _sym: {"missing": False, "distress": True})
    assert _buy_fills(art) == []
    assert any("fa_distress" in (row.get("faVetoes") or []) for row in art.daily_curve)


def test_fa_ok_allows_buy_then_distress_reduces_position() -> None:
    days_ok = {"2026-06-01"}

    def _gate(day: str, _sym: str) -> dict[str, Any]:
        if day in days_ok:
            return {"missing": False, "distress": False, "reason": "fa_ok"}
        return {"missing": False, "distress": True, "reason": "fa_distress"}

    art = _run(fa_gate=_gate)
    buys = _buy_fills(art)
    assert buys, "el primer día FA ok debe permitir la compra"
    sells = [
        fill
        for row in art.daily_curve
        for fill in (row.get("fills") or [])
        if str(fill.get("side") or "").upper() == "SELL"
    ]
    assert sells, "con posición abierta, distress FA debe reducir/vender"
    last = art.daily_curve[-1]
    remaining = float((last.get("positions") or {}).get("SIM") or 0.0)
    assert remaining == 0.0

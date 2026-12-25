"""S2.1/pre-S3 — FrozenExecutableSimSignalProvider: PIT, warmup, stats, no-lookahead."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from bolsa_application.dia_d_sim_signal_provider import (
    EDGE_BASIS,
    FrozenExecutableBinding,
    FrozenExecutableSimSignalProvider,
    evaluate_strategy_exit,
)
from bolsa_application.dia_d_sim_walk import EDGE_BASIS_NOTE, bars_as_of


def _bar(day: str, close: float, *, open_: float | None = None) -> dict[str, float | str]:
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": open_ if open_ is not None else close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 1_000.0,
    }


def _short_sma_executable() -> dict[str, Any]:
    """SMA 2/4 con reglas explícitas (warmup corto, igual que test ACTIVE)."""
    return {
        "id": "preset:sma_crossover_short",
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


def _provider(
    *,
    execution_bars: dict[str, list[Any]] | None = None,
) -> FrozenExecutableSimSignalProvider:
    return FrozenExecutableSimSignalProvider(
        bindings={
            "AAA": FrozenExecutableBinding(
                executable=_short_sma_executable(),
                strategy_definition_id="st-aaa",
                strategy_version="1",
                sector="tech",
                liquidity_notional=1_000_000.0,
                edge=0.8,
            )
        },
        execution_bars_by_symbol=execution_bars or {},
    )


def test_emits_buy_on_bullish_cross_last_bar() -> None:
    # Serie plana + salto final ⇒ cruce alcista en la última barra.
    bars = [_bar(f"2026-01-{i:02d}", 10.0) for i in range(1, 8)] + [
        _bar("2026-01-08", 20.0)
    ]
    provider = _provider(
        execution_bars={"AAA": [*bars, _bar("2026-01-09", 21.0, open_=20.5)]}
    )
    signals = provider.signals_for_day(
        "2026-01-08",
        bars_by_symbol={"AAA": bars},
        universe=("AAA",),
        next_day="2026-01-09",
    )
    assert len(signals) == 1
    assert signals[0].action == "BUY"
    assert signals[0].instrument_id == "AAA"
    assert signals[0].price == 20.0
    # Sin lookahead: sizing a close(D); fill open(D+1) lo hace el bucle.
    assert signals[0].execution_price is None
    assert signals[0].sector == "tech"
    assert signals[0].strategy_definition_id == "st-aaa"


def test_execution_open_d1_does_not_change_decision_signal() -> None:
    """Mutar open(D+1) en el libro de ejecución no altera precio ni edge de la señal."""
    bars = [_bar(f"2026-01-{i:02d}", 10.0) for i in range(1, 8)] + [
        _bar("2026-01-08", 20.0)
    ]
    baseline = _provider(
        execution_bars={"AAA": [*bars, _bar("2026-01-09", 21.0, open_=20.5)]}
    ).signals_for_day(
        "2026-01-08",
        bars_by_symbol={"AAA": bars},
        universe=("AAA",),
        next_day="2026-01-09",
    )
    polluted = _provider(
        execution_bars={"AAA": [*bars, _bar("2026-01-09", 999.0, open_=500.0)]}
    ).signals_for_day(
        "2026-01-08",
        bars_by_symbol={"AAA": bars},
        universe=("AAA",),
        next_day="2026-01-09",
    )
    assert len(baseline) == 1 and len(polluted) == 1
    assert baseline[0].price == polluted[0].price == 20.0
    assert baseline[0].execution_price is None
    assert polluted[0].execution_price is None
    assert baseline[0].edge == polluted[0].edge


def test_flat_series_emits_no_buy() -> None:
    bars = [_bar(f"2026-01-{i:02d}", 10.0) for i in range(1, 9)]
    provider = _provider()
    signals = provider.signals_for_day(
        "2026-01-08",
        bars_by_symbol={"AAA": bars},
        universe=("AAA",),
        next_day="2026-01-09",
    )
    assert signals == []


def test_warmup_insufficient_emits_nothing() -> None:
    # SMA 2/4 con solo 2 barras ⇒ warmup_insufficient (motivo contado).
    provider = FrozenExecutableSimSignalProvider(
        bindings={"AAA": FrozenExecutableBinding(executable=_short_sma_executable())}
    )
    bars = [_bar(f"2026-01-{i:02d}", 10.0 + i) for i in range(1, 3)]
    signals = provider.signals_for_day(
        "2026-01-02",
        bars_by_symbol={"AAA": bars},
        universe=("AAA",),
        next_day=None,
    )
    assert signals == []
    stats = provider.snapshot_eval_stats()
    assert stats["edgeBasis"] == EDGE_BASIS
    assert stats["emittedBuys"] == 0
    assert any(reason.startswith("warmup") for reason in stats["byReason"])
    assert stats["failedSymbols"][0]["symbol"] == "AAA"


def test_evaluation_failed_is_counted() -> None:
    provider = _provider()
    bars = [_bar(f"2026-01-{i:02d}", 10.0) for i in range(1, 8)] + [
        _bar("2026-01-08", 20.0)
    ]
    with patch(
        "bolsa_analytics.signals.strategy.evaluate_strategy_last_bar",
        side_effect=RuntimeError("boom"),
    ):
        signals = provider.signals_for_day(
            "2026-01-08",
            bars_by_symbol={"AAA": bars},
            universe=("AAA",),
            next_day="2026-01-09",
        )
    assert signals == []
    stats = provider.snapshot_eval_stats()
    assert stats["byReason"].get("evaluation_failed", 0) >= 1
    assert any(
        row["symbol"] == "AAA" and row["reason"] == "evaluation_failed"
        for row in stats["failedSymbols"]
    )


def test_no_executable_for_symbol_skips() -> None:
    provider = _provider()
    bars = [_bar(f"2026-01-{i:02d}", 10.0) for i in range(1, 8)] + [
        _bar("2026-01-08", 20.0)
    ]
    signals = provider.signals_for_day(
        "2026-01-08",
        bars_by_symbol={"BBB": bars, "AAA": bars},
        universe=("BBB",),
        next_day=None,
    )
    assert signals == []
    assert provider.snapshot_eval_stats()["byReason"].get("no_binding", 0) == 1


def test_edge_basis_honesty_constant() -> None:
    assert EDGE_BASIS == "constant_binding"
    assert "edge_basis=constant_binding" in EDGE_BASIS_NOTE


def test_no_lookahead_future_bar_does_not_change_signal() -> None:
    """Inyectar D+1 en el libro completo no altera la decisión si el bucle pasa PIT."""
    past = [_bar(f"2026-01-{i:02d}", 10.0) for i in range(1, 8)] + [
        _bar("2026-01-08", 20.0)
    ]
    with_future = [*past, _bar("2026-01-09", 999.0)]
    provider = _provider()

    pit = bars_as_of(with_future, "2026-01-08")
    baseline = provider.signals_for_day(
        "2026-01-08",
        bars_by_symbol={"AAA": past},
        universe=("AAA",),
        next_day="2026-01-09",
    )
    polluted = provider.signals_for_day(
        "2026-01-08",
        bars_by_symbol={"AAA": pit},
        universe=("AAA",),
        next_day="2026-01-09",
    )
    assert len(baseline) == 1
    assert len(polluted) == 1
    assert baseline[0].price == polluted[0].price == 20.0
    # PIT clamp descartó la barra futura.
    assert pit[-1]["close"] == 20.0


def test_binding_without_context_does_not_invent_sector_or_liquidity() -> None:
    provider = FrozenExecutableSimSignalProvider(
        bindings={
            "AAA": FrozenExecutableBinding(
                executable=_short_sma_executable(),
                strategy_definition_id="st-aaa",
                strategy_version="1",
                edge=0.8,
            )
        }
    )
    bars = [_bar(f"2026-01-{i:02d}", 10.0) for i in range(1, 8)] + [
        _bar("2026-01-08", 20.0)
    ]
    signals = provider.signals_for_day(
        "2026-01-08",
        bars_by_symbol={"AAA": bars},
        universe=("AAA",),
        next_day="2026-01-09",
    )
    assert len(signals) == 1
    assert signals[0].sector is None
    assert signals[0].liquidity_notional is None


def test_strategy_exit_fires_on_bearish_cross_and_not_before() -> None:
    executable = _short_sma_executable()
    rising = [_bar(f"2026-01-{i:02d}", 10.0 + i * 0.5) for i in range(1, 7)]
    assert evaluate_strategy_exit(executable, rising, "AAA") is False
    falling = [*rising, _bar("2026-01-07", 9.0)]
    assert evaluate_strategy_exit(executable, falling, "AAA") is True


def test_strategy_exit_fail_closed_on_insufficient_bars() -> None:
    executable = _short_sma_executable()
    bars = [_bar("2026-01-01", 10.0), _bar("2026-01-02", 9.0)]
    assert evaluate_strategy_exit(executable, bars, "AAA") is False
    assert evaluate_strategy_exit({}, bars, "AAA") is False
    assert evaluate_strategy_exit(executable, [], "AAA") is False

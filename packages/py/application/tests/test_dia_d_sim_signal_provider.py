"""S2.1 — FrozenExecutableSimSignalProvider: PIT, warmup, no-lookahead."""

from __future__ import annotations

from typing import Any

from bolsa_application.dia_d_sim_signal_provider import (
    FrozenExecutableBinding,
    FrozenExecutableSimSignalProvider,
)
from bolsa_application.dia_d_sim_walk import bars_as_of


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
    # SMA200 de catálogo por defecto exige muchas barras; con 3 → warmup.
    heavy = {
        "id": "preset:sma_crossover",
        "version": 1,
        "presetKey": "sma_crossover",
        "indicatorSpecs": [
            {"definitionId": "sma", "parameters": {"period": 20}},
            {"definitionId": "sma", "parameters": {"period": 50}},
        ],
    }
    provider = FrozenExecutableSimSignalProvider(
        bindings={"AAA": FrozenExecutableBinding(executable=heavy)}
    )
    bars = [_bar(f"2026-01-{i:02d}", 10.0 + i) for i in range(1, 4)]
    signals = provider.signals_for_day(
        "2026-01-03",
        bars_by_symbol={"AAA": bars},
        universe=("AAA",),
        next_day=None,
    )
    assert signals == []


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

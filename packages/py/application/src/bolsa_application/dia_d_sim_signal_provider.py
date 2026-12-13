"""Sim Walk S2.1 — proveedor PIT de señales con executables congelados (Mode A).

``FrozenExecutableSimSignalProvider`` implementa ``SimSignalProvider`` evaluando
cada símbolo con el mismo camino de producción (``evaluate_strategy_last_bar`` +
contexto OHLCV + warmup). Las definiciones no se reseleccionan en el run
(hindsight de selección = Mode A).

Fail-closed: sin executable / warmup insuficiente / error → no emite BUY.
HOLDs y exits no alimentan el tick de entradas (las salidas las gestiona el
PositionManager del bucle). Ver ADR-056.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from bolsa_application.auto_v2_entry import V2Signal
from bolsa_application.closed_bars import bar_day
from bolsa_application.dia_d_sim_walk import bar_close, bar_open
from bolsa_application.signal_feature_context import (
    build_signal_indicator_context,
    feature_source,
)

__all__ = [
    "FrozenExecutableBinding",
    "FrozenExecutableSimSignalProvider",
]

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class FrozenExecutableBinding:
    """Executable congelado + metadatos opcionales para un instrumento."""

    executable: Mapping[str, Any]
    strategy_definition_id: str | None = None
    strategy_version: str | None = None
    strategy_preset_key: str | None = None
    sector: str | None = None
    liquidity_notional: float | None = None
    edge: float = 0.5


@dataclass(frozen=True, slots=True)
class FrozenExecutableSimSignalProvider:
    """``SimSignalProvider`` de producción: mapa instrumento → executable Mode A.

    ``execution_bars_by_symbol`` (opcional) es el libro OHLCV completo solo para
    declarar ``execution_price = open(next_day)``. La decisión usa exclusivamente
    ``bars_by_symbol`` PIT que pasa el bucle.
    """

    bindings: Mapping[str, FrozenExecutableBinding]
    execution_bars_by_symbol: Mapping[str, Sequence[Any]] = field(default_factory=dict)
    default_edge: float = 0.5

    def signals_for_day(
        self,
        day: str,
        *,
        bars_by_symbol: Mapping[str, Sequence[Any]],
        universe: Sequence[str],
        next_day: str | None,
    ) -> list[V2Signal]:
        out: list[V2Signal] = []
        day_key = str(day or "").strip()[:10]
        for symbol in universe:
            binding = self.bindings.get(str(symbol))
            if binding is None:
                continue
            bars = list(bars_by_symbol.get(symbol, ()) or ())
            if not bars:
                continue
            kind, _reason = _evaluate_entry_kind(
                dict(binding.executable),
                bars,
                str(symbol),
            )
            if kind != "entry_long":
                continue
            last = bars[-1]
            close = bar_close(last)
            if close is None:
                continue
            exec_px = _open_on_day(
                self.execution_bars_by_symbol.get(symbol, ()),
                next_day,
            )
            preset = binding.strategy_preset_key or _preset_from_executable(
                binding.executable
            )
            def_id = (
                binding.strategy_definition_id
                or str(binding.executable.get("id") or "").strip()
                or None
            )
            version = binding.strategy_version or (
                str(binding.executable.get("version") or "").strip() or None
            )
            bar_ts = str(
                last.get("timestamp")
                if isinstance(last, Mapping)
                else getattr(last, "timestamp", "") or f"{day_key}T00:00:00Z"
            )
            out.append(
                V2Signal(
                    str(symbol),
                    "BUY",
                    price=float(close),
                    edge=float(binding.edge if binding.edge is not None else self.default_edge),
                    sector=binding.sector,
                    liquidity_notional=binding.liquidity_notional,
                    strategy_version=version,
                    strategy_definition_id=def_id,
                    strategy_preset_key=preset,
                    feature_source=feature_source(bars),
                    signal_window_bars=len(bars),
                    signal_id=f"sim-pit-{symbol}-{day_key}",
                    bar_timestamp=bar_ts,
                    valid_until="2099-01-01T00:00:00Z",
                    execution_price=exec_px,
                )
            )
        return out


def _preset_from_executable(executable: Mapping[str, Any]) -> str | None:
    raw = executable.get("presetKey") or executable.get("preset_key")
    text = str(raw or "").strip()
    return text or None


def _open_on_day(bars: Sequence[Any] | None, day: str | None) -> float | None:
    target = str(day or "").strip()[:10]
    if not target or not bars:
        return None
    for bar in bars:
        if bar_day(bar) == target:
            return bar_open(bar)
    return None


def _evaluate_entry_kind(
    executable: dict[str, Any],
    bars: list[Any],
    symbol: str,
) -> tuple[str | None, str | None]:
    """Devuelve ``(entry_long|None, motivo_warmup|None)``. Fail-closed ante error."""
    try:
        from bolsa_analytics.signals.preset_evaluability import evaluability_reason
        from bolsa_analytics.signals.strategy import (
            StrategyBarInput,
            evaluate_strategy_last_bar,
        )
    except ImportError:  # pragma: no cover — entorno incompleto
        return None, "import_failed"

    bar_inputs: list[Any] = []
    for bar in bars:
        close = bar_close(bar)
        if close is None:
            continue
        ts = (
            bar.get("timestamp")
            if isinstance(bar, Mapping)
            else getattr(bar, "timestamp", "")
        )
        bar_inputs.append(
            StrategyBarInput(timestamp=str(ts or ""), close=float(close))
        )
    if not bar_inputs:
        return None, None

    try:
        indicator_context = build_signal_indicator_context(bars, executable)
        warmup_reason = evaluability_reason(
            executable,
            indicator_context or {},
            bar_count=len(bar_inputs),
        )
        if warmup_reason is not None:
            return None, str(warmup_reason)
        events = evaluate_strategy_last_bar(
            executable,
            bar_inputs,
            instrument_id=symbol,
            mode="gated",
            indicator_context=indicator_context or None,
            assume_long=False,
        )
    except Exception:  # noqa: BLE001 — fail-closed: sin señal inventada
        logger.debug("sim pit provider eval failed symbol=%s", symbol, exc_info=True)
        return None, "evaluation_failed"

    kinds = {getattr(event, "kind", None) for event in events}
    if "exit" in kinds:
        return None, None
    if "entry_long" in kinds:
        return "entry_long", None
    return None, None

"""Sim Walk S2.1/S3 — proveedor PIT de señales con executables congelados (Mode A).

``FrozenExecutableSimSignalProvider`` implementa ``SimSignalProvider`` evaluando
cada símbolo con el mismo camino de producción (``evaluate_strategy_last_bar`` +
contexto OHLCV + warmup). Las definiciones no se reseleccionan en el run
(hindsight de selección = Mode A).

Fail-closed: sin executable / warmup insuficiente / error → no emite BUY.
Los motivos se acumulan en ``eval_stats`` (artefacto ``signal_eval_stats``).
``edge`` es del binding (``edge_basis=constant_binding``); no mide ranking.

HOLDs y exits no alimentan el tick de entradas (las salidas las gestiona el
PositionManager del bucle). Ver ADR-056.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from bolsa_application.auto_v2_entry import V2Signal
from bolsa_application.dia_d_sim_walk import bar_close
from bolsa_application.signal_feature_context import (
    build_signal_indicator_context,
    feature_source,
)

__all__ = [
    "EDGE_BASIS",
    "FrozenExecutableBinding",
    "FrozenExecutableSimSignalProvider",
    "SignalEvalStats",
]

logger = logging.getLogger(__name__)

EDGE_BASIS = "constant_binding"
_MAX_FAILED_SYMBOLS = 64


@dataclass(slots=True)
class SignalEvalStats:
    """Acumulador mutable de motivos de skip/fallo del proveedor PIT."""

    by_reason: dict[str, int] = field(default_factory=dict)
    failed_symbols: list[dict[str, str]] = field(default_factory=list)
    emitted_buys: int = 0
    symbols_considered: int = 0
    last_day: str | None = None
    last_day_by_reason: dict[str, int] = field(default_factory=dict)

    def begin_day(self, day: str) -> None:
        self.last_day = str(day or "").strip()[:10] or None
        self.last_day_by_reason = {}

    def record_considered(self) -> None:
        self.symbols_considered += 1

    def record_buy(self) -> None:
        self.emitted_buys += 1

    def record_skip(self, symbol: str, reason: str) -> None:
        key = str(reason or "unknown").strip() or "unknown"
        self.by_reason[key] = int(self.by_reason.get(key, 0)) + 1
        self.last_day_by_reason[key] = int(self.last_day_by_reason.get(key, 0)) + 1
        if len(self.failed_symbols) < _MAX_FAILED_SYMBOLS:
            self.failed_symbols.append(
                {
                    "symbol": str(symbol),
                    "reason": key,
                    "day": self.last_day or "",
                }
            )

    def snapshot(self) -> dict[str, Any]:
        return {
            "edgeBasis": EDGE_BASIS,
            "byReason": dict(sorted(self.by_reason.items())),
            "failedSymbols": list(self.failed_symbols),
            "emittedBuys": int(self.emitted_buys),
            "symbolsConsidered": int(self.symbols_considered),
            "lastDay": self.last_day,
            "lastDayByReason": dict(sorted(self.last_day_by_reason.items())),
        }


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

    La decisión usa exclusivamente ``bars_by_symbol`` PIT que pasa el bucle.
    ``execution_price`` queda ``None`` a propósito: ``plan_v2_tick`` ancla sizing
    a ``close(D)``; el fill en ``open(D+1)`` lo aplica el bucle (sin lookahead
    de un día en la decisión). ``execution_bars_by_symbol`` se ignora (compat).

    ``eval_stats`` es un acumulador mutable (contenedor bajo dataclass frozen).
    """

    bindings: Mapping[str, FrozenExecutableBinding]
    execution_bars_by_symbol: Mapping[str, Sequence[Any]] = field(default_factory=dict)
    default_edge: float = 0.5
    eval_stats: SignalEvalStats = field(default_factory=SignalEvalStats)

    def signals_for_day(
        self,
        day: str,
        *,
        bars_by_symbol: Mapping[str, Sequence[Any]],
        universe: Sequence[str],
        next_day: str | None,
    ) -> list[V2Signal]:
        del next_day  # fill D+1 lo resuelve el bucle; no se declara en la señal
        out: list[V2Signal] = []
        day_key = str(day or "").strip()[:10]
        self.eval_stats.begin_day(day_key)
        for symbol in universe:
            self.eval_stats.record_considered()
            binding = self.bindings.get(str(symbol))
            if binding is None:
                self.eval_stats.record_skip(str(symbol), "no_binding")
                continue
            bars = list(bars_by_symbol.get(symbol, ()) or ())
            if not bars:
                self.eval_stats.record_skip(str(symbol), "no_bars")
                continue
            kind, reason = _evaluate_entry_kind(
                dict(binding.executable),
                bars,
                str(symbol),
            )
            if kind != "entry_long":
                if reason:
                    self.eval_stats.record_skip(str(symbol), reason)
                continue
            last = bars[-1]
            close = bar_close(last)
            if close is None:
                self.eval_stats.record_skip(str(symbol), "no_close")
                continue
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
                    edge=float(
                        binding.edge if binding.edge is not None else self.default_edge
                    ),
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
                    execution_price=None,
                )
            )
            self.eval_stats.record_buy()
        return out

    def snapshot_eval_stats(self) -> dict[str, Any]:
        """Foto del acumulador para el artefacto de run."""
        return self.eval_stats.snapshot()


def _preset_from_executable(executable: Mapping[str, Any]) -> str | None:
    raw = executable.get("presetKey") or executable.get("preset_key")
    text = str(raw or "").strip()
    return text or None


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
        return None, "no_bar_inputs"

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

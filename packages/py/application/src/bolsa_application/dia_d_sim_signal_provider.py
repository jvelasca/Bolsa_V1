"""Sim Walk S2.1/S3/S5.0 — proveedor PIT de señales (Mode A congelado / Mode B rebind).

``FrozenExecutableSimSignalProvider`` implementa ``SimSignalProvider`` evaluando
cada símbolo con el mismo camino de producción (``evaluate_strategy_last_bar`` +
contexto OHLCV + warmup). Las definiciones no se reseleccionan en el run
(hindsight de selección = Mode A).

``RebindingExecutableSimSignalProvider`` (S5.0/S5.1) mantiene un mapa mutable
de bindings y acepta ``rebind`` en frontera de semana ISO. Camino nominal S5.1
= LAB PIT (``dia_d_sim_lab_reselect``); schedule stub queda legacy/tests.
Fail-closed: entradas de schedule con ``asOf > D`` no aplican.

Fail-closed: sin executable / warmup insuficiente / error → no emite BUY.
Los motivos se acumulan en ``eval_stats`` (artefacto ``signal_eval_stats``).
``edge`` es del binding (``edge_basis=constant_binding``); no mide ranking.

HOLDs y exits no alimentan el tick de entradas (las salidas las gestiona el
PositionManager del bucle). La regla de salida de la estrategia que ABRIÓ la
posición se evalúa con ``evaluate_strategy_exit`` sobre las mismas barras PIT y
se cablea como ``thesis_invalid`` en el PositionManager; stop/T1/T2/trailing
siguen siendo el suelo garantista. Ver ADR-056.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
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
    "RebindScheduleEntry",
    "RebindingExecutableSimSignalProvider",
    "SignalEvalStats",
    "apply_weekly_rebind_stub",
    "evaluate_strategy_exit",
    "iso_week_key",
    "rebind_schedule_digest",
    "select_rebind_entry",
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
    sector_as_of: str | None = None
    sector_source: str | None = None
    liquidity_as_of: str | None = None
    liquidity_basis: str | None = None
    liquidity_sessions: int | None = None
    currency: str | None = None
    liquidity_currency: str | None = None
    sector_reference: str | None = None
    sector_source_version: str | None = None
    sector_retrieved_at: str | None = None
    edge: float = 0.5


@dataclass(frozen=True, slots=True)
class RebindScheduleEntry:
    """Entrada de reselección stub (S5.0): bindings vigentes desde ``as_of``."""

    as_of: str
    bindings: Mapping[str, FrozenExecutableBinding]

    def canonical(self) -> dict[str, Any]:
        day = str(self.as_of or "").strip()[:10]
        payload: dict[str, Any] = {"asOf": day, "bindings": {}}
        for symbol in sorted(self.bindings.keys(), key=str):
            binding = self.bindings[symbol]
            payload["bindings"][str(symbol)] = {
                "executableId": str(binding.executable.get("id") or ""),
                "strategyDefinitionId": binding.strategy_definition_id,
                "strategyVersion": binding.strategy_version,
                "strategyPresetKey": binding.strategy_preset_key,
                "edge": float(binding.edge),
            }
        return payload


def iso_week_key(day: str) -> str:
    """Clave estable de semana ISO (``YYYY-Www``) para frontera de rebind."""
    d = date.fromisoformat(str(day or "").strip()[:10])
    year, week, _ = d.isocalendar()
    return f"{year}-W{week:02d}"


def select_rebind_entry(
    schedule: Sequence[RebindScheduleEntry],
    *,
    day: str,
) -> RebindScheduleEntry | None:
    """Última entrada con ``asOf <= day`` (fail-closed: ignora lookahead)."""
    day_key = str(day or "").strip()[:10]
    if not day_key:
        return None
    eligible: list[RebindScheduleEntry] = []
    for entry in schedule:
        as_of = str(entry.as_of or "").strip()[:10]
        if as_of and as_of <= day_key:
            eligible.append(entry)
    if not eligible:
        return None
    eligible.sort(key=lambda e: str(e.as_of or "").strip()[:10])
    return eligible[-1]


def rebind_schedule_digest(schedule: Sequence[RebindScheduleEntry]) -> str:
    """Digest estable del schedule stub (entra en el hash Mode B)."""
    payload = [entry.canonical() for entry in schedule]
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def apply_weekly_rebind_stub(
    provider: RebindingExecutableSimSignalProvider,
    schedule: Sequence[RebindScheduleEntry],
    *,
    day: str,
    last_week_key: str | None,
) -> tuple[str | None, bool]:
    """Rebind solo al cambiar de semana ISO; usa schedule con ``asOf <= D``.

    Returns ``(week_key, rebound)``.
    """
    week_key = iso_week_key(day)
    if last_week_key == week_key:
        return week_key, False
    entry = select_rebind_entry(schedule, day=day)
    if entry is None:
        return week_key, False
    provider.rebind(entry.bindings)
    return week_key, True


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
        return _signals_for_day_from_bindings(
            self.bindings,
            day,
            bars_by_symbol=bars_by_symbol,
            universe=universe,
            next_day=next_day,
            default_edge=self.default_edge,
            eval_stats=self.eval_stats,
        )

    def executable_for_symbol(self, symbol: str) -> dict[str, Any] | None:
        """Snapshot del executable vigente para ``symbol`` (para congelar la salida)."""
        binding = _binding_for_symbol(self.bindings, symbol)
        if binding is None:
            return None
        return dict(binding.executable)

    def snapshot_eval_stats(self) -> dict[str, Any]:
        """Foto del acumulador para el artefacto de run."""
        return self.eval_stats.snapshot()


@dataclass(slots=True)
class RebindingExecutableSimSignalProvider:
    """Mode B (S5.0): mismos evals que Frozen, bindings mutables por rebind stub."""

    bindings: dict[str, FrozenExecutableBinding] = field(default_factory=dict)
    execution_bars_by_symbol: Mapping[str, Sequence[Any]] = field(default_factory=dict)
    default_edge: float = 0.5
    eval_stats: SignalEvalStats = field(default_factory=SignalEvalStats)

    def rebind(self, bindings: Mapping[str, FrozenExecutableBinding]) -> None:
        self.bindings = {
            str(symbol).strip().upper(): binding
            for symbol, binding in bindings.items()
            if str(symbol).strip()
        }

    def signals_for_day(
        self,
        day: str,
        *,
        bars_by_symbol: Mapping[str, Sequence[Any]],
        universe: Sequence[str],
        next_day: str | None,
    ) -> list[V2Signal]:
        return _signals_for_day_from_bindings(
            self.bindings,
            day,
            bars_by_symbol=bars_by_symbol,
            universe=universe,
            next_day=next_day,
            default_edge=self.default_edge,
            eval_stats=self.eval_stats,
        )

    def executable_for_symbol(self, symbol: str) -> dict[str, Any] | None:
        """Snapshot del executable vigente para ``symbol`` (para congelar la salida)."""
        binding = _binding_for_symbol(self.bindings, symbol)
        if binding is None:
            return None
        return dict(binding.executable)

    def snapshot_eval_stats(self) -> dict[str, Any]:
        return self.eval_stats.snapshot()


def _binding_for_symbol(
    bindings: Mapping[str, FrozenExecutableBinding],
    symbol: str,
) -> FrozenExecutableBinding | None:
    sym = str(symbol or "").strip()
    if not sym:
        return None
    return bindings.get(sym) or bindings.get(sym.upper())


def _signals_for_day_from_bindings(
    bindings: Mapping[str, FrozenExecutableBinding],
    day: str,
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    universe: Sequence[str],
    next_day: str | None,
    default_edge: float,
    eval_stats: SignalEvalStats,
) -> list[V2Signal]:
    del next_day  # fill D+1 lo resuelve el bucle; no se declara en la señal
    out: list[V2Signal] = []
    day_key = str(day or "").strip()[:10]
    eval_stats.begin_day(day_key)
    for symbol in universe:
        eval_stats.record_considered()
        sym = str(symbol or "").strip()
        sym_key = sym.upper()
        binding = bindings.get(sym) or bindings.get(sym_key)
        if binding is None:
            eval_stats.record_skip(sym or str(symbol), "no_binding")
            continue
        bars = list(
            bars_by_symbol.get(sym, ())
            or bars_by_symbol.get(sym_key, ())
            or ()
        )
        if not bars:
            eval_stats.record_skip(sym or str(symbol), "no_bars")
            continue
        kind, reason = _evaluate_entry_kind(
            dict(binding.executable),
            bars,
            sym_key or sym,
        )
        if kind != "entry_long":
            if reason:
                eval_stats.record_skip(str(symbol), reason)
            continue
        last = bars[-1]
        close = bar_close(last)
        if close is None:
            eval_stats.record_skip(str(symbol), "no_close")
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
                    binding.edge if binding.edge is not None else default_edge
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
        eval_stats.record_buy()
    return out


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


def evaluate_strategy_exit(
    executable: Mapping[str, Any],
    bars: Sequence[Any],
    symbol: str,
) -> bool:
    """¿La regla de SALIDA de la estrategia se cumple en la última barra PIT?

    Mismo criterio que el decisor ACTIVE (``evaluate_strategy_last_bar`` con
    posición abierta + regla de salida de nivel sobre el OHLCV real). Fail-closed:
    sin barras, warmup insuficiente o error ⇒ ``False`` (no inventa una venta).
    """
    if not executable or not bars:
        return False
    try:
        from bolsa_analytics.signals.preset_evaluability import evaluability_reason
        from bolsa_analytics.signals.preset_rules import (
            enrich_definition_with_preset_rules,
        )
        from bolsa_analytics.signals.rules_engine import evaluate_rules_bar
        from bolsa_analytics.signals.strategy import (
            StrategyBarInput,
            evaluate_strategy_last_bar,
        )
    except ImportError:  # pragma: no cover — entorno incompleto
        return False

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
        return False

    try:
        definition = dict(executable)
        indicator_context = build_signal_indicator_context(bars, definition)
        warmup_reason = evaluability_reason(
            definition,
            indicator_context or {},
            bar_count=len(bar_inputs),
        )
        if warmup_reason is not None:
            return False
        events = evaluate_strategy_last_bar(
            definition,
            bar_inputs,
            instrument_id=symbol,
            mode="gated",
            indicator_context=indicator_context or None,
            assume_long=True,
        )
        if any(getattr(event, "kind", None) == "exit" for event in events):
            return True
        closes = [float(bar.close) for bar in bar_inputs]
        resolved = enrich_definition_with_preset_rules(definition)
        kind = evaluate_rules_bar(
            resolved,
            index=len(closes) - 1,
            context=indicator_context or {},
            closes=closes,
            side="exits",
        )
        return kind == "exit"
    except Exception:  # noqa: BLE001 — fail-closed: sin venta inventada
        logger.debug("sim strategy exit eval failed symbol=%s", symbol, exc_info=True)
        return False

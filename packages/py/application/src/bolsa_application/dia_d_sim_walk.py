"""Simulador DÍA-D (Sim Walk) — Modo A + Modo B (S5.1 LAB PIT + feedback cerrado).

S0–S2.1 / S3–S4.2: ver ADR-056. S5.0 abrió ``run_mode_b`` (stub + feedback
in-memory). S5.1: reselección LAB PIT semanal + feedback cerrado mid-walk
(round-trip → ``apply_feedback_signal_sync``); API/UI siguen Mode A.

Ver ADR-056. Distinto del walker observacional ADR-055 (``dia_d_walk``).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from bolsa_analytics.backtest import (
    REFERENCE_COSTS,
    BacktestCostModel,
    buy_fill_price,
    commission_for,
    sell_fill_price,
)
from bolsa_application.closed_bars import bar_day, clamp_bars_as_of, resolve_as_of

__all__ = [
    "SCHEMA_VERSION",
    "DEFAULT_WINDOW_MONTHS",
    "DEFAULT_MAX_TRADING_DAYS",
    "DEFAULT_INITIAL_CAPITAL",
    "DEFAULT_SLIPPAGE_BPS",
    "PROMOTE_DISARM_MESSAGE",
    "SimMode",
    "HonestyLabel",
    "SimClock",
    "SimRunInputs",
    "SimRunArtifact",
    "VirtualBook",
    "PendingFill",
    "SimSignalProvider",
    "SimRunMetrics",
    "honesty_label_for",
    "input_hash",
    "bars_as_of",
    "default_t0_t1",
    "empty_artifact",
    "normalize_universe",
    "resolve_code_version",
    "validate_sim_run_inputs",
    "make_sim_run_inputs",
    "bar_open",
    "bar_close",
    "trading_calendar",
    "run_mode_a",
    "run_mode_b",
    "SCORE_FAILURES_MAX",
    "accumulate_score_failures",
    "equity_points_from_daily_curve",
    "metrics_from_daily_curve",
    "contrast_with_real_book",
    "decision_contrast_with_real_book",
    "attach_s2",
]

SCHEMA_VERSION = "dia-d-sim-walk-v6"

# Cap de filas ``scoreFailures`` en Mode B (dedupe + tope duro).
SCORE_FAILURES_MAX = 100


def _score_failure_dedupe_key(row: Mapping[str, Any]) -> tuple[str, str, str]:
    return (
        str(row.get("symbol") or ""),
        str(row.get("strategyDefinitionId") or ""),
        str(row.get("reason") or ""),
    )


def accumulate_score_failures(
    dest: list[dict[str, Any]],
    seen: set[tuple[str, str, str]],
    incoming: Sequence[Mapping[str, Any]],
    *,
    max_rows: int = SCORE_FAILURES_MAX,
    counters: dict[str, int] | None = None,
) -> None:
    """Acumula fallos de score con dedupe ``(symbol, strategyDefinitionId, reason)`` y tope.

    ``counters`` (opcional) recibe ``total`` (eventos vistos) y ``truncated``
    (únicos descartados por el tope).
    """
    tallies = counters if counters is not None else {}
    for raw in incoming:
        tallies["total"] = int(tallies.get("total", 0)) + 1
        row = dict(raw)
        key = _score_failure_dedupe_key(row)
        if key in seen:
            continue
        seen.add(key)
        if len(dest) >= max_rows:
            tallies["truncated"] = int(tallies.get("truncated", 0)) + 1
            continue
        dest.append(row)

EDGE_BASIS_NOTE = (
    "edge_basis=constant_binding: edge del proveedor PIT es del binding "
    "(default 0.5); no mide ranking ni calidad de selección "
    "(walk fricción = REFERENCE_COSTS; ranking Mode B ≠ edge)."
)

DEFAULT_WINDOW_MONTHS = 12
DEFAULT_MAX_TRADING_DAYS = 260
DEFAULT_INITIAL_CAPITAL = 100_000.0
DEFAULT_SLIPPAGE_BPS = 5.0
#: Tolva de cantidad residual ("polvo"): por debajo se considera cierre efectivo.
_QTY_DUST_TOLERANCE = 1e-4
#: Tolerancia de conciliación libro virtual ↔ PositionState.remaining_quantity.
_QTY_RECONCILE_TOLERANCE = 1e-4

PROMOTE_DISARM_MESSAGE = (
    "Promote dejó enabled=False (AUTO desarmado); debes volver a activar con PUT."
)

SimMode = Literal["A", "B"]
HonestyLabel = Literal["hindsight", "walk-forward"]


def honesty_label_for(mode: SimMode) -> HonestyLabel:
    """Modo A = hindsight; Modo B = walk-forward."""
    return "walk-forward" if mode == "B" else "hindsight"


@dataclass(frozen=True, slots=True)
class SimClock:
    """Reloj de simulación: decisión en cierre de ``D``; datos ``<= D``."""

    as_of: str  # YYYY-MM-DD

    @classmethod
    def from_day(cls, day: str | date | datetime) -> SimClock:
        return cls(as_of=resolve_as_of(day))

    def allows(self, bar_day_value: str) -> bool:
        day = str(bar_day_value or "").strip()[:10]
        return bool(day) and bool(self.as_of) and day <= self.as_of


@dataclass(frozen=True, slots=True)
class SimRunInputs:
    """Entradas canónicas de un run. Sin I/O. Preferir ``make_sim_run_inputs``."""

    policy: Mapping[str, Any]
    mode: SimMode
    t0: str
    t1: str
    universe: tuple[str, ...]
    initial_capital: float = DEFAULT_INITIAL_CAPITAL
    slippage_bps: float = DEFAULT_SLIPPAGE_BPS
    seed: int = 0
    code_version: str = SCHEMA_VERSION
    max_trading_days: int = DEFAULT_MAX_TRADING_DAYS
    # A-07: descriptor versionado/digest del calendario usado (None = legacy).
    calendar_descriptor: Mapping[str, Any] | None = None
    # Trazabilidad determinista de extensión de inputs (p. ej. backfill OHLCV).
    # Solo se incluye en ``input_hash`` cuando existe, para no alterar hashes legacy.
    input_provenance: Mapping[str, Any] | None = None

    def honesty_label(self) -> HonestyLabel:
        return honesty_label_for(self.mode)


@dataclass(frozen=True, slots=True)
class SimRunArtifact:
    """Artefacto de run (curva S1; honestidad S1.1; métricas S2; S2.1 reparto/diff; v5 stats)."""

    schema_version: str
    inputs: SimRunInputs
    input_hash: str
    honesty_label: HonestyLabel
    daily_curve: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)
    truncated: bool = False
    requested_trading_days: int | None = None
    used_trading_days: int | None = None
    portfolio_feedback: Mapping[str, Any] | None = None
    metrics: Mapping[str, Any] | None = None
    contrast: tuple[Mapping[str, Any], ...] | None = None
    decision_contrast: Mapping[str, Any] | None = None
    signal_eval_stats: Mapping[str, Any] | None = None
    feedback_actions: tuple[Mapping[str, Any], ...] | None = None
    score_failures: tuple[Mapping[str, Any], ...] | None = None
    rotation_events: tuple[Mapping[str, Any], ...] | None = None
    aborted: bool = False
    notes: tuple[str, ...] = (
        "S1.1 Modo A: cupos + PositionManager SELL + régimen PIT + reject cash.",
        "DINERO VIRTUAL · workers AUTO OFF · no escribe política activa.",
        "Modo A = hindsight: estresa cupos/pesos/vetos; no mide calidad de selección.",
        "portfolioFeedback=null intencional (feedback cerrado = S5 / Modo B).",
        "Cupos: gasto al día de fill; reserved≈0 (pending BUY liquida al open D+1).",
        "Stop tocado en D ⇒ SELL en open(D+1) (gap), no al precio del stop.",
        "Sizing PIT a close(D) (execution_price=None); fill a open(D+1)+slippage bps.",
        EDGE_BASIS_NOTE,
    )


@dataclass(slots=True)
class VirtualBook:
    """Libro in-memory del Sim Walk. Cero persistencia."""

    cash: float
    positions: dict[str, float] = field(default_factory=dict)
    entry_prices: dict[str, float] = field(default_factory=dict)
    marks: dict[str, float] = field(default_factory=dict)

    def equity(self) -> float:
        total = float(self.cash)
        for symbol, qty in self.positions.items():
            if qty <= 0:
                continue
            mark = self.marks.get(symbol, self.entry_prices.get(symbol, 0.0))
            total += float(qty) * float(mark)
        return total

    def mark_to_market(self, marks: Mapping[str, float]) -> None:
        for symbol, price in marks.items():
            if symbol in self.positions and self.positions[symbol] > 0:
                self.marks[symbol] = float(price)

    def apply_buy(
        self,
        symbol: str,
        quantity: float,
        price: float,
        *,
        commission: float = 0.0,
    ) -> bool:
        """Aplica BUY completo. Fail-closed: si ``cost > cash`` no reduce qty ni muta."""
        qty = float(quantity)
        px = float(price)
        fee = max(0.0, float(commission))
        if qty <= 0 or px <= 0:
            return False
        cost = qty * px + fee
        if cost > self.cash + 1e-9:
            # Fail-closed: no fill parcial; el llamante registra skipped_insufficient_cash.
            return False
        prev = float(self.positions.get(symbol, 0.0))
        prev_entry = float(self.entry_prices.get(symbol, px))
        new_qty = prev + qty
        if new_qty > 0:
            self.entry_prices[symbol] = (
                (prev_entry * prev + px * qty) / new_qty if prev > 0 else px
            )
        self.positions[symbol] = new_qty
        self.marks[symbol] = px
        self.cash -= cost
        return True

    def apply_sell(
        self,
        symbol: str,
        quantity: float,
        price: float,
        *,
        commission: float = 0.0,
    ) -> None:
        qty = min(float(quantity), float(self.positions.get(symbol, 0.0)))
        px = float(price)
        fee = max(0.0, float(commission))
        if qty <= 0 or px <= 0:
            return
        self.cash += qty * px - fee
        remaining = float(self.positions.get(symbol, 0.0)) - qty
        if remaining <= 1e-12:
            self.positions.pop(symbol, None)
            self.entry_prices.pop(symbol, None)
            self.marks.pop(symbol, None)
        else:
            self.positions[symbol] = remaining
            self.marks[symbol] = px

    def snapshot_dicts(self) -> tuple[dict[str, float], dict[str, float], dict[str, float]]:
        return (
            {k: float(v) for k, v in self.positions.items() if v > 0},
            {k: float(v) for k, v in self.entry_prices.items()},
            {k: float(v) for k, v in self.marks.items()},
        )


@dataclass(frozen=True, slots=True)
class PendingFill:
    """Orden aprobada en ``close(decision_day)``, a liquidar en ``open(fill_day)``."""

    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: float
    fill_day: str
    decision_day: str
    decision_price: float
    trade_plan: Mapping[str, Any] | None = None
    exit_reason_codes: tuple[str, ...] = ()
    strategy_definition_id: str | None = None
    #: Snapshot de la estrategia que abre la posición: conserva su regla de salida
    #: aunque una rotación semanal posterior cambie el binding del símbolo.
    strategy_executable: Mapping[str, Any] | None = None


@runtime_checkable
class SimSignalProvider(Protocol):
    """Produce señales del día ``D`` con datos PIT (``bars_as_of`` ya aplicados por el bucle)."""

    def signals_for_day(
        self,
        day: str,
        *,
        bars_by_symbol: Mapping[str, Sequence[Any]],
        universe: Sequence[str],
        next_day: str | None,
    ) -> list[Any]: ...


def normalize_universe(universe: Sequence[str] | None) -> tuple[str, ...]:
    """Strip, dedupe (primera aparición), sort canónico."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in universe or ():
        symbol = str(raw or "").strip()
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        cleaned.append(symbol)
    return tuple(sorted(cleaned))


def resolve_code_version() -> str:
    """Versión de código inyectable (package root) o fallback al schema id."""
    try:
        # packages/py/application/src/bolsa_application/ → repo root
        root = Path(__file__).resolve().parents[5]
        package_json = root / "package.json"
        if package_json.is_file():
            data = json.loads(package_json.read_text(encoding="utf-8"))
            version = str(data.get("version") or "").strip()
            if version:
                return version
    except (OSError, json.JSONDecodeError, IndexError, TypeError, ValueError):
        pass
    return SCHEMA_VERSION


def validate_sim_run_inputs(inputs: SimRunInputs) -> None:
    """Valida ventana, capital, slippage y tope de días. ``ValueError`` si inválido."""
    t0 = str(inputs.t0 or "").strip()[:10]
    t1 = str(inputs.t1 or "").strip()[:10]
    if not t0 or not t1:
        raise ValueError("sim_run_inputs: t0 and t1 are required (YYYY-MM-DD)")
    if t0 > t1:
        raise ValueError(f"sim_run_inputs: t0 ({t0}) must be <= t1 ({t1})")
    if float(inputs.initial_capital) <= 0:
        raise ValueError("sim_run_inputs: initial_capital must be > 0")
    if float(inputs.slippage_bps) < 0:
        raise ValueError("sim_run_inputs: slippage_bps must be >= 0")
    if int(inputs.max_trading_days) <= 0:
        raise ValueError("sim_run_inputs: max_trading_days must be > 0")
    if inputs.mode not in ("A", "B"):
        raise ValueError(f"sim_run_inputs: unknown mode {inputs.mode!r}")


def make_sim_run_inputs(
    *,
    policy: Mapping[str, Any],
    mode: SimMode,
    t0: str,
    t1: str,
    universe: Sequence[str],
    initial_capital: float = DEFAULT_INITIAL_CAPITAL,
    slippage_bps: float = DEFAULT_SLIPPAGE_BPS,
    seed: int = 0,
    code_version: str | None = None,
    max_trading_days: int = DEFAULT_MAX_TRADING_DAYS,
    input_provenance: Mapping[str, Any] | None = None,
) -> SimRunInputs:
    """Factory: normaliza universo, inyecta ``code_version`` y valida."""
    inputs = SimRunInputs(
        policy=dict(policy),
        mode=mode,
        t0=str(t0).strip()[:10],
        t1=str(t1).strip()[:10],
        universe=normalize_universe(universe),
        initial_capital=float(initial_capital),
        slippage_bps=float(slippage_bps),
        seed=int(seed),
        code_version=str(code_version) if code_version is not None else resolve_code_version(),
        max_trading_days=int(max_trading_days),
        input_provenance=(
            dict(input_provenance) if input_provenance is not None else None
        ),
    )
    validate_sim_run_inputs(inputs)
    return inputs


def bars_as_of(bars: Sequence[Any] | None, as_of: str | date | datetime | SimClock) -> list[Any]:
    """Barras con día ``<= as_of`` (misma guardia que producción: ``clamp_bars_as_of``)."""
    limit = as_of.as_of if isinstance(as_of, SimClock) else as_of
    return clamp_bars_as_of(bars, limit)


def _canonical_policy(policy: Mapping[str, Any]) -> dict[str, Any]:
    """Ordena claves de primer nivel para hash estable."""
    return {str(k): policy[k] for k in sorted(policy.keys(), key=str)}


def input_hash(
    inputs: SimRunInputs,
    *,
    extra: Mapping[str, Any] | None = None,
) -> str:
    """Hash estable de entradas (mismas entradas ⇒ mismo digest)."""
    payload: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "code_version": inputs.code_version,
        "mode": inputs.mode,
        "honesty": honesty_label_for(inputs.mode),
        "t0": inputs.t0,
        "t1": inputs.t1,
        "universe": list(normalize_universe(inputs.universe)),
        "initial_capital": float(inputs.initial_capital),
        "slippage_bps": float(inputs.slippage_bps),
        "seed": int(inputs.seed),
        "max_trading_days": int(inputs.max_trading_days),
        "policy": _canonical_policy(dict(inputs.policy)),
        "walkCosts": {
            "commissionBps": float(REFERENCE_COSTS.commission_bps),
            "slippageBps": float(REFERENCE_COSTS.slippage_bps),
            "spreadBps": float(REFERENCE_COSTS.spread_bps),
        },
    }
    if inputs.calendar_descriptor is not None:
        payload["calendar"] = inputs.calendar_descriptor
    if inputs.input_provenance is not None:
        payload["input_provenance"] = dict(inputs.input_provenance)
    if extra:
        payload["extra"] = dict(extra)
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def default_t0_t1(*, as_of: date | None = None, months: int = DEFAULT_WINDOW_MONTHS) -> tuple[str, str]:
    """Ventana por defecto (NO reproducible: usa ``date.today()`` local).

    No entra en ``input_hash``. Para runs reproducibles pasar ``t0``/``t1``
    explícitos a ``make_sim_run_inputs`` / ``run_mode_a``.
    """
    end = as_of or date.today()
    # Aproximación calendario: 30 días × months (tope de negocio en max_trading_days).
    start = end - timedelta(days=30 * max(1, int(months)))
    return start.isoformat(), end.isoformat()


def empty_artifact(inputs: SimRunInputs) -> SimRunArtifact:
    """Artefacto sin bucle: inputs + hash + etiqueta; curva diaria vacía."""
    digest = input_hash(inputs)
    return SimRunArtifact(
        schema_version=SCHEMA_VERSION,
        inputs=inputs,
        input_hash=digest,
        honesty_label=inputs.honesty_label(),
        portfolio_feedback=None,
        notes=(
            "Contrato vacío: sin bucle diario; daily_curve vacío.",
            "DINERO VIRTUAL · workers AUTO OFF · no escribe política activa.",
            "portfolioFeedback=null intencional (feedback cerrado = S5 / Modo B).",
            EDGE_BASIS_NOTE,
        ),
    )


def _signal_eval_stats_from_provider(signal_provider: Any) -> Mapping[str, Any] | None:
    """Extrae stats del proveedor PIT si expone ``snapshot_eval_stats`` / ``eval_stats``."""
    snapshot = getattr(signal_provider, "snapshot_eval_stats", None)
    if callable(snapshot):
        raw = snapshot()
        return dict(raw) if isinstance(raw, Mapping) else None
    stats = getattr(signal_provider, "eval_stats", None)
    snap = getattr(stats, "snapshot", None)
    if callable(snap):
        raw = snap()
        return dict(raw) if isinstance(raw, Mapping) else None
    return None


def bar_open(bar: Any) -> float | None:
    """Open de una barra (Mapping o attr); ``None`` si ausente/no finito."""
    raw = bar.get("open") if isinstance(bar, Mapping) else getattr(bar, "open", None)
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return value if value == value and value > 0 else None  # noqa: PLR0124 NaN check


def bar_close(bar: Any) -> float | None:
    """Close de una barra; ``None`` si ausente/no finito."""
    raw = bar.get("close") if isinstance(bar, Mapping) else getattr(bar, "close", None)
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return value if value == value and value > 0 else None  # noqa: PLR0124


def _bar_extreme(bar: Any, key: str) -> float | None:
    raw = bar.get(key) if isinstance(bar, Mapping) else getattr(bar, key, None)
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return value if value == value and value > 0 else None  # noqa: PLR0124


def _collect_trading_days(
    bars_by_symbol: Mapping[str, Sequence[Any]],
    *,
    t0: str,
    t1: str,
    universe: Sequence[str],
    calendar_manifest: Any | None = None,
    allow_legacy_calendar: bool = False,
) -> tuple[str, ...]:
    """Días bursátiles en ``[t0, t1]``.

    Con manifiesto (A-07) el calendario es la autoridad: solo sesiones válidas
    dentro de cobertura, festivos excluidos y fechas fuera de rango fallan
    cerradas. Sin manifiesto falla cerrado salvo ``allow_legacy_calendar=True``.
    """
    if calendar_manifest is not None:
        start = date.fromisoformat(str(t0).strip()[:10])
        end = date.fromisoformat(str(t1).strip()[:10])
        sessions = calendar_manifest.trading_days(start, end)
        return tuple(day.isoformat() for day in sessions)
    if not allow_legacy_calendar:
        from bolsa_market.market_calendar import CalendarError  # noqa: PLC0415

        raise CalendarError("calendar_manifest_required")
    days: set[str] = set()
    for symbol in universe:
        for bar in bars_by_symbol.get(symbol, ()) or ():
            day = bar_day(bar)
            if day and t0 <= day <= t1:
                days.add(day)
    return tuple(sorted(days))


def trading_calendar(
    bars_by_symbol: Mapping[str, Sequence[Any]],
    *,
    t0: str,
    t1: str,
    universe: Sequence[str],
    max_trading_days: int,
    calendar_manifest: Any | None = None,
    allow_legacy_calendar: bool = False,
) -> tuple[str, ...]:
    """Días bursátiles en ``[t0, t1]`` acotados a ``max_trading_days``.

    Con ``calendar_manifest`` (A-07) usa las sesiones válidas del manifiesto, no la
    unión de barras (una sesión sin barra no se convierte en un día inventado con
    precios sintéticos; el motor falla cerrado). Sin manifiesto se exige
    ``allow_legacy_calendar=True`` de forma explícita.
    """
    ordered = _collect_trading_days(
        bars_by_symbol,
        t0=t0,
        t1=t1,
        universe=universe,
        calendar_manifest=calendar_manifest,
        allow_legacy_calendar=allow_legacy_calendar,
    )
    if len(ordered) > int(max_trading_days):
        return ordered[: int(max_trading_days)]
    return ordered


def _index_bars_by_day(
    bars_by_symbol: Mapping[str, Sequence[Any]],
) -> dict[str, dict[str, Any]]:
    """Índice ``symbol → day → bar`` para lookup O(1) en el bucle."""
    index: dict[str, dict[str, Any]] = {}
    for symbol, bars in bars_by_symbol.items():
        by_day: dict[str, Any] = {}
        for bar in bars or ():
            day = bar_day(bar)
            if day:
                by_day[day] = bar
        index[str(symbol)] = by_day
    return index


def _slippage_price(side: Literal["BUY", "SELL"], open_px: float, slippage_bps: float) -> float:
    """Legacy helper (slippage only). Prefer ``_walk_fill_price`` + REFERENCE_COSTS."""
    frac = float(slippage_bps) / 10_000.0
    if side == "BUY":
        return open_px * (1.0 + frac)
    return open_px * (1.0 - frac)


def _walk_cost_model() -> BacktestCostModel:
    """Fricción del walk = misma referencia LAB (commission + slip + spread)."""
    return REFERENCE_COSTS


def _walk_fill_price(
    side: Literal["BUY", "SELL"],
    open_px: float,
    *,
    costs: BacktestCostModel | None = None,
) -> float:
    model = costs if costs is not None else _walk_cost_model()
    if side == "BUY":
        return float(buy_fill_price(open_px, model))
    return float(sell_fill_price(open_px, model))


def _bar_on_day(
    bars: Sequence[Any] | None,
    day: str,
    *,
    index: Mapping[str, Any] | None = None,
) -> Any | None:
    if index is not None:
        return index.get(day)
    for bar in bars or ():
        if bar_day(bar) == day:
            return bar
    return None


def _close_marks(
    bars_index: Mapping[str, Mapping[str, Any]],
    day: str,
    symbols: Sequence[str],
) -> dict[str, float]:
    marks: dict[str, float] = {}
    for symbol in symbols:
        bar = bars_index.get(symbol, {}).get(day)
        if bar is None:
            continue
        close = bar_close(bar)
        if close is not None:
            marks[symbol] = close
    return marks


def _quantity_from_decision(decision: Any) -> float:
    plan = getattr(decision, "trade_plan", None)
    if plan is not None:
        qty = getattr(plan, "quantity", None)
        if qty is not None:
            try:
                return float(qty)
            except (TypeError, ValueError):
                pass
    allocation = getattr(decision, "allocation", None) or {}
    if isinstance(allocation, Mapping):
        raw = allocation.get("quantity")
        try:
            return float(raw) if raw is not None else 0.0
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def _trade_plan_dict(decision: Any) -> dict[str, Any] | None:
    plan = getattr(decision, "trade_plan", None)
    if plan is None:
        return None
    to_dict = getattr(plan, "to_dict", None)
    if callable(to_dict):
        raw = to_dict()
        return dict(raw) if isinstance(raw, Mapping) else None
    if isinstance(plan, Mapping):
        return dict(plan)
    return None


def _utc_day_start(day: str) -> datetime:
    y, m, d = (int(part) for part in day.split("-", 2))
    return datetime(y, m, d, tzinfo=UTC)


def _utc_day_end(day: str) -> datetime:
    y, m, d = (int(part) for part in day.split("-", 2))
    return datetime(y, m, d, 23, 59, 59, tzinfo=UTC)


def _reserved_buy_notional(pending: Sequence[PendingFill]) -> float:
    total = 0.0
    for order in pending:
        if order.side != "BUY":
            continue
        qty = float(order.quantity)
        px = float(order.decision_price)
        if qty > 0 and px > 0:
            total += qty * px
    return total


def _compute_pit_regimes(
    pit_bars: Mapping[str, Sequence[Any]],
) -> tuple[str, dict[str, str]]:
    """Clasifica régimen por símbolo (PIT) y agrega al eje operativo."""
    from bolsa_analytics.cognitive.market_regime_gate import map_trial_regime  # noqa: PLC0415
    from bolsa_application.auto_v2_entry import aggregate_trial_regime  # noqa: PLC0415
    from bolsa_application.discovery_market_regime import classify_market_regime  # noqa: PLC0415

    trial_by_symbol = {
        str(symbol): classify_market_regime(list(bars or []))
        for symbol, bars in pit_bars.items()
    }
    trial_agg = aggregate_trial_regime(trial_by_symbol.values())
    return map_trial_regime(trial_agg), trial_by_symbol


def _stops_from_positions(positions_state: Mapping[str, Any]) -> dict[str, float]:
    stops: dict[str, float] = {}
    for symbol, pos in positions_state.items():
        stop = getattr(pos, "current_stop", None)
        remaining = float(getattr(pos, "remaining_quantity", 0.0) or 0.0)
        if stop is None or remaining <= 0:
            continue
        try:
            value = float(stop)
        except (TypeError, ValueError):
            continue
        if value == value and value > 0:  # noqa: PLR0124
            stops[str(symbol)] = value
    return stops


def _executable_for_symbol(
    signal_provider: Any,
    symbol: str,
) -> Mapping[str, Any] | None:
    """Snapshot del executable vigente en el proveedor (o ``None`` si no lo expone)."""
    resolver = getattr(signal_provider, "executable_for_symbol", None)
    if not callable(resolver):
        return None
    try:
        raw = resolver(symbol)
    except Exception:  # noqa: BLE001 — fail-closed: sin snapshot no se inventa salida
        return None
    return dict(raw) if isinstance(raw, Mapping) else None


def run_mode_a(
    inputs: SimRunInputs,
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    signal_provider: SimSignalProvider,
    account_id: str = "sim-walk",
    tunables: Any | None = None,
    regime: str | None = None,
    plan_tick: Callable[..., Any] | None = None,
    build_snapshot: Callable[..., Any] | None = None,
    real_fills: Sequence[Mapping[str, Any]] | None = None,
    compute_contrast: bool = False,
    sector_by_symbol: Mapping[str, str] | None = None,
    should_abort: Callable[[], bool] | None = None,
    on_day_progress: Callable[[Mapping[str, Any]], None] | None = None,
    calendar_manifest: Any | None = None,
    allow_legacy_calendar: bool = False,
    fa_gate: Callable[[str, str], Mapping[str, Any] | None] | None = None,
    hold_while_thesis_valid: bool = False,
) -> SimRunArtifact:
    """Bucle headless Modo A: decide en close(D), fill en open(D+1), libro virtual.

    Aislamiento: no escribe stores operativos ni política activa. El motor se
    invoca vía ``plan_v2_tick`` / ``build_worker_snapshot`` (inyectables para tests).

    A-07/F2: sin ``calendar_manifest`` la ejecución falla cerrada. La compatibilidad
    con la unión legada de barras exige opt-in explícito ``allow_legacy_calendar=True``
    (solo tests/arneses declarados).

    ``regime`` opcional: override de test. Si es ``None``, se clasifica PIT cada día
    (``classify_market_regime`` → ``aggregate_trial_regime`` → ``map_trial_regime``).
    Con override no se pasa ``regime_by_symbol`` (el agregado aplica a todas las entradas).

    S2/S2.1: al cerrar el bucle se adjunta ``attach_s2`` (métricas siempre;
    ``compute_contrast`` / ``real_fills`` / ``sector_by_symbol`` opcionales).

    S3: ``should_abort`` se consulta entre días (cancel cooperativo); ``on_day_progress``
    notifica tras cada fila de curva (worker async).
    """
    validate_sim_run_inputs(inputs)
    if inputs.mode != "A":
        raise ValueError("run_mode_a: only mode A is supported in S1 (use Mode B in S5)")
    return _run_sim_walk_loop(
        inputs,
        bars_by_symbol=bars_by_symbol,
        signal_provider=signal_provider,
        account_id=account_id,
        tunables=tunables,
        regime=regime,
        plan_tick=plan_tick,
        build_snapshot=build_snapshot,
        real_fills=real_fills,
        compute_contrast=compute_contrast,
        sector_by_symbol=sector_by_symbol,
        should_abort=should_abort,
        on_day_progress=on_day_progress,
        actor="sim-walk-mode-a",
        portfolio_feedback_state=None,
        before_day_signals=None,
        hash_extra=None,
        honesty_notes=None,
        closed_loop_feedback=False,
        calendar_manifest=calendar_manifest,
        allow_legacy_calendar=allow_legacy_calendar,
        fa_gate=fa_gate,
        hold_while_thesis_valid=hold_while_thesis_valid,
    )


def run_mode_b(
    inputs: SimRunInputs,
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    signal_provider: Any,
    rebind_schedule: Sequence[Any] = (),
    lab_candidates: Sequence[Any] | None = None,
    lab_reselector: Any | None = None,
    account_id: str = "sim-walk",
    tunables: Any | None = None,
    regime: str | None = None,
    plan_tick: Callable[..., Any] | None = None,
    build_snapshot: Callable[..., Any] | None = None,
    real_fills: Sequence[Mapping[str, Any]] | None = None,
    compute_contrast: bool = False,
    sector_by_symbol: Mapping[str, str] | None = None,
    should_abort: Callable[[], bool] | None = None,
    on_day_progress: Callable[[Mapping[str, Any]], None] | None = None,
    initial_feedback: Any | None = None,
    closed_loop_feedback: bool = True,
    rescore_on_rebind: bool = False,
    lab_score_initial_cash: float | None = None,
    lab_pool_source: str | None = None,
    lab_pool_top_k: int | None = None,
    calendar_manifest: Any | None = None,
    allow_legacy_calendar: bool = False,
    fa_gate: Callable[[str, str], Mapping[str, Any] | None] | None = None,
    refresh_lab_pool: Callable[[str], Sequence[Any]] | None = None,
    funnel_trace: list[dict[str, Any]] | None = None,
    hold_while_thesis_valid: bool = False,
    study_selection_ranking: bool = False,
) -> SimRunArtifact:
    """Bucle headless Modo B (S5.1/S5.2): LAB PIT semanal + feedback cerrado.

    Camino nominal: ``lab_candidates`` + reselección PIT en frontera ISO.
    Con ``rescore_on_rebind=True`` (pack/API S5.2) se puntúa el pool en cada
    frontera con barras ``<= D`` antes de reseleccionar.

    A-07/F2: sin ``calendar_manifest`` falla cerrado; la unión legada de barras solo
    se habilita con ``allow_legacy_calendar=True`` explícito (tests/arneses).
    """
    validate_sim_run_inputs(inputs)
    if inputs.mode != "B":
        raise ValueError("run_mode_b: only mode B is supported (Mode A → run_mode_a)")

    from bolsa_application.dia_d_sim_lab_reselect import (  # noqa: PLC0415
        ScoreOnPitBarsReselector,
        apply_weekly_lab_rebind,
        lab_candidates_digest,
    )
    from bolsa_application.dia_d_sim_lab_score import (  # noqa: PLC0415
        LAB_SCORE_INITIAL_CASH_DEFAULT,
        LAB_SCORE_METHOD,
        lab_score_cost_notes,
        lab_score_digest_fields,
        score_sim_lab_candidates_on_pit_bars,
    )
    from bolsa_application.dia_d_sim_signal_provider import (  # noqa: PLC0415
        apply_weekly_rebind_stub,
        iso_week_key,
        rebind_schedule_digest,
    )
    from bolsa_application.portfolio_auto_feedback import (  # noqa: PLC0415
        PortfolioFeedbackState,
    )

    if not hasattr(signal_provider, "rebind"):
        raise TypeError(
            "run_mode_b requiere RebindingExecutableSimSignalProvider (método rebind)"
        )

    candidates = tuple(lab_candidates or ())
    schedule = tuple(rebind_schedule or ())
    use_lab = len(candidates) > 0
    feedback_state = (
        initial_feedback.copy()
        if initial_feedback is not None and hasattr(initial_feedback, "copy")
        else (initial_feedback or PortfolioFeedbackState())
    )
    week_state: dict[str, str | None] = {"key": None}
    score_failure_rows: list[dict[str, Any]] = []
    score_failure_seen: set[tuple[str, str, str]] = set()
    score_failure_counters: dict[str, int] = {"total": 0, "truncated": 0}
    honesty_notes: tuple[str, ...]
    hash_extra: dict[str, Any]
    score_cash = (
        float(lab_score_initial_cash)
        if lab_score_initial_cash is not None
        else LAB_SCORE_INITIAL_CASH_DEFAULT
    )
    rotation_events: list[dict[str, Any]] = []
    strategy_exit_honesty = (
        "Salida de estrategia: la estrategia que abrió la posición conserva su regla "
        "de salida (thesis_invalidation) hasta cerrarla; la rotación semanal de #1 "
        "aplica solo a nuevas entradas y se registra en rotationEvents. Stops, "
        "T1/T2 y trailing siguen como suelo garantista."
        if not hold_while_thesis_valid
        else (
            "Salida de estrategia: la estrategia que abrió la posición conserva su regla "
            "de salida (thesis_invalidation) hasta cerrarla; la rotación semanal de #1 "
            "aplica solo a nuevas entradas y se registra en rotationEvents. Mientras la "
            "tesis siga válida no se recorta el libro con T1/T2. Stop estructural, "
            "invalidación, régimen y FA siguen siendo salidas de protección."
        )
    )

    def _binding_snapshot() -> dict[str, tuple[str, str, str]]:
        raw = getattr(signal_provider, "bindings", None)
        if not isinstance(raw, Mapping):
            return {}
        out: dict[str, tuple[str, str, str]] = {}
        for sym, binding in raw.items():
            executable = getattr(binding, "executable", None)
            exec_map = executable if isinstance(executable, Mapping) else {}
            out[str(sym).strip().upper()] = (
                str(getattr(binding, "strategy_definition_id", None) or ""),
                str(exec_map.get("id") or ""),
                str(getattr(binding, "strategy_version", None) or ""),
            )
        return out

    def _record_rotation(
        day: str,
        week_key: str | None,
        reason: str,
        before: Mapping[str, tuple[str, str, str]],
        after: Mapping[str, tuple[str, str, str]],
    ) -> None:
        changes: list[dict[str, Any]] = []
        for sym in sorted(set(before) | set(after)):
            old = before.get(sym)
            new = after.get(sym)
            if old == new:
                continue
            changes.append(
                {
                    "symbol": sym,
                    "fromStrategyDefinitionId": old[0] if old and old[0] else None,
                    "toStrategyDefinitionId": new[0] if new and new[0] else None,
                    "fromExecutableId": old[1] if old and old[1] else None,
                    "toExecutableId": new[1] if new and new[1] else None,
                    "fromStrategyVersion": old[2] if old and old[2] else None,
                    "toStrategyVersion": new[2] if new and new[2] else None,
                }
            )
        if not changes:
            return
        rotation_events.append(
            {
                "asOf": day,
                "weekKey": week_key,
                "kind": "rotation" if before else "initial",
                "reason": reason,
                "appliesTo": "new_entries_only",
                "openPositionsRetainEntryStrategy": True,
                "changes": changes,
            }
        )

    if use_lab:
        from bolsa_application.dia_d_sim_lab_pool import (  # noqa: PLC0415
            max_lab_pool_cardinality_per_symbol,
        )

        reselector = lab_reselector or ScoreOnPitBarsReselector()
        cand_digest = lab_candidates_digest(candidates)
        reselector_id = str(
            getattr(reselector, "reselector_id", None) or type(reselector).__name__
        )
        universe = tuple(inputs.universe)
        max_per_sym = max_lab_pool_cardinality_per_symbol(candidates)
        pool_source = str(lab_pool_source or "").strip() or "unspecified"
        pool_top_k = int(lab_pool_top_k) if lab_pool_top_k is not None else max_per_sym

        pool_holder: dict[str, tuple[Any, ...]] = {"candidates": tuple(candidates)}

        def _pool_rank1_degraded(day: str, pool: tuple[Any, ...]) -> bool:
            if not pool:
                return True
            batch = score_sim_lab_candidates_on_pit_bars(
                pool,
                bars_by_symbol=bars_by_symbol,
                as_of=day,
                initial_cash=score_cash,
                pool_k=pool_top_k,
            )
            scored = [c for c in batch.candidates if c.score is not None]
            if not scored:
                return True
            scored.sort(key=lambda c: float(c.score or 0.0), reverse=True)
            return float(scored[0].score or 0.0) < 0.0

        def _before_day(day: str) -> None:
            week_key = iso_week_key(day)
            week_changed = week_state["key"] != week_key
            degraded = False
            if (
                refresh_lab_pool is not None
                and not week_changed
                and week_state["key"] is not None
            ):
                degraded = _pool_rank1_degraded(day, pool_holder["candidates"])
            if refresh_lab_pool is not None and (week_changed or degraded):
                refreshed = tuple(refresh_lab_pool(day) or ())
                if refreshed:
                    pool_holder["candidates"] = refreshed
                    if funnel_trace is not None:
                        funnel_trace.append(
                            {
                                "asOf": day,
                                "reason": (
                                    "rank1_degraded" if degraded else "iso_week_or_start"
                                ),
                                "topK": len(refreshed),
                            }
                        )
                if degraded:
                    # Fuerza rebind mid-week: apply_weekly solo rebinda al cambiar ISO.
                    week_state["key"] = None
                    week_changed = True
            pool = pool_holder["candidates"]
            if rescore_on_rebind and week_changed:
                batch = score_sim_lab_candidates_on_pit_bars(
                    pool,
                    bars_by_symbol=bars_by_symbol,
                    as_of=day,
                    initial_cash=score_cash,
                    pool_k=pool_top_k,
                )
                pool = batch.candidates
                if study_selection_ranking:
                    from bolsa_application.dia_d_study_funnel import (  # noqa: PLC0415
                        apply_study_funnel_selection_scores,
                    )

                    pool = apply_study_funnel_selection_scores(
                        pool,
                        bars_by_symbol=bars_by_symbol,
                        as_of=day,
                        initial_cash=score_cash,
                    )
                pool_holder["candidates"] = tuple(pool)
                accumulate_score_failures(
                    score_failure_rows,
                    score_failure_seen,
                    batch.score_failures_payload(),
                    counters=score_failure_counters,
                )
            before_bindings = _binding_snapshot()
            week_state["key"], _rebound = apply_weekly_lab_rebind(
                signal_provider,
                reselector,
                pool,
                day=day,
                last_week_key=week_state["key"],
                bars_by_symbol=bars_by_symbol,
                universe=universe,
            )
            if _rebound:
                _record_rotation(
                    day,
                    week_state["key"],
                    "rank1_degraded" if degraded else "iso_week",
                    before_bindings,
                    _binding_snapshot(),
                )

        hash_extra = {
            "labCandidatesDigest": cand_digest,
            "reselectorId": reselector_id,
            "labPoolSource": pool_source,
            "labPoolTopK": pool_top_k,
            "labPoolMaxPerSymbol": max_per_sym,
            **lab_score_digest_fields(initial_cash=score_cash),
            "studySelectionRanking": bool(study_selection_ranking),
            "holdWhileThesisValid": bool(hold_while_thesis_valid),
        }
        if max_per_sym <= 1:
            pool_honesty = (
                "S5.2 Modo B LAB pool: singleton / eligibility filter, "
                f"no strategy competition (source={pool_source}; "
                f"maxPerSymbol={max_per_sym}; membership ≠ CPCV/OOS)."
            )
            k_penalty_honesty = (
                "S5.2 Modo B: selection K penalty N/A (pool K≤1); "
                f"score method={LAB_SCORE_METHOD} "
                "(CPCV mean OOS when bars suffice else holdout/IS; "
                "≠ full LAB CPCV/PBO)."
            )
        else:
            pool_honesty = (
                "S5.2 Modo B: multi-candidate LAB PIT pool "
                f"(source={pool_source}, topK={pool_top_k}, "
                f"maxPerSymbol={max_per_sym}); membership ≠ CPCV/OOS."
            )
            k_penalty_honesty = (
                "S5.2 Modo B: ranking applies selection K penalty "
                f"(alpha=0.25*log K, K={pool_top_k}); "
                f"score method={LAB_SCORE_METHOD} "
                "(CPCV mean OOS when bars suffice else holdout/IS; "
                "≠ full LAB CPCV/PBO)."
            )
        honesty_notes = (
            "S5.2 Modo B: walk-forward honesty; rebind semanal LAB PIT scores "
            f"(method={LAB_SCORE_METHOD}; ≠ full LAB CPCV/PBO) "
            f"(reselector={reselector_id}; no stub).",
            pool_honesty,
            k_penalty_honesty,
            (
                "S5.2 Modo B: lab pool membership fixed at t0 "
                "(research_trials ledger / is_score); weekly path rescores only "
                "— no mid-walk pool growth."
                if refresh_lab_pool is None
                else (
                    "Viaje DÍA-D walk-forward: re-embudo headless en frontera "
                    "ISO con barras ≤ D; TOP-3 se reconstruye, no se relee el ledger."
                )
            ),
            "S5.2 Modo B: membership ranking inherits selection bias of "
            "research_trials; ≠ CPCV/OOS selection quality.",
            f"labCandidatesDigest={cand_digest}",
            *lab_score_cost_notes(initial_cash=score_cash),
            "Week key avanza en frontera ISO aunque no haya elegible LAB.",
            "portfolioFeedback in-memory cerrado (persist=False); cero writes PG.",
            "DINERO VIRTUAL · workers AUTO OFF · no escribe política activa.",
            strategy_exit_honesty,
            *(
                (
                    "Viaje DÍA-D: ranking de estudio PIT por exceso vs B&H, "
                    "permanencia y CPCV; el CPCV sigue siendo fail-closed de elegibilidad.",
                )
                if study_selection_ranking
                else ()
            ),
            EDGE_BASIS_NOTE,
        )
    else:
        digest = rebind_schedule_digest(schedule)

        def _before_day(day: str) -> None:
            before_bindings = _binding_snapshot()
            week_state["key"], _rebound = apply_weekly_rebind_stub(
                signal_provider,
                schedule,
                day=day,
                last_week_key=week_state["key"],
            )
            if _rebound:
                _record_rotation(
                    day,
                    week_state["key"],
                    "stub_schedule",
                    before_bindings,
                    _binding_snapshot(),
                )

        hash_extra = {"rebindDigest": digest}
        honesty_notes = (
            "S5.1 Modo B legacy stubSchedule (tests); preferir lab_candidates.",
            f"rebindDigest={digest}",
            "portfolioFeedback in-memory (persist=False); cero writes PG.",
            "DINERO VIRTUAL · workers AUTO OFF · no escribe política activa.",
            strategy_exit_honesty,
            EDGE_BASIS_NOTE,
        )

    artifact = _run_sim_walk_loop(
        inputs,
        bars_by_symbol=bars_by_symbol,
        signal_provider=signal_provider,
        account_id=account_id,
        tunables=tunables,
        regime=regime,
        plan_tick=plan_tick,
        build_snapshot=build_snapshot,
        real_fills=real_fills,
        compute_contrast=compute_contrast,
        sector_by_symbol=sector_by_symbol,
        should_abort=should_abort,
        on_day_progress=on_day_progress,
        actor="sim-walk-mode-b",
        portfolio_feedback_state=feedback_state,
        before_day_signals=_before_day,
        hash_extra=hash_extra,
        honesty_notes=honesty_notes,
        closed_loop_feedback=bool(closed_loop_feedback),
        score_failures=score_failure_rows,
        calendar_manifest=calendar_manifest,
        allow_legacy_calendar=allow_legacy_calendar,
        fa_gate=fa_gate,
        hold_while_thesis_valid=hold_while_thesis_valid,
    )
    if rotation_events:
        artifact = replace(
            artifact,
            rotation_events=tuple(dict(row) for row in rotation_events),
            notes=(
                *artifact.notes,
                f"rotationEvents={len(rotation_events)} "
                "(rotación semanal #1 aplica a nuevas entradas; posición viva conserva "
                "la regla de salida de la estrategia que la abrió)",
            ),
        )
    total_sf = int(score_failure_counters.get("total", 0))
    truncated_sf = int(score_failure_counters.get("truncated", 0))
    if total_sf <= 0:
        return artifact
    return replace(
        artifact,
        notes=(
            *artifact.notes,
            f"scoreFailuresTotal={total_sf}",
            f"scoreFailuresTruncated={truncated_sf}",
        ),
    )


def _run_sim_walk_loop(
    inputs: SimRunInputs,
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    signal_provider: SimSignalProvider,
    account_id: str,
    tunables: Any | None,
    regime: str | None,
    plan_tick: Callable[..., Any] | None,
    build_snapshot: Callable[..., Any] | None,
    real_fills: Sequence[Mapping[str, Any]] | None,
    compute_contrast: bool,
    sector_by_symbol: Mapping[str, str] | None,
    should_abort: Callable[[], bool] | None,
    on_day_progress: Callable[[Mapping[str, Any]], None] | None,
    actor: str,
    portfolio_feedback_state: Any | None,
    before_day_signals: Callable[[str], None] | None,
    hash_extra: Mapping[str, Any] | None,
    honesty_notes: tuple[str, ...] | None,
    closed_loop_feedback: bool = False,
    score_failures: Sequence[Mapping[str, Any]] | list[Mapping[str, Any]] | None = None,
    calendar_manifest: Any | None = None,
    allow_legacy_calendar: bool = False,
    fa_gate: Callable[[str, str], Mapping[str, Any] | None] | None = None,
    hold_while_thesis_valid: bool = False,
) -> SimRunArtifact:

    from bolsa_analytics.cognitive.exit_policy import (  # noqa: PLC0415
        resolve_exit_policy,
    )
    from bolsa_analytics.cognitive.position_lifecycle import (  # noqa: PLC0415
        compute_trail_stop,
        is_trail_armed,
    )
    from bolsa_analytics.cognitive.position_state import (  # noqa: PLC0415
        apply_position_current_stop,
        apply_position_reduce,
        build_position_state_from_fill,
    )
    from bolsa_application.auto_v2_entry import (  # noqa: PLC0415
        V2Tunables,
        build_worker_snapshot,
        plan_v2_position_outcome,
        plan_v2_tick,
        position_manager_package,
        position_manager_stop_update,
    )
    from bolsa_application.dia_d_sim_signal_provider import (  # noqa: PLC0415
        evaluate_strategy_exit,
    )
    from bolsa_application.portfolio_auto_feedback import (  # noqa: PLC0415
        FeedbackAuditLog,
        apply_feedback_signal_sync,
        dia_d_verdict_to_signal,
    )
    from bolsa_application.portfolio_auto_policy import (  # noqa: PLC0415
        policy_from_dict,
        risk_budget_pct_for_snapshot,
    )
    from bolsa_application.portfolio_buy_period_budget import (  # noqa: PLC0415
        BuyFillNotional,
        build_buy_period_budget_snapshot,
        period_caps_active,
    )
    from bolsa_application.position_manager import PositionManagerSkip  # noqa: PLC0415

    plan_fn = plan_tick or plan_v2_tick
    snap_fn = build_snapshot or build_worker_snapshot
    effective_tunables = tunables if tunables is not None else V2Tunables(top_n=5, min_edge=0.1)
    regime_override = str(regime).strip() if regime is not None else None
    if regime_override == "":
        regime_override = None

    calendar_descriptor: Mapping[str, Any] | None = inputs.calendar_descriptor
    effective_hash_extra: dict[str, Any] = dict(hash_extra or {})
    if hold_while_thesis_valid:
        effective_hash_extra["holdWhileThesisValid"] = True
    if calendar_manifest is not None:
        from bolsa_market.market_calendar import calendar_input_descriptor  # noqa: PLC0415

        calendar_descriptor = calendar_input_descriptor([calendar_manifest])
        effective_hash_extra["calendar"] = calendar_descriptor
    normalized = replace(
        inputs,
        universe=normalize_universe(inputs.universe),
        code_version=inputs.code_version or resolve_code_version(),
        calendar_descriptor=calendar_descriptor,
    )
    policy = policy_from_dict(account_id, dict(normalized.policy))
    caps_on = period_caps_active(policy)
    feedback_audit = FeedbackAuditLog()
    feedback_action_rows: list[dict[str, Any]] = []
    #: Lotes BUY abiertos para feedback cerrado (FIFO, sid por lote).
    feedback_lots: dict[str, list[dict[str, Any]]] = {}
    #: Contadores walk-local por sid → veredicto (REFUTED / OOS_SUPPORTED).
    feedback_evidence_counts: dict[str, dict[str, int]] = {}

    full_calendar = _collect_trading_days(
        bars_by_symbol,
        t0=normalized.t0,
        t1=normalized.t1,
        universe=normalized.universe,
        calendar_manifest=calendar_manifest,
        allow_legacy_calendar=allow_legacy_calendar,
    )
    requested_days = len(full_calendar)
    truncated = requested_days > int(normalized.max_trading_days)
    calendar = (
        full_calendar[: int(normalized.max_trading_days)]
        if truncated
        else full_calendar
    )
    bars_index = _index_bars_by_day(bars_by_symbol)
    if calendar_manifest is not None:
        from bolsa_market.market_calendar import CalendarError  # noqa: PLC0415

        for required_day in calendar:
            for required_symbol in normalized.universe:
                bar = _bar_on_day(
                    None,
                    required_day,
                    index=bars_index.get(required_symbol),
                )
                if bar is None or bar_open(bar) is None or bar_close(bar) is None:
                    raise CalendarError(
                        "calendar_session_bar_missing:"
                        f"{required_day}:{required_symbol}"
                    )

    book = VirtualBook(cash=float(normalized.initial_capital))
    pending: list[PendingFill] = []
    positions_state: dict[str, Any] = {}
    #: Estrategia que abrió cada posición (regla de salida congelada hasta cerrarla).
    position_strategy: dict[str, dict[str, Any]] = {}
    buy_fill_ledger: list[Any] = []
    curve: list[dict[str, Any]] = []
    aborted = False

    for index, day in enumerate(calendar):
        if should_abort is not None and bool(should_abort()):
            aborted = True
            break
        next_day = calendar[index + 1] if index + 1 < len(calendar) else None
        clock = SimClock.from_day(day)
        as_of_iso = f"{day}T23:59:59Z"

        # (a) Fills programados para open(D).
        fills_today: list[dict[str, Any]] = []
        still_pending: list[PendingFill] = []
        for order in pending:
            if order.fill_day != day:
                still_pending.append(order)
                continue
            bar = _bar_on_day(
                None,
                day,
                index=bars_index.get(order.symbol),
            )
            open_px = bar_open(bar) if bar is not None else None
            if open_px is None:
                # Sin open medible: no fill (fail-closed); se descarta el pending.
                fills_today.append(
                    {
                        "symbol": order.symbol,
                        "side": order.side,
                        "status": "skipped_no_open",
                        "decisionDay": order.decision_day,
                    }
                )
                continue
            walk_costs = _walk_cost_model()
            fill_px = _walk_fill_price(order.side, open_px, costs=walk_costs)
            commission = float(
                commission_for(float(order.quantity) * float(fill_px), walk_costs)
            )
            cash_before = book.cash
            if order.side == "BUY":
                filled = book.apply_buy(
                    order.symbol,
                    order.quantity,
                    fill_px,
                    commission=commission,
                )
                if not filled:
                    fills_today.append(
                        {
                            "symbol": order.symbol,
                            "side": order.side,
                            "quantity": order.quantity,
                            "open": open_px,
                            "fillPrice": fill_px,
                            "commission": commission,
                            "decisionDay": order.decision_day,
                            "decisionPrice": order.decision_price,
                            "status": "skipped_insufficient_cash",
                        }
                    )
                    continue
                buy_fill_ledger.append(
                    BuyFillNotional(
                        side="buy",
                        quantity=float(order.quantity),
                        price=float(fill_px),
                        created_at=_utc_day_start(day),
                    )
                )
                born = build_position_state_from_fill(
                    dict(order.trade_plan) if order.trade_plan else None,
                    fill_price=fill_px,
                    fill_quantity=float(order.quantity),
                    filled_at=f"{day}T00:00:00Z",
                )
                if born is not None:
                    positions_state[order.symbol] = born
                position_strategy[order.symbol] = {
                    "strategyDefinitionId": order.strategy_definition_id,
                    "executable": (
                        dict(order.strategy_executable)
                        if isinstance(order.strategy_executable, Mapping)
                        else None
                    ),
                    "entryDay": day,
                }
                if closed_loop_feedback and portfolio_feedback_state is not None:
                    feedback_lots.setdefault(order.symbol, []).append(
                        {
                            "quantity": float(order.quantity),
                            "entryPrice": float(fill_px),
                            "strategyDefinitionId": order.strategy_definition_id,
                        }
                    )
            else:
                book_qty_before = float(book.positions.get(order.symbol, 0.0))
                book.apply_sell(
                    order.symbol,
                    order.quantity,
                    fill_px,
                    commission=commission,
                )
                book_qty_after = float(book.positions.get(order.symbol, 0.0))
                executed_qty = max(0.0, book_qty_before - book_qty_after)
                pos = positions_state.get(order.symbol)
                if pos is not None:
                    reasons_norm = {
                        str(code).strip().lower()
                        for code in order.exit_reason_codes
                    }
                    state_qty = min(
                        executed_qty if executed_qty > 0 else float(order.quantity),
                        float(getattr(pos, "remaining_quantity", 0.0) or 0.0),
                    )
                    reduced = apply_position_reduce(
                        pos,
                        state_qty,
                        exit_price=fill_px,
                        at=f"{day}T00:00:00Z",
                        reason=(
                            order.exit_reason_codes[0]
                            if order.exit_reason_codes
                            else "sim_walk_sell"
                        ),
                        mark_target1_achieved="target_1" in reasons_norm,
                        mark_target2_achieved="target_2" in reasons_norm,
                    )
                    remaining_after = (
                        float(getattr(reduced, "remaining_quantity", 0.0) or 0.0)
                        if reduced is not None
                        else 0.0
                    )
                    if (
                        reduced is None
                        or getattr(reduced, "status", None) == "CLOSED"
                        or remaining_after <= _QTY_DUST_TOLERANCE
                    ):
                        positions_state.pop(order.symbol, None)
                        # Polvo residual en el libro: se liquida al mismo fill y desaparece.
                        if 0.0 < book_qty_after <= _QTY_DUST_TOLERANCE:
                            book.apply_sell(
                                order.symbol,
                                book_qty_after,
                                fill_px,
                                commission=0.0,
                            )
                    else:
                        if (
                            abs(book_qty_after - remaining_after)
                            > _QTY_RECONCILE_TOLERANCE
                        ):
                            raise RuntimeError(
                                "sim_walk_book_position_mismatch:"
                                f"{order.symbol}:{book_qty_after}:{remaining_after}"
                            )
                        if book_qty_after != remaining_after:
                            book.positions[order.symbol] = remaining_after
                        positions_state[order.symbol] = reduced
                if (
                    order.symbol not in positions_state
                    or float(book.positions.get(order.symbol, 0.0)) <= 0
                ):
                    position_strategy.pop(order.symbol, None)
                if closed_loop_feedback and portfolio_feedback_state is not None:
                    _apply_closed_loop_on_sell(
                        symbol=order.symbol,
                        quantity=float(order.quantity),
                        exit_price=float(fill_px),
                        lots=feedback_lots,
                        policy=policy,
                        state=portfolio_feedback_state,
                        audit=feedback_audit,
                        action_rows=feedback_action_rows,
                        apply_sync=apply_feedback_signal_sync,
                        verdict_to_signal=dia_d_verdict_to_signal,
                        evidence_counts=feedback_evidence_counts,
                    )
            fills_today.append(
                {
                    "symbol": order.symbol,
                    "side": order.side,
                    "quantity": order.quantity,
                    "open": open_px,
                    "fillPrice": fill_px,
                    "commission": commission,
                    "decisionDay": order.decision_day,
                    "decisionPrice": order.decision_price,
                    "cashDelta": book.cash - cash_before,
                    "status": "filled",
                    "exitReasonCodes": list(order.exit_reason_codes),
                }
            )
        pending = still_pending

        # Marks a close(D) para el snapshot / curva / PositionManager.
        marks = _close_marks(
            bars_index,
            day,
            list({*normalized.universe, *book.positions.keys(), *positions_state.keys()}),
        )
        book.mark_to_market(marks)

        # Señales PIT + régimen (antes del tick de entrada).
        pit_bars: dict[str, list[Any]] = {
            symbol: bars_as_of(bars_by_symbol.get(symbol, ()), clock)
            for symbol in normalized.universe
        }
        if regime_override is not None:
            day_regime = regime_override
            day_regime_by_symbol: dict[str, str] | None = None
        else:
            day_regime, day_regime_by_symbol = _compute_pit_regimes(pit_bars)

        # PositionManager: AFTER marks, BEFORE entry tick.
        approved_sells: list[str] = []
        exit_reason_codes: list[str] = []
        pending_sell_symbols = {
            order.symbol for order in pending if order.side == "SELL"
        }
        exit_template = getattr(effective_tunables, "exit_template", None)
        exit_policy = resolve_exit_policy(exit_template)
        # Salida de la ESTRATEGIA que abrió cada posición (regla congelada hasta cerrarla;
        # una rotación semanal de binding no cambia la salida de una posición viva).
        strategy_exit_symbols: set[str] = set()
        for symbol in list(positions_state.keys()):
            ctx = position_strategy.get(symbol) or {}
            executable = ctx.get("executable")
            bars = pit_bars.get(symbol) or pit_bars.get(str(symbol).upper()) or ()
            if isinstance(executable, Mapping) and bars:
                if evaluate_strategy_exit(executable, bars, symbol):
                    strategy_exit_symbols.add(symbol)
        for symbol, pos in list(positions_state.items()):
            remaining = float(getattr(pos, "remaining_quantity", 0.0) or 0.0)
            if remaining <= 0 or getattr(pos, "status", None) == "CLOSED":
                positions_state.pop(symbol, None)
                position_strategy.pop(symbol, None)
                continue
            mark = marks.get(symbol)
            if mark is None:
                continue
            bar = bars_index.get(symbol, {}).get(day)
            trail_stop = (
                compute_trail_stop(pos, trail_width=exit_policy.trail_width)
                if is_trail_armed(pos)
                else None
            )
            outcome = plan_v2_position_outcome(
                pos,
                mark_price=float(mark),
                regime=day_regime,
                now=as_of_iso,
                at=as_of_iso,
                thesis_invalid=symbol in strategy_exit_symbols,
                exit_template=exit_template,
                trail_hint=trail_stop is not None,
                trail_stop=trail_stop,
                bar_low=_bar_extreme(bar, "low") if bar is not None else None,
                bar_high=_bar_extreme(bar, "high") if bar is not None else None,
            )
            if outcome is None or isinstance(outcome, PositionManagerSkip):
                continue
            # Persistir SIEMPRE el estado marcado (MFE/MAE, highWatermark, flags T1/T2)
            # antes de aplicar el stop propuesto; sin esto ExitPlan vuelve a disparar T1/T2.
            marked_pos = getattr(outcome, "position", None)
            if marked_pos is not None:
                positions_state[symbol] = marked_pos
            new_stop = position_manager_stop_update(outcome)
            if new_stop is not None:
                updated = apply_position_current_stop(
                    positions_state.get(symbol, pos),
                    new_stop,
                    at=as_of_iso,
                    origin="trail",
                )
                if updated is not None:
                    positions_state[symbol] = updated
            pkg = position_manager_package(outcome)
            if pkg is None or next_day is None:
                continue
            if symbol in pending_sell_symbols:
                continue
            qty = float(getattr(pkg, "quantity", 0.0) or 0.0)
            if qty <= 0:
                continue
            reasons = tuple(
                str(code) for code in (getattr(outcome, "exit_reasons", ()) or ())
            )
            reason_set = {code.strip().lower() for code in reasons if str(code).strip()}
            if (
                hold_while_thesis_valid
                and symbol not in strategy_exit_symbols
                and reason_set
                and reason_set <= {"target_1", "target_2"}
            ):
                # No persistir flags T1/T2: si se marcan, el trail armaría un scalp.
                positions_state[symbol] = pos
                continue
            pending.append(
                PendingFill(
                    symbol=symbol,
                    side="SELL",
                    quantity=qty,
                    fill_day=next_day,
                    decision_day=day,
                    decision_price=float(mark),
                    exit_reason_codes=reasons,
                )
            )
            pending_sell_symbols.add(symbol)
            approved_sells.append(symbol)
            exit_reason_codes.extend(reasons)

        if fa_gate is not None:
            for symbol, pos in list(positions_state.items()):
                remaining = float(getattr(pos, "remaining_quantity", 0.0) or 0.0)
                if remaining <= 0 or symbol in pending_sell_symbols:
                    continue
                fa_row = fa_gate(day, symbol) or {}
                if not fa_row:
                    continue
                if bool(fa_row.get("missing")):
                    veto_note = "fa_pit_missing"
                elif bool(fa_row.get("distress")):
                    veto_note = "fa_distress"
                else:
                    continue
                mark = marks.get(symbol)
                if mark is None or next_day is None:
                    continue
                pending.append(
                    PendingFill(
                        symbol=symbol,
                        side="SELL",
                        quantity=remaining,
                        fill_day=next_day,
                        decision_day=day,
                        decision_price=float(mark),
                        exit_reason_codes=(veto_note,),
                    )
                )
                pending_sell_symbols.add(symbol)
                approved_sells.append(symbol)
                exit_reason_codes.append(veto_note)

        # (b–d) Rebind stub (Mode B) + señales PIT + plan_v2_tick (entradas).
        if before_day_signals is not None:
            before_day_signals(day)
        signals = list(
            signal_provider.signals_for_day(
                day,
                bars_by_symbol=pit_bars,
                universe=normalized.universe,
                next_day=next_day,
            )
        )
        open_pos, entries, mark_dict = book.snapshot_dicts()
        risk_pct = risk_budget_pct_for_snapshot(6.0, policy)
        buy_period_budget = None
        if caps_on:
            buy_period_budget = build_buy_period_budget_snapshot(
                buy_fill_ledger,
                as_of=_utc_day_end(day),
                reserved_buy_notional=_reserved_buy_notional(pending),
            )
        snapshot = snap_fn(
            account_id=account_id,
            equity=book.equity(),
            cash=book.cash,
            open_positions=open_pos,
            entry_prices=entries,
            marks=mark_dict,
            stops=_stops_from_positions(positions_state),
            regime=day_regime,
            risk_budget_pct=risk_pct,
        )
        plan_kwargs: dict[str, Any] = {
            "snapshot": snapshot,
            "signals": signals,
            "regime": day_regime,
            "as_of": as_of_iso,
            "actor": actor,
            "portfolio_policy": policy,
            "portfolio_feedback": portfolio_feedback_state,
            "tunables": effective_tunables,
            "buy_period_budget": buy_period_budget,
        }
        if day_regime_by_symbol is not None:
            plan_kwargs["regime_by_symbol"] = day_regime_by_symbol
        plan = plan_fn(**plan_kwargs)

        approved_symbols: list[str] = []
        veto_codes: list[str] = []
        queued: list[dict[str, Any]] = []
        fa_vetoes_today: list[str] = []
        sid_by_symbol: dict[str, str | None] = {}
        for sig in signals:
            sym = str(getattr(sig, "instrument_id", "") or "").strip()
            if not sym:
                continue
            sid_by_symbol[sym] = (
                str(getattr(sig, "strategy_definition_id", None) or "").strip() or None
            )
        for decision in getattr(plan, "decisions", ()) or ():
            if not getattr(decision, "approved", False):
                for code in getattr(decision, "reason_codes", ()) or ():
                    veto_codes.append(str(code))
                continue
            symbol = str(getattr(decision, "instrument_id", "") or "")
            qty = _quantity_from_decision(decision)
            if not symbol or qty <= 0:
                continue
            if fa_gate is not None:
                fa_row = fa_gate(day, symbol) or {}
                if bool(fa_row.get("missing")):
                    veto_codes.append("fa_pit_missing")
                    fa_vetoes_today.append("fa_pit_missing")
                    continue
                if bool(fa_row.get("distress")):
                    veto_codes.append("fa_distress")
                    fa_vetoes_today.append("fa_distress")
                    continue
            approved_symbols.append(symbol)
            if next_day is None:
                queued.append(
                    {
                        "symbol": symbol,
                        "status": "skipped_no_next_day",
                        "quantity": qty,
                    }
                )
                continue
            decision_price = float(
                getattr(getattr(decision, "trade_plan", None), "entry", None)
                or marks.get(symbol)
                or 0.0
            )
            pending.append(
                PendingFill(
                    symbol=symbol,
                    side="BUY",
                    quantity=qty,
                    fill_day=next_day,
                    decision_day=day,
                    decision_price=decision_price,
                    trade_plan=_trade_plan_dict(decision),
                    strategy_definition_id=sid_by_symbol.get(symbol),
                    strategy_executable=_executable_for_symbol(signal_provider, symbol),
                )
            )
            queued.append(
                {
                    "symbol": symbol,
                    "side": "BUY",
                    "quantity": qty,
                    "fillDay": next_day,
                    "decisionDay": day,
                    "status": "queued_open_d1",
                }
            )

        row: dict[str, Any] = {
            "day": day,
            "cash": round(book.cash, 6),
            "equity": round(book.equity(), 6),
            "positions": {k: round(v, 6) for k, v in book.positions.items()},
            "marks": {k: round(v, 6) for k, v in book.marks.items()},
            "fills": fills_today,
            "approvedBuys": list(approved_symbols),
            "approvedSells": list(approved_sells),
            "exitReasonCodes": sorted(set(exit_reason_codes)),
            "queuedFills": queued,
            "vetoReasonCodes": sorted(set(veto_codes)),
            "faVetoes": sorted(set(fa_vetoes_today)),
            "decisions": len(getattr(plan, "decisions", ()) or ()),
            "regime": day_regime,
        }
        if caps_on and buy_period_budget is not None:
            row["daySpent"] = float(getattr(buy_period_budget, "day_spent", 0.0) or 0.0)
            row["weekSpent"] = float(getattr(buy_period_budget, "week_spent", 0.0) or 0.0)
        curve.append(row)
        if on_day_progress is not None:
            on_day_progress(
                {
                    "day": day,
                    "index": index,
                    "usedTradingDays": len(curve),
                    "requestedTradingDays": requested_days,
                    "aborted": False,
                }
            )

    digest = input_hash(normalized, extra=effective_hash_extra)
    if honesty_notes is not None:
        artifact_notes = honesty_notes
    else:
        artifact_notes = (
            "S1.1 Modo A: cupos + PositionManager SELL + régimen PIT + reject cash.",
            "DINERO VIRTUAL · workers AUTO OFF · no escribe política activa.",
            "Modo A = hindsight: estresa cupos/pesos/vetos; no mide calidad de selección.",
            "portfolioFeedback=null intencional (feedback cerrado = S5 / Modo B).",
            "Cupos: gasto al día de fill; reserved≈0 (pending BUY liquida al open D+1).",
            "Stop tocado en D ⇒ SELL en open(D+1) (gap), no al precio del stop.",
            "Sizing PIT a close(D) (execution_price=None); fill a open(D+1)+slippage bps.",
            EDGE_BASIS_NOTE,
        )
    if hold_while_thesis_valid:
        artifact_notes = (
            *artifact_notes,
            "Viaje DÍA-D: mientras la tesis siga válida no se recorta el libro con T1/T2.",
        )
    if calendar_descriptor is not None:
        artifact_notes = (
            *artifact_notes,
            "CalendarManifest: " + str(calendar_descriptor.get("digest") or ""),
        )
    if aborted:
        artifact_notes = (*artifact_notes, "Run abortado cooperativamente (should_abort).")
    if feedback_action_rows:
        artifact_notes = (
            *artifact_notes,
            f"closedLoopFeedbackActions={len(feedback_action_rows)}",
        )
    if score_failures:
        artifact_notes = (
            *artifact_notes,
            f"scoreFailures={len(score_failures)}",
        )
    feedback_snapshot: Mapping[str, Any] | None = None
    if portfolio_feedback_state is not None and hasattr(
        portfolio_feedback_state, "to_snapshot"
    ):
        feedback_snapshot = dict(portfolio_feedback_state.to_snapshot())
    artifact = SimRunArtifact(
        schema_version=SCHEMA_VERSION,
        inputs=normalized,
        input_hash=digest,
        honesty_label=honesty_label_for(normalized.mode),
        daily_curve=tuple(curve),
        truncated=truncated,
        requested_trading_days=requested_days,
        used_trading_days=len(curve),
        portfolio_feedback=feedback_snapshot,
        signal_eval_stats=_signal_eval_stats_from_provider(signal_provider),
        feedback_actions=tuple(feedback_action_rows) if feedback_action_rows else None,
        score_failures=(
            tuple(dict(row) for row in score_failures) if score_failures else None
        ),
        aborted=aborted,
        notes=artifact_notes,
    )
    # S2 post-pass: métricas derivadas (input_hash intacto). Import diferido evita ciclo.
    from bolsa_application.dia_d_sim_walk_metrics import attach_s2  # noqa: PLC0415

    return attach_s2(
        artifact,
        bars_by_symbol=bars_by_symbol,
        real_fills=real_fills,
        compute_contrast=compute_contrast,
        sector_by_symbol=sector_by_symbol,
    )


def _apply_closed_loop_on_sell(
    *,
    symbol: str,
    quantity: float,
    exit_price: float,
    lots: dict[str, list[dict[str, Any]]],
    policy: Any,
    state: Any,
    audit: Any,
    action_rows: list[dict[str, Any]],
    apply_sync: Callable[..., Any],
    verdict_to_signal: Callable[..., Any],
    evidence_counts: dict[str, dict[str, int]],
) -> None:
    """Cierra lotes FIFO y aplica reweight in-memory (REFUTED / OOS_SUPPORTED).

    ``evidence_counts`` es walk-local: ``sid → {veredicto → n}``. Solo acumula
    evidencia del mismo signo (REFUTED vs OOS_SUPPORTED no se mezclan). Sin
    ``strategy_definition_id`` no se cuenta evidencia ni se emite señal; se
    registra ``skipped`` / ``no_strategy_id`` y se sigue consumiendo el lote.
    El umbral ``_MIN_EVIDENCE=3`` en portfolio_auto_feedback noopea hasta 3 del
    mismo veredicto. Tras un ``reweight_down`` / ``reweight_up`` aplicado se
    resetea ``by_verdict[veredicto] = 0`` (no el signo opuesto): el siguiente
    reweight exige otra racha completa de 3.
    """
    remaining = float(quantity)
    open_lots = lots.get(symbol) or []
    while remaining > 1e-12 and open_lots:
        lot = open_lots[0]
        take = min(remaining, float(lot["quantity"]))
        entry_px = float(lot["entryPrice"])
        pnl_pct = ((exit_price / entry_px) - 1.0) * 100.0 if entry_px > 0 else 0.0
        verdict: Literal["REFUTED", "OOS_SUPPORTED"] | None
        if pnl_pct < 0:
            verdict = "REFUTED"
        elif pnl_pct > 0:
            verdict = "OOS_SUPPORTED"
        else:
            verdict = None
        sid = lot.get("strategyDefinitionId")
        sid_key = str(sid).strip() if sid is not None else ""
        if verdict is not None and sid_key:
            by_verdict = evidence_counts.setdefault(sid_key, {})
            by_verdict[verdict] = int(by_verdict.get(verdict, 0)) + 1
            accumulated = by_verdict[verdict]
            signal = verdict_to_signal(
                verdict=verdict,
                instrument_id=symbol,
                evidence_count=accumulated,
                detail=f"sim_walk_round_trip pnlPct={pnl_pct:.4f}",
                strategy_definition_id=sid_key,
            )
            if signal is not None:
                actions = apply_sync(
                    policy=policy,
                    signal=signal,
                    state=state,
                    audit=audit,
                )
                reweighted = False
                for action in actions:
                    if hasattr(action, "to_dict"):
                        row = dict(action.to_dict())
                    else:
                        row = {"kind": str(getattr(action, "kind", ""))}
                    action_rows.append(row)
                    if row.get("kind") in ("reweight_down", "reweight_up"):
                        reweighted = True
                if reweighted:
                    by_verdict[verdict] = 0
        elif verdict is not None and not sid_key:
            action_rows.append(
                {
                    "kind": "skipped",
                    "applied": False,
                    "reason": "no_strategy_id",
                    "instrumentId": symbol,
                    "weightMultiplier": None,
                    "auditId": None,
                }
            )
        lot["quantity"] = float(lot["quantity"]) - take
        remaining -= take
        if float(lot["quantity"]) <= 1e-12:
            open_lots.pop(0)
    if not open_lots:
        lots.pop(symbol, None)


# Re-export S2/S2.1 API (definición en ``dia_d_sim_walk_metrics``; import al final evita ciclo).
from bolsa_application.dia_d_sim_walk_metrics import (  # noqa: E402
    SimRunMetrics,
    attach_s2,
    contrast_with_real_book,
    decision_contrast_with_real_book,
    equity_points_from_daily_curve,
    metrics_from_daily_curve,
)

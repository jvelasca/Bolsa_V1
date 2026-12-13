"""Simulador DÍA-D (Sim Walk) — S1: bucle Modo A + libro virtual + fill D+1.

S0 ancla el reloj ``as_of=D``, el hash de entradas y la etiqueta de honestidad.
S1 añade ``run_mode_a``: decisión en ``close(D)`` con datos ``<= D``, fills en
``open(D+1)`` + slippage fijo, libro in-memory y ``daily_curve`` poblada.

Ver ADR-056. Distinto del walker observacional ADR-055 (``dia_d_walk``).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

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
]

SCHEMA_VERSION = "dia-d-sim-walk-v1"

DEFAULT_WINDOW_MONTHS = 12
DEFAULT_MAX_TRADING_DAYS = 260
DEFAULT_INITIAL_CAPITAL = 100_000.0
DEFAULT_SLIPPAGE_BPS = 5.0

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

    def honesty_label(self) -> HonestyLabel:
        return honesty_label_for(self.mode)


@dataclass(frozen=True, slots=True)
class SimRunArtifact:
    """Artefacto de run (curva diaria poblada desde S1)."""

    schema_version: str
    inputs: SimRunInputs
    input_hash: str
    honesty_label: HonestyLabel
    daily_curve: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)
    notes: tuple[str, ...] = (
        "S1 Modo A: bucle headless + libro virtual + fill open(D+1).",
        "DINERO VIRTUAL · workers AUTO OFF · no escribe política activa.",
        "Modo A = hindsight: estresa cupos/pesos/vetos; no mide calidad de selección.",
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

    def apply_buy(self, symbol: str, quantity: float, price: float) -> None:
        qty = float(quantity)
        px = float(price)
        if qty <= 0 or px <= 0:
            return
        cost = qty * px
        if cost > self.cash + 1e-9:
            # Fail-closed: no fill parcial silencioso; el bucle ya dimensionó vía motor.
            affordable = self.cash / px if px > 0 else 0.0
            if affordable <= 0:
                return
            qty = affordable
            cost = qty * px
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

    def apply_sell(self, symbol: str, quantity: float, price: float) -> None:
        qty = min(float(quantity), float(self.positions.get(symbol, 0.0)))
        px = float(price)
        if qty <= 0 or px <= 0:
            return
        self.cash += qty * px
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


def input_hash(inputs: SimRunInputs) -> str:
    """Hash estable de entradas (mismas entradas ⇒ mismo digest)."""
    payload = {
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
    }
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
        notes=(
            "Contrato vacío: sin bucle diario; daily_curve vacío.",
            "DINERO VIRTUAL · workers AUTO OFF · no escribe política activa.",
        ),
    )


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


def trading_calendar(
    bars_by_symbol: Mapping[str, Sequence[Any]],
    *,
    t0: str,
    t1: str,
    universe: Sequence[str],
    max_trading_days: int,
) -> tuple[str, ...]:
    """Unión ordenada de días bursátiles en ``[t0, t1]`` acotada a ``max_trading_days``."""
    days: set[str] = set()
    for symbol in universe:
        for bar in bars_by_symbol.get(symbol, ()) or ():
            day = bar_day(bar)
            if day and t0 <= day <= t1:
                days.add(day)
    ordered = tuple(sorted(days))
    if len(ordered) > int(max_trading_days):
        return ordered[: int(max_trading_days)]
    return ordered


def _slippage_price(side: Literal["BUY", "SELL"], open_px: float, slippage_bps: float) -> float:
    frac = float(slippage_bps) / 10_000.0
    if side == "BUY":
        return open_px * (1.0 + frac)
    return open_px * (1.0 - frac)


def _bar_on_day(bars: Sequence[Any], day: str) -> Any | None:
    for bar in bars:
        if bar_day(bar) == day:
            return bar
    return None


def _close_marks(
    bars_by_symbol: Mapping[str, Sequence[Any]],
    day: str,
    symbols: Sequence[str],
) -> dict[str, float]:
    marks: dict[str, float] = {}
    for symbol in symbols:
        bar = _bar_on_day(bars_by_symbol.get(symbol, ()), day)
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


def run_mode_a(
    inputs: SimRunInputs,
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    signal_provider: SimSignalProvider,
    account_id: str = "sim-walk",
    tunables: Any | None = None,
    regime: str = "BULL_TREND",
    plan_tick: Callable[..., Any] | None = None,
    build_snapshot: Callable[..., Any] | None = None,
) -> SimRunArtifact:
    """Bucle headless Modo A: decide en close(D), fill en open(D+1), libro virtual.

    Aislamiento: no escribe stores operativos ni política activa. El motor se
    invoca vía ``plan_v2_tick`` / ``build_worker_snapshot`` (inyectables para tests).
    """
    validate_sim_run_inputs(inputs)
    if inputs.mode != "A":
        raise ValueError("run_mode_a: only mode A is supported in S1 (use Mode B in S5)")

    from bolsa_application.auto_v2_entry import (  # noqa: PLC0415
        V2Tunables,
        build_worker_snapshot,
        plan_v2_tick,
    )
    from bolsa_application.portfolio_auto_policy import (  # noqa: PLC0415
        policy_from_dict,
        risk_budget_pct_for_snapshot,
    )

    plan_fn = plan_tick or plan_v2_tick
    snap_fn = build_snapshot or build_worker_snapshot
    effective_tunables = tunables if tunables is not None else V2Tunables(top_n=5, min_edge=0.1)

    normalized = replace(
        inputs,
        universe=normalize_universe(inputs.universe),
        code_version=inputs.code_version or resolve_code_version(),
    )
    policy = policy_from_dict(account_id, dict(normalized.policy))
    calendar = trading_calendar(
        bars_by_symbol,
        t0=normalized.t0,
        t1=normalized.t1,
        universe=normalized.universe,
        max_trading_days=normalized.max_trading_days,
    )

    book = VirtualBook(cash=float(normalized.initial_capital))
    pending: list[PendingFill] = []
    curve: list[dict[str, Any]] = []

    for index, day in enumerate(calendar):
        next_day = calendar[index + 1] if index + 1 < len(calendar) else None
        clock = SimClock.from_day(day)

        # (a) Fills programados para open(D).
        fills_today: list[dict[str, Any]] = []
        still_pending: list[PendingFill] = []
        for order in pending:
            if order.fill_day != day:
                still_pending.append(order)
                continue
            bar = _bar_on_day(bars_by_symbol.get(order.symbol, ()), day)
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
            fill_px = _slippage_price(order.side, open_px, normalized.slippage_bps)
            cash_before = book.cash
            if order.side == "BUY":
                book.apply_buy(order.symbol, order.quantity, fill_px)
            else:
                book.apply_sell(order.symbol, order.quantity, fill_px)
            fills_today.append(
                {
                    "symbol": order.symbol,
                    "side": order.side,
                    "quantity": order.quantity,
                    "open": open_px,
                    "fillPrice": fill_px,
                    "decisionDay": order.decision_day,
                    "decisionPrice": order.decision_price,
                    "cashDelta": book.cash - cash_before,
                    "status": "filled",
                }
            )
        pending = still_pending

        # Marks a close(D) para el snapshot / curva.
        marks = _close_marks(
            bars_by_symbol,
            day,
            list({*normalized.universe, *book.positions.keys()}),
        )
        book.mark_to_market(marks)

        # (b–d) Señales PIT + plan_v2_tick.
        pit_bars: dict[str, list[Any]] = {
            symbol: bars_as_of(bars_by_symbol.get(symbol, ()), clock)
            for symbol in normalized.universe
        }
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
        snapshot = snap_fn(
            account_id=account_id,
            equity=book.equity(),
            cash=book.cash,
            open_positions=open_pos,
            entry_prices=entries,
            marks=mark_dict,
            regime=regime,
            risk_budget_pct=risk_pct,
        )
        plan = plan_fn(
            snapshot=snapshot,
            signals=signals,
            regime=regime,
            as_of=f"{day}T23:59:59Z",
            actor="sim-walk-mode-a",
            portfolio_policy=policy,
            portfolio_feedback=None,
            tunables=effective_tunables,
        )

        approved_symbols: list[str] = []
        veto_codes: list[str] = []
        queued: list[dict[str, Any]] = []
        for decision in getattr(plan, "decisions", ()) or ():
            if not getattr(decision, "approved", False):
                for code in getattr(decision, "reason_codes", ()) or ():
                    veto_codes.append(str(code))
                continue
            symbol = str(getattr(decision, "instrument_id", "") or "")
            qty = _quantity_from_decision(decision)
            if not symbol or qty <= 0:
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

        curve.append(
            {
                "day": day,
                "cash": round(book.cash, 6),
                "equity": round(book.equity(), 6),
                "positions": {k: round(v, 6) for k, v in book.positions.items()},
                "marks": {k: round(v, 6) for k, v in book.marks.items()},
                "fills": fills_today,
                "approvedBuys": list(approved_symbols),
                "queuedFills": queued,
                "vetoReasonCodes": sorted(set(veto_codes)),
                "decisions": len(getattr(plan, "decisions", ()) or ()),
            }
        )

    digest = input_hash(normalized)
    return SimRunArtifact(
        schema_version=SCHEMA_VERSION,
        inputs=normalized,
        input_hash=digest,
        honesty_label="hindsight",
        daily_curve=tuple(curve),
    )

"""DÍA-D walker calendario T0→D0,D1,… — contraste planificado vs realidad (mercado + libro).

Qué es
------
Un **paso de calendario** (no un replay del motor): ancla ``T0`` y avanza día a día.
En cada ``Di`` confronta:

* **Planificado** — lo que el artefacto DÍA-D AUTO declaró ese día (si existe).
* **Mercado** — OHLCV / buy&hold del universo (columna A de realidad C).
* **Libro AUTO** — fills/P&L durables de la cuenta vs contrafactual buy&hold desde T0
  (columna B; puede llegar ``NOT_MEASURED`` si no hay fills).

PURO y determinista: no hace I/O, no lee el reloj. Un hueco viaja ``None`` con motivo;
nunca se rellena con ``0``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Any

from bolsa_application.closed_bars import bar_day
from bolsa_application.dia_d_equity_evidence import buy_and_hold_pct

__all__ = [
    "SCHEMA_VERSION",
    "DEFAULT_LIMITS",
    "calendar_days",
    "walk_index",
    "neighbor_days",
    "planned_from_dia_d_artifact",
    "market_column",
    "book_column",
    "build_walk_step",
]

SCHEMA_VERSION = "dia-d-walk-v1"

DEFAULT_LIMITS: tuple[str, ...] = (
    "Walker calendario read-only: no escribe en la BD ni sustituye la ventana PAPER.",
    "DINERO VIRTUAL · advisory · workers AUTO OFF por defecto.",
    "Un hueco se declara NOT_MEASURED / available=false; nunca se rellena con 0.",
    "Contraste C: mercado (OHLCV/B&H) + libro AUTO histórico vs contrafactual desde T0.",
)

_DAY_LEN = 10


def _day(value: Any) -> str:
    text = str(value or "").strip()
    return text[:_DAY_LEN] if text else ""


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _bar_close(bar: Any) -> Any:
    if isinstance(bar, Mapping):
        return bar.get("close")
    return getattr(bar, "close", None)


def _bar_field(bar: Any, name: str) -> Any:
    if isinstance(bar, Mapping):
        return bar.get(name)
    return getattr(bar, name, None)


def calendar_days(t0: str, to_day: str, *, trading_days: Sequence[str] | None = None) -> list[str]:
    """Días del paseo T0…to inclusive.

    Si ``trading_days`` se aporta (p. ej. días con barra D1), se filtra a esa intersección
    ordenada. Si no, se emite el rango de calendario civil (incluye no-trading).
    """
    start = _day(t0)
    end = _day(to_day)
    if not start or not end or start > end:
        return []
    if trading_days is not None:
        return sorted({_day(d) for d in trading_days if start <= _day(d) <= end})
    out: list[str] = []
    cursor = date.fromisoformat(start)
    last = date.fromisoformat(end)
    while cursor <= last:
        out.append(cursor.isoformat())
        cursor += timedelta(days=1)
    return out


def walk_index(days: Sequence[str], cursor: str) -> int | None:
    """Índice 0-based de ``cursor`` en ``days``; ``None`` si no está."""
    day = _day(cursor)
    if not day:
        return None
    try:
        return list(days).index(day)
    except ValueError:
        return None


def neighbor_days(days: Sequence[str], cursor: str) -> tuple[str | None, str | None]:
    """``(prev, next)`` alrededor de ``cursor``; extremos → ``None``."""
    idx = walk_index(days, cursor)
    if idx is None:
        return None, None
    ordered = list(days)
    prev = ordered[idx - 1] if idx > 0 else None
    nxt = ordered[idx + 1] if idx + 1 < len(ordered) else None
    return prev, nxt


def planned_from_dia_d_artifact(artifact: Mapping[str, Any] | None) -> dict[str, Any]:
    """Columna planificada a partir del artefacto ``dia-d-auto`` del día (si existe)."""
    if not artifact:
        return {
            "available": False,
            "source": None,
            "verdict": None,
            "match": None,
            "divergent": None,
            "notMeasured": None,
            "steps": [],
            "reason": "artifact_not_found",
        }
    raw_summary = artifact.get("summary")
    summary: Mapping[str, Any] = (
        raw_summary if isinstance(raw_summary, Mapping) else {}
    )
    steps_raw = artifact.get("comparison") or artifact.get("steps") or []
    steps: list[dict[str, Any]] = []
    if isinstance(steps_raw, Sequence):
        for row in steps_raw:
            if not isinstance(row, Mapping):
                continue
            steps.append(
                {
                    "step": str(row.get("step") or ""),
                    "verdict": str(row.get("verdict") or "NOT_MEASURED"),
                    "measurement": str(row.get("measurement") or "UNKNOWN"),
                    "declared": row.get("declared"),
                    "executed": row.get("executed"),
                }
            )
    return {
        "available": True,
        "source": "dia-d-auto",
        "verdict": summary.get("verdict"),
        "match": summary.get("match"),
        "divergent": summary.get("divergent"),
        "notMeasured": summary.get("notMeasured"),
        "steps": steps,
        "reason": None,
    }


def _close_table(bars: Sequence[Any]) -> dict[str, float]:
    table: dict[str, float] = {}
    for bar in bars or ():
        day = bar_day(bar)
        close = _finite(_bar_close(bar))
        if day and close is not None and close > 0:
            table[day] = close
    return table


def _ohlcv_row(bar: Any, *, prev_close: float | None) -> dict[str, Any]:
    close = _finite(_bar_close(bar))
    day_ret: float | None = None
    if close is not None and prev_close is not None and prev_close > 0:
        day_ret = (close / prev_close - 1.0) * 100.0
    return {
        "day": bar_day(bar) or None,
        "open": _finite(_bar_field(bar, "open")),
        "high": _finite(_bar_field(bar, "high")),
        "low": _finite(_bar_field(bar, "low")),
        "close": close,
        "volume": _finite(_bar_field(bar, "volume")),
        "dayReturnPct": day_ret,
    }


def market_column(
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    watch: Sequence[str],
    t0: str,
    cursor: str,
    prev_day: str | None,
) -> dict[str, Any]:
    """Columna mercado: OHLCV del día + B&H acumulado T0→cursor."""
    start = _day(t0)
    end = _day(cursor)
    if not start or not end:
        return {
            "available": False,
            "dayReturnPct": None,
            "cumulativeBuyHoldPct": None,
            "symbols": [],
            "symbolsMeasured": 0,
            "reason": "ventana_invalida",
        }

    symbols_out: list[dict[str, Any]] = []
    day_returns: list[float] = []
    for symbol in watch or ():
        bars = list(bars_by_symbol.get(str(symbol), ()) or ())
        table = _close_table(bars)
        bar_today = None
        for bar in bars:
            if bar_day(bar) == end:
                bar_today = bar
                break
        prev_close = table.get(_day(prev_day)) if prev_day else table.get(start)
        if bar_today is None:
            symbols_out.append(
                {
                    "symbol": str(symbol),
                    "available": False,
                    "day": end,
                    "open": None,
                    "high": None,
                    "low": None,
                    "close": None,
                    "volume": None,
                    "dayReturnPct": None,
                    "reason": "sin_barra_en_cursor",
                }
            )
            continue
        row = _ohlcv_row(bar_today, prev_close=prev_close)
        row["symbol"] = str(symbol)
        row["available"] = row["close"] is not None
        row["reason"] = None if row["available"] else "close_no_legible"
        symbols_out.append(row)
        if row["dayReturnPct"] is not None:
            day_returns.append(row["dayReturnPct"])

    bh = buy_and_hold_pct(
        bars_by_symbol=bars_by_symbol,
        watch=watch,
        start_day=start,
        end_day=end,
    )
    day_ret = (sum(day_returns) / len(day_returns)) if day_returns else None
    measured = sum(1 for row in symbols_out if row.get("available"))
    available = measured > 0 or bh.get("pct") is not None
    reason = None
    if not available:
        reason = bh.get("reason") or "sin_barras"
    return {
        "available": available,
        "dayReturnPct": day_ret,
        "cumulativeBuyHoldPct": bh.get("pct"),
        "symbols": symbols_out,
        "symbolsMeasured": measured,
        "reason": reason,
    }


def _fill_amount(side: str, quantity: float, price: float) -> float | None:
    """Signo de caja: compra sale (negativo), venta entra (positivo)."""
    q = _finite(quantity)
    p = _finite(price)
    if q is None or p is None:
        return None
    normalized = str(side or "").strip().lower()
    if normalized in {"buy", "b", "long"}:
        return -(q * p)
    if normalized in {"sell", "s", "short"}:
        return q * p
    return None


def book_column(
    *,
    fills: Sequence[Mapping[str, Any]],
    t0: str,
    cursor: str,
    bars_by_symbol: Mapping[str, Sequence[Any]] | None = None,
    watch: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Columna libro AUTO: histórico de fills del día + acumulado T0→cursor + contrafactual B&H."""
    start = _day(t0)
    end = _day(cursor)
    day_fills: list[dict[str, Any]] = []
    day_pnl = 0.0
    day_measured = 0
    cum_pnl = 0.0
    cum_measured = 0

    for raw in fills or ():
        if not isinstance(raw, Mapping):
            continue
        fill_day = _day(raw.get("day") or raw.get("timestamp") or raw.get("createdAt"))
        if not fill_day or fill_day < start or fill_day > end:
            continue
        amount = _fill_amount(
            str(raw.get("side") or ""),
            float(raw.get("quantity") or 0),
            float(raw.get("price") or 0),
        )
        row = {
            "day": fill_day,
            "instrumentId": str(raw.get("instrumentId") or raw.get("instrument_id") or ""),
            "side": str(raw.get("side") or "").lower(),
            "quantity": _finite(raw.get("quantity")),
            "price": _finite(raw.get("price")),
            "amount": amount,
            "cycleId": raw.get("cycleId") or raw.get("cycle_id"),
        }
        if amount is not None:
            cum_pnl += amount
            cum_measured += 1
            if fill_day == end:
                day_pnl += amount
                day_measured += 1
                day_fills.append(row)
        elif fill_day == end:
            day_fills.append(row)

    historical_available = cum_measured > 0 or day_measured > 0
    historical = {
        "available": historical_available,
        "fillsCount": day_measured if day_measured or historical_available else None,
        "dayPnl": day_pnl if day_measured else None,
        "cumulativePnl": cum_pnl if cum_measured else None,
        "fills": day_fills,
        "reason": None if historical_available else "sin_fills_en_ventana",
    }

    counterfactual: dict[str, Any]
    if bars_by_symbol is not None and watch:
        bh = buy_and_hold_pct(
            bars_by_symbol=bars_by_symbol,
            watch=watch,
            start_day=start,
            end_day=end,
        )
        counterfactual = {
            "available": bh.get("pct") is not None,
            "kind": "buy_hold_from_t0",
            "dayReturnPct": None,
            "cumulativeReturnPct": bh.get("pct"),
            "symbolsMeasured": bh.get("symbolsMeasured"),
            "reason": bh.get("reason"),
        }
        # Retorno diario del contrafactual = Δ B&H entre prev y cursor si hay prev implícito
        # (se deja None aquí; el caller puede rellenar con market.dayReturnPct del mismo watch).
    else:
        counterfactual = {
            "available": False,
            "kind": "buy_hold_from_t0",
            "dayReturnPct": None,
            "cumulativeReturnPct": None,
            "symbolsMeasured": 0,
            "reason": "sin_barras_o_watch",
        }

    return {
        "historical": historical,
        "counterfactual": counterfactual,
    }


def build_walk_step(
    *,
    t0: str,
    cursor: str,
    to_day: str | None = None,
    trading_days: Sequence[str] | None = None,
    watch: Sequence[str],
    bars_by_symbol: Mapping[str, Sequence[Any]],
    planned_artifact: Mapping[str, Any] | None = None,
    fills: Sequence[Mapping[str, Any]] | None = None,
    notes: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Payload canónico de un paso Di del walker (realidad C: mercado + libro)."""
    end = _day(to_day) or _day(cursor)
    days = calendar_days(t0, end, trading_days=trading_days)
    idx = walk_index(days, cursor)
    prev_day, next_day = neighbor_days(days, cursor)
    planned = planned_from_dia_d_artifact(planned_artifact)
    market = market_column(
        bars_by_symbol=bars_by_symbol,
        watch=watch,
        t0=t0,
        cursor=cursor,
        prev_day=prev_day,
    )
    book = book_column(
        fills=fills or (),
        t0=t0,
        cursor=cursor,
        bars_by_symbol=bars_by_symbol,
        watch=watch,
    )
    # Alinea el retorno diario del contrafactual con el del mercado (mismo watch B&H).
    if book["counterfactual"].get("available") and market.get("dayReturnPct") is not None:
        book["counterfactual"]["dayReturnPct"] = market["dayReturnPct"]

    out_notes = list(notes or ())
    if idx is None:
        out_notes.append("cursor_fuera_de_calendario")

    return {
        "schemaVersion": SCHEMA_VERSION,
        "readOnly": True,
        "available": idx is not None,
        "t0": _day(t0),
        "cursor": _day(cursor),
        "toDay": end,
        "index": idx,
        "label": f"D{idx}" if idx is not None else None,
        "prevDay": prev_day,
        "nextDay": next_day,
        "days": days,
        "watch": [str(s) for s in watch],
        "planned": planned,
        "market": market,
        "book": book,
        "limits": list(DEFAULT_LIMITS),
        "notes": out_notes,
    }

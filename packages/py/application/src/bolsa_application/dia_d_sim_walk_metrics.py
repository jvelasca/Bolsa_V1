"""Sim Walk S2/S2.1 — métricas, benchmarks, reparto y contraste con el libro real.

Puro y determinista: deriva ``SimRunMetrics`` de la ``daily_curve`` MTM del libro
virtual y, si se aportan fills reales, contraste equity (S2) + decision-diff (S2.1)
vía columnas ADR-055 sin mutar el walker.

Contrato de honestidad: retornos ``net_reference_costs`` (REFERENCE_COSTS:
commission + slippage + spread, alineado con score LAB); curva
``mark_to_market_virtual_book``; huecos → ``None`` / ``available=false``,
nunca ceros inventados. Ver ADR-056.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from statistics import mean, pstdev
from typing import TYPE_CHECKING, Any, Literal

from bolsa_application.dia_d_equity_evidence import (
    buy_and_hold_pct,
    max_drawdown_pct,
    net_return_pct,
)
from bolsa_application.dia_d_walk import book_column, market_column

if TYPE_CHECKING:
    from bolsa_application.dia_d_sim_walk import SimRunArtifact

__all__ = [
    "RETURN_BASIS",
    "CURVE_BASIS",
    "DEFAULT_HONESTY_NOTES",
    "SimRunMetrics",
    "equity_points_from_daily_curve",
    "metrics_from_daily_curve",
    "contrast_with_real_book",
    "decision_contrast_with_real_book",
    "attach_s2",
    "SHARPE_RF",
]

RETURN_BASIS: Literal["net_reference_costs"] = "net_reference_costs"
CURVE_BASIS: Literal["mark_to_market_virtual_book"] = "mark_to_market_virtual_book"
SHARPE_RF: float = 0.0

DEFAULT_HONESTY_NOTES: tuple[str, ...] = (
    "returnBasis=net_reference_costs: walk fills = REFERENCE_COSTS "
    "(commission+slippage+spread), misma fricción que score LAB.",
    "curveBasis=mark_to_market_virtual_book: equity MTM del libro virtual.",
    "SimSignalProvider PIT: executables congelados Mode A + barras ≤ D "
    "(o fixture inyectado).",
    "Sharpe anualizado √252 sobre retornos diarios; rf=0 (contrato SHARPE_RF); "
    "None si n<2 o vol=0; muestra acotada por max_trading_days (default 260).",
    "Cupos S3–S6 (contrato residual): gasto atribuido al día de fill "
    "(no al de decisión); reserved_buy_notional≈0 porque pending BUY se "
    "liquida al open D+1 antes del tick.",
    "Stop tocado en D ⇒ SELL fill en open(D+1) (gap), no al precio del stop.",
)

_S2_ARTIFACT_NOTES: tuple[str, ...] = (
    "S2.1/pre-S3: métricas de reparto/vetos + decisionContrast + signal_eval_stats; schema v6.",
    "S2: métricas derivadas (returnBasis net_reference_costs; curveBasis MTM).",
    "Walk fricción = REFERENCE_COSTS (alineado con LAB score).",
    "Proveedor PIT: FrozenExecutableSimSignalProvider (executables congelados) "
    "o fixture inyectado.",
    "Modo A = hindsight: estresa cupos/pesos/vetos; no mide calidad de selección.",
    "decisionContrast alinea por día de fill (real = fills durables, no journal approved*).",
)

_PERIODS_PER_YEAR = 252.0
_DAY_LEN = 10
_UNKNOWN_SECTOR = "UNKNOWN"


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


def _rounded(value: float | None, digits: int = 6) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


@dataclass(frozen=True, slots=True)
class SimRunMetrics:
    """Métricas de un run Sim Walk (S2 + bloque S2.1). Fail-closed: huecos → ``None``."""

    net_return_pct: float | None
    max_drawdown_pct: float | None
    sharpe_ratio: float | None
    trading_days: int
    buy_hold_return_pct: float | None
    excess_vs_buy_hold_pct: float | None
    return_basis: Literal["net_reference_costs"] = RETURN_BASIS
    curve_basis: Literal["mark_to_market_virtual_book"] = CURVE_BASIS
    cost_model: Mapping[str, Any] = field(
        default_factory=lambda: {
            "slippageBps": 5.0,
            "commissionBps": 10.0,
            "spreadBps": 2.0,
            "tradingCost": True,
            "commissions": True,
            "model": "REFERENCE_COSTS",
            "sharpeRf": SHARPE_RF,
        }
    )
    honesty_notes: tuple[str, ...] = DEFAULT_HONESTY_NOTES
    # S2.1 allocation / activity (nested in to_dict)
    turnover: float | None = None
    hit_rate: float | None = None
    avg_exposure: float | None = None
    avg_cash_weight: float | None = None
    concentration: Mapping[str, Any] | None = None
    veto_histogram: Mapping[str, int] | None = None
    quota_utilization: Mapping[str, Any] | None = None
    closed_round_trips: tuple[Mapping[str, Any], ...] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialización camelCase para el artefacto."""
        payload: dict[str, Any] = {
            "netReturnPct": _rounded(self.net_return_pct),
            "maxDrawdownPct": _rounded(self.max_drawdown_pct),
            "sharpeRatio": _rounded(self.sharpe_ratio),
            "tradingDays": int(self.trading_days),
            "buyHoldReturnPct": _rounded(self.buy_hold_return_pct),
            "excessVsBuyHoldPct": _rounded(self.excess_vs_buy_hold_pct),
            "returnBasis": self.return_basis,
            "curveBasis": self.curve_basis,
            "costModel": dict(self.cost_model),
            "honestyNotes": list(self.honesty_notes),
            "turnover": _rounded(self.turnover),
            "hitRate": _rounded(self.hit_rate),
            "avgExposure": _rounded(self.avg_exposure),
            "avgCashWeight": _rounded(self.avg_cash_weight),
            "concentration": dict(self.concentration) if self.concentration else None,
            "vetoHistogram": (
                dict(self.veto_histogram) if self.veto_histogram is not None else None
            ),
            "quotaUtilization": (
                dict(self.quota_utilization) if self.quota_utilization else None
            ),
            "closedRoundTrips": (
                [dict(item) for item in self.closed_round_trips]
                if self.closed_round_trips is not None
                else None
            ),
        }
        return payload


def equity_points_from_daily_curve(
    curve: Sequence[Mapping[str, Any]] | None,
) -> list[tuple[str, float]]:
    """Extrae ``(day, equity)`` ordenados; omite filas sin día o equity finito."""
    points: list[tuple[str, float]] = []
    for row in curve or ():
        if not isinstance(row, Mapping):
            continue
        day = _day(row.get("day"))
        equity = _finite(row.get("equity"))
        if not day or equity is None:
            continue
        points.append((day, equity))
    points.sort(key=lambda item: item[0])
    return points


def _daily_returns(points: Sequence[tuple[str, float]]) -> list[float]:
    returns: list[float] = []
    for (_day_a, before), (_day_b, after) in zip(points, points[1:], strict=False):
        if before <= 0:
            continue
        returns.append(after / before - 1.0)
    return returns


def _sharpe_ann_sqrt_252(points: Sequence[tuple[str, float]]) -> float | None:
    """Sharpe anualizado √252 (rf=0) sobre retornos diarios; ``None`` si n<2 o vol=0."""
    returns = _daily_returns(points)
    if len(returns) < 2:
        return None
    vol = pstdev(returns)
    if vol <= 0:
        return None
    return (mean(returns) / vol) * math.sqrt(_PERIODS_PER_YEAR)


def _measured_series(
    points: Sequence[tuple[str, float]],
    *,
    initial_capital: float,
) -> list[tuple[str, float]]:
    """Serie para retorno/DD/Sharpe: semilla ``initial_capital`` + curva MTM."""
    if not points:
        return []
    capital = _finite(initial_capital)
    if capital is None or capital <= 0:
        return list(points)
    if abs(points[0][1] - capital) <= 1e-6:
        return list(points)
    return [(points[0][0], float(capital)), *points]


def _hhi_and_max(weights: Sequence[float]) -> tuple[float | None, float | None]:
    positive = [w for w in weights if w > 0]
    if not positive:
        return None, None
    total = sum(positive)
    if total <= 0:
        return None, None
    shares = [w / total for w in positive]
    hhi = sum(s * s for s in shares)
    return hhi, max(shares)


def _concentration_block(
    curve: Sequence[Mapping[str, Any]] | None,
    *,
    sector_by_symbol: Mapping[str, str] | None,
) -> dict[str, Any]:
    """HHI / maxWeight por valor y sector (media diaria sobre filas con equity > 0)."""
    asset_hhis: list[float] = []
    asset_maxes: list[float] = []
    sector_hhis: list[float] = []
    sector_maxes: list[float] = []
    unknown_sector_days = 0
    measured_days = 0

    for row in curve or ():
        if not isinstance(row, Mapping):
            continue
        equity = _finite(row.get("equity"))
        if equity is None or equity <= 0:
            continue
        positions = row.get("positions")
        marks = row.get("marks")
        if not isinstance(positions, Mapping):
            continue
        mark_map = marks if isinstance(marks, Mapping) else {}
        weights: list[float] = []
        sector_notionals: dict[str, float] = defaultdict(float)
        saw_unknown = False
        for symbol, qty_raw in positions.items():
            qty = _finite(qty_raw)
            if qty is None or qty <= 0:
                continue
            mark = _finite(mark_map.get(symbol))
            if mark is None or mark <= 0:
                continue
            notional = qty * mark
            weights.append(notional / equity)
            sector = None
            if sector_by_symbol is not None:
                sector = str(sector_by_symbol.get(str(symbol)) or "").strip() or None
            if not sector:
                sector = _UNKNOWN_SECTOR
                saw_unknown = True
            sector_notionals[sector] += notional
        if not weights:
            continue
        measured_days += 1
        if saw_unknown:
            unknown_sector_days += 1
        a_hhi, a_max = _hhi_and_max(weights)
        if a_hhi is not None and a_max is not None:
            asset_hhis.append(a_hhi)
            asset_maxes.append(a_max)
        s_weights = [v / equity for v in sector_notionals.values() if v > 0]
        s_hhi, s_max = _hhi_and_max(s_weights)
        if s_hhi is not None and s_max is not None:
            sector_hhis.append(s_hhi)
            sector_maxes.append(s_max)

    if measured_days == 0:
        return {
            "available": False,
            "assetHhi": None,
            "assetMaxWeight": None,
            "sectorHhi": None,
            "sectorMaxWeight": None,
            "unknownSectorDays": 0,
            "measuredDays": 0,
        }

    return {
        "available": True,
        "assetHhi": _rounded(mean(asset_hhis) if asset_hhis else None),
        "assetMaxWeight": _rounded(mean(asset_maxes) if asset_maxes else None),
        "sectorHhi": _rounded(mean(sector_hhis) if sector_hhis else None),
        "sectorMaxWeight": _rounded(mean(sector_maxes) if sector_maxes else None),
        "unknownSectorDays": int(unknown_sector_days),
        "measuredDays": int(measured_days),
        "sectorMapProvided": sector_by_symbol is not None,
    }


def _veto_histogram(curve: Sequence[Mapping[str, Any]] | None) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for row in curve or ():
        if not isinstance(row, Mapping):
            continue
        codes = row.get("vetoReasonCodes")
        if not isinstance(codes, Sequence) or isinstance(codes, (str, bytes)):
            continue
        for code in codes:
            text = str(code or "").strip()
            if text:
                counts[text] += 1
    return dict(sorted(counts.items()))


def _quota_utilization(
    curve: Sequence[Mapping[str, Any]] | None,
    *,
    policy: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Utilización media de cupos día/semana si la policy los declara."""
    day_max = _finite((policy or {}).get("buyNotionalDayMax"))
    week_max = _finite((policy or {}).get("buyNotionalWeekMax"))
    if day_max is None and week_max is None:
        return {"available": False, "reason": "period_caps_off"}

    day_utils: list[float] = []
    week_utils: list[float] = []
    for row in curve or ():
        if not isinstance(row, Mapping):
            continue
        day_spent = _finite(row.get("daySpent"))
        week_spent = _finite(row.get("weekSpent"))
        if day_max is not None and day_max > 0 and day_spent is not None:
            day_utils.append(min(1.0, day_spent / day_max))
        if week_max is not None and week_max > 0 and week_spent is not None:
            week_utils.append(min(1.0, week_spent / week_max))

    if not day_utils and not week_utils:
        return {"available": False, "reason": "no_spent_rows"}

    return {
        "available": True,
        "dayMax": _rounded(day_max),
        "weekMax": _rounded(week_max),
        "avgDayUtilization": _rounded(mean(day_utils) if day_utils else None),
        "avgWeekUtilization": _rounded(mean(week_utils) if week_utils else None),
        "peakDayUtilization": _rounded(max(day_utils) if day_utils else None),
        "peakWeekUtilization": _rounded(max(week_utils) if week_utils else None),
        "attribution": "fill_day",
    }


def _closed_round_trips(
    curve: Sequence[Mapping[str, Any]] | None,
) -> tuple[Mapping[str, Any], ...]:
    """Round-trips FIFO desde fills virtuales ``status=filled``."""
    open_lots: dict[str, list[dict[str, Any]]] = defaultdict(list)
    closed: list[dict[str, Any]] = []

    for row in curve or ():
        if not isinstance(row, Mapping):
            continue
        day = _day(row.get("day"))
        fills = row.get("fills")
        if not day or not isinstance(fills, Sequence):
            continue
        for fill in fills:
            if not isinstance(fill, Mapping):
                continue
            if str(fill.get("status") or "") != "filled":
                continue
            symbol = str(fill.get("symbol") or "").strip()
            side = str(fill.get("side") or "").strip().upper()
            qty = _finite(fill.get("quantity"))
            price = _finite(fill.get("fillPrice") or fill.get("price"))
            if not symbol or qty is None or qty <= 0 or price is None or price <= 0:
                continue
            if side == "BUY":
                open_lots[symbol].append(
                    {
                        "entryDay": day,
                        "quantity": qty,
                        "entryPrice": price,
                    }
                )
                continue
            if side != "SELL":
                continue
            remaining = qty
            exit_reasons = [
                str(c)
                for c in (fill.get("exitReasonCodes") or ())
                if str(c or "").strip()
            ]
            while remaining > 1e-12 and open_lots[symbol]:
                lot = open_lots[symbol][0]
                take = min(remaining, float(lot["quantity"]))
                entry_px = float(lot["entryPrice"])
                pnl_pct = ((price / entry_px) - 1.0) * 100.0 if entry_px > 0 else None
                closed.append(
                    {
                        "symbol": symbol,
                        "entryDay": lot["entryDay"],
                        "exitDay": day,
                        "quantity": round(take, 6),
                        "entryPrice": _rounded(entry_px),
                        "exitPrice": _rounded(price),
                        "pnlPct": _rounded(pnl_pct),
                        "exitReasons": exit_reasons,
                    }
                )
                lot["quantity"] = float(lot["quantity"]) - take
                remaining -= take
                if float(lot["quantity"]) <= 1e-12:
                    open_lots[symbol].pop(0)

    return tuple(closed)


def _turnover_and_exposure(
    curve: Sequence[Mapping[str, Any]] | None,
) -> tuple[float | None, float | None, float | None]:
    """(turnover, avgExposure, avgCashWeight)."""
    notionals: list[float] = []
    exposures: list[float] = []
    cash_weights: list[float] = []
    equities: list[float] = []

    for row in curve or ():
        if not isinstance(row, Mapping):
            continue
        equity = _finite(row.get("equity"))
        cash = _finite(row.get("cash"))
        if equity is not None and equity > 0:
            equities.append(equity)
            if cash is not None:
                cash_weights.append(max(0.0, min(1.0, cash / equity)))
                exposures.append(max(0.0, min(1.0, (equity - cash) / equity)))
        fills = row.get("fills")
        if not isinstance(fills, Sequence):
            continue
        day_notional = 0.0
        for fill in fills:
            if not isinstance(fill, Mapping):
                continue
            if str(fill.get("status") or "") != "filled":
                continue
            qty = _finite(fill.get("quantity"))
            price = _finite(fill.get("fillPrice") or fill.get("price"))
            if qty is None or price is None or qty <= 0 or price <= 0:
                continue
            day_notional += abs(qty * price)
        if day_notional > 0:
            notionals.append(day_notional)

    if not equities:
        return None, None, None
    avg_equity = mean(equities)
    turnover = None
    if avg_equity > 0 and notionals:
        turnover = sum(notionals) / avg_equity
    avg_exp = mean(exposures) if exposures else None
    avg_cash = mean(cash_weights) if cash_weights else None
    return turnover, avg_exp, avg_cash


def _hit_rate(trips: Sequence[Mapping[str, Any]] | None) -> float | None:
    if not trips:
        return None
    wins = 0
    measured = 0
    for trip in trips:
        pnl = _finite(trip.get("pnlPct"))
        if pnl is None:
            continue
        measured += 1
        if pnl > 0:
            wins += 1
    if measured == 0:
        return None
    return wins / measured


def metrics_from_daily_curve(
    curve: Sequence[Mapping[str, Any]] | None,
    *,
    initial_capital: float,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    universe: Sequence[str],
    t0: str,
    t1: str,
    slippage_bps: float,
    sector_by_symbol: Mapping[str, str] | None = None,
    policy: Mapping[str, Any] | None = None,
    max_trading_days: int | None = None,
) -> SimRunMetrics:
    """Deriva métricas S2 + bloque S2.1 de la curva diaria + benchmark B&H."""
    points = equity_points_from_daily_curve(curve)
    trading_days = len(points)
    measured = _measured_series(points, initial_capital=initial_capital)

    net = net_return_pct(measured) if measured else None
    drawdown = max_drawdown_pct(measured) if measured else None
    sharpe = _sharpe_ann_sqrt_252(measured) if measured else None

    start = _day(points[0][0]) if points else _day(t0)
    end = _day(points[-1][0]) if points else _day(t1)
    bh = buy_and_hold_pct(
        bars_by_symbol=bars_by_symbol,
        watch=universe,
        start_day=start,
        end_day=end,
    )
    buy_hold = _finite(bh.get("pct"))
    excess: float | None = None
    if net is not None and buy_hold is not None:
        excess = net - buy_hold

    notes = list(DEFAULT_HONESTY_NOTES)
    if trading_days < 20 and trading_days > 0:
        notes.append(
            f"Muestra corta ({trading_days} días bursátiles): Sharpe anualizado puede ser ruidoso."
        )
    if max_trading_days is not None:
        notes.append(f"maxTradingDays={int(max_trading_days)} (techo de muestra del run).")
    if bh.get("pct") is None and bh.get("reason"):
        notes.append(f"buyHold no medido: {bh.get('reason')}.")

    trips = _closed_round_trips(curve)
    turnover, avg_exp, avg_cash = _turnover_and_exposure(curve)
    concentration = _concentration_block(curve, sector_by_symbol=sector_by_symbol)
    vetoes = _veto_histogram(curve)
    quota = _quota_utilization(curve, policy=policy)

    return SimRunMetrics(
        net_return_pct=net,
        max_drawdown_pct=drawdown,
        sharpe_ratio=sharpe,
        trading_days=trading_days,
        buy_hold_return_pct=buy_hold,
        excess_vs_buy_hold_pct=excess,
        return_basis=RETURN_BASIS,
        curve_basis=CURVE_BASIS,
        cost_model={
            "slippageBps": float(slippage_bps),
            "commissionBps": 10.0,
            "spreadBps": 2.0,
            "tradingCost": True,
            "commissions": True,
            "model": "REFERENCE_COSTS",
            "sharpeRf": SHARPE_RF,
        },
        honesty_notes=tuple(notes),
        turnover=turnover,
        hit_rate=_hit_rate(trips),
        avg_exposure=avg_exp,
        avg_cash_weight=avg_cash,
        concentration=concentration,
        veto_histogram=vetoes,
        quota_utilization=quota,
        closed_round_trips=trips,
    )


def _fills_usable(fills: Sequence[Mapping[str, Any]] | None) -> bool:
    """True si hay al menos un fill con día y campos de lado/qty/precio legibles."""
    if not fills:
        return False
    for raw in fills:
        if not isinstance(raw, Mapping):
            continue
        day = _day(raw.get("day") or raw.get("timestamp") or raw.get("createdAt"))
        if not day:
            continue
        side = str(raw.get("side") or "").strip()
        qty = _finite(raw.get("quantity"))
        price = _finite(raw.get("price"))
        if side and qty is not None and price is not None:
            return True
    return False


def contrast_with_real_book(
    *,
    sim_curve: Sequence[Mapping[str, Any]] | None,
    t0: str,
    fills: Sequence[Mapping[str, Any]] | None,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    watch: Sequence[str],
) -> tuple[Mapping[str, Any], ...] | None:
    """Contraste día a día: sim MTM vs mercado vs libro AUTO real (ADR-055)."""
    if not _fills_usable(fills):
        return None

    start = _day(t0)
    if not start:
        return None

    rows: list[dict[str, Any]] = []
    prev_equity: float | None = None
    prev_day: str | None = None
    for row in sim_curve or ():
        if not isinstance(row, Mapping):
            continue
        day = _day(row.get("day"))
        if not day:
            continue
        sim_equity = _finite(row.get("equity"))
        sim_day_ret: float | None = None
        if (
            sim_equity is not None
            and prev_equity is not None
            and prev_equity > 0
        ):
            sim_day_ret = (sim_equity / prev_equity - 1.0) * 100.0

        market = market_column(
            bars_by_symbol=bars_by_symbol,
            watch=watch,
            t0=start,
            cursor=day,
            prev_day=prev_day,
        )
        book = book_column(
            fills=fills or (),
            t0=start,
            cursor=day,
            bars_by_symbol=bars_by_symbol,
            watch=watch,
        )
        counterfactual = book.get("counterfactual")
        if (
            isinstance(counterfactual, Mapping)
            and counterfactual.get("available")
            and market.get("dayReturnPct") is not None
        ):
            book = {
                **book,
                "counterfactual": {
                    **dict(counterfactual),
                    "dayReturnPct": market["dayReturnPct"],
                },
            }

        rows.append(
            {
                "day": day,
                "simEquity": sim_equity,
                "simDayReturnPct": _rounded(sim_day_ret),
                "market": market,
                "book": {
                    "historical": book.get("historical"),
                    "counterfactual": book.get("counterfactual"),
                },
            }
        )
        if sim_equity is not None:
            prev_equity = sim_equity
        prev_day = day

    return tuple(rows) if rows else None


def _real_fills_by_day(
    fills: Sequence[Mapping[str, Any]] | None,
) -> dict[str, dict[str, set[str]]]:
    """Agrupa fills reales por día → {buys, sells} (símbolos)."""
    by_day: dict[str, dict[str, set[str]]] = defaultdict(
        lambda: {"buys": set(), "sells": set()}
    )
    for raw in fills or ():
        if not isinstance(raw, Mapping):
            continue
        day = _day(
            raw.get("day")
            or raw.get("timestamp")
            or raw.get("createdAt")
            or raw.get("fillDay")
        )
        if not day:
            continue
        symbol = str(
            raw.get("instrumentId") or raw.get("instrument_id") or raw.get("symbol") or ""
        ).strip()
        if not symbol:
            continue
        side = str(raw.get("side") or "").strip().lower()
        if side in {"buy", "b"}:
            by_day[day]["buys"].add(symbol)
        elif side in {"sell", "s"}:
            by_day[day]["sells"].add(symbol)
    return by_day


def _sim_fills_by_day(
    curve: Sequence[Mapping[str, Any]] | None,
) -> dict[str, dict[str, set[str]]]:
    """Fills sim ``status=filled`` por día de fill (alineación con libro real)."""
    by_day: dict[str, dict[str, set[str]]] = defaultdict(
        lambda: {"buys": set(), "sells": set()}
    )
    for row in curve or ():
        if not isinstance(row, Mapping):
            continue
        fills = row.get("fills")
        if not isinstance(fills, Sequence):
            continue
        for fill in fills:
            if not isinstance(fill, Mapping):
                continue
            if str(fill.get("status") or "") != "filled":
                continue
            day = _day(row.get("day") or fill.get("fillDay"))
            symbol = str(fill.get("symbol") or "").strip()
            side = str(fill.get("side") or "").strip().upper()
            if not day or not symbol:
                continue
            if side == "BUY":
                by_day[day]["buys"].add(symbol)
            elif side == "SELL":
                by_day[day]["sells"].add(symbol)
    return by_day


def decision_contrast_with_real_book(
    *,
    sim_curve: Sequence[Mapping[str, Any]] | None,
    fills: Sequence[Mapping[str, Any]] | None,
) -> Mapping[str, Any] | None:
    """Diff de operaciones sim vs fills reales, alineado por día de fill.

    El libro real aporta fills (ejecución), no el journal ``approved*`` de decisión.
    Devuelve ``None`` si no hay fills usables.
    """
    if not _fills_usable(fills):
        return None

    sim_by_day = _sim_fills_by_day(sim_curve)
    real_by_day = _real_fills_by_day(fills)
    days = sorted(set(sim_by_day) | set(real_by_day))
    daily: list[dict[str, Any]] = []
    only_sim_total = 0
    only_real_total = 0
    both_total = 0

    for day in days:
        sim = sim_by_day.get(day, {"buys": set(), "sells": set()})
        real = real_by_day.get(day, {"buys": set(), "sells": set()})
        sim_buys = sorted(sim["buys"])
        sim_sells = sorted(sim["sells"])
        real_buys = sorted(real["buys"])
        real_sells = sorted(real["sells"])
        sim_all = set(sim_buys) | {f"S:{s}" for s in sim_sells}
        real_all = set(real_buys) | {f"S:{s}" for s in real_sells}
        # Diff por lado (buys y sells por separado).
        only_sim_buys = sorted(set(sim_buys) - set(real_buys))
        only_real_buys = sorted(set(real_buys) - set(sim_buys))
        both_buys = sorted(set(sim_buys) & set(real_buys))
        only_sim_sells = sorted(set(sim_sells) - set(real_sells))
        only_real_sells = sorted(set(real_sells) - set(sim_sells))
        both_sells = sorted(set(sim_sells) & set(real_sells))
        only_sim = len(only_sim_buys) + len(only_sim_sells)
        only_real = len(only_real_buys) + len(only_real_sells)
        both = len(both_buys) + len(both_sells)
        only_sim_total += only_sim
        only_real_total += only_real
        both_total += both
        daily.append(
            {
                "day": day,
                "simBuys": sim_buys,
                "simSells": sim_sells,
                "realBuys": real_buys,
                "realSells": real_sells,
                "onlyInSimBuys": only_sim_buys,
                "onlyInRealBuys": only_real_buys,
                "inBothBuys": both_buys,
                "onlyInSimSells": only_sim_sells,
                "onlyInRealSells": only_real_sells,
                "inBothSells": both_sells,
                "onlyInSim": only_sim,
                "onlyInReal": only_real,
                "inBoth": both,
            }
        )
        _ = sim_all, real_all  # reserved for future set-level summaries

    return {
        "alignment": "fill_day",
        "honestyNote": (
            "Real = fills durables (día de ejecución); sim = fills virtuales "
            "status=filled. No es decide-vs-decide (no hay journal approved* durable)."
        ),
        "summary": {
            "daysCompared": len(daily),
            "onlyInSim": only_sim_total,
            "onlyInReal": only_real_total,
            "inBoth": both_total,
        },
        "days": daily,
    }


def _merge_notes(existing: Sequence[str] | None, extra: Sequence[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    out: list[str] = []
    for note in (*(existing or ()), *extra):
        text = str(note or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        out.append(text)
    return tuple(out)


def attach_s2(
    artifact: SimRunArtifact,
    *,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    real_fills: Sequence[Mapping[str, Any]] | None = None,
    compute_contrast: bool = False,
    sector_by_symbol: Mapping[str, str] | None = None,
) -> SimRunArtifact:
    """Devuelve un artefacto nuevo con métricas S2/S2.1 (+ contrastes si se piden).

    No muta ``input_hash`` (métricas derivadas). Schema vía ``SCHEMA_VERSION`` del bucle.
    """
    from bolsa_application.dia_d_sim_walk import SCHEMA_VERSION  # noqa: PLC0415

    inputs = artifact.inputs
    metrics = metrics_from_daily_curve(
        artifact.daily_curve,
        initial_capital=float(inputs.initial_capital),
        bars_by_symbol=bars_by_symbol,
        universe=inputs.universe,
        t0=inputs.t0,
        t1=inputs.t1,
        slippage_bps=float(inputs.slippage_bps),
        sector_by_symbol=sector_by_symbol,
        policy=dict(inputs.policy) if inputs.policy else None,
        max_trading_days=int(inputs.max_trading_days),
    )

    contrast: tuple[Mapping[str, Any], ...] | None = None
    decision_contrast: Mapping[str, Any] | None = None
    if compute_contrast:
        contrast = contrast_with_real_book(
            sim_curve=artifact.daily_curve,
            t0=inputs.t0,
            fills=real_fills,
            bars_by_symbol=bars_by_symbol,
            watch=inputs.universe,
        )
        decision_contrast = decision_contrast_with_real_book(
            sim_curve=artifact.daily_curve,
            fills=real_fills,
        )

    notes = _merge_notes(artifact.notes, _S2_ARTIFACT_NOTES)
    if artifact.truncated:
        notes = _merge_notes(
            notes,
            (
                "Métricas sobre ventana usada (truncated=true); "
                f"requested={artifact.requested_trading_days} used={artifact.used_trading_days}.",
            ),
        )
    if compute_contrast and contrast is None:
        notes = _merge_notes(
            notes,
            ("Contraste C omitido: fills reales vacíos o no usables.",),
        )
    if compute_contrast and decision_contrast is None:
        notes = _merge_notes(
            notes,
            ("decisionContrast omitido: fills reales vacíos o no usables.",),
        )

    return replace(
        artifact,
        schema_version=SCHEMA_VERSION,
        metrics=metrics.to_dict(),
        contrast=contrast,
        decision_contrast=decision_contrast,
        notes=notes,
    )

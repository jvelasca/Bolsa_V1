"""Sim Walk S2 — métricas, benchmarks y contraste opcional con el libro real.

Puro y determinista: deriva ``SimRunMetrics`` de la ``daily_curve`` MTM del libro
virtual y, si se aportan fills reales, un contraste día a día vía columnas
ADR-055 (``market_column`` / ``book_column``) sin mutar el walker.

Contrato de honestidad: retornos ``gross_slippage_bps_only`` (sin TradingCost /
comisiones); curva ``mark_to_market_virtual_book``; huecos → ``None`` /
``available=false``, nunca ceros inventados. Ver ADR-056.
"""

from __future__ import annotations

import math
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
    "attach_s2",
]

RETURN_BASIS: Literal["gross_slippage_bps_only"] = "gross_slippage_bps_only"
CURVE_BASIS: Literal["mark_to_market_virtual_book"] = "mark_to_market_virtual_book"

DEFAULT_HONESTY_NOTES: tuple[str, ...] = (
    "returnBasis=gross_slippage_bps_only: sin TradingCost ni comisiones.",
    "curveBasis=mark_to_market_virtual_book: equity MTM del libro virtual.",
    "Sin SimSignalProvider PIT de producción (fixture/inyectado).",
    "Sharpe anualizado √252 sobre retornos diarios; None si n<2 o vol=0.",
)

_S2_ARTIFACT_NOTES: tuple[str, ...] = (
    "S2: métricas derivadas (returnBasis gross_slippage_bps_only; curveBasis MTM).",
    "Sin TradingCost / comisiones más allá de slippage bps.",
    "Sin SimSignalProvider PIT de producción — señales fixture/inyectadas.",
    "Modo A = hindsight: estresa cupos/pesos/vetos; no mide calidad de selección.",
)

_PERIODS_PER_YEAR = 252.0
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


def _rounded(value: float | None, digits: int = 6) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


@dataclass(frozen=True, slots=True)
class SimRunMetrics:
    """Métricas de un run Sim Walk (S2). Fail-closed: huecos → ``None``."""

    net_return_pct: float | None
    max_drawdown_pct: float | None
    sharpe_ratio: float | None
    trading_days: int
    buy_hold_return_pct: float | None
    excess_vs_buy_hold_pct: float | None
    return_basis: Literal["gross_slippage_bps_only"] = RETURN_BASIS
    curve_basis: Literal["mark_to_market_virtual_book"] = CURVE_BASIS
    cost_model: Mapping[str, Any] = field(
        default_factory=lambda: {
            "slippageBps": 0.0,
            "tradingCost": False,
            "commissions": False,
        }
    )
    honesty_notes: tuple[str, ...] = DEFAULT_HONESTY_NOTES

    def to_dict(self) -> dict[str, Any]:
        """Serialización camelCase para el artefacto."""
        return {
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
        }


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
    """Sharpe anualizado √252 sobre retornos diarios; ``None`` si n<2 o vol=0."""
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
    """Serie para retorno/DD/Sharpe: semilla ``initial_capital`` + curva MTM.

    La semilla usa el día del primer punto (sin inventar un día bursátil extra) para
    que un run de un solo día mida el salto desde el capital fijo. Si el primer
    equity ya coincide con el capital, no se duplica el punto.
    """
    if not points:
        return []
    capital = _finite(initial_capital)
    if capital is None or capital <= 0:
        return list(points)
    if abs(points[0][1] - capital) <= 1e-6:
        return list(points)
    return [(points[0][0], float(capital)), *points]


def metrics_from_daily_curve(
    curve: Sequence[Mapping[str, Any]] | None,
    *,
    initial_capital: float,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    universe: Sequence[str],
    t0: str,
    t1: str,
    slippage_bps: float,
) -> SimRunMetrics:
    """Deriva métricas S2 de la curva diaria + benchmark B&H equal-weight."""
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
    if bh.get("pct") is None and bh.get("reason"):
        notes.append(f"buyHold no medido: {bh.get('reason')}.")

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
            "tradingCost": False,
            "commissions": False,
        },
        honesty_notes=tuple(notes),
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
    """Contraste día a día: sim MTM vs mercado vs libro AUTO real (ADR-055).

    Devuelve ``None`` si ``fills`` está vacío o no es usable. Los huecos viajan
    ``available=false`` / ``None`` — nunca se rellenan con 0.
    """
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
        # Alinea retorno diario del contrafactual con el del mercado (mismo watch).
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
) -> SimRunArtifact:
    """Devuelve un artefacto nuevo con métricas S2 (+ contraste si se pide).

    No muta ``input_hash`` (métricas derivadas). Bump de schema a v3 vía
    ``SCHEMA_VERSION`` del módulo de bucle.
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
    )

    contrast: tuple[Mapping[str, Any], ...] | None = None
    if compute_contrast:
        contrast = contrast_with_real_book(
            sim_curve=artifact.daily_curve,
            t0=inputs.t0,
            fills=real_fills,
            bars_by_symbol=bars_by_symbol,
            watch=inputs.universe,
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

    return replace(
        artifact,
        schema_version=SCHEMA_VERSION,
        metrics=metrics.to_dict(),
        contrast=contrast,
        notes=notes,
    )

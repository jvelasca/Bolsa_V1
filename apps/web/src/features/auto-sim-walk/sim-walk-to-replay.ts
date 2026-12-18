/**
 * Adaptador Sim Walk (por valor) → contrato de película de Backtesting.
 *
 * Traduce la curva diaria del run (fills, equity MTM) a un `BacktestRunDetailDto` para
 * reutilizar tal cual `BacktestReplayChart`, `BacktestMovieHud`, `BacktestEquityChart` y
 * `DiaDTradesPanel`. No inventa nada: un día sin equity no genera punto de curva y un fill
 * sin precio o cantidad no genera operación.
 */

import type {
  BacktestEquityPointDto,
  BacktestRunDetailDto,
  BacktestStrategyType,
  BacktestTradeDto,
  OhlcvBarDto,
  TransactionDto,
} from "@bolsa/shared";

import {
  metricNumber,
  type SimWalkDailyRow,
  type SimWalkResultView,
} from "@/features/auto-sim-walk/sim-walk-model";

export const SIM_WALK_REPLAY_STRATEGY_TYPE = "sim_walk" as BacktestStrategyType;

function dayKey(value: string): string {
  return value.slice(0, 10);
}

/** Timestamp de la vela de cada día (las marcas del gráfico casan por timestamp exacto). */
export function barTimestampByDay(bars: OhlcvBarDto[]): Map<string, string> {
  const map = new Map<string, string>();
  for (const bar of bars) map.set(dayKey(bar.timestamp), bar.timestamp);
  return map;
}

function timestampForDay(day: string, byDay: Map<string, string>): string {
  return byDay.get(dayKey(day)) ?? `${dayKey(day)}T00:00:00.000Z`;
}

function normalizeSide(side: string | null): "buy" | "sell" | null {
  const value = String(side ?? "")
    .trim()
    .toLowerCase();
  if (value === "buy" || value === "b" || value === "long") return "buy";
  if (value === "sell" || value === "s" || value === "exit") return "sell";
  return null;
}

function fillSummary(
  side: "buy" | "sell",
  row: SimWalkDailyRow,
  exitReasons: string[],
): string {
  if (side === "sell") {
    const reasons = exitReasons.length > 0 ? exitReasons : row.exitReasonCodes;
    return reasons.length > 0
      ? `Venta AUTO · ${reasons.join(", ")}`
      : "Venta AUTO aprobada por la política";
  }
  return row.regime
    ? `Compra AUTO aprobada · régimen ${row.regime}`
    : "Compra AUTO aprobada por la política";
}

/**
 * Operaciones del valor: un trade por (día, lado) con precio medio ponderado, para que el
 * emparejado compra→venta del HUD no se rompa con fills parciales del mismo día.
 */
export function simWalkTradesFromCurve(
  curve: SimWalkDailyRow[],
  symbol: string,
  byDay: Map<string, string> = new Map(),
): BacktestTradeDto[] {
  const target = symbol.trim().toUpperCase();
  const trades: BacktestTradeDto[] = [];
  for (const row of curve) {
    const grouped = new Map<
      "buy" | "sell",
      { qty: number; notional: number; reasons: string[] }
    >();
    for (const fill of row.fills) {
      const fillSymbol = fill.symbol?.trim().toUpperCase() ?? target;
      if (fillSymbol !== target) continue;
      const side = normalizeSide(fill.side);
      if (!side || fill.fillPrice == null || fill.quantity == null) continue;
      const qty = Math.abs(fill.quantity);
      if (qty <= 0) continue;
      const bucket = grouped.get(side) ?? { qty: 0, notional: 0, reasons: [] };
      bucket.qty += qty;
      bucket.notional += qty * fill.fillPrice;
      bucket.reasons.push(...fill.exitReasonCodes);
      grouped.set(side, bucket);
    }
    const timestamp = timestampForDay(row.day, byDay);
    for (const side of ["sell", "buy"] as const) {
      const bucket = grouped.get(side);
      if (!bucket) continue;
      trades.push({
        id: `${row.day}-${side}`,
        type: side,
        timestamp,
        price: bucket.notional / bucket.qty,
        quantity: bucket.qty,
        equityAfter: row.equity ?? 0,
        reason: {
          summary: fillSummary(side, row, [...new Set(bucket.reasons)]),
          side,
        },
      });
    }
  }
  return trades;
}

export function simWalkEquityFromCurve(
  curve: SimWalkDailyRow[],
  byDay: Map<string, string> = new Map(),
): BacktestEquityPointDto[] {
  return curve
    .filter((row) => row.equity != null)
    .map((row) => ({
      timestamp: timestampForDay(row.day, byDay),
      equity: row.equity as number,
    }));
}

function maxDrawdownPct(points: BacktestEquityPointDto[]): number {
  let peak = -Infinity;
  let worst = 0;
  for (const point of points) {
    peak = Math.max(peak, point.equity);
    if (peak > 0) worst = Math.max(worst, ((peak - point.equity) / peak) * 100);
  }
  return worst;
}

export type SimWalkReplayInput = {
  runId: string;
  symbol: string;
  instrumentId: string;
  result: SimWalkResultView;
  bars: OhlcvBarDto[];
  initialCapital?: number | null;
};

export function buildSimWalkReplayDetail({
  runId,
  symbol,
  instrumentId,
  result,
  bars,
  initialCapital,
}: SimWalkReplayInput): BacktestRunDetailDto | null {
  const curve = result.dailyCurve;
  if (curve.length === 0) return null;
  const byDay = barTimestampByDay(bars);
  const equityCurve = simWalkEquityFromCurve(curve, byDay);
  const trades = simWalkTradesFromCurve(curve, symbol, byDay);
  const firstEquity = equityCurve[0]?.equity ?? null;
  const initialCash = initialCapital ?? firstEquity ?? 0;
  const finalEquity = equityCurve.at(-1)?.equity ?? initialCash;
  const computedReturn =
    initialCash > 0 ? ((finalEquity - initialCash) / initialCash) * 100 : 0;
  const sells = trades.filter((trade) => trade.type === "sell");
  let winCount = 0;
  let lastBuy: BacktestTradeDto | null = null;
  for (const trade of trades) {
    if (trade.type === "buy") lastBuy = trade;
    else if (lastBuy) {
      if (trade.price > lastBuy.price) winCount += 1;
      lastBuy = null;
    }
  }
  const firstDay = curve[0]!.day;
  const lastDay = curve.at(-1)!.day;
  return {
    id: `sim-walk-${runId}`,
    instrumentId,
    symbol: symbol.trim().toUpperCase(),
    name: symbol.trim().toUpperCase(),
    strategyType: SIM_WALK_REPLAY_STRATEGY_TYPE,
    initialCash,
    finalEquity,
    totalReturnPct: metricNumber(result.metrics, "netReturn") ?? computedReturn,
    maxDrawdownPct:
      metricNumber(result.metrics, "maxDrawdown") ??
      maxDrawdownPct(equityCurve),
    tradeCount: trades.length,
    winCount: Math.min(winCount, sells.length),
    barCount: curve.length,
    firstDate: timestampForDay(firstDay, byDay),
    lastDate: timestampForDay(lastDay, byDay),
    createdAt: new Date().toISOString(),
    timeframe: "1d",
    trades,
    equityCurve,
  };
}

/** Fila de la curva vigente en el cursor de la película (último día ≤ cursor). */
export function curveIndexAtCursor(
  curve: SimWalkDailyRow[],
  cursorTimestamp: string | null,
): number {
  if (curve.length === 0) return -1;
  if (!cursorTimestamp) return curve.length - 1;
  const cursorDay = dayKey(cursorTimestamp);
  let index = -1;
  for (let i = 0; i < curve.length; i += 1) {
    if (curve[i]!.day <= cursorDay) index = i;
    else break;
  }
  return Math.max(0, index);
}

/**
 * Fecha de apertura de la posición viva: primera compra tras el último momento en que
 * la cantidad acumulada del instrumento fue cero. `null` si no hay transacciones legibles.
 */
export function positionOpenDateFromTransactions(
  transactions: TransactionDto[],
  instrumentId: string | null,
  symbol: string,
): string | null {
  const target = symbol.trim().toUpperCase();
  const rows = transactions
    .filter((tx) =>
      instrumentId
        ? tx.instrumentId === instrumentId
        : tx.symbol.trim().toUpperCase() === target,
    )
    .slice()
    .sort((a, b) => a.executedAt.localeCompare(b.executedAt));
  let qty = 0;
  let openedAt: string | null = null;
  for (const tx of rows) {
    const before = qty;
    qty += tx.type === "buy" ? tx.quantity : -tx.quantity;
    if (before <= 1e-9 && qty > 1e-9) openedAt = tx.executedAt;
    if (qty <= 1e-9) {
      qty = 0;
      openedAt = null;
    }
  }
  return openedAt ? dayKey(openedAt) : null;
}

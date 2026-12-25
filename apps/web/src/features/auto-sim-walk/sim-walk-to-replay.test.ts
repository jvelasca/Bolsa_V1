import { describe, expect, it } from "vitest";
import type { OhlcvBarDto, TransactionDto } from "@bolsa/shared";

import {
  buildSimWalkReplayDetail,
  curveIndexAtCursor,
  positionOpenDateFromTransactions,
  simWalkEquityFromCurve,
  simWalkTradesFromCurve,
} from "@/features/auto-sim-walk/sim-walk-to-replay";
import type {
  SimWalkDailyRow,
  SimWalkFill,
  SimWalkResultView,
} from "@/features/auto-sim-walk/sim-walk-model";

function fill(
  partial: Partial<SimWalkFill> & Pick<SimWalkFill, "side">,
): SimWalkFill {
  return {
    symbol: "AAPL",
    quantity: 10,
    open: null,
    fillPrice: 100,
    commission: null,
    decisionDay: null,
    decisionPrice: null,
    cashDelta: null,
    status: "filled",
    exitReasonCodes: [],
    ...partial,
  };
}

function row(
  partial: Partial<SimWalkDailyRow> & { day: string },
): SimWalkDailyRow {
  return {
    cash: 100000,
    equity: 100000,
    positions: {},
    marks: {},
    fills: [],
    approvedBuys: [],
    approvedSells: [],
    exitReasonCodes: [],
    queuedFills: [],
    vetoReasonCodes: [],
    decisions: 0,
    regime: null,
    daySpent: null,
    weekSpent: null,
    ...partial,
  };
}

describe("sim-walk-to-replay", () => {
  it("empareja fills buy/sell del mismo día en un trade con precio medio", () => {
    const curve = [
      row({
        day: "2024-01-02",
        equity: 100000,
        fills: [
          fill({ side: "BUY", quantity: 5, fillPrice: 100 }),
          fill({ side: "BUY", quantity: 5, fillPrice: 110 }),
        ],
      }),
      row({
        day: "2024-01-03",
        equity: 101000,
        fills: [
          fill({
            side: "SELL",
            quantity: 10,
            fillPrice: 120,
            exitReasonCodes: ["take_profit"],
          }),
        ],
        exitReasonCodes: ["take_profit"],
      }),
    ];
    const trades = simWalkTradesFromCurve(curve, "AAPL");
    expect(trades).toHaveLength(2);
    expect(trades[0]).toMatchObject({
      type: "buy",
      quantity: 10,
      price: 105,
    });
    expect(trades[1]).toMatchObject({
      type: "sell",
      quantity: 10,
      price: 120,
    });
    expect(trades[1]!.reason?.summary).toContain("take_profit");
  });

  it("omite filas sin equity en la curva y huecos de fill sin precio", () => {
    const curve = [
      row({ day: "2024-01-02", equity: null }),
      row({
        day: "2024-01-03",
        equity: 100500,
        fills: [fill({ side: "BUY", quantity: 1, fillPrice: null })],
      }),
    ];
    expect(simWalkEquityFromCurve(curve)).toEqual([
      { timestamp: "2024-01-03T00:00:00.000Z", equity: 100500 },
    ]);
    expect(simWalkTradesFromCurve(curve, "AAPL")).toEqual([]);
  });

  it("buildSimWalkReplayDetail reutiliza timestamps de velas y métricas del run", () => {
    const bars: OhlcvBarDto[] = [
      {
        timestamp: "2024-01-02T15:00:00.000Z",
        open: 1,
        high: 1,
        low: 1,
        close: 1,
        volume: 1,
      },
      {
        timestamp: "2024-01-03T15:00:00.000Z",
        open: 1,
        high: 1,
        low: 1,
        close: 1,
        volume: 1,
      },
    ];
    const result: SimWalkResultView = {
      honestyLabel: "walk-forward",
      barsSource: null,
      labPoolSource: null,
      labPoolMaxPerSymbol: null,
      valueSymbol: "AAPL",
      schemaVersion: null,
      truncated: null,
      aborted: null,
      metrics: {
        netReturnPct: 12.5,
        maxDrawdownPct: -4.2,
      },
      strategyIdentity: null,
      policyIdentity: null,
      declaredGaps: [],
      notes: [],
      dailyCurve: [
        row({ day: "2024-01-02", equity: 100000 }),
        row({
          day: "2024-01-03",
          equity: 112500,
          fills: [fill({ side: "BUY", quantity: 1, fillPrice: 100 })],
        }),
      ],
      signalEvalStats: null,
      contrast: null,
      decisionContrast: null,
    };
    const detail = buildSimWalkReplayDetail({
      runId: "run-1",
      symbol: "AAPL",
      instrumentId: "inst-1",
      result,
      bars,
      initialCapital: 100000,
    });
    expect(detail).not.toBeNull();
    expect(detail!.totalReturnPct).toBe(12.5);
    expect(detail!.maxDrawdownPct).toBe(-4.2);
    expect(detail!.equityCurve[0]!.timestamp).toBe("2024-01-02T15:00:00.000Z");
    expect(detail!.trades[0]!.timestamp).toBe("2024-01-03T15:00:00.000Z");
  });

  it("curveIndexAtCursor elige el último día ≤ cursor", () => {
    const curve = [
      row({ day: "2024-01-02" }),
      row({ day: "2024-01-03" }),
      row({ day: "2024-01-05" }),
    ];
    expect(curveIndexAtCursor(curve, "2024-01-04T12:00:00Z")).toBe(1);
    expect(curveIndexAtCursor(curve, null)).toBe(2);
  });

  it("positionOpenDateFromTransactions usa la primera compra tras qty=0", () => {
    const txs: TransactionDto[] = [
      {
        id: "1",
        type: "buy",
        instrumentId: "inst-1",
        symbol: "AAPL",
        quantity: 10,
        price: 100,
        total: 1000,
        executedAt: "2024-01-10T10:00:00Z",
      },
      {
        id: "2",
        type: "sell",
        instrumentId: "inst-1",
        symbol: "AAPL",
        quantity: 10,
        price: 110,
        total: 1100,
        executedAt: "2024-02-01T10:00:00Z",
      },
      {
        id: "3",
        type: "buy",
        instrumentId: "inst-1",
        symbol: "AAPL",
        quantity: 5,
        price: 90,
        total: 450,
        executedAt: "2025-06-15T14:30:00Z",
      },
    ];
    expect(positionOpenDateFromTransactions(txs, "inst-1", "AAPL")).toBe(
      "2025-06-15",
    );
  });
});

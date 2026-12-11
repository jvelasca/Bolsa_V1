/**
 * DTOs del **DÍA-D walker calendario** T0→D0,D1,… (realidad C: mercado + libro AUTO).
 *
 * Read-only. Un hueco se declara `available=false` / `null` con motivo; nunca un `0` de relleno.
 */

export type DiaDWalkPlannedV1 = {
  available: boolean;
  source: string | null;
  verdict: string | null;
  match: number | null;
  divergent: number | null;
  notMeasured: number | null;
  steps: Array<{
    step: string;
    verdict: string;
    measurement: string;
    declared?: unknown;
    executed?: unknown;
  }>;
  reason: string | null;
};

export type DiaDWalkMarketSymbolV1 = {
  symbol: string;
  available: boolean;
  day?: string | null;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number | null;
  volume: number | null;
  dayReturnPct: number | null;
  reason?: string | null;
};

export type DiaDWalkMarketV1 = {
  available: boolean;
  dayReturnPct: number | null;
  cumulativeBuyHoldPct: number | null;
  symbols: DiaDWalkMarketSymbolV1[];
  symbolsMeasured: number;
  reason: string | null;
};

export type DiaDWalkBookHistoricalV1 = {
  available: boolean;
  fillsCount: number | null;
  dayPnl: number | null;
  cumulativePnl: number | null;
  fills: Array<{
    day: string;
    instrumentId: string;
    side: string;
    quantity: number | null;
    price: number | null;
    amount: number | null;
    cycleId?: string | null;
  }>;
  reason: string | null;
};

export type DiaDWalkBookCounterfactualV1 = {
  available: boolean;
  kind: string;
  dayReturnPct: number | null;
  cumulativeReturnPct: number | null;
  symbolsMeasured?: number | null;
  reason: string | null;
};

export type DiaDWalkBookV1 = {
  historical: DiaDWalkBookHistoricalV1;
  counterfactual: DiaDWalkBookCounterfactualV1;
};

export type DiaDWalkListV1 = {
  readOnly: boolean;
  schemaVersion: string;
  t0: string | null;
  toDay: string | null;
  days: string[];
  watch: string[];
  notes: string[];
};

export type DiaDWalkStepV1 = {
  available: boolean;
  readOnly: boolean;
  schemaVersion: string;
  t0: string;
  cursor: string;
  toDay: string | null;
  index: number | null;
  label: string | null;
  prevDay: string | null;
  nextDay: string | null;
  days: string[];
  watch: string[];
  planned: DiaDWalkPlannedV1;
  market: DiaDWalkMarketV1;
  book: DiaDWalkBookV1;
  limits: string[];
  notes: string[];
};

/**
 * Fixtures sintéticas para los tests del centro de estudios.
 * Nunca representan datos reales ni acreditan PIT.
 */

export type RawStudyFixture = Record<string, unknown>;

export function makeSeries(days: number, start = "2024-01-01") {
  const startDate = new Date(`${start}T00:00:00Z`);
  const equity: { day: string; value: number | null }[] = [];
  const drawdown: { day: string; value: number | null }[] = [];
  const exposure: { day: string; value: number | null }[] = [];
  let value = 100000;
  for (let i = 0; i < days; i += 1) {
    const date = new Date(startDate.getTime() + i * 86_400_000);
    const day = date.toISOString().slice(0, 10);
    value += i === 0 ? 0 : i % 7 === 0 ? -350 : 420;
    equity.push({ day, value });
    drawdown.push({ day, value: -(i % 9) * 0.4 });
    exposure.push({ day, value: 40 + (i % 5) * 5 });
  }
  return { equity, drawdown, exposure, currency: "EUR" };
}

export function makeStudyRaw(overrides: RawStudyFixture = {}): RawStudyFixture {
  const base: RawStudyFixture = {
    schemaVersion: "dia-d-study-view-v1",
    studyId: "study-alpha",
    name: "Alpha momentum",
    createdAt: "2026-12-15T10:00:00Z",
    profile: "synthetic",
    currency: "EUR",
    benchmark: "IBEX 35",
    costs: "reference_costs",
    code: {
      sha: "abc123def456",
      packageVersion: "0.1.0",
      dirty: false,
    },
    period: {
      t0: "2020-01-02",
      t1: "2025-12-31",
      timezone: "Europe/Madrid",
    },
    universe: ["AAA", "BBB"],
    validationStatus: "PASS",
    runStatus: "completed",
    validationReason: null,
    dataQuality: {
      barsManifestHash: "bars-hash-alpha",
      sectorPitStatus: "PASS",
      sectorPitGaps: [],
      adv20Coverage: 98.5,
      currency: "EUR",
    },
    metrics: {
      netReturnPct: 12.5,
      grossReturnPct: 14.1,
      cagrPct: 7.3,
      maxDrawdownPct: -8.2,
      sharpe: 1.25,
      sortino: 1.7,
      profitFactor: 1.8,
      trades: 42,
      avgExposurePct: 65,
      independentPeriods: 12,
    },
    positions: { CCC: 5 },
    marks: { CCC: 52 },
    fills: [{ symbol: "AAA", side: "BUY", quantity: 10 }],
    diagnostics: {
      vetoReasonCodes: [],
      skippedSignals: 0,
      deferredOperations: 0,
      valuationErrors: [],
      dataGaps: [],
      persistenceIncidents: [],
      omittedTests: [],
      declaredGaps: [],
      liquidityIssues: [],
    },
    strategy: { name: "momentum_v1", version: "1.0", hash: "strat-hash-alpha" },
    policy: { name: "policy_v1", frozen: true },
    pool: {
      size: 3,
      source: "research_trials_top_k",
      maxPerSymbol: 1,
      competitive: true,
      note: "score trial_score_cpcv_v1",
    },
    evidence: {
      checks: [
        { id: "pit-sector", name: "PIT sectorial", status: "PASS" },
        { id: "causality", name: "Causalidad / lookahead", status: "PASS" },
      ],
      notMeasured: [],
      manifest: {
        barsManifestHash: "bars-hash-alpha",
        sectorProvenance: "Sector PIT v2",
        migration: "067",
        schemaVersion: "1",
      },
      inputs: { universe: ["AAA", "BBB"], lookback: 20 },
      frozen: { lookback: 20, maxWeight: 0.1 },
      inputHash: "input-hash-alpha",
      bindingContext: { accountId: "acc-1", policy: "policy_v1" },
      bindingContextDigest: "binding-digest-alpha",
      strategyHash: "strat-hash-alpha",
      policyHash: "policy-hash-alpha",
      audits: { pit: "PASS", causality: "PASS" },
      asOf: "2025-12-31",
      retrievedAt: "2026-01-02T08:00:00Z",
    },
    operations: [
      {
        id: "op-closed-1",
        entryDate: "2024-01-02",
        exitDate: "2024-01-10",
        instrument: "AAA",
        strategy: "momentum_v1",
        entryPrice: 100,
        quantity: 10,
        costs: 5,
        grossPnl: 600,
        netPnl: 595,
        currency: "EUR",
        entryReasonCode: "no_signal",
        exitReasonCode: "liquidity",
        outcome: "closed",
        pnlType: "realized",
      },
      {
        id: "op-closed-2",
        entryDate: "2024-02-01",
        exitDate: "2024-02-10",
        instrument: "BBB",
        strategy: "momentum_v1",
        entryPrice: 50,
        quantity: 8,
        costs: 3,
        grossPnl: 108,
        netPnl: 105,
        currency: "EUR",
        entryReasonCode: "no_signal",
        exitReasonCode: "no_signal",
        outcome: "closed",
        pnlType: "realized",
      },
      {
        id: "op-open-1",
        entryDate: "2025-12-20",
        exitDate: null,
        instrument: "CCC",
        strategy: "momentum_v1",
        entryPrice: 50,
        quantity: 5,
        costs: 1,
        grossPnl: null,
        netPnl: null,
        currency: "EUR",
        entryReasonCode: "no_signal",
        exitReasonCode: null,
        outcome: "open",
        pnlType: "unrealized",
      },
    ],
    series: makeSeries(5),
    periodReturns: {
      monthly: [
        { label: "2024-01", returnPct: 1.2, sampleSufficient: true },
        { label: "2024-02", returnPct: -0.4, sampleSufficient: true },
      ],
      annual: [{ label: "2024", returnPct: 8.5, sampleSufficient: true }],
      regimes: [
        { label: "alcista", returnPct: 10.2, sampleSufficient: true },
        { label: "bajista", returnPct: -2.5, sampleSufficient: true },
      ],
      noTradeDays: 3,
    },
    walkForward: {
      status: "PASS",
      reason: null,
      candidateChanges: ["Ventana 2: candidata momentum_v2"],
      samplingInsufficient: false,
      notComparable: false,
      windows: [
        {
          index: 1,
          strategy: "momentum_v1",
          strategyHash: "strat-hash-alpha",
          trainT0: "2020-01-02",
          trainT1: "2022-12-30",
          testT0: "2023-01-02",
          testT1: "2023-12-29",
          oosReturnPct: 5.1,
          maxDrawdownPct: -3.2,
          trades: 18,
          costs: 320,
          result: "PASS",
          dataQuality: "PIT PASS",
        },
        {
          index: 2,
          strategy: "momentum_v2",
          strategyHash: "strat-hash-beta",
          trainT0: "2021-01-04",
          trainT1: "2023-12-29",
          testT0: "2024-01-02",
          testT1: "2024-12-31",
          oosReturnPct: 7.4,
          maxDrawdownPct: -4.1,
          trades: 24,
          costs: 480,
          result: "PASS",
          dataQuality: "PIT PASS",
        },
      ],
    },
  };
  return { ...base, ...overrides };
}

export function makeCatalogRaw(
  studies: unknown[],
  overrides: Record<string, unknown> = {},
): RawStudyFixture {
  return {
    schemaVersion: "dia-d-study-catalog-v1",
    referenceDate: "2026-12-17",
    referenceTimezone: "Europe/Madrid",
    studies,
    ...overrides,
  };
}

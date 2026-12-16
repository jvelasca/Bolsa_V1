/**
 * Política de cartera AUTO (SoT servidor) — bandas € + % + diversificación.
 * Espejo del contrato HTTP `/api/portfolio-auto-policy`.
 */

export type PortfolioAutoFeedbackMode = "off" | "advisory" | "governed";

export type PortfolioAutoPolicy = {
  accountId: string;
  enabled: boolean;
  referenceCapital: number;
  profitReinvestEnabled: boolean;
  profitReinvestThresholdPct: number;
  profitReinvestHysteresisPct: number;
  profitReinvestMaxIncrementPct: number;
  maxRiskPerTradePct: number;
  maxPositionPct: number;
  riskBudgetPct: number;
  buyNotionalMin: number;
  buyNotionalMax: number;
  sellNotionalMin: number;
  sellNotionalMax: number | null;
  portfolioGrossMax: number | null;
  cashReserveMin: number;
  buyNotionalDayMax: number | null;
  buyNotionalWeekMax: number | null;
  maxOpenPositions: number;
  targetPositions: number;
  maxSectorExposurePct: number;
  maxSingleNamePct: number;
  minNamesTarget: number;
  maxPairwiseCorrelation: number;
  correlationLookbackDays: number;
  correlationMinObservations: number;
  correlationClusterThreshold: number;
  maxCorrelationClusterExposurePct: number;
  rebalanceBandPct: number;
  minRebalanceNotional: number;
  rotationMinEdgeBps: number;
  maxRotationsPerDay: number;
  autoAdoptTopRank: number;
  autoRotateOnDegrade: boolean;
  requireLabValidated: boolean;
  feedbackMode: PortfolioAutoFeedbackMode;
  armedAt: string | null;
  updatedAt: string | null;
  actor: string | null;
  version: number;
  isDefault: boolean;
};

export type PortfolioAutoPolicyPatch = Partial<
  Omit<PortfolioAutoPolicy, "accountId" | "version" | "isDefault" | "updatedAt">
>;

export function defaultPortfolioAutoPolicy(
  accountId: string,
): PortfolioAutoPolicy {
  return {
    accountId,
    enabled: false,
    referenceCapital: 100000,
    profitReinvestEnabled: false,
    profitReinvestThresholdPct: 25,
    profitReinvestHysteresisPct: 5,
    profitReinvestMaxIncrementPct: 50,
    maxRiskPerTradePct: 1,
    maxPositionPct: 20,
    riskBudgetPct: 6,
    buyNotionalMin: 100,
    buyNotionalMax: 5000,
    sellNotionalMin: 50,
    sellNotionalMax: null,
    portfolioGrossMax: null,
    cashReserveMin: 0,
    buyNotionalDayMax: null,
    buyNotionalWeekMax: null,
    maxOpenPositions: 10,
    targetPositions: 6,
    maxSectorExposurePct: 40,
    maxSingleNamePct: 20,
    minNamesTarget: 3,
    maxPairwiseCorrelation: 0.8,
    correlationLookbackDays: 60,
    correlationMinObservations: 40,
    correlationClusterThreshold: 0.6,
    maxCorrelationClusterExposurePct: 40,
    rebalanceBandPct: 5,
    minRebalanceNotional: 50,
    rotationMinEdgeBps: 20,
    maxRotationsPerDay: 2,
    autoAdoptTopRank: 1,
    autoRotateOnDegrade: true,
    requireLabValidated: true,
    feedbackMode: "governed",
    armedAt: null,
    updatedAt: null,
    actor: null,
    version: 1,
    isDefault: true,
  };
}

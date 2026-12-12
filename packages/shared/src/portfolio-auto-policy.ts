/**
 * Política de cartera AUTO (SoT servidor) — bandas € + % + diversificación.
 * Espejo del contrato HTTP `/api/portfolio-auto-policy`.
 */

export type PortfolioAutoFeedbackMode = "off" | "advisory" | "governed";

export type PortfolioAutoPolicy = {
  accountId: string;
  enabled: boolean;
  maxRiskPerTradePct: number;
  maxPositionPct: number;
  riskBudgetPct: number;
  buyNotionalMin: number;
  buyNotionalMax: number;
  sellNotionalMin: number;
  portfolioGrossMax: number | null;
  cashReserveMin: number;
  buyNotionalDayMax: number | null;
  buyNotionalWeekMax: number | null;
  maxOpenPositions: number;
  maxSectorExposurePct: number;
  maxSingleNamePct: number;
  minNamesTarget: number;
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
    maxRiskPerTradePct: 1,
    maxPositionPct: 20,
    riskBudgetPct: 6,
    buyNotionalMin: 100,
    buyNotionalMax: 5000,
    sellNotionalMin: 50,
    portfolioGrossMax: null,
    cashReserveMin: 0,
    buyNotionalDayMax: null,
    buyNotionalWeekMax: null,
    maxOpenPositions: 10,
    maxSectorExposurePct: 40,
    maxSingleNamePct: 20,
    minNamesTarget: 3,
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

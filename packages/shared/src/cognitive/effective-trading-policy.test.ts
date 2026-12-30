import { describe, expect, it } from "vitest";
import {
  effectiveMaxSectorExposurePct,
  declaredRiskMismatchesTemplate,
  formatPortfolioFitPreview,
  formatTradingPolicyLimitsPreview,
  resolveEffectiveTradingPolicy,
} from "./effective-trading-policy.js";
import { MODERATE_TRADING_POLICY } from "./trading-policy-templates.js";

describe("resolveEffectiveTradingPolicy", () => {
  it("falls back to moderate when template missing", () => {
    const policy = resolveEffectiveTradingPolicy(null);
    expect(policy.templateId).toBe("moderate");
    expect(policy.exposure.maxSectorExposurePct).toBe(30);
  });

  it("maps conservative and aggressive_swing", () => {
    expect(
      resolveEffectiveTradingPolicy("conservative").exposure
        .maxSectorExposurePct,
    ).toBe(20);
    expect(
      resolveEffectiveTradingPolicy("aggressive_swing").exposure
        .maxSectorExposurePct,
    ).toBe(40);
  });

  it("effectiveMaxSectorExposurePct matches template", () => {
    expect(effectiveMaxSectorExposurePct("moderate")).toBe(30);
    expect(effectiveMaxSectorExposurePct(undefined)).toBe(30);
  });

  it("formatPortfolioFitPreview surfaces exposure limits", () => {
    expect(formatPortfolioFitPreview(MODERATE_TRADING_POLICY)).toBe(
      "Encaja: max sector 30% · max posición 12% · 12 pos. abiertas",
    );
  });

  it("formatTradingPolicyLimitsPreview surfaces mandate numbers", () => {
    const preview = formatTradingPolicyLimitsPreview(MODERATE_TRADING_POLICY);
    expect(preview).toMatch(/Riesgo\/op/);
    expect(preview).toMatch(/max posición/);
    expect(preview).toMatch(/max sector/);
    expect(preview).toMatch(/DD máx/);
    expect(preview).toMatch(/pos\./);
  });

  it("warns when low declared risk meets aggressive swing template", () => {
    expect(declaredRiskMismatchesTemplate("low", "aggressive_swing")).toBe(
      true,
    );
    expect(declaredRiskMismatchesTemplate("low", "moderate")).toBe(false);
    expect(declaredRiskMismatchesTemplate("high", "aggressive_swing")).toBe(
      false,
    );
  });
});

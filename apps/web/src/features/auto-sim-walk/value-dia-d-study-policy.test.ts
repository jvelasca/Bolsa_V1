import { describe, expect, it } from "vitest";

import {
  buildVirtualStudyPolicy,
  DEFAULT_STUDY_POLICY_PROFILE,
  isPolicyDisabledZeroFills,
  isVirtualStudySelection,
  policyEnabledOf,
  STUDY_POLICY_PROFILES,
  STUDY_POLICY_SELECTION,
} from "@/features/auto-sim-walk/value-dia-d-study-policy";

describe("value-dia-d-study-policy", () => {
  it("detecta enabled en política activa y en política guardada", () => {
    expect(policyEnabledOf({ enabled: true })).toBe(true);
    expect(policyEnabledOf({ enabled: false })).toBe(false);
    expect(policyEnabledOf({ id: "p1", payload: { enabled: false } })).toBe(
      false,
    );
    expect(policyEnabledOf({ id: "p1", payload: { enabled: true } })).toBe(
      true,
    );
    expect(policyEnabledOf({ payload: {} })).toBeNull();
    expect(policyEnabledOf(null)).toBeNull();
  });

  it("reconoce la opción de estudio virtual", () => {
    expect(isVirtualStudySelection(STUDY_POLICY_SELECTION)).toBe(true);
    expect(isVirtualStudySelection("")).toBe(false);
    expect(isVirtualStudySelection("saved-1")).toBe(false);
  });

  it("construye la política inline sin claves de servidor para estudio_20", () => {
    const policy = buildVirtualStudyPolicy(
      {
        accountId: "acc-1",
        enabled: false,
        version: 7,
        isDefault: true,
        armedAt: "2026-01-01T00:00:00Z",
        updatedAt: "2026-01-02T00:00:00Z",
        actor: "ops",
        feedbackMode: "governed",
        buyNotionalMin: 100,
        buyNotionalMax: 5000,
        maxOpenPositions: 10,
        maxSectorExposurePct: 40,
      },
      "estudio_20",
    );
    for (const key of [
      "accountId",
      "version",
      "isDefault",
      "armedAt",
      "updatedAt",
      "actor",
    ]) {
      expect(policy).not.toHaveProperty(key);
    }
    expect(policy).toMatchObject({
      enabled: true,
      buyNotionalMin: 100,
      buyNotionalMax: 20000,
      maxPositionPct: 20,
      maxSingleNamePct: 20,
      riskBudgetPct: 10,
      maxRiskPerTradePct: 2,
      feedbackMode: "governed",
      maxOpenPositions: 10,
      maxSectorExposurePct: 40,
    });
  });

  it("construye el perfil concentrado mono-valor sin el tope de 5.000 €", () => {
    const policy = buildVirtualStudyPolicy(
      { enabled: false, buyNotionalMax: 5000, maxOpenPositions: 10 },
      "estudio_concentrado",
    );
    expect(policy).toMatchObject({
      enabled: true,
      buyNotionalMax: 100000,
      maxPositionPct: 95,
      maxSingleNamePct: 95,
      riskBudgetPct: 10,
      maxRiskPerTradePct: 10,
      maxOpenPositions: 1,
      targetPositions: 1,
      minNamesTarget: 1,
      maxSectorExposurePct: 95,
      maxCorrelationClusterExposurePct: 95,
      cashReserveMin: 0,
    });
  });

  it("parte del payload de una política guardada si recibe la fila", () => {
    const policy = buildVirtualStudyPolicy(
      {
        id: "saved-1",
        name: "Guardada",
        payload: {
          enabled: false,
          buyNotionalMin: 250,
          buyNotionalMax: 5000,
          feedbackMode: "advisory",
        },
      },
      "estudio_20",
    );
    expect(policy).not.toHaveProperty("id");
    expect(policy).not.toHaveProperty("payload");
    expect(policy).toMatchObject({
      enabled: true,
      buyNotionalMin: 250,
      buyNotionalMax: 20000,
      feedbackMode: "advisory",
    });
  });

  it("los perfiles siempre declaran enabled=true y un identificador válido", () => {
    for (const profile of Object.values(STUDY_POLICY_PROFILES)) {
      expect(profile.overrides.enabled).toBe(true);
      expect(profile.label.length).toBeGreaterThan(0);
    }
    expect(DEFAULT_STUDY_POLICY_PROFILE).toBe("estudio_concentrado");
    expect(STUDY_POLICY_PROFILES[DEFAULT_STUDY_POLICY_PROFILE]).toBeTruthy();
  });

  it("detecta política deshabilitada con 0 fills y no con fills o enabled=true", () => {
    expect(isPolicyDisabledZeroFills({ knobs: { enabled: false } }, 0)).toBe(
      true,
    );
    expect(isPolicyDisabledZeroFills({ knobs: { enabled: false } }, 2)).toBe(
      false,
    );
    expect(isPolicyDisabledZeroFills({ knobs: { enabled: true } }, 0)).toBe(
      false,
    );
    expect(isPolicyDisabledZeroFills(null, 0)).toBe(false);
    expect(isPolicyDisabledZeroFills({ frozen: true }, 0)).toBe(false);
  });
});

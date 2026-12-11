import { describe, expect, it } from "vitest";
import type { InstrumentStrategyTopV1 } from "@bolsa/shared";

import { ApiError } from "@/lib/api";
import {
  describeOpeningVeto,
  isMissingMandateVeto,
  openingVetoReasons,
  topSlotForAdoption,
} from "@/features/trading/opening-veto";

function vetoError(reasons: string[]): ApiError {
  return new ApiError("risk_veto: bloqueada", 403, "risk_veto", reasons);
}

describe("describeOpeningVeto", () => {
  it("explica el DS-03 y ofrece adoptar", () => {
    const hint = describeOpeningVeto(["account_mandate:no_open_tenure"]);
    expect(hint?.canAdopt).toBe(true);
    expect(hint?.title.toLowerCase()).toContain("mandato");
    expect(hint?.action.toLowerCase()).toContain("adop");
  });

  it("un drift de lifecycle no se arregla adoptando", () => {
    const hint = describeOpeningVeto(["reconciliation:lifecycle_drift"]);
    expect(hint?.canAdopt).toBe(false);
    expect(hint?.action.toLowerCase()).toContain("integridad");
  });

  it("traduce el lag de outbox como «espera y reintenta»", () => {
    const hint = describeOpeningVeto(["reconciliation:lifecycle_lag"]);
    expect(hint?.action.toLowerCase()).toContain("espera");
  });

  it("motivo desconocido: fallback que conserva el código crudo", () => {
    const hint = describeOpeningVeto(["policy:min_adv_unmeasured"]);
    expect(hint?.canAdopt).toBe(false);
    expect(hint?.action).toContain("policy:min_adv_unmeasured");
  });

  it("sin motivos no inventa banner", () => {
    expect(describeOpeningVeto(undefined)).toBeNull();
    expect(describeOpeningVeto([])).toBeNull();
  });
});

describe("isMissingMandateVeto", () => {
  it("detecta el tenure ausente por reasons, no por texto", () => {
    expect(
      isMissingMandateVeto(vetoError(["account_mandate:no_open_tenure"])),
    ).toBe(true);
  });

  it("otros vetos no ofrecen adoptar", () => {
    expect(
      isMissingMandateVeto(vetoError(["reconciliation:lifecycle_drift"])),
    ).toBe(false);
    expect(isMissingMandateVeto(new Error("risk_veto"))).toBe(false);
  });

  it("expone los motivos solo cuando el backend los envía", () => {
    expect(openingVetoReasons(vetoError(["a:b"]))).toEqual(["a:b"]);
    expect(openingVetoReasons(new ApiError("boom", 500))).toBeUndefined();
    expect(openingVetoReasons(new Error("boom"))).toBeUndefined();
  });
});

describe("topSlotForAdoption", () => {
  const top = (slots: InstrumentStrategyTopV1["slots"]) =>
    ({ id: "top-1", version: 3, slots }) as unknown as InstrumentStrategyTopV1;

  it("prefiere el slot #1 con estrategia", () => {
    const slot = topSlotForAdoption(
      top([
        { rank: 2, strategyDefinitionId: "st-2" },
        { rank: 1, strategyDefinitionId: "st-1" },
      ] as InstrumentStrategyTopV1["slots"]),
    );
    expect(slot?.strategyDefinitionId).toBe("st-1");
  });

  it("cae al primer slot que tenga estrategia", () => {
    const slot = topSlotForAdoption(
      top([
        { rank: 1, strategyDefinitionId: null },
        { rank: 2, strategyDefinitionId: "st-2" },
      ] as InstrumentStrategyTopV1["slots"]),
    );
    expect(slot?.strategyDefinitionId).toBe("st-2");
  });

  it("sin TOP o sin estrategias no hay nada que adoptar", () => {
    expect(topSlotForAdoption(null)).toBeNull();
    expect(topSlotForAdoption(top([]))).toBeNull();
    expect(
      topSlotForAdoption(
        top([
          { rank: 1, strategyDefinitionId: null },
        ] as InstrumentStrategyTopV1["slots"]),
      ),
    ).toBeNull();
  });
});

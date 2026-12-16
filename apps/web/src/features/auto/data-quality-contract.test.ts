import { describe, expect, it } from "vitest";
import {
  DATA_QUALITY_CONTRACT_VERSION,
  DATA_QUALITY_POLICY_VERSION,
  inferRawState,
  isDataQualityContract,
  presentQualityField,
  presentQualityValue,
  qualityContractSummary,
  qualityStateLabel,
} from "./data-quality-contract";

function field(overrides: Record<string, unknown> = {}) {
  return {
    field: "score",
    value: 0,
    valueState: "available",
    freshness: "fresh",
    severity: "ok",
    blocking: { blocksNewEntry: false, blocksProtectiveExit: false },
    allowsProtectiveExit: true,
    provenance: {
      source: "unit",
      version: "v1",
      observedAt: "2026-12-16T10:00:00+00:00",
    },
    reason: null,
    ...overrides,
  };
}

function contract(fields: Record<string, unknown>) {
  return {
    contractVersion: DATA_QUALITY_CONTRACT_VERSION,
    policyVersion: DATA_QUALITY_POLICY_VERSION,
    asOf: "2026-12-16T10:00:00+00:00",
    provenance: { source: "unit", version: "v1" },
    policy: { policyVersion: DATA_QUALITY_POLICY_VERSION, thresholds: {} },
    fields,
    summary: {
      fieldCount: Object.keys(fields).length,
      valueStates: {},
      freshnessStates: {},
      severity: "ok",
      blocksNewEntry: false,
      blocksProtectiveExit: false,
      allowsProtectiveExit: true,
    },
    contractHash: "sha256:unit",
  };
}

describe("data-quality-contract UI helper", () => {
  it("presenta 0 como cero real disponible", () => {
    const presented = presentQualityField(
      contract({ score: field({ value: 0 }) }),
      "score",
    );
    expect(presented.state).toBe("available");
    expect(presented.text).toBe("0");
    expect(presented.isZero).toBe(true);
    expect(presented.label).toBe("Disponible");
  });

  it("presenta cada ausencia con salida propia y nunca como 0", () => {
    const cases: Array<[string, Record<string, unknown>, string]> = [
      [
        "null",
        field({ value: null, valueState: "null" }),
        qualityStateLabel("null"),
      ],
      [
        "empty",
        field({ value: "", valueState: "empty" }),
        qualityStateLabel("empty"),
      ],
      [
        "unknown",
        field({ value: null, valueState: "unknown" }),
        qualityStateLabel("unknown"),
      ],
      [
        "not_evaluated",
        field({ value: null, valueState: "not_evaluated" }),
        qualityStateLabel("not_evaluated"),
      ],
      [
        "unavailable",
        field({ value: null, valueState: "unavailable" }),
        qualityStateLabel("unavailable"),
      ],
    ];
    const outputs = new Set<string>();
    for (const [name, f, expected] of cases) {
      const presented = presentQualityField(contract({ score: f }), "score");
      expect(presented.state).toBe(name);
      expect(presented.text).toBe(expected);
      expect(presented.text).not.toBe("0");
      expect(presented.isZero).toBe(false);
      outputs.add(presented.text!);
    }
    expect(outputs.size).toBe(cases.length);
  });

  it("no rellena ausencias con 0 en presentación directa", () => {
    for (const raw of [null, undefined, ""]) {
      const presented = presentQualityValue(raw, { state: inferRawState(raw) });
      expect(presented.text).not.toBe("0");
      expect(presented.isZero).toBe(false);
    }
    expect(presentQualityValue(0).text).toBe("0");
    expect(presentQualityValue(0).isZero).toBe(true);
  });

  it("contrato ausente, versión desconocida, estado inválido o hash ausente fallan cerrado", () => {
    const missing = presentQualityField(undefined, "score");
    expect(missing.state).toBe("missing_contract");
    expect(missing.text).toBeNull();
    expect(missing.isZero).toBe(false);
    expect(missing.blocksNewEntry).toBe(true);
    expect(missing.blocksProtectiveExit).toBe(false);

    const wrongVersion = contract({ score: field() });
    wrongVersion.contractVersion = "data-quality-contract-v999";
    expect(isDataQualityContract(wrongVersion)).toBe(false);
    expect(presentQualityField(wrongVersion, "score").state).toBe(
      "invalid_contract",
    );

    const invalidState = contract({ score: field({ valueState: "invented" }) });
    expect(isDataQualityContract(invalidState)).toBe(false);

    const noHash = contract({ score: field() });
    noHash.contractHash = "";
    expect(isDataQualityContract(noHash)).toBe(false);

    const zeroWithUnknownState = contract({
      score: field({ value: 0, valueState: "unknown" }),
    });
    expect(isDataQualityContract(zeroWithUnknownState)).toBe(false);

    const missingField = presentQualityField(
      contract({ score: field() }),
      "adv",
    );
    expect(missingField.state).toBe("missing_field");
    expect(missingField.text).toBeNull();
  });

  it("La salida protectora nunca se bloquea por calidad", () => {
    const stale = presentQualityField(
      contract({
        score: field({
          value: null,
          valueState: "unknown",
          freshness: "stale",
          severity: "warning",
          blocking: { blocksNewEntry: true, blocksProtectiveExit: false },
        }),
      }),
      "score",
    );
    expect(stale.blocksNewEntry).toBe(true);
    expect(stale.blocksProtectiveExit).toBe(false);
    expect(stale.allowsProtectiveExit).toBe(true);
    expect(stale.freshnessLabel).toBe("Obsoleto");
  });

  it("resumen de contrato válido no muestra 0", () => {
    const summary = qualityContractSummary(contract({ score: field() }));
    expect(summary.state).toBe("available");
    expect(summary.text).not.toBe("0");
    expect(qualityContractSummary(null).state).toBe("missing_contract");
  });
});

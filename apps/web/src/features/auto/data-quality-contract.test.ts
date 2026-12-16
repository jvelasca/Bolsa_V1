import { describe, expect, it } from "vitest";
import {
  DEFAULT_QUALITY_POLICY,
  DataQualityContractError,
  buildMissingDataQualityContract,
  classifyFreshness,
  inferRawState,
  isDataQualityContract,
  presentQualityField,
  presentQualityValue,
  qualityContractHash,
  qualityContractSummary,
  qualityStateLabel,
  validateDataQualityContract,
  type DataQualityContractV1,
} from "./data-quality-contract";
import {
  loadDataQualityVectors,
  vectorContract,
} from "@/test/data-quality-vectors";

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

describe("data-quality-contract — paridad Python/TS por vectores compartidos", () => {
  it("los contratos válidos del fixture validan y su hash canónico coincide", () => {
    const vectors = loadDataQualityVectors();
    for (const { name, contract } of vectors.validContracts) {
      const validated = validateDataQualityContract(contract);
      expect(validated, name).toEqual(contract);
      expect(
        qualityContractHash(contract as unknown as Record<string, unknown>),
        name,
      ).toBe(contract.contractHash);
      expect(isDataQualityContract(contract), name).toBe(true);
    }
  });

  it("un hash independiente del orden de claves y de números equivalentes", () => {
    const contract = vectorContract(
      "all-states-zero-null-empty-unknown-not-evaluated-unavailable-stale",
    );
    const reordered = Object.fromEntries(
      Object.entries(contract).reverse(),
    ) as unknown as DataQualityContractV1;
    expect(
      qualityContractHash(reordered as unknown as Record<string, unknown>),
    ).toBe(contract.contractHash);

    const numeric = vectorContract("numeric-canonicalization");
    expect(numeric.fields.intAsFloat?.value).toBe(300);
    expect(qualityContractHash(JSON.parse(JSON.stringify(numeric)))).toBe(
      numeric.contractHash,
    );
  });

  it("los contratos manipulados del fixture se rechazan con el error esperado", () => {
    const vectors = loadDataQualityVectors();
    for (const { name, contract, expectedError } of vectors.tamperedContracts) {
      expect(isDataQualityContract(contract), name).toBe(false);
      expect(() => validateDataQualityContract(contract), name).toThrowError(
        DataQualityContractError,
      );
      try {
        validateDataQualityContract(contract);
        throw new Error(`no lanzó: ${name}`);
      } catch (error) {
        expect(error, name).toBeInstanceOf(DataQualityContractError);
        expect((error as Error).message, name).toBe(expectedError);
      }
      expect(presentQualityField(contract, "score").state, name).toBe(
        "invalid_contract",
      );
      expect(qualityContractSummary(contract).state, name).toBe(
        "invalid_contract",
      );
    }
  });

  it("los contratos de ausencia fail-closed coinciden con el builder Python", () => {
    const vectors = loadDataQualityVectors();
    for (const { name, input, contract } of vectors.missingContracts) {
      const built = buildMissingDataQualityContract({
        source: input.source,
        reason: input.reason,
        valueState: input.valueState as never,
        freshness: input.freshness as never,
      });
      expect(built, name).toEqual(contract);
      expect(
        qualityContractHash(built as unknown as Record<string, unknown>),
        name,
      ).toBe(contract.contractHash);
    }
  });

  it("la política de frescura y umbrales TS coincide con la clasificación Python", () => {
    const vectors = loadDataQualityVectors();
    for (const caseData of vectors.freshnessCases) {
      const result = classifyFreshness(caseData.observedAt, {
        now: caseData.now,
        maxAgeSeconds: caseData.maxAgeSeconds,
        dimension: caseData.dimension,
      });
      expect(result.state, caseData.name).toBe(caseData.expectedState);
      expect(result.reason, caseData.name).toBe(caseData.expectedReason);
    }
    const fixture = vectorContract(
      "all-states-zero-null-empty-unknown-not-evaluated-unavailable-stale",
    );
    expect(fixture.policy.thresholds).toEqual(
      DEFAULT_QUALITY_POLICY.thresholds,
    );
    expect(fixture.policy.policyVersion).toBe(
      DEFAULT_QUALITY_POLICY.policyVersion,
    );
  });
});

describe("data-quality-contract UI helper", () => {
  it("presenta 0 como cero real disponible y cada ausencia con salida propia", () => {
    const contract = vectorContract(
      "all-states-zero-null-empty-unknown-not-evaluated-unavailable-stale",
    );
    const zero = presentQualityField(contract, "zero");
    expect(zero.state).toBe("available");
    expect(zero.text).toBe("0");
    expect(zero.isZero).toBe(true);
    expect(zero.blocksNewEntry).toBe(false);
    expect(zero.label).toBe("Disponible");

    const cases: Array<[string, string]> = [
      ["null", "null"],
      ["emptyString", "empty"],
      ["unknown", "unknown"],
      ["notEvaluated", "not_evaluated"],
      ["unavailable", "unavailable"],
    ];
    const outputs = new Set<string>();
    for (const [field, state] of cases) {
      const presented = presentQualityField(contract, field);
      expect(presented.state).toBe(state);
      expect(presented.text).toBe(qualityStateLabel(state as never));
      expect(presented.text).not.toBe("0");
      expect(presented.isZero).toBe(false);
      expect(presented.blocksNewEntry).toBe(true);
      expect(presented.blocksProtectiveExit).toBe(false);
      expect(presented.allowsProtectiveExit).toBe(true);
      outputs.add(presented.text!);
    }
    expect(outputs.size).toBe(cases.length);
  });

  it("stale es obsoleto y bloquea apertura sin bloquear salida protectora", () => {
    const contract = vectorContract(
      "all-states-zero-null-empty-unknown-not-evaluated-unavailable-stale",
    );
    const stale = presentQualityField(contract, "stale");
    expect(stale.state).toBe("available");
    expect(stale.text).toBe("12.5");
    expect(stale.freshness).toBe("stale");
    expect(stale.freshnessLabel).toBe("Obsoleto");
    expect(stale.blocksNewEntry).toBe(true);
    expect(stale.blocksProtectiveExit).toBe(false);
    expect(stale.allowsProtectiveExit).toBe(true);
  });

  it("no rellena ausencias con 0 en presentación directa y available es fail-closed por defecto", () => {
    for (const raw of [null, undefined, ""]) {
      const presented = presentQualityValue(raw, { state: inferRawState(raw) });
      expect(presented.text).not.toBe("0");
      expect(presented.isZero).toBe(false);
      expect(presented.blocksNewEntry).toBe(true);
    }
    const zero = presentQualityValue(0);
    expect(zero.text).toBe("0");
    expect(zero.isZero).toBe(true);
    expect(zero.blocksNewEntry).toBe(true);
    expect(
      presentQualityValue(0, { blocksNewEntry: false }).blocksNewEntry,
    ).toBe(false);
  });

  it("contrato ausente, versión desconocida, estado inválido o hash manipulado fallan cerrado", () => {
    const missing = presentQualityField(undefined, "score");
    expect(missing.state).toBe("missing_contract");
    expect(missing.text).toBeNull();
    expect(missing.isZero).toBe(false);
    expect(missing.blocksNewEntry).toBe(true);
    expect(missing.blocksProtectiveExit).toBe(false);

    const valid = clone(
      vectorContract(
        "all-states-zero-null-empty-unknown-not-evaluated-unavailable-stale",
      ),
    );
    valid.contractVersion = "data-quality-contract-v999";
    expect(isDataQualityContract(valid)).toBe(false);
    expect(presentQualityField(valid, "zero").state).toBe("invalid_contract");
    expect(qualityContractSummary(valid).state).toBe("invalid_contract");

    const invalidState = clone(valid);
    invalidState.contractVersion = "data-quality-contract-v1";
    invalidState.fields.zero.valueState = "invented" as never;
    expect(isDataQualityContract(invalidState)).toBe(false);

    const noHash = clone(valid);
    noHash.contractVersion = "data-quality-contract-v1";
    noHash.contractHash = "";
    expect(isDataQualityContract(noHash)).toBe(false);

    const tampered = clone(
      vectorContract(
        "all-states-zero-null-empty-unknown-not-evaluated-unavailable-stale",
      ),
    );
    tampered.fields.zero.value = 99;
    expect(isDataQualityContract(tampered)).toBe(false);
    expect(presentQualityField(tampered, "zero").state).toBe(
      "invalid_contract",
    );

    const missingField = presentQualityField(
      vectorContract(
        "all-states-zero-null-empty-unknown-not-evaluated-unavailable-stale",
      ),
      "adv",
    );
    expect(missingField.state).toBe("missing_field");
    expect(missingField.text).toBeNull();
  });

  it("resumen de contrato válido no muestra 0", () => {
    const summary = qualityContractSummary(
      vectorContract(
        "all-states-zero-null-empty-unknown-not-evaluated-unavailable-stale",
      ),
    );
    expect(summary.state).toBe("available");
    expect(summary.text).not.toContain("0");
    expect(summary.blocksNewEntry).toBe(true);
    expect(summary.blocksProtectiveExit).toBe(false);
    expect(qualityContractSummary(null).state).toBe("missing_contract");
  });
});

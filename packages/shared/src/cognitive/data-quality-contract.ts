/**
 * A-02 / A-09 — tipos compartidos del contrato de calidad versionado.
 *
 * Debe coincidir con `packages/py/analytics/src/bolsa_analytics/cognitive/
 * data_quality_contract.py`: mismas versiones, estados, política y forma. La
 * validación de integridad/coherencia y el hash canónico viven en
 * `apps/web/src/features/auto/data-quality-contract.ts` (paridad por vectores).
 */

export const DATA_QUALITY_CONTRACT_VERSION =
  "data-quality-contract-v1" as const;
export const DATA_QUALITY_POLICY_VERSION = "data-quality-policy-v1" as const;

export const VALUE_STATES = [
  "available",
  "null",
  "empty",
  "unknown",
  "not_evaluated",
  "unavailable",
] as const;

export const FRESHNESS_STATES = [
  "fresh",
  "stale",
  "unknown",
  "not_measured",
] as const;

export const SEVERITY_LEVELS = [
  "ok",
  "info",
  "warning",
  "error",
  "critical",
] as const;

export type ValueState = (typeof VALUE_STATES)[number];
export type FreshnessState = (typeof FRESHNESS_STATES)[number];
export type SeverityLevel = (typeof SEVERITY_LEVELS)[number];

export type DataQualityBlockingV1 = {
  blocksNewEntry: boolean;
  blocksProtectiveExit: false;
};

export type DataQualityFieldProvenanceV1 = {
  source: string;
  version: string;
  observedAt: string | null;
};

export type DataQualityFieldV1 = {
  field: string;
  value: unknown;
  valueState: ValueState;
  freshness: FreshnessState;
  severity: SeverityLevel;
  blocking: DataQualityBlockingV1;
  allowsProtectiveExit: true;
  provenance: DataQualityFieldProvenanceV1;
  reason: string | null;
};

export type DataQualityPolicyV1 = {
  policyVersion: string;
  thresholds: Record<string, number | null>;
};

export type DataQualitySummaryV1 = {
  fieldCount: number;
  valueStates: Record<string, number>;
  freshnessStates: Record<string, number>;
  severity: SeverityLevel;
  blocksNewEntry: boolean;
  blocksProtectiveExit: false;
  allowsProtectiveExit: true;
};

export type DataQualityContractV1 = {
  contractVersion: string;
  policyVersion: string;
  asOf: string | null;
  provenance: { source: string; version: string; [key: string]: unknown };
  policy: DataQualityPolicyV1;
  fields: Record<string, DataQualityFieldV1>;
  summary: DataQualitySummaryV1;
  contractHash: string;
};

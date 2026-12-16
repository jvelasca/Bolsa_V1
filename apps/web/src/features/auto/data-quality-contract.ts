/**
 * A-02 / A-09 — presentación del contrato de calidad versionado en la UI.
 *
 * Debe coincidir con `packages/py/analytics/src/bolsa_analytics/cognitive/
 * data_quality_contract.py`: misma versión de contrato, política, estados y reglas.
 *
 * Invariantes:
 * - `0` es un valor `available` real: se muestra como cero, nunca como ausencia.
 * - `null`, `""`, `unknown`, `not_evaluated`, `unavailable` tienen salida propia.
 * - Un contrato ausente/inválido/versión desconocida NO se rellena con 0.
 * - La UI no decide bloqueos: pinta los del contrato; la salida protectora nunca
 *   se bloquea por calidad.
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

export type ValueState = (typeof VALUE_STATES)[number];
export type FreshnessState = (typeof FRESHNESS_STATES)[number];

export type QualityFieldDto = {
  field: string;
  value: unknown;
  valueState: ValueState;
  freshness: FreshnessState;
  severity: string;
  blocking: { blocksNewEntry: boolean; blocksProtectiveExit: boolean };
  allowsProtectiveExit: boolean;
  provenance: {
    source: string;
    version: string;
    observedAt: string | null;
  };
  reason: string | null;
};

export type DataQualityContractDto = {
  contractVersion: string;
  policyVersion: string;
  asOf: string | null;
  provenance: { source: string; version: string; [key: string]: unknown };
  policy: {
    policyVersion: string;
    thresholds: Record<string, number | null>;
  };
  fields: Record<string, QualityFieldDto>;
  summary: {
    fieldCount: number;
    valueStates: Record<string, number>;
    freshnessStates: Record<string, number>;
    severity: string;
    blocksNewEntry: boolean;
    blocksProtectiveExit: false;
    allowsProtectiveExit: true;
  };
  contractHash: string;
};

export type QualityPresentation = {
  /** Estado explícito mostrado (incluye estados de contrato para fallar cerrado). */
  state: ValueState | "missing_contract" | "invalid_contract" | "missing_field";
  label: string;
  /** Texto listo para pintar; nunca colapsa ausencia a "0". */
  text: string | null;
  /** true SOLO si el valor representado es el número real 0 disponible. */
  isZero: boolean;
  freshness: FreshnessState | null;
  freshnessLabel: string | null;
  blocksNewEntry: boolean;
  blocksProtectiveExit: false;
  allowsProtectiveExit: true;
  reason: string | null;
};

const VALUE_STATE_LABELS: Record<
  ValueState | "missing_contract" | "invalid_contract" | "missing_field",
  string
> = {
  available: "Disponible",
  null: "Nulo (sin valor)",
  empty: "Vacío",
  unknown: "Desconocido",
  not_evaluated: "No evaluado",
  unavailable: "No disponible",
  missing_contract: "Sin contrato de calidad",
  invalid_contract: "Contrato de calidad inválido",
  missing_field: "Campo de calidad ausente",
};

const FRESHNESS_LABELS: Record<FreshnessState, string> = {
  fresh: "Fresco",
  stale: "Obsoleto",
  unknown: "Frescura desconocida",
  not_measured: "Frescura no medida",
};

export function qualityStateLabel(
  state: ValueState | "missing_contract" | "invalid_contract" | "missing_field",
): string {
  return VALUE_STATE_LABELS[state];
}

export function freshnessStateLabel(state: FreshnessState): string {
  return FRESHNESS_LABELS[state];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function isValueState(value: unknown): value is ValueState {
  return (
    typeof value === "string" &&
    (VALUE_STATES as readonly string[]).includes(value)
  );
}

export function isFreshnessState(value: unknown): value is FreshnessState {
  return (
    typeof value === "string" &&
    (FRESHNESS_STATES as readonly string[]).includes(value)
  );
}

export function isDataQualityContract(
  raw: unknown,
): raw is DataQualityContractDto {
  if (!isRecord(raw)) return false;
  if (raw.contractVersion !== DATA_QUALITY_CONTRACT_VERSION) return false;
  if (raw.policyVersion !== DATA_QUALITY_POLICY_VERSION) return false;
  if (!isRecord(raw.fields)) return false;
  if (!isRecord(raw.summary)) return false;
  if (typeof raw.contractHash !== "string" || raw.contractHash.length === 0) {
    return false;
  }
  for (const field of Object.values(raw.fields)) {
    if (!isRecord(field)) return false;
    if (!isValueState(field.valueState)) return false;
    if (!isFreshnessState(field.freshness)) return false;
    if (!isRecord(field.blocking)) return false;
    if (field.blocking.blocksProtectiveExit !== false) return false;
    if (field.allowsProtectiveExit !== true) return false;
    if (field.valueState === "available") {
      if (
        field.value === null ||
        field.value === undefined ||
        field.value === ""
      ) {
        return false;
      }
      if (typeof field.value === "number" && !Number.isFinite(field.value)) {
        return false;
      }
    } else if (
      field.value !== null &&
      field.value !== "" &&
      field.value !== undefined
    ) {
      // Un estado ausente no puede llevar un 0 u otro valor.
      return false;
    }
  }
  return true;
}

function invalidPresentation(
  state: "missing_contract" | "invalid_contract" | "missing_field",
  reason: string | null,
): QualityPresentation {
  return {
    state,
    label: qualityStateLabel(state),
    text: null,
    isZero: false,
    freshness: null,
    freshnessLabel: null,
    blocksNewEntry: true,
    blocksProtectiveExit: false,
    allowsProtectiveExit: true,
    reason,
  };
}

function valueText(value: unknown): string | null {
  if (typeof value === "number") {
    if (!Number.isFinite(value)) return null;
    return Object.is(value, -0) ? "0" : String(value);
  }
  if (typeof value === "string") {
    return value === "" ? null : value;
  }
  if (typeof value === "boolean") return value ? "true" : "false";
  return null;
}

export function presentQualityField(
  contract: unknown,
  fieldName: string,
): QualityPresentation {
  if (contract == null) {
    return invalidPresentation(
      "missing_contract",
      "decision_without_data_quality",
    );
  }
  if (!isDataQualityContract(contract)) {
    return invalidPresentation(
      "invalid_contract",
      "contract_version_or_shape_invalid",
    );
  }
  const field = contract.fields[fieldName];
  if (!field) {
    return invalidPresentation(
      "missing_field",
      `quality_field_missing:${fieldName}`,
    );
  }
  const state = field.valueState;
  const blocksNewEntry = field.blocking.blocksNewEntry;
  if (state === "available") {
    const numeric =
      typeof field.value === "number" && Number.isFinite(field.value);
    const isZero = numeric && field.value === 0;
    return {
      state,
      label: qualityStateLabel(state),
      text: valueText(field.value),
      isZero,
      freshness: field.freshness,
      freshnessLabel: freshnessStateLabel(field.freshness),
      blocksNewEntry,
      blocksProtectiveExit: false,
      allowsProtectiveExit: true,
      reason: field.reason,
    };
  }
  // Estados ausentes: su salida es el estado propio, jamás "0".
  const label = qualityStateLabel(state);
  return {
    state,
    label,
    text: label,
    isZero: false,
    freshness: field.freshness,
    freshnessLabel: freshnessStateLabel(field.freshness),
    blocksNewEntry,
    blocksProtectiveExit: false,
    allowsProtectiveExit: true,
    reason: field.reason,
  };
}

export function presentQualityValue(
  rawValue: unknown,
  options?: {
    state?: ValueState | null;
    freshness?: FreshnessState | null;
    blocksNewEntry?: boolean;
    reason?: string | null;
  },
): QualityPresentation {
  const state = options?.state ?? inferRawState(rawValue);
  const freshness = options?.freshness ?? null;
  const freshnessLabel = freshness ? freshnessStateLabel(freshness) : null;
  if (state === "available") {
    const isZero = typeof rawValue === "number" && rawValue === 0;
    const text = valueText(rawValue);
    if (text === null) {
      return invalidPresentation("invalid_contract", "available_without_value");
    }
    return {
      state,
      label: qualityStateLabel(state),
      text,
      isZero,
      freshness,
      freshnessLabel,
      blocksNewEntry: options?.blocksNewEntry ?? false,
      blocksProtectiveExit: false,
      allowsProtectiveExit: true,
      reason: options?.reason ?? null,
    };
  }
  const label = qualityStateLabel(state);
  return {
    state,
    label,
    text: label,
    isZero: false,
    freshness,
    freshnessLabel,
    blocksNewEntry: options?.blocksNewEntry ?? true,
    blocksProtectiveExit: false,
    allowsProtectiveExit: true,
    reason: options?.reason ?? null,
  };
}

export function inferRawState(rawValue: unknown): ValueState {
  if (rawValue === null || rawValue === undefined) return "null";
  if (rawValue === "") return "empty";
  if (typeof rawValue === "number" && !Number.isFinite(rawValue))
    return "unavailable";
  return "available";
}

export function qualityContractSummary(contract: unknown): QualityPresentation {
  if (contract == null) {
    return invalidPresentation(
      "missing_contract",
      "decision_without_data_quality",
    );
  }
  if (!isDataQualityContract(contract)) {
    return invalidPresentation(
      "invalid_contract",
      "contract_version_or_shape_invalid",
    );
  }
  const summary = contract.summary;
  return {
    state: "available",
    label: qualityStateLabel("available"),
    text: `${summary.severity} · ${summary.blocksNewEntry ? "bloquea apertura" : "sin bloqueo de apertura"}`,
    isZero: false,
    freshness: null,
    freshnessLabel: null,
    blocksNewEntry: summary.blocksNewEntry,
    blocksProtectiveExit: false,
    allowsProtectiveExit: true,
    reason: null,
  };
}

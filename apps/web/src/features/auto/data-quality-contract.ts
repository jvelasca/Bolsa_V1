/**
 * A-02 / A-09 — contrato de calidad versionado en la UI.
 *
 * Debe coincidir con `packages/py/analytics/src/bolsa_analytics/cognitive/
 * data_quality_contract.py`: mismas versiones, política, estados, reglas
 * derivadas y hash canónico SHA-256. La paridad se verifica con los vectores
 * compartidos de `tests/fixtures/data-quality/vectors.json`.
 *
 * Invariantes:
 * - `0` es un valor `available` real: se muestra como cero, nunca como ausencia.
 * - `null`, `""`, `unknown`, `not_evaluated`, `unavailable` tienen salida propia.
 * - Un contrato ausente/inválido/versión desconocida NO se rellena con 0.
 * - Un contrato manipulado se rechaza aunque su forma sea válida y su hash se
 *   haya recalculado: severidad, bloqueo, contadores, resumen y política se
 *   recomputan y comparan.
 * - La UI no decide bloqueos: pinta los del contrato; la salida protectora nunca
 *   se bloquea por calidad.
 */

import {
  DATA_QUALITY_CONTRACT_VERSION,
  DATA_QUALITY_POLICY_VERSION,
  FRESHNESS_STATES,
  SEVERITY_LEVELS,
  VALUE_STATES,
  type DataQualityContractV1,
  type DataQualityFieldV1,
  type DataQualityPolicyV1,
  type DataQualitySummaryV1,
  type FreshnessState,
  type SeverityLevel,
  type ValueState,
} from "@bolsa/shared";

export {
  DATA_QUALITY_CONTRACT_VERSION,
  DATA_QUALITY_POLICY_VERSION,
  FRESHNESS_STATES,
  SEVERITY_LEVELS,
  VALUE_STATES,
};
export type {
  DataQualityContractV1,
  DataQualityFieldV1,
  DataQualityPolicyV1,
  DataQualitySummaryV1,
  FreshnessState,
  SeverityLevel,
  ValueState,
};

export type QualityFieldDto = DataQualityFieldV1;
export type DataQualityContractDto = DataQualityContractV1;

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

export class DataQualityContractError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "DataQualityContractError";
  }
}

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

function isSeverityLevel(value: unknown): value is SeverityLevel {
  return (
    typeof value === "string" &&
    (SEVERITY_LEVELS as readonly string[]).includes(value)
  );
}

const SEVERITY_PRIORITY: Record<SeverityLevel, number> = {
  ok: 0,
  info: 1,
  warning: 2,
  error: 3,
  critical: 4,
};

const POLICY_THRESHOLD_KEYS = [
  "market_data",
  "atr",
  "quote",
  "volume",
] as const;

export const DEFAULT_QUALITY_POLICY: DataQualityPolicyV1 = {
  policyVersion: DATA_QUALITY_POLICY_VERSION,
  thresholds: {
    market_data: 300,
    atr: 3600,
    quote: 60,
    volume: 3600,
  },
};

function cloneDefaultPolicy(): DataQualityPolicyV1 {
  return {
    policyVersion: DEFAULT_QUALITY_POLICY.policyVersion,
    thresholds: { ...DEFAULT_QUALITY_POLICY.thresholds },
  };
}

export function qualitySeverityAndBlocking(
  valueState: ValueState,
  freshness: FreshnessState,
): { severity: SeverityLevel; blocksNewEntry: boolean } {
  if (valueState === "unavailable") {
    return { severity: "error", blocksNewEntry: true };
  }
  if (valueState !== "available") {
    return { severity: "warning", blocksNewEntry: true };
  }
  if (freshness === "fresh") {
    return { severity: "ok", blocksNewEntry: false };
  }
  return { severity: "warning", blocksNewEntry: true };
}

function parseInstant(value: unknown): number | null {
  if (value === null || value === undefined || typeof value === "boolean") {
    return null;
  }
  if (typeof value === "number") {
    return Number.isFinite(value) ? value : null;
  }
  if (typeof value === "string" && value.trim()) {
    let text = value.trim();
    if (text.endsWith("Z") || text.endsWith("z")) {
      text = `${text.slice(0, -1)}+00:00`;
    }
    // Python exige datetime con zona horaria: una fecha/hora sin offset no es válida.
    if (!/[+-]\d{2}:?\d{2}$/.test(text)) return null;
    if (!/[T ]\d{2}:\d{2}/.test(text)) return null;
    const parsed = Date.parse(text.replace(" ", "T"));
    return Number.isNaN(parsed) ? null : parsed / 1000;
  }
  return null;
}

function thresholdFor(
  policy: DataQualityPolicyV1,
  dimension: string | null | undefined,
): number | null {
  if (dimension === null || dimension === undefined) return null;
  const thresholds = policy.thresholds;
  if (!Object.prototype.hasOwnProperty.call(thresholds, dimension)) return null;
  const value = thresholds[dimension];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function classifyFreshness(
  observedAt: unknown,
  options: {
    now: unknown;
    maxAgeSeconds?: number | null;
    dimension?: string | null;
    policy?: DataQualityPolicyV1;
  },
): { state: FreshnessState; reason: string | null } {
  const policy = options.policy ?? DEFAULT_QUALITY_POLICY;
  if (observedAt === null || observedAt === undefined) {
    return { state: "not_measured", reason: "observation_missing" };
  }
  const threshold =
    options.maxAgeSeconds !== undefined && options.maxAgeSeconds !== null
      ? options.maxAgeSeconds
      : thresholdFor(policy, options.dimension);
  if (threshold === null) {
    return { state: "not_measured", reason: "threshold_not_measured" };
  }
  const instant = parseInstant(observedAt);
  if (instant === null) {
    return { state: "unknown", reason: "timestamp_invalid" };
  }
  const nowInstant = parseInstant(options.now);
  if (nowInstant === null) {
    return { state: "unknown", reason: "now_invalid" };
  }
  const age = nowInstant - instant;
  if (age < 0) {
    return { state: "unknown", reason: "timestamp_in_future" };
  }
  if (age <= threshold) {
    return { state: "fresh", reason: null };
  }
  return {
    state: "stale",
    reason: `age_exceeds_threshold:${age.toFixed(6)}>${threshold.toFixed(6)}`,
  };
}

// ---------------------------------------------------------------------------
// Serialización canónica y SHA-256 (paridad Python/TS)
// ---------------------------------------------------------------------------

function compareCodePoints(a: string, b: string): number {
  let ia = 0;
  let ib = 0;
  while (ia < a.length && ib < b.length) {
    const ca = a.codePointAt(ia);
    const cb = b.codePointAt(ib);
    if (ca === undefined || cb === undefined) break;
    if (ca !== cb) return ca < cb ? -1 : 1;
    ia += ca > 0xffff ? 2 : 1;
    ib += cb > 0xffff ? 2 : 1;
  }
  if (ia < a.length) return 1;
  if (ib < b.length) return -1;
  return 0;
}

function canonicalNumber(value: number): string {
  if (!Number.isFinite(value)) {
    throw new DataQualityContractError("data_quality_non_finite_number");
  }
  if (value === 0) return "0e0";
  const raw = value.toExponential(16);
  const [mantissaRaw, exponentRaw] = raw.split("e");
  let sign = "";
  let mantissa = mantissaRaw ?? "";
  if (mantissa.startsWith("-")) {
    sign = "-";
    mantissa = mantissa.slice(1);
  }
  mantissa = mantissa.replace(/0+$/, "");
  if (mantissa.endsWith(".")) mantissa = mantissa.slice(0, -1);
  return `${sign}${mantissa}e${Number(exponentRaw)}`;
}

function canonicalValue(value: unknown): string {
  if (value === null) return "null";
  if (typeof value === "boolean") return value ? "true" : "false";
  if (typeof value === "number") return canonicalNumber(value);
  if (typeof value === "string") return JSON.stringify(value);
  if (Array.isArray(value)) {
    return `[${value.map((item) => canonicalValue(item)).join(",")}]`;
  }
  if (value === undefined) {
    throw new DataQualityContractError("data_quality_value_missing");
  }
  if (isRecord(value)) {
    const keys = Object.keys(value).sort(compareCodePoints);
    return `{${keys
      .map((key) => `${JSON.stringify(key)}:${canonicalValue(value[key])}`)
      .join(",")}}`;
  }
  return canonicalValue(String(value));
}

const SHA256_K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1,
  0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
  0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
  0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
  0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
  0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
  0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
  0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
  0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

function rotr(value: number, bits: number): number {
  return (value >>> bits) | (value << (32 - bits));
}

function sha256Hex(input: string): string {
  const bytes = new TextEncoder().encode(input);
  const bitLength = bytes.length * 8;
  const paddedLength = Math.ceil((bytes.length + 9) / 64) * 64;
  const buffer = new Uint8Array(paddedLength);
  buffer.set(bytes);
  buffer[bytes.length] = 0x80;
  const view = new DataView(buffer.buffer);
  const highBits = Math.floor(bitLength / 0x100000000);
  const lowBits = bitLength >>> 0;
  view.setUint32(paddedLength - 8, highBits, false);
  view.setUint32(paddedLength - 4, lowBits, false);

  let h0 = 0x6a09e667;
  let h1 = 0xbb67ae85;
  let h2 = 0x3c6ef372;
  let h3 = 0xa54ff53a;
  let h4 = 0x510e527f;
  let h5 = 0x9b05688c;
  let h6 = 0x1f83d9ab;
  let h7 = 0x5be0cd19;
  const w = new Uint32Array(64);

  for (let offset = 0; offset < paddedLength; offset += 64) {
    for (let i = 0; i < 16; i += 1) {
      w[i] = view.getUint32(offset + i * 4, false);
    }
    for (let i = 16; i < 64; i += 1) {
      const s0 =
        rotr(w[i - 15]!, 7) ^ rotr(w[i - 15]!, 18) ^ (w[i - 15]! >>> 3);
      const s1 = rotr(w[i - 2]!, 17) ^ rotr(w[i - 2]!, 19) ^ (w[i - 2]! >>> 10);
      w[i] = (w[i - 16]! + s0 + w[i - 7]! + s1) >>> 0;
    }
    let a = h0;
    let b = h1;
    let c = h2;
    let d = h3;
    let e = h4;
    let f = h5;
    let g = h6;
    let h = h7;
    for (let i = 0; i < 64; i += 1) {
      const s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const temp1 = (h + s1 + ch + SHA256_K[i]! + w[i]!) >>> 0;
      const s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const temp2 = (s0 + maj) >>> 0;
      h = g;
      g = f;
      f = e;
      e = (d + temp1) >>> 0;
      d = c;
      c = b;
      b = a;
      a = (temp1 + temp2) >>> 0;
    }
    h0 = (h0 + a) >>> 0;
    h1 = (h1 + b) >>> 0;
    h2 = (h2 + c) >>> 0;
    h3 = (h3 + d) >>> 0;
    h4 = (h4 + e) >>> 0;
    h5 = (h5 + f) >>> 0;
    h6 = (h6 + g) >>> 0;
    h7 = (h7 + h) >>> 0;
  }

  return [h0, h1, h2, h3, h4, h5, h6, h7]
    .map((part) => (part >>> 0).toString(16).padStart(8, "0"))
    .join("");
}

export function canonicalJson(value: unknown): string {
  return canonicalValue(value);
}

export function qualityContractHash(payload: Record<string, unknown>): string {
  const body: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(payload)) {
    if (key !== "contractHash") body[key] = value;
  }
  return `sha256:${sha256Hex(canonicalJson(body))}`;
}

// ---------------------------------------------------------------------------
// Validación estricta (forma + derivados + hash)
// ---------------------------------------------------------------------------

function hasOwn(record: Record<string, unknown>, key: string): boolean {
  return Object.prototype.hasOwnProperty.call(record, key);
}

function validateValueForState(
  field: Record<string, unknown>,
  valueState: ValueState,
): void {
  const hasValue = hasOwn(field, "value");
  const value = field.value;
  if (valueState === "available") {
    if (!hasValue || value === null || value === undefined) {
      throw new DataQualityContractError(
        "data_quality_available_requires_value",
      );
    }
    if (typeof value === "boolean") {
      throw new DataQualityContractError("data_quality_value_bool_not_allowed");
    }
    if (typeof value === "number") {
      if (!Number.isFinite(value)) {
        throw new DataQualityContractError("data_quality_value_non_finite");
      }
      return;
    }
    if (typeof value === "string") {
      if (value === "") {
        throw new DataQualityContractError(
          "data_quality_empty_cannot_be_available",
        );
      }
      return;
    }
    throw new DataQualityContractError(
      "data_quality_available_value_type_invalid",
    );
  }
  if (valueState === "null") {
    if (hasValue && value !== null && value !== undefined) {
      throw new DataQualityContractError(
        "data_quality_null_value_must_be_none",
      );
    }
    return;
  }
  if (valueState === "empty") {
    const isEmptyValue =
      hasValue &&
      (value === "" ||
        (Array.isArray(value) && value.length === 0) ||
        (isRecord(value) && Object.keys(value).length === 0));
    if (!isEmptyValue) {
      throw new DataQualityContractError(
        "data_quality_empty_value_inconsistent",
      );
    }
    return;
  }
  if (hasValue && value !== null && value !== undefined) {
    throw new DataQualityContractError(
      `data_quality_${valueState}_must_not_carry_value`,
    );
  }
}

function pythonRepr(value: unknown): string {
  if (value === null || value === undefined) return "None";
  if (value === true) return "True";
  if (value === false) return "False";
  if (typeof value === "string") {
    return `'${value.replace(/\\/g, "\\\\").replace(/'/g, "\\'")}'`;
  }
  if (typeof value === "number") return String(value);
  return JSON.stringify(value);
}

function validatePolicyBlock(raw: Record<string, unknown>): void {
  const policy = raw.policy;
  if (!isRecord(policy)) {
    throw new DataQualityContractError("data_quality_policy_missing");
  }
  if (policy.policyVersion !== raw.policyVersion) {
    throw new DataQualityContractError("data_quality_policy_version_mismatch");
  }
  const thresholds = policy.thresholds;
  if (
    !isRecord(thresholds) ||
    Object.keys(thresholds).length !== POLICY_THRESHOLD_KEYS.length ||
    !POLICY_THRESHOLD_KEYS.every((key) => hasOwn(thresholds, key))
  ) {
    throw new DataQualityContractError(
      "data_quality_policy_thresholds_invalid",
    );
  }
  for (const key of POLICY_THRESHOLD_KEYS) {
    const value = thresholds[key];
    if (value === null) continue;
    if (
      typeof value === "boolean" ||
      typeof value !== "number" ||
      !Number.isFinite(value) ||
      value < 0
    ) {
      throw new DataQualityContractError(
        `data_quality_policy_threshold_invalid:${key}`,
      );
    }
  }
  const policyKeys = Object.keys(policy).sort(compareCodePoints);
  if (
    policyKeys.length !== 2 ||
    policyKeys[0] !== "policyVersion" ||
    policyKeys[1] !== "thresholds"
  ) {
    throw new DataQualityContractError("data_quality_policy_incoherent");
  }
}

function exactCountsMatch(
  actual: unknown,
  expected: Record<string, number>,
  errorCode: string,
): void {
  if (!isRecord(actual)) {
    throw new DataQualityContractError(errorCode);
  }
  const actualKeys = Object.keys(actual).sort(compareCodePoints);
  const expectedKeys = Object.keys(expected).sort(compareCodePoints);
  if (
    actualKeys.length !== expectedKeys.length ||
    actualKeys.some((key, index) => key !== expectedKeys[index])
  ) {
    throw new DataQualityContractError(errorCode);
  }
  for (const key of expectedKeys) {
    if (actual[key] !== expected[key]) {
      throw new DataQualityContractError(errorCode);
    }
  }
}

export function validateDataQualityContract(
  raw: unknown,
): DataQualityContractV1 {
  if (!isRecord(raw)) {
    throw new DataQualityContractError("data_quality_contract_missing");
  }
  if (raw.contractVersion !== DATA_QUALITY_CONTRACT_VERSION) {
    throw new DataQualityContractError(
      `data_quality_contract_version_unknown:${pythonRepr(raw.contractVersion)}`,
    );
  }
  if (raw.policyVersion !== DATA_QUALITY_POLICY_VERSION) {
    throw new DataQualityContractError(
      `data_quality_policy_version_unknown:${pythonRepr(raw.policyVersion)}`,
    );
  }
  validatePolicyBlock(raw);
  const fields = raw.fields;
  if (!isRecord(fields)) {
    throw new DataQualityContractError("data_quality_fields_missing");
  }
  const expectedValueCounts: Record<string, number> = Object.fromEntries(
    VALUE_STATES.map((state) => [state, 0]),
  );
  const expectedFreshnessCounts: Record<string, number> = Object.fromEntries(
    FRESHNESS_STATES.map((state) => [state, 0]),
  );
  let worstSeverity: SeverityLevel = "ok";
  let blocksNewEntry = false;

  for (const [name, fieldRaw] of Object.entries(fields)) {
    if (!isRecord(fieldRaw)) {
      throw new DataQualityContractError(`data_quality_field_invalid:${name}`);
    }
    if (hasOwn(fieldRaw, "field") && fieldRaw.field !== name) {
      throw new DataQualityContractError(
        `data_quality_field_name_mismatch:${name}`,
      );
    }
    const valueStateRaw = fieldRaw.valueState;
    if (!isValueState(valueStateRaw)) {
      throw new DataQualityContractError(
        `data_quality_value_state_invalid:${name}`,
      );
    }
    const freshnessRaw = fieldRaw.freshness;
    if (!isFreshnessState(freshnessRaw)) {
      throw new DataQualityContractError(
        `data_quality_freshness_invalid:${name}`,
      );
    }
    if (!isSeverityLevel(fieldRaw.severity)) {
      throw new DataQualityContractError(
        `data_quality_severity_invalid:${name}`,
      );
    }
    validateValueForState(fieldRaw, valueStateRaw);
    const derived = qualitySeverityAndBlocking(valueStateRaw, freshnessRaw);
    if (fieldRaw.severity !== derived.severity) {
      throw new DataQualityContractError(
        `data_quality_severity_mismatch:${name}`,
      );
    }
    const blocking = fieldRaw.blocking;
    if (!isRecord(blocking)) {
      throw new DataQualityContractError(
        `data_quality_blocking_missing:${name}`,
      );
    }
    if (blocking.blocksNewEntry !== derived.blocksNewEntry) {
      throw new DataQualityContractError(
        `data_quality_blocks_entry_mismatch:${name}`,
      );
    }
    if (blocking.blocksProtectiveExit !== false) {
      throw new DataQualityContractError(
        `data_quality_blocks_protective_exit_forbidden:${name}`,
      );
    }
    if (fieldRaw.allowsProtectiveExit !== true) {
      throw new DataQualityContractError(
        `data_quality_allows_protective_exit_invalid:${name}`,
      );
    }
    expectedValueCounts[valueStateRaw] =
      (expectedValueCounts[valueStateRaw] ?? 0) + 1;
    expectedFreshnessCounts[freshnessRaw] =
      (expectedFreshnessCounts[freshnessRaw] ?? 0) + 1;
    if (
      SEVERITY_PRIORITY[derived.severity] > SEVERITY_PRIORITY[worstSeverity]
    ) {
      worstSeverity = derived.severity;
    }
    if (derived.blocksNewEntry) blocksNewEntry = true;
  }

  if (Object.keys(fields).length === 0) {
    worstSeverity = "warning";
    blocksNewEntry = true;
  }

  const summary = raw.summary;
  if (!isRecord(summary)) {
    throw new DataQualityContractError("data_quality_summary_missing");
  }
  if (summary.fieldCount !== Object.keys(fields).length) {
    throw new DataQualityContractError(
      "data_quality_summary_field_count_mismatch",
    );
  }
  exactCountsMatch(
    summary.valueStates,
    expectedValueCounts,
    "data_quality_summary_value_states_mismatch",
  );
  exactCountsMatch(
    summary.freshnessStates,
    expectedFreshnessCounts,
    "data_quality_summary_freshness_states_mismatch",
  );
  if (summary.severity !== worstSeverity) {
    throw new DataQualityContractError(
      "data_quality_summary_severity_mismatch",
    );
  }
  if (summary.blocksNewEntry !== blocksNewEntry) {
    throw new DataQualityContractError(
      "data_quality_summary_blocks_entry_mismatch",
    );
  }
  if (summary.blocksProtectiveExit !== false) {
    throw new DataQualityContractError(
      "data_quality_summary_blocks_protective_exit_forbidden",
    );
  }
  if (summary.allowsProtectiveExit !== true) {
    throw new DataQualityContractError(
      "data_quality_summary_allows_protective_exit_invalid",
    );
  }
  const expectedHash = qualityContractHash(raw);
  if (raw.contractHash !== expectedHash) {
    throw new DataQualityContractError("data_quality_contract_hash_mismatch");
  }
  return raw as unknown as DataQualityContractV1;
}

export function isDataQualityContract(
  raw: unknown,
): raw is DataQualityContractV1 {
  try {
    validateDataQualityContract(raw);
    return true;
  } catch {
    return false;
  }
}

// ---------------------------------------------------------------------------
// Contrato fail-closed y presentación
// ---------------------------------------------------------------------------

export function buildMissingDataQualityContract(options?: {
  source?: string;
  reason?: string;
  valueState?: ValueState;
  freshness?: FreshnessState;
}): DataQualityContractV1 {
  const valueState = options?.valueState ?? "unknown";
  if (
    !["unknown", "not_evaluated", "unavailable", "null"].includes(valueState)
  ) {
    throw new DataQualityContractError(
      `data_quality_missing_state_invalid:${valueState}`,
    );
  }
  const freshness = options?.freshness ?? "unknown";
  if (!isFreshnessState(freshness)) {
    throw new DataQualityContractError(
      `data_quality_freshness_invalid:${freshness}`,
    );
  }
  const source = options?.source ?? "unspecified";
  const reason = options?.reason ?? "decision_quality_missing";
  const derived = qualitySeverityAndBlocking(valueState, freshness);
  const valueCounts: Record<string, number> = Object.fromEntries(
    VALUE_STATES.map((state) => [state, 0]),
  );
  const freshnessCounts: Record<string, number> = Object.fromEntries(
    FRESHNESS_STATES.map((state) => [state, 0]),
  );
  valueCounts[valueState] = 1;
  freshnessCounts[freshness] = 1;
  const policy = cloneDefaultPolicy();
  const contract: Record<string, unknown> = {
    contractVersion: DATA_QUALITY_CONTRACT_VERSION,
    policyVersion: DATA_QUALITY_POLICY_VERSION,
    asOf: null,
    provenance: {
      source,
      version: DATA_QUALITY_CONTRACT_VERSION,
    },
    policy,
    fields: {
      marketData: {
        field: "marketData",
        value: null,
        valueState,
        freshness,
        severity: derived.severity,
        blocking: {
          blocksNewEntry: derived.blocksNewEntry,
          blocksProtectiveExit: false,
        },
        allowsProtectiveExit: true,
        provenance: {
          source,
          version: DATA_QUALITY_CONTRACT_VERSION,
          observedAt: null,
        },
        reason,
      },
    },
    summary: {
      fieldCount: 1,
      valueStates: valueCounts,
      freshnessStates: freshnessCounts,
      severity: derived.severity,
      blocksNewEntry: derived.blocksNewEntry,
      blocksProtectiveExit: false,
      allowsProtectiveExit: true,
    },
  };
  contract.contractHash = qualityContractHash(contract);
  return validateDataQualityContract(contract);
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

function validatedOrError(
  contract: unknown,
): { ok: true; value: DataQualityContractV1 } | { ok: false; error: string } {
  if (contract == null) {
    return { ok: false, error: "decision_without_data_quality" };
  }
  try {
    return { ok: true, value: validateDataQualityContract(contract) };
  } catch (error) {
    return {
      ok: false,
      error:
        error instanceof DataQualityContractError
          ? error.message
          : "contract_version_or_shape_invalid",
    };
  }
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
  const checked = validatedOrError(contract);
  if (!checked.ok) {
    return invalidPresentation("invalid_contract", checked.error);
  }
  const field = checked.value.fields[fieldName];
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
      blocksNewEntry: options?.blocksNewEntry ?? true,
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
  const checked = validatedOrError(contract);
  if (!checked.ok) {
    return invalidPresentation("invalid_contract", checked.error);
  }
  const summary = checked.value.summary;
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

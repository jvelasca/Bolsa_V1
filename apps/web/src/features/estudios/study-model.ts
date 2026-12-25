/**
 * Centro de estudios (especificación 2026-12-15, matriz UI de estudios).
 *
 * Modelo de vista fail-closed `dia-d-study-view-v1`:
 * - ausente/null ⇒ «Sin dato»; 0 ⇒ cero medido; []/{} ⇒ colección medida vacía;
 * - valores inválidos (NaN, infinito, tipo incorrecto) nunca se pintan como número;
 * - un estudio bloqueado/incompleto no se presenta como simulación superada;
 * - exportación JSON idéntica a la evidencia visible.
 */

import { formatNumberWith, formatPct } from "@/lib/format";

export const STUDY_SCHEMA_VERSION = "dia-d-study-view-v1" as const;
export const STUDY_CATALOG_SCHEMA_VERSION = "dia-d-study-catalog-v1" as const;

export const STUDY_GAP = "Sin dato" as const;
export const STUDY_EMPTY = "Sin datos" as const;
export const STUDY_UNAVAILABLE = "—" as const;

export type StudyValidationStatus =
  | "PASS"
  | "FAIL"
  | "INCONCLUSIVE"
  | "NOT_RUN"
  | "BLOCKED";

export type StudyRunStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export type StudyCheckStatus = StudyValidationStatus | "SKIPPED";

export type StudyMetric = number | null;

export type StudyCodeIdentity = {
  sha: string | null;
  packageVersion: string | null;
  dirty: boolean | null;
};

export type StudyPeriod = {
  t0: string | null;
  t1: string | null;
  timezone: string | null;
};

export type StudyDataQuality = {
  barsManifestHash: string | null;
  sectorPitStatus: StudyValidationStatus | null;
  sectorPitGaps: string[] | null;
  adv20Coverage: StudyMetric;
  currency: string | null;
};

export type StudyCheck = {
  id: string;
  name: string | null;
  status: StudyCheckStatus;
  detail: string | null;
};

export type StudyDiagnostics = {
  vetoReasonCodes: string[] | null;
  skippedSignals: StudyMetric;
  deferredOperations: StudyMetric;
  valuationErrors: string[] | null;
  dataGaps: string[] | null;
  persistenceIncidents: string[] | null;
  omittedTests: string[] | null;
  declaredGaps: string[] | null;
  liquidityIssues?: string[] | null;
};

export type StudyEvidence = {
  checks: StudyCheck[];
  notMeasured: string[];
  manifest: Record<string, unknown> | null;
  inputs: Record<string, unknown> | null;
  frozen: Record<string, unknown> | null;
  inputHash: string | null;
  bindingContext: Record<string, unknown> | null;
  bindingContextDigest: string | null;
  strategyHash: string | null;
  policyHash: string | null;
  audits: Record<string, unknown> | null;
  asOf: string | null;
  retrievedAt: string | null;
};

export type StudyPoint = {
  day: string | null;
  value: number | null;
};

export type StudySeries = {
  equity: StudyPoint[] | null;
  drawdown: StudyPoint[] | null;
  exposure: StudyPoint[] | null;
  currency: string | null;
};

export type StudyReturnPeriod = {
  label: string | null;
  returnPct: StudyMetric;
  sampleSufficient: boolean | null;
};

export type StudyPeriodReturns = {
  monthly: StudyReturnPeriod[] | null;
  annual: StudyReturnPeriod[] | null;
  regimes: StudyReturnPeriod[] | null;
  noTradeDays: StudyMetric;
};

export type StudyOperation = {
  id: string | null;
  entryDate: string | null;
  exitDate: string | null;
  instrument: string | null;
  strategy: string | null;
  entryPrice: StudyMetric;
  quantity: StudyMetric;
  costs: StudyMetric;
  grossPnl: StudyMetric;
  netPnl: StudyMetric;
  currency: string | null;
  entryReasonCode: string | null;
  exitReasonCode: string | null;
  outcome: "open" | "closed" | null;
  pnlType: "realized" | "unrealized" | null;
};

export type StudyWalkForwardWindow = {
  index: number;
  strategy: string | null;
  strategyHash: string | null;
  trainT0: string | null;
  trainT1: string | null;
  testT0: string | null;
  testT1: string | null;
  oosReturnPct: StudyMetric;
  maxDrawdownPct: StudyMetric;
  trades: StudyMetric;
  costs: StudyMetric;
  result: StudyValidationStatus;
  dataQuality: string | null;
};

export type StudyWalkForward = {
  status: StudyValidationStatus;
  reason: string | null;
  candidateChanges: string[] | null;
  samplingInsufficient: boolean | null;
  notComparable: boolean | null;
  windows: StudyWalkForwardWindow[] | null;
};

export type StudyPoolInfo = {
  size: StudyMetric;
  source: string | null;
  maxPerSymbol: StudyMetric;
  competitive: boolean | null;
  note: string | null;
};

export type StudyViewModel = {
  schemaVersion: typeof STUDY_SCHEMA_VERSION;
  studyId: string;
  name: string | null;
  createdAt: string | null;
  profile: string | null;
  currency: string | null;
  benchmark: string | null;
  costs: string | null;
  code: StudyCodeIdentity | null;
  period: StudyPeriod | null;
  universe: string[] | null;
  validationStatus: StudyValidationStatus;
  runStatus: StudyRunStatus;
  validationReason: string | null;
  dataQuality: StudyDataQuality | null;
  metrics: Record<string, StudyMetric>;
  positions: Record<string, number> | null;
  marks: Record<string, number | null> | null;
  fills: unknown[] | null;
  diagnostics: StudyDiagnostics | null;
  evidence: StudyEvidence | null;
  strategy: Record<string, unknown> | null;
  policy: Record<string, unknown> | null;
  pool: StudyPoolInfo | null;
  operations: StudyOperation[] | null;
  series: StudySeries | null;
  periodReturns: StudyPeriodReturns | null;
  walkForward: StudyWalkForward | null;
  dataWarnings: string[];
};

export type StudyParseResult =
  | { ok: true; study: StudyViewModel; warnings: string[] }
  | { ok: false; error: string; warnings: string[] };

export type StudyCatalog = {
  schemaVersion: typeof STUDY_CATALOG_SCHEMA_VERSION;
  referenceDate: string | null;
  referenceTimezone: string | null;
  studies: StudyViewModel[];
  invalid: { index: number; error: string }[];
  warnings: string[];
};

const VALIDATION_STATUSES: readonly StudyValidationStatus[] = [
  "PASS",
  "FAIL",
  "INCONCLUSIVE",
  "NOT_RUN",
  "BLOCKED",
];
const RUN_STATUSES: readonly StudyRunStatus[] = [
  "queued",
  "running",
  "completed",
  "failed",
  "cancelled",
];
const CHECK_STATUSES: readonly StudyCheckStatus[] = [
  ...VALIDATION_STATUSES,
  "SKIPPED",
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function asValidationStatus(value: unknown): StudyValidationStatus | null {
  if (typeof value !== "string") return null;
  const normalized = value.trim().toUpperCase();
  return (VALIDATION_STATUSES as readonly string[]).includes(normalized)
    ? (normalized as StudyValidationStatus)
    : null;
}

function asRunStatus(value: unknown): StudyRunStatus | null {
  if (typeof value !== "string") return null;
  const normalized = value.trim().toLowerCase();
  return (RUN_STATUSES as readonly string[]).includes(normalized)
    ? (normalized as StudyRunStatus)
    : null;
}

function asCheckStatus(value: unknown): StudyCheckStatus | null {
  if (typeof value !== "string") return null;
  const normalized = value.trim().toUpperCase();
  return (CHECK_STATUSES as readonly string[]).includes(normalized)
    ? (normalized as StudyCheckStatus)
    : null;
}

class StudyParser {
  warnings: string[] = [];

  warn(message: string) {
    if (!this.warnings.includes(message)) this.warnings.push(message);
  }

  text(value: unknown, path: string): string | null {
    if (value === undefined || value === null) return null;
    if (typeof value !== "string") {
      this.warn(`${path}: tipo inválido; se trata como «Sin dato».`);
      return null;
    }
    const trimmed = value.trim();
    return trimmed ? trimmed : null;
  }

  bool(value: unknown, path: string): boolean | null {
    if (value === undefined || value === null) return null;
    if (typeof value === "boolean") return value;
    this.warn(`${path}: booleano inválido; se trata como «Sin dato».`);
    return null;
  }

  number(value: unknown, path: string): number | null {
    if (value === undefined || value === null) return null;
    if (isFiniteNumber(value)) return value;
    this.warn(`${path}: número inválido; se trata como «Sin dato».`);
    return null;
  }

  stringList(value: unknown, path: string): string[] | null {
    if (value === undefined || value === null) return null;
    if (!Array.isArray(value)) {
      this.warn(`${path}: lista inválida; se trata como «Sin dato».`);
      return null;
    }
    const out: string[] = [];
    for (const item of value) {
      if (typeof item === "string") {
        const trimmed = item.trim();
        if (trimmed) out.push(trimmed);
      } else {
        this.warn(`${path}: elemento no textual descartado.`);
      }
    }
    return out;
  }

  record(value: unknown, path: string): Record<string, unknown> | null {
    if (value === undefined || value === null) return null;
    if (!isRecord(value)) {
      this.warn(`${path}: objeto inválido; se trata como «Sin dato».`);
      return null;
    }
    return value;
  }

  currency(value: unknown, path: string): string | null {
    const raw = this.text(value, path);
    if (!raw) return null;
    const normalized = raw.toUpperCase();
    if (!/^[A-Z]{3}$/.test(normalized)) {
      this.warn(
        `${path}: divisa inválida («${raw}»); se trata como «Sin dato».`,
      );
      return null;
    }
    return normalized;
  }
}

export function isValidIsoDate(value: string | null | undefined): boolean {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [y, m, d] = value.split("-").map(Number);
  if (y == null || m == null || d == null) return false;
  const date = new Date(Date.UTC(y, m - 1, d));
  return (
    date.getUTCFullYear() === y &&
    date.getUTCMonth() === m - 1 &&
    date.getUTCDate() === d
  );
}

function parseCode(
  parser: StudyParser,
  raw: unknown,
): StudyCodeIdentity | null {
  if (raw === undefined || raw === null) return null;
  const rec = parser.record(raw, "code");
  if (!rec) return null;
  return {
    sha: parser.text(rec.sha, "code.sha"),
    packageVersion: parser.text(rec.packageVersion, "code.packageVersion"),
    dirty: parser.bool(rec.dirty, "code.dirty"),
  };
}

function parsePeriod(parser: StudyParser, raw: unknown): StudyPeriod | null {
  if (raw === undefined || raw === null) return null;
  const rec = parser.record(raw, "period");
  if (!rec) return null;
  return {
    t0: parser.text(rec.t0, "period.t0"),
    t1: parser.text(rec.t1, "period.t1"),
    timezone: parser.text(rec.timezone, "period.timezone"),
  };
}

function parseDataQuality(
  parser: StudyParser,
  raw: unknown,
): StudyDataQuality | null {
  if (raw === undefined || raw === null) return null;
  const rec = parser.record(raw, "dataQuality");
  if (!rec) return null;
  const sectorStatus = asValidationStatus(rec.sectorPitStatus);
  if (rec.sectorPitStatus != null && !sectorStatus) {
    parser.warn("dataQuality.sectorPitStatus: estado inválido.");
  }
  return {
    barsManifestHash: parser.text(
      rec.barsManifestHash,
      "dataQuality.barsManifestHash",
    ),
    sectorPitStatus: sectorStatus,
    sectorPitGaps: parser.stringList(
      rec.sectorPitGaps,
      "dataQuality.sectorPitGaps",
    ),
    adv20Coverage: parser.number(
      rec.adv20Coverage,
      "dataQuality.adv20Coverage",
    ),
    currency: parser.currency(rec.currency, "dataQuality.currency"),
  };
}

function parseMetrics(
  parser: StudyParser,
  raw: unknown,
): Record<string, StudyMetric> {
  if (raw === undefined || raw === null) return {};
  const rec = parser.record(raw, "metrics");
  if (!rec) return {};
  const out: Record<string, StudyMetric> = {};
  for (const [key, value] of Object.entries(rec)) {
    if (value === null || value === undefined) {
      out[key] = null;
    } else if (isFiniteNumber(value)) {
      out[key] = value;
    } else {
      parser.warn(`metrics.${key}: valor inválido; se trata como «Sin dato».`);
      out[key] = null;
    }
  }
  return out;
}

function parsePositions(
  parser: StudyParser,
  raw: unknown,
): Record<string, number> | null {
  if (raw === undefined || raw === null) return null;
  if (!isRecord(raw)) {
    parser.warn("positions: objeto inválido; se trata como «Sin dato».");
    return null;
  }
  const out: Record<string, number> = {};
  for (const [key, value] of Object.entries(raw)) {
    if (isFiniteNumber(value)) {
      out[key] = value;
    } else {
      parser.warn(`positions.${key}: número inválido descartado.`);
    }
  }
  return out;
}

function parseMarks(
  parser: StudyParser,
  raw: unknown,
): Record<string, number | null> | null {
  if (raw === undefined || raw === null) return null;
  if (!isRecord(raw)) {
    parser.warn("marks: objeto inválido; se trata como «Sin dato».");
    return null;
  }
  const out: Record<string, number | null> = {};
  for (const [key, value] of Object.entries(raw)) {
    if (value === null || value === undefined) {
      out[key] = null;
    } else if (isFiniteNumber(value)) {
      out[key] = value;
    } else {
      parser.warn(`marks.${key}: marca inválida; se trata como «Sin dato».`);
      out[key] = null;
    }
  }
  return out;
}

function parsePool(parser: StudyParser, raw: unknown): StudyPoolInfo | null {
  if (raw === undefined || raw === null) return null;
  const rec = parser.record(raw, "pool");
  if (!rec) return null;
  return {
    size: parser.number(rec.size, "pool.size"),
    source: parser.text(rec.source, "pool.source"),
    maxPerSymbol: parser.number(rec.maxPerSymbol, "pool.maxPerSymbol"),
    competitive: parser.bool(rec.competitive, "pool.competitive"),
    note: parser.text(rec.note, "pool.note"),
  };
}

function parseFills(parser: StudyParser, raw: unknown): unknown[] | null {
  if (raw === undefined || raw === null) return null;
  if (!Array.isArray(raw)) {
    parser.warn("fills: lista inválida; se trata como «Sin dato».");
    return null;
  }
  return raw;
}

function parseDiagnostics(
  parser: StudyParser,
  raw: unknown,
): StudyDiagnostics | null {
  if (raw === undefined || raw === null) return null;
  const rec = parser.record(raw, "diagnostics");
  if (!rec) return null;
  return {
    vetoReasonCodes: parser.stringList(
      rec.vetoReasonCodes,
      "diagnostics.vetoReasonCodes",
    ),
    skippedSignals: parser.number(
      rec.skippedSignals,
      "diagnostics.skippedSignals",
    ),
    deferredOperations: parser.number(
      rec.deferredOperations,
      "diagnostics.deferredOperations",
    ),
    valuationErrors: parser.stringList(
      rec.valuationErrors,
      "diagnostics.valuationErrors",
    ),
    dataGaps: parser.stringList(rec.dataGaps, "diagnostics.dataGaps"),
    persistenceIncidents: parser.stringList(
      rec.persistenceIncidents,
      "diagnostics.persistenceIncidents",
    ),
    omittedTests: parser.stringList(
      rec.omittedTests,
      "diagnostics.omittedTests",
    ),
    declaredGaps: parser.stringList(
      rec.declaredGaps,
      "diagnostics.declaredGaps",
    ),
    liquidityIssues: parser.stringList(
      rec.liquidityIssues,
      "diagnostics.liquidityIssues",
    ),
  };
}

function parseChecks(parser: StudyParser, raw: unknown): StudyCheck[] {
  if (raw === undefined || raw === null) return [];
  if (!Array.isArray(raw)) {
    parser.warn("evidence.checks: lista inválida; se trata como vacía.");
    return [];
  }
  const out: StudyCheck[] = [];
  raw.forEach((item, index) => {
    const rec = parser.record(item, `evidence.checks[${index}]`);
    if (!rec) return;
    const id = parser.text(rec.id, `evidence.checks[${index}].id`);
    if (!id) {
      parser.warn(`evidence.checks[${index}]: falta id; se descarta.`);
      return;
    }
    const status = asCheckStatus(rec.status);
    if (!status) {
      parser.warn(
        `evidence.checks[${index}].status: estado inválido; se trata como NOT_RUN.`,
      );
    }
    out.push({
      id,
      name: parser.text(rec.name, `evidence.checks[${index}].name`),
      status: status ?? "NOT_RUN",
      detail: parser.text(rec.detail, `evidence.checks[${index}].detail`),
    });
  });
  return out;
}

function parseEvidence(
  parser: StudyParser,
  raw: unknown,
): StudyEvidence | null {
  if (raw === undefined || raw === null) return null;
  const rec = parser.record(raw, "evidence");
  if (!rec) return null;
  const notMeasured = parser.stringList(
    rec.notMeasured,
    "evidence.notMeasured",
  );
  return {
    checks: parseChecks(parser, rec.checks),
    notMeasured: notMeasured ?? [],
    manifest: parser.record(rec.manifest, "evidence.manifest"),
    inputs: parser.record(rec.inputs, "evidence.inputs"),
    frozen: parser.record(rec.frozen, "evidence.frozen"),
    inputHash: parser.text(rec.inputHash, "evidence.inputHash"),
    bindingContext: parser.record(
      rec.bindingContext,
      "evidence.bindingContext",
    ),
    bindingContextDigest: parser.text(
      rec.bindingContextDigest,
      "evidence.bindingContextDigest",
    ),
    strategyHash: parser.text(rec.strategyHash, "evidence.strategyHash"),
    policyHash: parser.text(rec.policyHash, "evidence.policyHash"),
    audits: parser.record(rec.audits, "evidence.audits"),
    asOf: parser.text(rec.asOf, "evidence.asOf"),
    retrievedAt: parser.text(rec.retrievedAt, "evidence.retrievedAt"),
  };
}

function parsePointList(
  parser: StudyParser,
  raw: unknown,
  path: string,
): StudyPoint[] | null {
  if (raw === undefined || raw === null) return null;
  if (!Array.isArray(raw)) {
    parser.warn(`${path}: lista inválida; se trata como «Sin dato».`);
    return null;
  }
  return raw.map((item, index) => {
    const rec = isRecord(item) ? item : null;
    if (!rec) {
      parser.warn(`${path}[${index}]: punto inválido; queda como hueco.`);
      return { day: null, value: null };
    }
    const value = rec.value;
    if (value !== null && value !== undefined && !isFiniteNumber(value)) {
      parser.warn(
        `${path}[${index}].value: número inválido; queda como hueco.`,
      );
    }
    return {
      day: parser.text(rec.day, `${path}[${index}].day`),
      value: isFiniteNumber(value) ? value : null,
    };
  });
}

function parseSeries(parser: StudyParser, raw: unknown): StudySeries | null {
  if (raw === undefined || raw === null) return null;
  const rec = parser.record(raw, "series");
  if (!rec) return null;
  return {
    equity: parsePointList(parser, rec.equity, "series.equity"),
    drawdown: parsePointList(parser, rec.drawdown, "series.drawdown"),
    exposure: parsePointList(parser, rec.exposure, "series.exposure"),
    currency: parser.currency(rec.currency, "series.currency"),
  };
}

function parseReturnPeriod(
  parser: StudyParser,
  raw: unknown,
  path: string,
): StudyReturnPeriod[] | null {
  if (raw === undefined || raw === null) return null;
  if (!Array.isArray(raw)) {
    parser.warn(`${path}: lista inválida; se trata como «Sin dato».`);
    return null;
  }
  return raw.map((item, index) => {
    const rec = isRecord(item) ? item : {};
    return {
      label: parser.text(rec.label, `${path}[${index}].label`),
      returnPct: parser.number(rec.returnPct, `${path}[${index}].returnPct`),
      sampleSufficient: parser.bool(
        rec.sampleSufficient,
        `${path}[${index}].sampleSufficient`,
      ),
    };
  });
}

function parsePeriodReturns(
  parser: StudyParser,
  raw: unknown,
): StudyPeriodReturns | null {
  if (raw === undefined || raw === null) return null;
  const rec = parser.record(raw, "periodReturns");
  if (!rec) return null;
  return {
    monthly: parseReturnPeriod(parser, rec.monthly, "periodReturns.monthly"),
    annual: parseReturnPeriod(parser, rec.annual, "periodReturns.annual"),
    regimes: parseReturnPeriod(parser, rec.regimes, "periodReturns.regimes"),
    noTradeDays: parser.number(rec.noTradeDays, "periodReturns.noTradeDays"),
  };
}

function parseOperation(
  parser: StudyParser,
  raw: unknown,
  path: string,
): StudyOperation | null {
  const rec = parser.record(raw, path);
  if (!rec) return null;
  const outcomeRaw = parser.text(rec.outcome, `${path}.outcome`);
  const outcome = outcomeRaw?.toLowerCase();
  const pnlTypeRaw = parser.text(rec.pnlType, `${path}.pnlType`);
  const pnlType = pnlTypeRaw?.toLowerCase();
  return {
    id: parser.text(rec.id, `${path}.id`),
    entryDate: parser.text(rec.entryDate, `${path}.entryDate`),
    exitDate: parser.text(rec.exitDate, `${path}.exitDate`),
    instrument: parser.text(rec.instrument, `${path}.instrument`),
    strategy: parser.text(rec.strategy, `${path}.strategy`),
    entryPrice: parser.number(rec.entryPrice, `${path}.entryPrice`),
    quantity: parser.number(rec.quantity, `${path}.quantity`),
    costs: parser.number(rec.costs, `${path}.costs`),
    grossPnl: parser.number(rec.grossPnl, `${path}.grossPnl`),
    netPnl: parser.number(rec.netPnl, `${path}.netPnl`),
    currency: parser.currency(rec.currency, `${path}.currency`),
    entryReasonCode: parser.text(
      rec.entryReasonCode,
      `${path}.entryReasonCode`,
    ),
    exitReasonCode: parser.text(rec.exitReasonCode, `${path}.exitReasonCode`),
    outcome: outcome === "open" || outcome === "closed" ? outcome : null,
    pnlType:
      pnlType === "realized" || pnlType === "unrealized" ? pnlType : null,
  };
}

function parseOperations(
  parser: StudyParser,
  raw: unknown,
): StudyOperation[] | null {
  if (raw === undefined || raw === null) return null;
  if (!Array.isArray(raw)) {
    parser.warn("operations: lista inválida; se trata como «Sin dato».");
    return null;
  }
  const out: StudyOperation[] = [];
  raw.forEach((item, index) => {
    const op = parseOperation(parser, item, `operations[${index}]`);
    if (op) out.push(op);
  });
  return out;
}

function parseWalkForward(
  parser: StudyParser,
  raw: unknown,
): StudyWalkForward | null {
  if (raw === undefined || raw === null) return null;
  const rec = parser.record(raw, "walkForward");
  if (!rec) return null;
  const statusRaw = asValidationStatus(rec.status);
  if (rec.status != null && !statusRaw) {
    parser.warn("walkForward.status: estado inválido.");
  }
  let windows: StudyWalkForwardWindow[] | null = null;
  if (rec.windows !== undefined && rec.windows !== null) {
    if (!Array.isArray(rec.windows)) {
      parser.warn("walkForward.windows: lista inválida.");
    } else {
      windows = rec.windows.map((item, index) => {
        const win = isRecord(item) ? item : {};
        const result = asValidationStatus(win.result);
        return {
          index: isFiniteNumber(win.index) ? win.index : index + 1,
          strategy: parser.text(
            win.strategy,
            `walkForward.windows[${index}].strategy`,
          ),
          strategyHash: parser.text(
            win.strategyHash,
            `walkForward.windows[${index}].strategyHash`,
          ),
          trainT0: parser.text(
            win.trainT0,
            `walkForward.windows[${index}].trainT0`,
          ),
          trainT1: parser.text(
            win.trainT1,
            `walkForward.windows[${index}].trainT1`,
          ),
          testT0: parser.text(
            win.testT0,
            `walkForward.windows[${index}].testT0`,
          ),
          testT1: parser.text(
            win.testT1,
            `walkForward.windows[${index}].testT1`,
          ),
          oosReturnPct: parser.number(
            win.oosReturnPct,
            `walkForward.windows[${index}].oosReturnPct`,
          ),
          maxDrawdownPct: parser.number(
            win.maxDrawdownPct,
            `walkForward.windows[${index}].maxDrawdownPct`,
          ),
          trades: parser.number(
            win.trades,
            `walkForward.windows[${index}].trades`,
          ),
          costs: parser.number(
            win.costs,
            `walkForward.windows[${index}].costs`,
          ),
          result: result ?? "NOT_RUN",
          dataQuality: parser.text(
            win.dataQuality,
            `walkForward.windows[${index}].dataQuality`,
          ),
        };
      });
    }
  }
  return {
    status: statusRaw ?? "NOT_RUN",
    reason: parser.text(rec.reason, "walkForward.reason"),
    candidateChanges: parser.stringList(
      rec.candidateChanges,
      "walkForward.candidateChanges",
    ),
    samplingInsufficient: parser.bool(
      rec.samplingInsufficient,
      "walkForward.samplingInsufficient",
    ),
    notComparable: parser.bool(rec.notComparable, "walkForward.notComparable"),
    windows,
  };
}

function seriesFromDailyCurve(raw: unknown): unknown {
  if (raw === undefined) return undefined;
  if (raw === null) return null;
  if (!Array.isArray(raw)) return { equity: raw };
  const hasDrawdown = raw.some(
    (row) => isRecord(row) && row.drawdown !== undefined,
  );
  const hasExposure = raw.some(
    (row) => isRecord(row) && row.exposure !== undefined,
  );
  return {
    equity: raw.map((row) =>
      isRecord(row) ? { day: row.day, value: row.equity } : row,
    ),
    ...(hasDrawdown
      ? {
          drawdown: raw.map((row) =>
            isRecord(row) ? { day: row.day, value: row.drawdown } : row,
          ),
        }
      : {}),
    ...(hasExposure
      ? {
          exposure: raw.map((row) =>
            isRecord(row) ? { day: row.day, value: row.exposure } : row,
          ),
        }
      : {}),
  };
}

export function parseStudyViewModel(raw: unknown): StudyParseResult {
  const parser = new StudyParser();
  if (!isRecord(raw)) {
    return {
      ok: false,
      error: "El estudio no es un objeto válido.",
      warnings: [],
    };
  }
  const schemaVersion = parser.text(raw.schemaVersion, "schemaVersion");
  if (schemaVersion !== STUDY_SCHEMA_VERSION) {
    return {
      ok: false,
      error: `Versión de contrato no reconocida (${schemaVersion ?? "sin dato"}); se rechaza fail-closed.`,
      warnings: [],
    };
  }
  const studyId = parser.text(raw.studyId, "studyId");
  if (!studyId) {
    return {
      ok: false,
      error: "Falta studyId; el estudio se rechaza fail-closed.",
      warnings: parser.warnings,
    };
  }
  const validationStatus =
    asValidationStatus(raw.validationStatus) ?? "NOT_RUN";
  if (
    raw.validationStatus != null &&
    !asValidationStatus(raw.validationStatus)
  ) {
    parser.warn("validationStatus: estado inválido; se trata como NOT_RUN.");
  }
  const runStatus = asRunStatus(raw.runStatus) ?? "failed";
  if (raw.runStatus != null && !asRunStatus(raw.runStatus)) {
    parser.warn("runStatus: estado inválido; se trata como failed.");
  }
  let marksRaw = raw.marks;
  if (
    marksRaw === undefined &&
    Array.isArray(raw.dailyCurve) &&
    raw.dailyCurve.length > 0
  ) {
    const lastRow = raw.dailyCurve[raw.dailyCurve.length - 1];
    if (isRecord(lastRow) && lastRow.marks !== undefined) {
      marksRaw = lastRow.marks;
    }
  }
  const seriesRaw =
    raw.series !== undefined
      ? raw.series
      : seriesFromDailyCurve(raw.dailyCurve);
  const study: StudyViewModel = {
    schemaVersion: STUDY_SCHEMA_VERSION,
    studyId,
    name: parser.text(raw.name, "name"),
    createdAt: parser.text(raw.createdAt, "createdAt"),
    profile: parser.text(raw.profile, "profile"),
    currency: parser.currency(raw.currency, "currency"),
    benchmark: parser.text(raw.benchmark, "benchmark"),
    costs: parser.text(raw.costs, "costs"),
    code: parseCode(parser, raw.code),
    period: parsePeriod(parser, raw.period),
    universe: parser.stringList(raw.universe, "universe"),
    validationStatus,
    runStatus,
    validationReason: parser.text(raw.validationReason, "validationReason"),
    dataQuality: parseDataQuality(parser, raw.dataQuality),
    metrics: parseMetrics(parser, raw.metrics),
    positions: parsePositions(parser, raw.positions),
    marks: parseMarks(parser, marksRaw),
    fills: parseFills(parser, raw.fills),
    diagnostics: parseDiagnostics(parser, raw.diagnostics),
    evidence: parseEvidence(parser, raw.evidence),
    strategy: parser.record(raw.strategy, "strategy"),
    policy: parser.record(raw.policy, "policy"),
    pool: parsePool(parser, raw.pool),
    operations: parseOperations(parser, raw.operations),
    series:
      raw.series === undefined && raw.dailyCurve === undefined
        ? null
        : parseSeries(parser, seriesRaw),
    periodReturns: parsePeriodReturns(parser, raw.periodReturns),
    walkForward: parseWalkForward(parser, raw.walkForward),
    dataWarnings: [],
  };
  study.dataWarnings = [...parser.warnings];
  return { ok: true, study, warnings: parser.warnings };
}

export function parseStudyCatalog(raw: unknown): StudyCatalog {
  const warnings: string[] = [];
  if (!isRecord(raw)) {
    return {
      schemaVersion: STUDY_CATALOG_SCHEMA_VERSION,
      referenceDate: null,
      referenceTimezone: null,
      studies: [],
      invalid: [],
      warnings: ["El catálogo no es un objeto válido."],
    };
  }
  if (raw.schemaVersion !== STUDY_CATALOG_SCHEMA_VERSION) {
    return {
      schemaVersion: STUDY_CATALOG_SCHEMA_VERSION,
      referenceDate: null,
      referenceTimezone: null,
      studies: [],
      invalid: [],
      warnings: [
        `Versión de catálogo no reconocida (${String(raw.schemaVersion ?? "sin dato")}).`,
      ],
    };
  }
  const referenceDateRaw =
    typeof raw.referenceDate === "string" ? raw.referenceDate.trim() : null;
  const referenceDate = isValidIsoDate(referenceDateRaw)
    ? referenceDateRaw
    : null;
  if (referenceDateRaw && !referenceDate) {
    warnings.push("referenceDate inválida; se muestra «Sin dato».");
  }
  const referenceTimezone =
    typeof raw.referenceTimezone === "string" && raw.referenceTimezone.trim()
      ? raw.referenceTimezone.trim()
      : null;
  const studies: StudyViewModel[] = [];
  const invalid: { index: number; error: string }[] = [];
  if (!Array.isArray(raw.studies)) {
    warnings.push("La lista de estudios no es un array; se trata como vacía.");
  } else {
    raw.studies.forEach((entry, index) => {
      const parsed = parseStudyViewModel(entry);
      if (parsed.ok) {
        studies.push(parsed.study);
        if (parsed.warnings.length > 0) {
          warnings.push(
            ...parsed.warnings.map((w) => `Estudio ${index}: ${w}`),
          );
        }
      } else {
        invalid.push({ index, error: parsed.error });
      }
    });
  }
  return {
    schemaVersion: STUDY_CATALOG_SCHEMA_VERSION,
    referenceDate,
    referenceTimezone,
    studies,
    invalid,
    warnings,
  };
}

export function validationStatusLabel(
  status: StudyValidationStatus | null,
): string {
  if (!status) return STUDY_GAP;
  switch (status) {
    case "PASS":
      return "Superado";
    case "FAIL":
      return "Fallido";
    case "INCONCLUSIVE":
      return "Inconcluso";
    case "NOT_RUN":
      return "No evaluada";
    case "BLOCKED":
      return "Bloqueado";
  }
}

export function runStatusLabel(status: StudyRunStatus | null): string {
  if (!status) return STUDY_GAP;
  switch (status) {
    case "queued":
      return "En cola";
    case "running":
      return "En ejecución";
    case "completed":
      return "Completado";
    case "failed":
      return "Fallido";
    case "cancelled":
      return "Cancelado";
  }
}

export function checkStatusLabel(status: StudyCheckStatus): string {
  if (status === "SKIPPED") return "Omitida";
  return validationStatusLabel(status);
}

export type StudyCheckCounts = {
  total: number;
  passed: number;
  failed: number;
  inconclusive: number;
  notRun: number;
  blocked: number;
  skipped: number;
};

export function studyCheckCounts(study: StudyViewModel): StudyCheckCounts {
  const counts: StudyCheckCounts = {
    total: 0,
    passed: 0,
    failed: 0,
    inconclusive: 0,
    notRun: 0,
    blocked: 0,
    skipped: 0,
  };
  for (const check of study.evidence?.checks ?? []) {
    counts.total += 1;
    if (check.status === "PASS") counts.passed += 1;
    else if (check.status === "FAIL") counts.failed += 1;
    else if (check.status === "INCONCLUSIVE") counts.inconclusive += 1;
    else if (check.status === "NOT_RUN") counts.notRun += 1;
    else if (check.status === "BLOCKED") counts.blocked += 1;
    else counts.skipped += 1;
  }
  return counts;
}

export const STUDY_METRIC_SPECS = [
  { key: "netReturnPct", label: "Rentabilidad neta", kind: "pct" },
  { key: "grossReturnPct", label: "Rentabilidad bruta", kind: "pct" },
  { key: "cagrPct", label: "CAGR", kind: "pct" },
  { key: "maxDrawdownPct", label: "Drawdown máximo", kind: "pct" },
  { key: "sharpe", label: "Sharpe", kind: "ratio" },
  { key: "sortino", label: "Sortino", kind: "ratio" },
  { key: "profitFactor", label: "Profit Factor", kind: "ratio" },
  { key: "trades", label: "Operaciones", kind: "int" },
  { key: "avgExposurePct", label: "Exposición media", kind: "pct" },
] as const;

export type StudyMetricKind = (typeof STUDY_METRIC_SPECS)[number]["kind"];

export function formatMetricValue(
  value: StudyMetric | undefined,
  kind: StudyMetricKind,
): string {
  if (value == null || !Number.isFinite(value)) return STUDY_GAP;
  if (kind === "pct") return formatPct(value);
  if (kind === "int")
    return formatNumberWith(value, { maximumFractionDigits: 0 });
  return formatNumberWith(value, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  });
}

export function studyMetricValue(
  study: StudyViewModel,
  key: string,
): StudyMetric {
  const value = study.metrics[key];
  return value == null || !Number.isFinite(value) ? null : value;
}

export function formatStudyMetric(
  study: StudyViewModel,
  key: string,
  kind: StudyMetricKind,
): string {
  return formatMetricValue(studyMetricValue(study, key), kind);
}

export function formatStudyPct(value: StudyMetric | undefined): string {
  if (value == null || !Number.isFinite(value)) return STUDY_GAP;
  return formatPct(value);
}

export function formatStudyAmount(
  value: StudyMetric | undefined,
  currency: string | null,
): string {
  if (value == null || !Number.isFinite(value)) return STUDY_GAP;
  if (!currency) return STUDY_GAP;
  return `${formatNumberWith(value, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ${currency}`;
}

export function formatStudyTimestamp(
  iso: string | null,
  timezone: string | null,
): string {
  if (!iso) return STUDY_GAP;
  if (!timezone) return `${iso} (zona horaria ${STUDY_GAP.toLowerCase()})`;
  return `${iso} (${timezone})`;
}

export const STUDY_STATUS_MESSAGES = {
  emptyCatalog:
    "Sin datos: todavía no hay campañas o estudios registrados, o el prerrequisito PIT está bloqueado.",
  emptyList: "Sin datos",
  incompletePrefix: "Estudio incompleto",
  notComparable: "No son directamente comparables",
  pitBlocked:
    "PIT bloqueado: faltan registros sectoriales históricos verificables",
  causalityNotRun: "Causalidad no ejecutada",
  noSelection: "Selecciona un estudio para ver su análisis detallado.",
  noValidate: "No validado",
} as const;

const CODE_LABELS: Record<string, string> = {
  mode_b_without_research_trials:
    "Modo B sin ensayos de investigación: no hay competencia entre candidatos",
  lab_pool_singleton_no_competition:
    "Pool LAB con un solo candidato: no hay competencia entre estrategias",
  entry_stale_data: "Datos obsoletos para abrir posición",
  no_signal: "Sin señal",
  liquidity: "Liquidez insuficiente",
  valuation_error: "Error de valoración",
  persistence_incident: "Incidencia de persistencia",
};

export function translateStudyCode(code: string): string {
  const normalized = code.trim();
  return CODE_LABELS[normalized] ?? normalized.replace(/_/g, " ");
}

export function causalityStatus(
  study: StudyViewModel,
): StudyCheckStatus | null {
  const checks = study.evidence?.checks ?? [];
  const found = checks.find((check) => {
    const haystack = `${check.id} ${check.name ?? ""}`.toLowerCase();
    return haystack.includes("causal") || haystack.includes("lookahead");
  });
  return found?.status ?? null;
}

export function poolCompetitionLabel(study: StudyViewModel): string | null {
  const pool = study.pool;
  if (!pool) return null;
  if (pool.competitive === true || (pool.size != null && pool.size > 1)) {
    const sizeText = pool.size != null ? `N=${pool.size}` : "pool competitivo";
    return `Modo B competitivo (${sizeText}): competencia entre candidatos del pool top-K con score trial_score_cpcv_v1 + K penalty; no equivale a LAB CPCV/PBO completo.`;
  }
  if (pool.size === 1 || pool.competitive === false) {
    return "Modo B con pool N=1: solo filtro de elegibilidad, sin competencia entre estrategias.";
  }
  return null;
}

export function isPoolCompetitive(study: StudyViewModel): boolean {
  const pool = study.pool;
  return Boolean(
    pool && (pool.competitive === true || (pool.size != null && pool.size > 1)),
  );
}

export function modeBWarningCodes(study: StudyViewModel): string[] {
  const source = [
    ...(study.diagnostics?.declaredGaps ?? []),
    ...(study.evidence?.notMeasured ?? []),
  ];
  const filtered = source.filter(
    (code) =>
      code === "mode_b_without_research_trials" ||
      code === "lab_pool_singleton_no_competition",
  );
  return Array.from(new Set(filtered));
}

export function studyEvidenceGaps(study: StudyViewModel): string[] {
  const missing: string[] = [];
  if (!study.code?.sha) missing.push("commit SHA del código");
  if (!study.code?.packageVersion) missing.push("versión del paquete");
  if (study.code?.dirty == null) missing.push("estado limpio/dirty del código");
  if (!study.period?.t0) missing.push("inicio del periodo (t0)");
  if (!study.period?.t1) missing.push("fin del periodo (t1)");
  if (!study.period?.timezone) missing.push("zona horaria del periodo");
  if (study.universe == null) missing.push("universo");
  if (study.dataQuality?.barsManifestHash == null)
    missing.push("manifiesto de barras");
  if (!study.dataQuality?.sectorPitStatus) missing.push("estado PIT sectorial");
  if (study.dataQuality?.adv20Coverage == null) missing.push("cobertura ADV20");
  if (!study.dataQuality?.currency && !study.currency)
    missing.push("divisa declarada");
  if (!study.evidence?.manifest) missing.push("manifiesto de evidencia");
  if (!study.evidence?.inputHash) missing.push("hash de inputs");
  if (!study.evidence?.strategyHash) missing.push("hash de estrategia");
  if (!study.evidence?.policyHash) missing.push("hash de política");
  if (!study.evidence?.frozen) missing.push("parámetros congelados");
  if (!study.evidence?.asOf) missing.push("fecha as_of");
  if (!study.evidence?.retrievedAt) missing.push("fecha retrieved_at");
  if (!study.evidence?.audits) missing.push("auditorías PIT y causalidad");
  if (!study.evidence?.checks.length) missing.push("checks de evidencia");
  return missing;
}

export function studyIncompleteReasons(study: StudyViewModel): string[] {
  const reasons: string[] = [];
  if (study.validationStatus === "BLOCKED") {
    reasons.push(study.validationReason ?? STUDY_STATUS_MESSAGES.pitBlocked);
  } else if (study.validationStatus === "INCONCLUSIVE") {
    reasons.push("Validación inconclusa");
  } else if (study.validationStatus === "NOT_RUN") {
    reasons.push("Validación no ejecutada");
  } else if (study.validationStatus === "FAIL") {
    reasons.push("Validación fallida");
  }
  const equity = study.series?.equity;
  if (equity == null) {
    reasons.push("curva de capital sin datos");
  } else if (equity.length === 0) {
    reasons.push("curva de capital vacía");
  }
  const measuredMetrics = STUDY_METRIC_SPECS.filter(
    (spec) => studyMetricValue(study, spec.key) != null,
  );
  if (Object.keys(study.metrics).length === 0) {
    reasons.push("métricas sin datos");
  } else if (measuredMetrics.length === 0) {
    reasons.push("ninguna métrica principal medida");
  }
  const missing = studyEvidenceGaps(study);
  if (missing.length > 0) {
    reasons.push(`falta evidencia: ${missing.join(", ")}`);
  }
  const causality = causalityStatus(study);
  if (causality === "NOT_RUN") {
    reasons.push(STUDY_STATUS_MESSAGES.causalityNotRun);
  }
  return reasons;
}

export function isStudyComplete(study: StudyViewModel): boolean {
  return (
    study.validationStatus === "PASS" &&
    study.runStatus === "completed" &&
    studyIncompleteReasons(study).length === 0
  );
}

const SECRET_KEY_PATTERN =
  /(secret|token|password|passwd|api[-_]?key|authorization|cookie)/i;

export function sanitizeStudyData(value: unknown): unknown {
  if (Array.isArray(value)) return value.map((item) => sanitizeStudyData(item));
  if (isRecord(value)) {
    const out: Record<string, unknown> = {};
    for (const [key, item] of Object.entries(value)) {
      if (SECRET_KEY_PATTERN.test(key)) {
        out[key] = "[redacted]";
      } else {
        out[key] = sanitizeStudyData(item);
      }
    }
    return out;
  }
  return value;
}

export function studyExportObject(
  study: StudyViewModel,
): Record<string, unknown> {
  const counts = studyCheckCounts(study);
  return sanitizeStudyData({
    schemaVersion: study.schemaVersion,
    studyId: study.studyId,
    name: study.name,
    createdAt: study.createdAt,
    profile: study.profile,
    currency: study.currency,
    benchmark: study.benchmark,
    costs: study.costs,
    identity: {
      code: study.code,
      strategy: study.strategy,
      policy: study.policy,
      inputHash: study.evidence?.inputHash ?? null,
      bindingContext: study.evidence?.bindingContext ?? null,
      bindingContextDigest: study.evidence?.bindingContextDigest ?? null,
      strategyHash: study.evidence?.strategyHash ?? null,
      policyHash: study.evidence?.policyHash ?? null,
    },
    period: study.period,
    universe: study.universe,
    validationStatus: study.validationStatus,
    runStatus: study.runStatus,
    validationReason: study.validationReason,
    dataQuality: study.dataQuality,
    metrics: study.metrics,
    positions: study.positions,
    marks: study.marks,
    fills: study.fills,
    diagnostics: study.diagnostics,
    evidence: study.evidence,
    pool: study.pool,
    operations: study.operations,
    series: study.series,
    periodReturns: study.periodReturns,
    walkForward: study.walkForward,
    checksSummary: counts,
    notMeasured: study.evidence?.notMeasured ?? [],
    declaredGaps: study.diagnostics?.declaredGaps ?? [],
    modeBWarnings: modeBWarningCodes(study),
    missingEvidence: studyEvidenceGaps(study),
    incompleteReasons: studyIncompleteReasons(study),
    dataWarnings: study.dataWarnings,
  }) as Record<string, unknown>;
}

export function serializeStudyExport(study: StudyViewModel): string {
  return JSON.stringify(studyExportObject(study), null, 2);
}

export function downloadStudyExport(study: StudyViewModel): string {
  const json = serializeStudyExport(study);
  const filename = `estudio-${study.studyId.replace(/[^a-zA-Z0-9._-]/g, "_")}.json`;
  if (typeof document === "undefined") return json;
  const anchor = document.createElement("a");
  anchor.setAttribute("data-testid", "study-export-download");
  anchor.download = filename;
  if (typeof URL !== "undefined" && typeof URL.createObjectURL === "function") {
    const blob = new Blob([json], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    anchor.href = url;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  } else {
    anchor.href = `data:application/json;charset=utf-8,${encodeURIComponent(json)}`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
  }
  return json;
}

export type StudyDifference = {
  field: string;
  label: string;
  values: Record<string, string>;
};

function sameValue(a: string, b: string): boolean {
  return a === b;
}

export function compareStudyConditions(studies: StudyViewModel[]): {
  comparable: boolean;
  differences: StudyDifference[];
} {
  if (studies.length < 2) return { comparable: true, differences: [] };
  const differences: StudyDifference[] = [];
  const addDiff = (
    field: string,
    label: string,
    fn: (study: StudyViewModel) => string,
  ) => {
    const values: Record<string, string> = {};
    let first: string | null = null;
    let differs = false;
    for (const study of studies) {
      const raw = fn(study);
      const value = raw || STUDY_GAP;
      values[study.studyId] = value;
      if (value === STUDY_GAP) differs = true;
      if (first === null) first = value;
      else if (!sameValue(first, value)) differs = true;
    }
    if (differs) differences.push({ field, label, values });
  };
  addDiff("period", "Periodo", (s) =>
    s.period
      ? `${s.period.t0 ?? STUDY_GAP} → ${s.period.t1 ?? STUDY_GAP} (${s.period.timezone ?? STUDY_GAP})`
      : "",
  );
  addDiff("universe", "Universo", (s) =>
    s.universe == null ? "" : [...s.universe].sort().join(",") || STUDY_EMPTY,
  );
  addDiff("benchmark", "Benchmark", (s) => s.benchmark ?? "");
  addDiff("costs", "Costes", (s) => s.costs ?? "");
  addDiff("currency", "Divisa", (s) => s.currency ?? "");
  addDiff(
    "policy",
    "Política",
    (s) => s.evidence?.policyHash ?? (s.policy ? JSON.stringify(s.policy) : ""),
  );
  addDiff(
    "data",
    "Datos (manifiesto de barras)",
    (s) => s.dataQuality?.barsManifestHash ?? "",
  );
  return { comparable: differences.length === 0, differences };
}

export function studyRankEligible(study: StudyViewModel): boolean {
  return isStudyComplete(study);
}

export function rankStudies(studies: StudyViewModel[]): Map<string, number> {
  const ranked = studies
    .filter((study) => studyRankEligible(study))
    .map((study) => ({ study, value: studyMetricValue(study, "netReturnPct") }))
    .filter(
      (entry): entry is { study: StudyViewModel; value: number } =>
        entry.value != null,
    )
    .sort((a, b) => b.value - a.value);
  const positions = new Map<string, number>();
  ranked.forEach((entry, index) => {
    positions.set(entry.study.studyId, index + 1);
  });
  return positions;
}

export function operationIsOpen(operation: StudyOperation): boolean {
  return operation.outcome === "open" || operation.pnlType === "unrealized";
}

export function splitStudyOperations(study: StudyViewModel): {
  closed: StudyOperation[];
  open: StudyOperation[];
} {
  const operations = study.operations ?? [];
  const closed: StudyOperation[] = [];
  const open: StudyOperation[] = [];
  for (const operation of operations) {
    if (operationIsOpen(operation)) open.push(operation);
    else closed.push(operation);
  }
  return { closed, open };
}

export function sumOperationPnl(operations: StudyOperation[]): number | null {
  if (operations.length === 0) return null;
  let sum = 0;
  let measured = 0;
  for (const operation of operations) {
    if (operation.netPnl != null && Number.isFinite(operation.netPnl)) {
      sum += operation.netPnl;
      measured += 1;
    }
  }
  return measured > 0 ? sum : null;
}

export function studySeriesStatus(
  points: StudyPoint[] | null,
): "complete" | "partial" | "absent" {
  if (points == null || points.length === 0) return "absent";
  return points.some((point) => point.value == null) ? "partial" : "complete";
}

export function studyCurveSegments(
  points: StudyPoint[] | null,
): { day: string | null; value: number }[][] {
  if (!points) return [];
  const segments: { day: string | null; value: number }[][] = [];
  let current: { day: string | null; value: number }[] = [];
  for (const point of points) {
    if (point.value == null || !Number.isFinite(point.value)) {
      if (current.length > 0) {
        segments.push(current);
        current = [];
      }
      continue;
    }
    current.push({ day: point.day, value: point.value });
  }
  if (current.length > 0) segments.push(current);
  return segments;
}

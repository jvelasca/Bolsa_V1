/**
 * Lectores fail-closed del DTO Sim Walk (S4).
 * No inventan métricas ni interpolan días: hueco = «Sin dato todavía».
 */

import type { components } from "@/api/schema";
import { SIM_WALK_HONESTY_LABEL } from "@/features/auto-sim-walk/sim-walk-honesty";

export type DiaDSimRunDto = components["schemas"]["DiaDSimRunDto"];

export const SIM_WALK_GAP = "Sin dato todavía" as const;

export const SIM_WALK_ACTIVE_STATUSES = new Set(["queued", "running"]);

/** Tope de poll con run en cola (worker OFF no avanza). */
export const SIM_WALK_QUEUED_POLL_CAP_MS = 5 * 60 * 1000;

/** Tope de poll con run en curso. */
export const SIM_WALK_RUNNING_POLL_CAP_MS = 60 * 60 * 1000;

export const SIM_WALK_LIST_POLL_MS = 2500;
export const SIM_WALK_DETAIL_POLL_MS = 2000;

export const SIM_WALK_POLL_PAUSED_QUEUED =
  "Se ha dejado de refrescar: el run sigue en cola (motor apagado o sin avance). Pulsa Reanudar para volver a consultar." as const;

export type SimWalkFill = {
  symbol: string | null;
  side: string | null;
  quantity: number | null;
  open: number | null;
  fillPrice: number | null;
  commission: number | null;
  decisionDay: string | null;
  decisionPrice: number | null;
  cashDelta: number | null;
  status: string | null;
  exitReasonCodes: string[];
};

export type SimWalkQueuedFill = {
  symbol: string | null;
  side: string | null;
  quantity: number | null;
  fillDay: string | null;
  decisionDay: string | null;
  status: string | null;
};

export type SimWalkDailyRow = {
  day: string;
  cash: number | null;
  equity: number | null;
  positions: Record<string, number>;
  marks: Record<string, number>;
  fills: SimWalkFill[];
  approvedBuys: string[];
  approvedSells: string[];
  exitReasonCodes: string[];
  queuedFills: SimWalkQueuedFill[];
  vetoReasonCodes: string[];
  faVetoes?: string[];
  regime: string | null;
  decisions: number | null;
  daySpent: number | null;
  weekSpent: number | null;
};

export type SimWalkProgress = {
  day: string | null;
  index: number | null;
  usedTradingDays: number | null;
  requestedTradingDays: number | null;
};

export type SimWalkWindow = {
  t0: string;
  t1: string;
};

export type SimWalkEffectiveWindow = SimWalkWindow & {
  sessions: number | null;
};

export type SimWalkWindowBackfill = {
  attempted: boolean | null;
  status: string | null;
  detail: string | null;
};

export type SimWalkWindowFallback = {
  limited: boolean;
  reasons: string[];
  backfill: SimWalkWindowBackfill | null;
};

export type SimWalkResultView = {
  honestyLabel: string | null;
  barsSource: string | null;
  labPoolSource: string | null;
  labPoolMaxPerSymbol: number | null;
  valueSymbol: string | null;
  schemaVersion: string | null;
  truncated: boolean | null;
  aborted: boolean | null;
  metrics: Record<string, unknown> | null;
  strategyIdentity: Record<string, unknown> | null;
  policyIdentity: Record<string, unknown> | null;
  bindingContext: Record<string, Record<string, unknown>> | null;
  requestedWindow: SimWalkWindow | null;
  effectiveWindow: SimWalkEffectiveWindow | null;
  windowFallback: SimWalkWindowFallback | null;
  declaredGaps: string[];
  notes: string[];
  dailyCurve: SimWalkDailyRow[];
  signalEvalStats: Record<string, unknown> | null;
  contrast: unknown[] | null;
  decisionContrast: Record<string, unknown> | null;
  qualityGate?: Record<string, unknown> | null;
  studyFunnel?: Record<string, unknown> | null;
  studyFunnelHistory?: unknown[] | null;
  studyExperiment?: string | null;
  priceBasis?: string | null;
  faVetoDays?: number | null;
  studyCheckpoints?: unknown[] | null;
  feedbackJournal?: unknown[] | null;
  feedbackApplied?: boolean | null;
  openPositionRecommendation?: Record<string, unknown> | null;
};

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  return value as Record<string, unknown>;
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function asString(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function asStringList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value
    .filter(
      (item): item is string =>
        typeof item === "string" && Boolean(item.trim()),
    )
    .map((item) => item.trim());
}

export function isSimWalkActive(status: string | null | undefined): boolean {
  return SIM_WALK_ACTIVE_STATUSES.has(
    String(status ?? "")
      .trim()
      .toLowerCase(),
  );
}

/**
 * Intervalo de refetch o `false` si el estado es terminal o se agotó el tope.
 * `pollStartedAtMs` = instante en que el panel empezó a pollar este run activo.
 */
export function simWalkRefetchIntervalMs(
  status: string | null | undefined,
  pollStartedAtMs: number | null,
  nowMs: number,
  intervalMs: number,
): number | false {
  const normalized = String(status ?? "")
    .trim()
    .toLowerCase();
  if (!SIM_WALK_ACTIVE_STATUSES.has(normalized)) return false;
  if (pollStartedAtMs == null) return intervalMs;
  const elapsed = Math.max(0, nowMs - pollStartedAtMs);
  const cap =
    normalized === "queued"
      ? SIM_WALK_QUEUED_POLL_CAP_MS
      : SIM_WALK_RUNNING_POLL_CAP_MS;
  if (elapsed >= cap) return false;
  return intervalMs;
}

export function isSimWalkPollPaused(
  status: string | null | undefined,
  pollStartedAtMs: number | null,
  nowMs: number,
): boolean {
  const normalized = String(status ?? "")
    .trim()
    .toLowerCase();
  if (!SIM_WALK_ACTIVE_STATUSES.has(normalized)) return false;
  if (pollStartedAtMs == null) return false;
  const cap =
    normalized === "queued"
      ? SIM_WALK_QUEUED_POLL_CAP_MS
      : SIM_WALK_RUNNING_POLL_CAP_MS;
  return nowMs - pollStartedAtMs >= cap;
}

export function parseSimWalkProgress(raw: unknown): SimWalkProgress {
  const rec = asRecord(raw);
  if (!rec) {
    return {
      day: null,
      index: null,
      usedTradingDays: null,
      requestedTradingDays: null,
    };
  }
  return {
    day: asString(rec.day),
    index: asNumber(rec.index),
    usedTradingDays: asNumber(rec.usedTradingDays),
    requestedTradingDays: asNumber(rec.requestedTradingDays),
  };
}

export function formatSimWalkProgress(progress: SimWalkProgress): string {
  const used = progress.usedTradingDays;
  const total = progress.requestedTradingDays;
  if (used == null && total == null && !progress.day) return SIM_WALK_GAP;
  const parts: string[] = [];
  if (used != null && total != null) {
    parts.push(`${used} / ${total} días`);
  } else if (used != null) {
    parts.push(`${used} días usados`);
  } else if (total != null) {
    parts.push(`tope ${total} días`);
  }
  if (progress.day) parts.push(`último día ${progress.day}`);
  return parts.join(" · ") || SIM_WALK_GAP;
}

function parseBindingContext(
  raw: unknown,
): Record<string, Record<string, unknown>> | null {
  const rec = asRecord(raw);
  if (!rec) return null;
  const out: Record<string, Record<string, unknown>> = {};
  for (const [key, value] of Object.entries(rec)) {
    const row = asRecord(value);
    if (row) out[key] = row;
  }
  return Object.keys(out).length > 0 ? out : null;
}

function parseNumberRecord(raw: unknown): Record<string, number> {
  const rec = asRecord(raw) ?? {};
  const out: Record<string, number> = {};
  for (const [key, value] of Object.entries(rec)) {
    const num = asNumber(value);
    if (num != null) out[key] = num;
  }
  return out;
}

function parseFill(raw: unknown): SimWalkFill | null {
  const rec = asRecord(raw);
  if (!rec) return null;
  return {
    symbol: asString(rec.symbol),
    side: asString(rec.side),
    quantity: asNumber(rec.quantity),
    open: asNumber(rec.open),
    fillPrice: asNumber(rec.fillPrice),
    commission: asNumber(rec.commission),
    decisionDay: asString(rec.decisionDay),
    decisionPrice: asNumber(rec.decisionPrice),
    cashDelta: asNumber(rec.cashDelta),
    status: asString(rec.status),
    exitReasonCodes: asStringList(rec.exitReasonCodes),
  };
}

function parseQueuedFill(raw: unknown): SimWalkQueuedFill | null {
  const rec = asRecord(raw);
  if (!rec) return null;
  return {
    symbol: asString(rec.symbol),
    side: asString(rec.side),
    quantity: asNumber(rec.quantity),
    fillDay: asString(rec.fillDay),
    decisionDay: asString(rec.decisionDay),
    status: asString(rec.status),
  };
}

function parseDailyRow(raw: unknown): SimWalkDailyRow | null {
  const rec = asRecord(raw);
  if (!rec) return null;
  const day = asString(rec.day);
  if (!day) return null;
  const rawFills = Array.isArray(rec.fills) ? rec.fills : [];
  const fills = rawFills
    .map(parseFill)
    .filter((fill): fill is SimWalkFill => fill != null);
  const rawQueued = Array.isArray(rec.queuedFills) ? rec.queuedFills : [];
  const queuedFills = rawQueued
    .map(parseQueuedFill)
    .filter((fill): fill is SimWalkQueuedFill => fill != null);
  return {
    day,
    cash: asNumber(rec.cash),
    equity: asNumber(rec.equity),
    positions: parseNumberRecord(rec.positions),
    marks: parseNumberRecord(rec.marks),
    fills,
    approvedBuys: asStringList(rec.approvedBuys),
    approvedSells: asStringList(rec.approvedSells),
    exitReasonCodes: asStringList(rec.exitReasonCodes),
    queuedFills,
    vetoReasonCodes: asStringList(rec.vetoReasonCodes),
    faVetoes: asStringList(rec.faVetoes),
    regime: asString(rec.regime),
    decisions: asNumber(rec.decisions),
    daySpent: asNumber(rec.daySpent),
    weekSpent: asNumber(rec.weekSpent),
  };
}

function parseWindow(raw: unknown): SimWalkWindow | null {
  const rec = asRecord(raw);
  if (!rec) return null;
  const t0 = asString(rec.t0);
  const t1 = asString(rec.t1);
  if (!t0 || !t1) return null;
  return { t0, t1 };
}

function parseEffectiveWindow(raw: unknown): SimWalkEffectiveWindow | null {
  const base = parseWindow(raw);
  if (!base) return null;
  const rec = asRecord(raw);
  return { ...base, sessions: asNumber(rec?.sessions) };
}

function parseWindowFallback(raw: unknown): SimWalkWindowFallback | null {
  const rec = asRecord(raw);
  if (!rec) return null;
  const backfillRec = asRecord(rec.backfill);
  return {
    limited: rec.limited === true,
    reasons: asStringList(rec.reasons),
    backfill: backfillRec
      ? {
          attempted:
            typeof backfillRec.attempted === "boolean"
              ? backfillRec.attempted
              : null,
          status: asString(backfillRec.status),
          detail: asString(backfillRec.detail),
        }
      : null,
  };
}

export function parseSimWalkResult(raw: unknown): SimWalkResultView {
  const rec = asRecord(raw);
  if (!rec) {
    return {
      honestyLabel: null,
      barsSource: null,
      labPoolSource: null,
      labPoolMaxPerSymbol: null,
      valueSymbol: null,
      schemaVersion: null,
      truncated: null,
      aborted: null,
      metrics: null,
      strategyIdentity: null,
      policyIdentity: null,
      bindingContext: null,
      requestedWindow: null,
      effectiveWindow: null,
      windowFallback: null,
      declaredGaps: [],
      notes: [],
      dailyCurve: [],
      signalEvalStats: null,
      contrast: null,
      decisionContrast: null,
      qualityGate: null,
      studyFunnel: null,
      studyFunnelHistory: null,
      studyExperiment: null,
      priceBasis: null,
      faVetoDays: null,
      studyCheckpoints: null,
      feedbackJournal: null,
      feedbackApplied: null,
      openPositionRecommendation: null,
    };
  }
  const curveRaw = rec.dailyCurve;
  const dailyCurve = Array.isArray(curveRaw)
    ? curveRaw
        .map(parseDailyRow)
        .filter((row): row is SimWalkDailyRow => row != null)
    : [];
  const metrics = asRecord(rec.metrics);
  const contrast = Array.isArray(rec.contrast) ? rec.contrast : null;
  return {
    honestyLabel: asString(rec.honestyLabel),
    barsSource: asString(rec.barsSource),
    labPoolSource: asString(rec.labPoolSource),
    labPoolMaxPerSymbol: asNumber(rec.labPoolMaxPerSymbol),
    valueSymbol: asString(rec.valueSymbol),
    schemaVersion: asString(rec.schemaVersion),
    truncated: typeof rec.truncated === "boolean" ? rec.truncated : null,
    aborted: typeof rec.aborted === "boolean" ? rec.aborted : null,
    metrics,
    strategyIdentity: asRecord(rec.strategyIdentity),
    policyIdentity: asRecord(rec.policyIdentity),
    bindingContext: parseBindingContext(rec.bindingContext),
    requestedWindow: parseWindow(rec.requestedWindow),
    effectiveWindow: parseEffectiveWindow(rec.effectiveWindow),
    windowFallback: parseWindowFallback(rec.windowFallback),
    declaredGaps: asStringList(rec.declaredGaps),
    notes: asStringList(rec.notes),
    dailyCurve,
    signalEvalStats: asRecord(rec.signalEvalStats),
    contrast,
    decisionContrast: asRecord(rec.decisionContrast),
    qualityGate: asRecord(rec.qualityGate),
    studyFunnel: asRecord(rec.studyFunnel),
    studyFunnelHistory: Array.isArray(rec.studyFunnelHistory)
      ? rec.studyFunnelHistory
      : null,
    studyExperiment: asString(rec.studyExperiment),
    priceBasis: asString(rec.priceBasis),
    faVetoDays: asNumber(rec.faVetoDays),
    studyCheckpoints: Array.isArray(rec.studyCheckpoints)
      ? rec.studyCheckpoints
      : null,
    feedbackJournal: Array.isArray(rec.feedbackJournal)
      ? rec.feedbackJournal
      : null,
    feedbackApplied:
      typeof rec.feedbackApplied === "boolean" ? rec.feedbackApplied : null,
    openPositionRecommendation: asRecord(rec.openPositionRecommendation),
  };
}

const WINDOW_FALLBACK_REASON_COPY: Record<string, string> = {
  calendar_coverage_start:
    "el calendario versionado no cubre fechas anteriores a su inicio de cobertura",
  calendar_coverage_end:
    "el calendario versionado no cubre fechas posteriores a su fin de cobertura",
  strategy_pit_available_from:
    "no hay estrategia PIT resoluble para el valor antes de esa fecha",
  funnel_warmup_sessions:
    "el embudo walk-forward necesita 60 sesiones previas; el inicio se desplazó y se declara",
  bars_history_start: "las barras históricas disponibles empiezan más tarde",
  liquidity_lookback_min_sessions:
    "faltan sesiones previas para completar la liquidez mínima (20 sesiones ≤ DÍA-D)",
  bars_gap_skipped:
    "se omitieron sesiones sin barra para usar el tramo contiguo disponible",
  bars_history_end: "no hay barra disponible hasta la fecha fin solicitada",
  max_trading_days_safety_cap:
    "se alcanzó el tope de seguridad de sesiones de la simulación",
  backfill_failed:
    "el proveedor falló al intentar completar el histórico faltante",
  backfill_unavailable:
    "el proveedor de histórico no estaba disponible para completar el rango",
};

export function formatWindowFallbackReason(reason: string): string {
  const key = reason.trim();
  return WINDOW_FALLBACK_REASON_COPY[key] ?? key;
}

export function formatWindowFallbackWarning(
  result: SimWalkResultView,
  opts?: {
    requestedWindow?: SimWalkWindow | null;
    effectiveWindow?: SimWalkEffectiveWindow | null;
  },
): string | null {
  const fallback = result.windowFallback;
  if (!fallback?.limited) return null;
  const requested = result.requestedWindow ?? opts?.requestedWindow ?? null;
  const effective = result.effectiveWindow ?? opts?.effectiveWindow ?? null;
  const sessions =
    effective?.sessions ??
    (result.dailyCurve.length > 0 ? result.dailyCurve.length : null);
  const reqLabel =
    requested != null ? `${requested.t0} → ${requested.t1}` : SIM_WALK_GAP;
  const effLabel =
    effective != null ? `${effective.t0} → ${effective.t1}` : SIM_WALK_GAP;
  const parts = [
    `No se ha podido simular el rango total solicitado. Solicitado: ${reqLabel}.`,
    `Simulado con el máximo de datos disponible: ${effLabel}${
      sessions != null ? ` (${sessions} sesiones)` : ""
    }.`,
  ];
  if (fallback.reasons.length > 0) {
    parts.push(
      `Motivos: ${fallback.reasons.map(formatWindowFallbackReason).join("; ")}.`,
    );
  }
  const backfill = fallback.backfill;
  if (backfill?.attempted) {
    const detail = backfill.detail ? ` (${backfill.detail})` : "";
    if (backfill.status === "completed") {
      parts.push(
        `Se completó el histórico faltante con el proveedor${detail}.`,
      );
    } else {
      parts.push(
        `Se intentó completar histórico con el proveedor y no fue posible (estado: ${
          backfill.status ?? "desconocido"
        })${detail}.`,
      );
    }
  }
  return parts.join(" ");
}

/** Aliases compatibles para métricas (backend actual primero). */
export const SIM_WALK_METRIC_KEYS = {
  netReturn: ["netReturnPct", "totalReturn", "netReturn"],
  maxDrawdown: ["maxDrawdownPct", "maxDrawdown"],
  sharpe: ["sharpeRatio"],
  buyHold: ["buyHoldReturnPct", "buyHoldReturn"],
  excessVsBuyHold: ["excessVsBuyHoldPct", "excessVsBuyHold"],
} as const;

export function metricNumber(
  metrics: Record<string, unknown> | null,
  kind: keyof typeof SIM_WALK_METRIC_KEYS,
): number | null {
  if (!metrics) return null;
  for (const key of SIM_WALK_METRIC_KEYS[kind]) {
    const value = asNumber(metrics[key]);
    if (value != null) return value;
  }
  return null;
}

export function formatMetricValue(value: unknown): string {
  if (value == null) return SIM_WALK_GAP;
  if (typeof value === "number" && Number.isFinite(value)) {
    return Number.isInteger(value) ? String(value) : value.toFixed(4);
  }
  if (typeof value === "string" && value.trim()) return value.trim();
  if (typeof value === "boolean") return value ? "sí" : "no";
  return SIM_WALK_GAP;
}

export function formatOptionalNumber(value: number | null): string {
  if (value == null) return SIM_WALK_GAP;
  return formatMetricValue(value);
}

export function honestyLabelOrDefault(label: string | null): string {
  return label ?? SIM_WALK_HONESTY_LABEL;
}

export const STUDY_EXPERIMENT_WALK_FORWARD = "walk_forward" as const;
export const STUDY_EXPERIMENT_COUNTERFACTUAL = "counterfactual" as const;

export const STUDY_EXPERIMENT_LABEL_WALK_FORWARD =
  "Walk-forward: catálogo actual evaluado históricamente" as const;
export const STUDY_EXPERIMENT_LABEL_COUNTERFACTUAL =
  "Contrafactual: reglas de hoy hacia atrás" as const;

/**
 * Etiqueta humana del experimento del viaje por valor.
 * No infiere contrafactual ni walk-forward si falta el dato: declara hueco.
 * La única fuente es `studyExperiment`; `honestyLabel` no se usa como sustituto.
 */
export function studyExperimentLabel(
  experiment: string | null | undefined,
): string {
  const key = String(experiment ?? "").trim();
  if (key === STUDY_EXPERIMENT_WALK_FORWARD) {
    return STUDY_EXPERIMENT_LABEL_WALK_FORWARD;
  }
  if (key === STUDY_EXPERIMENT_COUNTERFACTUAL) {
    return STUDY_EXPERIMENT_LABEL_COUNTERFACTUAL;
  }
  return SIM_WALK_GAP;
}

export function parseUniverse(raw: string): string[] {
  return raw
    .split(/[\s,;]+/)
    .map((item) => item.trim().toUpperCase())
    .filter(Boolean);
}

export function defaultSimWalkWindow(): { t0: string; t1: string } {
  const t1 = new Date();
  const t0 = new Date(t1);
  t0.setUTCMonth(t0.getUTCMonth() - 12);
  return {
    t0: t0.toISOString().slice(0, 10),
    t1: t1.toISOString().slice(0, 10),
  };
}

export function statusLabel(status: string): string {
  switch (status) {
    case "queued":
      return "En cola";
    case "running":
      return "En curso";
    case "completed":
      return "Terminado";
    case "failed":
      return "Fallido";
    case "cancelled":
      return "Cancelado";
    default:
      return status || SIM_WALK_GAP;
  }
}

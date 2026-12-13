/**
 * Lectores fail-closed del DTO Sim Walk (S4).
 * No inventan métricas ni interpolan días: hueco = «Sin dato todavía».
 */

import type { components } from "@/api/schema";
import { SIM_WALK_HONESTY_LABEL } from "@/features/auto-sim-walk/sim-walk-honesty";

export type DiaDSimRunDto = components["schemas"]["DiaDSimRunDto"];

export const SIM_WALK_GAP = "Sin dato todavía" as const;

export const SIM_WALK_ACTIVE_STATUSES = new Set(["queued", "running"]);

export type SimWalkDailyRow = {
  day: string;
  cash: number | null;
  equity: number | null;
  positions: Record<string, number>;
  fills: unknown[];
  approvedBuys: string[];
  approvedSells: string[];
  vetoReasonCodes: string[];
  regime: string | null;
  decisions: number | null;
};

export type SimWalkProgress = {
  day: string | null;
  index: number | null;
  usedTradingDays: number | null;
  requestedTradingDays: number | null;
};

export type SimWalkResultView = {
  honestyLabel: string | null;
  barsSource: string | null;
  schemaVersion: string | null;
  truncated: boolean | null;
  aborted: boolean | null;
  metrics: Record<string, unknown> | null;
  notes: string[];
  dailyCurve: SimWalkDailyRow[];
  signalEvalStats: Record<string, unknown> | null;
  contrast: unknown[] | null;
  decisionContrast: Record<string, unknown> | null;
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

function parseDailyRow(raw: unknown): SimWalkDailyRow | null {
  const rec = asRecord(raw);
  if (!rec) return null;
  const day = asString(rec.day);
  if (!day) return null;
  const positionsRec = asRecord(rec.positions) ?? {};
  const positions: Record<string, number> = {};
  for (const [key, value] of Object.entries(positionsRec)) {
    const qty = asNumber(value);
    if (qty != null) positions[key] = qty;
  }
  return {
    day,
    cash: asNumber(rec.cash),
    equity: asNumber(rec.equity),
    positions,
    fills: Array.isArray(rec.fills) ? rec.fills : [],
    approvedBuys: asStringList(rec.approvedBuys),
    approvedSells: asStringList(rec.approvedSells),
    vetoReasonCodes: asStringList(rec.vetoReasonCodes),
    regime: asString(rec.regime),
    decisions: asNumber(rec.decisions),
  };
}

export function parseSimWalkResult(raw: unknown): SimWalkResultView {
  const rec = asRecord(raw);
  if (!rec) {
    return {
      honestyLabel: null,
      barsSource: null,
      schemaVersion: null,
      truncated: null,
      aborted: null,
      metrics: null,
      notes: [],
      dailyCurve: [],
      signalEvalStats: null,
      contrast: null,
      decisionContrast: null,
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
    schemaVersion: asString(rec.schemaVersion),
    truncated: typeof rec.truncated === "boolean" ? rec.truncated : null,
    aborted: typeof rec.aborted === "boolean" ? rec.aborted : null,
    metrics,
    notes: asStringList(rec.notes),
    dailyCurve,
    signalEvalStats: asRecord(rec.signalEvalStats),
    contrast,
    decisionContrast: asRecord(rec.decisionContrast),
  };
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

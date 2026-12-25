/**
 * Realimentación de la simulación DÍA-D por valor (lectura fail-closed).
 *
 * - `valueVerdict`: veredicto del run calculado en servidor (CONFIRMED / REFUTED /
 *   INCONCLUSIVE) con la señal gobernada propuesta (`dia_d_confirmed` / `dia_d_refuted`).
 * - `feedbackActions`: lo que la política ajustó DENTRO de la simulación (en memoria,
 *   nunca escrito en la política activa).
 *
 * Si el run es anterior al veredicto en servidor, se deriva aquí con los mismos umbrales.
 * Nada de esto se aplica solo: la UI exige confirmación explícita.
 */

import {
  metricNumber,
  type SimWalkResultView,
} from "@/features/auto-sim-walk/sim-walk-model";

export const VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS = 2;

export type ValueVerdictKind = "CONFIRMED" | "REFUTED" | "INCONCLUSIVE";

export type ValueFeedbackSignal =
  | "dia_d_confirmed"
  | "dia_d_refuted"
  | "relab_enqueued";

export type ValueProposedAction = {
  kind: ValueFeedbackSignal;
  label: string;
  detail: string;
};

export type ValueVerdictView = {
  verdict: ValueVerdictKind;
  signal: "dia_d_confirmed" | "dia_d_refuted" | null;
  reason: string;
  netReturnPct: number | null;
  excessVsBuyHoldPct: number | null;
  closedRoundTrips: number;
  minClosedRoundTrips: number;
  strategyDefinitionId: string | null;
  strategyVersion: string | null;
  proposedActions: ValueProposedAction[];
  source: "server" | "client";
};

export type SimFeedbackActionView = {
  kind: string;
  applied: boolean | null;
  reason: string | null;
  weightMultiplier: number | null;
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

const ACTION_COPY: Record<
  ValueFeedbackSignal,
  { label: string; detail: string }
> = {
  dia_d_confirmed: {
    label: "Confirmar estrategia del valor",
    detail:
      "Registra que la estrategia batió a comprar y mantener desde el DÍA-D: la política puede volver a darle peso normal o levantar un bloqueo previo.",
  },
  dia_d_refuted: {
    label: "Refutar estrategia del valor",
    detail:
      "Registra que la estrategia NO funcionó desde el DÍA-D: la política reduce su peso o congela compras nuevas de este valor según sus reglas.",
  },
  relab_enqueued: {
    label: "Encolar re-lab (reoptimizar parámetros)",
    detail:
      "Pide al laboratorio recalcular los mejores parámetros del valor con datos hasta hoy, para adaptarse al momento actual.",
  },
};

export function proposedActionFor(
  kind: ValueFeedbackSignal,
): ValueProposedAction {
  return { kind, ...ACTION_COPY[kind] };
}

function closedRoundTripsOf(result: SimWalkResultView): number {
  const trips = result.metrics?.closedRoundTrips;
  return Array.isArray(trips) ? trips.length : 0;
}

function strategyIdOf(result: SimWalkResultView): {
  id: string | null;
  version: string | null;
} {
  const identity = result.strategyIdentity;
  const seed = asRecord(identity?.seed);
  return {
    id:
      asString(identity?.strategyDefinitionId) ??
      asString(seed?.strategyDefinitionId),
    version:
      asString(identity?.strategyVersion) ?? asString(seed?.strategyVersion),
  };
}

export function deriveValueVerdict(
  result: SimWalkResultView,
): ValueVerdictView {
  const net = metricNumber(result.metrics, "netReturn");
  const excess = metricNumber(result.metrics, "excessVsBuyHold");
  const closed = closedRoundTripsOf(result);
  const strategy = strategyIdOf(result);
  const base = {
    netReturnPct: net,
    excessVsBuyHoldPct: excess,
    closedRoundTrips: closed,
    minClosedRoundTrips: VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS,
    strategyDefinitionId: strategy.id,
    strategyVersion: strategy.version,
    source: "client" as const,
  };
  if (net == null || excess == null) {
    return {
      ...base,
      verdict: "INCONCLUSIVE",
      signal: null,
      reason: "metrics_missing",
      proposedActions: [proposedActionFor("relab_enqueued")],
    };
  }
  if (closed < VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS) {
    return {
      ...base,
      verdict: "INCONCLUSIVE",
      signal: null,
      reason: "insufficient_closed_round_trips",
      proposedActions: [proposedActionFor("relab_enqueued")],
    };
  }
  if (net > 0 && excess > 0) {
    return {
      ...base,
      verdict: "CONFIRMED",
      signal: "dia_d_confirmed",
      reason: "beats_buy_and_hold",
      proposedActions: [proposedActionFor("dia_d_confirmed")],
    };
  }
  if (net < 0 || excess < 0) {
    return {
      ...base,
      verdict: "REFUTED",
      signal: "dia_d_refuted",
      reason: net < 0 ? "negative_net_return" : "lags_buy_and_hold",
      proposedActions: [
        proposedActionFor("dia_d_refuted"),
        proposedActionFor("relab_enqueued"),
      ],
    };
  }
  return {
    ...base,
    verdict: "INCONCLUSIVE",
    signal: null,
    reason: "flat_result",
    proposedActions: [proposedActionFor("relab_enqueued")],
  };
}

const SIGNALS = new Set<ValueFeedbackSignal>([
  "dia_d_confirmed",
  "dia_d_refuted",
  "relab_enqueued",
]);

function parseProposed(raw: unknown): ValueProposedAction[] {
  if (!Array.isArray(raw)) return [];
  const out: ValueProposedAction[] = [];
  for (const item of raw) {
    const kind = asString(asRecord(item)?.kind) as ValueFeedbackSignal | null;
    if (kind && SIGNALS.has(kind)) out.push(proposedActionFor(kind));
  }
  return out;
}

export function parseValueVerdict(
  rawResult: unknown,
  result: SimWalkResultView,
): ValueVerdictView {
  const rec = asRecord(asRecord(rawResult)?.valueVerdict);
  if (!rec) return deriveValueVerdict(result);
  const verdict = asString(rec.verdict);
  if (
    verdict !== "CONFIRMED" &&
    verdict !== "REFUTED" &&
    verdict !== "INCONCLUSIVE"
  ) {
    return deriveValueVerdict(result);
  }
  const signal = asString(rec.signal);
  const fallback = strategyIdOf(result);
  return {
    verdict,
    signal:
      signal === "dia_d_confirmed" || signal === "dia_d_refuted"
        ? signal
        : null,
    reason: asString(rec.reason) ?? "",
    netReturnPct: asNumber(rec.netReturnPct),
    excessVsBuyHoldPct: asNumber(rec.excessVsBuyHoldPct),
    closedRoundTrips: asNumber(rec.closedRoundTrips) ?? 0,
    minClosedRoundTrips:
      asNumber(rec.minClosedRoundTrips) ?? VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS,
    strategyDefinitionId: asString(rec.strategyDefinitionId) ?? fallback.id,
    strategyVersion: asString(rec.strategyVersion) ?? fallback.version,
    proposedActions: parseProposed(rec.proposedActions),
    source: "server",
  };
}

export function parseSimFeedbackActions(
  rawResult: unknown,
): SimFeedbackActionView[] {
  const rows = asRecord(rawResult)?.feedbackActions;
  if (!Array.isArray(rows)) return [];
  const out: SimFeedbackActionView[] = [];
  for (const row of rows) {
    const rec = asRecord(row);
    const kind = asString(rec?.kind);
    if (!rec || !kind) continue;
    out.push({
      kind,
      applied: typeof rec.applied === "boolean" ? rec.applied : null,
      reason: asString(rec.reason),
      weightMultiplier: asNumber(rec.weightMultiplier),
    });
  }
  return out;
}

export const VALUE_VERDICT_COPY: Record<
  ValueVerdictKind,
  { title: string; tone: string; band: "favorable" | "adverse" | "incomplete" }
> = {
  CONFIRMED: {
    title: "Funciona: la operativa AUTO batió a comprar y mantener",
    tone: "border-emerald-500/50 bg-emerald-500/10 text-emerald-900 dark:text-emerald-100",
    band: "favorable",
  },
  REFUTED: {
    title: "No funciona: la operativa AUTO no compensó desde el DÍA-D",
    tone: "border-red-500/50 bg-red-500/10 text-red-900 dark:text-red-100",
    band: "adverse",
  },
  INCONCLUSIVE: {
    title: "Sin evidencia suficiente para decidir",
    tone: "border-amber-500/50 bg-amber-500/10 text-amber-900 dark:text-amber-100",
    band: "incomplete",
  },
};

export const VALUE_VERDICT_REASON_COPY: Record<string, string> = {
  metrics_missing: "El run no devolvió rentabilidad o comparación con B&H.",
  insufficient_closed_round_trips:
    "Hay menos operaciones cerradas que el mínimo para juzgar la estrategia.",
  beats_buy_and_hold:
    "Rentabilidad neta positiva y por encima de comprar y mantener.",
  negative_net_return: "La rentabilidad neta desde el DÍA-D es negativa.",
  lags_buy_and_hold: "Ganó menos que simplemente comprar y mantener el valor.",
  flat_result: "Resultado plano: ni gana ni pierde frente a B&H.",
};

/**
 * AUTO Operational Monitor (M1) — view model puro del DTO canónico.
 *
 * La UI NO re-ordena ni completa pasos: pinta el DTO tal cual. Este módulo sólo aporta
 * etiquetas, tonos y formateo honesto (un valor no medido viaja `null` + `measurement`;
 * la UI lo rotula "NO MEDIDO", nunca lo muestra como `0`).
 *
 * Camino: `DOMAIN EVENT → PERSISTED OPERATIONAL STATE → CANONICAL DTO → UI`.
 *
 * @see packages/py/application/src/bolsa_application/auto_operational_monitor.py
 */

import type { DataQualityContractV1 } from "./data-quality-contract.js";

export const AUTO_MONITOR_STEP_ORDER = [
  "SIGNAL",
  "TOP_N",
  "RISK",
  "RESERVATION",
  "ORDER",
  "FILL",
  "PROTECTION",
  "SETTLEMENT",
  "CYCLE_CLOSED",
] as const;

export type AutoMonitorStepId = (typeof AUTO_MONITOR_STEP_ORDER)[number];

export type AutoMonitorStepState = "reached" | "pending" | "absent" | "unknown";
export type AutoMonitorMeasurement = "COMPLETE" | "PARTIAL" | "UNKNOWN";

export const AUTO_MONITOR_STEP_LABELS: Record<string, string> = {
  SIGNAL: "Señal",
  TOP_N: "TOP-N",
  RISK: "Riesgo",
  RESERVATION: "Reserva",
  ORDER: "Orden",
  FILL: "Fill",
  PROTECTION: "Protección",
  SETTLEMENT: "Liquidación",
  CYCLE_CLOSED: "Ciclo cerrado",
};

const STEP_STATE_LABELS: Record<AutoMonitorStepState, string> = {
  reached: "alcanzado",
  pending: "pendiente",
  absent: "ausente",
  unknown: "no medido",
};

const STEP_STATE_TONES: Record<AutoMonitorStepState, string> = {
  reached: "text-emerald-600 dark:text-emerald-400",
  pending: "text-muted-foreground",
  absent: "text-destructive",
  unknown: "text-amber-600 dark:text-amber-400",
};

const DOT_TONES: Record<AutoMonitorStepState, string> = {
  reached: "bg-emerald-500",
  pending: "bg-muted-foreground/40",
  absent: "bg-destructive",
  unknown: "bg-amber-500",
};

export const NO_MEASUREMENT_LABEL = "NO MEDIDO";

/**
 * N-155-1 — dirección de un ciclo en TRI-ESTADO. `long`/`short` solo con el hecho de la
 * reserva de ENTRADA; `null`/ausente es un hueco declarado («Sin dato todavía»), nunca
 * «Largo» por defecto: un ciclo sin entrada en la ventana no tiene dirección afirmable.
 */
export function directionLabelFor(
  direction: string | null | undefined,
): string {
  const text = (direction ?? "").trim().toLowerCase();
  if (text === "long") return "Largo";
  if (text === "short") return "Corto";
  return CYCLE_STATUS_UNMEASURED;
}

/** Estado visible de un ciclo. No afirma una etapa que los pasos no han alcanzado. */
export const CYCLE_STATUS_UNMEASURED = "Sin dato todavía";
export const CYCLE_STATUS_CLOSED = "Cerrada";
export const CYCLE_STATUS_PRICE_APPLIED = "Precio aplicado";
export const CYCLE_STATUS_ORDER_NOTED = "Orden anotada";
export const CYCLE_STATUS_RESERVED = "Apartada";

type CycleStatusInput = {
  closed?: boolean | null;
  closedMeasurement?: string | null;
  steps?: readonly { id: string; state: string }[] | null;
};

function stepReached(
  steps: readonly { id: string; state: string }[],
  id: string,
): boolean {
  return steps.some((step) => step.id === id && step.state === "reached");
}

/**
 * Etiqueta de primer nivel de un ciclo, copiada de `closed` y de los pasos ya presentes.
 * No recalcula cantidades. Una medición incompleta no se llama abierta ni cerrada.
 */
export function cycleStatusLabel(cycle: CycleStatusInput): string {
  if (
    cycle.closed === null ||
    cycle.closed === undefined ||
    (cycle.closedMeasurement ?? "COMPLETE") !== "COMPLETE"
  ) {
    return CYCLE_STATUS_UNMEASURED;
  }
  if (cycle.closed) return CYCLE_STATUS_CLOSED;
  const steps = cycle.steps ?? [];
  if (stepReached(steps, "FILL")) return CYCLE_STATUS_PRICE_APPLIED;
  if (stepReached(steps, "ORDER")) return CYCLE_STATUS_ORDER_NOTED;
  return CYCLE_STATUS_RESERVED;
}

export type AutoMonitorFactV1 = {
  key: string;
  value: unknown;
  measurement: string;
};

export type AutoMonitorStepV1 = {
  id: string;
  state: string;
  at?: string | null;
  measurement: string;
  facts: AutoMonitorFactV1[];
  note?: string | null;
};

/** F2-2 — decisión de cartera durable del ciclo (leída del hecho, nunca inferida del ranking). */
export type AutoMonitorCycleDecisionV1 = {
  decisionId?: string | null;
  approved?: boolean | null;
  action?: string | null;
  opportunityId?: string | null;
  allocation?: unknown;
  tradePlan?: unknown;
  reasonCodes?: string[] | null;
  /** A-02/A-09 — contrato de calidad versionado adjunto a la decisión durable. */
  dataQuality?: DataQualityContractV1 | null;
  at?: string | null;
  measurement: string;
};

/** F2-1 — traza durable de la posición materializada por la operación. */
export type AutoMonitorCyclePositionV1 = {
  state: string;
  measurement: string;
  at?: string | null;
  facts: AutoMonitorFactV1[];
};

export type AutoMonitorCycleV1 = {
  cycleId: string;
  // Identidad de PRIMERA CLASE de la oportunidad (estable por señal/barra, exenta de ranking).
  // `null` = el hecho durable no la declara: se rotula ausencia, no se finge.
  opportunityId?: string | null;
  // F2-2 — decisión de cartera DURABLE que produjo el ciclo (o `null`): el eslabón
  // `oportunidad → decisión` deja de ser un hueco cuando el hecho existe. Nunca se infiere
  // del ranking.
  decision?: AutoMonitorCycleDecisionV1 | null;
  // F2-1 — traza DURABLE de la posición materializada por el ciclo (o `null`): la escalera no
  // salta de un fill a «posición creada».
  position?: AutoMonitorCyclePositionV1 | null;
  instrumentId?: string | null;
  strategyVersion?: string | null;
  // H1 — identidad EXACTA de la estrategia que declara el motor (`presetKey`, el mismo espacio de
  // claves del TOP de Finalistas): la clave de la join exacta. `null` = el hecho durable no la
  // declaró (ausencia: se rotula, no se finge).
  strategyPresetKey?: string | null;
  direction?: string | null;
  // Gap 2 — atribución señal → plan sellada por el ciclo. `null`/ausente = no consta.
  signalId?: string | null;
  planId?: string | null;
  // N-155-1 — de dónde sale `instrumentId`: de la reserva de ENTRADA o de otra fila de la
  // ventana (`reservation_in_window`). Con la entrada fuera de ventana no hay dirección.
  instrumentIdSource?: string | null;
  // `closed` es nullable: `null` = la evidencia (ventana de fills) está truncada y NO se puede
  // afirmar el cierre. `closedMeasurement` acompaña (PARTIAL/UNKNOWN); la UI no adivina.
  closed?: boolean | null;
  closedMeasurement?: string;
  steps: AutoMonitorStepV1[];
  result?: { pnl?: unknown; closedAt?: string | null } | null;
  notes?: string[];
};

export type AutoMonitorReservationV1 = {
  reservationId: string;
  instrumentId?: string | null;
  side?: string | null;
  quantity?: unknown;
  remainingQty?: unknown;
  ownerSession?: string | null;
  ownerMeasurement: string;
  created?: string | null;
  expires?: string | null;
  expiresMeasurement: string;
  state: string;
  releaseReason?: string | null;
  releaseReasonMeasurement: string;
  fillProgress: { filled?: unknown; requested?: unknown; measurement: string };
  reconciliations: Array<{
    at?: string | null;
    caller?: string | null;
    decision?: string | null;
    reason?: string | null;
    aged?: unknown;
    graceWindowSeconds?: unknown;
    // Medición DECLARADA por campo: un valor NO MEDIDO se rotula, nunca se confunde con vacío.
    reasonMeasurement?: string;
    callerMeasurement?: string;
    agedMeasurement?: string;
    graceWindowMeasurement?: string;
    reconciliationMeasurement?: string;
  }>;
};

export type AutoMonitorConcurrencyV1 = {
  activeSessions?: number | null;
  activeSessionsMeasurement: string;
  heartbeatsPersisted: number;
  claimAttempts?: number | null;
  claimAttemptsMeasurement: string;
  successfulClaims?: number | null;
  successfulClaimsMeasurement: string;
  lostClaims?: number | null;
  lostClaimsMeasurement: string;
  raceConflicts?: number | null;
  raceConflictsMeasurement: string;
  reconciliations?: number | null;
  reconciliationsMeasurement: string;
  graceWindowKeeps?: number | null;
  graceWindowKeepsMeasurement: string;
  forcedReleases: number;
  forcedReleasesMeasurement: string;
  lastConflict?: unknown;
  lastConflictMeasurement: string;
};

export type AutoMonitorHeaderV1 = {
  engineId?: string | null;
  state: string;
  /**
   * O-3 — venue DECLARADO por el snapshot del motor. ``null`` = no medido (antes el API
   * rellenaba «paper», que es una afirmación sobre la composición, no un hecho del motor).
   */
  venue: string | null;
  /** ``COMPLETE`` si el snapshot declaró el venue; ``UNKNOWN`` si es un hueco. */
  venueMeasurement?: string;
  granularity?: Record<string, unknown>;
  decisionClock: string;
  executionDeclared?: string | null;
  executionEnabled?: boolean | null;
  protectionModel?: string | null;
  heartbeatSeconds?: number | null;
  graceSeconds?: number | null;
  lastHeartbeatAt?: string | null;
  lastHeartbeatMeasurement: string;
  lastDecisionAt?: string | null;
  lastDecisionMeasurement: string;
  nextDecisionAt?: string | null;
  currentActivity?: string | null;
  currentActivityMeasurement: string;
  currentActivityAt?: string | null;
  currentActivityAtMeasurement: string;
  realPriceEnabled: boolean;
  heartbeatsPersisted: number;
  asOf: string;
};

/** B-5 / ADR-048 — declaración durable de un HOLD de la ACTIVE, con motivo y procedencia.
 *
 * `reason` es el motivo del vocabulario cerrado tal cual lo selló el productor; la UI **no** lo
 * reinterpreta (`decision-silence.ts` lo clasifica para pintar el hueco). Los campos de
 * procedencia viajan como hechos con su medición y `null`/ausente = no declarado.
 */
export type AutoMonitorSignalHoldV1 = {
  instrumentId?: string | null;
  barTimestamp?: string | null;
  at?: string | null;
  reason?: string | null;
  measurement: string;
  facts: AutoMonitorFactV1[];
};

export type AutoOperationalMonitorV1 = {
  key: string;
  readOnly: boolean;
  /**
   * M13 — estado EXPLÍCITO de la proyección. `INCOMPLETE` = al menos una lectura cayó: lo que
   * falta viaja en `incompleteReads`/`readStatus` y la UI NO puede leer el DTO como «sin
   * operaciones». Ausente en un payload antiguo se trata como `COMPLETE` (compatibilidad).
   */
  state?: string;
  readStatus?: Record<string, string>;
  incompleteReads?: string[];
  accountId?: string | null;
  asOf: string;
  header: AutoMonitorHeaderV1;
  cycles: AutoMonitorCycleV1[];
  reservations: AutoMonitorReservationV1[];
  // B-5 / ADR-048 — HOLD declarados de la ACTIVE. `[]` = sin declaraciones en la ventana;
  // NO es «no hubo HOLD».
  signalHolds?: AutoMonitorSignalHoldV1[];
  concurrency: AutoMonitorConcurrencyV1;
  notes?: string[];
};

export type AutoMonitorStepViewV1 = AutoMonitorStepV1 & {
  label: string;
  stateLabel: string;
  tone: string;
  dotTone: string;
  measurementLabel: string;
};

/** M13 — estado visible de la proyección completa. */
export const AUTO_MONITOR_STATE_COMPLETE = "COMPLETE";
export const AUTO_MONITOR_STATE_INCOMPLETE = "INCOMPLETE";

/** Nombre legible de cada fuente de lectura declarada por el lector (M13). */
export const AUTO_MONITOR_READ_SOURCE_LABELS: Record<string, string> = {
  reservations: "reservas",
  fills: "fills",
  fill_counts: "completitud de fills",
  exit_orders: "órdenes de salida",
  engine: "snapshot del motor",
  engine_ticks: "latidos del motor",
  positions: "posiciones",
  journal: "journal de decisión",
  last_decision: "última decisión",
  reconciliations: "conciliaciones",
  claims: "claims",
  concurrency: "concurrencia",
  forced_releases: "liberaciones forzadas",
};

/** Etiqueta de la fuente; una fuente desconocida se declara tal cual (nunca se oculta). */
export function readSourceLabel(source: string): string {
  return AUTO_MONITOR_READ_SOURCE_LABELS[source] ?? source;
}

/**
 * M13 — `true` si el DTO declara lecturas caídas. Un payload antiguo sin `state` se lee como
 * `COMPLETE` (misma compatibilidad que el API), pero `incompleteReads` no vacío manda.
 */
export function isMonitorIncomplete(dto: {
  state?: string | null;
  incompleteReads?: readonly string[] | null;
}): boolean {
  if ((dto.incompleteReads ?? []).length > 0) return true;
  return (
    (dto.state ?? AUTO_MONITOR_STATE_COMPLETE) !== AUTO_MONITOR_STATE_COMPLETE
  );
}

export function monitorStateLabel(dto: {
  state?: string | null;
  incompleteReads?: readonly string[] | null;
}): string {
  return isMonitorIncomplete(dto) ? "INCOMPLETO" : "COMPLETO";
}

export type AutoMonitorCycleViewV1 = Omit<AutoMonitorCycleV1, "steps"> & {
  steps: AutoMonitorStepViewV1[];
  directionLabel: string;
  statusLabel: string;
  unmeasuredStepIds: string[];
};

export type AutoOperationalMonitorViewV1 = Omit<
  AutoOperationalMonitorV1,
  "cycles"
> & {
  cycles: AutoMonitorCycleViewV1[];
  /** M13 — etiqueta del estado de la proyección («COMPLETO»/«INCOMPLETO»). */
  stateLabel: string;
  /** M13 — fuentes caídas con nombre legible (nunca una lista vacía si hay hueco). */
  incompleteReadLabels: string[];
};

export function stepLabel(stepId: string): string {
  return AUTO_MONITOR_STEP_LABELS[stepId] ?? stepId;
}

export function stepStateLabel(state: string): string {
  return STEP_STATE_LABELS[state as AutoMonitorStepState] ?? state;
}

export function stepStateTone(state: string): string {
  return (
    STEP_STATE_TONES[state as AutoMonitorStepState] ?? "text-muted-foreground"
  );
}

export function stepDotTone(state: string): string {
  return DOT_TONES[state as AutoMonitorStepState] ?? "bg-muted-foreground/40";
}

export function formatMeasurementLabel(measurement: string): string {
  switch (measurement) {
    case "COMPLETE":
      return "MEDIDO";
    case "PARTIAL":
      return "PARCIAL";
    default:
      return NO_MEASUREMENT_LABEL;
  }
}

/** Valor de una fila técnica con su estado de medición: un hueco se rotula, no se finge `0`. */
export function formatMonitorFactValue(
  value: unknown,
  measurement: string,
): string {
  if (value === null || value === undefined) {
    // Un hecho SIN valor no puede estar `MEDIDO`: `COMPLETE` se degrada a `NO MEDIDO` (la UI
    // nunca debe afirmar una medición que el propio hecho no trae).
    return formatMeasurementLabel(
      measurement === "COMPLETE" ? "UNKNOWN" : measurement,
    );
  }
  if (typeof value === "boolean") return value ? "sí" : "no";
  if (typeof value === "number") return String(value);
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

/** "declarado vs habilitado": el header nunca debe simplificar a `AUTO = RUNNING`. */
export function executionModeLabel(header: AutoMonitorHeaderV1): string {
  const declared = header.executionDeclared ?? "unknown";
  const enabled = header.granularity?.execution;
  const enabledText = typeof enabled === "string" ? enabled : "unknown";
  const flag = header.executionEnabled ? "habilitado" : "NO habilitado";
  if (declared === enabledText) return `${enabledText} · ${flag}`;
  return `declarado ${declared} · en curso ${enabledText} · ${flag}`;
}

/**
 * "Precio real habilitado" es la CONFIGURACIÓN, no la fuente usada en una operación concreta.
 * La UI no debe dejar leer `ON` como "AUTO está operando con precio real".
 */
export function realPriceEnabledLabel(enabled: boolean): string {
  return enabled ? "SÍ (habilitado)" : "NO";
}

/** Instante del monitor: un hueco (sin valor) se rotula `NO MEDIDO`, nunca un `—` mudo. */
export function formatMonitorInstant(
  value: string | null | undefined,
  measurement: string,
): string {
  return value ?? formatMeasurementLabel(measurement);
}

/** Último conflicto de claim (carrera perdida) con su estado de medición, sin fingir un `0`. */
export function formatLastConflict(
  conflict: unknown,
  measurement: string,
): string {
  if (conflict === null || conflict === undefined) {
    return formatMeasurementLabel(measurement);
  }
  if (typeof conflict === "object") {
    const row = conflict as Record<string, unknown>;
    const reservationId = row.reservationId ?? "?";
    const at = row.at ?? "sin sello";
    return `${String(reservationId)} · ${String(at)}`;
  }
  return formatMonitorFactValue(conflict, measurement);
}

export function buildAutoOperationalMonitorView(
  dto: AutoOperationalMonitorV1,
): AutoOperationalMonitorViewV1 {
  return {
    ...dto,
    stateLabel: monitorStateLabel(dto),
    incompleteReadLabels: (dto.incompleteReads ?? []).map(readSourceLabel),
    cycles: dto.cycles.map((cycle) => {
      const steps: AutoMonitorStepViewV1[] = cycle.steps.map((step) => ({
        ...step,
        label: stepLabel(step.id),
        stateLabel: stepStateLabel(step.state),
        tone: stepStateTone(step.state),
        dotTone: stepDotTone(step.state),
        measurementLabel: formatMeasurementLabel(step.measurement),
      }));
      return {
        ...cycle,
        steps,
        directionLabel: directionLabelFor(cycle.direction),
        statusLabel: cycleStatusLabel(cycle),
        unmeasuredStepIds: steps
          .filter((step) => step.measurement === "UNKNOWN")
          .map((step) => step.id),
      };
    }),
  };
}

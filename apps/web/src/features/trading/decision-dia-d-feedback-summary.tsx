/**
 * Resumen visible en DECISIÓN del último viaje DÍA-D por valor.
 *
 * No ejecuta nada: solo pinta el veredicto, los asientos del diario y si el run
 * aplicó realimentación virtual. El candado permanece explícito:
 * `activationAllowed=false`.
 */

import { Link } from "react-router-dom";

import { valueDiaDSimHref } from "@/features/auto/auto-nav";
import {
  VALUE_VERDICT_COPY,
  VALUE_VERDICT_REASON_COPY,
  type ValueVerdictKind,
} from "@/features/auto-sim-walk/value-dia-d-feedback-model";
import { formatPriceOrAbsent } from "@/features/charts/chart-utils";
import type { LatestValueDiaDFeedbackDto } from "@/lib/api";
import { formatPct } from "@/lib/format";
import { cn } from "@/lib/utils";

const ACTION_LABEL: Record<string, string> = {
  reweight_down: "Bajó el peso de la estrategia",
  reweight_up: "Subió el peso de la estrategia",
  freeze_buys: "Congeló compras del valor",
  unfreeze_buys: "Levantó el bloqueo de compras",
  enqueue_relab: "Pidió re-Lab del valor",
  replace_finalist_1: "Sustituyó la Finalista #1",
  fa_veto_note: "Dejó constancia del veto FA",
  open_position_advice: "Recomendación para la posición abierta",
  skipped: "Ajuste omitido",
};

const OPEN_POSITION_ACTION_COPY: Record<string, string> = {
  HOLD: "Mantener con protección",
  REDUCE: "Reducir / tomar beneficio",
  EXIT: "Salir",
  NO_OPEN_POSITION: "Sin posición abierta",
};

const OPEN_POSITION_ACTION_TONE: Record<string, string> = {
  HOLD: "border-emerald-500/40 bg-emerald-500/10",
  REDUCE: "border-amber-500/50 bg-amber-500/10",
  EXIT: "border-red-600/50 bg-red-600/10",
  NO_OPEN_POSITION: "border-border bg-muted/40",
};

const PROTECTION_STATE_COPY: Record<string, string> = {
  OPEN_UNPROTECTED: "Sin protección (OPEN_UNPROTECTED)",
  PROTECTED: "Protegida",
  NO_OPEN_POSITION: "Sin posición abierta",
};

const FA_STATUS_COPY: Record<string, string> = {
  OK: "OK",
  VETO_DAYS: "Veto FA en el estudio",
  DISTRESS: "Estrés FA",
  MISSING: "FA PIT ausente",
  GAP: "Hueco FA declarado",
  UNKNOWN: "Sin dato FA",
};

function fmtLevel(value: unknown): string {
  const n = asNumber(value);
  return formatPriceOrAbsent(n);
}

const STATUS_LABEL: Record<string, string> = {
  applied: "Aplicado",
  suppressed: "Suprimido",
  proposed: "Propuesto",
};

const SKIP_REASON_COPY: Record<string, string> = {
  run_not_certifiable: "el run no superó el contrato de certificación",
  study_experiment_missing: "el run no declaró studyExperiment",
  study_experiment_invalid: "studyExperiment inválido",
  quality_gate_failed: "el gate de calidad no pasó",
  journal_write_failed: "falló la escritura del diario",
};

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  return value as Record<string, unknown>;
}

function asString(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function asVerdictKind(value: unknown): ValueVerdictKind | null {
  return value === "CONFIRMED" ||
    value === "REFUTED" ||
    value === "INCONCLUSIVE"
    ? value
    : null;
}

function fmtSignedPct(value: number | null): string {
  if (value == null) return "Sin dato todavía";
  return `${value > 0 ? "+" : ""}${formatPct(value)}`;
}

function studyExperimentLabel(value: string | null): string {
  if (value === "walk_forward") return "Walk-forward";
  if (value === "counterfactual") return "Contrafactual";
  return value ?? "Sin experimento declarado";
}

export function DecisionDiaDFeedbackSummary({
  symbol,
  instrumentId,
  latest,
  loading = false,
  error = false,
}: {
  symbol: string;
  instrumentId?: string | null;
  latest: LatestValueDiaDFeedbackDto | null;
  loading?: boolean;
  error?: boolean;
}) {
  const normalized = symbol.trim().toUpperCase();
  if (!normalized) return null;

  const baseHref = valueDiaDSimHref({
    symbol: normalized,
    instrumentId,
    from: "mercado",
  });
  const openDetailHref =
    latest?.diaD != null
      ? valueDiaDSimHref({
          symbol: normalized,
          diaD: latest.diaD,
          instrumentId,
          from: "mercado",
        })
      : baseHref;

  const verdictMap = asRecord(latest?.valueVerdict);
  const verdictKind = asVerdictKind(verdictMap?.verdict);
  const verdictCopy = verdictKind ? VALUE_VERDICT_COPY[verdictKind] : null;
  const verdictReason = asString(verdictMap?.reason);
  const netReturnPct = asNumber(verdictMap?.netReturnPct);
  const excessVsBuyHoldPct = asNumber(verdictMap?.excessVsBuyHoldPct);
  const closedRoundTrips = asNumber(verdictMap?.closedRoundTrips);
  const skipReason = latest?.feedbackSkipReason?.trim() || null;
  const journal = latest?.feedbackJournal ?? [];
  const informative =
    Boolean(skipReason) || latest?.feedbackJournalRecorded === false;
  const dictamen = asRecord(latest?.dictamenReview);
  const dictamenInvalidatedAsOf = asString(dictamen?.invalidatedAsOf);
  const openRec = asRecord(latest?.openPositionRecommendation);
  const openRecAction = asString(openRec?.action);
  const openRecReason = asString(openRec?.reason);
  const openRecPosition = asRecord(openRec?.openPosition);
  const openRecLevels = asRecord(openRec?.levels);
  const openRecFa = asRecord(openRec?.faState);
  const openRecStrategy = asRecord(openRec?.strategy);
  const openRecLadder = Array.isArray(openRec?.ladder)
    ? openRec.ladder
        .map((row) => asRecord(row))
        .filter((row): row is Record<string, unknown> => row !== null)
    : [];
  const openRecWarning = asString(openRecPosition?.warning);
  const protectionState = asString(openRecPosition?.protectionState);
  const faStatus = asString(openRecFa?.status);
  const strategyLabel =
    asString(openRecStrategy?.presetKey) ??
    asString(openRecStrategy?.strategyDefinitionId);

  return (
    <section
      className="space-y-1.5 rounded-md border border-border/80 bg-card/60 p-2 text-[11px]"
      data-testid="decision-dia-d-feedback"
      data-verdict={verdictKind ?? "none"}
      data-feedback-applied={String(latest?.feedbackApplied ?? "")}
      aria-label={`Último viaje DÍA-D de ${normalized}`}
    >
      <header className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold">Último viaje DÍA-D · realimentación</p>
          <p className="text-[10px] text-muted-foreground">
            Qué dejó el viaje virtual de {normalized} en la operativa.
          </p>
        </div>
        {latest ? (
          <Link
            to={openDetailHref}
            className="shrink-0 rounded border border-red-600/50 bg-red-600/10 px-1.5 py-0.5 text-[10px] font-medium text-red-700 hover:bg-red-600/20 dark:text-red-300"
            data-testid="decision-dia-d-feedback-open"
          >
            Abrir viaje
          </Link>
        ) : null}
      </header>

      {loading ? (
        <p
          className="text-muted-foreground"
          data-testid="decision-dia-d-feedback-loading"
        >
          Buscando el último viaje DÍA-D de {normalized}…
        </p>
      ) : error ? (
        <p
          role="alert"
          className="text-destructive"
          data-testid="decision-dia-d-feedback-error"
        >
          No se pudo leer el último viaje DÍA-D de {normalized}. El enlace al
          simulador sigue disponible.
        </p>
      ) : !latest ? (
        <div
          className="space-y-1 text-muted-foreground"
          data-testid="decision-dia-d-feedback-empty"
        >
          <p>Sin viaje DÍA-D reciente para este valor.</p>
          <Link
            to={baseHref}
            className="inline-flex rounded border border-red-600/50 bg-red-600/10 px-1.5 py-0.5 text-[10px] font-medium text-red-700 hover:bg-red-600/20 dark:text-red-300"
            data-testid="decision-dia-d-feedback-empty-cta"
          >
            Simular DÍA-D de {normalized} (virtual)
          </Link>
        </div>
      ) : (
        <div className="space-y-1.5" data-testid="decision-dia-d-feedback-run">
          <div
            className={cn(
              "rounded border px-2 py-1",
              verdictCopy?.tone ??
                "border-border bg-muted/40 text-muted-foreground",
            )}
            data-testid="decision-dia-d-feedback-verdict"
          >
            <p className="font-semibold">
              {verdictCopy?.title ?? "Sin veredicto declarado"}
            </p>
            {verdictReason ? (
              <p className="text-[10px] opacity-90">
                {VALUE_VERDICT_REASON_COPY[verdictReason] ?? verdictReason}
              </p>
            ) : null}
          </div>

          <p className="text-[10px] text-muted-foreground">
            DÍA-D {latest.diaD ?? "—"} → hoy {latest.today ?? "—"} ·{" "}
            {studyExperimentLabel(latest.studyExperiment)}
          </p>

          <dl className="grid grid-cols-3 gap-1 text-[10px]">
            <div>
              <dt className="text-muted-foreground">Neto</dt>
              <dd
                className="font-mono font-medium"
                data-testid="decision-dia-d-feedback-net"
              >
                {fmtSignedPct(netReturnPct)}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Exceso vs B&H</dt>
              <dd
                className="font-mono font-medium"
                data-testid="decision-dia-d-feedback-excess"
              >
                {fmtSignedPct(excessVsBuyHoldPct)}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Ops cerradas</dt>
              <dd
                className="font-mono font-medium"
                data-testid="decision-dia-d-feedback-round-trips"
              >
                {closedRoundTrips == null
                  ? "Sin dato todavía"
                  : String(closedRoundTrips)}
              </dd>
            </div>
          </dl>

          {informative ? (
            <p
              className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-[10px]"
              data-testid="decision-dia-d-feedback-not-certifiable"
            >
              Run informativo: no escribió realimentación
              {skipReason
                ? ` (${SKIP_REASON_COPY[skipReason] ?? skipReason}).`
                : "."}
            </p>
          ) : null}

          {latest.feedbackApplied === false && !informative ? (
            <p
              className="text-[10px] text-muted-foreground"
              data-testid="decision-dia-d-feedback-no-changes"
            >
              Sin cambios aplicados en la operativa virtual.
            </p>
          ) : null}

          {openRec && openRecAction ? (
            <div
              className="space-y-1.5 rounded border border-border/80 bg-background/70 px-2 py-1.5"
              data-testid="decision-dia-d-feedback-open-position"
              data-action={openRecAction}
              data-protection={protectionState ?? ""}
            >
              <div
                className={cn(
                  "rounded border px-2 py-1",
                  OPEN_POSITION_ACTION_TONE[openRecAction] ??
                    "border-border bg-muted/40",
                )}
              >
                <p className="font-semibold">
                  Posición abierta:{" "}
                  {OPEN_POSITION_ACTION_COPY[openRecAction] ?? openRecAction}
                </p>
                {openRecReason ? (
                  <p
                    className="text-[10px] opacity-90"
                    data-testid="decision-dia-d-feedback-open-position-reason"
                  >
                    {openRecReason}
                  </p>
                ) : null}
              </div>

              {openRecWarning ? (
                <p
                  role="alert"
                  className="rounded border border-amber-500/50 bg-amber-500/10 px-2 py-1 text-[10px] font-medium"
                  data-testid="decision-dia-d-feedback-open-position-warning"
                >
                  {openRecWarning}
                </p>
              ) : null}

              <dl className="grid grid-cols-3 gap-1 text-[10px]">
                <div>
                  <dt className="text-muted-foreground">Estado</dt>
                  <dd
                    className="font-medium"
                    data-testid="decision-dia-d-feedback-open-position-protection"
                  >
                    {protectionState
                      ? (PROTECTION_STATE_COPY[protectionState] ??
                        protectionState)
                      : "Sin dato todavía"}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Stop vigente</dt>
                  <dd
                    className="font-mono font-medium"
                    data-testid="decision-dia-d-feedback-open-position-current-stop"
                  >
                    {fmtLevel(openRecPosition?.currentStop)}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Stop propuesto</dt>
                  <dd
                    className="font-mono font-medium"
                    data-testid="decision-dia-d-feedback-open-position-stop"
                  >
                    {fmtLevel(openRecLevels?.proposedStop)}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">T1</dt>
                  <dd
                    className="font-mono font-medium"
                    data-testid="decision-dia-d-feedback-open-position-t1"
                  >
                    {fmtLevel(openRecLevels?.target1)}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">T2</dt>
                  <dd
                    className="font-mono font-medium"
                    data-testid="decision-dia-d-feedback-open-position-t2"
                  >
                    {fmtLevel(openRecLevels?.target2)}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Invalidación</dt>
                  <dd
                    className="font-mono font-medium"
                    data-testid="decision-dia-d-feedback-open-position-invalidation"
                  >
                    {fmtLevel(openRecLevels?.invalidationPrice)}
                  </dd>
                </div>
              </dl>

              <p
                className="text-[10px] text-muted-foreground"
                data-testid="decision-dia-d-feedback-open-position-meta"
              >
                Estrategia #1: {strategyLabel ?? "Sin dato todavía"} · FA:{" "}
                {faStatus
                  ? (FA_STATUS_COPY[faStatus] ?? faStatus)
                  : "Sin dato todavía"}
                {openRecLevels?.trailWidth
                  ? ` · Trailing: ${String(openRecLevels.trailWidth)} (${
                      asNumber(openRecLevels.trailDistanceR) ?? "—"
                    }×R)`
                  : ""}
              </p>

              {openRecLadder.length > 0 ? (
                <ol
                  className="space-y-1"
                  data-testid="decision-dia-d-feedback-open-position-ladder"
                >
                  {openRecLadder.map((step, index) => {
                    const stage = asString(step.stage) ?? `step-${index}`;
                    const label = asString(step.label) ?? stage;
                    const action = asString(step.action);
                    const rationale = asString(step.rationale);
                    const quantity = asNumber(step.quantity);
                    return (
                      <li
                        key={`${stage}-${index}`}
                        className="rounded border border-border/60 bg-card/60 px-2 py-1 text-[10px]"
                        data-testid={`decision-dia-d-feedback-open-position-step-${stage}`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium">
                            {label}
                            {action ? ` · ${action}` : ""}
                          </span>
                          <span className="font-mono">
                            {step.price != null
                              ? fmtLevel(step.price)
                              : quantity != null
                                ? `${quantity} u.`
                                : "—"}
                          </span>
                        </div>
                        {quantity != null && step.price != null ? (
                          <p className="text-muted-foreground">
                            Cantidad propuesta: {quantity} u.
                          </p>
                        ) : null}
                        {rationale ? (
                          <p className="text-muted-foreground">{rationale}</p>
                        ) : null}
                      </li>
                    );
                  })}
                </ol>
              ) : null}

              <p
                className="text-[10px] text-muted-foreground"
                data-testid="decision-dia-d-feedback-open-position-virtual-lock"
              >
                Propuesta virtual journalizada: no modifica la posición ni crea
                órdenes reales.
              </p>
            </div>
          ) : null}

          {journal.length > 0 ? (
            <ul
              className="space-y-1"
              data-testid="decision-dia-d-feedback-journal"
            >
              {journal.map((entry, index) => {
                const action = asString(entry.action) ?? "acción";
                const status = asString(entry.status) ?? "proposed";
                const why = asString(entry.why);
                const id = asString(entry.id) ?? `${action}-${index}`;
                return (
                  <li
                    key={id}
                    className="rounded border border-border/70 bg-background/70 px-2 py-1"
                    data-testid={`decision-dia-d-feedback-journal-${action}`}
                    data-status={status}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">
                        {ACTION_LABEL[action] ?? action}
                      </span>
                      <span className="text-[10px] text-muted-foreground">
                        {STATUS_LABEL[status] ?? status}
                      </span>
                    </div>
                    {why ? (
                      <p className="text-[10px] text-muted-foreground">{why}</p>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          ) : null}

          {dictamenInvalidatedAsOf ? (
            <p
              className="rounded border border-sky-500/40 bg-sky-500/10 px-2 py-1 text-[10px]"
              data-testid="decision-dia-d-feedback-dictamen-invalidated"
            >
              Dictamen de {dictamenInvalidatedAsOf} invalidado por la
              realimentación; se recalcula al consultar.
            </p>
          ) : null}
        </div>
      )}

      <p
        className="border-t border-border/60 pt-1 text-[10px] text-muted-foreground"
        data-testid="decision-dia-d-feedback-virtual-lock"
      >
        Virtual · no enciende AUTO/PAPER ni autoriza dinero real
        (activationAllowed=false).
      </p>
    </section>
  );
}

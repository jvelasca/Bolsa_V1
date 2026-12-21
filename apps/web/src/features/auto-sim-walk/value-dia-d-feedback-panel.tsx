/**
 * Diario de realimentación automática del viaje DÍA-D por valor.
 *
 * Tras un run certificable el servidor aplica los cambios virtuales y deja
 * asientos (qué, cuándo, por qué, antes/después). El panel muestra lo ya
 * aplicado. Un run parcial solo informa: no escribe operativa.
 */

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  VALUE_VERDICT_COPY,
  VALUE_VERDICT_REASON_COPY,
  type SimFeedbackActionView,
  type ValueVerdictView,
} from "@/features/auto-sim-walk/value-dia-d-feedback-model";
import { SIM_WALK_GAP } from "@/features/auto-sim-walk/sim-walk-model";
import { pitGapCopy } from "@/features/auto-sim-walk/value-dia-d-preflight";
import { formatPriceOrAbsent } from "@/features/charts/chart-utils";
import { formatNumberWith, formatPct } from "@/lib/format";
import { cn } from "@/lib/utils";

export type ValueDiaDFeedbackPanelProps = {
  verdict: ValueVerdictView;
  simActions: SimFeedbackActionView[];
  symbol: string;
  instrumentId: string | null;
  runId: string | null;
  diaD: string | null;
  today: string;
  journal?: unknown[] | null;
  feedbackApplied?: boolean | null;
  openPositionRecommendation?: Record<string, unknown> | null;
  /** Huecos PIT declarados por el run; se muestran con copy legible. */
  declaredGaps?: string[] | null;
  /** Persiste la evidencia del run en servidor; `null` si no hay instrumento. */
  onSaveEvidence: (() => Promise<void>) | null;
};

function fmtSigned(value: number | null): string {
  if (value == null) return SIM_WALK_GAP;
  return `${value > 0 ? "+" : ""}${formatPct(value)}`;
}

const SIM_ACTION_COPY: Record<string, string> = {
  reweight_down: "bajó el peso de la estrategia",
  reweight_up: "subió el peso de la estrategia",
  freeze_buys: "congeló compras del valor",
  unfreeze_buys: "levantó el bloqueo de compras",
  enqueue_relab: "pidió re-lab del valor",
  replace_finalist_1: "sustituyó la Finalista #1",
  fa_veto_note: "dejó constancia del veto FA",
  open_position_advice: "recomendó operativa para la posición abierta",
  skipped: "ajuste omitido",
};

const OPEN_POSITION_ACTION_COPY: Record<string, string> = {
  HOLD: "mantener con protección",
  REDUCE: "reducir / tomar beneficio",
  EXIT: "salir",
  NO_OPEN_POSITION: "sin posición abierta",
};

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  return value as Record<string, unknown>;
}

export function ValueDiaDFeedbackPanel({
  verdict,
  simActions,
  symbol,
  instrumentId,
  runId,
  diaD,
  today,
  journal = null,
  feedbackApplied = null,
  openPositionRecommendation = null,
  declaredGaps = null,
  onSaveEvidence,
}: ValueDiaDFeedbackPanelProps) {
  const [evidenceState, setEvidenceState] = useState<
    "idle" | "saving" | "saved" | "error"
  >("idle");

  const copy = VALUE_VERDICT_COPY[verdict.verdict];
  const entries = Array.isArray(journal) ? journal : [];
  const openRec = asRecord(openPositionRecommendation);
  const openRecAction =
    typeof openRec?.action === "string" ? openRec.action : null;
  const openRecReason =
    typeof openRec?.reason === "string" ? openRec.reason : null;
  const openRecPosition = asRecord(openRec?.openPosition);
  const openRecLevels = asRecord(openRec?.levels);
  const openRecWarning =
    typeof openRecPosition?.warning === "string"
      ? openRecPosition.warning
      : null;
  const openRecLadder = Array.isArray(openRec?.ladder)
    ? openRec.ladder
        .map((row) => asRecord(row))
        .filter((row): row is Record<string, unknown> => row !== null)
    : [];
  const gapEntries = Array.isArray(declaredGaps)
    ? declaredGaps
        .map((gap) => String(gap ?? "").trim())
        .filter((gap) => gap.length > 0)
    : [];

  return (
    <section
      className="space-y-3 rounded-lg border border-border bg-card p-3"
      data-testid="value-dia-d-feedback"
      data-verdict={verdict.verdict}
      aria-label="Realimentación de la simulación"
    >
      <header className="space-y-0.5">
        <p className="text-sm font-semibold">
          Diario de realimentación · qué cambió en la APP
        </p>
        <p className="text-xs text-muted-foreground">
          Lo que hizo la APP desde el DÍA-D {diaD ?? SIM_WALK_GAP} hasta hoy{" "}
          {today} realimenta la operativa virtual de {symbol}. Los cambios se
          aplican solos cuando el run es certificable y quedan registrados.
          Replay favorable no es PAPER ni autoriza dinero real. La
          realimentación es virtual: no enciende AUTO ni PAPER
          (`activationAllowed=false`).
        </p>
      </header>

      <div
        className={cn("rounded-md border px-3 py-2 text-xs", copy.tone)}
        data-testid="value-dia-d-feedback-verdict"
      >
        <p className="font-semibold">{copy.title}</p>
        <p className="mt-0.5 opacity-90">
          {VALUE_VERDICT_REASON_COPY[verdict.reason] ?? verdict.reason}
        </p>
        <dl className="mt-1.5 grid grid-cols-3 gap-2 font-mono text-[11px]">
          <div>
            <dt className="font-sans opacity-75">Retorno neto</dt>
            <dd>{fmtSigned(verdict.netReturnPct)}</dd>
          </div>
          <div>
            <dt className="font-sans opacity-75">Exceso vs B&amp;H</dt>
            <dd>{fmtSigned(verdict.excessVsBuyHoldPct)}</dd>
          </div>
          <div>
            <dt className="font-sans opacity-75">Ops. cerradas</dt>
            <dd>
              {verdict.closedRoundTrips} (mín. {verdict.minClosedRoundTrips})
            </dd>
          </div>
        </dl>
      </div>

      {openRec && openRecAction ? (
        <div
          className="space-y-1.5 rounded-md border border-border bg-background/70 px-2.5 py-2 text-xs"
          data-testid="value-dia-d-feedback-open-position"
          data-action={openRecAction}
          data-protection={String(openRecPosition?.protectionState ?? "")}
        >
          <p className="font-semibold">
            Posición abierta de {symbol}:{" "}
            {OPEN_POSITION_ACTION_COPY[openRecAction] ?? openRecAction}
          </p>
          {openRecReason ? (
            <p
              className="text-[11px] text-muted-foreground"
              data-testid="value-dia-d-feedback-open-position-reason"
            >
              {openRecReason}
            </p>
          ) : null}
          {openRecWarning ? (
            <p
              role="alert"
              className="rounded border border-amber-500/50 bg-amber-500/10 px-2 py-1 text-[11px] font-medium"
              data-testid="value-dia-d-feedback-open-position-warning"
            >
              {openRecWarning}
            </p>
          ) : null}
          <dl className="grid grid-cols-3 gap-2 font-mono text-[11px]">
            <div>
              <dt className="font-sans text-muted-foreground">
                Stop propuesto
              </dt>
              <dd data-testid="value-dia-d-feedback-open-position-stop">
                {formatPriceOrAbsent(
                  typeof openRecLevels?.proposedStop === "number"
                    ? openRecLevels.proposedStop
                    : null,
                )}
              </dd>
            </div>
            <div>
              <dt className="font-sans text-muted-foreground">T1</dt>
              <dd data-testid="value-dia-d-feedback-open-position-t1">
                {formatPriceOrAbsent(
                  typeof openRecLevels?.target1 === "number"
                    ? openRecLevels.target1
                    : null,
                )}
              </dd>
            </div>
            <div>
              <dt className="font-sans text-muted-foreground">T2</dt>
              <dd data-testid="value-dia-d-feedback-open-position-t2">
                {formatPriceOrAbsent(
                  typeof openRecLevels?.target2 === "number"
                    ? openRecLevels.target2
                    : null,
                )}
              </dd>
            </div>
          </dl>
          {openRecLadder.length > 0 ? (
            <ol
              className="space-y-1"
              data-testid="value-dia-d-feedback-open-position-ladder"
            >
              {openRecLadder.map((step, index) => {
                const stage =
                  typeof step.stage === "string" ? step.stage : `step-${index}`;
                const label =
                  typeof step.label === "string" ? step.label : stage;
                const action =
                  typeof step.action === "string" ? step.action : null;
                const rationale =
                  typeof step.rationale === "string" ? step.rationale : null;
                const price =
                  typeof step.price === "number" ? step.price : null;
                const quantity =
                  typeof step.quantity === "number" ? step.quantity : null;
                return (
                  <li
                    key={`${stage}-${index}`}
                    className="rounded border border-border/60 px-2 py-1 text-[11px]"
                    data-testid={`value-dia-d-feedback-open-position-step-${stage}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">
                        {label}
                        {action ? ` · ${action}` : ""}
                      </span>
                      <span className="font-mono">
                        {price != null
                          ? formatPriceOrAbsent(price)
                          : quantity != null
                            ? `${quantity} u.`
                            : "—"}
                      </span>
                    </div>
                    {rationale ? (
                      <p className="text-[10px] text-muted-foreground">
                        {rationale}
                      </p>
                    ) : null}
                  </li>
                );
              })}
            </ol>
          ) : null}
          <p
            className="text-[10px] text-muted-foreground"
            data-testid="value-dia-d-feedback-open-position-virtual-lock"
          >
            Propuesta virtual journalizada: no modifica la posición ni crea
            órdenes reales.
          </p>
        </div>
      ) : null}

      <div className="space-y-1">
        <p className="text-xs font-medium">
          Ajustes que la APP hizo durante la simulación (solo en memoria)
        </p>
        {simActions.length === 0 ? (
          <p
            className="text-[11px] text-muted-foreground"
            data-testid="value-dia-d-feedback-sim-actions-empty"
          >
            Ninguno: la política no tuvo que reajustarse dentro del run.
          </p>
        ) : (
          <ul
            className="list-disc space-y-0.5 pl-4 text-[11px]"
            data-testid="value-dia-d-feedback-sim-actions"
          >
            {simActions.map((action, index) => (
              <li key={`${action.kind}-${index}`}>
                {SIM_ACTION_COPY[action.kind] ?? action.kind}
                {action.weightMultiplier != null
                  ? ` (×${formatNumberWith(action.weightMultiplier, {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2,
                    })})`
                  : ""}
                {action.reason ? ` · ${action.reason}` : ""}
              </li>
            ))}
          </ul>
        )}
      </div>

      {gapEntries.length > 0 ? (
        <div
          className="space-y-1 rounded-md border border-amber-500/40 bg-amber-500/10 px-2.5 py-2 text-xs"
          data-testid="value-dia-d-feedback-gaps"
        >
          <p className="font-semibold">Huecos declarados del viaje DÍA-D</p>
          <ul className="list-disc space-y-0.5 pl-4 text-[11px]">
            {gapEntries.map((gap) => (
              <li key={gap} data-gap-code={gap}>
                {pitGapCopy(gap)}
                {pitGapCopy(gap) !== gap ? (
                  <span className="ml-1 font-mono text-[10px] text-muted-foreground">
                    ({gap})
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="space-y-2">
        <p className="text-xs font-medium">Asientos ya aplicados</p>
        {feedbackApplied === false || entries.length === 0 ? (
          <p
            className="text-[11px] text-muted-foreground"
            data-testid="value-dia-d-feedback-journal-empty"
          >
            {feedbackApplied === false
              ? "Run parcial o no certificable: solo informe. No se escribió operativa."
              : "Sin asientos de diario en este resultado."}
          </p>
        ) : (
          <ul className="space-y-2" data-testid="value-dia-d-feedback-journal">
            {entries.map((raw, index) => {
              const row = asRecord(raw);
              const action = String(row?.action ?? "cambio");
              return (
                <li
                  key={String(row?.id ?? `${action}-${index}`)}
                  className="rounded-md border border-border/70 px-2.5 py-2 text-xs"
                  data-testid={`value-dia-d-feedback-journal-${action}`}
                >
                  <p className="font-semibold">
                    {SIM_ACTION_COPY[action] ?? action}
                  </p>
                  <p className="text-[11px] text-muted-foreground">
                    {String(row?.when ?? SIM_WALK_GAP)} ·{" "}
                    {String(row?.why ?? "sin motivo declarado")}
                  </p>
                  <p className="mt-0.5 font-mono text-[10px] text-muted-foreground">
                    run {String(row?.runId ?? runId ?? SIM_WALK_GAP)} ·{" "}
                    {String(row?.experiment ?? SIM_WALK_GAP)}
                    {instrumentId ? ` · ${instrumentId}` : ""}
                  </p>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {onSaveEvidence ? (
        <div className="flex flex-wrap items-center gap-2 border-t border-border/60 pt-2">
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={evidenceState === "saving" || evidenceState === "saved"}
            onClick={() => {
              setEvidenceState("saving");
              onSaveEvidence()
                .then(() => setEvidenceState("saved"))
                .catch(() => setEvidenceState("error"));
            }}
            data-testid="value-dia-d-feedback-save-evidence"
          >
            {evidenceState === "saving"
              ? "Guardando…"
              : evidenceState === "saved"
                ? "Evidencia guardada"
                : "Guardar evidencia en servidor"}
          </Button>
          {evidenceState === "error" ? (
            <span role="alert" className="text-[11px] text-destructive">
              No se pudo guardar la evidencia.
            </span>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

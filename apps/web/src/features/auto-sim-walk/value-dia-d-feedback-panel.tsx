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
  skipped: "ajuste omitido",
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
  onSaveEvidence,
}: ValueDiaDFeedbackPanelProps) {
  const [evidenceState, setEvidenceState] = useState<
    "idle" | "saving" | "saved" | "error"
  >("idle");

  const copy = VALUE_VERDICT_COPY[verdict.verdict];
  const entries = Array.isArray(journal) ? journal : [];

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

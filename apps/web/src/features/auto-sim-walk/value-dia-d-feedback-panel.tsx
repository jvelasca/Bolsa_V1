/**
 * Realimentación DÍA-D por valor: veredicto + acciones propuestas + evidencia.
 *
 * Cierra el bucle «viajar al pasado → ver cómo opera la APP → adaptar la operativa de
 * hoy». Ninguna acción se aplica sola: cada «Aplicar» abre una confirmación y sólo
 * entonces llama a `POST /api/portfolio-auto-feedback/apply` (auditado en servidor).
 */

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { ConfirmActionDialog } from "@/components/ui/confirm-action-dialog";
import { useActiveAccount } from "@/features/accounts/use-active-account";
import {
  VALUE_VERDICT_COPY,
  VALUE_VERDICT_REASON_COPY,
  type SimFeedbackActionView,
  type ValueProposedAction,
  type ValueVerdictView,
} from "@/features/auto-sim-walk/value-dia-d-feedback-model";
import { SIM_WALK_GAP } from "@/features/auto-sim-walk/sim-walk-model";
import { api } from "@/lib/api";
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
  skipped: "ajuste omitido",
};

export function ValueDiaDFeedbackPanel({
  verdict,
  simActions,
  symbol,
  instrumentId,
  runId,
  diaD,
  today,
  onSaveEvidence,
}: ValueDiaDFeedbackPanelProps) {
  const { effectiveAccountId } = useActiveAccount();
  const qc = useQueryClient();
  const [pending, setPending] = useState<ValueProposedAction | null>(null);
  const [applied, setApplied] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [evidenceState, setEvidenceState] = useState<
    "idle" | "saving" | "saved" | "error"
  >("idle");

  const copy = VALUE_VERDICT_COPY[verdict.verdict];
  const canApply = Boolean(effectiveAccountId && instrumentId);

  const applyM = useMutation({
    mutationFn: async (action: ValueProposedAction) => {
      if (!effectiveAccountId || !instrumentId) {
        throw new Error(
          "Falta cuenta activa o instrumento resuelto: no se aplica nada.",
        );
      }
      return api.applyPortfolioAutoFeedback(effectiveAccountId, {
        kind: action.kind,
        instrumentId,
        strategyDefinitionId: verdict.strategyDefinitionId,
        strategyVersion: verdict.strategyVersion,
        evidenceCount: Math.max(1, verdict.closedRoundTrips),
        detail: `value_dia_d_sim run=${runId ?? "?"} ${symbol} ${diaD ?? "?"}→${today} verdict=${verdict.verdict}`,
      });
    },
    onSuccess: (response, action) => {
      setError(null);
      const kinds = response.actions
        .map((row) => String(row.kind ?? row.action ?? ""))
        .filter(Boolean);
      setApplied((prev) => ({
        ...prev,
        [action.kind]:
          kinds.length > 0
            ? `Aplicado: ${kinds.join(", ")}`
            : "Registrado (la política no requirió cambios)",
      }));
      void qc.invalidateQueries({ queryKey: ["portfolio-auto-feedback"] });
    },
    onError: (err) => {
      setError(
        err instanceof Error ? err.message : "No se pudo aplicar la acción.",
      );
    },
  });

  return (
    <section
      className="space-y-3 rounded-lg border border-border bg-card p-3"
      data-testid="value-dia-d-feedback"
      data-verdict={verdict.verdict}
      aria-label="Realimentación de la simulación"
    >
      <header className="space-y-0.5">
        <p className="text-sm font-semibold">
          Realimentación · ¿qué aprendemos para operar hoy?
        </p>
        <p className="text-xs text-muted-foreground">
          Lo que hizo la APP desde el DÍA-D {diaD ?? SIM_WALK_GAP} hasta hoy{" "}
          {today} se convierte en una propuesta. Nada se aplica sin tu
          confirmación.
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
        <p className="text-xs font-medium">Acciones propuestas para hoy</p>
        {verdict.proposedActions.length === 0 ? (
          <p className="text-[11px] text-muted-foreground">
            Sin acciones propuestas.
          </p>
        ) : (
          <ul className="space-y-2">
            {verdict.proposedActions.map((action) => (
              <li
                key={action.kind}
                className="flex flex-wrap items-start justify-between gap-2 rounded-md border border-border/70 px-2.5 py-2"
                data-testid={`value-dia-d-feedback-action-${action.kind}`}
              >
                <div className="min-w-0 flex-1 text-xs">
                  <p className="font-semibold">{action.label}</p>
                  <p className="text-[11px] text-muted-foreground">
                    {action.detail}
                  </p>
                  {applied[action.kind] ? (
                    <p
                      className="mt-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-300"
                      data-testid={`value-dia-d-feedback-applied-${action.kind}`}
                    >
                      {applied[action.kind]}
                    </p>
                  ) : null}
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant={
                    action.kind === "dia_d_refuted" ? "outline" : "default"
                  }
                  disabled={
                    !canApply ||
                    applyM.isPending ||
                    Boolean(applied[action.kind])
                  }
                  onClick={() => {
                    setError(null);
                    setPending(action);
                  }}
                  data-testid={`value-dia-d-feedback-apply-${action.kind}`}
                >
                  {applied[action.kind] ? "Aplicado" : "Aplicar"}
                </Button>
              </li>
            ))}
          </ul>
        )}
        {!canApply ? (
          <p className="text-[11px] text-muted-foreground">
            Para aplicar hace falta cuenta activa e instrumento resuelto.
          </p>
        ) : null}
        {error ? (
          <p
            role="alert"
            className="text-[11px] text-destructive"
            data-testid="value-dia-d-feedback-error"
          >
            {error}
          </p>
        ) : null}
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

      <ConfirmActionDialog
        open={pending != null}
        title={pending ? `${pending.label} · ${symbol}` : ""}
        description={
          pending
            ? `${pending.detail} Se registrará en la realimentación gobernada de la cuenta (auditada). Basado en la simulación ${diaD ?? "?"} → ${today}.`
            : undefined
        }
        confirmLabel="Aplicar"
        destructive={pending?.kind === "dia_d_refuted"}
        onCancel={() => setPending(null)}
        onConfirm={() => {
          const action = pending;
          setPending(null);
          if (action) applyM.mutate(action);
        }}
      />
    </section>
  );
}

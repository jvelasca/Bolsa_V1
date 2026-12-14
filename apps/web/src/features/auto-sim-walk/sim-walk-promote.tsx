/**
 * S6 — promote desde un run Sim Walk con confirmación explícita.
 * Reutiliza POST /portfolio-auto-policy/saved/{id}/promote (siempre armed=false).
 */

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import type { DiaDSimRunDto } from "@/features/auto-sim-walk/sim-walk-model";

function savedIdFromRun(run: DiaDSimRunDto): string | null {
  const payload = run.payload;
  if (!payload || typeof payload !== "object") return null;
  const raw =
    (payload as Record<string, unknown>).savedPolicyId ??
    (payload as Record<string, unknown>).saved_policy_id;
  if (typeof raw !== "string") return null;
  const id = raw.trim();
  return id || null;
}

export function SimWalkPromote({ run }: { run: DiaDSimRunDto }) {
  const savedId = savedIdFromRun(run);
  const [confirmDisarm, setConfirmDisarm] = useState(false);
  const [confirmEnableLater, setConfirmEnableLater] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const promoteM = useMutation({
    mutationFn: async () => {
      if (!savedId) throw new Error("El run no tiene savedPolicyId.");
      if (!confirmDisarm || !confirmEnableLater) {
        throw new Error(
          "Confirma ambos avisos: promote desarma; armar requiere PUT aparte.",
        );
      }
      return api.promoteSavedPortfolioAutoPolicy(savedId, {
        actor: "sim-walk-s6",
      });
    },
    onSuccess: (result) => {
      setError(null);
      setMessage(
        result.message ??
          "Promote aplicado con enabled=false (armed=false). Activa con PUT si procede.",
      );
    },
    onError: (err) => {
      setMessage(null);
      setError(
        err instanceof ApiError || err instanceof Error
          ? err.message
          : "No se pudo promover.",
      );
    },
  });

  if (!savedId) {
    return (
      <div
        className="rounded-lg border border-border px-4 py-3"
        data-testid="sim-walk-promote"
      >
        <p className="text-sm font-medium">Promote (S6)</p>
        <p className="text-sm text-muted-foreground">
          Este run no referencia una política guardada (savedPolicyId); no hay
          promote.
        </p>
      </div>
    );
  }

  return (
    <div
      className="space-y-2 rounded-lg border border-border px-4 py-3"
      data-testid="sim-walk-promote"
    >
      <p className="text-sm font-medium">Promote (S6)</p>
      <p className="text-xs text-muted-foreground">
        Copia saved {savedId.slice(0, 8)}… sobre la activa. Nunca enciende AUTO:
        enabled=false / armed=false hasta un PUT explícito.
      </p>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          checked={confirmDisarm}
          onChange={(e) => setConfirmDisarm(e.target.checked)}
          data-testid="sim-walk-promote-confirm-disarm"
        />
        Confirmo que promote deja la política activa desarmada (enabled=false).
      </label>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          checked={confirmEnableLater}
          onChange={(e) => setConfirmEnableLater(e.target.checked)}
          data-testid="sim-walk-promote-confirm-enable"
        />
        Entiendo que armar AUTO requiere un PUT aparte con enabled=true.
      </label>
      <Button
        type="button"
        variant="outline"
        disabled={promoteM.isPending || !confirmDisarm || !confirmEnableLater}
        onClick={() => promoteM.mutate()}
        data-testid="sim-walk-promote-submit"
      >
        {promoteM.isPending ? "Promoviendo…" : "Promover política del run"}
      </Button>
      {error ? (
        <p
          className="text-sm text-destructive"
          data-testid="sim-walk-promote-error"
        >
          {error}
        </p>
      ) : null}
      {message ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid="sim-walk-promote-ok"
        >
          {message}
        </p>
      ) : null}
    </div>
  );
}

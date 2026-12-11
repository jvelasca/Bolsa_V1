/**
 * AUTO Operational Monitor (§11-§15) — espejo UI read-only de la cadena AUTO.
 *
 * Ruta `/auto-monitor`. Pinta el DTO canónico: header (declarado vs habilitado) + timeline de
 * ciclo + ownership de reservas + concurrencia + huecos declarados. No interpreta ni re-deriva.
 */

import { RefreshCw } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { AutoConcurrencyPanel } from "@/features/auto-monitor/auto-concurrency-panel";
import { AutoCycleTimeline } from "@/features/auto-monitor/auto-cycle-timeline";
import { AutoMonitorHeader } from "@/features/auto-monitor/auto-monitor-header";
import { AutoReservationPanel } from "@/features/auto-monitor/auto-reservation-panel";
import { AutoOperationStoryPanel } from "@/features/auto-monitor/auto-operation-story-panel";
import { DiaDAutoPanel } from "@/features/auto-monitor/dia-d-auto-panel";
import { DiaDAsRunPanel } from "@/features/auto-monitor/dia-d-as-run-panel";
import { DiaDWalkPanel } from "@/features/auto-monitor/dia-d-walk-panel";
import { EstudioDailyOpsPanel } from "@/features/auto-monitor/estudio-daily-ops-panel";
import { StrategyVerificationPanel } from "@/features/auto-monitor/strategy-verification-panel";
import {
  AUTO_MONITOR_MODES,
  AUTO_MONITOR_MODES_WITHOUT_MONITOR_POLL,
  AutoMonitorModeToolbar,
  type AutoMonitorMode,
} from "@/features/auto-monitor/dia-d-auto-toolbar";
import { useAutoOperationalMonitor } from "@/features/auto-monitor/use-auto-operational-monitor";

/**
 * Lee el modo del monitor desde la URL. Por defecto `operation` (la historia única es la
 * vista de trabajo); `current` queda como vista cruda/experta y `dia-d` como sandbox.
 */
export function readAutoMonitorMode(
  searchParams: URLSearchParams,
): AutoMonitorMode {
  const raw = searchParams.get("mode");
  return (AUTO_MONITOR_MODES as readonly string[]).includes(raw ?? "")
    ? (raw as AutoMonitorMode)
    : "operation";
}

export function AutoMonitorPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const mode = readAutoMonitorMode(searchParams);
  // Deep-link desde la operación canónica: `?cycle=` enfoca el ciclo en la vista `current`.
  const focusCycleId = searchParams.get("cycle");
  const setMode = (next: AutoMonitorMode, focus = false) => {
    setSearchParams(
      (prev) => {
        const params = new URLSearchParams(prev);
        params.set("mode", next);
        return params;
      },
      { replace: true },
    );
    if (focus) {
      // Foco tras el commit de estado: patrón WAI-ARIA de tabs.
      requestAnimationFrame(() => {
        document.getElementById(`auto-monitor-mode-tab-${next}`)?.focus();
      });
    }
  };
  // Las pestañas DÍA-D y Operativa diaria no deben seguir sondeando
  // `/auto/operational-monitor` cada 20 s: el hook sólo se habilita en las demás
  // (su `refetch` manual sigue disponible).
  const pollMonitor = !AUTO_MONITOR_MODES_WITHOUT_MONITOR_POLL.includes(mode);
  const { view, isLoading, isError, isFetching, refetch } =
    useAutoOperationalMonitor({ enabled: pollMonitor });

  return (
    <div
      className="mx-auto max-w-5xl space-y-5 p-4 sm:p-6"
      data-testid="auto-monitor-page"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-serif text-2xl font-semibold tracking-tight">
            Monitor AUTO
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Cadena completa{" "}
            <span className="text-foreground/70">
              SIGNAL → TOP-N → RIESGO → RESERVA → ORDEN → FILL → PROTECCIÓN →
              LIQUIDACIÓN → CICLO CERRADO
            </span>{" "}
            desde el estado durable. Read-only.
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            Un paso sin traza durable se declara <strong>NO MEDIDO</strong>;
            nunca se rellena con 0.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <AutoMonitorModeToolbar mode={mode} onChange={setMode} />
          {/* En `daily`/`dia-d` cada panel trae su propio «Actualizar»: el botón global
              refrescaría el monitor oculto, no los artefactos que se están viendo. */}
          {pollMonitor ? (
            <Button
              type="button"
              size="sm"
              variant="outline"
              data-testid="auto-monitor-refresh"
              onClick={() => void refetch()}
              disabled={isFetching}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Actualizar
            </Button>
          ) : null}
        </div>
      </div>

      <section
        role="tabpanel"
        id={`auto-monitor-mode-panel-${mode}`}
        aria-labelledby={`auto-monitor-mode-tab-${mode}`}
        tabIndex={0}
      >
        {mode === "operation" ? <AutoOperationStoryPanel /> : null}

        {mode === "dia-d" ? <DiaDAutoPanel /> : null}

        {mode === "as-run" ? <DiaDAsRunPanel /> : null}

        {mode === "walk" ? <DiaDWalkPanel /> : null}

        {mode === "verification" ? <StrategyVerificationPanel /> : null}

        {mode === "daily" ? <EstudioDailyOpsPanel /> : null}

        {mode === "current" && isLoading ? (
          <p
            className="text-sm text-muted-foreground"
            data-testid="auto-monitor-loading"
          >
            Cargando monitor…
          </p>
        ) : null}

        {mode === "current" && isError ? (
          <p
            className="text-sm text-destructive"
            data-testid="auto-monitor-error"
          >
            No se pudo cargar el monitor operativo.
          </p>
        ) : null}

        {mode === "current" && view ? (
          <>
            <AutoMonitorHeader header={view.header} />

            {/* M13 — estado EXPLÍCITO de la proyección: una lectura caída se declara aquí y con
                sus fuentes, para que el vacío de los paneles no se lea como «no hay nada». */}
            {view.stateLabel === "INCOMPLETO" ? (
              <Card
                className="rounded-xl border border-destructive/40 bg-destructive/5"
                data-testid="auto-monitor-incomplete"
              >
                <CardContent className="py-3">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-destructive">
                    Lectura incompleta
                  </p>
                  <p className="mt-1 text-sm text-muted-foreground">
                    No se pudieron leer:{" "}
                    <span className="font-mono text-xs">
                      {view.incompleteReadLabels.length > 0
                        ? view.incompleteReadLabels.join(", ")
                        : "fuente no declarada"}
                    </span>
                    . El resto de la cadena se pinta tal cual se midió; lo que
                    falta no se rellena.
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {view.notes && view.notes.length > 0 ? (
              <Card className="rounded-xl border border-amber-500/30 bg-amber-500/5">
                <CardContent className="py-3">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-amber-600 dark:text-amber-400">
                    Huecos declarados
                  </p>
                  <ul
                    className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-muted-foreground"
                    data-testid="auto-monitor-notes"
                  >
                    {view.notes.map((note) => (
                      <li key={note} className="font-mono">
                        {note}
                      </li>
                    ))}
                  </ul>
                </CardContent>
              </Card>
            ) : null}

            <AutoCycleTimeline
              cycles={view.cycles}
              focusCycleId={focusCycleId}
            />

            <div className="grid gap-4 lg:grid-cols-2">
              <AutoReservationPanel reservations={view.reservations} />
              <AutoConcurrencyPanel concurrency={view.concurrency} />
            </div>
          </>
        ) : null}
      </section>
    </div>
  );
}

/**
 * Banner rojo «viaje en el tiempo» — simulación DÍA-D por valor.
 *
 * Fijo arriba mientras la sesión está abierta: deja inequívoco que la fecha que se ve
 * es la FECHA SIMULADA (cursor de la película), no hoy, y cuánto queda hasta hoy real.
 */

import { Clock } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  useValueDiaDSessionStore,
  type ValueDiaDSessionPhase,
} from "@/stores/value-dia-d-session-store";
import { cn } from "@/lib/utils";

const PHASE_LABEL: Record<ValueDiaDSessionPhase, string> = {
  setup: "Preparando viaje",
  queued: "En cola",
  running: "Simulando día a día",
  completed: "Película lista",
  failed: "Fallido",
  cancelled: "Cancelado",
};

function formatDay(day: string | null | undefined): string {
  if (!day) return "—";
  const [y, m, d] = day.slice(0, 10).split("-");
  return y && m && d ? `${d}/${m}/${y}` : day;
}

function daysBetween(from: string, to: string): number | null {
  const a = Date.parse(`${from.slice(0, 10)}T00:00:00Z`);
  const b = Date.parse(`${to.slice(0, 10)}T00:00:00Z`);
  if (!Number.isFinite(a) || !Number.isFinite(b)) return null;
  return Math.round((b - a) / 86_400_000);
}

export function ValueDiaDBanner({
  onExit,
  exitLabel = "Volver a hoy",
}: {
  onExit?: () => void;
  /** Etiqueta del botón de salida según el origen (p. ej. «Volver a DECISIÓN»). */
  exitLabel?: string;
}) {
  const session = useValueDiaDSessionStore((s) => s.session);
  const update = useValueDiaDSessionStore((s) => s.update);
  if (!session) return null;

  const simulatedDay = session.cursorDay ?? session.diaD;
  const hasCursor =
    session.cursorIndex != null &&
    session.totalDays != null &&
    session.totalDays > 0;
  const progressPct = hasCursor
    ? Math.round(
        ((session.cursorIndex! + 1) / Math.max(1, session.totalDays!)) * 100,
      )
    : 0;
  const remaining = daysBetween(simulatedDay, session.today);
  const active =
    session.phase === "setup" ||
    session.phase === "queued" ||
    session.phase === "running";
  const indeterminate = session.phase === "running" && !hasCursor;

  return (
    <div
      className="sticky top-0 z-30 space-y-1.5 rounded-lg border-2 border-red-600 bg-red-600 px-3 py-2 text-white shadow-md"
      role="status"
      aria-live="polite"
      aria-busy={active ? "true" : undefined}
      data-testid="value-dia-d-banner"
      data-phase={session.phase}
      data-simulated-day={simulatedDay}
    >
      <div className="flex flex-wrap items-center gap-2 text-[11px]">
        <span className="rounded bg-white px-1.5 py-0.5 text-[10px] font-black tracking-wider text-red-700">
          VIAJE EN EL TIEMPO
        </span>
        <span className="font-bold">DÍA-D por valor · {session.symbol}</span>
        <span className="opacity-90">
          {session.policyLabel} · modo {session.mode}
        </span>
        <span
          className="inline-flex items-center gap-1 rounded border border-white/40 bg-black/15 px-1.5 py-0.5 text-[10px]"
          data-testid="value-dia-d-banner-phase"
        >
          {active ? (
            <Clock
              className={cn(
                "h-3 w-3 shrink-0",
                session.phase === "running" && "animate-pulse",
              )}
              aria-hidden
            />
          ) : null}
          {PHASE_LABEL[session.phase]}
        </span>
        <span className="opacity-90">
          Dinero virtual · no escribe tu cartera real
        </span>
        <span className="ml-auto flex items-center gap-1.5">
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="h-6 border-white/50 bg-white/10 px-2 text-[10px] text-white hover:bg-white/20"
            onClick={() => update({ fullBleed: !session.fullBleed })}
            data-testid="value-dia-d-banner-fullscreen"
          >
            {session.fullBleed
              ? "Salir pantalla completa"
              : "Pantalla completa"}
          </Button>
          {onExit ? (
            <Button
              type="button"
              size="sm"
              variant="outline"
              className="h-6 border-white/50 bg-white/10 px-2 text-[10px] text-white hover:bg-white/20"
              onClick={onExit}
              data-testid="value-dia-d-banner-exit"
            >
              {exitLabel}
            </Button>
          ) : null}
        </span>
      </div>

      <div className="flex flex-wrap items-end gap-x-6 gap-y-1">
        <div>
          <p className="text-[10px] uppercase tracking-wide opacity-80">
            Fecha simulada
          </p>
          <p
            className="font-mono text-2xl font-black leading-none"
            data-testid="value-dia-d-banner-simulated"
          >
            {formatDay(simulatedDay)}
          </p>
        </div>
        <div className="opacity-90">
          <p className="text-[10px] uppercase tracking-wide opacity-80">
            Hoy real
          </p>
          <p
            className="font-mono text-base font-semibold leading-none"
            data-testid="value-dia-d-banner-today"
          >
            {formatDay(session.today)}
          </p>
        </div>
        <div className="text-[11px] opacity-90">
          <p data-testid="value-dia-d-banner-day-counter">
            {hasCursor
              ? `día ${session.cursorIndex! + 1}/${session.totalDays}`
              : "día —"}
          </p>
          <p>
            {remaining != null && remaining > 0
              ? `faltan ${remaining} días naturales para hoy`
              : remaining === 0
                ? "has llegado a hoy"
                : ""}
          </p>
        </div>
      </div>

      <div className="space-y-0.5">
        <div
          className="relative h-2 overflow-hidden rounded-full bg-white/25"
          role="progressbar"
          aria-label="Avance DÍA-D → hoy"
          aria-valuemin={0}
          aria-valuemax={100}
          {...(indeterminate
            ? {
                "aria-valuetext":
                  "Simulación en curso: sin dato de avance todavía",
              }
            : { "aria-valuenow": progressPct })}
          data-testid="value-dia-d-banner-progress"
          data-indeterminate={indeterminate ? "true" : undefined}
        >
          {indeterminate ? (
            <div className="dia-d-progress-indeterminate absolute inset-y-0 w-1/3 rounded-full bg-white/90" />
          ) : (
            <div
              className={cn(
                "absolute inset-y-0 left-0 rounded-full bg-white transition-[width] duration-200",
              )}
              style={{ width: `${progressPct}%` }}
            />
          )}
        </div>
        <div className="flex justify-between font-mono text-[10px] opacity-90">
          <span>DÍA-D {formatDay(session.diaD)}</span>
          <span>→ {formatDay(simulatedDay)} →</span>
          <span>HOY {formatDay(session.today)}</span>
        </div>
      </div>
    </div>
  );
}

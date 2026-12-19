/**
 * DÍA-D AUTO — panel del sandbox: declarado vs ejecutado, paso a paso.
 *
 * Read-only. Pinta el artefacto que produce el CLI `v2_89_dia_d_auto_replay.py`: un paso por
 * cada eslabón de la cadena AUTO, con la magnitud DECLARADA por el replay, la EJECUTADA real
 * (hechos durables de D, si existen) y su veredicto. Un valor no medido se rotula
 * `NO MEDIDO`; nunca se dibuja un 0 de relleno.
 */

import { useEffect, useMemo, useState, type KeyboardEvent } from "react";
import { useSearchParams } from "react-router-dom";
import type { components } from "@/api/schema";
import { absentDataLabel } from "@/components/absent-data";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { DiaDAutoFeedbackPanel } from "@/features/auto-monitor/dia-d-auto-feedback-panel";
import { DiaDEvidenceAggregatePanel } from "@/features/auto-monitor/dia-d-evidence-aggregate-panel";
import { PaperEvidencePanel } from "@/features/auto-monitor/paper-evidence-panel";
import {
  useAutoDiaDReplay,
  useAutoDiaDReplayDays,
} from "@/features/auto-monitor/use-auto-dia-d-replay";
import { useDiaDReplayJob } from "@/features/auto-monitor/use-dia-d-replay-job";

type DiaDAutoReplayDto = components["schemas"]["DiaDAutoReplayDto"];
type DiaDAutoStepDto = components["schemas"]["DiaDAutoStepDto"];

const VERDICT_STYLE: Record<string, string> = {
  MATCH: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
  DIVERGENT: "bg-destructive/15 text-destructive",
  NOT_MEASURED: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
  PARTIAL: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
};

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

/**
 * Reduce el error de un job a su causa legible: las líneas `DeprecationWarning` de
 * Python (p. ej. `asyncio.set_event_loop_policy`) no son el motivo del fallo y no
 * deben tapar la línea `# BLOQUEADO: …`. Espejo de `_compact_error_tail` del worker
 * para jobs históricos que ya tengan el error ruidoso guardado en la cola.
 */
export function compactJobError(raw: string | null | undefined): string {
  const lines = String(raw ?? "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  if (lines.length === 0) return "sin detalle";
  const blocked = [...lines]
    .reverse()
    .find((line) => line.startsWith("# BLOQUEADO"));
  if (blocked) return blocked;
  const useful = lines.filter(
    (line) =>
      !line.includes("DeprecationWarning") &&
      !line.includes("set_event_loop_policy") &&
      !line.includes("WindowsSelectorEventLoopPolicy"),
  );
  return useful[useful.length - 1] ?? lines[lines.length - 1]!;
}

/** Un valor no medido es `NO MEDIDO`; nunca un `0` de relleno. */
export function formatDiaDValue(value: unknown): string {
  if (value === null || value === undefined) return "NO MEDIDO";
  if (typeof value === "number") {
    return Number.isInteger(value) ? String(value) : value.toFixed(2);
  }
  return String(value);
}

function VerdictBadge({
  verdict,
  testIdPrefix = "dia-d-auto",
}: {
  verdict: string;
  testIdPrefix?: string;
}) {
  return (
    <span
      data-testid={`${testIdPrefix}-step-verdict`}
      data-verdict={verdict}
      className={cn(
        "rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide",
        VERDICT_STYLE[verdict] ?? "bg-muted text-muted-foreground",
      )}
    >
      {verdict}
    </span>
  );
}

function StepRow({
  row,
  testIdPrefix = "dia-d-auto",
}: {
  row: DiaDAutoStepDto;
  testIdPrefix?: string;
}) {
  return (
    <tr
      data-testid={`${testIdPrefix}-step`}
      data-step={row.step}
      data-verdict={row.verdict}
      className="border-t border-border/50"
    >
      <td className="py-1.5 pr-3 font-mono text-[11px] text-foreground/90">
        {row.step}
      </td>
      <td className="py-1.5 pr-3 tabular-nums text-[11px]">
        {formatDiaDValue(row.declared)}
      </td>
      <td className="py-1.5 pr-3 tabular-nums text-[11px]">
        {formatDiaDValue(row.executed)}
      </td>
      <td className="py-1.5 pr-3">
        <VerdictBadge verdict={row.verdict} testIdPrefix={testIdPrefix} />
      </td>
      <td className="py-1.5 text-[10px] uppercase tracking-wide text-muted-foreground">
        {row.measurement}
      </td>
    </tr>
  );
}

/**
 * Tabla canónica de los 9 pasos de la cadena AUTO (declarado vs ejecutado vs veredicto).
 * Reutilizada por el sandbox global y por la verificación DÍA-D de cada valor en ESTUDIO.
 */
export function DiaDStepsTable({
  steps,
  testIdPrefix = "dia-d-auto",
}: {
  steps: DiaDAutoStepDto[] | undefined;
  testIdPrefix?: string;
}) {
  return (
    <table className="w-full" data-testid={`${testIdPrefix}-steps`}>
      <thead>
        <tr className="text-left text-[10px] uppercase tracking-wide text-muted-foreground">
          <th className="pb-1 pr-3 font-semibold">Paso</th>
          <th className="pb-1 pr-3 font-semibold">Declarado</th>
          <th className="pb-1 pr-3 font-semibold">Ejecutado</th>
          <th className="pb-1 pr-3 font-semibold">Veredicto</th>
          <th className="pb-1 font-semibold">Medición</th>
        </tr>
      </thead>
      <tbody>
        {(steps ?? []).map((row) => (
          <StepRow key={row.step} row={row} testIdPrefix={testIdPrefix} />
        ))}
      </tbody>
    </table>
  );
}

/** Tarjeta OOS real del ciclo de D (reutilizable por sandbox y verificación por valor). */
export function DiaDOosCard({
  oos,
  testIdPrefix = "dia-d-auto",
}: {
  oos: DiaDAutoReplayDto["oos"] | undefined;
  testIdPrefix?: string;
}) {
  if (!oos) return null;
  return (
    <Card className="rounded-xl border border-border bg-card">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm">OOS real del ciclo de D</CardTitle>
      </CardHeader>
      <CardContent
        className="space-y-1 text-[11px]"
        data-testid={`${testIdPrefix}-oos`}
      >
        <p className="tabular-nums text-muted-foreground">
          cerrados {formatDiaDValue(oos.closedCount)} · vivos{" "}
          {formatDiaDValue(oos.openCount)} · R{" "}
          {formatDiaDValue(oos.realizedRTotal)} · n/d{" "}
          {formatDiaDValue(oos.unmeasuredCount)}
        </p>
        {(oos.realized ?? []).length === 0 && (oos.open ?? []).length === 0 ? (
          <p className="text-muted-foreground">
            El ciclo abierto en D no se cerró dentro del horizonte simulado.
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}

/** Límites declarados del artefacto (reutilizable por sandbox y verificación por valor). */
export function DiaDLimitsCard({
  limits,
  testIdPrefix = "dia-d-auto",
}: {
  limits: string[] | undefined;
  testIdPrefix?: string;
}) {
  if (!limits || limits.length === 0) return null;
  return (
    <Card className="rounded-xl border border-amber-500/30 bg-amber-500/5">
      <CardContent className="py-3" data-testid={`${testIdPrefix}-limits`}>
        <p className="text-[10px] font-semibold uppercase tracking-wide text-amber-600 dark:text-amber-400">
          Límites declarados
        </p>
        <ul className="mt-1 space-y-0.5 text-[11px] text-muted-foreground">
          {limits.map((limit) => (
            <li key={limit}>- {limit}</li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

function NotAvailable({ detail }: { detail: DiaDAutoReplayDto }) {
  const reason = detail.notes?.[0] ?? "artifact_not_found";
  const messages: Record<string, string> = {
    artifact_not_found:
      "No hay artefacto para este día. Ejecuta el sandbox con «Ejecutar DÍA-D ahora» o por CLI.",
    no_account_scope: "Sin cuenta activa: no se puede resolver el artefacto.",
    invalid_day: "Fecha inválida.",
  };
  return (
    <Card
      className="rounded-xl border border-dashed border-border bg-card"
      data-testid="dia-d-auto-not-available"
      data-reason={reason}
    >
      <CardContent className="py-6">
        <p className="text-xs text-muted-foreground">
          {messages[reason] ?? reason}
        </p>
        <p className="mt-2 font-mono text-[10px] text-muted-foreground">
          uv run --no-sync python
          apps/api-python/scripts/v2_89_dia_d_auto_replay.py --at {detail.day}{" "}
          --json
        </p>
      </CardContent>
    </Card>
  );
}

/** Estado del job DÍA-D de `(cuenta, día)`, compartido por lanzador y procedencia. */
type DiaDReplayJobState = ReturnType<typeof useDiaDReplayJob>;

function DiaDReplayLaunch({
  day,
  hasArtifact,
  jobState,
}: {
  day: string | null;
  hasArtifact: boolean;
  jobState: DiaDReplayJobState;
}) {
  const { job, hasAccount, isRunning, isQueuing, run, runError, jobError } =
    jobState;
  const phase = job?.progress?.phase ?? null;
  const percent = job?.progress?.percent ?? null;
  const failed = job?.status === "failed";
  const completed = job?.status === "completed";
  const transportError = runError ?? jobError;

  return (
    <div className="space-y-2" data-testid="dia-d-auto-launch">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          size="sm"
          data-testid="dia-d-auto-run"
          disabled={!day || !hasAccount || isRunning || isQueuing}
          onClick={() => run()}
        >
          {isRunning || isQueuing
            ? "Ejecutando DÍA-D…"
            : "Ejecutar DÍA-D ahora"}
        </Button>
        {job ? (
          <span
            data-testid="dia-d-auto-job-status"
            data-status={job.status}
            className="text-[10px] uppercase tracking-wide text-muted-foreground"
          >
            job {job.status} · intento {job.attempt}
          </span>
        ) : null}
        {!hasAccount ? (
          <span
            data-testid="dia-d-auto-run-no-account"
            className="text-[10px] text-muted-foreground"
          >
            Sin cuenta activa: no se puede encolar.
          </span>
        ) : null}
      </div>

      {isRunning ? (
        <div
          data-testid="dia-d-auto-job-progress"
          data-phase={phase ?? ""}
          className="space-y-1"
        >
          <p className="text-[11px] tabular-nums text-muted-foreground">
            {phase ? `Fase ${phase}` : "Progreso no declarado todavía"}
            {percent != null ? ` · ${percent}%` : ""}
          </p>
          {percent != null ? (
            <div className="h-1.5 w-full overflow-hidden rounded bg-muted">
              <div
                className="h-full bg-primary transition-all"
                style={{ width: `${Math.min(100, Math.max(0, percent))}%` }}
              />
            </div>
          ) : null}
        </div>
      ) : null}

      {failed ? (
        <p
          role="alert"
          data-testid="dia-d-auto-job-error"
          className="text-xs text-destructive"
        >
          La última ejecución falló: {compactJobError(job?.error)}
        </p>
      ) : null}

      {failed && hasArtifact ? (
        <p
          data-testid="dia-d-auto-stale-artifact"
          className="text-[11px] text-amber-600 dark:text-amber-400"
        >
          Se muestra el artefacto anterior de {day}; la ejecución fallida no lo
          ha sustituido.
        </p>
      ) : null}

      {completed ? (
        <p
          data-testid="dia-d-auto-job-completed"
          className="text-[11px] text-emerald-600 dark:text-emerald-400"
        >
          Artefacto generado para {job?.day}.
        </p>
      ) : null}

      {transportError ? (
        <p
          role="alert"
          data-testid="dia-d-auto-job-transport-error"
          className="text-xs text-destructive"
        >
          No se pudo consultar la ejecución:{" "}
          {transportError instanceof Error
            ? transportError.message
            : "error desconocido"}
          .
        </p>
      ) : null}
    </div>
  );
}

/**
 * Nivel 1 de lectura: qué se midió, cuánto se desvía y **si la muestra alcanza**.
 *
 * Un día sin ciclos cerrados o sin pasos medidos NO se presenta con color de aprobación: el
 * titular es «Evidencia insuficiente». El veredicto del artefacto se mantiene visible como
 * dato, no como certificación.
 */
export function DiaDLevelOneSummary({
  detail,
  testIdPrefix = "dia-d-auto",
}: {
  detail: DiaDAutoReplayDto;
  testIdPrefix?: string;
}) {
  const steps = detail.steps ?? [];
  const measured = steps.filter((row) => row.measurement === "COMPLETE").length;
  // O-3 — `null` NO es `0`: un `oos` ausente es un hueco de medición y se lee como tal.
  // Antes `?? 0` lo pintaba como «0 cerrados», que es una afirmación que el artefacto no
  // hizo: la misma suciedad que rellenar un precio no medido con 0.
  const closed = detail.oos?.closedCount ?? null;
  const open = detail.oos?.openCount ?? null;
  const insufficient =
    steps.length === 0 || measured === 0 || closed === null || closed === 0;
  const verdict = detail.summary?.verdict ?? "NOT_MEASURED";
  const meta = detail.meta ?? {};
  /**
   * P1-01 — `0` solo si se midió. `notMeasured` ausente se deriva del número de
   * pasos **solo si hay pasos**; sin pasos no hay recuento que derivar y el hueco
   * se declara (`NO MEDIDO`) en vez de pintar un `0`.
   */
  const notMeasuredLabel = formatDiaDValue(
    detail.summary?.notMeasured ??
      (steps.length > 0 ? steps.length - measured : null),
  );

  return (
    <section
      data-testid={`${testIdPrefix}-level1`}
      data-insufficient={String(insufficient)}
      className={cn(
        "space-y-1 rounded-lg border px-3 py-2",
        insufficient
          ? "border-amber-500/30 bg-amber-500/5"
          : "border-border bg-muted/30",
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span
          data-testid={`${testIdPrefix}-level1-headline`}
          data-verdict={insufficient ? "INSUFFICIENT" : verdict}
          className={cn(
            "rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide",
            insufficient
              ? "bg-amber-500/15 text-amber-600 dark:text-amber-400"
              : (VERDICT_STYLE[verdict] ?? "bg-muted text-muted-foreground"),
          )}
        >
          {insufficient ? "Evidencia insuficiente" : verdict}
        </span>
        <span className="text-[11px] tabular-nums text-muted-foreground">
          {measured}/{steps.length} pasos medidos ·{" "}
          {formatDiaDValue(detail.summary?.divergent)} divergencias ·{" "}
          {notMeasuredLabel} sin medir
        </span>
      </div>
      <p className="text-[10px] text-muted-foreground">
        cobertura del universo:{" "}
        {meta.watchSize != null ? String(meta.watchSize) : "NO MEDIDO"} valores
        ({String(meta.watchSource ?? "fuente no declarada")})
        {meta.universeExcludedNoBars != null
          ? ` · excluidos sin barras ${String(meta.universeExcludedNoBars)}`
          : ""}
        {meta.survivorBiasRisk === true
          ? " · riesgo de sesgo de supervivencia declarado"
          : ""}
      </p>
      <p className="text-[10px] tabular-nums text-muted-foreground">
        muestra OOS: {formatDiaDValue(closed)} cerrados ·{" "}
        {formatDiaDValue(open)} vivos · R{" "}
        {formatDiaDValue(detail.oos?.realizedRTotal)} ·{" "}
        {formatDiaDValue(detail.oos?.unmeasuredCount)} sin medir ·{" "}
        {formatDiaDValue(detail.limits?.length)} límites declarados
      </p>
      {insufficient ? (
        <p className="text-[10px] text-amber-600 dark:text-amber-400">
          No es una aprobación: la muestra no alcanza para sostener el
          veredicto.
        </p>
      ) : null}
    </section>
  );
}

/**
 * Separa dos hechos que la UI mezclaba: la **ejecución solicitada** (job durable, con su
 * estado y marcas de tiempo) y el **artefacto válido** que se está leyendo (con su mtime y la
 * identidad de su cabecera). Sin job observado se declara; nunca se infiere del artefacto.
 */
function DiaDArtifactProvenance({
  job,
  detail,
}: {
  job: DiaDReplayJobState["job"];
  detail: DiaDAutoReplayDto | null;
}) {
  const available = Boolean(detail?.available);
  const meta = detail?.meta ?? {};
  return (
    <Card className="rounded-xl border border-border bg-card">
      <CardContent
        className="grid gap-3 py-3 sm:grid-cols-2"
        data-testid="dia-d-auto-provenance"
      >
        <div data-testid="dia-d-auto-last-run">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
            Última ejecución solicitada
          </p>
          {job ? (
            <p className="text-[11px] text-muted-foreground">
              job <span className="font-mono">{job.id}</span> · {job.status} ·
              día {job.day} · creado {job.createdAt ?? absentDataLabel()} · fin{" "}
              {job.finishedAt ?? absentDataLabel()}
            </p>
          ) : (
            <p className="text-[11px] text-muted-foreground">
              Sin job observado para este día (puede haber artefacto de una
              ejecución anterior).
            </p>
          )}
        </div>
        <div data-testid="dia-d-auto-last-artifact">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
            Último artefacto válido
          </p>
          {available ? (
            <p className="text-[11px] text-muted-foreground">
              {detail?.artifactModifiedAt ?? "sin marca de tiempo"} · cuenta{" "}
              {String(meta.account ?? absentDataLabel())} · versión{" "}
              {String(meta.versionA ?? absentDataLabel())} · horizonte{" "}
              {meta.horizonDays != null
                ? `${String(meta.horizonDays)} d`
                : absentDataLabel()}
              {meta.sessionDay ? ` · sesión ${String(meta.sessionDay)}` : ""}
            </p>
          ) : (
            <p className="text-[11px] text-muted-foreground">
              Sin artefacto válido para {detail?.day ?? "este día"}.
            </p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export function DiaDAutoSandbox() {
  const daysQuery = useAutoDiaDReplayDays();
  const [searchParams, setSearchParams] = useSearchParams();
  const [day, setDayState] = useState<string | null>(searchParams.get("day"));
  const days = useMemo(() => daysQuery.data?.days ?? [], [daysQuery.data]);
  // Contexto de navegación desde la ficha diaria: NO convierte este sandbox (global) en una
  // validación individual de la señal de ese valor.
  const symbolContext = searchParams.get("symbol");

  useEffect(() => {
    if (!day && days.length > 0) {
      setDayState(days[0] ?? null);
    }
  }, [day, days]);

  // El día D vive en la URL: cambiar de vista (o compartir el enlace) no lo pierde.
  const setDay = (next: string | null) => {
    setDayState(next);
    setSearchParams(
      (prev) => {
        const params = new URLSearchParams(prev);
        if (next) params.set("day", next);
        else params.delete("day");
        return params;
      },
      { replace: true },
    );
  };

  const detailQuery = useAutoDiaDReplay(day);
  const detail = detailQuery.data;
  const jobState = useDiaDReplayJob(day);

  return (
    <div className="space-y-4" data-testid="dia-d-auto-panel">
      <Card className="rounded-xl border border-border bg-card">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">
            DÍA-D AUTO · sandbox read-only
          </CardTitle>
          <p className="text-[11px] text-muted-foreground">
            Simula el motor AUTO en una fecha pasada y contrasta lo declarado
            con lo ejecutado real. No sustituye la ventana PAPER.
          </p>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <label
              className="text-[11px] text-muted-foreground"
              htmlFor="dia-d-auto-day"
            >
              Fecha D
            </label>
            <input
              id="dia-d-auto-day"
              data-testid="dia-d-auto-day-input"
              type="date"
              max={todayIso()}
              value={day ?? ""}
              onChange={(event) => setDay(event.target.value || null)}
              className="h-8 rounded-md border border-border bg-background px-2 text-xs tabular-nums"
            />
            {days.length > 0 ? (
              <span className="text-[10px] text-muted-foreground">
                {days.length} día(s) con artefacto
              </span>
            ) : null}
            <Button
              type="button"
              size="sm"
              variant="outline"
              data-testid="dia-d-auto-refresh"
              onClick={() => {
                // Refresca lo que se VE (días + artefacto del día), no el monitor oculto.
                void daysQuery.refetch();
                void detailQuery.refetch();
              }}
            >
              Actualizar
            </Button>
          </div>

          {days.length > 0 ? (
            <div
              className="flex flex-wrap gap-1.5"
              data-testid="dia-d-auto-days"
            >
              {days.map((available) => (
                <Button
                  key={available}
                  type="button"
                  size="sm"
                  variant={available === day ? "default" : "outline"}
                  className="h-6 rounded px-2 text-[10px] tabular-nums"
                  onClick={() => setDay(available)}
                >
                  {available}
                </Button>
              ))}
            </div>
          ) : null}

          <p
            className="text-[10px] text-muted-foreground"
            data-testid="dia-d-auto-session-hint"
          >
            Si la fecha no es una sesión con barra D1 (festivo o fin de semana),
            el replay se ejecuta sobre la sesión anterior y la resolución queda
            declarada en el artefacto.
          </p>

          {symbolContext ? (
            <p
              className="rounded border border-border bg-muted/40 px-2 py-1 text-[10px] text-muted-foreground"
              data-testid="dia-d-auto-symbol-context"
            >
              Contexto recibido: <strong>{symbolContext}</strong>. Este sandbox
              es una comprobación <strong>global del día</strong>, no una
              validación individual de esa señal.
            </p>
          ) : null}

          <DiaDReplayLaunch
            day={day}
            hasArtifact={Boolean(detail?.available)}
            jobState={jobState}
          />
        </CardContent>
      </Card>

      <DiaDArtifactProvenance job={jobState.job} detail={detail ?? null} />

      {detail?.available &&
      detail.meta?.sessionDay &&
      String(detail.meta.sessionDay) !== String(detail.day) ? (
        <p
          role="status"
          className="rounded-md border border-sky-500/40 bg-sky-500/10 px-3 py-2 text-[11px] text-sky-700 dark:text-sky-300"
          data-testid="dia-d-auto-session-resolution"
          data-requested-day={String(detail.meta.requestedDay ?? detail.day)}
          data-session-day={String(detail.meta.sessionDay)}
        >
          D solicitado <strong>{String(detail.day)}</strong> no tiene barra D1
          (no es sesión): se verificó la sesión anterior{" "}
          <strong>{String(detail.meta.sessionDay)}</strong>
          {detail.meta?.dayResolution &&
          typeof detail.meta.dayResolution === "object" &&
          (detail.meta.dayResolution as { reason?: string }).reason
            ? ` · motivo: ${String((detail.meta.dayResolution as { reason?: string }).reason)}`
            : ""}
          .
        </p>
      ) : null}

      {daysQuery.isLoading ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid="dia-d-auto-loading"
        >
          Cargando días…
        </p>
      ) : null}

      {daysQuery.isError ? (
        <p className="text-sm text-destructive" data-testid="dia-d-auto-error">
          No se pudieron cargar los días del sandbox.
        </p>
      ) : null}

      {/* v111 — el error de DETALLE no se silencia: si falla el día seleccionado hay que
          declararlo (antes solo se veía el error de la LISTA y el detalle podía parecer vacío). */}
      {detailQuery.isError ? (
        <p
          className="text-sm text-destructive"
          data-testid="dia-d-auto-detail-error"
          role="alert"
        >
          No se pudo cargar el artefacto de {day ?? "el día seleccionado"}:{" "}
          {detailQuery.error instanceof Error
            ? detailQuery.error.message
            : "error desconocido"}
          .
        </p>
      ) : null}

      {day === null && !daysQuery.isLoading ? (
        <p
          className="text-xs text-muted-foreground"
          data-testid="dia-d-auto-empty"
        >
          Elige una fecha D para ver la comparación declarado vs ejecutado.
        </p>
      ) : null}

      {detailQuery.isFetching && !detail ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid="dia-d-auto-loading"
        >
          Cargando artefacto…
        </p>
      ) : null}

      {detail && !detail.available ? <NotAvailable detail={detail} /> : null}

      {detail && detail.available ? (
        <>
          <Card className="rounded-xl border border-border bg-card">
            <CardHeader className="pb-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle className="text-sm">{detail.day}</CardTitle>
                {detail.summary ? (
                  <div className="flex items-center gap-2">
                    <VerdictBadge verdict={detail.summary.verdict} />
                    <span
                      className="text-[10px] tabular-nums text-muted-foreground"
                      data-testid="dia-d-auto-summary"
                    >
                      match {detail.summary.match} · divergen{" "}
                      {detail.summary.divergent} · n/d{" "}
                      {detail.summary.notMeasured}
                    </span>
                  </div>
                ) : null}
              </div>
              <p className="text-[10px] text-muted-foreground">
                cuenta {String(detail.meta?.account ?? absentDataLabel())} ·
                versión {String(detail.meta?.versionA ?? absentDataLabel())} ·
                replay {String(detail.meta?.replayStart ?? absentDataLabel())} →{" "}
                {String(detail.meta?.replayEnd ?? absentDataLabel())}
              </p>
            </CardHeader>
            <CardContent className="space-y-3">
              <DiaDLevelOneSummary detail={detail} />
              <DiaDStepsTable steps={detail.steps} />
            </CardContent>
          </Card>

          <DiaDOosCard oos={detail.oos} />
          <DiaDLimitsCard limits={detail.limits} />
        </>
      ) : null}
    </div>
  );
}

export type DiaDAutoView = "sandbox" | "feedback";

const DIA_D_VIEWS: readonly DiaDAutoView[] = ["sandbox", "feedback"];

/** Lee la sub-vista DÍA-D de la URL (por defecto `sandbox`). */
export function readDiaDAutoView(searchParams: URLSearchParams): DiaDAutoView {
  const raw = searchParams.get("view");
  return (DIA_D_VIEWS as readonly string[]).includes(raw ?? "")
    ? (raw as DiaDAutoView)
    : "sandbox";
}

function DiaDAutoViewToolbar({
  view,
  onChange,
}: {
  view: DiaDAutoView;
  /** `focus` pide mover el foco a la pestaña activa tras el commit (patrón WAI-ARIA). */
  onChange: (view: DiaDAutoView, focus?: boolean) => void;
}) {
  const onTabKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    const index = DIA_D_VIEWS.indexOf(view);
    let nextIndex: number | null = null;
    if (event.key === "ArrowRight") {
      nextIndex = (index + 1) % DIA_D_VIEWS.length;
    } else if (event.key === "ArrowLeft") {
      nextIndex = (index - 1 + DIA_D_VIEWS.length) % DIA_D_VIEWS.length;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = DIA_D_VIEWS.length - 1;
    }
    if (nextIndex === null) return;
    event.preventDefault();
    onChange(DIA_D_VIEWS[nextIndex]!, true);
  };

  return (
    <div
      role="tablist"
      aria-label="Vista del DÍA-D AUTO"
      data-testid="dia-d-auto-view-toolbar"
      className="inline-flex rounded-lg border border-border bg-muted/40 p-0.5"
    >
      {(
        [
          { id: "sandbox", label: "Sandbox por día" },
          { id: "feedback", label: "Feedback por valor" },
        ] as const
      ).map((option) => (
        <Button
          key={option.id}
          type="button"
          size="sm"
          variant="ghost"
          id={`dia-d-auto-view-tab-${option.id}`}
          role="tab"
          aria-selected={view === option.id}
          aria-controls={`dia-d-auto-view-panel-${option.id}`}
          tabIndex={view === option.id ? 0 : -1}
          data-testid={`dia-d-auto-view-${option.id}`}
          onClick={() => onChange(option.id)}
          onKeyDown={onTabKeyDown}
          className={cn(
            "h-7 rounded-md px-3 text-xs",
            view === option.id
              ? "bg-background text-foreground shadow-sm"
              : "text-muted-foreground",
          )}
        >
          {option.label}
        </Button>
      ))}
    </div>
  );
}

export function DiaDAutoPanel() {
  const [searchParams, setSearchParams] = useSearchParams();
  const view = readDiaDAutoView(searchParams);
  const setView = (next: DiaDAutoView, focus = false) => {
    setSearchParams(
      (prev) => {
        const params = new URLSearchParams(prev);
        params.set("view", next);
        return params;
      },
      { replace: true },
    );
    if (focus) {
      // Foco tras el commit de estado: patrón WAI-ARIA de tabs.
      requestAnimationFrame(() => {
        document.getElementById(`dia-d-auto-view-tab-${next}`)?.focus();
      });
    }
  };
  return (
    <div className="space-y-4" data-testid="dia-d-auto-root" data-view={view}>
      <DiaDEvidenceAggregatePanel activeView={view} />
      <PaperEvidencePanel />
      <DiaDAutoViewToolbar view={view} onChange={setView} />
      <section
        role="tabpanel"
        id={`dia-d-auto-view-panel-${view}`}
        aria-labelledby={`dia-d-auto-view-tab-${view}`}
        tabIndex={0}
      >
        {view === "feedback" ? <DiaDAutoFeedbackPanel /> : <DiaDAutoSandbox />}
      </section>
    </div>
  );
}

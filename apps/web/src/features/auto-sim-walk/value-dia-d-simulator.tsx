/**
 * DÍA-D por valor — simulación AUTO D→hoy con reproductor día a día.
 *
 * Reutiliza `/api/dia-d-sim/runs` (Sim Walk) con `valueSymbol`: el servidor
 * resuelve estrategia y barras, congela la política y falla cerrado si no hay
 * estrategia resoluble. Dinero VIRTUAL; esta UI no emite órdenes ni muta la
 * política activa.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { useActiveAccount } from "@/features/accounts/use-active-account";
import {
  honestyCopyForMode,
  SIM_WALK_HONESTY_LABEL,
  SIM_WALK_HONESTY_LABEL_B,
  SIM_WALK_MODE_A,
  SIM_WALK_MODE_B,
  SIM_WALK_VIRTUAL_MONEY,
  type SimWalkMode,
} from "@/features/auto-sim-walk/sim-walk-honesty";
import {
  formatMetricValue,
  formatOptionalNumber,
  formatSimWalkProgress,
  honestyLabelOrDefault,
  isSimWalkActive,
  isSimWalkPollPaused,
  metricNumber,
  parseSimWalkProgress,
  parseSimWalkResult,
  SIM_WALK_DETAIL_POLL_MS,
  SIM_WALK_GAP,
  SIM_WALK_POLL_PAUSED_QUEUED,
  simWalkRefetchIntervalMs,
  statusLabel,
  type DiaDSimRunDto,
  type SimWalkDailyRow,
  type SimWalkFill,
  type SimWalkResultView,
} from "@/features/auto-sim-walk/sim-walk-model";
import { api } from "@/lib/api";
import { formatNumberWith, formatPct } from "@/lib/format";

const SAVED_POLICIES_KEY = "saved-portfolio-auto-policies";
const VALUE_RUN_KEY = "value-dia-d-sim-run";
const DEFAULT_POLICY_LABEL = "Política activa (congelada al lanzar)";
const FALLBACK_DIA_D_DAYS = 30;

export const VALUE_DIA_D_SIM_HONESTY_BANNER =
  "No es PAPER ni autoriza dinero real. La fecha simulada es un cursor de reproducción (no cambia el reloj real de la app)." as const;

function isoToday(): string {
  return new Date().toISOString().slice(0, 10);
}

function isIsoDate(value: string | null | undefined): value is string {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = Date.parse(`${value}T00:00:00Z`);
  return Number.isFinite(parsed);
}

function shiftIsoDate(date: string, days: number): string {
  const base = new Date(`${date}T00:00:00Z`);
  if (!Number.isFinite(base.getTime())) {
    return new Date().toISOString().slice(0, 10);
  }
  base.setUTCDate(base.getUTCDate() + days);
  return base.toISOString().slice(0, 10);
}

function defaultDiaDDate(today: string): string {
  return shiftIsoDate(today, -FALLBACK_DIA_D_DAYS);
}

function previousIsoDate(today: string): string {
  return shiftIsoDate(today, -1);
}

type FrozenLaunch = {
  runId: string;
  symbol: string;
  diaD: string;
  today: string;
};

type SymbolConflict = {
  runId: string;
  symbol: string | null;
};

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  return value as Record<string, unknown>;
}

function normalizeRunSymbol(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim().toUpperCase();
  return trimmed ? trimmed : null;
}

function declaredRunSymbols(run: DiaDSimRunDto): {
  payloadSymbol: string | null;
  resultSymbol: string | null;
} {
  const payload = asRecord(run.payload);
  const result = asRecord(run.result);
  return {
    payloadSymbol: normalizeRunSymbol(payload?.valueSymbol),
    resultSymbol: normalizeRunSymbol(result?.valueSymbol),
  };
}

function runBelongsToSymbol(run: DiaDSimRunDto, requested: string): boolean {
  const { payloadSymbol, resultSymbol } = declaredRunSymbols(run);
  const declared = [payloadSymbol, resultSymbol].filter(
    (value): value is string => value != null,
  );
  if (declared.length === 0) return false;
  return declared.every((value) => value === requested);
}

function conflictForRun(
  run: DiaDSimRunDto,
  requested: string,
): SymbolConflict | null {
  if (runBelongsToSymbol(run, requested)) return null;
  const { payloadSymbol, resultSymbol } = declaredRunSymbols(run);
  const mismatchSymbol =
    payloadSymbol && payloadSymbol !== requested
      ? payloadSymbol
      : resultSymbol && resultSymbol !== requested
        ? resultSymbol
        : (payloadSymbol ?? resultSymbol ?? null);
  return {
    runId: run.id,
    symbol: mismatchSymbol,
  };
}

function readRunPayloadDate(
  run: DiaDSimRunDto | null,
  field: "t0" | "t1",
): string | null {
  const payload = run ? asRecord(run.payload) : null;
  const raw = payload?.[field];
  return typeof raw === "string" && isIsoDate(raw) ? raw : null;
}

function fmtPctMetric(value: number | null): string {
  if (value == null) return SIM_WALK_GAP;
  const sign = value > 0 ? "+" : "";
  return `${sign}${formatPct(value)}`;
}

function fmtMark(value: number | null | undefined): string {
  if (value == null) return SIM_WALK_GAP;
  return formatNumberWith(value, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function fmtFixed(value: number | null, digits = 2): string {
  if (value == null) return SIM_WALK_GAP;
  return value.toFixed(digits);
}

function fmtJsonOrGap(value: Record<string, unknown> | null): string {
  if (!value) return SIM_WALK_GAP;
  return JSON.stringify(value, null, 2);
}

function formatFill(fill: SimWalkFill): string {
  const parts = [
    fill.side ?? "?",
    fill.symbol ?? "?",
    fill.quantity != null ? String(fill.quantity) : "?",
    `@ ${fmtFixed(fill.fillPrice)}`,
  ];
  if (fill.commission != null) {
    parts.push(`comisión ${fmtFixed(fill.commission)}`);
  }
  if (fill.exitReasonCodes.length > 0) {
    parts.push(`salida ${fill.exitReasonCodes.join(", ")}`);
  }
  return parts.join(" ");
}

function formatRunError(raw: string | null | undefined): string | null {
  if (!raw || !raw.trim()) return null;
  const trimmed = raw.trim();
  if (trimmed.includes("strategy_not_resolved")) {
    return `Estrategia no resoluble en servidor (strategy_not_resolved): no hay trial PIT ni propuesta durable para este valor; no se usa ningún preset por defecto. Detalle: ${trimmed}`;
  }
  return trimmed;
}

export type ValueDiaDSimulatorProps = {
  symbol: string;
  defaultDiaD?: string | null;
  onClose?: () => void;
  compact?: boolean;
};

export function ValueDiaDSimulator({
  symbol,
  defaultDiaD,
  onClose,
  compact = false,
}: ValueDiaDSimulatorProps) {
  const { effectiveAccountId } = useActiveAccount();
  const accountId = effectiveAccountId;
  const qc = useQueryClient();
  const today = useMemo(() => isoToday(), []);
  const normalizedSymbol = symbol.trim().toUpperCase();
  const initialDiaD = isIsoDate(defaultDiaD)
    ? defaultDiaD
    : defaultDiaDDate(today);

  const usingDefaultDiaD = !isIsoDate(defaultDiaD);
  const maxDiaD = useMemo(() => previousIsoDate(today), [today]);

  const [diaD, setDiaD] = useState(initialDiaD);
  const [mode, setMode] = useState<SimWalkMode>(SIM_WALK_MODE_B);
  const [savedPolicyId, setSavedPolicyId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [createdNote, setCreatedNote] = useState<string | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [immediateRun, setImmediateRun] = useState<DiaDSimRunDto | null>(null);
  const [frozenLaunch, setFrozenLaunch] = useState<FrozenLaunch | null>(null);
  const [symbolConflict, setSymbolConflict] = useState<SymbolConflict | null>(
    null,
  );
  const detailPollStartedRef = useRef<number | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    setDiaD(initialDiaD);
  }, [initialDiaD, normalizedSymbol]);

  useEffect(() => {
    setRunId(null);
    setImmediateRun(null);
    setCreatedNote(null);
    setError(null);
    setSavedPolicyId("");
    setFrozenLaunch(null);
    setSymbolConflict(null);
    detailPollStartedRef.current = null;
  }, [normalizedSymbol, accountId]);

  const savedQ = useQuery({
    queryKey: [SAVED_POLICIES_KEY, accountId],
    queryFn: async () => {
      if (typeof api.listSavedPortfolioAutoPolicies !== "function") return [];
      return api.listSavedPortfolioAutoPolicies();
    },
    enabled: Boolean(accountId),
  });

  useEffect(() => {
    if (!savedPolicyId) return;
    if (savedQ.isError) {
      setSavedPolicyId("");
      return;
    }
    if (!savedQ.isSuccess) return;
    const policies = savedQ.data ?? [];
    if (!policies.some((row) => row.id === savedPolicyId)) {
      setSavedPolicyId("");
    }
  }, [savedPolicyId, savedQ.isError, savedQ.isSuccess, savedQ.data]);

  const detailQ = useQuery({
    queryKey: [VALUE_RUN_KEY, accountId, runId],
    queryFn: () => api.getDiaDSimRun(runId as string),
    enabled: Boolean(accountId && runId),
    refetchInterval: (query) =>
      simWalkRefetchIntervalMs(
        query.state.data?.status ?? immediateRun?.status,
        detailPollStartedRef.current,
        Date.now(),
        SIM_WALK_DETAIL_POLL_MS,
      ),
  });

  const rawRun = detailQ.data ?? immediateRun;
  const derivedConflict =
    rawRun && !runBelongsToSymbol(rawRun, normalizedSymbol)
      ? conflictForRun(rawRun, normalizedSymbol)
      : null;
  const activeConflict = symbolConflict ?? derivedConflict;
  const run =
    rawRun && !activeConflict && runBelongsToSymbol(rawRun, normalizedSymbol)
      ? rawRun
      : null;
  const status = run?.status ?? null;
  const active = isSimWalkActive(status);

  useEffect(() => {
    if (active && runId) {
      detailPollStartedRef.current ??= Date.now();
      setNowMs(Date.now());
    } else {
      detailPollStartedRef.current = null;
    }
  }, [active, runId]);

  useEffect(() => {
    if (!active) return;
    const id = window.setInterval(() => setNowMs(Date.now()), 15_000);
    return () => window.clearInterval(id);
  }, [active]);

  const pollPaused =
    active && isSimWalkPollPaused(status, detailPollStartedRef.current, nowMs);

  const result = useMemo(() => parseSimWalkResult(run?.result), [run?.result]);
  const progress = parseSimWalkProgress(run?.progress);
  const runDiaD = readRunPayloadDate(run, "t0") ?? frozenLaunch?.diaD ?? null;
  const runToday =
    readRunPayloadDate(run, "t1") ?? frozenLaunch?.today ?? today;
  const evidenceSymbol = frozenLaunch?.symbol ?? normalizedSymbol;
  const evidenceRunId = frozenLaunch?.runId ?? run?.id ?? null;

  const createM = useMutation({
    mutationFn: async () => {
      if (!accountId) {
        throw new Error("Sin cuenta activa no se puede lanzar la simulación.");
      }
      if (!isIsoDate(diaD)) {
        throw new Error("Indica una fecha DÍA-D válida.");
      }
      if (diaD >= today) {
        throw new Error(
          "El DÍA-D debe ser anterior a hoy real (la fecha fin es hoy).",
        );
      }
      const saved = savedPolicyId.trim();
      if (saved) {
        if (!savedQ.isSuccess || savedQ.isError) {
          setSavedPolicyId("");
          throw new Error(
            "No se pudo verificar la política guardada para la cuenta actual. Elige la política activa o recarga las políticas.",
          );
        }
        const policies = savedQ.data ?? [];
        if (!policies.some((row) => row.id === saved)) {
          setSavedPolicyId("");
          throw new Error(
            "La política guardada seleccionada no pertenece a la cuenta actual.",
          );
        }
      }
      const launch: FrozenLaunch = {
        runId: "",
        symbol: normalizedSymbol,
        diaD,
        today,
      };
      const created = await api.createDiaDSimRun({
        t0: diaD,
        t1: today,
        universe: [normalizedSymbol],
        valueSymbol: normalizedSymbol,
        mode,
        computeContrast: false,
        savedPolicyId: saved || null,
        initialCapital: 100000,
        maxTradingDays: 260,
        ...(mode === SIM_WALK_MODE_B ? { labPoolTopK: 5 } : {}),
      });
      return { created, launch };
    },
    onSuccess: ({ created, launch }) => {
      setError(null);
      setSymbolConflict(null);
      const conflict = conflictForRun(created, launch.symbol);
      if (conflict) {
        setRunId(null);
        setImmediateRun(null);
        setFrozenLaunch(null);
        setCreatedNote(null);
        setSymbolConflict(conflict);
        detailPollStartedRef.current = null;
        return;
      }
      if (created.created === false) {
        setCreatedNote(
          "Ya hay un run activo en esta cuenta: se muestra ese, no se ha creado otro.",
        );
      } else {
        setCreatedNote(
          "Simulación encolada. Dinero VIRTUAL: no se envían órdenes al broker.",
        );
      }
      setRunId(created.id);
      setImmediateRun(created);
      setFrozenLaunch({ ...launch, runId: created.id });
      detailPollStartedRef.current = null;
      void qc.invalidateQueries({ queryKey: [VALUE_RUN_KEY, accountId] });
    },
    onError: (err) => {
      setCreatedNote(null);
      setError(
        err instanceof Error
          ? (formatRunError(err.message) ?? "No se pudo lanzar la simulación.")
          : "No se pudo lanzar la simulación.",
      );
    },
  });

  const cancelM = useMutation({
    mutationFn: async (id: string) => api.cancelDiaDSimRun(id),
    onSuccess: (cancelled) => {
      setImmediateRun(cancelled);
      void qc.invalidateQueries({
        queryKey: [VALUE_RUN_KEY, accountId, runId],
      });
    },
  });

  const resumePolling = () => {
    detailPollStartedRef.current = Date.now();
    setNowMs(Date.now());
    void qc.invalidateQueries({ queryKey: [VALUE_RUN_KEY, accountId, runId] });
  };

  const effectiveMode: SimWalkMode =
    result.honestyLabel === SIM_WALK_HONESTY_LABEL_B
      ? SIM_WALK_MODE_B
      : result.honestyLabel === SIM_WALK_HONESTY_LABEL
        ? SIM_WALK_MODE_A
        : mode;
  const honestyCopy = honestyCopyForMode(effectiveMode);
  const runError = formatRunError(run?.error);
  const cancelError =
    cancelM.error instanceof Error
      ? cancelM.error.message
      : cancelM.isError
        ? "No se pudo cancelar el run."
        : null;
  const completed = status === "completed";

  return (
    <section
      className={
        compact
          ? "space-y-3 rounded-md border border-border bg-card p-3"
          : "space-y-3 rounded-lg border border-border bg-card px-4 py-3"
      }
      data-testid="value-dia-d-simulator"
      data-symbol={normalizedSymbol}
      aria-label={`DÍA-D simulado de ${normalizedSymbol}`}
    >
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm font-semibold">
            DÍA-D por valor · {normalizedSymbol} → hoy
          </p>
          <p className="text-xs text-muted-foreground">
            Motor AUTO (Sim Walk) con política congelada, libro virtual y datos
            PIT. El servidor resuelve la estrategia; si no puede, falla cerrado.
          </p>
        </div>
        {onClose ? (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={onClose}
            data-testid="value-dia-d-sim-close"
          >
            Cerrar
          </Button>
        ) : null}
      </header>

      <div
        role="note"
        data-testid="value-dia-d-sim-honesty"
        data-mode={effectiveMode}
        className="rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs"
      >
        <p
          className="font-semibold"
          data-testid="value-dia-d-sim-honesty-title"
        >
          {honestyCopy.title}
        </p>
        <p className="mt-0.5 text-muted-foreground">{honestyCopy.body}</p>
        <p
          className="mt-0.5 font-medium"
          data-testid="value-dia-d-sim-virtual-money"
        >
          {SIM_WALK_VIRTUAL_MONEY}
        </p>
        <p
          className="mt-0.5 text-muted-foreground"
          data-testid="value-dia-d-sim-honesty-scope"
        >
          {VALUE_DIA_D_SIM_HONESTY_BANNER}
        </p>
      </div>

      <form
        className="space-y-2 rounded-md border border-border/70 p-3"
        data-testid="value-dia-d-sim-form"
        onSubmit={(event) => {
          event.preventDefault();
          setError(null);
          setSymbolConflict(null);
          setCreatedNote(null);
          createM.mutate();
        }}
      >
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-medium" data-testid="value-dia-d-sim-today">
            Hoy real {today}
          </span>
          <span className="text-muted-foreground">
            · fecha fin fija = hoy real
          </span>
        </div>
        <div className="grid gap-2 sm:grid-cols-2">
          <label className="text-xs">
            DÍA-D (fecha de inicio)
            <input
              type="date"
              className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1 text-sm"
              value={diaD}
              max={maxDiaD}
              onChange={(event) => setDiaD(event.target.value)}
              data-testid="value-dia-d-sim-date"
              required
            />
          </label>
          <label className="text-xs">
            Política
            <select
              className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1 text-sm"
              value={savedPolicyId}
              onChange={(event) => setSavedPolicyId(event.target.value)}
              data-testid="value-dia-d-sim-policy"
            >
              <option value="">{DEFAULT_POLICY_LABEL}</option>
              {(savedQ.data ?? []).map((row) => (
                <option key={row.id} value={row.id}>
                  {row.name || row.id}
                </option>
              ))}
            </select>
          </label>
        </div>
        {usingDefaultDiaD ? (
          <p
            className="text-[11px] text-muted-foreground"
            data-testid="value-dia-d-sim-default-date-note"
          >
            Sin fecha de referencia del ciclo o de la posición: se usa una fecha
            de inicio predeterminada ({FALLBACK_DIA_D_DAYS} días antes de hoy:{" "}
            {initialDiaD}).
          </p>
        ) : null}
        {savedQ.isLoading ? (
          <p
            className="text-[11px] text-muted-foreground"
            data-testid="value-dia-d-sim-policies-loading"
          >
            Cargando políticas guardadas…
          </p>
        ) : null}
        {savedQ.isError ? (
          <p
            role="alert"
            className="text-[11px] text-destructive"
            data-testid="value-dia-d-sim-policies-error"
          >
            No se pudieron cargar las políticas guardadas de esta cuenta. Esto
            no significa que no existan: se puede lanzar con la política activa.
          </p>
        ) : null}
        {savedQ.isSuccess && (savedQ.data ?? []).length === 0 ? (
          <p
            className="text-[11px] text-muted-foreground"
            data-testid="value-dia-d-sim-policies-empty"
          >
            No hay políticas guardadas para esta cuenta.
          </p>
        ) : null}
        <fieldset className="space-y-1" data-testid="value-dia-d-sim-mode">
          <legend className="text-xs font-medium">Modo del motor</legend>
          <div className="flex flex-wrap gap-4 text-xs">
            <label className="flex items-center gap-1.5">
              <input
                type="radio"
                name={`value-dia-d-mode-${normalizedSymbol}`}
                value={SIM_WALK_MODE_B}
                checked={mode === SIM_WALK_MODE_B}
                onChange={() => setMode(SIM_WALK_MODE_B)}
                data-testid="value-dia-d-sim-mode-b"
              />
              B (walk-forward, por defecto)
            </label>
            <label className="flex items-center gap-1.5">
              <input
                type="radio"
                name={`value-dia-d-mode-${normalizedSymbol}`}
                value={SIM_WALK_MODE_A}
                checked={mode === SIM_WALK_MODE_A}
                onChange={() => setMode(SIM_WALK_MODE_A)}
                data-testid="value-dia-d-sim-mode-a"
              />
              A (hindsight — solo retrospectiva avanzada)
            </label>
          </div>
        </fieldset>
        <p className="text-[11px] text-muted-foreground">
          El POST solo envía símbolo, fechas, política (activa o guardada) y
          modo: nunca preset, ejecutables ni barras.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="submit"
            size="sm"
            disabled={!accountId || createM.isPending}
            data-testid="value-dia-d-sim-launch"
          >
            {createM.isPending ? "Encolando…" : "Simular DÍA-D → hoy"}
          </Button>
          {!accountId ? (
            <span
              className="text-xs text-muted-foreground"
              data-testid="value-dia-d-sim-no-account"
            >
              Sin cuenta activa no se puede lanzar la simulación.
            </span>
          ) : null}
        </div>
        {error ? (
          <p
            role="alert"
            className="text-xs text-destructive"
            data-testid="value-dia-d-sim-error"
          >
            {error}
          </p>
        ) : null}
        {createdNote ? (
          <p
            className="text-xs text-muted-foreground"
            data-testid="value-dia-d-sim-launch-note"
          >
            {createdNote}
          </p>
        ) : null}
      </form>

      {activeConflict ? (
        <div
          role="alert"
          className="space-y-1 rounded-md border border-destructive/50 bg-destructive/10 px-3 py-2 text-xs"
          data-testid="value-dia-d-sim-symbol-conflict"
        >
          <p className="font-semibold">
            Conflicto de símbolo: el run activo no pertenece a{" "}
            {normalizedSymbol}.
          </p>
          <p className="text-muted-foreground">
            Run existente {activeConflict.runId} (
            {activeConflict.symbol ?? "símbolo no declarado"}). No se muestra ni
            se exporta como simulación de {normalizedSymbol}; mantiene la
            identidad del run existente. Vuelve a intentar cuando termine.
          </p>
        </div>
      ) : null}

      {detailQ.isError ? (
        <p
          role="alert"
          className="text-xs text-destructive"
          data-testid="value-dia-d-sim-read-error"
        >
          No se pudo leer el estado actualizado del run
          {run
            ? ": se muestra el último estado conocido, no una lectura confirmada"
            : ""}
          . Esto no equivale a que no existan resultados.
        </p>
      ) : null}

      {run && !activeConflict ? (
        <div className="space-y-2" data-testid="value-dia-d-sim-run">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span data-testid="value-dia-d-sim-status">
              Estado: {statusLabel(run.status)}
            </span>
            <span
              className="text-muted-foreground"
              data-testid="value-dia-d-sim-progress"
            >
              Progreso: {formatSimWalkProgress(progress)}
            </span>
            {active ? (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => {
                  cancelM.reset();
                  if (runId) cancelM.mutate(runId);
                }}
                disabled={cancelM.isPending}
                data-testid="value-dia-d-sim-cancel"
              >
                {cancelM.isPending ? "Cancelando…" : "Cancelar"}
              </Button>
            ) : null}
          </div>
          {run.status === "queued" ? (
            <p
              className="text-xs text-muted-foreground"
              data-testid="value-dia-d-sim-worker-off"
            >
              En cola. El worker de simulación está apagado por defecto
              (DIA_D_SIM_RUN_WORKER_ENABLED=false): un run en cola no avanza
              hasta que un operador lo encienda en local.
            </p>
          ) : null}
          {pollPaused ? (
            <div
              className="flex flex-wrap items-center gap-2 text-xs"
              data-testid="value-dia-d-sim-poll-paused"
            >
              <span className="text-muted-foreground">
                {status === "queued"
                  ? SIM_WALK_POLL_PAUSED_QUEUED
                  : "Se ha dejado de refrescar el run en curso. Pulsa Reanudar para volver a consultar."}
              </span>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={resumePolling}
                data-testid="value-dia-d-sim-poll-resume"
              >
                Reanudar
              </Button>
            </div>
          ) : null}
          {cancelError ? (
            <p
              role="alert"
              className="text-xs text-destructive"
              data-testid="value-dia-d-sim-cancel-error"
            >
              {cancelError}
            </p>
          ) : null}
          {runError ? (
            <p
              role="alert"
              className="text-xs text-destructive"
              data-testid="value-dia-d-sim-run-error"
            >
              {runError}
            </p>
          ) : null}
          {active && !pollPaused ? (
            <p className="text-xs text-muted-foreground">
              Simulación en curso o pendiente de worker; el resultado aparecerá
              cuando el run termine.
            </p>
          ) : null}
          {completed ? (
            <ValueDiaDMovie
              curve={result.dailyCurve}
              today={runToday}
              result={result}
              symbol={evidenceSymbol}
              diaD={runDiaD}
              runId={evidenceRunId}
            />
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

function ValueDiaDMovie({
  curve,
  today,
  result,
  symbol,
  diaD,
  runId,
}: {
  curve: SimWalkDailyRow[];
  today: string;
  result: SimWalkResultView;
  symbol: string;
  diaD: string | null;
  runId: string | null;
}) {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const indexRef = useRef(0);

  useEffect(() => {
    setIndex(0);
    indexRef.current = 0;
    setPlaying(false);
  }, [curve]);

  useEffect(() => {
    indexRef.current = index;
  }, [index]);

  useEffect(() => {
    if (!playing || curve.length <= 1) return;
    const delay = Math.max(100, Math.round(750 / speed));
    const id = window.setInterval(() => {
      const next = Math.min(curve.length - 1, indexRef.current + 1);
      indexRef.current = next;
      setIndex(next);
    }, delay);
    return () => window.clearInterval(id);
  }, [playing, curve.length, speed]);

  useEffect(() => {
    if (playing && curve.length > 0 && index >= curve.length - 1) {
      setPlaying(false);
    }
  }, [playing, curve.length, index]);

  if (curve.length === 0) {
    return (
      <div
        className="rounded-md border border-border px-3 py-2 text-xs"
        data-testid="value-dia-d-sim-player"
      >
        <p className="font-medium">Reproductor día a día</p>
        <p
          className="text-muted-foreground"
          data-testid="value-dia-d-sim-empty"
        >
          {SIM_WALK_GAP}: el run no ha devuelto curva diaria.
        </p>
      </div>
    );
  }

  const clamped = Math.min(index, curve.length - 1);
  const row = curve[clamped] as SimWalkDailyRow;
  const prevRow = clamped > 0 ? curve[clamped - 1] : null;
  const changePct =
    prevRow &&
    prevRow.equity != null &&
    prevRow.equity !== 0 &&
    row.equity != null
      ? ((row.equity - prevRow.equity) / prevRow.equity) * 100
      : null;
  const positionEntries = Object.entries(row.positions);
  const atEnd = clamped === curve.length - 1;
  const startDay = diaD ?? SIM_WALK_GAP;
  const totalFills = curve.reduce(
    (count, dayRow) => count + dayRow.fills.length,
    0,
  );

  return (
    <div
      className="space-y-3 rounded-md border border-border px-3 py-2"
      data-testid="value-dia-d-sim-player"
    >
      <div
        className="space-y-0.5 rounded-md bg-muted/40 px-2 py-1.5"
        data-testid="value-dia-d-sim-date-header"
      >
        <p className="text-[11px] text-muted-foreground">
          Hoy real {today} · Fecha simulada {row.day}
        </p>
        <p
          className="font-mono text-sm font-semibold"
          data-testid="value-dia-d-sim-sequence"
        >
          DÍA-D {startDay} → {row.day} → HOY {today}
        </p>
        <p
          className="text-xs text-muted-foreground"
          data-testid="value-dia-d-sim-day-counter"
        >
          día {clamped + 1}/{curve.length}
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => {
            setPlaying(false);
            setIndex((i) => Math.max(0, Math.min(i, curve.length - 1) - 1));
          }}
          disabled={clamped === 0}
          data-testid="value-dia-d-sim-prev"
        >
          Anterior
        </Button>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => {
            if (playing) {
              setPlaying(false);
              return;
            }
            if (curve.length <= 1) return;
            if (clamped >= curve.length - 1) {
              setIndex(0);
              indexRef.current = 0;
            }
            setPlaying(true);
          }}
          data-testid="value-dia-d-sim-play"
        >
          {playing ? "Pausa" : "Play"}
        </Button>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => {
            setPlaying(false);
            setIndex((i) => Math.min(curve.length - 1, i + 1));
          }}
          disabled={clamped === curve.length - 1}
          data-testid="value-dia-d-sim-next"
        >
          Siguiente
        </Button>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => {
            setPlaying(false);
            setIndex(0);
            indexRef.current = 0;
          }}
          data-testid="value-dia-d-sim-reset"
        >
          Reiniciar
        </Button>
        <input
          type="range"
          min={0}
          max={curve.length - 1}
          value={clamped}
          onChange={(event) => {
            setPlaying(false);
            setIndex(Number(event.target.value));
          }}
          data-testid="value-dia-d-sim-slider"
          className="min-w-[8rem] flex-1"
          aria-label="Día simulado"
        />
        <label className="flex items-center gap-1 text-xs">
          Velocidad
          <select
            value={speed}
            onChange={(event) => setSpeed(Number(event.target.value) || 1)}
            data-testid="value-dia-d-sim-speed"
            className="rounded-md border border-border bg-background px-1 py-0.5"
          >
            <option value={0.5}>0.5×</option>
            <option value={1}>1×</option>
            <option value={2}>2×</option>
            <option value={4}>4×</option>
          </select>
        </label>
      </div>

      <EquityCurve curve={curve} cursor={clamped} />

      <div
        className="grid gap-1 text-xs sm:grid-cols-2"
        data-testid="value-dia-d-sim-day-card"
        data-day={row.day}
      >
        <div>
          <span className="text-muted-foreground">Variación: </span>
          <span className="font-mono" data-testid="value-dia-d-sim-change">
            {fmtPctMetric(changePct)}
          </span>
        </div>
        <div>
          <span className="text-muted-foreground">Régimen: </span>
          <span>{row.regime ?? SIM_WALK_GAP}</span>
        </div>
        <div>
          <span className="text-muted-foreground">Caja: </span>
          <span className="font-mono" data-testid="value-dia-d-sim-cash">
            {formatOptionalNumber(row.cash)}
          </span>
        </div>
        <div>
          <span className="text-muted-foreground">Equity (MTM): </span>
          <span className="font-mono" data-testid="value-dia-d-sim-equity">
            {formatOptionalNumber(row.equity)}
          </span>
        </div>
        <div className="sm:col-span-2">
          <span className="text-muted-foreground">Posiciones marcadas: </span>
          <span className="font-mono" data-testid="value-dia-d-sim-positions">
            {positionEntries.length === 0
              ? SIM_WALK_GAP
              : positionEntries
                  .map(([sym, qty]) => {
                    const mark = row.marks[sym];
                    return `${sym}: ${qty} @ ${fmtMark(mark)}`;
                  })
                  .join(" · ")}
          </span>
        </div>
        <div>
          <span className="text-muted-foreground">Compras aprobadas: </span>
          <span data-testid="value-dia-d-sim-approved-buys">
            {row.approvedBuys.join(", ") || SIM_WALK_GAP}
          </span>
        </div>
        <div>
          <span className="text-muted-foreground">Ventas aprobadas: </span>
          <span data-testid="value-dia-d-sim-approved-sells">
            {row.approvedSells.join(", ") || SIM_WALK_GAP}
          </span>
        </div>
        <div className="sm:col-span-2">
          <span className="text-muted-foreground">Motivos de salida: </span>
          <span
            className="font-mono"
            data-testid="value-dia-d-sim-exit-reasons"
          >
            {row.exitReasonCodes.join(", ") || SIM_WALK_GAP}
          </span>
        </div>
        <div className="sm:col-span-2">
          <span className="text-muted-foreground">Fills: </span>
          <span className="font-mono" data-testid="value-dia-d-sim-fills">
            {row.fills.length === 0
              ? SIM_WALK_GAP
              : row.fills.map(formatFill).join(" · ")}
          </span>
        </div>
        <div className="sm:col-span-2">
          <span className="text-muted-foreground">Fills en cola: </span>
          <span
            className="font-mono"
            data-testid="value-dia-d-sim-queued-fills"
          >
            {row.queuedFills.length === 0
              ? SIM_WALK_GAP
              : row.queuedFills
                  .map(
                    (fill) =>
                      `${fill.side ?? "?"} ${fill.symbol ?? "?"} ${
                        fill.quantity ?? "?"
                      } → ${fill.fillDay ?? SIM_WALK_GAP}${
                        fill.status ? ` (${fill.status})` : ""
                      }`,
                  )
                  .join(" · ")}
          </span>
        </div>
        <div className="sm:col-span-2">
          <span className="text-muted-foreground">Vetos: </span>
          <span className="font-mono" data-testid="value-dia-d-sim-vetos">
            {row.vetoReasonCodes.join(", ") || SIM_WALK_GAP}
          </span>
        </div>
        <div>
          <span className="text-muted-foreground">
            Cupo gastado día/semana:{" "}
          </span>
          <span className="font-mono" data-testid="value-dia-d-sim-caps">
            {row.daySpent == null && row.weekSpent == null
              ? SIM_WALK_GAP
              : `${fmtFixed(row.daySpent)} / ${fmtFixed(row.weekSpent)}`}
          </span>
        </div>
        <div>
          <span className="text-muted-foreground">Decisiones: </span>
          <span>{row.decisions ?? SIM_WALK_GAP}</span>
        </div>
      </div>

      {atEnd ? (
        <ValueDiaDSummary
          result={result}
          finalRow={row}
          curve={curve}
          totalFills={totalFills}
          today={today}
          symbol={symbol}
          diaD={startDay}
          runId={runId}
        />
      ) : null}
    </div>
  );
}

type CurvePoint = { x: string; y: string };

function buildCurveSegments(
  curve: SimWalkDailyRow[],
  pick: (row: SimWalkDailyRow) => number | null,
  x: (index: number) => number,
  y: (value: number) => number,
): CurvePoint[][] {
  const segments: CurvePoint[][] = [];
  let current: CurvePoint[] = [];
  curve.forEach((row, index) => {
    const value = pick(row);
    if (value == null) {
      if (current.length > 0) {
        segments.push(current);
        current = [];
      }
      return;
    }
    current.push({
      x: x(index).toFixed(1),
      y: y(value).toFixed(1),
    });
  });
  if (current.length > 0) segments.push(current);
  return segments;
}

function EquityCurve({
  curve,
  cursor,
}: {
  curve: SimWalkDailyRow[];
  cursor: number;
}) {
  const width = 320;
  const height = 80;
  const values: number[] = [];
  for (const row of curve) {
    if (row.equity != null) values.push(row.equity);
    if (row.cash != null) values.push(row.cash);
  }
  if (curve.length < 2 || values.length === 0) {
    return (
      <p
        className="text-xs text-muted-foreground"
        data-testid="value-dia-d-sim-curve-gap"
      >
        Curva de equity/caja: {SIM_WALK_GAP}
      </p>
    );
  }
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const x = (i: number) =>
    curve.length <= 1 ? width / 2 : (i / (curve.length - 1)) * width;
  const y = (v: number) => height - ((v - min) / span) * height;
  const equitySegments = buildCurveSegments(curve, (row) => row.equity, x, y);
  const cashSegments = buildCurveSegments(curve, (row) => row.cash, x, y);
  const cursorIndex = Math.min(cursor, curve.length - 1);
  const cursorRow = curve[cursorIndex];
  const cursorEquity = cursorRow?.equity ?? null;
  const gapWidth = Math.max(4, width / Math.max(1, curve.length - 1));

  const renderSegments = (
    segments: CurvePoint[][],
    testId: string,
    strokeProps: {
      strokeOpacity?: number;
      strokeWidth: number;
      strokeDasharray?: string;
    },
  ) =>
    segments.map((segment, segmentIndex) => {
      if (segment.length >= 2) {
        return (
          <polyline
            key={`${testId}-${segmentIndex}`}
            points={segment.map((point) => `${point.x},${point.y}`).join(" ")}
            fill="none"
            stroke="currentColor"
            {...strokeProps}
            data-testid={testId}
          />
        );
      }
      const point = segment[0] as CurvePoint;
      return (
        <circle
          key={`${testId}-${segmentIndex}`}
          cx={point.x}
          cy={point.y}
          r="2"
          fill="currentColor"
          fillOpacity={strokeProps.strokeOpacity ?? 1}
          data-testid={testId}
        />
      );
    });

  return (
    <div className="space-y-1">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="h-20 w-full rounded bg-muted/20"
        role="img"
        aria-label="Curva de equity y caja sincronizada con el día simulado"
        data-testid="value-dia-d-sim-equity-curve"
      >
        {curve.map((row, index) =>
          row.equity == null && row.cash == null ? (
            <rect
              key={`gap-${row.day}-${index}`}
              x={Math.max(0, x(index) - gapWidth / 2)}
              y={0}
              width={gapWidth}
              height={height}
              fill="currentColor"
              fillOpacity="0.08"
              data-testid="value-dia-d-sim-curve-gap-marker"
              data-day={row.day}
            />
          ) : null,
        )}
        {renderSegments(cashSegments, "value-dia-d-sim-cash-line", {
          strokeOpacity: 0.35,
          strokeWidth: 1,
          strokeDasharray: "3 3",
        })}
        {renderSegments(equitySegments, "value-dia-d-sim-equity-line", {
          strokeWidth: 1.5,
        })}
        {cursorEquity != null ? (
          <circle
            cx={x(cursorIndex)}
            cy={y(cursorEquity)}
            r="3"
            fill="currentColor"
            data-testid="value-dia-d-sim-curve-cursor"
            data-day={cursorRow?.day ?? ""}
          />
        ) : null}
      </svg>
      <div
        className="flex flex-wrap items-center gap-3 text-[10px] text-muted-foreground"
        data-testid="value-dia-d-sim-curve-legend"
      >
        <span className="inline-flex items-center gap-1">
          <span
            className="inline-block h-[2px] w-4 bg-current"
            aria-hidden="true"
          />
          Equity
        </span>
        <span className="inline-flex items-center gap-1">
          <span
            className="inline-block w-4 border-t border-dashed border-current"
            aria-hidden="true"
          />
          Caja
        </span>
        <span className="inline-flex items-center gap-1">
          <span
            className="inline-block h-3 w-2 bg-muted-foreground/30"
            aria-hidden="true"
          />
          Hueco (día sin medición)
        </span>
      </div>
    </div>
  );
}

function ValueDiaDSummary({
  result,
  finalRow,
  curve,
  totalFills,
  today,
  symbol,
  diaD,
  runId,
}: {
  result: SimWalkResultView;
  finalRow: SimWalkDailyRow;
  curve: SimWalkDailyRow[];
  totalFills: number;
  today: string;
  symbol: string;
  diaD: string | null;
  runId: string | null;
}) {
  const metrics = result.metrics;
  const closedTrips = Array.isArray(metrics?.closedRoundTrips)
    ? metrics.closedRoundTrips.length
    : null;
  const netReturn = metricNumber(metrics, "netReturn");
  const maxDrawdown = metricNumber(metrics, "maxDrawdown");
  const sharpe = metricNumber(metrics, "sharpe");
  const buyHold = metricNumber(metrics, "buyHold");
  const excess = metricNumber(metrics, "excessVsBuyHold");
  const finalPositions = Object.entries(finalRow.positions);

  const exportEvidence = () => {
    try {
      if (
        typeof Blob === "undefined" ||
        typeof URL === "undefined" ||
        typeof URL.createObjectURL !== "function"
      ) {
        return;
      }
      const payload = {
        kind: "value_dia_d_sim_evidence",
        readOnly: true,
        virtualMoney: true,
        runId: runId ?? null,
        symbol,
        diaD: diaD ?? null,
        today,
        run: {
          dailyCurve: curve,
          metrics: result.metrics,
          strategyIdentity: result.strategyIdentity,
          policyIdentity: result.policyIdentity,
          declaredGaps: result.declaredGaps,
          honestyLabel: result.honestyLabel,
          notes: result.notes,
        },
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `dia-d-${symbol}-${diaD ?? "sin-fecha"}-a-${today}.json`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch {
      // La exportación es una comodidad: si el navegador no la permite, la
      // evidencia sigue visible y legible en pantalla.
    }
  };

  return (
    <section
      className="space-y-2 rounded-md border border-border bg-muted/20 p-2 text-xs"
      data-testid="value-dia-d-sim-summary"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold">
          Resumen final · DÍA-D {diaD ?? SIM_WALK_GAP} → {finalRow.day} → HOY{" "}
          {today}
        </p>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={exportEvidence}
          data-testid="value-dia-d-sim-export"
        >
          Exportar evidencia
        </Button>
      </div>
      <dl className="grid gap-1 sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground">Retorno neto</dt>
          <dd
            className="font-mono"
            data-testid="value-dia-d-sim-summary-return"
          >
            {fmtPctMetric(netReturn)}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Drawdown máximo</dt>
          <dd
            className="font-mono"
            data-testid="value-dia-d-sim-summary-drawdown"
          >
            {fmtPctMetric(maxDrawdown)}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Sharpe</dt>
          <dd
            className="font-mono"
            data-testid="value-dia-d-sim-summary-sharpe"
          >
            {sharpe == null ? SIM_WALK_GAP : sharpe.toFixed(4)}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Benchmark / B&amp;H</dt>
          <dd className="font-mono" data-testid="value-dia-d-sim-summary-bh">
            {fmtPctMetric(buyHold)}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Exceso vs B&amp;H</dt>
          <dd
            className="font-mono"
            data-testid="value-dia-d-sim-summary-excess"
          >
            {fmtPctMetric(excess)}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Fills (ejecuciones)</dt>
          <dd className="font-mono" data-testid="value-dia-d-sim-summary-fills">
            <span data-testid="value-dia-d-sim-summary-trades">
              {totalFills}
            </span>
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">
            Operaciones cerradas (rondas)
          </dt>
          <dd
            className="font-mono"
            data-testid="value-dia-d-sim-summary-closed-trips"
          >
            {closedTrips != null ? closedTrips : SIM_WALK_GAP}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Caja final</dt>
          <dd className="font-mono" data-testid="value-dia-d-sim-summary-cash">
            {formatOptionalNumber(finalRow.cash)}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Posiciones finales</dt>
          <dd
            className="font-mono"
            data-testid="value-dia-d-sim-summary-positions"
          >
            {finalPositions.length === 0
              ? SIM_WALK_GAP
              : finalPositions
                  .map(([sym, qty]) => {
                    const mark = finalRow.marks[sym];
                    return `${sym}: ${qty} @ ${fmtMark(mark)}`;
                  })
                  .join(" · ")}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Etiqueta de honestidad</dt>
          <dd data-testid="value-dia-d-sim-summary-honesty">
            {honestyLabelOrDefault(result.honestyLabel)}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Bases de coste</dt>
          <dd className="font-mono" data-testid="value-dia-d-sim-cost-bases">
            returnBasis {formatMetricValue(metrics?.returnBasis)} · curveBasis{" "}
            {formatMetricValue(metrics?.curveBasis)}
          </dd>
        </div>
      </dl>

      <div
        className="space-y-1 rounded border border-border/60 bg-background/50 p-2"
        data-testid="value-dia-d-sim-evidence"
      >
        <p className="font-semibold">
          Evidencia de solo lectura (no muta política ni emite CONFIRMED)
        </p>
        <p
          className="font-mono text-[10px] whitespace-pre-wrap"
          data-testid="value-dia-d-sim-strategy-identity"
        >
          Estrategia simulada: {fmtJsonOrGap(result.strategyIdentity)}
        </p>
        <p
          className="font-mono text-[10px] whitespace-pre-wrap"
          data-testid="value-dia-d-sim-policy-identity"
        >
          Política congelada: {fmtJsonOrGap(result.policyIdentity)}
        </p>
        <p className="text-[10px]" data-testid="value-dia-d-sim-declared-gaps">
          Huecos declarados:{" "}
          {result.declaredGaps.length === 0
            ? "ninguno declarado"
            : result.declaredGaps.join(", ")}
        </p>
        {result.notes.length > 0 ? (
          <ul className="list-disc pl-4 text-[10px] text-muted-foreground">
            {result.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        ) : null}
      </div>
    </section>
  );
}

/**
 * AUTO · Sistema — Simulador DÍA-D (Sim Walk S4).
 * Consume /api/dia-d-sim/runs. No usa simulate_saved_policy (smoke 1-tick).
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useActiveAccount } from "@/features/accounts/use-active-account";
import { SimWalkCompare } from "@/features/auto-sim-walk/sim-walk-compare";
import { SimWalkHonestyBanner } from "@/features/auto-sim-walk/sim-walk-honesty-banner";
import {
  SIM_WALK_MODE_A,
  SIM_WALK_MODE_B,
  SIM_WALK_MODE_B_SCORE_NOTE,
  SIM_WALK_QUEUED_WAITING,
  SIM_WALK_WORKER_OFF,
  type SimWalkMode,
} from "@/features/auto-sim-walk/sim-walk-honesty";
import {
  defaultSimWalkWindow,
  formatMetricValue,
  formatOptionalNumber,
  formatSimWalkProgress,
  formatWindowFallbackWarning,
  honestyLabelOrDefault,
  isSimWalkActive,
  isSimWalkPollPaused,
  parseSimWalkProgress,
  parseSimWalkResult,
  parseUniverse,
  SIM_WALK_DETAIL_POLL_MS,
  SIM_WALK_GAP,
  SIM_WALK_LIST_POLL_MS,
  SIM_WALK_POLL_PAUSED_QUEUED,
  simWalkRefetchIntervalMs,
  statusLabel,
  type DiaDSimRunDto,
  type SimWalkDailyRow,
} from "@/features/auto-sim-walk/sim-walk-model";
import { SimWalkPromote } from "@/features/auto-sim-walk/sim-walk-promote";
import { api, ApiError } from "@/lib/api";

const QUERY_KEY = "dia-d-sim-runs";
const SAVED_POLICIES_KEY = "saved-portfolio-auto-policies";

export function SimWalkPanel() {
  const { account } = useActiveAccount();
  const accountId = account?.id;
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedId = searchParams.get("run");
  const listPollStartedAtRef = useRef<number | null>(null);
  const detailPollStartedAtRef = useRef<number | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [mode, setMode] = useState<SimWalkMode>(SIM_WALK_MODE_A);

  const listQ = useQuery({
    queryKey: [QUERY_KEY, accountId],
    queryFn: () => api.listDiaDSimRuns({ limit: 20 }),
    enabled: Boolean(accountId),
    refetchInterval: (query) => {
      const runs = query.state.data?.runs ?? [];
      const listStatus = runs.some((run) => run.status === "running")
        ? "running"
        : runs.some((run) => run.status === "queued")
          ? "queued"
          : null;
      return simWalkRefetchIntervalMs(
        listStatus,
        listPollStartedAtRef.current,
        Date.now(),
        SIM_WALK_LIST_POLL_MS,
      );
    },
  });

  const listPollStatus = useMemo(() => {
    const runs = listQ.data?.runs ?? [];
    if (runs.some((run) => run.status === "running")) return "running";
    if (runs.some((run) => run.status === "queued")) return "queued";
    return null;
  }, [listQ.data?.runs]);
  const listHasActive = listPollStatus != null;

  useEffect(() => {
    if (listHasActive) {
      listPollStartedAtRef.current ??= Date.now();
    } else {
      listPollStartedAtRef.current = null;
    }
  }, [listHasActive]);

  const selected = useMemo(() => {
    const runs = listQ.data?.runs ?? [];
    if (selectedId) {
      return runs.find((run) => run.id === selectedId) ?? null;
    }
    return runs[0] ?? null;
  }, [listQ.data?.runs, selectedId]);

  const detailQ = useQuery({
    queryKey: [QUERY_KEY, "detail", selected?.id],
    queryFn: () => api.getDiaDSimRun(selected!.id),
    enabled: Boolean(selected?.id),
    refetchInterval: (query) =>
      simWalkRefetchIntervalMs(
        query.state.data?.status,
        detailPollStartedAtRef.current,
        Date.now(),
        SIM_WALK_DETAIL_POLL_MS,
      ),
  });

  const run = detailQ.data ?? selected;
  const result = parseSimWalkResult(run?.result);
  const progress = parseSimWalkProgress(run?.progress);
  const workerQ = useQuery({
    queryKey: ["dia-d-sim-worker-status"],
    queryFn: async () => {
      if (typeof api.getDiaDSimWorkerStatus !== "function") return null;
      return (await api.getDiaDSimWorkerStatus()) ?? null;
    },
    staleTime: 5_000,
    refetchInterval: 5_000,
  });
  const workerCanProcess = workerQ.data?.canProcess === true;
  const detailStatus = run?.status;
  const detailActive = isSimWalkActive(detailStatus);

  useEffect(() => {
    if (detailActive && selected?.id) {
      detailPollStartedAtRef.current = Date.now();
      setNowMs(Date.now());
    } else {
      detailPollStartedAtRef.current = null;
    }
  }, [detailActive, selected?.id]);

  useEffect(() => {
    if (!listHasActive && !detailActive) return;
    const id = window.setInterval(() => setNowMs(Date.now()), 15_000);
    return () => window.clearInterval(id);
  }, [listHasActive, detailActive]);

  const pollPaused =
    isSimWalkPollPaused(detailStatus, detailPollStartedAtRef.current, nowMs) ||
    (listPollStatus === "queued" &&
      isSimWalkPollPaused(
        listPollStatus,
        listPollStartedAtRef.current,
        nowMs,
      ) &&
      detailStatus === "queued");

  const resumePolling = () => {
    const now = Date.now();
    if (listHasActive) {
      listPollStartedAtRef.current = now;
    }
    if (detailActive) {
      detailPollStartedAtRef.current = now;
    }
    setNowMs(now);
    void qc.invalidateQueries({ queryKey: [QUERY_KEY] });
  };

  const cancelM = useMutation({
    mutationFn: async (runId: string) => api.cancelDiaDSimRun(runId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [QUERY_KEY] });
    },
  });

  const selectRun = (id: string) => {
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.set("tab", "sim-walk");
        next.set("run", id);
        return next;
      },
      { replace: true },
    );
  };

  return (
    <section
      className="space-y-4"
      data-testid="sim-walk-panel"
      aria-labelledby="sim-walk-heading"
    >
      <h2 id="sim-walk-heading" className="text-lg font-semibold">
        Simulador DÍA-D
      </h2>
      <SimWalkHonestyBanner
        barsSource={result.barsSource}
        labPoolSource={result.labPoolSource}
        labPoolMaxPerSymbol={result.labPoolMaxPerSymbol}
        mode={mode}
        honestyLabel={result.honestyLabel}
      />

      {!accountId ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid="sim-walk-no-account"
        >
          Sin cuenta activa no se puede lanzar ni listar runs.
        </p>
      ) : (
        <>
          <SimWalkLaunchForm
            accountId={accountId}
            mode={mode}
            onModeChange={setMode}
            onCreated={(created) => {
              void qc.invalidateQueries({ queryKey: [QUERY_KEY, accountId] });
              selectRun(created.id);
            }}
          />
          <SimWalkRunList
            runs={listQ.data?.runs ?? []}
            isLoading={listQ.isLoading}
            isError={listQ.isError}
            selectedId={run?.id ?? null}
            onSelect={selectRun}
          />
          <SimWalkCompare runs={listQ.data?.runs ?? []} />
          {run ? (
            <>
              <SimWalkRunView
                run={run}
                result={result}
                progress={progress}
                workerCanProcess={workerCanProcess}
                pollPaused={pollPaused}
                cancelPending={cancelM.isPending}
                cancelError={
                  cancelM.error instanceof ApiError ||
                  cancelM.error instanceof Error
                    ? cancelM.error.message
                    : cancelM.isError
                      ? "No se pudo cancelar."
                      : null
                }
                onCancel={() => {
                  cancelM.reset();
                  cancelM.mutate(run.id);
                }}
                onResumePoll={resumePolling}
              />
              {run.status === "completed" ? <SimWalkPromote run={run} /> : null}
            </>
          ) : null}
        </>
      )}
    </section>
  );
}

function SimWalkLaunchForm({
  accountId,
  mode,
  onModeChange,
  onCreated,
}: {
  accountId: string;
  mode: SimWalkMode;
  onModeChange: (mode: SimWalkMode) => void;
  onCreated: (run: DiaDSimRunDto) => void;
}) {
  const window = defaultSimWalkWindow();
  const [t0, setT0] = useState(window.t0);
  const [t1, setT1] = useState(window.t1);
  const [universe, setUniverse] = useState("");
  const [savedPolicyId, setSavedPolicyId] = useState("");
  const [initialCapital, setInitialCapital] = useState("100000");
  const [slippageBps, setSlippageBps] = useState("5");
  const [seed, setSeed] = useState("0");
  const [maxTradingDays, setMaxTradingDays] = useState("");
  const [allowSectorFallback, setAllowSectorFallback] = useState(true);
  const [labPoolTopK, setLabPoolTopK] = useState("5");
  const [computeContrast, setComputeContrast] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdNote, setCreatedNote] = useState<string | null>(null);

  const savedQ = useQuery({
    queryKey: [SAVED_POLICIES_KEY, accountId],
    queryFn: () => api.listSavedPortfolioAutoPolicies(),
    enabled: Boolean(accountId),
  });
  const workerQ = useQuery({
    queryKey: ["dia-d-sim-worker-status"],
    queryFn: async () => {
      if (typeof api.getDiaDSimWorkerStatus !== "function") return null;
      return (await api.getDiaDSimWorkerStatus()) ?? null;
    },
    staleTime: 5_000,
    refetchInterval: 5_000,
  });
  const workerReady =
    workerQ.isSuccess &&
    workerQ.data !== null &&
    workerQ.data.canProcess === true;

  const createM = useMutation({
    mutationFn: async () => {
      const symbols = parseUniverse(universe);
      if (symbols.length === 0) {
        throw new Error("Indica al menos un símbolo en el universo.");
      }
      const saved = savedPolicyId.trim();
      const topK = Number(labPoolTopK);
      const maxDaysRaw = maxTradingDays.trim();
      const parsedMaxDays = maxDaysRaw === "" ? null : Number(maxDaysRaw);
      if (
        parsedMaxDays != null &&
        (!Number.isFinite(parsedMaxDays) || parsedMaxDays < 1)
      ) {
        throw new Error(
          "Máx. días debe ser un número positivo o quedar vacío.",
        );
      }
      return api.createDiaDSimRun({
        t0,
        t1,
        universe: symbols,
        mode,
        computeContrast,
        savedPolicyId: saved || null,
        initialCapital: Number(initialCapital),
        slippageBps: Number(slippageBps),
        seed: Number(seed),
        ...(parsedMaxDays != null
          ? { maxTradingDays: Math.round(parsedMaxDays) }
          : {}),
        ...(allowSectorFallback ? { allowSectorAsOfFallback: true } : {}),
        ...(mode === SIM_WALK_MODE_B
          ? {
              labPoolTopK: Number.isFinite(topK)
                ? Math.min(10, Math.max(1, Math.round(topK)))
                : 5,
            }
          : {}),
      });
    },
    onSuccess: (run) => {
      setError(null);
      setCreatedNote(
        run.created === false
          ? "Ya hay un run activo en esta cuenta: se muestra ese, no se ha creado otro."
          : "Run encolado.",
      );
      onCreated(run);
    },
    onError: (err) => {
      setCreatedNote(null);
      setError(
        err instanceof ApiError || err instanceof Error
          ? err.message
          : "No se pudo encolar.",
      );
    },
  });

  return (
    <form
      className="space-y-3 rounded-lg border border-border bg-card px-4 py-3"
      data-testid="sim-walk-launch-form"
      onSubmit={(event) => {
        event.preventDefault();
        createM.mutate();
      }}
    >
      <p className="text-sm font-medium">Lanzar run (Modo {mode})</p>
      <fieldset className="space-y-1" data-testid="sim-walk-mode">
        <legend className="text-sm">Modo</legend>
        <div className="flex flex-wrap gap-4 text-sm">
          <label className="flex items-center gap-2">
            <input
              type="radio"
              name="sim-walk-mode"
              value={SIM_WALK_MODE_A}
              checked={mode === SIM_WALK_MODE_A}
              onChange={() => onModeChange(SIM_WALK_MODE_A)}
              data-testid="sim-walk-mode-a"
            />
            A (hindsight)
          </label>
          <label className="flex items-center gap-2">
            <input
              type="radio"
              name="sim-walk-mode"
              value={SIM_WALK_MODE_B}
              checked={mode === SIM_WALK_MODE_B}
              onChange={() => onModeChange(SIM_WALK_MODE_B)}
              data-testid="sim-walk-mode-b"
            />
            B (walk-forward)
          </label>
        </div>
      </fieldset>
      {mode === SIM_WALK_MODE_B ? (
        <>
          <p
            className="text-xs text-muted-foreground"
            data-testid="sim-walk-mode-b-note"
          >
            {SIM_WALK_MODE_B_SCORE_NOTE}
          </p>
          <label className="block text-sm">
            Pool LAB top-K (1–10)
            <input
              type="number"
              min={1}
              max={10}
              className="mt-1 w-full max-w-[8rem] rounded-md border border-border bg-background px-2 py-1"
              value={labPoolTopK}
              onChange={(e) => setLabPoolTopK(e.target.value)}
              data-testid="sim-walk-lab-pool-top-k"
            />
          </label>
        </>
      ) : null}
      <p className="text-xs text-muted-foreground">
        No se envían barras ni origen: el servidor carga OHLCV. Sin política
        guardada, el servidor usa la política activa al ejecutar.
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-sm">
          T0
          <input
            type="date"
            className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1"
            value={t0}
            onChange={(e) => setT0(e.target.value)}
            data-testid="sim-walk-t0"
            required
          />
        </label>
        <label className="text-sm">
          T1
          <input
            type="date"
            className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1"
            value={t1}
            onChange={(e) => setT1(e.target.value)}
            data-testid="sim-walk-t1"
            required
          />
        </label>
      </div>
      <label className="block text-sm">
        Universo (símbolos, separados por coma)
        <input
          className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1"
          value={universe}
          onChange={(e) => setUniverse(e.target.value)}
          placeholder="SAN.MC, ITX.MC"
          data-testid="sim-walk-universe"
          required
        />
      </label>
      <label className="block text-sm">
        Política
        <select
          className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1"
          value={savedPolicyId}
          onChange={(e) => setSavedPolicyId(e.target.value)}
          data-testid="sim-walk-saved-policy"
        >
          <option value="">Política activa (servidor)</option>
          {(savedQ.data ?? []).map((row) => (
            <option key={row.id} value={row.id}>
              {row.name || row.id}
            </option>
          ))}
        </select>
      </label>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-sm">
          Capital inicial
          <input
            type="number"
            className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1"
            value={initialCapital}
            onChange={(e) => setInitialCapital(e.target.value)}
            data-testid="sim-walk-capital"
          />
        </label>
        <label className="text-sm">
          Slippage (bps)
          <input
            type="number"
            className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1"
            value={slippageBps}
            onChange={(e) => setSlippageBps(e.target.value)}
            data-testid="sim-walk-slippage"
          />
        </label>
        <label className="text-sm">
          Semilla
          <input
            type="number"
            className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1"
            value={seed}
            onChange={(e) => setSeed(e.target.value)}
            data-testid="sim-walk-seed"
          />
        </label>
        <label className="text-sm">
          Máx. días (vacío = todos los disponibles)
          <input
            type="number"
            min={1}
            placeholder="todos los disponibles"
            className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1"
            value={maxTradingDays}
            onChange={(e) => setMaxTradingDays(e.target.value)}
            data-testid="sim-walk-max-days"
          />
        </label>
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-0.5"
          checked={allowSectorFallback}
          onChange={(e) => setAllowSectorFallback(e.target.checked)}
          data-testid="sim-walk-sector-fallback"
        />
        <span>
          Permitir fallback sectorial declarado (activado por defecto): si no
          hay observación de sector ≤ DÍA-D, usar la última disponible y
          declarar el hueco en el resultado.
        </span>
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={computeContrast}
          onChange={(e) => setComputeContrast(e.target.checked)}
          data-testid="sim-walk-contrast"
        />
        Contraste con el libro real (opcional)
      </label>
      <p className="text-xs text-muted-foreground">
        Los rangos largos se intentan completar con el proveedor; si no hay
        datos PIT suficientes, se simula con el máximo disponible y se avisa del
        rango solicitado frente al efectivo.
      </p>
      <Button
        type="submit"
        disabled={createM.isPending || !workerReady}
        data-testid="sim-walk-submit"
      >
        {createM.isPending ? "Encolando…" : "Encolar simulación"}
      </Button>
      {!workerReady ? (
        <p
          className="text-xs text-destructive"
          data-testid="sim-walk-worker-blocked"
        >
          {workerQ.data?.message ??
            "No se puede encolar: el worker DIA-D no esta disponible."}
        </p>
      ) : null}
      {error ? (
        <p
          className="text-sm text-destructive"
          data-testid="sim-walk-launch-error"
        >
          {error}
        </p>
      ) : null}
      {createdNote ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid="sim-walk-launch-note"
        >
          {createdNote}
        </p>
      ) : null}
    </form>
  );
}

function SimWalkRunList({
  runs,
  isLoading,
  isError,
  selectedId,
  onSelect,
}: {
  runs: DiaDSimRunDto[];
  isLoading: boolean;
  isError: boolean;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  return (
    <div className="space-y-2" data-testid="sim-walk-run-list">
      <p className="text-sm font-medium">Runs</p>
      {isLoading ? (
        <p className="text-sm text-muted-foreground">Cargando runs…</p>
      ) : null}
      {isError ? (
        <p className="text-sm text-destructive">No se pudo listar los runs.</p>
      ) : null}
      {runs.length === 0 && !isLoading ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid="sim-walk-empty-list"
        >
          Aún no hay runs en esta cuenta.
        </p>
      ) : null}
      <ul className="space-y-1">
        {runs.map((run) => {
          const progress = parseSimWalkProgress(run.progress);
          return (
            <li key={run.id}>
              <button
                type="button"
                className={`w-full rounded-md border px-3 py-2 text-left text-sm ${
                  run.id === selectedId
                    ? "border-primary bg-primary/5"
                    : "border-border bg-card"
                }`}
                onClick={() => onSelect(run.id)}
                data-testid={`sim-walk-run-${run.id}`}
              >
                <span className="font-medium">{statusLabel(run.status)}</span>
                <span className="text-muted-foreground">
                  {" "}
                  · {formatSimWalkProgress(progress)}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function SimWalkRunView({
  run,
  result,
  progress,
  workerCanProcess,
  pollPaused,
  cancelPending,
  cancelError,
  onCancel,
  onResumePoll,
}: {
  run: DiaDSimRunDto;
  result: ReturnType<typeof parseSimWalkResult>;
  progress: ReturnType<typeof parseSimWalkProgress>;
  workerCanProcess: boolean;
  pollPaused: boolean;
  cancelPending: boolean;
  cancelError: string | null;
  onCancel: () => void;
  onResumePoll: () => void;
}) {
  const queued = run.status === "queued";
  const canCancel = isSimWalkActive(run.status);
  const rangeFallbackWarning = formatWindowFallbackWarning(result);

  return (
    <div className="space-y-4" data-testid="sim-walk-run-view">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-sm" data-testid="sim-walk-run-status">
          Estado: {statusLabel(run.status)}
        </p>
        <p
          className="text-sm text-muted-foreground"
          data-testid="sim-walk-run-progress"
        >
          Progreso: {formatSimWalkProgress(progress)}
        </p>
        {canCancel ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onCancel}
            disabled={cancelPending}
            data-testid="sim-walk-cancel"
          >
            {cancelPending ? "Cancelando…" : "Cancelar"}
          </Button>
        ) : null}
      </div>
      {queued ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid={
            workerCanProcess ? "sim-walk-queued-waiting" : "sim-walk-worker-off"
          }
        >
          {workerCanProcess ? SIM_WALK_QUEUED_WAITING : SIM_WALK_WORKER_OFF}
        </p>
      ) : null}
      {pollPaused ? (
        <div
          className="flex flex-wrap items-center gap-2"
          data-testid="sim-walk-poll-paused"
        >
          <p className="text-sm text-muted-foreground">
            {queued
              ? SIM_WALK_POLL_PAUSED_QUEUED
              : "Se ha dejado de refrescar el run en curso. Pulsa Reanudar para volver a consultar."}
          </p>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onResumePoll}
            data-testid="sim-walk-poll-resume"
          >
            Reanudar
          </Button>
        </div>
      ) : null}
      {cancelError ? (
        <p
          className="text-sm text-destructive"
          data-testid="sim-walk-cancel-error"
        >
          {cancelError}
        </p>
      ) : null}
      {run.error ? (
        <p
          className="text-sm text-destructive"
          data-testid="sim-walk-run-error"
        >
          {run.error}
        </p>
      ) : null}
      {rangeFallbackWarning ? (
        <div
          role="note"
          className="space-y-1 rounded-md border border-amber-500/60 bg-amber-500/10 px-3 py-2 text-xs"
          data-testid="sim-walk-range-fallback-warning"
        >
          <p className="font-semibold">
            Rango solicitado limitado al máximo de datos disponible.
          </p>
          <p className="text-muted-foreground">{rangeFallbackWarning}</p>
        </div>
      ) : null}
      <SimWalkPlayer curve={result.dailyCurve} />
      <SimWalkDetail result={result} />
    </div>
  );
}

function SimWalkPlayer({ curve }: { curve: SimWalkDailyRow[] }) {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  useEffect(() => {
    setIndex(0);
    setPlaying(false);
  }, [curve]);

  useEffect(() => {
    if (!playing || curve.length === 0) return;
    const id = window.setInterval(() => {
      setIndex((i) => {
        if (i >= curve.length - 1) {
          setPlaying(false);
          return i;
        }
        return i + 1;
      });
    }, 600);
    return () => window.clearInterval(id);
  }, [playing, curve.length]);

  if (curve.length === 0) {
    return (
      <div
        className="rounded-lg border border-border px-4 py-3"
        data-testid="sim-walk-player"
      >
        <p className="text-sm font-medium">Reproductor día a día</p>
        <p
          className="text-sm text-muted-foreground"
          data-testid="sim-walk-player-empty"
        >
          {SIM_WALK_GAP}
        </p>
      </div>
    );
  }

  const clamped = Math.min(index, curve.length - 1);
  const row = curve[clamped]!;

  return (
    <div
      className="space-y-2 rounded-lg border border-border px-4 py-3"
      data-testid="sim-walk-player"
    >
      <p className="text-sm font-medium">Reproductor día a día</p>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => setIndex((i) => Math.max(0, i - 1))}
          disabled={clamped === 0}
          data-testid="sim-walk-player-prev"
        >
          Anterior
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => setPlaying((p) => !p)}
          data-testid="sim-walk-player-play"
        >
          {playing ? "Pausa" : "Play"}
        </Button>
        <input
          type="range"
          min={0}
          max={curve.length - 1}
          value={clamped}
          onChange={(e) => {
            setPlaying(false);
            setIndex(Number(e.target.value));
          }}
          data-testid="sim-walk-player-slider"
          className="min-w-[12rem] flex-1"
        />
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => setIndex((i) => Math.min(curve.length - 1, i + 1))}
          disabled={clamped === curve.length - 1}
          data-testid="sim-walk-player-next"
        >
          Siguiente
        </Button>
      </div>
      <p className="text-sm" data-testid="sim-walk-player-day">
        Día {row.day} ({clamped + 1} / {curve.length})
      </p>
      <dl className="grid gap-1 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground">Caja</dt>
          <dd data-testid="sim-walk-player-cash">
            {formatOptionalNumber(row.cash)}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Equity (MTM)</dt>
          <dd data-testid="sim-walk-player-equity">
            {formatOptionalNumber(row.equity)}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Régimen</dt>
          <dd>{row.regime ?? SIM_WALK_GAP}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Compras aprobadas</dt>
          <dd>{row.approvedBuys.join(", ") || SIM_WALK_GAP}</dd>
        </div>
        <div className="sm:col-span-2">
          <dt className="text-muted-foreground">Vetos</dt>
          <dd data-testid="sim-walk-player-vetos">
            {row.vetoReasonCodes.join(", ") || SIM_WALK_GAP}
          </dd>
        </div>
        <div className="sm:col-span-2">
          <dt className="text-muted-foreground">Posiciones</dt>
          <dd data-testid="sim-walk-player-positions">
            {Object.keys(row.positions).length === 0
              ? SIM_WALK_GAP
              : Object.entries(row.positions)
                  .map(([sym, qty]) => `${sym}: ${qty}`)
                  .join(" · ")}
          </dd>
        </div>
      </dl>
    </div>
  );
}

function SimWalkDetail({
  result,
}: {
  result: ReturnType<typeof parseSimWalkResult>;
}) {
  const metrics = result.metrics;
  const metricEntries = metrics ? Object.entries(metrics) : [];

  return (
    <div
      className="space-y-2 rounded-lg border border-border px-4 py-3"
      data-testid="sim-walk-detail"
    >
      <p className="text-sm font-medium">Detalle del run</p>
      <dl className="grid gap-1 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground">Etiqueta de honestidad</dt>
          <dd data-testid="sim-walk-detail-honesty">
            {honestyLabelOrDefault(result.honestyLabel)}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Esquema</dt>
          <dd>{result.schemaVersion ?? SIM_WALK_GAP}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Truncado</dt>
          <dd>
            {result.truncated == null
              ? SIM_WALK_GAP
              : result.truncated
                ? "sí"
                : "no"}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Abortado</dt>
          <dd>
            {result.aborted == null
              ? SIM_WALK_GAP
              : result.aborted
                ? "sí"
                : "no"}
          </dd>
        </div>
      </dl>
      <div>
        <p className="text-sm text-muted-foreground">Métricas</p>
        <p
          className="text-xs text-muted-foreground"
          data-testid="sim-walk-metrics-honesty"
        >
          Sharpe rf=0 · returnBasis=net_reference_costs (REFERENCE_COSTS:
          commission + slippage + spread; ≠ TradingCost de broker).
        </p>
        {metricEntries.length === 0 ? (
          <p className="text-sm" data-testid="sim-walk-metrics-gap">
            {SIM_WALK_GAP}
          </p>
        ) : (
          <ul className="text-sm" data-testid="sim-walk-metrics">
            {metricEntries.map(([key, value]) => (
              <li key={key}>
                {key}: {formatMetricValue(value)}
              </li>
            ))}
          </ul>
        )}
      </div>
      {result.decisionContrast ? (
        <div data-testid="sim-walk-decision-contrast">
          <p className="text-sm text-muted-foreground">
            Contraste de decisiones (fill-day)
          </p>
          <pre className="overflow-x-auto text-xs">
            {JSON.stringify(result.decisionContrast, null, 2)}
          </pre>
        </div>
      ) : null}
      {result.signalEvalStats ? (
        <pre
          className="overflow-x-auto text-xs"
          data-testid="sim-walk-eval-stats"
        >
          {JSON.stringify(result.signalEvalStats, null, 2)}
        </pre>
      ) : null}
      {result.notes.length > 0 ? (
        <ul
          className="list-disc pl-5 text-sm text-muted-foreground"
          data-testid="sim-walk-notes"
        >
          {result.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

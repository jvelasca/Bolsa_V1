/**
 * DÍA-D por valor — simulación AUTO D→hoy con reproductor día a día.
 *
 * Reutiliza `/api/dia-d-sim/runs` (Sim Walk) con `valueSymbol`: el servidor
 * resuelve estrategia y barras, congela la política y falla cerrado si no hay
 * estrategia resoluble. Dinero VIRTUAL; esta UI no emite órdenes ni muta la
 * política activa.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useActiveAccount } from "@/features/accounts/use-active-account";
import {
  valueDiaDSimHref,
  type ValueDiaDSimOrigin,
} from "@/features/auto/auto-nav";
import {
  parseSimFeedbackActions,
  parseValueVerdict,
  VALUE_VERDICT_COPY,
  VALUE_VERDICT_REASON_COPY,
  type ValueVerdictView,
} from "@/features/auto-sim-walk/value-dia-d-feedback-model";
import { ValueDiaDFeedbackPanel } from "@/features/auto-sim-walk/value-dia-d-feedback-panel";
import {
  clampToEarliest,
  earliestCertifiableDateOf,
  PIT_PREFLIGHT_QUERY_KEY,
  pitGapCopy,
  preflightBlockingCopy,
  preflightBlockingMessages,
  preflightRowMessages,
  preflightRowWarningMessages,
  primaryPreflightRow,
} from "@/features/auto-sim-walk/value-dia-d-preflight";
import { invalidateDiaDDecisionQueries } from "@/features/auto-sim-walk/dia-d-feedback-cache";
import { ValueDiaDReplayMovie } from "@/features/auto-sim-walk/value-dia-d-replay-movie";
import {
  buildVirtualStudyPolicy,
  DEFAULT_STUDY_POLICY_PROFILE,
  isPolicyDisabledZeroFills,
  isVirtualStudySelection,
  policyEnabledOf,
  STUDY_POLICY_PROFILES,
  STUDY_POLICY_SELECTION,
  type StudyPolicyProfileId,
} from "@/features/auto-sim-walk/value-dia-d-study-policy";
import {
  useValueDiaDSessionStore,
  type ValueDiaDSessionPhase,
} from "@/stores/value-dia-d-session-store";
import {
  SIM_WALK_MODE_A,
  SIM_WALK_MODE_B,
  SIM_WALK_QUEUED_WAITING,
  SIM_WALK_VIRTUAL_MONEY,
  SIM_WALK_WORKER_OFF,
  type SimWalkMode,
} from "@/features/auto-sim-walk/sim-walk-honesty";
import {
  formatMetricValue,
  formatOptionalNumber,
  formatSimWalkProgress,
  formatWindowFallbackWarning,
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
  STUDY_EXPERIMENT_COUNTERFACTUAL,
  STUDY_EXPERIMENT_WALK_FORWARD,
  studyExperimentLabel,
  type DiaDSimRunDto,
  type SimWalkDailyRow,
  type SimWalkFill,
  type SimWalkResultView,
} from "@/features/auto-sim-walk/sim-walk-model";
import { api } from "@/lib/api";
import { formatNumberWith, formatPct } from "@/lib/format";
import { cn } from "@/lib/utils";

const SAVED_POLICIES_KEY = "saved-portfolio-auto-policies";
const ACTIVE_POLICY_KEY = "portfolio-auto-policy";
const VALUE_RUN_KEY = "value-dia-d-sim-run";
const DEFAULT_POLICY_LABEL = "Política activa (congelada al lanzar)";
const FALLBACK_DIA_D_YEARS = 5;
const HORIZON_ONE_YEAR_DAYS = 365;
const HORIZON_FIVE_YEAR_DAYS = 365 * 5;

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
  const base = new Date(`${today}T00:00:00Z`);
  if (!Number.isFinite(base.getTime())) {
    return shiftIsoDate(today, -HORIZON_FIVE_YEAR_DAYS);
  }
  base.setUTCFullYear(base.getUTCFullYear() - FALLBACK_DIA_D_YEARS);
  return base.toISOString().slice(0, 10);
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

function normalizeInstrumentId(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim().toLowerCase();
  return trimmed ? trimmed : null;
}

/**
 * Un run con `valueInstrumentId` canónico pertenece al instrumento seleccionado
 * aunque el ticker mostrado en la tarjeta haya cambiado (p. ej. SAN -> SAN.PA).
 */
function runMatchesInstrumentId(
  run: DiaDSimRunDto,
  instrumentId: string | null | undefined,
): boolean {
  const selected = normalizeInstrumentId(instrumentId);
  if (!selected) return false;
  const payload = asRecord(run.payload);
  return normalizeInstrumentId(payload?.valueInstrumentId) === selected;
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
  /**
   * `page`: experiencia completa (banner sincronizado, película de velas como en
   * Backtesting y realimentación). `card`: tarjeta embebida con enlace a la página.
   */
  variant?: "card" | "page";
  /** Instrumento resuelto (velas de la película y realimentación). */
  instrumentId?: string | null;
  /** Explica de dónde sale el DÍA-D por defecto (p. ej. apertura de la posición). */
  defaultDiaDNote?: string | null;
  /** Origen del enlace a la página completa (tarjeta embebida). */
  origin?: ValueDiaDSimOrigin | null;
};

function phaseForStatus(status: string | null): ValueDiaDSessionPhase {
  switch (status) {
    case "queued":
      return "queued";
    case "running":
      return "running";
    case "completed":
      return "completed";
    case "failed":
      return "failed";
    case "cancelled":
      return "cancelled";
    default:
      return "setup";
  }
}

function modeForStudyExperiment(
  experiment: string | null | undefined,
): SimWalkMode | null {
  const key = String(experiment ?? "").trim();
  if (key === STUDY_EXPERIMENT_WALK_FORWARD) return SIM_WALK_MODE_B;
  if (key === STUDY_EXPERIMENT_COUNTERFACTUAL) return SIM_WALK_MODE_A;
  return null;
}

function evidenceModeForExperiment(
  experiment: string | null | undefined,
): string {
  const resolved = modeForStudyExperiment(experiment);
  return resolved ? `auto-sim-walk-${resolved}` : "auto-sim-walk-unknown";
}

function studyExperimentForEvidence(
  experiment: string | null | undefined,
): "walk_forward" | "counterfactual" | null {
  const key = String(experiment ?? "").trim();
  if (key === STUDY_EXPERIMENT_WALK_FORWARD)
    return STUDY_EXPERIMENT_WALK_FORWARD;
  if (key === STUDY_EXPERIMENT_COUNTERFACTUAL) {
    return STUDY_EXPERIMENT_COUNTERFACTUAL;
  }
  return null;
}

function progressPct(used: number | null, total: number | null): number | null {
  if (used == null || total == null || total <= 0) return null;
  return Math.max(0, Math.min(100, Math.round((used / total) * 100)));
}

export function ValueDiaDSimulator({
  symbol,
  defaultDiaD,
  onClose,
  compact = false,
  variant = "card",
  instrumentId = null,
  defaultDiaDNote = null,
  origin = null,
}: ValueDiaDSimulatorProps) {
  const isPage = variant === "page";
  const openSession = useValueDiaDSessionStore((s) => s.open);
  const updateSession = useValueDiaDSessionStore((s) => s.update);
  const { effectiveAccountId } = useActiveAccount();
  const accountId = effectiveAccountId;
  const qc = useQueryClient();
  const today = useMemo(() => isoToday(), []);
  const normalizedSymbol = symbol.trim().toUpperCase();
  // El DÍA-D debe ser anterior a HOY: una fecha de ciclo/vela igual a hoy (o futura) no
  // sirve como inicio de simulación; en ese caso se usa la fecha de respaldo declarada.
  const validDefaultDiaD =
    isIsoDate(defaultDiaD) && defaultDiaD < today ? defaultDiaD : null;
  const initialDiaD = validDefaultDiaD ?? defaultDiaDDate(today);

  const usingDefaultDiaD = validDefaultDiaD === null;
  const maxDiaD = useMemo(() => previousIsoDate(today), [today]);

  const [diaD, setDiaD] = useState(initialDiaD);
  const [mode, setMode] = useState<SimWalkMode>(SIM_WALK_MODE_B);
  const [savedPolicyId, setSavedPolicyId] = useState<string>(
    STUDY_POLICY_SELECTION,
  );
  const [studyProfileId, setStudyProfileId] = useState<StudyPolicyProfileId>(
    DEFAULT_STUDY_POLICY_PROFILE,
  );
  const [confirmDisabledPolicy, setConfirmDisabledPolicy] = useState(false);
  const [allowSectorFallback, setAllowSectorFallback] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdNote, setCreatedNote] = useState<string | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [immediateRun, setImmediateRun] = useState<DiaDSimRunDto | null>(null);
  const [frozenLaunch, setFrozenLaunch] = useState<FrozenLaunch | null>(null);
  const [symbolConflict, setSymbolConflict] = useState<SymbolConflict | null>(
    null,
  );
  const detailPollStartedRef = useRef<number | null>(null);
  const feedbackInvalidatedRunRef = useRef<string | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [showActiveConfig, setShowActiveConfig] = useState(false);

  useEffect(() => {
    setDiaD(initialDiaD);
  }, [initialDiaD, normalizedSymbol]);

  useEffect(() => {
    setRunId(null);
    setImmediateRun(null);
    setCreatedNote(null);
    setError(null);
    setSavedPolicyId(STUDY_POLICY_SELECTION);
    setStudyProfileId(DEFAULT_STUDY_POLICY_PROFILE);
    setConfirmDisabledPolicy(false);
    setAllowSectorFallback(false);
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

  const activePolicyQ = useQuery({
    queryKey: [ACTIVE_POLICY_KEY, accountId],
    queryFn: async () => {
      if (typeof api.getPortfolioAutoPolicy !== "function") return null;
      return (await api.getPortfolioAutoPolicy(accountId as string)) ?? null;
    },
    enabled: Boolean(accountId),
    staleTime: 30_000,
  });

  useEffect(() => {
    setConfirmDisabledPolicy(false);
  }, [savedPolicyId]);

  useEffect(() => {
    if (!savedPolicyId || isVirtualStudySelection(savedPolicyId)) return;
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

  const selectedSavedPolicy = useMemo(
    () => (savedQ.data ?? []).find((row) => row.id === savedPolicyId) ?? null,
    [savedPolicyId, savedQ.data],
  );
  const studyPolicySelected = isVirtualStudySelection(savedPolicyId);
  const selectedPolicyEnabled = useMemo(() => {
    if (studyPolicySelected) return true;
    if (savedPolicyId) return policyEnabledOf(selectedSavedPolicy);
    return policyEnabledOf(activePolicyQ.data);
  }, [
    studyPolicySelected,
    savedPolicyId,
    selectedSavedPolicy,
    activePolicyQ.data,
  ]);
  const selectedPolicyDisabled = selectedPolicyEnabled === false;

  const preflightQ = useQuery({
    queryKey: [
      PIT_PREFLIGHT_QUERY_KEY,
      normalizedSymbol,
      instrumentId ?? "",
      diaD,
      allowSectorFallback,
    ],
    queryFn: async () => {
      if (typeof api.getDiaDSimPitPreflight !== "function") return null;
      return (
        (await api.getDiaDSimPitPreflight({
          symbol: normalizedSymbol,
          instrumentId,
          t0: diaD,
          allowSectorAsOfFallback: allowSectorFallback,
        })) ?? null
      );
    },
    enabled: Boolean(normalizedSymbol && isIsoDate(diaD)),
    staleTime: 60_000,
  });
  const preflight = preflightQ.data ?? null;
  const preflightRow = useMemo(
    () =>
      primaryPreflightRow(preflight, {
        symbol: normalizedSymbol,
        instrumentId,
      }),
    [preflight, normalizedSymbol, instrumentId],
  );
  const earliestCertifiable = earliestCertifiableDateOf(preflightRow);
  const preflightBlocked = Boolean(preflight && preflight.ok === false);
  const preflightError = preflightQ.isError
    ? preflightQ.error instanceof Error
      ? preflightQ.error.message
      : "No se pudo consultar el preflight PIT."
    : null;
  const preflightLoading = preflightQ.isLoading;
  // Fail-closed: solo se permite lanzar con una respuesta positiva explícita
  // (ok === true). Loading, null, error o respuesta incompleta bloquean.
  const preflightReady =
    preflightQ.isSuccess && preflight !== null && preflight.ok === true;
  const preflightMessages = useMemo(() => {
    const out = [
      ...preflightBlockingMessages(preflight),
      ...preflightRowMessages(preflightRow),
    ];
    return Array.from(new Set(out.filter((item) => item.trim())));
  }, [preflight, preflightRow]);
  const preflightWarnings = useMemo(
    () => preflightRowWarningMessages(preflightRow),
    [preflightRow],
  );
  const workerQ = useQuery({
    queryKey: ["value-dia-d-worker-status"],
    queryFn: async () => {
      if (typeof api.getDiaDSimWorkerStatus !== "function") return null;
      return (await api.getDiaDSimWorkerStatus()) ?? null;
    },
    staleTime: 5_000,
    refetchInterval: 5_000,
  });
  const workerStatus = workerQ.data ?? null;
  const workerReady =
    workerQ.isSuccess &&
    workerStatus !== null &&
    workerStatus.canProcess === true;
  const launchBlocked = !preflightReady || !workerReady;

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
  const rawRunBelongs =
    rawRun != null &&
    (runBelongsToSymbol(rawRun, normalizedSymbol) ||
      runMatchesInstrumentId(rawRun, instrumentId));
  const derivedConflict =
    rawRun && !rawRunBelongs ? conflictForRun(rawRun, normalizedSymbol) : null;
  const activeConflict = symbolConflict ?? derivedConflict;
  const run = rawRun && !activeConflict && rawRunBelongs ? rawRun : null;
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

  useEffect(() => {
    if (!active) setShowActiveConfig(false);
  }, [active]);

  const result = useMemo(() => parseSimWalkResult(run?.result), [run?.result]);
  const resultFills = useMemo(
    () => result.dailyCurve.reduce((count, row) => count + row.fills.length, 0),
    [result.dailyCurve],
  );
  const resultPolicyDisabledZeroFills = isPolicyDisabledZeroFills(
    result.policyIdentity,
    resultFills,
  );
  const progress = parseSimWalkProgress(run?.progress);
  const requestedT0 =
    readRunPayloadDate(run, "t0") ?? frozenLaunch?.diaD ?? diaD;
  const requestedT1 =
    readRunPayloadDate(run, "t1") ?? frozenLaunch?.today ?? today;
  const effectiveT0 = result.effectiveWindow?.t0 ?? null;
  const effectiveT1 = result.effectiveWindow?.t1 ?? null;
  const runDiaD = effectiveT0 ?? requestedT0 ?? null;
  const runToday = effectiveT1 ?? requestedT1;
  const requestedWindow = result.requestedWindow ?? {
    t0: requestedT0,
    t1: requestedT1,
  };
  const effectiveWindowForDisplay = result.effectiveWindow ?? {
    t0: runDiaD ?? requestedT0,
    t1: runToday,
    sessions: result.dailyCurve.length > 0 ? result.dailyCurve.length : null,
  };
  const rangeFallbackWarning = formatWindowFallbackWarning(result, {
    requestedWindow,
    effectiveWindow: effectiveWindowForDisplay,
  });
  const evidenceSymbol = frozenLaunch?.symbol ?? normalizedSymbol;
  const evidenceRunId = frozenLaunch?.runId ?? run?.id ?? null;

  const policyLabel = useMemo(() => {
    if (isVirtualStudySelection(savedPolicyId)) {
      return `Política de estudio virtual «${STUDY_POLICY_PROFILES[studyProfileId].label}»`;
    }
    if (!savedPolicyId) return "Política activa congelada";
    const saved = (savedQ.data ?? []).find((row) => row.id === savedPolicyId);
    return `Política guardada «${saved?.name || savedPolicyId}»`;
  }, [savedPolicyId, savedQ.data, studyProfileId]);

  const sessionPhase = phaseForStatus(status);
  const sessionDiaD = runDiaD ?? diaD;
  useEffect(() => {
    if (!isPage) return;
    const current = useValueDiaDSessionStore.getState().session;
    if (!current || current.symbol !== normalizedSymbol) {
      openSession({
        symbol: normalizedSymbol,
        diaD: sessionDiaD,
        today: runToday,
        mode,
        policyLabel,
        phase: sessionPhase,
        runId: run?.id ?? null,
      });
      return;
    }
    const patch: Parameters<typeof updateSession>[0] = {
      diaD: sessionDiaD,
      today: runToday,
      mode,
      policyLabel,
      phase: sessionPhase,
      runId: run?.id ?? null,
    };
    if (sessionPhase !== "completed") {
      patch.cursorDay = progress.day ?? null;
      patch.cursorIndex =
        progress.usedTradingDays != null
          ? Math.max(0, progress.usedTradingDays - 1)
          : null;
      patch.totalDays = progress.requestedTradingDays ?? null;
    }
    updateSession(patch);
  }, [
    isPage,
    normalizedSymbol,
    sessionDiaD,
    runToday,
    mode,
    policyLabel,
    sessionPhase,
    run?.id,
    progress.day,
    progress.usedTradingDays,
    progress.requestedTradingDays,
    openSession,
    updateSession,
  ]);

  const verdict: ValueVerdictView = useMemo(
    () => parseValueVerdict(run?.result, result),
    [run?.result, result],
  );
  const simFeedbackActions = useMemo(
    () => parseSimFeedbackActions(run?.result),
    [run?.result],
  );

  const saveEvidence = async () => {
    if (!instrumentId) throw new Error("Sin instrumento resuelto");
    const evidenceMode = evidenceModeForExperiment(result.studyExperiment);
    const evidenceExperiment = studyExperimentForEvidence(
      result.studyExperiment,
    );
    const net = verdict.netReturnPct ?? 0;
    const finalRow = result.dailyCurve.at(-1) ?? null;
    const closed = verdict.closedRoundTrips;
    const fills = result.dailyCurve.reduce(
      (count, row) => count + row.fills.length,
      0,
    );
    const verdictCopy = VALUE_VERDICT_COPY[verdict.verdict];
    await api.persistDiaDSessionEvidence({
      instrumentId,
      symbol: evidenceSymbol,
      mode: evidenceMode,
      strategyLabel: "Operativa AUTO (Sim Walk por valor)",
      diaD: runDiaD ?? diaD,
      endDate: runToday,
      engine: "sim_walk_value",
      evidence: {
        schemaVersion: "dia_d_session_evidence_v1",
        studyExperiment: evidenceExperiment,
        band: verdictCopy.band,
        confidence:
          verdict.verdict === "INCONCLUSIVE"
            ? "LOW"
            : closed >= 2 * verdict.minClosedRoundTrips
              ? "MEDIUM"
              : "LOW",
        claims: [
          `Run ${evidenceRunId ?? "?"}: ${verdictCopy.title}.`,
          `Retorno neto ${formatPct(net)}, exceso vs B&H ${
            verdict.excessVsBuyHoldPct == null
              ? "?"
              : formatPct(verdict.excessVsBuyHoldPct)
          }, ${closed} operaciones cerradas.`,
        ],
        warnings: [
          ...result.declaredGaps.map((gap) => `hueco declarado: ${gap}`),
          ...(result.studyExperiment
            ? []
            : [
                "studyExperiment ausente: no se infiere el tipo de experimento.",
              ]),
          ...(rangeFallbackWarning ? [rangeFallbackWarning] : []),
          ...(result.truncated
            ? [
                "La simulación se truncó por el tope de días de trading; no cubre todo el rango disponible.",
              ]
            : []),
        ],
        requestedWindow,
        effectiveWindow: result.effectiveWindow ?? effectiveWindowForDisplay,
        windowFallback: result.windowFallback,
        metrics: {
          mode: evidenceMode,
          studyExperiment: evidenceExperiment,
          returnPct: net,
          maxDrawdownPct: metricNumber(result.metrics, "maxDrawdown") ?? 0,
          tradeCount: fills,
          finalEquity: finalRow?.equity ?? 0,
          autoReturnPct: net,
          returnDeltaVsAutoPct: 0,
          accepted: 0,
          rejected: 0,
        },
        paragraphs: [
          `Simulación DÍA-D por valor de ${evidenceSymbol} desde ${runDiaD ?? diaD} hasta ${runToday} con la política AUTO congelada.`,
          `Veredicto ${verdict.verdict}: ${verdictCopy.title}.`,
          "Dinero virtual; decisiones al cierre y fills en la apertura siguiente con costes de referencia.",
        ],
        disclaimer:
          "Simulación con dinero virtual. No es PAPER ni autoriza dinero real.",
      },
    });
  };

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
      if (preflightLoading) {
        throw new Error(
          "Espera: todavía se está consultando el preflight PIT.",
        );
      }
      if (preflightError) {
        throw new Error(
          `No se pudo verificar el preflight PIT: ${preflightError}`,
        );
      }
      if (preflightBlocked) {
        throw new Error(
          preflightBlockingCopy(preflight) ??
            "Sin dato todavía: el preflight PIT no está listo para lanzar.",
        );
      }
      if (!preflightQ.isSuccess || preflight?.ok !== true) {
        throw new Error(
          "Sin dato todavía: el preflight PIT no está consultado o no confirma ok=true.",
        );
      }
      if (!workerReady) {
        throw new Error(
          workerStatus?.message ??
            "Lanzamiento bloqueado: el worker DIA-D no puede procesar el run.",
        );
      }
      if (selectedPolicyDisabled && !confirmDisabledPolicy) {
        throw new Error(
          "La política seleccionada está desactivada (enabled=false): el motor bloqueará las compras. Elige la política de estudio virtual o confirma explícitamente lanzar en deshabilitado.",
        );
      }
      const saved = isVirtualStudySelection(savedPolicyId)
        ? ""
        : savedPolicyId.trim();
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
      const studyPolicy = isVirtualStudySelection(savedPolicyId)
        ? buildVirtualStudyPolicy(
            activePolicyQ.data ?? selectedSavedPolicy,
            studyProfileId,
          )
        : null;
      const launch: FrozenLaunch = {
        runId: "",
        symbol: normalizedSymbol,
        diaD,
        today,
      };
      const resolvedInstrumentId = instrumentId?.trim() || null;
      const created = await api.createDiaDSimRun({
        t0: diaD,
        t1: today,
        universe: [normalizedSymbol],
        valueSymbol: normalizedSymbol,
        ...(resolvedInstrumentId
          ? { valueInstrumentId: resolvedInstrumentId }
          : {}),
        ...(allowSectorFallback ? { allowSectorAsOfFallback: true } : {}),
        mode,
        computeContrast: false,
        ...(studyPolicy ? { policy: studyPolicy } : {}),
        savedPolicyId: saved || null,
        initialCapital: 100000,
        ...(mode === SIM_WALK_MODE_B ? { labPoolTopK: 5 } : {}),
      });
      return { created, launch };
    },
    onSuccess: ({ created, launch }) => {
      setError(null);
      setSymbolConflict(null);
      const conflict = conflictForRun(created, launch.symbol);
      if (conflict && !runMatchesInstrumentId(created, instrumentId)) {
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

  const declaredExperimentMode = modeForStudyExperiment(result.studyExperiment);
  const terminalRun = run != null && !isSimWalkActive(run.status);
  const effectiveMode: SimWalkMode | null =
    declaredExperimentMode ?? (terminalRun ? null : mode);
  const honestyCopy =
    effectiveMode === SIM_WALK_MODE_B
      ? {
          title: "Walk-forward: catálogo actual evaluado históricamente",
          body: "En cada D se evalúa el catálogo actual de estrategias con datos ≤ D (no reproduce la versión histórica de la APP), opera la Finalista #1 y #2/#3 quedan de sucesión. Re-embudo semanal o si #1 se degrada. FA as-of D veta compras. Distinto de Verificar D→hoy (LAB) y del Mode B CPCV-lite.",
        }
      : effectiveMode === SIM_WALK_MODE_A
        ? {
            title: "Contrafactual: reglas de hoy hacia atrás",
            body: "Congela la Finalista #1, la política y las reglas de hoy, y recorre el mercado pasado con datos ≤ cada D. No recorta el horizonte por la fecha del primer trial. Etiqueta: si hoy aplicara estas reglas hacia atrás.",
          }
        : {
            title: "Experimento sin dato declarado",
            body: "El resultado no declara studyExperiment. No se infiere si fue walk-forward o contrafactual; el hueco queda visible.",
          };
  const runError = formatRunError(run?.error);
  const cancelError =
    cancelM.error instanceof Error
      ? cancelM.error.message
      : cancelM.isError
        ? "No se pudo cancelar el run."
        : null;
  const completed = status === "completed";
  useEffect(() => {
    if (!completed || !run?.id) return;
    if (feedbackInvalidatedRunRef.current === run.id) return;
    feedbackInvalidatedRunRef.current = run.id;
    void invalidateDiaDDecisionQueries(qc);
  }, [completed, run?.id, qc]);
  const sectorAsOfDates = useMemo(() => {
    const ctx = result.bindingContext;
    if (!ctx) return [];
    const dates = new Set<string>();
    for (const row of Object.values(ctx)) {
      const raw = row.sectorAsOf;
      if (typeof raw === "string" && raw.trim()) dates.add(raw.trim());
    }
    return Array.from(dates).sort();
  }, [result.bindingContext]);
  const sectorFallbackGap = result.declaredGaps.includes(
    "pit_sector_missing_as_of_fallback",
  );
  const symbolMismatchGap = result.declaredGaps.includes(
    "pit_instrument_symbol_mismatch",
  );

  const activeRunProgress =
    run && !activeConflict && active ? (
      <ValueDiaDRunProgress
        status={run.status}
        diaD={runDiaD ?? diaD}
        today={runToday}
        day={progress.day}
        used={progress.usedTradingDays}
        total={progress.requestedTradingDays}
        progressLabel={formatSimWalkProgress(progress)}
        startedAt={run.startedAt ?? null}
        createdAt={run.createdAt ?? null}
        cancelPending={cancelM.isPending}
        onCancel={() => {
          cancelM.reset();
          if (runId) cancelM.mutate(runId);
        }}
        pollPaused={pollPaused}
        onResumePoll={resumePolling}
      />
    ) : null;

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
        <div className="flex items-center gap-1.5">
          {!isPage ? (
            <Link
              to={valueDiaDSimHref({
                symbol: normalizedSymbol,
                diaD: isIsoDate(defaultDiaD) ? defaultDiaD : null,
                instrumentId,
                from: origin,
              })}
              className="rounded border border-red-600/60 bg-red-600/10 px-2 py-1 text-[11px] font-semibold text-red-700 hover:bg-red-600/20 dark:text-red-300"
              data-testid="value-dia-d-sim-open-page"
            >
              Abrir viaje en el tiempo (pantalla completa)
            </Link>
          ) : null}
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
        </div>
      </header>

      <div
        role="note"
        data-testid="value-dia-d-sim-honesty"
        data-mode={effectiveMode ?? "unknown"}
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
        <details
          className="mt-1 text-[11px] text-muted-foreground"
          data-testid="value-dia-d-sim-scope-details"
        >
          <summary className="cursor-pointer select-none font-medium">
            Alcance y límites
          </summary>
          <div className="mt-1 space-y-1">
            <p data-testid="value-dia-d-sim-honesty-scope">
              {VALUE_DIA_D_SIM_HONESTY_BANNER}
            </p>
            <p>
              El POST solo envía símbolo, instrumento, fechas, política (activa
              o guardada), modo y el opt-in de fallback sectorial: nunca preset,
              ejecutables ni barras.
            </p>
            <p data-testid="value-dia-d-sim-range-fallback-hint">
              Los rangos de muchos meses o años se intentan completar con el
              proveedor; si no hay datos PIT suficientes, se simula con el
              máximo disponible y se avisa del rango solicitado frente al
              efectivo.
            </p>
          </div>
        </details>
      </div>

      {activeRunProgress}

      {active ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border/70 px-3 py-2 text-xs">
          <span className="text-muted-foreground">
            {showActiveConfig
              ? "Configuración visible mientras la simulación está en curso."
              : "Configuración plegada mientras la simulación está en curso."}
          </span>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={() => setShowActiveConfig((open) => !open)}
            data-testid="value-dia-d-sim-toggle-config"
          >
            {showActiveConfig ? "Ocultar configuración" : "Ver configuración"}
          </Button>
        </div>
      ) : null}

      {!active || showActiveConfig ? (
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
          <div
            className="flex flex-wrap gap-2 text-xs"
            data-testid="value-dia-d-sim-horizon"
          >
            <span className="font-medium">Horizonte</span>
            <button
              type="button"
              className="rounded-md border border-border px-2 py-0.5"
              data-testid="value-dia-d-sim-horizon-1y"
              onClick={() =>
                setDiaD(
                  clampToEarliest(
                    shiftIsoDate(today, -HORIZON_ONE_YEAR_DAYS),
                    earliestCertifiable,
                  ),
                )
              }
            >
              1 año
            </button>
            <button
              type="button"
              className="rounded-md border border-border px-2 py-0.5"
              data-testid="value-dia-d-sim-horizon-5y"
              onClick={() =>
                setDiaD(
                  clampToEarliest(defaultDiaDDate(today), earliestCertifiable),
                )
              }
            >
              5 años
            </button>
            <button
              type="button"
              className="rounded-md border border-border px-2 py-0.5"
              data-testid="value-dia-d-sim-horizon-max"
              onClick={() => setDiaD(earliestCertifiable ?? "2019-01-01")}
            >
              Máximo certificado
            </button>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="text-xs">
              DÍA-D (fecha de inicio)
              <input
                type="date"
                className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1 text-sm"
                value={diaD}
                min={earliestCertifiable ?? undefined}
                max={maxDiaD}
                onChange={(event) =>
                  setDiaD(
                    clampToEarliest(event.target.value, earliestCertifiable),
                  )
                }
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
                <option value={STUDY_POLICY_SELECTION}>
                  Política de estudio virtual (no guarda cambios)
                </option>
                {(savedQ.data ?? []).map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.name || row.id}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {studyPolicySelected ? (
            <div
              className="space-y-2 rounded-md border border-border/70 bg-background/60 px-3 py-2 text-xs"
              data-testid="value-dia-d-sim-study-policy-panel"
            >
              <label className="block text-[11px]">
                Perfil de estudio (dinero virtual; solo se congela en este run)
                <select
                  className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1 text-sm"
                  value={studyProfileId}
                  onChange={(event) =>
                    setStudyProfileId(
                      event.target.value as StudyPolicyProfileId,
                    )
                  }
                  data-testid="value-dia-d-sim-study-profile"
                >
                  {Object.values(STUDY_POLICY_PROFILES).map((profile) => (
                    <option key={profile.id} value={profile.id}>
                      {profile.label}
                    </option>
                  ))}
                </select>
              </label>
              <p
                className="text-[11px] text-muted-foreground"
                data-testid="value-dia-d-sim-study-policy-note"
              >
                {STUDY_POLICY_PROFILES[studyProfileId].description} Se envía
                como política inline con enabled=true y no modifica la política
                activa ni las políticas guardadas de la cuenta.
              </p>
            </div>
          ) : null}
          {selectedPolicyDisabled ? (
            <div
              role="alert"
              className="space-y-1 rounded-md border border-amber-500/60 bg-amber-500/10 px-3 py-2 text-xs"
              data-testid="value-dia-d-sim-policy-disabled-warning"
            >
              <p className="font-semibold">
                Política seleccionada desactivada (enabled=false).
              </p>
              <p className="text-muted-foreground">
                El motor bloqueará todas las compras con{" "}
                <code className="rounded bg-muted px-1 font-mono text-[10px]">
                  portfolio_auto_policy_disabled
                </code>{" "}
                y la simulación ejecutará 0 operaciones. Elige la política de
                estudio virtual o una política guardada habilitada.
              </p>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setSavedPolicyId(STUDY_POLICY_SELECTION)}
                  data-testid="value-dia-d-sim-use-study-policy-from-warning"
                >
                  Usar política de estudio virtual
                </Button>
                <label className="flex items-center gap-1.5 text-[11px]">
                  <input
                    type="checkbox"
                    checked={confirmDisabledPolicy}
                    onChange={(event) =>
                      setConfirmDisabledPolicy(event.target.checked)
                    }
                    data-testid="value-dia-d-sim-confirm-disabled-policy"
                  />
                  <span>
                    Confirmo lanzar con la política deshabilitada (0 compras
                    esperadas)
                  </span>
                </label>
              </div>
            </div>
          ) : null}
          <div className="space-y-1">
            <label className="flex items-center gap-1.5 text-xs">
              <input
                type="checkbox"
                checked={allowSectorFallback}
                onChange={(event) =>
                  setAllowSectorFallback(event.target.checked)
                }
                data-testid="value-dia-d-sim-sector-fallback"
              />
              <span>Permitir fallback sectorial declarado</span>
            </label>
            <details
              className="text-[11px] text-muted-foreground"
              data-testid="value-dia-d-sim-sector-fallback-details"
            >
              <summary className="cursor-pointer select-none">
                Detalles del fallback sectorial
              </summary>
              <p className="mt-1">
                Desmarcado por defecto: el estudio certificable exige
                observación de sector ≤ DÍA-D y falla cerrado si falta. Si lo
                marcas y no hay observación ≤ DÍA-D, usa la última disponible y
                marca el hueco{" "}
                <code className="rounded bg-muted px-1 font-mono text-[10px]">
                  pit_sector_missing_as_of_fallback
                </code>{" "}
                en el resultado (no fabrica historial PIT; la liquidez sigue
                siendo ≤ DÍA-D). Un run con fallback no certifica.
              </p>
            </details>
          </div>
          {defaultDiaDNote && !usingDefaultDiaD ? (
            <p
              className="text-[11px] text-muted-foreground"
              data-testid="value-dia-d-sim-dia-d-origin"
            >
              {defaultDiaDNote}
            </p>
          ) : null}
          {usingDefaultDiaD ? (
            <p
              className="text-[11px] text-muted-foreground"
              data-testid="value-dia-d-sim-default-date-note"
            >
              Sin fecha de referencia del ciclo o de la posición: se usa el
              horizonte de estudio de {FALLBACK_DIA_D_YEARS} años ({initialDiaD}
              ). El recorte real lo declara el servidor (solicitado vs
              simulado).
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
              no significa que no existan: se puede lanzar con la política
              activa.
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
                Walk-forward: catálogo actual evaluado históricamente (por
                defecto)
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
                Contrafactual: reglas de hoy hacia atrás
              </label>
            </div>
          </fieldset>
          <div
            className={cn(
              "space-y-1 rounded-md border px-3 py-2 text-xs",
              preflightError || preflightBlocked
                ? "border-red-600/50 bg-red-600/5"
                : !preflightReady
                  ? "border-amber-600/40 bg-amber-500/5"
                  : "border-border/70 bg-background/60",
            )}
            data-testid="value-dia-d-sim-preflight"
            data-ok={
              preflightReady ? "true" : preflightBlocked ? "false" : "unknown"
            }
            data-ready={preflightReady ? "true" : "false"}
          >
            <p className="font-semibold">
              Preflight PIT:{" "}
              {preflightError
                ? "no se pudo verificar · lanzamiento bloqueado"
                : preflightLoading
                  ? "consultando cobertura… (lanzamiento bloqueado)"
                  : preflightReady
                    ? "listo para lanzar"
                    : preflightBlocked
                      ? "Sin dato todavía · lanzamiento bloqueado"
                      : "no consultado · lanzamiento bloqueado"}
            </p>
            {preflightError ? (
              <p
                role="alert"
                className="text-[11px] text-destructive"
                data-testid="value-dia-d-sim-preflight-error"
              >
                No se pudo consultar el preflight PIT: {preflightError}
              </p>
            ) : null}
            {earliestCertifiable ? (
              <p
                className="font-mono text-[11px] text-muted-foreground"
                data-testid="value-dia-d-sim-preflight-earliest"
              >
                Fecha mínima certificable: {earliestCertifiable}
              </p>
            ) : null}
            {preflightRow ? (
              <p
                className="text-[11px] text-muted-foreground"
                data-testid="value-dia-d-sim-preflight-detail"
              >
                Sector: {preflightRow.sector ?? SIM_WALK_GAP}
                {preflightRow.sectorAsOf
                  ? ` (asOf ${preflightRow.sectorAsOf})`
                  : ""}{" "}
                · FA PIT: {preflightRow.faPitStatus ?? SIM_WALK_GAP}
                {preflightRow.faFirstAvailableAt
                  ? ` (desde ${preflightRow.faFirstAvailableAt})`
                  : ""}
              </p>
            ) : null}
            {preflightBlocked && preflightMessages.length > 0 ? (
              <ul
                className="list-disc space-y-0.5 pl-4 text-[11px] text-destructive"
                data-testid="value-dia-d-sim-preflight-messages"
              >
                {preflightMessages.map((message) => (
                  <li key={message}>{message}</li>
                ))}
              </ul>
            ) : null}
            {preflightWarnings.length > 0 ? (
              <ul
                className="list-disc space-y-0.5 pl-4 text-[11px] text-amber-700 dark:text-amber-300"
                data-testid="value-dia-d-sim-preflight-warnings"
              >
                {preflightWarnings.map((message) => (
                  <li key={message}>{message}</li>
                ))}
              </ul>
            ) : null}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="submit"
              size="sm"
              disabled={
                !accountId ||
                createM.isPending ||
                launchBlocked ||
                (selectedPolicyDisabled && !confirmDisabledPolicy)
              }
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
            {launchBlocked ? (
              <span
                className="text-xs text-destructive"
                data-testid="value-dia-d-sim-preflight-blocked"
              >
                {preflightError
                  ? "Lanzamiento bloqueado: no se pudo verificar el preflight PIT."
                  : preflightLoading
                    ? "Lanzamiento bloqueado mientras se consulta el preflight PIT."
                    : preflightBlocked
                      ? "Sin dato todavía: corrige el preflight PIT para poder lanzar."
                      : !preflightReady
                        ? "Sin dato todavía: el preflight PIT no está consultado."
                        : workerQ.isLoading
                          ? "Lanzamiento bloqueado mientras se consulta el worker DIA-D."
                          : (workerStatus?.message ??
                            "Lanzamiento bloqueado: el worker DIA-D no puede procesar el run.")}
              </span>
            ) : null}
            {selectedPolicyDisabled && !confirmDisabledPolicy ? (
              <span
                className="text-xs text-amber-700 dark:text-amber-300"
                data-testid="value-dia-d-sim-policy-disabled-blocked"
              >
                Lanzamiento bloqueado: confirma la política deshabilitada o
                elige la política de estudio virtual.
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
      ) : null}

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
          {!active ? (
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
            </div>
          ) : null}
          {run.status === "queued" ? (
            <div
              className="space-y-1 rounded-md border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-xs"
              data-testid={
                workerReady
                  ? "value-dia-d-sim-queued-waiting"
                  : "value-dia-d-sim-worker-off"
              }
            >
              <p className="font-semibold">
                En cola: esperando al motor de simulación.
              </p>
              <p className="text-muted-foreground">
                {workerReady ? (
                  SIM_WALK_QUEUED_WAITING
                ) : (
                  <>
                    {SIM_WALK_WORKER_OFF} En local, copia{" "}
                    <code className="rounded bg-muted px-1 font-mono text-[10px]">
                      DIA_D_SIM_RUN_WORKER_ENABLED=true
                    </code>{" "}
                    desde{" "}
                    <code className="rounded bg-muted px-1">.env.example</code>{" "}
                    a tu <code className="rounded bg-muted px-1">.env</code> y
                    reinicia la API.
                  </>
                )}
              </p>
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
          {completed &&
          result.windowFallback?.limited &&
          rangeFallbackWarning ? (
            <div
              role="note"
              className="space-y-1 rounded-md border border-amber-500/60 bg-amber-500/10 px-3 py-2 text-xs"
              data-testid="value-dia-d-sim-range-fallback-warning"
              data-requested-t0={requestedWindow.t0}
              data-requested-t1={requestedWindow.t1}
              data-effective-t0={effectiveWindowForDisplay.t0}
              data-effective-t1={effectiveWindowForDisplay.t1}
            >
              <p className="font-semibold">
                Rango solicitado limitado al máximo de datos disponible.
              </p>
              <p className="text-muted-foreground">{rangeFallbackWarning}</p>
            </div>
          ) : null}
          {completed && result.truncated ? (
            <div
              role="note"
              className="space-y-1 rounded-md border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-xs"
              data-testid="value-dia-d-sim-truncated-warning"
            >
              <p className="font-semibold">
                Simulación truncada por el tope de días de trading.
              </p>
              <p className="text-muted-foreground">
                La curva diaria se cortó en el límite configurado; no cubre todo
                el rango disponible. Revisa el rango efectivo y los huecos
                declarados.
              </p>
            </div>
          ) : null}
          {completed && resultPolicyDisabledZeroFills ? (
            <div
              role="note"
              className="space-y-1 rounded-md border border-amber-500/60 bg-amber-500/10 px-3 py-2 text-xs"
              data-testid="value-dia-d-sim-policy-disabled-zero-fills"
            >
              <p className="font-semibold">
                0 operaciones porque la política estaba desactivada.
              </p>
              <p className="text-muted-foreground">
                El run congeló una política con enabled=false; el motor bloqueó
                las compras con{" "}
                <code className="rounded bg-muted px-1 font-mono text-[10px]">
                  portfolio_auto_policy_disabled
                </code>
                . Lanza de nuevo con la política de estudio virtual o con una
                política habilitada para que el valor opere.
              </p>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => setSavedPolicyId(STUDY_POLICY_SELECTION)}
                data-testid="value-dia-d-sim-use-study-policy-result"
              >
                Usar política de estudio virtual
              </Button>
            </div>
          ) : null}
          {completed && sectorFallbackGap ? (
            <div
              role="note"
              className="space-y-1 rounded-md border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-xs"
              data-testid="value-dia-d-sim-sector-fallback-warning"
            >
              <p className="font-semibold">
                Hueco PIT declarado: sector sin observación ≤ DÍA-D.
              </p>
              <p className="text-muted-foreground">
                No había observación sectorial con fecha ≤ {runDiaD ?? diaD}. Se
                usó la última disponible
                {sectorAsOfDates.length > 0
                  ? ` (sectorAsOf: ${sectorAsOfDates.join(", ")})`
                  : ""}
                . El resto del contexto (liquidez) sigue siendo PIT ≤ DÍA-D y el
                hueco queda registrado en declaredGaps.
              </p>
            </div>
          ) : null}
          {completed && symbolMismatchGap ? (
            <div
              role="note"
              className="space-y-1 rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs"
              data-testid="value-dia-d-sim-symbol-mismatch-warning"
            >
              <p className="font-semibold">
                Aviso de identidad: el ticker solicitado no coincidía con el
                símbolo canónico del instrumento.
              </p>
              <p className="text-muted-foreground">
                La simulación usa la identidad canónica del instrumento
                seleccionado y declara el hueco
                <code className="ml-1 rounded bg-muted px-1 font-mono text-[10px]">
                  pit_instrument_symbol_mismatch
                </code>
                .
              </p>
            </div>
          ) : null}
          {completed ? (
            isPage && instrumentId && evidenceRunId ? (
              <ValueDiaDReplayMovie
                runId={evidenceRunId}
                symbol={evidenceSymbol}
                instrumentId={instrumentId}
                result={result}
                initialCapital={initialCapitalOf(run)}
                renderDayCard={(row, prev) => (
                  <ValueDiaDDayCard row={row} prevRow={prev} />
                )}
                renderSummary={(finalRow) => (
                  <ValueDiaDSummary
                    result={result}
                    finalRow={finalRow}
                    curve={result.dailyCurve}
                    totalFills={result.dailyCurve.reduce(
                      (count, dayRow) => count + dayRow.fills.length,
                      0,
                    )}
                    today={runToday}
                    symbol={evidenceSymbol}
                    diaD={runDiaD}
                    runId={evidenceRunId}
                  />
                )}
                fallback={
                  <ValueDiaDMovie
                    curve={result.dailyCurve}
                    today={runToday}
                    result={result}
                    symbol={evidenceSymbol}
                    diaD={runDiaD}
                    runId={evidenceRunId}
                  />
                }
              />
            ) : (
              <ValueDiaDMovie
                curve={result.dailyCurve}
                today={runToday}
                result={result}
                symbol={evidenceSymbol}
                diaD={runDiaD}
                runId={evidenceRunId}
                syncSession={isPage}
                showSummary={isPage}
              />
            )
          ) : null}
          {completed && isPage ? (
            <ValueDiaDFeedbackPanel
              verdict={verdict}
              simActions={simFeedbackActions}
              symbol={evidenceSymbol}
              instrumentId={instrumentId}
              runId={evidenceRunId}
              diaD={runDiaD}
              today={runToday}
              journal={result.feedbackJournal}
              feedbackApplied={result.feedbackApplied}
              openPositionRecommendation={result.openPositionRecommendation}
              declaredGaps={result.declaredGaps}
              onSaveEvidence={instrumentId ? saveEvidence : null}
            />
          ) : null}
          {completed && !isPage ? (
            <div
              className="space-y-2"
              data-testid="value-dia-d-sim-card-verdict"
              data-verdict={verdict.verdict}
            >
              <div className="rounded-md border border-border bg-card px-3 py-2 text-xs">
                <p className="font-semibold">
                  Veredicto: {VALUE_VERDICT_COPY[verdict.verdict].title}
                </p>
                <p className="text-[11px] text-muted-foreground">
                  {VALUE_VERDICT_REASON_COPY[verdict.reason] ?? verdict.reason}
                  {verdict.proposedActions.length > 0
                    ? ` · ${verdict.proposedActions.length} acción(es) propuesta(s) para aplicar en pantalla completa`
                    : " · sin acciones propuestas"}
                  .
                </p>
              </div>
              {result.dailyCurve.length > 0 ? (
                <ValueDiaDSummary
                  result={result}
                  finalRow={result.dailyCurve[result.dailyCurve.length - 1]!}
                  curve={result.dailyCurve}
                  totalFills={result.dailyCurve.reduce(
                    (count, dayRow) => count + dayRow.fills.length,
                    0,
                  )}
                  today={runToday}
                  symbol={evidenceSymbol}
                  diaD={runDiaD}
                  runId={evidenceRunId}
                />
              ) : null}
              <p
                className="text-[11px] text-muted-foreground"
                data-testid="value-dia-d-sim-verdict-hint"
              >
                Abre el viaje en el tiempo a pantalla completa para ver la
                película de velas y aplicar la realimentación.
              </p>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

function initialCapitalOf(run: DiaDSimRunDto | null): number | null {
  const payload = run ? asRecord(run.payload) : null;
  const raw = payload?.initialCapital;
  return typeof raw === "number" && Number.isFinite(raw) ? raw : null;
}

function parseTimestampMs(raw: string | null | undefined): number | null {
  if (!raw) return null;
  const parsed = Date.parse(raw);
  return Number.isFinite(parsed) ? parsed : null;
}

function formatElapsedClock(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const mm = String(minutes).padStart(2, "0");
  const ss = String(seconds).padStart(2, "0");
  return hours > 0 ? `${hours}:${mm}:${ss}` : `${mm}:${ss}`;
}

function ValueDiaDRunProgress({
  status,
  diaD,
  today,
  day,
  used,
  total,
  progressLabel,
  startedAt,
  createdAt,
  cancelPending,
  onCancel,
  pollPaused,
  onResumePoll,
}: {
  status: string;
  diaD: string;
  today: string;
  day: string | null;
  used: number | null;
  total: number | null;
  progressLabel: string;
  startedAt: string | null;
  createdAt: string | null;
  cancelPending: boolean;
  onCancel: () => void;
  pollPaused: boolean;
  onResumePoll: () => void;
}) {
  const running = status === "running";
  const queued = status === "queued";
  const pct = progressPct(used, total);
  const indeterminate = running && pct == null;
  const timeBaseMs = parseTimestampMs(
    running ? startedAt : queued ? createdAt : null,
  );
  const [clockNow, setClockNow] = useState(() => Date.now());

  useEffect(() => {
    if (timeBaseMs == null) return;
    setClockNow(Date.now());
    const id = window.setInterval(() => setClockNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [timeBaseMs]);

  const elapsed =
    timeBaseMs != null ? formatElapsedClock(clockNow - timeBaseMs) : null;

  return (
    <div
      role="status"
      aria-live="polite"
      aria-busy="true"
      className={cn(
        "space-y-2 rounded-md border px-3 py-2.5 text-xs",
        queued
          ? "border-amber-500/50 bg-amber-500/10"
          : "border-red-600/40 bg-red-600/5",
      )}
      data-testid="value-dia-d-sim-progress-bar"
      data-status={status}
      data-indeterminate={indeterminate ? "true" : undefined}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex min-w-0 items-center gap-1.5 font-semibold">
          <Clock
            className={cn(
              "h-4 w-4 shrink-0",
              running
                ? "animate-pulse text-red-600 dark:text-red-300"
                : "text-amber-700 dark:text-amber-300",
            )}
            aria-hidden
          />
          <span>
            {running
              ? `Simulando ${day ?? diaD}… la APP está operando día a día`
              : queued
                ? "En cola: esperando turno de simulación"
                : "Preparando el viaje al DÍA-D…"}
          </span>
        </p>
        <div className="flex shrink-0 items-center gap-1.5">
          {elapsed ? (
            <span
              className={cn(
                "rounded px-1.5 py-0.5 font-mono text-[10px] tabular-nums",
                queued
                  ? "bg-amber-500/15 text-amber-800 dark:text-amber-200"
                  : "bg-red-600/10 text-red-700 dark:text-red-300",
              )}
              data-testid="value-dia-d-sim-elapsed"
              title={
                running ? "Tiempo desde que arrancó el run" : "Tiempo en cola"
              }
            >
              {running ? "En curso" : "En cola"} · {elapsed}
            </span>
          ) : null}
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={onCancel}
            disabled={cancelPending}
            data-testid="value-dia-d-sim-cancel"
          >
            {cancelPending ? "Cancelando…" : "Cancelar"}
          </Button>
        </div>
      </div>

      <div
        className={cn(
          "relative h-2 overflow-hidden rounded-full",
          queued ? "bg-amber-950/15 dark:bg-amber-100/15" : "bg-muted",
        )}
        role="progressbar"
        aria-label="Progreso de la simulación"
        aria-valuemin={0}
        aria-valuemax={100}
        {...(indeterminate
          ? { "aria-valuetext": "Sin dato de avance todavía" }
          : { "aria-valuenow": pct ?? 0 })}
      >
        {indeterminate ? (
          <div className="dia-d-progress-indeterminate absolute inset-y-0 w-1/3 rounded-full bg-red-600" />
        ) : (
          <div
            className={cn(
              "absolute inset-y-0 left-0 rounded-full transition-[width] duration-500",
              queued ? "bg-amber-500" : "bg-red-600",
            )}
            style={{ width: `${pct ?? 0}%` }}
          />
        )}
      </div>

      <div className="flex flex-wrap justify-between gap-x-3 gap-y-0.5 font-mono text-[10px] text-muted-foreground">
        <span>DÍA-D {diaD}</span>
        <span>
          {used != null && total != null ? `${used}/${total} días` : "—"}
          {pct != null
            ? ` · ${pct}%`
            : indeterminate
              ? " · sin avance declarado"
              : ""}
        </span>
        <span>HOY {today}</span>
      </div>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-muted-foreground">
        <span data-testid="value-dia-d-sim-status">
          Estado: {statusLabel(status)}
        </span>
        <span data-testid="value-dia-d-sim-progress">
          Progreso: {progressLabel}
        </span>
      </div>

      {pollPaused ? (
        <div
          className="flex flex-wrap items-center gap-2 border-t border-border/60 pt-2 text-xs"
          data-testid="value-dia-d-sim-poll-paused"
        >
          <span className="text-muted-foreground">
            {queued
              ? SIM_WALK_POLL_PAUSED_QUEUED
              : "Se ha dejado de refrescar el run en curso. Pulsa Reanudar para volver a consultar."}
          </span>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={onResumePoll}
            data-testid="value-dia-d-sim-poll-resume"
          >
            Reanudar
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function ValueDiaDMovie({
  curve,
  today,
  result,
  symbol,
  diaD,
  runId,
  syncSession = false,
  showSummary = true,
}: {
  curve: SimWalkDailyRow[];
  today: string;
  result: SimWalkResultView;
  symbol: string;
  diaD: string | null;
  runId: string | null;
  syncSession?: boolean;
  showSummary?: boolean;
}) {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const indexRef = useRef(0);
  const updateSession = useValueDiaDSessionStore((s) => s.update);

  useEffect(() => {
    if (!syncSession || curve.length === 0) return;
    const clampedIndex = Math.min(index, curve.length - 1);
    updateSession({
      cursorDay: curve[clampedIndex]?.day ?? null,
      cursorIndex: clampedIndex,
      totalDays: curve.length,
    });
  }, [syncSession, index, curve, updateSession]);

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
  const prevRow = clamped > 0 ? (curve[clamped - 1] ?? null) : null;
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

      <ValueDiaDDayCard row={row} prevRow={prevRow} />

      {showSummary && atEnd ? (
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

function ValueDiaDDayCard({
  row,
  prevRow,
}: {
  row: SimWalkDailyRow;
  prevRow: SimWalkDailyRow | null;
}) {
  const changePct =
    prevRow &&
    prevRow.equity != null &&
    prevRow.equity !== 0 &&
    row.equity != null
      ? ((row.equity - prevRow.equity) / prevRow.equity) * 100
      : null;
  const positionEntries = Object.entries(row.positions);
  return (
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
        <span className="font-mono" data-testid="value-dia-d-sim-exit-reasons">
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
        <span className="font-mono" data-testid="value-dia-d-sim-queued-fills">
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
        <span className="text-muted-foreground">Cupo gastado día/semana: </span>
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
  const rangeFallbackWarning = formatWindowFallbackWarning(result);

  const exportEvidence = () => {
    try {
      if (
        typeof Blob === "undefined" ||
        typeof URL === "undefined" ||
        typeof URL.createObjectURL !== "function"
      ) {
        return;
      }
      const experimentLabel = studyExperimentLabel(result.studyExperiment);
      const payload = {
        kind: "value_dia_d_sim_evidence",
        readOnly: true,
        virtualMoney: true,
        activationAllowed: false,
        runId: runId ?? null,
        symbol,
        diaD: diaD ?? null,
        today,
        studyExperiment: result.studyExperiment ?? null,
        studyExperimentLabel: experimentLabel,
        requestedWindow: result.requestedWindow,
        effectiveWindow: result.effectiveWindow,
        windowFallback: result.windowFallback,
        qualityGate: result.qualityGate ?? null,
        declaredGaps: result.declaredGaps,
        feedbackApplied: result.feedbackApplied ?? null,
        openPositionRecommendation: result.openPositionRecommendation ?? null,
        run: {
          dailyCurve: curve,
          metrics: result.metrics,
          strategyIdentity: result.strategyIdentity,
          policyIdentity: result.policyIdentity,
          declaredGaps: result.declaredGaps,
          warnings: [
            ...(rangeFallbackWarning ? [rangeFallbackWarning] : []),
            ...(result.truncated
              ? [
                  "La simulación se truncó por el tope de días de trading; no cubre todo el rango disponible.",
                ]
              : []),
          ],
          honestyLabel: result.honestyLabel,
          studyExperiment: result.studyExperiment ?? null,
          studyExperimentLabel: experimentLabel,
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
          <dt className="text-muted-foreground">Experimento</dt>
          <dd data-testid="value-dia-d-sim-summary-experiment">
            {studyExperimentLabel(result.studyExperiment)}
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
            {result.honestyLabel ?? SIM_WALK_GAP}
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
            : result.declaredGaps
                .map((gap) => {
                  const readable = pitGapCopy(gap);
                  return readable === gap ? gap : `${readable} (${gap})`;
                })
                .join(" · ")}
        </p>
        <p
          className="text-[10px]"
          data-testid="value-dia-d-sim-study-experiment"
        >
          Experimento: {studyExperimentLabel(result.studyExperiment)}
          {result.studyExperiment ? ` (${result.studyExperiment})` : ""}
          {result.priceBasis ? ` · precios ${result.priceBasis}` : ""}
          {result.faVetoDays != null
            ? ` · días con veto FA ${result.faVetoDays}`
            : ""}
        </p>
        <p
          className="font-mono text-[10px] whitespace-pre-wrap"
          data-testid="value-dia-d-sim-quality-gate"
        >
          Gate de calidad: {fmtJsonOrGap(result.qualityGate ?? null)}
        </p>
        <p
          className="font-mono text-[10px] whitespace-pre-wrap"
          data-testid="value-dia-d-sim-study-funnel"
        >
          Embudo / TOP-3: {fmtJsonOrGap(result.studyFunnel ?? null)}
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

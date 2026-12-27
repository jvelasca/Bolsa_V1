/**
 * Ficha de análisis técnico: dirección, porcentajes, umbral, objetivos y estado.
 * Proyecta el artefacto del servidor. No calcula indicadores ni envía órdenes.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { formatNumberWith } from "@/lib/format";
import { cn } from "@/lib/utils";

function fixed2(value: number): string {
  return formatNumberWith(value, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

type Level = { price: number; method: string; family: string } | null;

type Vote = {
  key: string;
  label: string;
  value: number | null;
  vote: string | null;
  gap: string | null;
};

type ScorecardSegment = {
  key?: string;
  n?: number;
  closedOperable?: number;
  targetHit?: number;
  thresholdHeld?: number;
  invalidated?: number;
  hitRate?: number | null;
  referenceExpectancyR?: number | null;
  overlappingClosedOperable?: number;
  nonOverlappingEpisodes?: number;
  episodeHitRate?: number | null;
  engineVersion?: string | null;
  profileId?: string | null;
  instrumentId?: string | null;
  timeframe?: string | null;
  month?: string | null;
  year?: string | null;
  mixedEngineVersions?: boolean;
};

export type ProfileVersionSummary = {
  id?: string;
  versionId?: string;
  version?: number;
  parentVersionId?: string | null;
  engineVersion?: string | null;
  indicatorPack?: string | null;
  thresholds?: { bullishMinPct?: number; bearishMaxPct?: number };
  parameterHash?: string | null;
  sourceProposalId?: string | null;
  sourceHypothesisId?: string | null;
  sourceExperimentId?: string | null;
  sourceCorpusId?: string | null;
  activationReason?: string | null;
  createdAt?: string | null;
};

export type LearningOverview = {
  corpusKind?: string;
  liveSeparate?: boolean;
  corpora?: number;
  hypotheses?: number;
  experiments?: number;
  awaitingAck?: number;
  holdoutAccesses?: number;
  decisions?: {
    CONFIRMADA?: number;
    REFUTADA?: number;
    INCONCLUSA?: number;
  };
  proposals?: {
    hypothesisId?: string;
    family?: string;
    status?: string;
    preregistrationHash?: string | null;
    observedPattern?: string | null;
    proposedChange?: Record<string, unknown> | string | null;
  }[];
  recentExperiments?: {
    experimentId?: string;
    hypothesisId?: string;
    hypothesisFamily?: string;
    status?: string;
    decision?: string | null;
    gates?: Record<string, unknown> | null;
    reasons?: string[];
    ackEligible?: boolean;
    requiresHumanAck?: boolean;
    artifactHash?: string | null;
    holdoutAccessed?: boolean;
    holdoutAccessedOnce?: boolean;
    integratesAutomatically?: boolean;
    activationAllowed?: boolean;
  }[];
  activationAllowed?: boolean;
};

type FundamentalPitPayload = {
  contract?: string;
  schemaVersion?: string;
  asOf?: string;
  status?: string;
  usableForScoring?: boolean;
  guard?: {
    guard?: string;
    mode?: string;
    consumable?: boolean;
    blockingReasons?: string[];
  } | null;
  consumable?: boolean;
  requestedMode?: string;
  contractHash?: string | null;
  contractHashValid?: boolean;
  completeness?: {
    level?: string;
    complete?: boolean;
    usableForScoring?: boolean;
    missingEssentialFields?: string[];
    auxiliaryFieldsMissing?: string[];
    coverage?: number | null;
    confidence?: string | null;
  } | null;
  provenance?: {
    statementPackSchema?: string | null;
    capturedAt?: string | null;
    sourceVersion?: string | null;
    statementAvailableAt?: string | null;
    pointInTime?: string | null;
    excludedStatementRows?: number | null;
    publications?: unknown[];
  } | null;
  gaps?: string[];
  separateFromTechnicalEngine?: boolean;
  independentOfNewsChannel?: boolean;
};

type ScorecardSegmented = {
  scorecardVersion?: string;
  n?: number;
  closedOperable?: number;
  overlappingClosedOperable?: number;
  nonOverlappingEpisodes?: number;
  episodeHitRate?: number | null;
  mixedEngineVersions?: boolean;
  overlap?: {
    closedOperable?: number;
    overlappingClosedOperable?: number;
    nonOverlappingEpisodes?: number;
    episodeHitRate?: number | null;
    independentObservations?: boolean;
    rule?: string;
    note?: string;
  } | null;
  byEngineVersion?: Record<string, ScorecardSegment>;
  byProfile?: Record<string, ScorecardSegment>;
  byInstrument?: Record<string, ScorecardSegment>;
  byTimeframe?: Record<string, ScorecardSegment>;
  byMonth?: Record<string, ScorecardSegment>;
  byYear?: Record<string, ScorecardSegment>;
  note?: string;
};

export type TechnicalAnalysisPayload = {
  id: string;
  status: string;
  publication?: {
    measured?: boolean;
    direction?: string | null;
    mediasMovilesPct?: number | null;
    indicadoresTecnicosPct?: number | null;
    statusLabel?: string | null;
    referenceClose?: number | null;
    profileId?: string | null;
    profileVersion?: number | null;
    invalidation?: Level;
    target1?: Level;
    target2?: Level;
    rewardRiskR?: number | null;
    closeTarget?: boolean;
    maVotes?: Vote[];
    indicatorVotes?: Vote[];
    priceMaRatios?: { key: string; label: string; value: number | null }[];
    gaps?: string[];
    percentDenominator?: string | null;
  } | null;
  outcome?: { evidence?: string | null; target2Hit?: boolean | null } | null;
  fundamentalPit?: FundamentalPitPayload | null;
  activeProfile?: ProfileVersionSummary | null;
  news?: {
    method?: string | null;
    stance?: string | null;
    summary?: string | null;
    gap?: string | null;
    items?: { title: string; source?: string }[];
  } | null;
  improvement?: {
    id: string;
    status: string;
    payload?: {
      reasons?: string[];
      baseline?: {
        hitRate?: number | null;
        referenceExpectancyR?: number | null;
      };
      candidate?: {
        hitRate?: number | null;
        referenceExpectancyR?: number | null;
      };
    };
  } | null;
  scorecard?: {
    closedOperable?: number;
    inProgress?: number;
    targetHit?: number;
    thresholdHeld?: number;
    thresholdPierced?: number;
    invalidated?: number;
    inconclusive?: number;
    hitRate?: number | null;
    referenceExpectancyR?: number | null;
    inconclusiveAdverse?: {
      n?: number;
      assumedR?: number;
      meanR?: number | null;
      aggregateR?: number | null;
      cardIds?: string[];
      label?: string;
      rule?: string;
    } | null;
    note?: string;
  } | null;
  scorecardSegmented?: ScorecardSegmented | null;
};

const STATUS_LABEL: Record<string, string> = {
  in_progress: "EN CURSO",
  target_hit: "OBJETIVO ALCANZADO",
  threshold_held: "UMBRAL CONSERVADO",
  threshold_pierced: "UMBRAL PERFORADO",
  inconclusive: "INCONCLUSIVE",
  neutral: "NEUTRO",
  no_target: "SIN OBJETIVO",
  no_invalidation: "SIN UMBRAL DE INVALIDACIÓN",
  invalidated: "INVALIDADO",
  unmeasured: "SIN ANÁLISIS",
};

const DIRECTION_LABEL: Record<string, string> = {
  bullish: "Alcista",
  bearish: "Bajista",
  neutral: "Neutro",
};

const VOTE_LABEL: Record<string, string> = {
  bullish: "alcista",
  bearish: "bajista",
  neutral: "neutro",
};

type TechnicalPublication = NonNullable<
  TechnicalAnalysisPayload["publication"]
>;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isPublication(value: unknown): value is TechnicalPublication {
  return isRecord(value);
}

function pct(value: number | null | undefined): string {
  return value == null ? "Sin dato todavía" : `${value.toFixed(1)} %`;
}

function price(level: Level | undefined): string {
  if (level == null) return "Sin dato todavía";
  return `${fixed2(level.price)} · ${level.method} · ${level.family}`;
}

function segmentRate(segment: ScorecardSegment): string {
  if (segment.mixedEngineVersions) return "sin tasa agregada (mezcla motores)";
  if (!segment.closedOperable || segment.hitRate == null) {
    return "Sin fichas cerradas todavía";
  }
  const rate = `${(segment.hitRate * 100).toFixed(1)} %`;
  const episodes =
    segment.nonOverlappingEpisodes == null
      ? ""
      : ` · episodios ${segment.nonOverlappingEpisodes}`;
  return `${rate} · N ${segment.closedOperable}${episodes}`;
}

function segmentLabel(segment: ScorecardSegment): string {
  return (
    segment.profileId ??
    segment.instrumentId ??
    segment.month ??
    segment.year ??
    segment.key ??
    "segmento"
  );
}

function SegmentList({
  title,
  buckets,
  testId,
}: {
  title: string;
  buckets?: Record<string, ScorecardSegment>;
  testId: string;
}) {
  const entries = Object.entries(buckets ?? {});
  if (entries.length === 0) return null;
  return (
    <p className="text-muted-foreground" data-testid={testId}>
      {title}:{" "}
      {entries.map(([key, segment], index) => (
        <span key={key}>
          {index > 0 ? " · " : ""}
          {segmentLabel(segment)}: {segmentRate(segment)}
        </span>
      ))}
    </p>
  );
}

function VoteList({ title, votes }: { title: string; votes: Vote[] }) {
  if (votes.length === 0) return null;
  return (
    <details className="text-[10px]">
      <summary className="cursor-pointer text-muted-foreground">
        {title}
      </summary>
      <ul className="mt-0.5 space-y-0.5">
        {votes.map((vote) => (
          <li key={vote.key}>
            {vote.label}:{" "}
            {vote.value == null ? "Sin dato todavía" : fixed2(vote.value)}
            {" · "}
            {vote.vote
              ? (VOTE_LABEL[vote.vote] ?? vote.vote)
              : (vote.gap ?? "Sin dato todavía")}
          </li>
        ))}
      </ul>
    </details>
  );
}

function shortHash(value?: string | null): string {
  if (!value) return "—";
  return value.length > 12 ? `${value.slice(0, 12)}…` : value;
}

function proposedChangeLabel(
  change: Record<string, unknown> | string | null | undefined,
): string {
  if (change == null) return "Sin cambio declarado";
  if (typeof change === "string") return change;
  try {
    return JSON.stringify(change);
  } catch {
    return "Cambio declarado";
  }
}

function LearningPanel({
  overview,
  isError,
  errorMessage,
  profiles,
  ackPending,
  rollbackPending,
  onAck,
  onVeto,
  onRollback,
}: {
  overview?: LearningOverview;
  isError?: boolean;
  errorMessage?: string;
  profiles?: {
    activeVersion?: ProfileVersionSummary | null;
    versions?: ProfileVersionSummary[];
  };
  ackPending?: boolean;
  rollbackPending?: boolean;
  onAck: (experimentId: string) => void;
  onVeto: (experimentId: string) => void;
  onRollback: (fromVersionId: string, targetVersionId: string) => void;
}) {
  const recent = overview?.recentExperiments ?? [];
  const proposals = overview?.proposals ?? [];
  const activeVersion = profiles?.activeVersion;
  const decisions = overview?.decisions;
  return (
    <div
      className="space-y-1 text-[10px]"
      data-testid="technical-analysis-learning"
    >
      <p className="font-semibold">
        Aprendizaje gobernado · corpus replay separado del ledger vivo
      </p>
      {isError ? (
        <p className="text-muted-foreground">
          Panel de aprendizaje no disponible: {errorMessage ?? "error de API"}.
          La ficha técnica no se modifica.
        </p>
      ) : overview ? (
        <>
          <p className="text-muted-foreground">
            Cobertura: {overview.corpora ?? 0} corpus ·{" "}
            {overview.hypotheses ?? 0} hipótesis · {overview.experiments ?? 0}{" "}
            experimentos · hold-out accesos {overview.holdoutAccesses ?? 0} ·
            pendientes de ACK {overview.awaitingAck ?? 0}
          </p>
          <p className="text-muted-foreground">
            Dictamen: CONFIRMADA {decisions?.CONFIRMADA ?? 0} · REFUTADA{" "}
            {decisions?.REFUTADA ?? 0} · INCONCLUSA {decisions?.INCONCLUSA ?? 0}{" "}
            · liveSeparate=
            {String(overview.liveSeparate ?? true)} · activationAllowed=
            {String(overview.activationAllowed ?? false)}
          </p>
          <p className="text-muted-foreground">
            Versión de perfil activa:{" "}
            {activeVersion
              ? `v${activeVersion.version ?? "—"}${
                  activeVersion.engineVersion
                    ? ` · ${activeVersion.engineVersion}`
                    : ""
                }`
              : "sin versión promovida"}
            {activeVersion?.parentVersionId &&
            (activeVersion.id || activeVersion.versionId) ? (
              <>
                {" "}
                <button
                  type="button"
                  className="underline"
                  data-testid="technical-analysis-learning-rollback"
                  disabled={rollbackPending}
                  onClick={() =>
                    onRollback(
                      String(activeVersion.id ?? activeVersion.versionId),
                      String(activeVersion.parentVersionId),
                    )
                  }
                >
                  Revertir a versión anterior
                </button>
              </>
            ) : null}
          </p>
          {proposals.length > 0 ? (
            <div data-testid="technical-analysis-learning-proposals">
              <p className="text-muted-foreground">
                Propuestas pre-registradas
              </p>
              <ul className="space-y-0.5">
                {proposals.slice(0, 3).map((proposal) => (
                  <li key={proposal.hypothesisId ?? proposal.family}>
                    {proposal.family ?? "familia"}:{" "}
                    {typeof proposal.observedPattern === "string"
                      ? proposal.observedPattern
                      : "patrón observado"}{" "}
                    · Cambio: {proposedChangeLabel(proposal.proposedChange)} ·
                    hash {shortHash(proposal.preregistrationHash)}
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="text-muted-foreground">
              Sin propuestas pre-registradas todavía; no se fuerza una
              hipótesis.
            </p>
          )}
          <div data-testid="technical-analysis-learning-gates">
            <p className="text-muted-foreground">
              Resultado de puertas por experimento
            </p>
            {recent.length === 0 ? (
              <p className="text-muted-foreground">
                Sin experimentos registrados todavía.
              </p>
            ) : (
              <ul className="space-y-0.5">
                {recent.slice(0, 5).map((experiment) => {
                  const waiting =
                    experiment.ackEligible === true &&
                    experiment.status === "validated_awaiting_ack";
                  const reasons = experiment.reasons ?? [];
                  return (
                    <li
                      key={experiment.experimentId ?? experiment.hypothesisId}
                    >
                      {experiment.experimentId ?? "experimento"} ·{" "}
                      {experiment.hypothesisFamily ?? "familia"} ·{" "}
                      {experiment.decision ?? "sin dictamen"} (
                      {experiment.status ?? "sin estado"}) · hash{" "}
                      {shortHash(experiment.artifactHash)}
                      {reasons.length > 0 ? ` · ${reasons[0]}` : ""}
                      {waiting ? (
                        <>
                          {" "}
                          <button
                            type="button"
                            className="underline"
                            data-testid="technical-analysis-learning-ack"
                            disabled={ackPending}
                            onClick={() =>
                              onAck(String(experiment.experimentId))
                            }
                          >
                            Dar ACK humano
                          </button>{" "}
                          <button
                            type="button"
                            className="underline"
                            data-testid="technical-analysis-learning-veto"
                            disabled={ackPending}
                            onClick={() =>
                              onVeto(String(experiment.experimentId))
                            }
                          >
                            Vetar
                          </button>
                        </>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </>
      ) : (
        <p className="text-muted-foreground">Leyendo estado de aprendizaje…</p>
      )}
      <p className="text-muted-foreground">
        El ACK y el rollback solo actúan sobre experimentos validados o
        versiones promovidas. No activan AUTO, PAPER ni LIVE.
      </p>
    </div>
  );
}

function FundamentalPitBlock({
  block,
}: {
  block?: FundamentalPitPayload | null;
}) {
  if (!block) return null;
  const guard = block.guard;
  const consumable = guard?.consumable ?? block.consumable;
  const gaps = block.gaps ?? [];
  const blocking = guard?.blockingReasons ?? [];
  return (
    <div
      className="space-y-0.5 text-[10px]"
      data-testid="technical-analysis-fundamental-pit"
    >
      <p className="font-semibold">
        Análisis fundamental PIT (separado) · {block.status ?? "gap"} · asOf{" "}
        {block.asOf ?? "—"}
      </p>
      <p className="text-muted-foreground">
        Guard: {guard?.guard ?? "—"} · consumible={String(consumable ?? false)}{" "}
        · modo {guard?.mode ?? block.requestedMode ?? "—"} · hash válido=
        {String(block.contractHashValid ?? false)}
      </p>
      <p className="text-muted-foreground">
        Procedencia:{" "}
        {block.provenance?.statementPackSchema ?? "sin statementPack"} ·
        availableAt {block.provenance?.statementAvailableAt ?? "—"} ·
        pointInTime {block.provenance?.pointInTime ?? "—"} · sourceVersion{" "}
        {block.provenance?.sourceVersion ?? "—"}
      </p>
      <p className="text-muted-foreground">
        Completitud: {block.completeness?.level ?? "gap"} · coverage{" "}
        {block.completeness?.coverage == null
          ? "—"
          : block.completeness.coverage}{" "}
        · confidence {block.completeness?.confidence ?? "—"} · faltan{" "}
        {(block.completeness?.missingEssentialFields ?? []).length} esenciales
      </p>
      {gaps.length > 0 ? (
        <p className="text-muted-foreground">
          Huecos: {gaps.join(", ")}. Un hueco no se rellena ni vota.
        </p>
      ) : (
        <p className="text-muted-foreground">Sin huecos declarados.</p>
      )}
      {blocking.length > 0 ? (
        <p className="text-muted-foreground">
          Bloqueos del guard: {blocking.join("; ")}
        </p>
      ) : null}
      <p className="text-muted-foreground">
        Separado del contrato técnico y de NewsChannelV1; no altera dirección,
        umbral, objetivos, perfil ni tasa de acierto.
      </p>
    </div>
  );
}

export function TechnicalAnalysisCard({
  instrumentId,
  timeframe,
}: {
  instrumentId: string;
  timeframe: string;
}) {
  const queryClient = useQueryClient();
  const supported = timeframe === "1d" || timeframe === "1wk";
  const query = useQuery({
    queryKey: ["technical-analysis", instrumentId, timeframe],
    enabled: supported && Boolean(instrumentId),
    queryFn: () => api.getTechnicalAnalysis(instrumentId, timeframe),
  });
  const reanalyze = useMutation({
    mutationFn: () => api.getTechnicalAnalysis(instrumentId, timeframe, true),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: ["technical-analysis", instrumentId, timeframe],
      }),
  });
  const invalidateLearning = () => {
    void queryClient.invalidateQueries({
      queryKey: ["technical-analysis-learning-overview"],
    });
    void queryClient.invalidateQueries({
      queryKey: ["technical-analysis-profile-versions"],
    });
    void queryClient.invalidateQueries({
      queryKey: ["technical-analysis", instrumentId, timeframe],
    });
  };
  const decide = useMutation({
    mutationFn: (input: { id: string; action: "ack" | "veto" }) =>
      input.action === "ack"
        ? api.ackTechnicalAnalysisImprovement(input.id)
        : api.vetoTechnicalAnalysisImprovement(input.id),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: ["technical-analysis", instrumentId, timeframe],
      }),
  });
  const learningOverview = useQuery({
    queryKey: ["technical-analysis-learning-overview"],
    enabled: Boolean(instrumentId),
    retry: false,
    queryFn: () => api.getLearningOverview(),
  });
  const profileVersions = useQuery({
    queryKey: ["technical-analysis-profile-versions"],
    enabled: Boolean(instrumentId),
    retry: false,
    queryFn: () => api.listTechnicalAnalysisProfileVersions(),
  });
  const learningDecision = useMutation({
    mutationFn: (input: { id: string; action: "ack" | "veto" }) =>
      input.action === "ack"
        ? api.ackLearningExperiment(input.id)
        : api.vetoLearningExperiment(input.id),
    onSuccess: invalidateLearning,
  });
  const rollbackProfile = useMutation({
    mutationFn: (input: {
      fromVersionId: string;
      targetVersionId: string;
      reason: string;
    }) =>
      api.rollbackTechnicalAnalysisProfile(
        input.fromVersionId,
        input.targetVersionId,
        input.reason,
      ),
    onSuccess: invalidateLearning,
  });

  if (!supported) {
    return (
      <p
        className="text-[10px] text-muted-foreground"
        data-testid="technical-analysis-gap"
      >
        La ficha de análisis se publica en diario o semanal.
      </p>
    );
  }
  if (query.isLoading) {
    return (
      <p
        className="text-[10px] text-muted-foreground"
        data-testid="technical-analysis-loading"
      >
        Leyendo ficha de análisis…
      </p>
    );
  }
  if (query.isError || !query.data) {
    const message =
      query.error instanceof ApiError ? query.error.message : "No disponible";
    return (
      <p
        className="text-[10px] text-muted-foreground"
        data-testid="technical-analysis-error"
      >
        Ficha de análisis: {message}
      </p>
    );
  }

  const rawCard: unknown = query.data?.data;
  if (!isRecord(rawCard) || typeof rawCard.status !== "string") {
    return (
      <p
        className="text-[10px] text-muted-foreground"
        data-testid="technical-analysis-empty"
      >
        Ficha de análisis: la respuesta no contiene una ficha válida.
      </p>
    );
  }

  const card = rawCard as unknown as TechnicalAnalysisPayload;
  const statusLabel = STATUS_LABEL[card.status] ?? card.status;
  const scorecard = card.scorecard;
  const segmented = card.scorecardSegmented;
  const publication = card.publication;
  const profilesData = profileVersions.data?.data;
  const fallbackProfile: ProfileVersionSummary | undefined =
    card.activeProfile ??
    (publication?.profileVersion != null
      ? {
          version: publication.profileVersion,
          id: publication.profileId ?? undefined,
          versionId: publication.profileId ?? undefined,
        }
      : undefined);
  const learningErrorMessage =
    learningOverview.error instanceof ApiError
      ? learningOverview.error.message
      : learningOverview.isError
        ? "No disponible"
        : undefined;
  const learningPanel = (
    <LearningPanel
      overview={learningOverview.data?.data}
      isError={learningOverview.isError}
      errorMessage={learningErrorMessage}
      profiles={{
        activeVersion: profilesData?.activeVersion ?? fallbackProfile,
        versions: profilesData?.versions,
      }}
      ackPending={learningDecision.isPending}
      rollbackPending={rollbackProfile.isPending}
      onAck={(experimentId) =>
        learningDecision.mutate({ id: experimentId, action: "ack" })
      }
      onVeto={(experimentId) =>
        learningDecision.mutate({ id: experimentId, action: "veto" })
      }
      onRollback={(fromVersionId, targetVersionId) =>
        rollbackProfile.mutate({
          fromVersionId,
          targetVersionId,
          reason: "ui_governed_rollback",
        })
      }
    />
  );

  if (!isPublication(publication)) {
    return (
      <div className="space-y-1">
        <section
          className="space-y-1 rounded border border-border/60 bg-background/40 px-2 py-1.5"
          data-testid="technical-analysis-no-publication"
          data-status={card.status}
        >
          <p className="text-[10px] font-semibold uppercase tracking-wide">
            Ficha de análisis · {statusLabel}
          </p>
          <p className="text-[10px] text-muted-foreground">
            Esta ficha no tiene publicación técnica todavía: no se interpreta
            como análisis neutro ni como error de API.
          </p>
          <FundamentalPitBlock block={card.fundamentalPit} />
        </section>
        {learningPanel}
      </div>
    );
  }

  return (
    <section
      className="space-y-1 rounded border border-border/60 bg-background/40 px-2 py-1.5"
      data-testid="technical-analysis-card"
      data-status={card.status}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-[10px] font-semibold uppercase tracking-wide">
          Ficha de análisis · {statusLabel}
        </p>
        <button
          type="button"
          className="text-[10px] underline"
          onClick={() => reanalyze.mutate()}
          disabled={reanalyze.isPending}
        >
          Reanalizar
        </button>
      </div>
      <p className="text-[10px] text-muted-foreground">
        Ayuda a la decisión. No es una orden. El Dictamen y el plan operativo
        siguen aparte.
      </p>
      <p
        className="text-[10px] text-muted-foreground"
        data-testid="technical-analysis-horizon"
      >
        Horizonte de medición: 20 velas. Perfil:{" "}
        {(publication.profileVersion ?? card.activeProfile?.version) != null
          ? `v${publication.profileVersion ?? card.activeProfile?.version}`
          : "sin versión publicada"}
        {card.activeProfile?.engineVersion
          ? ` · ${card.activeProfile.engineVersion}`
          : ""}
        {card.activeProfile?.indicatorPack
          ? ` · ${card.activeProfile.indicatorPack}`
          : ""}
      </p>
      <dl className="grid grid-cols-2 gap-x-2 gap-y-0.5 text-[10px]">
        <dt className="text-muted-foreground">Dirección</dt>
        <dd>
          {publication.direction
            ? (DIRECTION_LABEL[publication.direction] ?? publication.direction)
            : "Sin dato todavía"}
        </dd>
        <dt className="text-muted-foreground">Medias móviles</dt>
        <dd>{pct(publication.mediasMovilesPct)}</dd>
        <dt className="text-muted-foreground">Indicadores técnicos</dt>
        <dd>{pct(publication.indicadoresTecnicosPct)}</dd>
        <dt className="text-muted-foreground">Umbral</dt>
        <dd>{price(publication.invalidation)}</dd>
        <dt className="text-muted-foreground">Objetivo 1</dt>
        <dd>{price(publication.target1)}</dd>
        <dt className="text-muted-foreground">Objetivo 2</dt>
        <dd>{price(publication.target2)}</dd>
        <dt className="text-muted-foreground">Objetivo / riesgo</dt>
        <dd>
          {publication.rewardRiskR == null
            ? "Sin dato todavía"
            : `${fixed2(publication.rewardRiskR)} R`}
          {publication.closeTarget ? " · objetivo cercano" : ""}
        </dd>
      </dl>
      {publication.percentDenominator ? (
        <p className="text-[10px] text-muted-foreground">
          Porcentajes: {publication.percentDenominator}. Un dato ausente no
          vota.
        </p>
      ) : null}
      <VoteList title="Votos de medias" votes={publication.maVotes ?? []} />
      <VoteList
        title="Votos de indicadores"
        votes={publication.indicatorVotes ?? []}
      />
      {(publication.priceMaRatios ?? []).length > 0 ? (
        <details className="text-[10px]">
          <summary className="cursor-pointer text-muted-foreground">
            Precio / media
          </summary>
          <ul className="mt-0.5 space-y-0.5">
            {(publication.priceMaRatios ?? []).map((ratio) => (
              <li key={ratio.key}>
                {ratio.label}:{" "}
                {ratio.value == null
                  ? "Sin dato todavía"
                  : ratio.value.toFixed(4)}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      {card.outcome?.evidence ? (
        <p className="text-[10px] text-muted-foreground">
          {card.outcome.evidence}
        </p>
      ) : null}
      {card.outcome?.target2Hit ? (
        <p className="text-[10px] text-muted-foreground">
          El objetivo 2 también se tocó.
        </p>
      ) : null}
      {(publication.gaps ?? []).map((gap) => (
        <p key={gap} className="text-[10px] text-muted-foreground">
          {gap}
        </p>
      ))}
      <div data-testid="technical-analysis-news">
        <p className="text-[10px] font-semibold">Noticias</p>
        {card.news?.gap ? (
          <p className="text-[10px] text-muted-foreground">{card.news.gap}</p>
        ) : (
          <p className={cn("text-[10px]")}>
            {card.news?.summary ?? "Sin dato todavía"}
            {card.news?.method ? ` · ${card.news.method}` : ""}
          </p>
        )}
        {(card.news?.items ?? []).slice(0, 3).map((item) => (
          <p key={item.title} className="text-[10px] text-muted-foreground">
            {item.title}
            {item.source ? ` · ${item.source}` : ""}
          </p>
        ))}
      </div>
      {scorecard ? (
        <div className="text-[10px]" data-testid="technical-analysis-scorecard">
          <p className="font-semibold">Tasa técnica</p>
          <p className="text-muted-foreground">
            N {scorecard.closedOperable ?? 0} · Aciertos{" "}
            {scorecard.targetHit ?? 0} · Umbral conservado{" "}
            {scorecard.thresholdHeld ?? 0} · Invalidado{" "}
            {scorecard.invalidated ?? 0} · Perforado{" "}
            {scorecard.thresholdPierced ?? 0} · Inconcluso{" "}
            {scorecard.inconclusive ?? 0}
            {scorecard.hitRate == null
              ? " · Sin fichas cerradas todavía"
              : ` · ${((scorecard.hitRate ?? 0) * 100).toFixed(1)} %`}
          </p>
          <p className="text-muted-foreground">
            Expectancy de referencia{" "}
            {scorecard.referenceExpectancyR == null
              ? "Sin dato todavía"
              : `${fixed2(scorecard.referenceExpectancyR)} R`}
            . {scorecard.note}
          </p>
          {scorecard.inconclusiveAdverse ? (
            <p
              className="text-muted-foreground"
              data-testid="technical-analysis-inconclusive-adverse"
            >
              Supuesto adverso INCONCLUSIVE: N{" "}
              {scorecard.inconclusiveAdverse.n ?? 0} · R asumido{" "}
              {fixed2(scorecard.inconclusiveAdverse.assumedR ?? -1)} R
              {scorecard.inconclusiveAdverse.meanR == null
                ? " · Sin fichas inconclusas"
                : ` · media ${fixed2(scorecard.inconclusiveAdverse.meanR)} R · agregado ${fixed2(scorecard.inconclusiveAdverse.aggregateR ?? 0)} R`}
              .{" "}
              {scorecard.inconclusiveAdverse.label ??
                "Supuesto adverso ADR-058 §10; no entra en la expectancy principal."}
            </p>
          ) : null}
        </div>
      ) : null}
      {segmented ? (
        <div
          className="text-[10px]"
          data-testid="technical-analysis-scorecard-segmented"
        >
          <p className="font-semibold">Desglose versionado</p>
          <SegmentList
            title="Motor"
            buckets={segmented.byEngineVersion}
            testId="technical-analysis-scorecard-by-engine"
          />
          <SegmentList
            title="Perfil"
            buckets={segmented.byProfile}
            testId="technical-analysis-scorecard-by-profile"
          />
          <SegmentList
            title="Periodo"
            buckets={segmented.byMonth}
            testId="technical-analysis-scorecard-by-month"
          />
          <p
            className="text-muted-foreground"
            data-testid="technical-analysis-overlap-warning"
          >
            Ventanas de 20 velas:{" "}
            {segmented.overlap?.overlappingClosedOperable ?? 0} solapadas de{" "}
            {segmented.overlap?.closedOperable ?? 0} cerradas ·{" "}
            {segmented.overlap?.nonOverlappingEpisodes ?? 0} episodios no
            solapados.
            {segmented.overlap?.independentObservations === false
              ? " N fichas no son observaciones independientes."
              : ""}
          </p>
        </div>
      ) : null}
      {card.improvement?.status === "awaiting_ack" ? (
        <div className="space-y-1" data-testid="technical-analysis-improvement">
          <p className="text-[10px] text-muted-foreground">
            Antes: acierto {card.improvement.payload?.baseline?.hitRate ?? "—"}{" "}
            · R{" "}
            {card.improvement.payload?.baseline?.referenceExpectancyR ?? "—"}.
            Después: acierto{" "}
            {card.improvement.payload?.candidate?.hitRate ?? "—"} · R{" "}
            {card.improvement.payload?.candidate?.referenceExpectancyR ?? "—"}.
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              className="text-[10px] underline"
              onClick={() =>
                decide.mutate({ id: card.improvement!.id, action: "ack" })
              }
            >
              Aceptar mejora
            </button>
            <button
              type="button"
              className="text-[10px] underline"
              onClick={() =>
                decide.mutate({ id: card.improvement!.id, action: "veto" })
              }
            >
              Vetar
            </button>
          </div>
        </div>
      ) : null}
      <FundamentalPitBlock block={card.fundamentalPit} />
      {learningPanel}
    </section>
  );
}

/**
 * P4 — «Por qué AUTO no operó»: panel de dos capas rotuladas en la sección Actividad.
 *
 * El contenedor compone las fuentes ya existentes (NO recalcula) y delega la lectura al
 * read-model puro `buildAutoNoTradeExplanation`; la vista presentacional sólo pinta el modelo.
 * Ninguna cifra se re-deriva y ningún hueco se rellena con 0: cuando una fuente no responde,
 * la capa entera se declara «Sin dato todavía».
 *
 * @see docs/engineering/auditoria-operativa-diaria-entrada-salida-dia-d-2026-10-08.md (P4)
 * @see apps/web/src/features/auto/auto-no-trade-explanation.ts
 */

import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useActiveAccount } from "@/features/accounts/use-active-account";
import { useAutoOperationalMonitor } from "@/features/auto-monitor/use-auto-operational-monitor";
import { useMesaEntriesBlocked } from "@/features/mesa/use-mesa-entries-blocked";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { AUTO_USER_TEXT } from "@/features/auto/auto-typography";
import { AutoHoldDeclarationsPanel } from "@/features/auto/auto-hold-declarations-panel";
import { autoOperacionHref } from "@/features/auto/auto-nav";
import {
  AUTO_NO_TRADE_PANEL_DESCRIPTION,
  AUTO_NO_TRADE_PANEL_TITLE,
  type AutoNoTradeStatus,
} from "@/features/auto/auto-no-trade-labels";
import {
  buildMissingDataQualityContract,
  presentQualityField,
  qualityContractSummary,
} from "@/features/auto/data-quality-contract";
import {
  buildAutoNoTradeExplanation,
  type AutoNoTradeAutoDeskFacts,
  type AutoNoTradeCycleFacts,
  type AutoNoTradeExplanationV1,
  type AutoNoTradeGateFacts,
  type AutoNoTradeLayerV1,
  type AutoNoTradeRowV1,
} from "@/features/auto/auto-no-trade-explanation";

const STATUS_DOT: Record<AutoNoTradeStatus, string> = {
  occurred: "bg-rose-500",
  not_applicable: "bg-muted-foreground/40",
  unknown: "bg-amber-500",
};

const STATUS_TONE: Record<AutoNoTradeStatus, string> = {
  occurred: "text-rose-600 dark:text-rose-400",
  not_applicable: "text-muted-foreground",
  unknown: "text-amber-600 dark:text-amber-400",
};

/** Fecha local `YYYY-MM-DD` (sin desplazamiento de zona). */
function todayIso(date = new Date()): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

type QualityCycleLike = {
  result?: { closedAt?: string | null } | null;
  steps?: readonly { at?: string | null }[] | null;
  decision?: { dataQuality?: unknown } | null;
};

function cycleTouchesDay(cycle: QualityCycleLike, day: string): boolean {
  const stamps: Array<string | null | undefined> = [
    cycle.result?.closedAt,
    ...(cycle.steps ?? []).map((step) => step.at ?? null),
  ];
  return stamps.some(
    (stamp) => typeof stamp === "string" && stamp.startsWith(day),
  );
}

/**
 * A-02/A-09 — extrae el contrato de la decisión durable que respalda la
 * explicación del día. Si no hay decisión/contrato, construye el contrato
 * fail-closed explícito (nunca deja la UI en «Sin contrato de calidad»).
 * Un contrato presente pero manipulado se pasa tal cual para que la validación
 * TS lo rechace como `invalid_contract` (no se silencia).
 */
export function resolveAutoNoTradeDataQuality(
  cycles: readonly QualityCycleLike[] | null | undefined,
  day: string | null,
): unknown {
  const relevant = (cycles ?? []).filter(
    (cycle) => day === null || cycleTouchesDay(cycle, day),
  );
  for (const cycle of relevant) {
    const quality = cycle.decision?.dataQuality;
    if (quality !== undefined && quality !== null) return quality;
  }
  return buildMissingDataQualityContract({
    source: "auto_no_trade_panel",
    reason: "decision_quality_missing",
  });
}

function EvidenceList({ row }: { row: AutoNoTradeRowV1 }) {
  if (row.evidence.length === 0) return null;
  return (
    <ul className="space-y-0.5">
      {row.evidence.map((item, index) => (
        <li
          key={`${row.id}-${index}`}
          className="text-xs text-muted-foreground"
          data-testid="auto-no-trade-evidence"
        >
          {item.label}
          {item.ref ? (
            <>
              {" "}
              <Link
                to={autoOperacionHref(item.ref)}
                className="underline hover:text-primary"
                data-testid="auto-no-trade-evidence-link"
              >
                Ver operación
              </Link>
            </>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

function LayerSection({ layer }: { layer: AutoNoTradeLayerV1 }) {
  return (
    <div
      className="space-y-1.5"
      data-testid="auto-no-trade-layer"
      data-layer={layer.id}
      data-measured={layer.measured ? "true" : "false"}
    >
      <h3 className={cn("font-medium", AUTO_USER_TEXT)}>{layer.title}</h3>
      <p className="text-xs text-muted-foreground">{layer.honestyNote}</p>
      <ol className="space-y-1.5" data-testid="auto-no-trade-rows">
        {layer.rows.map((row) => (
          <li
            key={row.id}
            className="rounded-md border border-border/60 px-3 py-2"
            data-testid="auto-no-trade-row"
            data-cause={row.id}
            data-status={row.status}
          >
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
              <span
                aria-hidden="true"
                className={cn(
                  "mt-1 inline-block size-1.5 shrink-0 rounded-full",
                  STATUS_DOT[row.status],
                )}
              />
              <span className={cn("font-medium", AUTO_USER_TEXT)}>
                {row.label}
              </span>
              <span
                className={cn(
                  "uppercase tracking-wide text-xs",
                  STATUS_TONE[row.status],
                )}
                data-testid="auto-no-trade-row-status"
              >
                {row.statusLabel}
              </span>
            </div>
            <EvidenceList row={row} />
          </li>
        ))}
      </ol>
    </div>
  );
}

function QualitySummaryBlock({ dataQuality }: { dataQuality: unknown }) {
  const resolvedQuality =
    dataQuality === undefined || dataQuality === null
      ? buildMissingDataQualityContract({
          source: "auto_no_trade_panel",
          reason: "decision_quality_missing",
        })
      : dataQuality;
  const summary = qualityContractSummary(resolvedQuality);
  const fieldNames =
    resolvedQuality &&
    typeof resolvedQuality === "object" &&
    "fields" in resolvedQuality &&
    resolvedQuality.fields &&
    typeof resolvedQuality.fields === "object"
      ? Object.keys(resolvedQuality.fields as Record<string, unknown>)
      : [];
  return (
    <div
      className="space-y-1 rounded-md border border-border/60 px-3 py-2"
      data-testid="auto-no-trade-data-quality"
      data-quality-state={summary.state}
    >
      <p className={cn("font-medium", AUTO_USER_TEXT)}>Calidad de datos</p>
      <p
        className="text-xs text-muted-foreground"
        data-testid="auto-no-trade-data-quality-summary"
      >
        {summary.text ?? summary.label}
      </p>
      {fieldNames.length > 0 ? (
        <ul className="space-y-0.5">
          {fieldNames.map((name) => {
            const presented = presentQualityField(resolvedQuality, name);
            return (
              <li
                key={name}
                className="text-xs text-muted-foreground"
                data-testid={`auto-no-trade-data-quality-field-${name}`}
                data-quality-state={presented.state}
              >
                {name}: {presented.text ?? presented.label}
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}

export function AutoNoTradeExplanationView({
  explanation,
  signalSlot,
  dataQuality,
}: {
  explanation: AutoNoTradeExplanationV1;
  /** B-5 / O-6 — declaraciones de HOLD con su procedencia (primera capa de la explicación). */
  signalSlot?: ReactNode;
  /** A-02/A-09 — contrato de calidad de la decisión explicada (si falta, se declara). */
  dataQuality?: unknown;
}) {
  return (
    <section
      className="space-y-3"
      aria-labelledby="auto-no-trade-heading"
      data-testid="auto-no-trade-panel"
      data-has-cause={explanation.hasDeclaredCause ? "true" : "false"}
    >
      <div className="space-y-0.5">
        <h2
          id="auto-no-trade-heading"
          className={cn("font-semibold", AUTO_USER_TEXT)}
        >
          {AUTO_NO_TRADE_PANEL_TITLE}
        </h2>
        <p className="text-xs text-muted-foreground">
          {AUTO_NO_TRADE_PANEL_DESCRIPTION}
        </p>
        <p
          className={cn("font-medium", AUTO_USER_TEXT)}
          data-testid="auto-no-trade-headline"
        >
          {explanation.headline}
        </p>
      </div>
      {signalSlot}
      <QualitySummaryBlock dataQuality={dataQuality} />
      {explanation.layers.map((layer) => (
        <LayerSection key={layer.id} layer={layer} />
      ))}
    </section>
  );
}

export function AutoNoTradePanel({ day }: { day?: string } = {}) {
  const { effectiveAccountId } = useActiveAccount();
  const { view, isLoading, isError, readState } = useAutoOperationalMonitor();
  const blocked = useMesaEntriesBlocked();
  // El día explicado es UNO solo: el mismo que alimenta el informe diario, las capas y los HOLD.
  const explainedDay = day ?? todayIso();

  const dailyQuery = useQuery({
    queryKey: ["paper-desk-daily-report", effectiveAccountId, "auto-actividad"],
    queryFn: () =>
      api.getPaperDeskDailyReport(effectiveAccountId!, { asOf: explainedDay }),
    enabled: Boolean(effectiveAccountId),
    staleTime: 60_000,
  });

  const daily = dailyQuery.data?.data ?? null;

  const autoDesk: AutoNoTradeAutoDeskFacts | null = daily?.autoDesk
    ? {
        blocked: daily.autoDesk.blocked ?? null,
        blockReason: daily.autoDesk.blockReason ?? null,
        entry: daily.autoDesk.entry
          ? {
              status: daily.autoDesk.entry.status ?? null,
              proposed: daily.autoDesk.entry.proposed ?? null,
              executed: daily.autoDesk.entry.executed ?? null,
              candidates: daily.autoDesk.entry.candidates ?? null,
              skipped: daily.autoDesk.entry.skipped ?? null,
            }
          : null,
        jitDenies: daily.autoDesk.jitDenies ?? null,
      }
    : null;

  const gate: AutoNoTradeGateFacts = {
    killOn: blocked.killOn,
    vetoed: blocked.vetoed,
    incidentCount: blocked.incidentCount,
    incidentsFailed: blocked.incidentsFailed,
  };

  const engineCycles: AutoNoTradeCycleFacts[] = (view?.cycles ?? []).map(
    (cycle) => ({
      id: cycle.cycleId,
      closed: cycle.closed ?? null,
      closedMeasurement: cycle.closedMeasurement ?? null,
      resultClosedAt: cycle.result?.closedAt ?? null,
      steps: (cycle.steps ?? []).map((step) => ({
        id: step.id,
        state: step.state,
        measurement: step.measurement,
        note: step.note ?? null,
        at: step.at ?? null,
      })),
    }),
  );

  const explanation = buildAutoNoTradeExplanation({
    day: explainedDay,
    discovery: {
      loaded: dailyQuery.isSuccess && daily != null,
      estudioStatus: daily?.estudioStatus ?? null,
      estudioCount: daily?.estudioCount ?? null,
      autoDesk,
      gate,
    },
    engine: {
      loaded: !isLoading && !isError && view != null,
      cycles: engineCycles,
    },
  });

  // A-09 — el contrato de la decisión durable del día viaja hasta el panel; si
  // no existe, se declara ausencia con el contrato fail-closed explícito.
  const dataQuality = resolveAutoNoTradeDataQuality(view?.cycles, explainedDay);

  return (
    <AutoNoTradeExplanationView
      explanation={explanation}
      dataQuality={dataQuality}
      signalSlot={
        <AutoHoldDeclarationsPanel
          holds={view?.signalHolds}
          day={explainedDay}
          headingLevel="h3"
          testIdPrefix="auto-no-trade-hold"
          title="Por qué hubo HOLD en la señal (hoy)"
          loading={isLoading}
          error={isError}
          notConsulted={readState === "not_consulted"}
        />
      }
    />
  );
}

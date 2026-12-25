/**
 * Análisis detallado, walk-forward y evidencias de un estudio.
 * Solo lectura: informa y exporta; no activa AUTO/PAPER ni escribe operativa.
 */

import { useEffect, useMemo, useState } from "react";
import { TechnicalDetail } from "@/components/technical-detail";
import { StudyCapitalCharts } from "@/features/estudios/study-charts";
import {
  causalityStatus,
  checkStatusLabel,
  downloadStudyExport,
  formatMetricValue,
  formatStudyAmount,
  formatStudyMetric,
  formatStudyPct,
  formatStudyTimestamp,
  isPoolCompetitive,
  modeBWarningCodes,
  poolCompetitionLabel,
  runStatusLabel,
  sanitizeStudyData,
  serializeStudyExport,
  splitStudyOperations,
  STUDY_GAP,
  STUDY_METRIC_SPECS,
  STUDY_STATUS_MESSAGES,
  studyCheckCounts,
  studyEvidenceGaps,
  studyIncompleteReasons,
  sumOperationPnl,
  translateStudyCode,
  validationStatusLabel,
  type StudyOperation,
  type StudyReturnPeriod,
  type StudyViewModel,
} from "@/features/estudios/study-model";
import { cn } from "@/lib/utils";

export type StudyDetailSubview = "detail" | "walk-forward" | "evidence";

const OPS_PAGE_SIZE = 25;

function badgeClass(kind: "ok" | "warn" | "danger" | "muted"): string {
  if (kind === "ok") return "border-primary/40 bg-primary/10 text-primary";
  if (kind === "danger")
    return "border-destructive/50 bg-destructive/10 text-destructive";
  if (kind === "warn")
    return "border-amber-500/50 bg-amber-500/10 text-amber-800 dark:text-amber-300";
  return "border-border bg-muted/30 text-muted-foreground";
}

function validationTone(
  status: StudyViewModel["validationStatus"],
): "ok" | "warn" | "danger" | "muted" {
  if (status === "PASS") return "ok";
  if (status === "BLOCKED" || status === "FAIL") return "danger";
  if (status === "INCONCLUSIVE" || status === "NOT_RUN") return "warn";
  return "muted";
}

function identitySummary(record: Record<string, unknown> | null): string {
  if (!record) return STUDY_GAP;
  const preferred = ["name", "strategy", "strategyId", "id", "version", "hash"];
  const parts: string[] = [];
  for (const key of preferred) {
    const value = record[key];
    if (typeof value === "string" && value.trim()) parts.push(value.trim());
    else if (typeof value === "number" && Number.isFinite(value))
      parts.push(String(value));
  }
  if (parts.length > 0) return parts.join(" · ");
  return JSON.stringify(record);
}

function formatNumberText(value: number | null): string {
  if (value == null || !Number.isFinite(value)) return STUDY_GAP;
  return value.toLocaleString("es-ES", { maximumFractionDigits: 0 });
}

function MetricCard({
  label,
  value,
  testId,
  hint,
}: {
  label: string;
  value: string;
  testId: string;
  hint?: string | null;
}) {
  return (
    <div
      className="rounded-lg border border-border bg-card p-3"
      data-testid={testId}
    >
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 text-lg font-semibold tracking-tight">{value}</p>
      {hint ? (
        <p className="text-[11px] text-muted-foreground">{hint}</p>
      ) : null}
    </div>
  );
}

function PeriodReturnsTable({
  title,
  items,
  testId,
}: {
  title: string;
  items: StudyReturnPeriod[] | null;
  testId: string;
}) {
  return (
    <div
      className="rounded-lg border border-border bg-card p-3"
      data-testid={testId}
    >
      <h4 className="text-sm font-medium">{title}</h4>
      {items == null ? (
        <p
          className="mt-2 text-xs text-muted-foreground"
          data-testid={`${testId}-absent`}
        >
          Sin datos
        </p>
      ) : items.length === 0 ? (
        <p
          className="mt-2 text-xs text-muted-foreground"
          data-testid={`${testId}-measured-empty`}
        >
          0 periodos medidos
        </p>
      ) : (
        <table className="mt-2 w-full text-xs">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th scope="col" className="py-1 font-medium">
                Periodo
              </th>
              <th scope="col" className="py-1 font-medium">
                Rentabilidad
              </th>
            </tr>
          </thead>
          <tbody>
            {items.map((item, index) => {
              const insufficient = item.sampleSufficient === false;
              return (
                <tr
                  key={`${item.label ?? "gap"}-${index}`}
                  className="border-t border-border/50"
                >
                  <td className="py-1">{item.label ?? STUDY_GAP}</td>
                  <td className="py-1">
                    {insufficient
                      ? "Sin datos suficientes"
                      : formatStudyPct(item.returnPct)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
}

function OperationsTable({
  rows,
  studyCurrency,
  testId,
}: {
  rows: StudyOperation[];
  studyCurrency: string | null;
  testId: string;
}) {
  const [page, setPage] = useState(0);
  const pageCount = Math.max(1, Math.ceil(rows.length / OPS_PAGE_SIZE));
  const safePage = Math.min(page, pageCount - 1);
  useEffect(() => {
    if (page !== safePage) setPage(safePage);
  }, [page, safePage]);
  const visible = rows.slice(
    safePage * OPS_PAGE_SIZE,
    safePage * OPS_PAGE_SIZE + OPS_PAGE_SIZE,
  );
  const start = rows.length === 0 ? 0 : safePage * OPS_PAGE_SIZE + 1;
  const end = Math.min(rows.length, (safePage + 1) * OPS_PAGE_SIZE);

  return (
    <div className="space-y-2" data-testid={testId}>
      <div className="overflow-x-auto rounded-lg border border-border">
        <table className="min-w-full text-left text-xs">
          <caption className="sr-only">
            Operaciones del estudio con fecha, instrumento, precios, costes y
            P&L
          </caption>
          <thead className="bg-muted/30 text-muted-foreground">
            <tr>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Entrada
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Salida
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Instrumento
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Estrategia
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Precio
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Cantidad
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Costes
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                P&L bruto
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                P&L neto
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Motivo entrada
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Motivo salida
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Resultado
              </th>
            </tr>
          </thead>
          <tbody>
            {visible.map((operation, index) => {
              const currency = operation.currency ?? studyCurrency;
              const open = operation.outcome === "open";
              return (
                <tr
                  key={
                    operation.id ??
                    `${operation.instrument ?? "op"}-${safePage}-${index}`
                  }
                  className="border-t border-border/50"
                  data-testid="study-operation-row"
                >
                  <td className="px-2 py-1.5">
                    {operation.entryDate ?? STUDY_GAP}
                  </td>
                  <td className="px-2 py-1.5">
                    {operation.exitDate ?? STUDY_GAP}
                  </td>
                  <td className="px-2 py-1.5">
                    {operation.instrument ?? STUDY_GAP}
                  </td>
                  <td className="px-2 py-1.5">
                    {operation.strategy ?? STUDY_GAP}
                  </td>
                  <td className="px-2 py-1.5">
                    {formatStudyAmount(operation.entryPrice, currency)}
                  </td>
                  <td className="px-2 py-1.5">
                    {formatMetricValue(operation.quantity, "int")}
                  </td>
                  <td className="px-2 py-1.5">
                    {formatStudyAmount(operation.costs, currency)}
                  </td>
                  <td className="px-2 py-1.5">
                    {formatStudyAmount(operation.grossPnl, currency)}
                  </td>
                  <td className="px-2 py-1.5">
                    {formatStudyAmount(operation.netPnl, currency)}
                  </td>
                  <td className="px-2 py-1.5">
                    {operation.entryReasonCode
                      ? translateStudyCode(operation.entryReasonCode)
                      : STUDY_GAP}
                  </td>
                  <td className="px-2 py-1.5">
                    {operation.exitReasonCode
                      ? translateStudyCode(operation.exitReasonCode)
                      : STUDY_GAP}
                  </td>
                  <td className="px-2 py-1.5">
                    {open ? "Abierta" : "Cerrada"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <p data-testid={`${testId}-page-info`}>
          Mostrando {start}–{end} de {rows.length} · Página {safePage + 1} de{" "}
          {pageCount}
        </p>
        <div className="flex gap-2">
          <button
            type="button"
            className="rounded border border-border px-2 py-1 disabled:opacity-50"
            onClick={() => setPage(Math.max(0, safePage - 1))}
            disabled={safePage <= 0}
            data-testid={`${testId}-prev`}
          >
            Anterior
          </button>
          <button
            type="button"
            className="rounded border border-border px-2 py-1 disabled:opacity-50"
            onClick={() => setPage(Math.min(pageCount - 1, safePage + 1))}
            disabled={safePage >= pageCount - 1}
            data-testid={`${testId}-next`}
          >
            Siguiente
          </button>
        </div>
      </div>
    </div>
  );
}

function StudyOperationsAndPositions({ study }: { study: StudyViewModel }) {
  const { closed, open } = useMemo(() => splitStudyOperations(study), [study]);
  const positions = study.positions;
  const positionEntries = positions ? Object.entries(positions) : null;
  const realized = sumOperationPnl(closed);
  const unrealized = sumOperationPnl(open);
  const currency = study.currency ?? study.dataQuality?.currency ?? null;

  return (
    <section className="space-y-3" data-testid="study-operations">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-base font-semibold">Operaciones y posiciones</h3>
        <p className="text-xs text-muted-foreground">
          Divisa: {currency ?? STUDY_GAP} · Posiciones:{" "}
          <span data-testid="study-positions-count">
            {positions == null
              ? STUDY_GAP
              : positionEntries && positionEntries.length === 0
                ? "0 posiciones"
                : `${positionEntries?.length ?? 0} posiciones`}
          </span>{" "}
          · Fills:{" "}
          <span data-testid="study-fills-count">
            {study.fills == null
              ? STUDY_GAP
              : study.fills.length === 0
                ? "0 fills"
                : `${study.fills.length} fills`}
          </span>
        </p>
      </div>

      <div
        className="rounded-lg border border-border bg-card p-3"
        data-testid="study-closed-operations"
      >
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h4 className="text-sm font-medium">
            Operaciones cerradas · P&L realizado
          </h4>
          <p className="text-xs">
            P&L realizado:{" "}
            <strong data-testid="study-realized-pnl">
              {formatStudyAmount(realized, currency)}
            </strong>
          </p>
        </div>
        {study.operations == null ? (
          <p className="mt-2 text-xs text-muted-foreground">Sin datos</p>
        ) : closed.length === 0 ? (
          <p
            className="mt-2 text-xs text-muted-foreground"
            data-testid="study-closed-empty"
          >
            0 operaciones cerradas
          </p>
        ) : (
          <div className="mt-2">
            <OperationsTable
              rows={closed}
              studyCurrency={currency}
              testId="study-closed-operations-table"
            />
          </div>
        )}
      </div>

      <div
        className="rounded-lg border border-border bg-card p-3"
        data-testid="study-open-positions"
      >
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h4 className="text-sm font-medium">
            Posiciones abiertas · P&L no realizado
          </h4>
          <p className="text-xs">
            P&L no realizado:{" "}
            <strong data-testid="study-unrealized-pnl">
              {formatStudyAmount(unrealized, currency)}
            </strong>
          </p>
        </div>
        {open.length > 0 ? (
          <div className="mt-2">
            <OperationsTable
              rows={open}
              studyCurrency={currency}
              testId="study-open-operations-table"
            />
          </div>
        ) : positionEntries && positionEntries.length > 0 ? (
          <div className="mt-2 overflow-x-auto">
            <table
              className="min-w-full text-left text-xs"
              data-testid="study-open-positions-table"
            >
              <thead className="bg-muted/30 text-muted-foreground">
                <tr>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Instrumento
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Cantidad
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Marca (mark)
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Valoración / P&L no realizado
                  </th>
                </tr>
              </thead>
              <tbody>
                {positionEntries?.map(([instrument, quantity]) => {
                  const mark = study.marks?.[instrument] ?? null;
                  return (
                    <tr
                      key={instrument}
                      className="border-t border-border/50"
                      data-testid={`study-open-position-${instrument}`}
                    >
                      <td className="px-2 py-1.5">{instrument}</td>
                      <td className="px-2 py-1.5">
                        {formatNumberText(quantity)}
                      </td>
                      <td className="px-2 py-1.5">
                        {formatStudyAmount(mark, currency)}
                      </td>
                      <td className="px-2 py-1.5">Sin dato</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p
            className="mt-2 text-xs text-muted-foreground"
            data-testid="study-open-empty"
          >
            {study.operations == null && positions == null
              ? "Sin datos"
              : "0 posiciones abiertas"}
          </p>
        )}
      </div>
    </section>
  );
}

function DiagnosticsList({
  label,
  items,
  testId,
  translate = false,
  unit,
}: {
  label: string;
  items: string[] | null;
  testId: string;
  translate?: boolean;
  unit: string;
}) {
  return (
    <div
      className="rounded border border-border bg-card p-2"
      data-testid={testId}
    >
      <p className="text-xs font-medium">{label}</p>
      {items == null ? (
        <p className="text-xs text-muted-foreground">{STUDY_GAP}</p>
      ) : items.length === 0 ? (
        <p className="text-xs text-muted-foreground">0 {unit}</p>
      ) : (
        <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs">
          {items.map((item, index) => (
            <li key={`${item}-${index}`}>
              {translate ? translateStudyCode(item) : item}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function StudyDiagnostics({ study }: { study: StudyViewModel }) {
  const diagnostics = study.diagnostics;
  const vetoCounts = useMemo(() => {
    const map = new Map<string, number>();
    for (const code of diagnostics?.vetoReasonCodes ?? []) {
      map.set(code, (map.get(code) ?? 0) + 1);
    }
    return Array.from(map.entries());
  }, [diagnostics]);

  return (
    <section className="space-y-3" data-testid="study-diagnostics">
      <h3 className="text-base font-semibold">Diagnóstico</h3>
      {diagnostics == null ? (
        <p className="text-sm text-muted-foreground">Sin datos</p>
      ) : (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          <div
            className="rounded border border-border bg-card p-2"
            data-testid="study-vetos"
          >
            <p className="text-xs font-medium">Motivos de veto</p>
            {diagnostics.vetoReasonCodes == null ? (
              <p className="text-xs text-muted-foreground">{STUDY_GAP}</p>
            ) : diagnostics.vetoReasonCodes.length === 0 ? (
              <p
                className="text-xs text-muted-foreground"
                data-testid="study-vetos-zero"
              >
                0 vetos
              </p>
            ) : (
              <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs">
                {vetoCounts.map(([code, count]) => (
                  <li key={code}>
                    {translateStudyCode(code)}: {count}
                  </li>
                ))}
              </ul>
            )}
          </div>
          <MetricCard
            label="Señales no ejecutadas"
            value={formatMetricValue(diagnostics.skippedSignals, "int")}
            testId="study-skipped-signals"
          />
          <MetricCard
            label="Operaciones diferidas"
            value={formatMetricValue(diagnostics.deferredOperations, "int")}
            testId="study-deferred-operations"
          />
          <DiagnosticsList
            label="Errores de valoración"
            items={diagnostics.valuationErrors}
            testId="study-valuation-errors"
            translate
            unit="errores"
          />
          <DiagnosticsList
            label="Huecos de datos"
            items={diagnostics.dataGaps}
            testId="study-data-gaps"
            unit="huecos"
          />
          <DiagnosticsList
            label="Problemas de liquidez"
            items={diagnostics.liquidityIssues ?? null}
            testId="study-liquidity-issues"
            unit="problemas"
          />
          <DiagnosticsList
            label="Incidencias de persistencia"
            items={diagnostics.persistenceIncidents}
            testId="study-persistence-incidents"
            translate
            unit="incidencias"
          />
          <DiagnosticsList
            label="Pruebas omitidas o no ejecutadas"
            items={diagnostics.omittedTests}
            testId="study-omitted-tests"
            unit="pruebas omitidas"
          />
          <DiagnosticsList
            label="Huecos declarados"
            items={diagnostics.declaredGaps}
            testId="study-declared-gaps"
            translate
            unit="huecos declarados"
          />
        </div>
      )}
      <TechnicalDetail testId="study-technical-detail">
        <p className="font-medium">Datos técnicos del estudio</p>
        {study.dataWarnings.length > 0 ? (
          <div data-testid="study-data-warnings">
            <p className="font-medium">Advertencias de datos</p>
            <ul className="list-disc pl-4">
              {study.dataWarnings.map((warning, index) => (
                <li key={`${warning}-${index}`}>{warning}</li>
              ))}
            </ul>
          </div>
        ) : null}
        <pre
          className="max-h-72 overflow-auto whitespace-pre-wrap break-words"
          tabIndex={0}
          aria-label="Datos técnicos del estudio (JSON)"
        >
          {JSON.stringify(
            sanitizeStudyData({
              studyId: study.studyId,
              diagnostics: study.diagnostics,
              notMeasured: study.evidence?.notMeasured ?? null,
              checks: study.evidence?.checks ?? null,
            }),
            null,
            2,
          )}
        </pre>
      </TechnicalDetail>
    </section>
  );
}

function StudyBanners({ study }: { study: StudyViewModel }) {
  const modeBCodes = modeBWarningCodes(study);
  const reasons = studyIncompleteReasons(study);
  const blocked =
    study.validationStatus === "BLOCKED" ||
    study.dataQuality?.sectorPitStatus === "BLOCKED";
  const causality = causalityStatus(study);
  const reason =
    study.validationReason ??
    (blocked ? STUDY_STATUS_MESSAGES.pitBlocked : null);

  return (
    <div className="space-y-2">
      {blocked ? (
        <div
          role="alert"
          className="rounded-lg border border-destructive/50 bg-destructive/10 p-3 text-sm"
          data-testid="study-blocked-banner"
        >
          <p className="font-semibold">Bloqueado</p>
          <p className="text-xs">
            {reason ?? STUDY_STATUS_MESSAGES.pitBlocked}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            Las métricas de este estudio no constituyen un resultado válido ni
            se presentan como simulación superada.
          </p>
        </div>
      ) : null}
      {study.validationStatus !== "PASS" && !blocked ? (
        <div
          role="status"
          className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-3 text-sm"
          data-testid="study-not-passed-banner"
        >
          <p className="font-semibold">
            {study.validationStatus === "NOT_RUN"
              ? "No evaluada"
              : validationStatusLabel(study.validationStatus)}
          </p>
          {study.validationReason ? (
            <p className="text-xs">{study.validationReason}</p>
          ) : null}
          <p className="mt-1 text-xs text-muted-foreground">
            Sin ranking ni etiqueta de estrategia validada.
          </p>
        </div>
      ) : null}
      {reasons.length > 0 ? (
        <div
          role="alert"
          className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-3 text-sm"
          data-testid="study-incomplete-banner"
        >
          <p className="font-semibold">
            {STUDY_STATUS_MESSAGES.incompletePrefix}: {reasons.join("; ")}
          </p>
          <p className="text-xs text-muted-foreground">
            No se presenta como resultado completo ni como simulación
            satisfactoria.
          </p>
        </div>
      ) : null}
      {causality === "NOT_RUN" ? (
        <div
          role="alert"
          className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-3 text-sm"
          data-testid="study-causality-not-run"
        >
          {STUDY_STATUS_MESSAGES.causalityNotRun}. No se afirma «sin lookahead
          verificado».
        </div>
      ) : null}
      {modeBCodes.length > 0 ? (
        <div
          role="alert"
          className="rounded-lg border border-amber-500/60 bg-amber-500/10 p-3 text-sm"
          data-testid="study-mode-b-warning"
        >
          <p className="font-semibold">Advertencia de Modo B / competencia</p>
          <ul className="mt-1 list-disc pl-4 text-xs">
            {modeBCodes.map((code) => (
              <li key={code}>{translateStudyCode(code)}</li>
            ))}
          </ul>
          <p className="mt-1 text-xs text-muted-foreground">
            No es una validación walk-forward competitiva normal.
          </p>
        </div>
      ) : null}
    </div>
  );
}

export function StudyWalkForwardView({ study }: { study: StudyViewModel }) {
  const wf = study.walkForward;
  const blocked =
    study.validationStatus === "BLOCKED" ||
    study.dataQuality?.sectorPitStatus === "BLOCKED" ||
    wf?.status === "BLOCKED";
  const reason =
    wf?.reason ??
    study.validationReason ??
    (blocked ? STUDY_STATUS_MESSAGES.pitBlocked : null);
  const windows = wf?.windows ?? null;
  const hasNoWindows = windows == null || windows.length === 0;

  return (
    <section className="space-y-3" data-testid="study-walk-forward">
      <h3 className="text-base font-semibold">Walk-forward</h3>
      {blocked || wf == null || wf.status === "NOT_RUN" || hasNoWindows ? (
        <div
          className="rounded-lg border border-border bg-card p-3 text-sm"
          data-testid={
            blocked ? "study-walk-forward-blocked" : "study-walk-forward-empty"
          }
        >
          <p className="font-semibold">{blocked ? "Bloqueado" : "Sin datos"}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {blocked
              ? (reason ??
                "Gate 0 PIT bloqueado: no se muestran ventanas ficticias como resultados reales.")
              : wf?.status === "NOT_RUN"
                ? "Walk-forward no ejecutado."
                : "No hay ventanas de entrenamiento/test registradas."}
          </p>
        </div>
      ) : (
        <>
          {wf.samplingInsufficient ? (
            <p
              role="alert"
              className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-3 text-sm"
              data-testid="study-walk-forward-sampling-warning"
            >
              Muestreo insuficiente para concluir sobre las ventanas.
            </p>
          ) : null}
          {wf.notComparable ? (
            <p
              role="alert"
              className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-3 text-sm"
              data-testid="study-walk-forward-comparability-warning"
            >
              La estrategia no es comparable entre ventanas.
            </p>
          ) : null}
          {wf.candidateChanges && wf.candidateChanges.length > 0 ? (
            <div
              className="rounded-lg border border-border bg-card p-3 text-xs"
              data-testid="study-walk-forward-changes"
            >
              <p className="font-medium">Cambios de candidata entre ventanas</p>
              <ul className="mt-1 list-disc pl-4">
                {wf.candidateChanges.map((change, index) => (
                  <li key={`${change}-${index}`}>{change}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <div className="overflow-x-auto rounded-lg border border-border">
            <table
              className="min-w-full text-left text-xs"
              data-testid="study-walk-forward-table"
            >
              <caption className="sr-only">
                Ventanas de entrenamiento y evaluación fuera de muestra
              </caption>
              <thead className="bg-muted/30 text-muted-foreground">
                <tr>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Ventana
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Candidata
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Hash
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Entrenamiento
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Test
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Rentabilidad OOS
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Drawdown
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Operaciones
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Costes
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Resultado
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-medium">
                    Calidad de datos
                  </th>
                </tr>
              </thead>
              <tbody>
                {windows?.map((window) => (
                  <tr
                    key={window.index}
                    className="border-t border-border/50"
                    data-testid={`study-wf-window-${window.index}`}
                  >
                    <td className="px-2 py-1.5">Ventana {window.index}</td>
                    <td className="px-2 py-1.5">
                      {window.strategy ?? STUDY_GAP}
                    </td>
                    <td className="px-2 py-1.5 break-all">
                      {window.strategyHash ?? STUDY_GAP}
                    </td>
                    <td className="px-2 py-1.5">
                      {window.trainT0 ?? STUDY_GAP} →{" "}
                      {window.trainT1 ?? STUDY_GAP}
                    </td>
                    <td className="px-2 py-1.5">
                      {window.testT0 ?? STUDY_GAP} →{" "}
                      {window.testT1 ?? STUDY_GAP}
                    </td>
                    <td className="px-2 py-1.5">
                      {formatStudyPct(window.oosReturnPct)}
                    </td>
                    <td className="px-2 py-1.5">
                      {formatStudyPct(window.maxDrawdownPct)}
                    </td>
                    <td className="px-2 py-1.5">
                      {formatMetricValue(window.trades, "int")}
                    </td>
                    <td className="px-2 py-1.5">
                      {formatStudyAmount(window.costs, study.currency)}
                    </td>
                    <td className="px-2 py-1.5">
                      {validationStatusLabel(window.result)}
                    </td>
                    <td className="px-2 py-1.5">
                      {window.dataQuality ?? STUDY_GAP}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

function EvidenceField({
  label,
  value,
  testId,
  mono = false,
}: {
  label: string;
  value: string;
  testId: string;
  mono?: boolean;
}) {
  return (
    <div
      className="rounded border border-border bg-card p-2"
      data-testid={testId}
    >
      <p className="text-[11px] text-muted-foreground">{label}</p>
      <p className={cn("text-xs break-words", mono && "font-mono")}>{value}</p>
    </div>
  );
}

function formatDirty(value: boolean | null | undefined): string {
  if (value == null) return STUDY_GAP;
  return value ? "dirty (cambios sin commit)" : "limpio";
}

function manifestText(
  manifest: Record<string, unknown> | null,
  keys: string[],
): string {
  if (!manifest) return STUDY_GAP;
  for (const key of keys) {
    const value = manifest[key];
    if (typeof value === "string" && value.trim()) return value.trim();
    if (typeof value === "number" && Number.isFinite(value))
      return String(value);
  }
  return STUDY_GAP;
}

export function StudyEvidenceView({ study }: { study: StudyViewModel }) {
  const missing = studyEvidenceGaps(study);
  const counts = studyCheckCounts(study);
  const blocked =
    study.validationStatus === "BLOCKED" ||
    study.dataQuality?.sectorPitStatus === "BLOCKED";
  const currency = study.currency ?? study.dataQuality?.currency ?? null;
  const exportJson = serializeStudyExport(study);
  const evidence = study.evidence;
  const gaps = [
    ...(study.dataQuality?.sectorPitGaps ?? []),
    ...(study.diagnostics?.dataGaps ?? []),
  ];

  return (
    <section className="space-y-4" data-testid="study-evidence-view">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-base font-semibold">
          Evidencias y calidad de datos
        </h3>
        <button
          type="button"
          className="rounded border border-border px-2 py-1 text-xs"
          onClick={() => downloadStudyExport(study)}
          data-testid="study-evidence-export-button"
        >
          Exportar evidencia
        </button>
      </div>

      {missing.length > 0 || study.validationStatus !== "PASS" || blocked ? (
        <div
          role="alert"
          className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-3 text-sm"
          data-testid="study-evidence-incomplete"
        >
          <p className="font-semibold">
            {missing.length > 0
              ? `Evidencia incompleta: falta ${missing.join(", ")}`
              : `${STUDY_STATUS_MESSAGES.noValidate}: ${validationStatusLabel(study.validationStatus)}`}
          </p>
          {missing.length > 0 ? (
            <ul
              className="mt-1 list-disc pl-4 text-xs"
              data-testid="study-missing-evidence"
            >
              {missing.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      {blocked ? (
        <div
          role="alert"
          className="rounded-lg border border-destructive/50 bg-destructive/10 p-3 text-sm"
          data-testid="study-pit-blocked"
        >
          <p className="font-semibold">{STUDY_STATUS_MESSAGES.pitBlocked}</p>
          <p className="text-xs">
            {study.validationReason ??
              study.walkForward?.reason ??
              "PIT sectorial bloqueado; controles afectados abajo."}
          </p>
          {(study.dataQuality?.sectorPitGaps ?? []).length > 0 ? (
            <p className="mt-1 text-xs">
              Huecos PIT: {study.dataQuality?.sectorPitGaps?.join(", ")}
            </p>
          ) : null}
          <ul
            className="mt-1 list-disc pl-4 text-xs"
            data-testid="study-pit-affected-controls"
          >
            {(evidence?.checks ?? []).length === 0 ? (
              <li>Sin datos de controles afectados</li>
            ) : (
              (evidence?.checks ?? []).map((check) => (
                <li key={check.id}>
                  {check.name ?? translateStudyCode(check.id)}:{" "}
                  {checkStatusLabel(check.status)}
                </li>
              ))
            )}
          </ul>
        </div>
      ) : null}

      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        <EvidenceField
          label="Manifiesto de barras"
          value={study.dataQuality?.barsManifestHash ?? STUDY_GAP}
          testId="study-evidence-bars-manifest"
          mono
        />
        <EvidenceField
          label="Hash de datos (inputs)"
          value={evidence?.inputHash ?? STUDY_GAP}
          testId="study-evidence-input-hash"
          mono
        />
        <EvidenceField
          label="Procedencia y versión de sectores"
          value={`${study.dataQuality?.sectorPitStatus ? validationStatusLabel(study.dataQuality.sectorPitStatus) : STUDY_GAP} · ${manifestText(evidence?.manifest ?? null, ["sectorProvenance", "sectorVersion", "sectorSource"])}`}
          testId="study-evidence-sector-provenance"
        />
        <EvidenceField
          label="as_of"
          value={evidence?.asOf ?? STUDY_GAP}
          testId="study-evidence-as-of"
        />
        <EvidenceField
          label="retrieved_at"
          value={evidence?.retrievedAt ?? STUDY_GAP}
          testId="study-evidence-retrieved-at"
        />
        <EvidenceField
          label="ADV20 (cobertura)"
          value={formatStudyPct(study.dataQuality?.adv20Coverage)}
          testId="study-evidence-adv20"
        />
        <EvidenceField
          label="Divisa"
          value={currency ?? STUDY_GAP}
          testId="study-evidence-currency"
        />
        <EvidenceField
          label="Huecos y datos excluidos"
          value={gaps.length === 0 ? "0 huecos" : gaps.join(", ")}
          testId="study-evidence-gaps"
        />
        <EvidenceField
          label="Hash de estrategia"
          value={evidence?.strategyHash ?? STUDY_GAP}
          testId="study-evidence-strategy-hash"
          mono
        />
        <EvidenceField
          label="Hash de política"
          value={evidence?.policyHash ?? STUDY_GAP}
          testId="study-evidence-policy-hash"
          mono
        />
        <EvidenceField
          label="bindingContextDigest"
          value={evidence?.bindingContextDigest ?? STUDY_GAP}
          testId="study-evidence-binding-digest"
          mono
        />
        <EvidenceField
          label="Commit / versión / estado"
          value={`${study.code?.sha ?? STUDY_GAP} · ${study.code?.packageVersion ?? STUDY_GAP} · ${formatDirty(study.code?.dirty)}`}
          testId="study-evidence-code-identity"
          mono
        />
        <EvidenceField
          label="Migración / esquema"
          value={manifestText(evidence?.manifest ?? null, [
            "migration",
            "schemaVersion",
            "schema",
          ])}
          testId="study-evidence-schema"
        />
        <EvidenceField
          label="Currency del estudio"
          value={currency ?? STUDY_GAP}
          testId="study-evidence-currency-2"
        />
      </div>

      <div
        className="rounded-lg border border-border bg-card p-3"
        data-testid="study-evidence-frozen"
      >
        <p className="text-xs font-medium">Parámetros congelados</p>
        <pre
          className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap break-words text-xs"
          tabIndex={0}
          aria-label="Parámetros congelados (JSON)"
        >
          {evidence?.frozen
            ? JSON.stringify(sanitizeStudyData(evidence.frozen), null, 2)
            : STUDY_GAP}
        </pre>
      </div>

      <div
        className="rounded-lg border border-border bg-card p-3"
        data-testid="study-evidence-checks"
      >
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h4 className="text-sm font-medium">
            Controles y auditorías (PIT y causalidad)
          </h4>
          <p
            className="text-xs text-muted-foreground"
            data-testid="study-check-counts"
          >
            Superadas {counts.passed} · Fallidas {counts.failed} · Inconclusas{" "}
            {counts.inconclusive} · No ejecutadas {counts.notRun} · Bloqueadas{" "}
            {counts.blocked} · Omitidas {counts.skipped} · Total {counts.total}
          </p>
        </div>
        {evidence == null || evidence.checks.length === 0 ? (
          <p className="mt-2 text-xs text-muted-foreground">Sin datos</p>
        ) : (
          <ul className="mt-2 space-y-1 text-xs">
            {evidence.checks.map((check) => (
              <li
                key={check.id}
                data-testid={`study-check-${check.id}`}
                className="flex flex-wrap gap-2"
              >
                <span className="font-medium">
                  {check.name ?? translateStudyCode(check.id)}
                </span>
                <span>{checkStatusLabel(check.status)}</span>
                {check.detail ? (
                  <span className="text-muted-foreground">{check.detail}</span>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        {evidence && evidence.notMeasured.length > 0 ? (
          <p className="mt-2 text-xs" data-testid="study-not-measured">
            No medido: {evidence.notMeasured.join(", ")}
          </p>
        ) : null}
      </div>

      <TechnicalDetail testId="study-evidence-technical">
        <p className="font-medium">Manifiesto, inputs y hashes técnicos</p>
        {study.dataWarnings.length > 0 ? (
          <div data-testid="study-evidence-data-warnings">
            <p className="font-medium">Advertencias de datos</p>
            <ul className="list-disc pl-4">
              {study.dataWarnings.map((warning, index) => (
                <li key={`${warning}-${index}`}>{warning}</li>
              ))}
            </ul>
          </div>
        ) : null}
        <pre
          className="max-h-72 overflow-auto whitespace-pre-wrap break-words"
          tabIndex={0}
          aria-label="Manifiesto, inputs y hashes técnicos (JSON)"
        >
          {JSON.stringify(
            sanitizeStudyData({
              code: study.code,
              manifest: evidence?.manifest ?? null,
              inputs: evidence?.inputs ?? null,
              bindingContext: evidence?.bindingContext ?? null,
              audits: evidence?.audits ?? null,
              checks: evidence?.checks ?? null,
            }),
            null,
            2,
          )}
        </pre>
      </TechnicalDetail>

      <div className="rounded-lg border border-border bg-card p-3">
        <p className="text-xs font-medium">JSON de evidencia exportable</p>
        <pre
          className="mt-1 max-h-64 overflow-auto whitespace-pre-wrap break-words text-[11px]"
          data-testid="study-evidence-json"
          tabIndex={0}
          aria-label="JSON de evidencia exportable"
        >
          {exportJson}
        </pre>
      </div>
    </section>
  );
}

export function StudyDetailView({
  study,
  view,
  onSelectView,
  onBack,
  onExport,
  onCancelRun,
  onResumeRun,
  runActionPending = false,
  runActionError = null,
}: {
  study: StudyViewModel;
  view: StudyDetailSubview;
  onSelectView: (view: StudyDetailSubview) => void;
  onBack: () => void;
  onExport?: (study: StudyViewModel) => void;
  onCancelRun?: () => void;
  onResumeRun?: () => void;
  runActionPending?: boolean;
  runActionError?: string | null;
}) {
  const activeRun =
    study.runStatus === "queued" || study.runStatus === "running";
  const resumableRun =
    study.runStatus === "cancelled" || study.runStatus === "failed";
  const periodReturns = study.periodReturns;
  const currency = study.currency ?? study.dataQuality?.currency ?? null;
  const exportAction = () => {
    if (onExport) onExport(study);
    else downloadStudyExport(study);
  };
  const views: { id: StudyDetailSubview; label: string; testId: string }[] = [
    { id: "detail", label: "Análisis detallado", testId: "study-view-detail" },
    {
      id: "walk-forward",
      label: "Walk-forward",
      testId: "study-view-walk-forward",
    },
    { id: "evidence", label: "Evidencias", testId: "study-view-evidence" },
  ];

  return (
    <div
      className="space-y-4"
      data-testid="study-detail-view"
      data-study-id={study.studyId}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          className="rounded border border-border px-2 py-1 text-xs"
          onClick={onBack}
          data-testid="study-back"
        >
          ← Volver al centro de estudios
        </button>
        <div
          className="flex flex-wrap gap-1"
          role="group"
          aria-label="Vistas del estudio"
        >
          {views.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={view === item.id}
              className={cn(
                "rounded border px-2 py-1 text-xs",
                view === item.id
                  ? "border-primary bg-primary/10 text-primary"
                  : "border-border text-muted-foreground",
              )}
              onClick={() => onSelectView(item.id)}
              data-testid={item.testId}
            >
              {item.label}
            </button>
          ))}
          <button
            type="button"
            className="rounded border border-border px-2 py-1 text-xs"
            onClick={exportAction}
            data-testid="study-export-button"
          >
            Exportar evidencia
          </button>
          {onCancelRun && activeRun && study.profile === "synthetic" ? (
            <button
              type="button"
              className="rounded border border-border px-2 py-1 text-xs disabled:opacity-50"
              onClick={onCancelRun}
              disabled={runActionPending}
              data-testid="study-cancel-run"
            >
              Cancelar estudio
            </button>
          ) : null}
          {onResumeRun && resumableRun && study.profile === "synthetic" ? (
            <button
              type="button"
              className="rounded border border-border px-2 py-1 text-xs disabled:opacity-50"
              onClick={onResumeRun}
              disabled={runActionPending}
              data-testid="study-resume-run"
            >
              Reanudar estudio
            </button>
          ) : null}
          {study.profile && study.profile !== "synthetic" && activeRun ? (
            <span
              className="text-[11px] text-muted-foreground"
              data-testid="study-real-run-blocked"
            >
              Perfil real bloqueado hasta Gate 0 PASS
            </span>
          ) : null}
        </div>
      </div>
      {runActionError ? (
        <p
          role="alert"
          className="text-xs text-destructive"
          data-testid="study-run-action-error"
        >
          {runActionError}
        </p>
      ) : null}

      <header className="space-y-2 rounded-lg border border-border bg-card p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold">
              {study.name ?? study.studyId}
            </h2>
            <p
              className="text-xs text-muted-foreground"
              data-testid="study-detail-id"
            >
              Identificador: {study.studyId}
            </p>
          </div>
          <div className="flex flex-wrap gap-1 text-xs">
            <span
              className={cn(
                "rounded border px-2 py-0.5 font-medium",
                badgeClass(validationTone(study.validationStatus)),
              )}
              data-testid="study-validation-status"
            >
              {study.validationStatus === "BLOCKED"
                ? "Bloqueado"
                : validationStatusLabel(study.validationStatus)}
            </span>
            <span
              className="rounded border border-border px-2 py-0.5 text-muted-foreground"
              data-testid="study-run-status"
            >
              {runStatusLabel(study.runStatus)}
            </span>
            {study.profile ? (
              <span
                className="rounded border border-border px-2 py-0.5 text-muted-foreground"
                data-testid="study-profile"
              >
                Perfil: {study.profile}
              </span>
            ) : null}
          </div>
        </div>
        <StudyBanners study={study} />
        {poolCompetitionLabel(study) ? (
          <div
            className={cn(
              "rounded-lg border p-3 text-xs",
              isPoolCompetitive(study)
                ? "border-border bg-muted/20"
                : "border-amber-500/50 bg-amber-500/10",
            )}
            data-testid={
              isPoolCompetitive(study)
                ? "study-mode-b-competitive"
                : "study-mode-b-singleton-pool"
            }
          >
            {poolCompetitionLabel(study)}
          </div>
        ) : null}
        <dl className="grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <dt className="text-muted-foreground">Fecha de ejecución</dt>
            <dd data-testid="study-created-at">
              {formatStudyTimestamp(
                study.createdAt,
                study.period?.timezone ?? null,
              )}
            </dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Periodo</dt>
            <dd data-testid="study-period">
              {study.period
                ? `${study.period.t0 ?? STUDY_GAP} → ${study.period.t1 ?? STUDY_GAP} (${study.period.timezone ?? STUDY_GAP})`
                : STUDY_GAP}
            </dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Universo</dt>
            <dd data-testid="study-universe">
              {study.universe == null
                ? STUDY_GAP
                : study.universe.length === 0
                  ? "0 instrumentos"
                  : `${study.universe.length} instrumentos (${study.universe.join(", ")})`}
            </dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Estrategia</dt>
            <dd data-testid="study-strategy">
              {identitySummary(study.strategy)}
            </dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Política</dt>
            <dd data-testid="study-policy">{identitySummary(study.policy)}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Benchmark</dt>
            <dd data-testid="study-benchmark">
              {study.benchmark ?? STUDY_GAP}
            </dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Costes</dt>
            <dd data-testid="study-costs">{study.costs ?? STUDY_GAP}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Divisa</dt>
            <dd data-testid="study-currency">{currency ?? STUDY_GAP}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Versión / commit</dt>
            <dd data-testid="study-code">
              {study.code
                ? `${study.code.packageVersion ?? STUDY_GAP} · ${study.code.sha ?? STUDY_GAP}`
                : STUDY_GAP}
            </dd>
          </div>
        </dl>
      </header>

      {view === "detail" ? (
        <>
          <section className="space-y-3" data-testid="study-detail-analysis">
            <h3 className="text-base font-semibold">Resultado general</h3>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {STUDY_METRIC_SPECS.map((spec) => (
                <MetricCard
                  key={spec.key}
                  label={spec.label}
                  value={formatStudyMetric(study, spec.key, spec.kind)}
                  testId={`study-metric-${spec.key}`}
                  hint={
                    spec.key === "netReturnPct"
                      ? "Neto de costes declarados"
                      : spec.key === "grossReturnPct"
                        ? "Bruto, antes de costes"
                        : null
                  }
                />
              ))}
            </div>
            {study.validationStatus === "BLOCKED" ? (
              <p
                className="text-xs text-muted-foreground"
                data-testid="study-blocked-metrics-note"
              >
                Estudio bloqueado: los valores no disponibles se muestran como
                «Sin dato»; nunca se sustituyen por 0.
              </p>
            ) : null}
          </section>

          <StudyCapitalCharts study={study} />

          <section className="space-y-3" data-testid="study-period-returns">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="text-base font-semibold">
                Resultados por periodo y régimen
              </h3>
              <p className="text-xs text-muted-foreground">
                Días sin operaciones:{" "}
                <span data-testid="study-no-trade-days">
                  {formatMetricValue(periodReturns?.noTradeDays, "int")}
                </span>
              </p>
            </div>
            {periodReturns == null ? (
              <p className="text-sm text-muted-foreground">Sin datos</p>
            ) : (
              <div className="grid gap-3 md:grid-cols-3">
                <PeriodReturnsTable
                  title="Rentabilidad mensual"
                  items={periodReturns.monthly}
                  testId="study-monthly-returns"
                />
                <PeriodReturnsTable
                  title="Rentabilidad anual"
                  items={periodReturns.annual}
                  testId="study-annual-returns"
                />
                <PeriodReturnsTable
                  title="Resultados por régimen"
                  items={periodReturns.regimes}
                  testId="study-regime-returns"
                />
              </div>
            )}
          </section>

          <StudyOperationsAndPositions study={study} />
          <StudyDiagnostics study={study} />
        </>
      ) : null}

      {view === "walk-forward" ? <StudyWalkForwardView study={study} /> : null}
      {view === "evidence" ? <StudyEvidenceView study={study} /> : null}

      {study.validationStatus === "BLOCKED" && view === "detail" ? (
        <p className="text-xs text-muted-foreground">
          Motivo de bloqueo:{" "}
          {study.validationReason ?? STUDY_STATUS_MESSAGES.pitBlocked}
        </p>
      ) : null}
    </div>
  );
}

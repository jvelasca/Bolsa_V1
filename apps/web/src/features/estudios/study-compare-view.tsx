/**
 * Comparador de estudios: condiciones homogéneas, advertencia de no
 * comparabilidad, ranking sólo entre estudios elegibles y series con huecos.
 */

import {
  StudyOverlayChart,
  SeriesStatusBadge,
} from "@/features/estudios/study-charts";
import {
  compareStudyConditions,
  downloadStudyExport,
  formatStudyAmount,
  formatStudyMetric,
  formatStudyPct,
  rankStudies,
  STUDY_GAP,
  STUDY_STATUS_MESSAGES,
  studySeriesStatus,
  translateStudyCode,
  validationStatusLabel,
  type StudyViewModel,
} from "@/features/estudios/study-model";

const COMPARE_METRICS = [
  { key: "netReturnPct", label: "Rentabilidad neta", kind: "pct" },
  { key: "maxDrawdownPct", label: "Drawdown máximo", kind: "pct" },
  { key: "sharpe", label: "Sharpe", kind: "ratio" },
  { key: "profitFactor", label: "Profit Factor", kind: "ratio" },
  { key: "trades", label: "Operaciones", kind: "int" },
  { key: "independentPeriods", label: "Periodos independientes", kind: "int" },
] as const;

export function StudyCompareView({
  studies,
  onBack,
  onOpenStudy,
}: {
  studies: StudyViewModel[];
  onBack: () => void;
  onOpenStudy: (studyId: string) => void;
}) {
  const { comparable, differences } = compareStudyConditions(studies);
  const ranks = rankStudies(studies);
  const warningCodes = Array.from(
    new Set(
      studies.flatMap((study) => [
        ...(study.diagnostics?.declaredGaps ?? []),
        ...(study.evidence?.notMeasured ?? []),
      ]),
    ),
  ).filter(
    (code) =>
      code === "mode_b_without_research_trials" ||
      code === "lab_pool_singleton_no_competition",
  );
  const winner =
    comparable && ranks.size > 0
      ? (studies.find((study) => ranks.get(study.studyId) === 1) ?? null)
      : null;

  return (
    <div className="space-y-4" data-testid="study-compare-view">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          className="rounded border border-border px-2 py-1 text-xs"
          onClick={onBack}
          data-testid="study-compare-back"
        >
          ← Volver al centro de estudios
        </button>
        <p className="text-xs text-muted-foreground">
          Comparando {studies.length} estudios · solo lectura
        </p>
      </div>

      {!comparable ? (
        <div
          role="alert"
          className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-3 text-sm"
          data-testid="study-not-comparable-warning"
        >
          <p className="font-semibold">{STUDY_STATUS_MESSAGES.notComparable}</p>
          <p className="text-xs text-muted-foreground">
            Revisa el panel de diferencias antes de extraer conclusiones.
          </p>
        </div>
      ) : (
        <p
          className="rounded-lg border border-border bg-card p-3 text-xs text-muted-foreground"
          data-testid="study-comparable-note"
        >
          Condiciones homogéneas verificadas (periodo, universo, benchmark,
          costes, divisa, política y datos).
        </p>
      )}

      {!comparable ? (
        <div
          className="overflow-x-auto rounded-lg border border-border"
          data-testid="study-differences-panel"
        >
          <table className="min-w-full text-left text-xs">
            <caption className="sr-only">
              Diferencias de condiciones entre estudios
            </caption>
            <thead className="bg-muted/30 text-muted-foreground">
              <tr>
                <th scope="col" className="px-2 py-1.5 font-medium">
                  Condición
                </th>
                {studies.map((study) => (
                  <th
                    key={study.studyId}
                    scope="col"
                    className="px-2 py-1.5 font-medium"
                  >
                    {study.name ?? study.studyId}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {differences.map((difference) => (
                <tr
                  key={difference.field}
                  className="border-t border-border/50"
                >
                  <td className="px-2 py-1.5 font-medium">
                    {difference.label}
                  </td>
                  {studies.map((study) => (
                    <td key={study.studyId} className="px-2 py-1.5">
                      {difference.values[study.studyId] ?? STUDY_GAP}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {warningCodes.length > 0 ? (
        <div
          role="alert"
          className="rounded-lg border border-amber-500/60 bg-amber-500/10 p-3 text-sm"
          data-testid="study-compare-mode-b-warning"
        >
          <p className="font-semibold">Advertencia de Modo B / competencia</p>
          <ul className="mt-1 list-disc pl-4 text-xs">
            {warningCodes.map((code) => (
              <li key={code}>{translateStudyCode(code)}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {winner ? (
        <p
          className="rounded-lg border border-primary/40 bg-primary/5 p-3 text-sm"
          data-testid="study-compare-winner"
        >
          Mejor resultado entre elegibles:{" "}
          <strong>{winner.name ?? winner.studyId}</strong>. Sólo estudios
          completos y validados participan en el orden.
        </p>
      ) : null}

      <div className="overflow-x-auto rounded-lg border border-border">
        <table
          className="min-w-full text-left text-xs"
          data-testid="study-compare-table"
        >
          <caption className="sr-only">
            Tabla comparativa de estrategias y estudios
          </caption>
          <thead className="bg-muted/30 text-muted-foreground">
            <tr>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Estudio
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Estado
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Posición
              </th>
              {COMPARE_METRICS.map((metric) => (
                <th
                  key={metric.key}
                  scope="col"
                  className="px-2 py-1.5 font-medium"
                >
                  {metric.label}
                </th>
              ))}
              <th scope="col" className="px-2 py-1.5 font-medium">
                Costes
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Calidad de datos
              </th>
              <th scope="col" className="px-2 py-1.5 font-medium">
                Acciones
              </th>
            </tr>
          </thead>
          <tbody>
            {studies.map((study) => {
              const rank = ranks.get(study.studyId);
              const notEvaluated = study.validationStatus === "NOT_RUN";
              return (
                <tr
                  key={study.studyId}
                  className="border-t border-border/50"
                  data-testid={`study-compare-row-${study.studyId}`}
                >
                  <td className="px-2 py-1.5">
                    <button
                      type="button"
                      className="underline hover:text-primary"
                      onClick={() => onOpenStudy(study.studyId)}
                      data-testid={`study-compare-open-${study.studyId}`}
                    >
                      {study.name ?? study.studyId}
                    </button>
                  </td>
                  <td
                    className="px-2 py-1.5"
                    data-testid={`study-compare-status-${study.studyId}`}
                  >
                    {notEvaluated
                      ? "No evaluada"
                      : validationStatusLabel(study.validationStatus)}
                  </td>
                  <td
                    className="px-2 py-1.5"
                    data-testid={`study-rank-${study.studyId}`}
                  >
                    {notEvaluated ? "—" : rank != null ? `#${rank}` : "—"}
                  </td>
                  {COMPARE_METRICS.map((metric) => (
                    <td key={metric.key} className="px-2 py-1.5">
                      {formatStudyMetric(study, metric.key, metric.kind)}
                    </td>
                  ))}
                  <td className="px-2 py-1.5">
                    {study.metrics.costs != null
                      ? formatStudyAmount(study.metrics.costs, study.currency)
                      : (study.costs ?? STUDY_GAP)}
                  </td>
                  <td className="px-2 py-1.5">
                    {study.dataQuality
                      ? `PIT: ${
                          study.dataQuality.sectorPitStatus
                            ? validationStatusLabel(
                                study.dataQuality.sectorPitStatus,
                              )
                            : STUDY_GAP
                        } · ADV20: ${formatStudyPct(study.dataQuality.adv20Coverage)}`
                      : STUDY_GAP}
                  </td>
                  <td className="px-2 py-1.5">
                    <button
                      type="button"
                      className="rounded border border-border px-2 py-0.5 text-[11px]"
                      onClick={() => downloadStudyExport(study)}
                    >
                      Exportar JSON
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <section className="space-y-3" data-testid="study-compare-curves-section">
        <h3 className="text-base font-semibold">Equity curves superpuestas</h3>
        <ul className="space-y-1 text-xs" data-testid="study-compare-legend">
          {studies.map((study) => (
            <li
              key={study.studyId}
              className="flex flex-wrap items-center gap-2"
              data-testid={`study-compare-legend-${study.studyId}`}
            >
              <span className="font-medium">{study.name ?? study.studyId}</span>
              <SeriesStatusBadge points={study.series?.equity ?? null} />
              <span>
                Divisa: {study.series?.currency ?? study.currency ?? STUDY_GAP}
              </span>
              <span className="text-muted-foreground">
                {studySeriesStatus(study.series?.equity ?? null) === "complete"
                  ? "datos completos"
                  : studySeriesStatus(study.series?.equity ?? null) ===
                      "partial"
                    ? "serie parcial"
                    : "serie ausente"}
              </span>
            </li>
          ))}
        </ul>
        <StudyOverlayChart
          series={studies.map((study) => ({
            studyId: study.studyId,
            points: study.series?.equity ?? null,
            currency: study.series?.currency ?? study.currency ?? null,
          }))}
        />
      </section>

      <section
        className="space-y-3"
        data-testid="study-compare-drawdown-section"
      >
        <h3 className="text-base font-semibold">Comparación de drawdown</h3>
        <ul className="space-y-1 text-xs">
          {studies.map((study) => (
            <li
              key={study.studyId}
              className="flex flex-wrap items-center gap-2"
            >
              <span className="font-medium">{study.name ?? study.studyId}</span>
              <SeriesStatusBadge points={study.series?.drawdown ?? null} />
              <span>
                Drawdown máximo:{" "}
                {formatStudyMetric(study, "maxDrawdownPct", "pct")}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

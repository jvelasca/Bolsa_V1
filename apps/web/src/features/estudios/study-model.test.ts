/**
 * Matriz Vitest — parser y contrato de datos (UI-DATA-01..16, UI-DATE-03).
 */

import { describe, expect, it } from "vitest";
import {
  compareStudyConditions,
  formatMetricValue,
  formatStudyAmount,
  formatStudyMetric,
  formatStudyPct,
  formatStudyTimestamp,
  isPoolCompetitive,
  isStudyComplete,
  isValidIsoDate,
  modeBWarningCodes,
  parseStudyCatalog,
  parseStudyViewModel,
  poolCompetitionLabel,
  rankStudies,
  sanitizeStudyData,
  serializeStudyExport,
  studyCheckCounts,
  studyCurveSegments,
  studyEvidenceGaps,
  studyExportObject,
  studyIncompleteReasons,
  studyMetricValue,
  studySeriesStatus,
  translateStudyCode,
  type StudyViewModel,
} from "@/features/estudios/study-model";
import {
  makeCatalogRaw,
  makeSeries,
  makeStudyRaw,
} from "@/features/estudios/study-test-fixtures";

function parseOk(raw: unknown): StudyViewModel {
  const result = parseStudyViewModel(raw);
  if (!result.ok) throw new Error(result.error);
  return result.study;
}

describe("study-model — contrato de datos", () => {
  it("UI-DATA-01: ausencia, null y campos ausentes se muestran como «Sin datos»/«Sin dato», nunca 0", () => {
    const missingMetrics = parseOk(makeStudyRaw({ metrics: undefined }));
    expect(missingMetrics.metrics).toEqual({});
    expect(formatStudyMetric(missingMetrics, "netReturnPct", "pct")).toBe(
      "Sin dato",
    );
    expect(studyMetricValue(missingMetrics, "netReturnPct")).toBeNull();
    expect(studyIncompleteReasons(missingMetrics)).toContain(
      "métricas sin datos",
    );

    const nullMetrics = parseOk(makeStudyRaw({ metrics: null }));
    expect(formatStudyMetric(nullMetrics, "trades", "int")).toBe("Sin dato");

    const absentFields = parseOk({
      ...makeStudyRaw(),
      metrics: { netReturnPct: null, sharpe: null },
      series: null,
      periodReturns: null,
      walkForward: null,
      diagnostics: null,
      evidence: null,
      dataQuality: null,
      code: null,
    });
    expect(formatStudyMetric(absentFields, "netReturnPct", "pct")).toBe(
      "Sin dato",
    );
    expect(formatStudyMetric(absentFields, "sharpe", "ratio")).toBe("Sin dato");
    expect(absentFields.series).toBeNull();
    expect(absentFields.periodReturns).toBeNull();
    expect(studyIncompleteReasons(absentFields)).toContain(
      "curva de capital sin datos",
    );
    expect(studyIncompleteReasons(absentFields).join(" ")).toContain(
      "ninguna métrica principal medida",
    );
    expect(studyEvidenceGaps(absentFields).length).toBeGreaterThan(0);

    const emptyCatalog = parseStudyCatalog(makeCatalogRaw([]));
    expect(emptyCatalog.studies).toEqual([]);
    expect(emptyCatalog.referenceDate).toBe("2026-12-17");
  });

  it("UI-DATA-02: 0 medido y colecciones vacías se distinguen de la ausencia", () => {
    const study = parseOk(
      makeStudyRaw({
        metrics: { netReturnPct: 0, trades: 0 },
        positions: {},
        fills: [],
        diagnostics: {
          ...(makeStudyRaw().diagnostics as Record<string, unknown>),
          vetoReasonCodes: [],
        },
      }),
    );
    expect(study.positions).toEqual({});
    expect(study.fills).toEqual([]);
    expect(study.diagnostics?.vetoReasonCodes).toEqual([]);
    expect(studyMetricValue(study, "netReturnPct")).toBe(0);
    expect(formatStudyMetric(study, "netReturnPct", "pct")).toBe("0,00 %");
    expect(formatStudyMetric(study, "trades", "int")).toBe("0");
    expect(formatStudyPct(0)).toBe("0,00 %");
    expect(formatStudyPct(null)).toBe("Sin dato");
    expect(formatMetricValue(0, "ratio")).toBe("0,00");

    const absent = parseOk(
      makeStudyRaw({
        positions: null,
        fills: null,
        diagnostics: {
          ...(makeStudyRaw().diagnostics as Record<string, unknown>),
          vetoReasonCodes: null,
        },
      }),
    );
    expect(absent.positions).toBeNull();
    expect(absent.fills).toBeNull();
    expect(absent.diagnostics?.vetoReasonCodes).toBeNull();
  });

  it("UI-DATA-03: NaN, infinito, string numérico y tipos inválidos no se renderizan como número válido y dejan advertencia", () => {
    const result = parseStudyViewModel(
      makeStudyRaw({
        metrics: {
          netReturnPct: Number.NaN,
          cagrPct: Number.POSITIVE_INFINITY,
          sharpe: "1.25",
          trades: 0,
        },
        dataQuality: {
          ...(makeStudyRaw().dataQuality as Record<string, unknown>),
          adv20Coverage: "98",
          barsManifestHash: 42,
        },
        universe: [1, "AAA"],
        validationStatus: "UNKNOWN",
        series: {
          equity: [
            { day: "2024-01-01", value: 100 },
            { day: "2024-01-02", value: Number.NaN },
          ],
        },
      }),
    );
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.study.metrics.netReturnPct).toBeNull();
    expect(result.study.metrics.cagrPct).toBeNull();
    expect(result.study.metrics.sharpe).toBeNull();
    expect(result.study.metrics.trades).toBe(0);
    expect(result.study.dataQuality?.adv20Coverage).toBeNull();
    expect(result.study.dataQuality?.barsManifestHash).toBeNull();
    expect(result.study.universe).toEqual(["AAA"]);
    expect(result.study.validationStatus).toBe("NOT_RUN");
    expect(result.study.series?.equity?.[1]?.value).toBeNull();
    expect(result.study.dataWarnings.join(" ")).toContain(
      "metrics.netReturnPct",
    );
    expect(result.study.dataWarnings.join(" ")).toContain(
      "dataQuality.barsManifestHash",
    );
    expect(result.study.dataWarnings.join(" ")).toContain(
      "series.equity[1].value",
    );
    expect(formatStudyMetric(result.study, "netReturnPct", "pct")).toBe(
      "Sin dato",
    );
    expect(formatStudyMetric(result.study, "trades", "int")).toBe("0");
  });

  it("rechaza fail-closed versiones desconocidas y estudios sin studyId", () => {
    const badVersion = parseStudyViewModel(
      makeStudyRaw({ schemaVersion: "dia-d-study-view-v0" }),
    );
    expect(badVersion.ok).toBe(false);
    if (!badVersion.ok)
      expect(badVersion.error).toContain("Versión de contrato");

    const noId = parseStudyViewModel(makeStudyRaw({ studyId: "" }));
    expect(noId.ok).toBe(false);

    const catalog = parseStudyCatalog({
      schemaVersion: "dia-d-study-catalog-v1",
      referenceDate: "2026-02-30",
      referenceTimezone: null,
      studies: [makeStudyRaw(), { schemaVersion: "otra" }],
    });
    expect(catalog.studies).toHaveLength(1);
    expect(catalog.invalid).toHaveLength(1);
    expect(catalog.referenceDate).toBeNull();
    expect(catalog.warnings.join(" ")).toContain("referenceDate");
  });

  it("UI-DATA-04: estudio incompleto enumera faltantes y queda como incompleto", () => {
    const study = parseOk(
      makeStudyRaw({
        dataQuality: {
          ...(makeStudyRaw().dataQuality as Record<string, unknown>),
          barsManifestHash: null,
          sectorPitStatus: "NOT_RUN",
        },
        evidence: {
          ...(makeStudyRaw().evidence as Record<string, unknown>),
          checks: [],
          policyHash: null,
        },
        metrics: { netReturnPct: 4.2 },
      }),
    );
    const missing = studyEvidenceGaps(study);
    expect(missing).toContain("manifiesto de barras");
    expect(missing).toContain("hash de política");
    expect(missing).toContain("checks de evidencia");
    expect(isStudyComplete(study)).toBe(false);
    expect(studyIncompleteReasons(study).join(" ")).toContain(
      "falta evidencia",
    );
  });

  it("UI-DATA-05 y UI-DATA-06: NOT_RUN no se evalúa y BLOCKED no es completo ni rankeable", () => {
    const notRun = parseOk(
      makeStudyRaw({
        studyId: "not-run",
        validationStatus: "NOT_RUN",
        validationReason: "Sin ejecución",
      }),
    );
    expect(isStudyComplete(notRun)).toBe(false);
    const blocked = parseOk(
      makeStudyRaw({
        studyId: "blocked",
        validationStatus: "BLOCKED",
        validationReason: "PIT bloqueado",
        dataQuality: {
          ...(makeStudyRaw().dataQuality as Record<string, unknown>),
          sectorPitStatus: "BLOCKED",
          sectorPitGaps: ["sector_2020_03"],
        },
        metrics: {},
      }),
    );
    expect(isStudyComplete(blocked)).toBe(false);
    expect(studyIncompleteReasons(blocked).join(" ")).toContain(
      "PIT bloqueado",
    );
    const ranks = rankStudies([parseOk(makeStudyRaw()), notRun, blocked]);
    expect(ranks.has("study-alpha")).toBe(true);
    expect(ranks.has("not-run")).toBe(false);
    expect(ranks.has("blocked")).toBe(false);
  });

  it("UI-DATA-07: causalidad NOT_RUN se detecta y añade motivo de incompletitud", () => {
    const study = parseOk(
      makeStudyRaw({
        evidence: {
          ...(makeStudyRaw().evidence as Record<string, unknown>),
          checks: [
            { id: "pit-sector", name: "PIT sectorial", status: "PASS" },
            {
              id: "causality",
              name: "Causalidad / lookahead",
              status: "NOT_RUN",
            },
          ],
        },
      }),
    );
    expect(studyIncompleteReasons(study)).toContain("Causalidad no ejecutada");
  });

  it("UI-DATA-08: periodos, universo, benchmark, costes, divisa o política distintos marcan no comparables", () => {
    const a = parseOk(makeStudyRaw());
    const same = parseOk(makeStudyRaw({ studyId: "study-beta" }));
    expect(compareStudyConditions([a, same]).comparable).toBe(true);

    const b = parseOk(
      makeStudyRaw({
        studyId: "study-beta",
        benchmark: "S&P 500",
        costs: "broker_costs",
        universe: ["AAA", "BBB", "CCC"],
        period: {
          t0: "2021-01-04",
          t1: "2025-12-31",
          timezone: "Europe/Madrid",
        },
      }),
    );
    const result = compareStudyConditions([a, b]);
    expect(result.comparable).toBe(false);
    expect(result.differences.map((d) => d.field)).toEqual(
      expect.arrayContaining(["period", "universe", "benchmark", "costs"]),
    );
    expect(
      result.differences.find((d) => d.field === "costs")?.values["study-beta"],
    ).toBe("broker_costs");
  });

  it("UI-DATA-09 y UI-DATA-10: operaciones abiertas se separan; sin mark se marca «Sin dato»", () => {
    const study = parseOk(
      makeStudyRaw({
        operations: [
          {
            id: "closed",
            instrument: "AAA",
            outcome: "closed",
            pnlType: "realized",
            netPnl: 100,
            currency: "EUR",
          },
          {
            id: "open",
            instrument: "CCC",
            outcome: "open",
            pnlType: "unrealized",
            netPnl: null,
            currency: "EUR",
          },
        ],
        positions: { CCC: 5 },
        marks: { CCC: null },
        diagnostics: {
          ...(makeStudyRaw().diagnostics as Record<string, unknown>),
          dataGaps: ["mark_missing:CCC"],
        },
      }),
    );
    expect(
      study.operations?.filter((op) => op.outcome === "open"),
    ).toHaveLength(1);
    expect(study.marks?.CCC).toBeNull();
    expect(formatStudyAmount(study.marks?.CCC, study.currency)).toBe(
      "Sin dato",
    );
    expect(formatStudyAmount(null, study.currency)).toBe("Sin dato");
    expect(study.diagnostics?.dataGaps).toEqual(["mark_missing:CCC"]);
  });

  it("UI-DATA-12: exportación contiene identidad, hashes, inputs, frozen, divisa, gaps y notMeasured; redacta secretos", () => {
    const study = parseOk(
      makeStudyRaw({
        diagnostics: {
          ...(makeStudyRaw().diagnostics as Record<string, unknown>),
          declaredGaps: ["lab_pool_singleton_no_competition"],
        },
        evidence: {
          ...(makeStudyRaw().evidence as Record<string, unknown>),
          notMeasured: ["mode_b_without_research_trials"],
          inputs: { lookback: 20, apiKey: "super-secret-key" },
        },
      }),
    );
    const exported = studyExportObject(study);
    expect(exported.schemaVersion).toBe("dia-d-study-view-v1");
    expect(exported.studyId).toBe("study-alpha");
    expect(exported.currency).toBe("EUR");
    expect(exported.identity).toMatchObject({
      strategyHash: "strat-hash-alpha",
      policyHash: "policy-hash-alpha",
      inputHash: "input-hash-alpha",
      bindingContextDigest: "binding-digest-alpha",
    });
    expect(exported.evidence).toMatchObject({
      frozen: { lookback: 20, maxWeight: 0.1 },
    });
    expect(exported.notMeasured).toEqual(["mode_b_without_research_trials"]);
    expect(exported.declaredGaps).toEqual([
      "lab_pool_singleton_no_competition",
    ]);
    const serialized = serializeStudyExport(study);
    expect(serialized).toContain('"apiKey": "[redacted]"');
    expect(serialized).not.toContain("super-secret-key");
    expect(sanitizeStudyData({ nested: { password: "x", ok: 1 } })).toEqual({
      nested: { password: "[redacted]", ok: 1 },
    });
  });

  it("UI-DATA-13: completed con dailyCurve vacío se conserva como curva medida vacía e incompleta", () => {
    const parsed = parseStudyViewModel(
      makeStudyRaw({ series: undefined, dailyCurve: [] }),
    );
    expect(parsed.ok).toBe(true);
    if (!parsed.ok) return;
    expect(parsed.study.series?.equity).toEqual([]);
    expect(parsed.study.runStatus).toBe("completed");
    expect(studyIncompleteReasons(parsed.study)).toContain(
      "curva de capital vacía",
    );
    expect(studySeriesStatus(parsed.study.series?.equity ?? null)).toBe(
      "absent",
    );
    expect(serializeStudyExport(parsed.study)).toContain('"equity": []');
  });

  it("UI-DATA-14 y UI-DATA-15: Modo B singleton advierte y Modo B competitivo se etiqueta sin confundirse con LAB CPCV/PBO", () => {
    const singleton = parseOk(
      makeStudyRaw({
        diagnostics: {
          ...(makeStudyRaw().diagnostics as Record<string, unknown>),
          declaredGaps: ["lab_pool_singleton_no_competition"],
        },
        evidence: {
          ...(makeStudyRaw().evidence as Record<string, unknown>),
          notMeasured: ["mode_b_without_research_trials"],
        },
        pool: {
          size: 1,
          source: "research_trials_top_k",
          maxPerSymbol: 1,
          competitive: false,
        },
      }),
    );
    expect(modeBWarningCodes(singleton)).toEqual(
      expect.arrayContaining([
        "mode_b_without_research_trials",
        "lab_pool_singleton_no_competition",
      ]),
    );
    expect(translateStudyCode("lab_pool_singleton_no_competition")).toContain(
      "un solo candidato",
    );
    expect(poolCompetitionLabel(singleton)).toContain("sin competencia");
    expect(isPoolCompetitive(singleton)).toBe(false);

    const competitive = parseOk(
      makeStudyRaw({
        pool: {
          size: 4,
          source: "research_trials_top_k",
          maxPerSymbol: 1,
          competitive: true,
        },
      }),
    );
    expect(isPoolCompetitive(competitive)).toBe(true);
    expect(poolCompetitionLabel(competitive)).toContain("N=4");
    expect(poolCompetitionLabel(competitive)).toContain(
      "no equivale a LAB CPCV/PBO completo",
    );
  });

  it("UI-DATA-16: divisa explícita se conserva; ausente queda «Sin dato» y nunca se infiere", () => {
    const eur = parseOk(makeStudyRaw());
    expect(eur.currency).toBe("EUR");
    expect(eur.series?.currency).toBe("EUR");
    expect(formatStudyAmount(1234.5, "EUR")).toBe("1234,50 EUR");
    expect(formatStudyAmount(1234.5, null)).toBe("Sin dato");
    const noCurrency = parseOk(
      makeStudyRaw({
        currency: null,
        dataQuality: {
          ...(makeStudyRaw().dataQuality as Record<string, unknown>),
          currency: null,
        },
        series: {
          ...(makeStudyRaw().series as Record<string, unknown>),
          currency: null,
        },
      }),
    );
    expect(noCurrency.currency).toBeNull();
    expect(noCurrency.series?.currency).toBeNull();
    expect(formatStudyAmount(10, noCurrency.currency)).toBe("Sin dato");
    expect(formatStudyTimestamp("2026-12-15T10:00:00Z", null)).toContain(
      "zona horaria sin dato",
    );
    expect(formatStudyTimestamp("2026-12-15T10:00:00Z", "Europe/Madrid")).toBe(
      "2026-12-15T10:00:00Z (Europe/Madrid)",
    );
  });

  it("UI-S1-02: conteo de checks separa superadas, fallidas, inconclusas, no ejecutadas, bloqueadas y omitidas", () => {
    const study = parseOk(
      makeStudyRaw({
        evidence: {
          ...(makeStudyRaw().evidence as Record<string, unknown>),
          checks: [
            { id: "a", status: "PASS" },
            { id: "b", status: "FAIL" },
            { id: "c", status: "INCONCLUSIVE" },
            { id: "d", status: "NOT_RUN" },
            { id: "e", status: "BLOCKED" },
            { id: "f", status: "SKIPPED" },
          ],
        },
      }),
    );
    expect(studyCheckCounts(study)).toEqual({
      total: 6,
      passed: 1,
      failed: 1,
      inconclusive: 1,
      notRun: 1,
      blocked: 1,
      skipped: 1,
    });
  });

  it("UI-S2-02: huecos rompen segmentos y no se interpolan", () => {
    const points = [
      { day: "2024-01-01", value: 100 },
      { day: "2024-01-02", value: 101 },
      { day: "2024-01-03", value: null },
      { day: "2024-01-04", value: 102 },
    ];
    expect(studyCurveSegments(points)).toHaveLength(2);
    expect(studySeriesStatus(points)).toBe("partial");
    expect(studySeriesStatus([])).toBe("absent");
    expect(studySeriesStatus([{ day: "2024-01-01", value: 1 }])).toBe(
      "complete",
    );
    expect(studyCurveSegments(makeSeries(5).equity)[0]?.length).toBe(5);
  });

  it("UI-DATE-03: fechas ISO válidas, bisiestos e imposibles", () => {
    expect(isValidIsoDate("2024-02-29")).toBe(true);
    expect(isValidIsoDate("2023-02-29")).toBe(false);
    expect(isValidIsoDate("2026-12-17")).toBe(true);
    expect(isValidIsoDate("2026-13-01")).toBe(false);
    expect(isValidIsoDate("2026-12-32")).toBe(false);
    expect(isValidIsoDate("17/12/2026")).toBe(false);
    expect(isValidIsoDate(null)).toBe(false);
  });
});

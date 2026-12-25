/**
 * Matriz Vitest — pantallas y componentes del centro de estudios.
 * Cubre UI-S1..S5, UI-DATA-09..16, UI-DATE-01/02, UI-ACC-01/02/04,
 * UI-RESP-01, UI-PERF-01/02 y los flujos prioritarios en nivel mock.
 */

import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  formatStudyAmount,
  formatStudyMetric,
  formatStudyPct,
  parseStudyCatalog,
  serializeStudyExport,
  type StudyCatalog,
} from "@/features/estudios/study-model";
import {
  makeCatalogRaw,
  makeSeries,
  makeStudyRaw,
} from "@/features/estudios/study-test-fixtures";
import type { EstudiosCatalogLoader } from "@/features/estudios/estudios-source";

const accountState = vi.hoisted(() => ({
  accountId: "acc-1" as string | null,
  account: { id: "acc-1" } as { id: string } | null,
  isLoading: false,
  isError: false,
  refetch: vi.fn(),
}));

const sourceMocks = vi.hoisted(() => ({
  start: vi.fn(async () => ({ ok: true })),
  cancel: vi.fn(async () => ({ ok: true })),
  resume: vi.fn(async () => ({ ok: true })),
}));

const downloadMock = vi.hoisted(() => vi.fn());

vi.mock("@/features/accounts/use-active-account", () => ({
  useActiveAccount: () => ({
    effectiveAccountId: accountState.accountId,
    account: accountState.account,
    isLoading: accountState.isLoading,
    isError: accountState.isError,
    refetch: accountState.refetch,
  }),
}));

vi.mock("@/features/estudios/estudios-source", async (importOriginal) => {
  const actual =
    await importOriginal<
      typeof import("@/features/estudios/estudios-source")
    >();
  return {
    ...actual,
    loadEstudiosCatalog: vi.fn(),
    startSyntheticStudyRun: sourceMocks.start,
    cancelStudyRun: sourceMocks.cancel,
    resumeStudyRun: sourceMocks.resume,
  };
});

vi.mock("@/features/estudios/study-model", async (importOriginal) => {
  const actual =
    await importOriginal<typeof import("@/features/estudios/study-model")>();
  return {
    ...actual,
    downloadStudyExport: downloadMock,
  };
});

import { EstudiosCenter } from "@/features/estudios/estudios-page";

function LocationProbe() {
  const location = useLocation();
  return (
    <div data-testid="location-probe">
      {location.pathname}
      {location.search}
    </div>
  );
}

function catalogOf(
  studies: unknown[],
  overrides: Record<string, unknown> = {},
): StudyCatalog {
  return parseStudyCatalog(makeCatalogRaw(studies, overrides));
}

function renderCenter(
  loader: EstudiosCatalogLoader,
  initialEntry = "/auto/analisis?tab=estudios",
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const tree = (
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <LocationProbe />
        <EstudiosCenter loader={loader} />
      </MemoryRouter>
    </QueryClientProvider>
  );
  const utils = render(tree);
  return { client, ...utils };
}

beforeEach(() => {
  accountState.accountId = "acc-1";
  accountState.account = { id: "acc-1" };
  accountState.isLoading = false;
  accountState.isError = false;
  accountState.refetch.mockReset();
  sourceMocks.start.mockClear();
  sourceMocks.cancel.mockClear();
  sourceMocks.resume.mockClear();
  downloadMock.mockClear();
});

afterEach(() => {
  cleanup();
});

describe("Centro de estudios — listado y estados", () => {
  it("UI-S1-01: muestra PASS, BLOCKED, INCONCLUSIVE, NOT_RUN y running con etiquetas comprensibles", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw(),
        makeStudyRaw({
          studyId: "study-blocked",
          name: "Beta bloqueado",
          validationStatus: "BLOCKED",
          validationReason:
            "Gate 0 PIT bloqueado: faltan los 81 registros sectoriales",
          dataQuality: {
            ...(makeStudyRaw().dataQuality as Record<string, unknown>),
            sectorPitStatus: "BLOCKED",
            sectorPitGaps: ["sector_2020_03"],
          },
        }),
        makeStudyRaw({
          studyId: "study-inconclusive",
          name: "Gamma inconcluso",
          validationStatus: "INCONCLUSIVE",
          validationReason: "Muestra insuficiente",
        }),
        makeStudyRaw({
          studyId: "study-not-run",
          name: "Delta no evaluado",
          validationStatus: "NOT_RUN",
          runStatus: "queued",
        }),
        makeStudyRaw({
          studyId: "study-running",
          name: "Épsilon en curso",
          validationStatus: "NOT_RUN",
          runStatus: "running",
        }),
      ]);
    renderCenter(loader);

    expect(await screen.findByTestId("estudios-list")).toBeInTheDocument();
    expect(screen.getByTestId("estudio-status-study-alpha")).toHaveTextContent(
      "Superado",
    );
    expect(
      screen.getByTestId("estudio-status-study-blocked"),
    ).toHaveTextContent("Bloqueado");
    expect(
      screen.getByTestId("estudio-blocked-note-study-blocked"),
    ).toHaveTextContent(/Gate 0 PIT bloqueado/);
    expect(
      screen.getByTestId("estudio-status-study-inconclusive"),
    ).toHaveTextContent("Inconcluso");
    expect(
      screen.getByTestId("estudio-status-study-not-run"),
    ).toHaveTextContent("No evaluada");
    expect(screen.getByTestId("estudio-run-study-running")).toHaveTextContent(
      "En ejecución",
    );
    expect(screen.getByTestId("estudio-run-study-alpha")).toHaveTextContent(
      "Completado",
    );
    const blockedRow = screen.getByTestId("estudio-row-study-blocked");
    expect(blockedRow.textContent).not.toContain("Superado");
    expect(screen.queryByText(/Simulación superada/i)).toBeNull();
  });

  it("UI-S1-02: separa pruebas superadas, fallidas, inconclusas, no ejecutadas, bloqueadas y omitidas", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          evidence: {
            ...(makeStudyRaw().evidence as Record<string, unknown>),
            checks: [
              { id: "c-pass", status: "PASS" },
              { id: "c-fail", status: "FAIL" },
              { id: "c-inc", status: "INCONCLUSIVE" },
              { id: "c-nr", status: "NOT_RUN" },
              { id: "c-block", status: "BLOCKED" },
              { id: "c-skip", status: "SKIPPED" },
            ],
          },
        }),
      ]);
    renderCenter(loader);

    const checks = await screen.findByTestId("estudio-checks-study-alpha");
    expect(checks).toHaveTextContent(
      "Superadas 1 · Fallidas 1 · Inconclusas 1 · No ejecutadas 1 · Bloqueadas 1 · Omitidas 1",
    );
  });

  it("UI-S1-03: sin estudios muestra estado vacío explicado, sin filas ni ceros ficticios", async () => {
    const loader: EstudiosCatalogLoader = async () => catalogOf([]);
    renderCenter(loader);

    const empty = await screen.findByTestId("estudios-empty");
    expect(empty).toHaveTextContent("Sin datos");
    expect(empty).toHaveTextContent(/prerrequisito PIT está bloqueado/);
    expect(screen.queryByTestId("estudios-list")).toBeNull();
    expect(screen.queryByText("0,00 %")).toBeNull();
  });

  it("no confunde error de carga o ausencia de cuenta con lista vacía", async () => {
    accountState.accountId = null;
    accountState.account = null;
    const loader = vi.fn(async () => catalogOf([]));
    const view = renderCenter(loader);
    expect(
      await screen.findByTestId("estudios-no-account"),
    ).toBeInTheDocument();
    expect(screen.queryByTestId("estudios-empty")).toBeNull();
    expect(loader).not.toHaveBeenCalled();
    view.unmount();

    accountState.accountId = "acc-1";
    accountState.account = { id: "acc-1" };
    const failing: EstudiosCatalogLoader = async () => {
      throw new Error("backend caído");
    };
    renderCenter(failing);
    const error = await screen.findByTestId("estudios-error");
    expect(error).toHaveTextContent("backend caído");
    expect(screen.queryByTestId("estudios-empty")).toBeNull();
    expect(screen.getByTestId("estudios-retry")).toBeInTheDocument();
  });

  it("UI-S1-04: fecha de ejecución con zona horaria declarada y «Sin dato» si falta", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw(),
        makeStudyRaw({
          studyId: "study-no-date",
          name: "Sin fecha",
          createdAt: null,
          period: { t0: "2020-01-02", t1: "2025-12-31", timezone: null },
        }),
      ]);
    renderCenter(loader);

    const row = await screen.findByTestId("estudio-row-study-no-date");
    expect(row).toHaveTextContent("Sin dato");
    const alphaRow = screen.getByTestId("estudio-row-study-alpha");
    expect(alphaRow).toHaveTextContent("2026-12-15T10:00:00Z (Europe/Madrid)");

    fireEvent.click(screen.getByTestId("estudio-open-study-no-date"));
    expect(await screen.findByTestId("study-detail-view")).toBeInTheDocument();
    expect(screen.getByTestId("study-created-at")).toHaveTextContent(
      "Sin dato",
    );
    expect(screen.getByTestId("study-period")).toHaveTextContent(
      "2020-01-02 → 2025-12-31 (Sin dato)",
    );
  });

  it("UI-DATE-01 y UI-DATE-02: la fecha de referencia viene del servidor y se actualiza al refrescar", async () => {
    let referenceDate = "2026-12-17";
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([makeStudyRaw()], {
        referenceDate,
        referenceTimezone: "Europe/Madrid",
      });
    renderCenter(loader);

    await waitFor(() => {
      expect(screen.getByTestId("estudios-reference-date")).toHaveTextContent(
        "2026-12-17 (Europe/Madrid)",
      );
    });

    referenceDate = "2026-12-18";
    fireEvent.click(screen.getByTestId("estudios-refresh"));
    await waitFor(() => {
      expect(screen.getByTestId("estudios-reference-date")).toHaveTextContent(
        "2026-12-18 (Europe/Madrid)",
      );
    });
  });

  it("UI-DATE-02: con zona horaria ausente o fecha del servidor antigua no usa el reloj del navegador", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([makeStudyRaw()], {
        referenceDate: "1999-01-01",
        referenceTimezone: null,
      });
    renderCenter(loader);
    await waitFor(() => {
      expect(screen.getByTestId("estudios-reference-date")).toHaveTextContent(
        "1999-01-01 (zona horaria sin dato)",
      );
    });
    expect(
      screen.getByTestId("estudios-reference-date").textContent,
    ).not.toContain("2026-12-17");
  });
});

describe("Centro de estudios — análisis detallado", () => {
  it("UI-S2-01 y UI-DATA-16: métricas principales con «Sin dato» y divisa explícita", async () => {
    const raw = makeStudyRaw();
    const baseSeries = makeSeries(5);
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          metrics: { netReturnPct: 12.5, trades: 0 },
        }),
        makeStudyRaw({
          studyId: "study-no-currency",
          name: "Sin divisa",
          currency: null,
          dataQuality: {
            ...(raw.dataQuality as Record<string, unknown>),
            currency: null,
          },
          series: { ...baseSeries, currency: null },
          operations: [
            {
              id: "op-no-currency",
              instrument: "AAA",
              entryPrice: 10,
              costs: 1,
              netPnl: 5,
              currency: null,
              outcome: "closed",
            },
          ],
          evidence: {
            ...(raw.evidence as Record<string, unknown>),
            frozen: { lookback: 20 },
          },
        }),
      ]);
    const view = renderCenter(
      loader,
      "/auto/analisis?tab=estudios&study=study-alpha",
    );

    expect(await screen.findByTestId("study-detail-view")).toBeInTheDocument();
    expect(screen.getByTestId("study-metric-netReturnPct")).toHaveTextContent(
      "12,50 %",
    );
    expect(screen.getByTestId("study-metric-trades")).toHaveTextContent("0");
    for (const key of [
      "grossReturnPct",
      "cagrPct",
      "maxDrawdownPct",
      "sharpe",
      "sortino",
      "profitFactor",
      "avgExposurePct",
    ]) {
      expect(screen.getByTestId(`study-metric-${key}`)).toHaveTextContent(
        "Sin dato",
      );
    }
    expect(screen.getByTestId("study-currency")).toHaveTextContent("EUR");
    expect(screen.getByTestId("study-equity-chart-currency")).toHaveTextContent(
      "Divisa: EUR",
    );
    expect(screen.getByTestId("study-realized-pnl")).toHaveTextContent("EUR");
    view.unmount();

    renderCenter(loader, "/auto/analisis?tab=estudios&study=study-no-currency");
    await screen.findByTestId("study-detail-view");
    expect(screen.getByTestId("study-currency")).toHaveTextContent("Sin dato");
    expect(screen.getByTestId("study-equity-chart-currency")).toHaveTextContent(
      "Divisa: Sin dato",
    );
    expect(screen.getByTestId("study-closed-operations")).toHaveTextContent(
      "Sin dato",
    );
    expect(screen.getByTestId("study-detail-view").textContent).not.toContain(
      "EUR",
    );
  });

  it("UI-S2-02: tres gráficos sincronizados, huecos sin interpolación y cursor compartido", async () => {
    const base = parseStudyCatalog(makeCatalogRaw([makeStudyRaw()])).studies[0];
    const series = makeSeries(6);
    const withGap = {
      ...series,
      equity: series.equity.map((point, index) =>
        index === 2 ? { ...point, value: null } : point,
      ),
    };
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          series: withGap,
          metrics: { netReturnPct: 1, trades: 1 },
        }),
      ]);
    expect(base).toBeDefined();
    renderCenter(loader, "/auto/analisis?tab=estudios&study=study-alpha");

    await screen.findByTestId("study-capital-charts");
    expect(screen.getByTestId("study-equity-chart-status")).toHaveTextContent(
      "Serie parcial (con huecos)",
    );
    expect(screen.getByTestId("study-drawdown-chart-status")).toHaveTextContent(
      "Serie completa",
    );
    expect(screen.getByTestId("study-exposure-chart-status")).toHaveTextContent(
      "Serie completa",
    );
    const svg = screen.getByTestId("study-equity-chart-svg");
    expect(svg.getAttribute("data-gap-count")).toBe("1");
    expect(screen.getByTestId("study-equity-chart-gap-2")).toBeInTheDocument();
    expect(
      screen.getByTestId("study-equity-chart-segment-0"),
    ).toBeInTheDocument();
    expect(
      screen.getByTestId("study-equity-chart-segment-1"),
    ).toBeInTheDocument();
    expect(screen.queryByTestId("study-equity-chart-segment-2")).toBeNull();

    const cursor = screen.getByTestId("study-chart-cursor");
    expect(cursor).toHaveAttribute("max", "5");
    expect(screen.getByTestId("study-chart-cursor-label")).toHaveTextContent(
      "2024-01-01",
    );
    fireEvent.change(cursor, { target: { value: "3" } });
    expect(screen.getByTestId("study-chart-cursor-label")).toHaveTextContent(
      "2024-01-04",
    );
    expect(
      screen.getByTestId("study-equity-chart-cursor-value"),
    ).toHaveTextContent(
      formatStudyAmount(series.equity[3]?.value ?? null, "EUR"),
    );
    expect(
      screen.getByTestId("study-drawdown-chart-cursor-value"),
    ).toHaveTextContent(formatStudyPct(series.drawdown[3]?.value ?? null));
    expect(
      screen.getByTestId("study-exposure-chart-cursor-value"),
    ).toHaveTextContent(formatStudyPct(series.exposure[3]?.value ?? null));
  });

  it("UI-S2-03: periodos y regímenes distinguen null, serie sin datos y cero medido", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          periodReturns: {
            monthly: [
              { label: "2024-01", returnPct: null, sampleSufficient: false },
              { label: "2024-02", returnPct: 0, sampleSufficient: true },
            ],
            annual: null,
            regimes: [],
            noTradeDays: 0,
          },
        }),
      ]);
    renderCenter(loader, "/auto/analisis?tab=estudios&study=study-alpha");

    await screen.findByTestId("study-period-returns");
    expect(screen.getByTestId("study-no-trade-days")).toHaveTextContent("0");
    expect(screen.getByTestId("study-monthly-returns")).toHaveTextContent(
      "Sin datos suficientes",
    );
    expect(screen.getByTestId("study-monthly-returns")).toHaveTextContent(
      "0,00 %",
    );
    expect(screen.getByTestId("study-annual-returns-absent")).toHaveTextContent(
      "Sin datos",
    );
    expect(
      screen.getByTestId("study-regime-returns-measured-empty"),
    ).toHaveTextContent("0 periodos medidos");
  });

  it("UI-S2-04: tabla de operaciones con columnas, motivos traducidos, realizadas y abiertas separadas", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([makeStudyRaw()]);
    renderCenter(loader, "/auto/analisis?tab=estudios&study=study-alpha");

    const closed = await screen.findByTestId("study-closed-operations");
    expect(screen.getByTestId("study-realized-pnl")).toHaveTextContent(
      "700,00 EUR",
    );
    expect(within(closed).getAllByTestId("study-operation-row")).toHaveLength(
      2,
    );
    expect(closed).toHaveTextContent("2024-01-02");
    expect(closed).toHaveTextContent("2024-01-10");
    expect(closed).toHaveTextContent("AAA");
    expect(closed).toHaveTextContent("momentum_v1");
    expect(closed).toHaveTextContent("100,00 EUR");
    expect(closed).toHaveTextContent("10");
    expect(closed).toHaveTextContent("5,00 EUR");
    expect(closed).toHaveTextContent("600,00 EUR");
    expect(closed).toHaveTextContent("595,00 EUR");
    expect(closed).toHaveTextContent("Sin señal");
    expect(closed).toHaveTextContent("Liquidez insuficiente");
    expect(closed).toHaveTextContent("Cerrada");

    const open = screen.getByTestId("study-open-positions");
    expect(within(open).getAllByTestId("study-operation-row")).toHaveLength(1);
    expect(open).toHaveTextContent("Abierta");
    expect(open).toHaveTextContent("Sin dato");
    expect(closed).not.toHaveTextContent("CCC");
  });

  it("UI-DATA-09 y UI-DATA-10: posición abierta sin mark válido muestra «Sin dato» y hueco declarado", async () => {
    const base = makeStudyRaw();
    const closedOnly = (base.operations as unknown[]).slice(0, 2);
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          operations: closedOnly,
          positions: { CCC: 5 },
          marks: { CCC: null },
          diagnostics: {
            ...(base.diagnostics as Record<string, unknown>),
            dataGaps: ["mark_missing:CCC"],
          },
        }),
      ]);
    renderCenter(loader, "/auto/analisis?tab=estudios&study=study-alpha");

    await screen.findByTestId("study-open-positions");
    const unrealized = screen.getByTestId("study-unrealized-pnl");
    expect(unrealized).toHaveTextContent("Sin dato");
    const position = screen.getByTestId("study-open-position-CCC");
    expect(position).toHaveTextContent("CCC");
    expect(position).toHaveTextContent("5");
    expect(position).toHaveTextContent("Sin dato");
    expect(position.textContent).not.toContain("0,00 EUR");
    expect(screen.getByTestId("study-data-gaps")).toHaveTextContent(
      "mark_missing:CCC",
    );
  });

  it("UI-S2-05 y UI-S2-06: diagnóstico completo, códigos traducidos en primer nivel y originales en datos técnicos", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          diagnostics: {
            vetoReasonCodes: [
              "entry_stale_data",
              "entry_stale_data",
              "liquidity",
            ],
            skippedSignals: 7,
            deferredOperations: 2,
            valuationErrors: ["valuation_error"],
            dataGaps: ["gap_2024"],
            persistenceIncidents: ["persistence_incident"],
            omittedTests: ["stress_test"],
            declaredGaps: ["lab_pool_singleton_no_competition"],
            liquidityIssues: ["illiquid_position"],
          },
        }),
      ]);
    renderCenter(loader, "/auto/analisis?tab=estudios&study=study-alpha");

    const diagnostics = await screen.findByTestId("study-diagnostics");
    expect(screen.getByTestId("study-vetos")).toHaveTextContent(
      "Datos obsoletos para abrir posición: 2",
    );
    expect(screen.getByTestId("study-vetos")).toHaveTextContent(
      "Liquidez insuficiente: 1",
    );
    expect(screen.getByTestId("study-vetos").textContent).not.toContain(
      "entry_stale_data",
    );
    expect(screen.getByTestId("study-skipped-signals")).toHaveTextContent("7");
    expect(screen.getByTestId("study-deferred-operations")).toHaveTextContent(
      "2",
    );
    expect(screen.getByTestId("study-valuation-errors")).toHaveTextContent(
      "Error de valoración",
    );
    expect(screen.getByTestId("study-data-gaps")).toHaveTextContent("gap_2024");
    expect(screen.getByTestId("study-liquidity-issues")).toHaveTextContent(
      "illiquid_position",
    );
    expect(screen.getByTestId("study-persistence-incidents")).toHaveTextContent(
      "Incidencia de persistencia",
    );
    expect(
      screen.getByTestId("study-persistence-incidents").textContent,
    ).not.toContain("persistence_incident");
    expect(screen.getByTestId("study-omitted-tests")).toHaveTextContent(
      "stress_test",
    );
    expect(screen.getByTestId("study-declared-gaps")).toHaveTextContent(
      "Pool LAB con un solo candidato: no hay competencia entre estrategias",
    );
    const technical = screen.getByTestId("study-technical-detail");
    expect(technical.tagName.toLowerCase()).toBe("details");
    expect(technical.querySelector("summary")).not.toBeNull();
    expect(
      within(diagnostics).getByTestId("study-technical-detail").textContent,
    ).toContain("entry_stale_data");
    expect(technical.textContent).toContain(
      "lab_pool_singleton_no_competition",
    );
    expect(technical.textContent).toContain("valuation_error");
    expect(technical.textContent).toContain("persistence_incident");
  });

  it("UI-DATA-14 y UI-DATA-15: advertencias honestas de Modo B singleton y etiqueta competitiva", async () => {
    const singletonLoader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          pool: {
            size: 1,
            source: "research_trials_top_k",
            maxPerSymbol: 1,
            competitive: false,
          },
          diagnostics: {
            ...(makeStudyRaw().diagnostics as Record<string, unknown>),
            declaredGaps: ["lab_pool_singleton_no_competition"],
          },
          evidence: {
            ...(makeStudyRaw().evidence as Record<string, unknown>),
            notMeasured: ["mode_b_without_research_trials"],
          },
        }),
      ]);
    const view = renderCenter(
      singletonLoader,
      "/auto/analisis?tab=estudios&study=study-alpha",
    );
    const warning = await screen.findByTestId("study-mode-b-warning");
    expect(warning).toHaveTextContent(/Modo B sin ensayos de investigación/);
    expect(warning).toHaveTextContent(/Pool LAB con un solo candidato/);
    expect(warning).toHaveTextContent(
      /No es una validación walk-forward competitiva normal/,
    );
    expect(screen.getByTestId("study-mode-b-singleton-pool")).toHaveTextContent(
      /sin competencia entre estrategias/,
    );
    view.unmount();

    const competitiveLoader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          pool: { size: 4, competitive: true, maxPerSymbol: 1 },
        }),
      ]);
    renderCenter(
      competitiveLoader,
      "/auto/analisis?tab=estudios&study=study-alpha",
    );
    const competitive = await screen.findByTestId("study-mode-b-competitive");
    expect(competitive).toHaveTextContent("Modo B competitivo (N=4)");
    expect(competitive).toHaveTextContent(
      /no equivale a LAB CPCV\/PBO completo/,
    );
    expect(screen.queryByTestId("study-mode-b-warning")).toBeNull();
  });

  it("UI-DATA-05, UI-DATA-06 y UI-DATA-07: NOT_RUN, BLOCKED PIT y causalidad no ejecutada no se presentan como validados", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          studyId: "study-blocked",
          validationStatus: "BLOCKED",
          validationReason:
            "Gate 0 PIT bloqueado: faltan registros sectoriales",
          dataQuality: {
            ...(makeStudyRaw().dataQuality as Record<string, unknown>),
            sectorPitStatus: "BLOCKED",
            sectorPitGaps: ["sector_2020_03"],
          },
          metrics: {},
          evidence: {
            ...(makeStudyRaw().evidence as Record<string, unknown>),
            checks: [
              { id: "pit-sector", name: "PIT sectorial", status: "BLOCKED" },
              {
                id: "causality",
                name: "Causalidad / lookahead",
                status: "NOT_RUN",
              },
            ],
          },
        }),
      ]);
    renderCenter(loader, "/auto/analisis?tab=estudios&study=study-blocked");

    expect(await screen.findByTestId("study-blocked-banner")).toHaveTextContent(
      /Gate 0 PIT bloqueado/,
    );
    expect(screen.getByTestId("study-validation-status")).toHaveTextContent(
      "Bloqueado",
    );
    expect(screen.getByTestId("study-incomplete-banner")).toHaveTextContent(
      /Estudio incompleto/,
    );
    const causality = screen.getByTestId("study-causality-not-run");
    expect(causality).toHaveTextContent("Causalidad no ejecutada");
    expect(causality).toHaveTextContent(
      "No se afirma «sin lookahead verificado»",
    );
    expect(causality.textContent).not.toMatch(/^Sin lookahead verificado/);
    expect(screen.getByTestId("study-metric-netReturnPct")).toHaveTextContent(
      "Sin dato",
    );
    expect(screen.getByTestId("study-blocked-metrics-note")).toHaveTextContent(
      /nunca se sustituyen por 0/,
    );

    fireEvent.click(screen.getByTestId("study-view-evidence"));
    const pitBlocked = await screen.findByTestId("study-pit-blocked");
    expect(pitBlocked).toHaveTextContent(/PIT bloqueado/);
    expect(pitBlocked).toHaveTextContent(/sector_2020_03/);
    expect(pitBlocked).toHaveTextContent(/PIT sectorial: Bloqueado/);
    expect(
      screen.queryByText(
        /Simulación superada correctamente|Completado correctamente/i,
      ),
    ).toBeNull();
    expect(screen.getByTestId("study-blocked-banner").textContent).toContain(
      "presentan como simulación superada",
    );
  });

  it("UI-DATA-01, UI-DATA-06 y UI-PERF-01: 1.000 operaciones paginadas sin bloquear la interfaz", async () => {
    const operations = Array.from({ length: 1000 }, (_, index) => ({
      id: `op-${index + 1}`,
      entryDate: "2024-01-02",
      exitDate: "2024-01-10",
      instrument: "AAA",
      strategy: "momentum_v1",
      entryPrice: 100,
      quantity: 1,
      costs: 1,
      grossPnl: 10,
      netPnl: 9,
      currency: "EUR",
      entryReasonCode: "no_signal",
      exitReasonCode: "no_signal",
      outcome: "closed",
      pnlType: "realized",
    }));
    const base = makeStudyRaw();
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          operations,
          positions: {},
          fills: [],
          diagnostics: {
            ...(base.diagnostics as Record<string, unknown>),
            vetoReasonCodes: [],
          },
        }),
      ]);
    renderCenter(loader, "/auto/analisis?tab=estudios&study=study-alpha");

    const pageInfo = await screen.findByTestId(
      "study-closed-operations-table-page-info",
    );
    expect(pageInfo).toHaveTextContent(
      "Mostrando 1–25 de 1000 · Página 1 de 40",
    );
    expect(screen.getAllByTestId("study-operation-row")).toHaveLength(25);
    expect(screen.getByTestId("study-positions-count")).toHaveTextContent(
      "0 posiciones",
    );
    expect(screen.getByTestId("study-fills-count")).toHaveTextContent(
      "0 fills",
    );

    const previous = screen.getByTestId("study-closed-operations-table-prev");
    expect(previous).toHaveAttribute("disabled");
    fireEvent.click(screen.getByTestId("study-closed-operations-table-next"));
    expect(pageInfo).toHaveTextContent(
      "Mostrando 26–50 de 1000 · Página 2 de 40",
    );
    expect(screen.getAllByTestId("study-operation-row")).toHaveLength(25);
    expect(
      screen.getByTestId("study-closed-operations-table-prev"),
    ).not.toHaveAttribute("disabled");
    for (let page = 3; page <= 40; page += 1) {
      fireEvent.click(screen.getByTestId("study-closed-operations-table-next"));
    }
    expect(pageInfo).toHaveTextContent(
      "Mostrando 976–1000 de 1000 · Página 40 de 40",
    );
    expect(screen.getAllByTestId("study-operation-row")).toHaveLength(25);
    expect(
      screen.getByTestId("study-closed-operations-table-next"),
    ).toHaveAttribute("disabled");
  });

  it("UI-PERF-02: 2.000 días de curva renderizan y el cursor responde sin bloquear", async () => {
    const series = makeSeries(2000);
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([makeStudyRaw({ series })]);
    renderCenter(loader, "/auto/analisis?tab=estudios&study=study-alpha");

    const svg = await screen.findByTestId("study-equity-chart-svg");
    expect(svg.getAttribute("data-gap-count")).toBe("0");
    expect(
      screen.getByTestId("study-equity-chart-segment-0"),
    ).toBeInTheDocument();
    const cursor = screen.getByTestId("study-chart-cursor");
    expect(cursor).toHaveAttribute("max", "1999");
    const targetIndex = 1500;
    fireEvent.change(cursor, { target: { value: String(targetIndex) } });
    expect(screen.getByTestId("study-chart-cursor-label")).toHaveTextContent(
      series.equity[targetIndex]?.day ?? "",
    );
    expect(
      screen.getByTestId("study-equity-chart-cursor-value"),
    ).toHaveTextContent(
      formatStudyAmount(series.equity[targetIndex]?.value ?? null, "EUR"),
    );
  });
});

describe("Centro de estudios — comparador", () => {
  it("UI-S3-01, UI-S3-03 y UI-S3-04: no comparables, diferencias visibles, huecos y ausencias", async () => {
    const alphaSeries = makeSeries(5);
    const betaSeries = {
      ...makeSeries(5),
      equity: makeSeries(5).equity.map((point, index) =>
        index === 2 ? { ...point, value: null } : point,
      ),
    };
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({ studyId: "study-alpha", name: "Alpha" }),
        makeStudyRaw({
          studyId: "study-beta",
          name: "Beta",
          benchmark: "S&P 500",
          costs: "broker_costs",
          universe: ["AAA", "BBB", "CCC"],
          period: {
            t0: "2021-01-04",
            t1: "2025-12-31",
            timezone: "Europe/Madrid",
          },
          metrics: {},
          series: betaSeries,
        }),
        makeStudyRaw({
          studyId: "study-gamma",
          name: "Gamma",
          series: null,
          dailyCurve: null,
          metrics: {},
        }),
      ]);
    expect(alphaSeries.equity).toHaveLength(5);
    renderCenter(
      loader,
      "/auto/analisis?tab=estudios&compare=study-alpha,study-beta,study-gamma",
    );

    const warning = await screen.findByTestId("study-not-comparable-warning");
    expect(warning).toHaveTextContent("No son directamente comparables");
    const differences = screen.getByTestId("study-differences-panel");
    expect(differences).toHaveTextContent("Periodo");
    expect(differences).toHaveTextContent("Universo");
    expect(differences).toHaveTextContent("Benchmark");
    expect(differences).toHaveTextContent("Costes");
    expect(differences).toHaveTextContent("S&P 500");
    expect(differences).toHaveTextContent("broker_costs");

    const betaRow = screen.getByTestId("study-compare-row-study-beta");
    expect(betaRow).toHaveTextContent("Sin dato");
    expect(betaRow.textContent).not.toContain("0,00 %");

    const legendAlpha = screen.getByTestId("study-compare-legend-study-alpha");
    const legendBeta = screen.getByTestId("study-compare-legend-study-beta");
    const legendGamma = screen.getByTestId("study-compare-legend-study-gamma");
    expect(legendAlpha).toHaveTextContent("completa");
    expect(legendAlpha).toHaveTextContent("Divisa: EUR");
    expect(legendBeta).toHaveTextContent("parcial");
    expect(legendBeta).toHaveTextContent("serie parcial");
    expect(legendGamma).toHaveTextContent("ausente");
    expect(legendGamma).toHaveTextContent("serie ausente");
    const curves = screen.getByTestId("study-compare-curves");
    expect(curves).toBeInTheDocument();
    expect(
      screen.getByTestId("study-compare-series-study-alpha-0"),
    ).toBeInTheDocument();
    expect(
      screen.getByTestId("study-compare-series-study-beta-0"),
    ).toBeInTheDocument();
    expect(
      screen.getByTestId("study-compare-series-study-beta-1"),
    ).toBeInTheDocument();
    expect(
      screen.queryByTestId("study-compare-series-study-gamma-0"),
    ).toBeNull();
  });

  it("UI-S3-02: estudio NOT_RUN no recibe ranking; sólo elegibles completos se ordenan", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({ studyId: "study-alpha", name: "Alpha" }),
        makeStudyRaw({
          studyId: "study-beta",
          name: "Beta mejor",
          metrics: {
            ...(makeStudyRaw().metrics as Record<string, unknown>),
            netReturnPct: 25,
          },
        }),
        makeStudyRaw({
          studyId: "study-not-run",
          name: "No evaluada",
          validationStatus: "NOT_RUN",
          validationReason: "Sin ejecutar",
        }),
      ]);
    renderCenter(
      loader,
      "/auto/analisis?tab=estudios&compare=study-alpha,study-beta,study-not-run",
    );

    await screen.findByTestId("study-compare-view");
    expect(screen.getByTestId("study-rank-study-not-run")).toHaveTextContent(
      "—",
    );
    expect(
      screen.getByTestId("study-compare-status-study-not-run"),
    ).toHaveTextContent("No evaluada");
    expect(screen.getByTestId("study-rank-study-beta")).toHaveTextContent("#1");
    expect(screen.getByTestId("study-rank-study-alpha")).toHaveTextContent(
      "#2",
    );
    expect(screen.getByTestId("study-compare-winner")).toHaveTextContent(
      "Beta mejor",
    );
    expect(
      screen.getByTestId("study-compare-winner").textContent,
    ).not.toContain("No evaluada");
  });

  it("selecciona estudios desde la lista y abre el comparador con enlace compartible", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({ studyId: "study-alpha", name: "Alpha" }),
        makeStudyRaw({ studyId: "study-beta", name: "Beta" }),
      ]);
    renderCenter(loader);
    await screen.findByTestId("estudios-list");
    const compareButton = screen.getByTestId("estudios-compare-selected");
    expect(compareButton).toHaveAttribute("disabled");
    fireEvent.click(screen.getByTestId("estudio-compare-check-study-alpha"));
    fireEvent.click(screen.getByTestId("estudio-compare-check-study-beta"));
    expect(compareButton).not.toHaveAttribute("disabled");
    fireEvent.click(compareButton);
    expect(await screen.findByTestId("study-compare-view")).toBeInTheDocument();
    expect(screen.getByTestId("location-probe")).toHaveTextContent(
      "?tab=estudios&compare=study-alpha%2Cstudy-beta",
    );
  });
});

describe("Centro de estudios — walk-forward y evidencias", () => {
  it("UI-S4-01: tabla de ventanas con candidata, periodos, OOS, drawdown, costes, calidad y cambios", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          walkForward: {
            ...(makeStudyRaw().walkForward as Record<string, unknown>),
            samplingInsufficient: true,
            notComparable: true,
          },
        }),
      ]);
    renderCenter(
      loader,
      "/auto/analisis?tab=estudios&study=study-alpha&view=walk-forward",
    );

    const table = await screen.findByTestId("study-walk-forward-table");
    expect(table).toHaveTextContent("Entrenamiento");
    expect(table).toHaveTextContent("Test");
    expect(table).toHaveTextContent("Rentabilidad OOS");
    expect(table).toHaveTextContent("Drawdown");
    expect(table).toHaveTextContent("Operaciones");
    expect(table).toHaveTextContent("Costes");
    expect(table).toHaveTextContent("Resultado");
    expect(table).toHaveTextContent("Calidad de datos");
    expect(screen.getByTestId("study-wf-window-1")).toHaveTextContent(
      "momentum_v1",
    );
    expect(screen.getByTestId("study-wf-window-1")).toHaveTextContent(
      "strat-hash-alpha",
    );
    expect(screen.getByTestId("study-wf-window-1")).toHaveTextContent(
      "2020-01-02 → 2022-12-30",
    );
    expect(screen.getByTestId("study-wf-window-1")).toHaveTextContent(
      "2023-01-02 → 2023-12-29",
    );
    expect(screen.getByTestId("study-wf-window-1")).toHaveTextContent("5,10 %");
    expect(screen.getByTestId("study-wf-window-1")).toHaveTextContent(
      "-3,20 %",
    );
    expect(screen.getByTestId("study-wf-window-1")).toHaveTextContent(
      "320,00 EUR",
    );
    expect(screen.getByTestId("study-wf-window-1")).toHaveTextContent(
      "PIT PASS",
    );
    expect(screen.getByTestId("study-wf-window-2")).toHaveTextContent(
      "momentum_v2",
    );
    expect(screen.getByTestId("study-walk-forward-changes")).toHaveTextContent(
      "Ventana 2: candidata momentum_v2",
    );
    expect(
      screen.getByTestId("study-walk-forward-sampling-warning"),
    ).toBeInTheDocument();
    expect(
      screen.getByTestId("study-walk-forward-comparability-warning"),
    ).toBeInTheDocument();
  });

  it("UI-S4-02: estudio bloqueado o sin ventanas no muestra resultados ficticios", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          validationStatus: "BLOCKED",
          validationReason: "Gate 0 PIT bloqueado",
          dataQuality: {
            ...(makeStudyRaw().dataQuality as Record<string, unknown>),
            sectorPitStatus: "BLOCKED",
          },
          walkForward: {
            ...(makeStudyRaw().walkForward as Record<string, unknown>),
            status: "BLOCKED",
            reason: "Gate 0 PIT bloqueado: no hay ventanas reales",
          },
        }),
        makeStudyRaw({
          studyId: "study-no-wf",
          name: "Sin walk-forward",
          walkForward: null,
        }),
      ]);
    const view = renderCenter(
      loader,
      "/auto/analisis?tab=estudios&study=study-alpha&view=walk-forward",
    );
    const blocked = await screen.findByTestId("study-walk-forward-blocked");
    expect(blocked).toHaveTextContent("Bloqueado");
    expect(blocked).toHaveTextContent(/Gate 0 PIT bloqueado/);
    expect(screen.queryByTestId("study-walk-forward-table")).toBeNull();
    expect(screen.queryByTestId("study-wf-window-1")).toBeNull();
    view.unmount();

    renderCenter(
      loader,
      "/auto/analisis?tab=estudios&study=study-no-wf&view=walk-forward",
    );
    const empty = await screen.findByTestId("study-walk-forward-empty");
    expect(empty).toHaveTextContent("Sin datos");
    expect(screen.queryByTestId("study-walk-forward-table")).toBeNull();
  });

  it("UI-S5-01: evidencia completa muestra manifiesto, hashes, procedencia, fechas, ADV20, divisa, huecos, congelados y auditorías", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([makeStudyRaw()]);
    renderCenter(
      loader,
      "/auto/analisis?tab=estudios&study=study-alpha&view=evidence",
    );

    await screen.findByTestId("study-evidence-view");
    expect(
      screen.getByTestId("study-evidence-bars-manifest"),
    ).toHaveTextContent("bars-hash-alpha");
    expect(screen.getByTestId("study-evidence-input-hash")).toHaveTextContent(
      "input-hash-alpha",
    );
    expect(
      screen.getByTestId("study-evidence-sector-provenance"),
    ).toHaveTextContent("Superado · Sector PIT v2");
    expect(screen.getByTestId("study-evidence-as-of")).toHaveTextContent(
      "2025-12-31",
    );
    expect(screen.getByTestId("study-evidence-retrieved-at")).toHaveTextContent(
      "2026-01-02T08:00:00Z",
    );
    expect(screen.getByTestId("study-evidence-adv20")).toHaveTextContent(
      "98,50 %",
    );
    expect(screen.getByTestId("study-evidence-currency")).toHaveTextContent(
      "EUR",
    );
    expect(screen.getByTestId("study-evidence-gaps")).toHaveTextContent(
      "0 huecos",
    );
    expect(
      screen.getByTestId("study-evidence-strategy-hash"),
    ).toHaveTextContent("strat-hash-alpha");
    expect(screen.getByTestId("study-evidence-policy-hash")).toHaveTextContent(
      "policy-hash-alpha",
    );
    expect(
      screen.getByTestId("study-evidence-binding-digest"),
    ).toHaveTextContent("binding-digest-alpha");
    expect(
      screen.getByTestId("study-evidence-code-identity"),
    ).toHaveTextContent("abc123def456 · 0.1.0 · limpio");
    expect(screen.getByTestId("study-evidence-schema")).toHaveTextContent(
      "067",
    );
    expect(screen.getByTestId("study-evidence-frozen")).toHaveTextContent(
      '"lookback": 20',
    );
    expect(screen.getByTestId("study-check-counts")).toHaveTextContent(
      "Superadas 2 · Fallidas 0 · Inconclusas 0 · No ejecutadas 0 · Bloqueadas 0 · Omitidas 0 · Total 2",
    );
    expect(screen.getByTestId("study-check-pit-sector")).toHaveTextContent(
      "Superado",
    );
    expect(screen.queryByTestId("study-evidence-incomplete")).toBeNull();
    expect(screen.queryByTestId("study-not-measured")).toBeNull();
  });

  it("UI-S5-02: evidencia incompleta enumera faltantes y no valida el resultado económico", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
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
            frozen: null,
            notMeasured: ["mode_b_without_research_trials"],
          },
        }),
      ]);
    renderCenter(
      loader,
      "/auto/analisis?tab=estudios&study=study-alpha&view=evidence",
    );

    const alert = await screen.findByTestId("study-evidence-incomplete");
    expect(alert).toHaveTextContent(/Evidencia incompleta/);
    const missing = within(alert).getByTestId("study-missing-evidence");
    expect(missing).toHaveTextContent("manifiesto de barras");
    expect(missing).toHaveTextContent("hash de política");
    expect(missing).toHaveTextContent("parámetros congelados");
    expect(missing).toHaveTextContent("checks de evidencia");
    expect(screen.getByTestId("study-incomplete-banner")).toHaveTextContent(
      /Estudio incompleto/,
    );
    expect(screen.getByTestId("study-not-measured")).toHaveTextContent(
      "mode_b_without_research_trials",
    );
    expect(screen.queryByText(/Completado correctamente/i)).toBeNull();
    expect(screen.queryByText(/Simulación superada/i)).toBeNull();
  });

  it("UI-S5-03: JSON visible coincide con la exportación y redacta secretos", async () => {
    const raw = makeStudyRaw({
      evidence: {
        ...(makeStudyRaw().evidence as Record<string, unknown>),
        inputs: {
          lookback: 20,
          apiKey: "secret-123",
          nested: { token: "abc" },
        },
        frozen: { lookback: 20, password: "p" },
      },
    });
    const parsed = parseStudyCatalog(makeCatalogRaw([raw])).studies[0];
    expect(parsed).toBeDefined();
    const loader: EstudiosCatalogLoader = async () => catalogOf([raw]);
    renderCenter(
      loader,
      "/auto/analisis?tab=estudios&study=study-alpha&view=evidence",
    );

    const jsonNode = await screen.findByTestId("study-evidence-json");
    const shown = jsonNode.textContent ?? "";
    expect(shown).toBe(serializeStudyExport(parsed!));
    expect(shown).toContain('"apiKey": "[redacted]"');
    expect(shown).toContain('"token": "[redacted]"');
    expect(shown).toContain('"password": "[redacted]"');
    expect(shown).not.toContain("secret-123");
    expect(shown).not.toContain('"token": "abc"');
    expect(shown).toContain('"lookback": 20');
    expect(shown).toContain('"currency": "EUR"');

    fireEvent.click(screen.getByTestId("study-evidence-export-button"));
    expect(downloadMock).toHaveBeenCalledTimes(1);
    const exportedStudy = downloadMock.mock.calls[0]?.[0];
    expect(serializeStudyExport(exportedStudy)).toBe(shown);
    expect(screen.getByTestId("study-view-detail")).not.toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("UI-DATA-12 y exportación desde listado: el botón exporta el estudio visible", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([makeStudyRaw()]);
    renderCenter(loader);
    await screen.findByTestId("estudios-list");
    fireEvent.click(screen.getByTestId("estudio-export-study-alpha"));
    expect(downloadMock).toHaveBeenCalledTimes(1);
    const exported = downloadMock.mock.calls[0]?.[0];
    expect(serializeStudyExport(exported)).toContain(
      '"studyId": "study-alpha"',
    );
    expect(serializeStudyExport(exported)).toContain(
      '"inputHash": "input-hash-alpha"',
    );
  });
});

describe("Centro de estudios — aislamiento, accesibilidad y responsive", () => {
  it("UI-DATA-11: cambiar de cuenta limpia selección/URL y nunca muestra datos de la cuenta anterior", async () => {
    const loaders: Record<string, StudyCatalog> = {
      "acc-1": catalogOf([
        makeStudyRaw({ studyId: "study-acc1-a", name: "A1" }),
        makeStudyRaw({ studyId: "study-acc1-b", name: "A2" }),
      ]),
      "acc-2": catalogOf([
        makeStudyRaw({
          studyId: "study-acc2",
          name: "B1",
          validationStatus: "NOT_RUN",
          runStatus: "running",
        }),
      ]),
    };
    const loader = vi.fn(async (accountId: string) => {
      const catalog = loaders[accountId];
      if (!catalog) throw new Error("cuenta desconocida");
      return catalog;
    });
    const view = renderCenter(
      loader,
      "/auto/analisis?tab=estudios&study=study-acc1-a&compare=study-acc1-a",
    );
    await screen.findByTestId("study-detail-view");
    expect(screen.getByTestId("study-detail-id")).toHaveTextContent(
      "study-acc1-a",
    );
    expect(screen.getByTestId("estudios-reference-date")).toBeInTheDocument();

    accountState.accountId = "acc-2";
    accountState.account = { id: "acc-2" };
    view.rerender(
      <QueryClientProvider client={view.client}>
        <MemoryRouter
          initialEntries={[
            "/auto/analisis?tab=estudios&study=study-acc1-a&compare=study-acc1-a",
          ]}
        >
          <LocationProbe />
          <EstudiosCenter loader={loader} />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.queryByTestId("study-detail-view")).toBeNull();
      expect(screen.getByTestId("location-probe")).toHaveTextContent(
        "/auto/analisis?tab=estudios",
      );
    });
    expect(
      await screen.findByTestId("estudio-row-study-acc2"),
    ).toBeInTheDocument();
    expect(screen.queryByTestId("estudio-row-study-acc1-a")).toBeNull();
    expect(screen.getByTestId("estudios-account-id")).toHaveTextContent(
      "Cuenta activa: acc-2",
    );
    expect(loader).toHaveBeenCalledWith("acc-1", expect.anything());
    expect(loader).toHaveBeenCalledWith("acc-2", expect.anything());
    expect(screen.queryByText("A1")).toBeNull();
  });

  it("UI-ACC-01, UI-ACC-02 y UI-ACC-04: controles etiquetados, cabeceras scope, estados no dependientes del color y ayuda en deshabilitado", async () => {
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([makeStudyRaw()]);
    renderCenter(loader);

    await screen.findByTestId("estudios-list");
    const table = screen.getByTestId("estudios-list");
    expect(table.querySelector("caption")).not.toBeNull();
    const headers = within(table).getAllByRole("columnheader");
    expect(headers.length).toBeGreaterThan(5);
    for (const header of headers) {
      expect(header).toHaveAttribute("scope", "col");
    }
    const checkbox = screen.getByRole("checkbox", {
      name: "Comparar Alpha momentum",
    });
    expect(checkbox).toBeInTheDocument();
    const compareButton = screen.getByTestId("estudios-compare-selected");
    expect(compareButton).toHaveAttribute("disabled");
    expect(compareButton).toHaveAttribute(
      "aria-describedby",
      "estudios-compare-hint",
    );
    expect(screen.getByTestId("estudios-compare-hint")).toHaveTextContent(
      "Selecciona al menos dos estudios para habilitar la comparación.",
    );
    for (const button of within(
      screen.getByTestId("estudios-center"),
    ).getAllByRole("button")) {
      expect(button.textContent?.trim().length).toBeGreaterThan(0);
    }

    fireEvent.click(screen.getByTestId("estudio-open-study-alpha"));
    await screen.findByTestId("study-detail-view");
    const slider = screen.getByRole("slider", {
      name: /Cursor temporal compartido/,
    });
    expect(slider).toHaveAttribute("aria-valuetext");
    expect(
      screen.getByRole("img", {
        name: /Evolución del capital \(equity\), 5 días, 0 huecos/,
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: /Drawdown, 5 días, 0 huecos/ }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", {
        name: /Exposición de cartera, 5 días, 0 huecos/,
      }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("study-validation-status")).toHaveTextContent(
      "Superado",
    );
    expect(screen.getByTestId("study-view-detail")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByTestId("study-view-walk-forward")).toHaveAttribute(
      "aria-pressed",
      "false",
    );
  });

  it("UI-RESP-01: tablas con scroll horizontal y gráficos fluidos con clases responsive", async () => {
    const loader: EstudiosCatalogLoader = async () => {
      const base = makeStudyRaw();
      const operations = Array.from({ length: 30 }, (_, index) => ({
        id: `op-${index}`,
        entryDate: "2024-01-02",
        exitDate: "2024-01-10",
        instrument: "AAA",
        strategy: "momentum_v1",
        entryPrice: 100,
        quantity: 1,
        costs: 1,
        grossPnl: 10,
        netPnl: 9,
        currency: "EUR",
        outcome: "closed",
        pnlType: "realized",
      }));
      return catalogOf([makeStudyRaw({ operations, metrics: base.metrics })]);
    };
    renderCenter(loader, "/auto/analisis?tab=estudios&study=study-alpha");
    await screen.findByTestId("study-detail-view");
    const listWrapper = screen
      .getByTestId("study-detail-view")
      .querySelectorAll(".overflow-x-auto");
    expect(listWrapper.length).toBeGreaterThan(0);
    const chartSvg = screen.getByTestId("study-equity-chart-svg");
    expect(chartSvg.getAttribute("class")).toContain("w-full");
    expect(chartSvg.getAttribute("viewBox")).toBe("0 0 600 160");
    const metricsGrid = screen
      .getByTestId("study-detail-analysis")
      .querySelector(".grid");
    expect(metricsGrid?.getAttribute("class")).toContain("sm:grid-cols-2");
    expect(metricsGrid?.getAttribute("class")).toContain("lg:grid-cols-3");
  });
});

describe("Centro de estudios — flujos prioritarios en nivel mock", () => {
  it("E2E-PRI-01 (mock): iniciar, cancelar y reanudar estudio sintético; perfil real bloqueado", async () => {
    let catalog = catalogOf([
      makeStudyRaw({
        studyId: "study-running",
        name: "Estudio en curso",
        runStatus: "running",
        validationStatus: "NOT_RUN",
      }),
    ]);
    const loader: EstudiosCatalogLoader = async () => catalog;
    const view = renderCenter(loader);
    await screen.findByTestId("estudios-list");

    fireEvent.click(screen.getByTestId("estudios-start-run"));
    await waitFor(() => {
      expect(sourceMocks.start).toHaveBeenCalledWith("acc-1");
    });

    fireEvent.click(screen.getByTestId("estudio-open-study-running"));
    const cancelButton = await screen.findByTestId("study-cancel-run");
    expect(cancelButton).toBeInTheDocument();
    expect(screen.getByTestId("study-profile")).toHaveTextContent(
      "Perfil: synthetic",
    );

    catalog = catalogOf([
      makeStudyRaw({
        studyId: "study-running",
        name: "Estudio cancelado",
        runStatus: "cancelled",
        validationStatus: "NOT_RUN",
      }),
    ]);
    fireEvent.click(cancelButton);
    await waitFor(() => {
      expect(sourceMocks.cancel).toHaveBeenCalledWith("acc-1", "study-running");
    });
    const resumeButton = await screen.findByTestId("study-resume-run");

    catalog = catalogOf([
      makeStudyRaw({
        studyId: "study-running",
        name: "Estudio reanudado",
        runStatus: "completed",
        validationStatus: "PASS",
      }),
    ]);
    fireEvent.click(resumeButton);
    await waitFor(() => {
      expect(sourceMocks.resume).toHaveBeenCalledWith("acc-1", "study-running");
    });
    await waitFor(() => {
      expect(screen.getByTestId("study-run-status")).toHaveTextContent(
        "Completado",
      );
    });
    view.unmount();

    const realLoader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({
          studyId: "study-real",
          profile: "real",
          runStatus: "running",
          validationStatus: "NOT_RUN",
        }),
      ]);
    renderCenter(realLoader, "/auto/analisis?tab=estudios&study=study-real");
    expect(
      await screen.findByTestId("study-real-run-blocked"),
    ).toHaveTextContent("Perfil real bloqueado hasta Gate 0 PASS");
    expect(screen.queryByTestId("study-cancel-run")).toBeNull();
    expect(screen.queryByTestId("study-resume-run")).toBeNull();
  });

  it("E2E-PRI-02 (mock): completed con curva vacía, métricas ausentes, gaps y notMeasured no se presenta como satisfactorio", async () => {
    const base = makeStudyRaw();
    const incomplete = makeStudyRaw({
      studyId: "study-incomplete",
      name: "Incompleto",
      validationStatus: "INCONCLUSIVE",
      validationReason: "Muestra insuficiente; curva vacía",
      runStatus: "completed",
      series: undefined,
      dailyCurve: [],
      metrics: { netReturnPct: null, trades: 3 },
      dataQuality: {
        ...(base.dataQuality as Record<string, unknown>),
        sectorPitStatus: "NOT_RUN",
        sectorPitGaps: ["sector_2020_03"],
      },
      diagnostics: {
        ...(base.diagnostics as Record<string, unknown>),
        dataGaps: ["gap_2024"],
        omittedTests: ["stress_test"],
        declaredGaps: ["lab_pool_singleton_no_competition"],
      },
      evidence: {
        ...(base.evidence as Record<string, unknown>),
        checks: [
          { id: "pit-sector", name: "PIT sectorial", status: "NOT_RUN" },
          {
            id: "causality",
            name: "Causalidad / lookahead",
            status: "INCONCLUSIVE",
          },
        ],
        notMeasured: ["mode_b_without_research_trials"],
        frozen: null,
      },
    });
    const loader: EstudiosCatalogLoader = async () =>
      catalogOf([
        makeStudyRaw({ studyId: "study-complete", name: "Completo" }),
        incomplete,
      ]);
    renderCenter(loader);

    const row = await screen.findByTestId("estudio-row-study-incomplete");
    expect(row).toHaveTextContent("Inconcluso");
    expect(row).toHaveTextContent("Completado");

    fireEvent.click(screen.getByTestId("estudio-open-study-incomplete"));
    await screen.findByTestId("study-detail-view");
    expect(screen.getByTestId("study-not-passed-banner")).toBeInTheDocument();
    const incompleteBanner = screen.getByTestId("study-incomplete-banner");
    expect(incompleteBanner).toHaveTextContent(/curva de capital vacía/);
    expect(incompleteBanner).toHaveTextContent(
      /falta evidencia: parámetros congelados/,
    );
    expect(screen.getByTestId("study-validation-status")).toHaveTextContent(
      "Inconcluso",
    );
    expect(screen.getByTestId("study-run-status")).toHaveTextContent(
      "Completado",
    );
    expect(screen.getByTestId("study-metric-netReturnPct")).toHaveTextContent(
      "Sin dato",
    );
    expect(screen.getByTestId("study-metric-trades")).toHaveTextContent("3");
    expect(screen.getByTestId("study-charts-empty")).toHaveTextContent(
      "Sin datos",
    );
    expect(screen.getByTestId("study-data-gaps")).toHaveTextContent("gap_2024");
    expect(screen.getByTestId("study-omitted-tests")).toHaveTextContent(
      "stress_test",
    );
    expect(screen.queryByText(/Completado correctamente/i)).toBeNull();
    expect(screen.queryByText(/Simulación superada/i)).toBeNull();

    fireEvent.click(screen.getByTestId("study-view-evidence"));
    await screen.findByTestId("study-evidence-view");
    expect(screen.getByTestId("study-evidence-incomplete")).toHaveTextContent(
      /Evidencia incompleta/,
    );
    expect(screen.getByTestId("study-evidence-gaps")).toHaveTextContent(
      "sector_2020_03",
    );
    expect(screen.getByTestId("study-evidence-gaps")).toHaveTextContent(
      "gap_2024",
    );
    expect(screen.getByTestId("study-not-measured")).toHaveTextContent(
      "mode_b_without_research_trials",
    );
    const exported = JSON.parse(
      screen.getByTestId("study-evidence-json").textContent ?? "{}",
    ) as Record<string, unknown>;
    expect(JSON.stringify(exported)).toContain('"netReturnPct":null');
    expect(JSON.stringify(exported)).not.toContain('"netReturnPct":0');
    expect(JSON.stringify(exported)).toContain(
      "mode_b_without_research_trials",
    );
    expect(JSON.stringify(exported)).toContain("gap_2024");
    expect(JSON.stringify(exported)).toContain("sector_2020_03");
    expect(JSON.stringify(exported)).toContain(
      '"notMeasured":["mode_b_without_research_trials"]',
    );
    expect(JSON.stringify(exported)).toContain('"equity":[]');
    const exportedStudy = parseStudyCatalog(makeCatalogRaw([incomplete]))
      .studies[0];
    expect(screen.getByTestId("study-evidence-json").textContent).toBe(
      serializeStudyExport(exportedStudy),
    );

    fireEvent.click(screen.getByTestId("study-back"));
    await screen.findByTestId("estudios-list");
    fireEvent.click(screen.getByTestId("estudio-compare-check-study-complete"));
    fireEvent.click(
      screen.getByTestId("estudio-compare-check-study-incomplete"),
    );
    fireEvent.click(screen.getByTestId("estudios-compare-selected"));
    await screen.findByTestId("study-compare-view");
    expect(screen.getByTestId("study-rank-study-complete")).toHaveTextContent(
      "#1",
    );
    expect(screen.getByTestId("study-rank-study-incomplete")).toHaveTextContent(
      "—",
    );
    expect(
      screen.getByTestId("study-compare-winner").textContent,
    ).not.toContain("Incompleto");
    // formatStudyMetric no debe inventar 0 para el estudio incompleto.
    expect(formatStudyMetric(exportedStudy!, "netReturnPct", "pct")).toBe(
      "Sin dato",
    );
  });
});

/**
 * Centro de estudios — E2E mock (sin backend real ni worker).
 *
 * Cubre E2E-UI-01..10, E2E-PRI-01/E2E-PRI-02 en nivel mock y comprueba
 * honestidad de estados, exportación fiel, aislamiento por cuenta, accesibilidad
 * y responsive. No acredita correspondencia con backend/PIT reales: esos flujos
 * permanecen NOT_RUN/BLOCKED hasta Gate 0 PASS y entorno aislado.
 *
 * Run (auto-starts Vite; API mocked):
 *   E2E_RUN=1 pnpm e2e -- gp-e2e-ui-estudios-mock
 */
import { test, expect, type Page, type Route } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { readFile } from "node:fs/promises";
import {
  e2eEnabled,
  E2E_SKIP_REASON,
  installAutoWorkspaceMocks,
} from "./fixtures";
import {
  makeCatalogRaw,
  makeSeries,
  makeStudyRaw,
} from "../src/features/estudios/study-test-fixtures";

type CatalogRequest = {
  accountId: string;
  method: string;
  path: string;
};

type EstudiosMockOptions = {
  getCatalog: (accountId: string) => Record<string, unknown>;
  accounts?: Record<string, unknown>[];
  onAction?: (
    action: "start" | "cancel" | "resume",
    payload: { studyId?: string; body?: unknown },
  ) => void;
  requests?: CatalogRequest[];
};

function jsonResponse(body: unknown, status = 200) {
  return {
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  };
}

function makeAccounts() {
  const base = {
    userId: "e2e-user",
    description: null,
    type: "simulated",
    status: "active",
    currency: "EUR",
    baseCurrency: "EUR",
    initialDeposit: 100_000,
    leverage: 1,
    marginCallLevelPct: null,
    settings: null,
    createdAt: "2026-01-01T00:00:00.000Z",
    updatedAt: "2026-01-01T00:00:00.000Z",
    lastActivityAt: null,
  };
  return [
    { ...base, id: "acc-a", name: "Cuenta A E2E", isDefault: true },
    { ...base, id: "acc-b", name: "Cuenta B E2E", isDefault: false },
  ];
}

async function installEstudiosMock(page: Page, options: EstudiosMockOptions) {
  await installAutoWorkspaceMocks(page);
  const requests = options.requests ?? [];

  if (options.accounts) {
    const accounts = options.accounts;
    await page.route("**/api/accounts", async (route) => {
      await route.fulfill(jsonResponse({ data: accounts }));
    });
    await page.route("**/api/accounts/*/make-default", async (route) => {
      const path = new URL(route.request().url()).pathname;
      const accountId = path.split("/")[3] ?? accounts[0]?.id;
      const account =
        accounts.find((item) => item.id === accountId) ?? accounts[0];
      await route.fulfill(jsonResponse({ data: account }));
    });
  }

  await page.route("**/api/auto/estudios**", async (route: Route) => {
    const request = route.request();
    const method = request.method().toUpperCase();
    const url = new URL(request.url());
    const path = url.pathname;
    const accountId = request.headers()["x-account-id"] ?? "";
    requests.push({ accountId, method, path });

    if (method === "GET" && path === "/api/auto/estudios") {
      await route.fulfill(jsonResponse(options.getCatalog(accountId)));
      return;
    }

    if (method === "POST" && path === "/api/auto/estudios/runs") {
      const body = request.postDataJSON() as unknown;
      options.onAction?.("start", { body });
      await route.fulfill(jsonResponse({ ok: true, runStatus: "queued" }));
      return;
    }

    if (
      method === "POST" &&
      /\/api\/auto\/estudios\/runs\/[^/]+\/(cancel|resume)$/.test(path)
    ) {
      const action = path.endsWith("/cancel") ? "cancel" : "resume";
      const studyId = decodeURIComponent(path.split("/")[5] ?? "");
      options.onAction?.(action, { studyId });
      await route.fulfill(jsonResponse({ ok: true, studyId, action }));
      return;
    }

    await route.fulfill(jsonResponse({ detail: "not_found" }, 404));
  });

  return { requests };
}

async function openEstudios(page: Page, entry = "/auto/analisis?tab=estudios") {
  await page.goto(entry);
  await expect(page.getByTestId("estudios-center")).toBeVisible();
}

function blockedStudyRaw() {
  const base = makeStudyRaw();
  return makeStudyRaw({
    studyId: "study-blocked",
    name: "Estudio bloqueado PIT",
    validationStatus: "BLOCKED",
    validationReason:
      "Gate 0 PIT bloqueado: faltan los 81 registros sectoriales históricos verificables",
    dataQuality: {
      ...(base.dataQuality as Record<string, unknown>),
      sectorPitStatus: "BLOCKED",
      sectorPitGaps: ["sector_2020_03", "sector_2021_07"],
    },
    metrics: {},
    evidence: {
      ...(base.evidence as Record<string, unknown>),
      checks: [
        { id: "pit-sector", name: "PIT sectorial", status: "BLOCKED" },
        { id: "causality", name: "Causalidad / lookahead", status: "NOT_RUN" },
      ],
    },
  });
}

function incompleteStudyRaw() {
  const base = makeStudyRaw();
  return makeStudyRaw({
    studyId: "study-incomplete",
    name: "Estudio incompleto",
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
}

async function downloadExport(page: Page, testId = "study-export-button") {
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByTestId(testId).click(),
  ]);
  const filePath = await download.path();
  expect(filePath, "download.path() debe existir").toBeTruthy();
  const text = await readFile(filePath as string, "utf8");
  return {
    filename: download.suggestedFilename(),
    text,
    json: JSON.parse(text) as Record<string, unknown>,
  };
}

async function expectNoCriticalSerious(page: Page, context: string) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  const blocking = results.violations.filter(
    (violation) =>
      violation.impact === "critical" || violation.impact === "serious",
  );
  const detail = blocking
    .map(
      (violation) =>
        `· ${violation.id} [${violation.impact}] ×${violation.nodes.length} — ${violation.help}\n    ${violation.nodes
          .slice(0, 3)
          .map((node) => node.target.join(" "))
          .join("\n    ")}`,
    )
    .join("\n");
  expect(blocking, `[${context}] ${detail}`).toEqual([]);
}

// PENDIENTE DE BACKEND: la pestaña «Estudios» está oculta hasta que exista el
// contrato real `GET/POST /api/auto/estudios`. Mantener omitido para no romper la suite.
test.describe
  .skip("GP-E2E-UI-ESTUDIOS — centro de estudios (mock, pendiente backend)", () => {
  test.beforeEach(async ({ page }) => {
    test.skip(!e2eEnabled(), E2E_SKIP_REASON);
  });

  test("E2E-UI-01: estudio sin datos muestra «Sin datos» sin rentabilidad 0 ni gráfico válido", async ({
    page,
  }) => {
    await installEstudiosMock(page, {
      getCatalog: () => makeCatalogRaw([], { referenceDate: "2026-12-17" }),
    });
    await openEstudios(page);
    const empty = page.getByTestId("estudios-empty");
    await expect(empty).toBeVisible();
    await expect(empty).toContainText("Sin datos");
    await expect(page.getByTestId("estudios-list")).toHaveCount(0);
    await expect(page.getByTestId("study-equity-chart")).toHaveCount(0);
    await expect(page.getByText("0,00 %")).toHaveCount(0);
    await expect(page.getByText("0,00 EUR")).toHaveCount(0);
  });

  test("E2E-UI-02: estudio bloqueado por PIT muestra motivo, controles afectados y no parece completado", async ({
    page,
  }) => {
    await installEstudiosMock(page, {
      getCatalog: () => makeCatalogRaw([blockedStudyRaw()]),
    });
    await openEstudios(page);
    const row = page.getByTestId("estudio-row-study-blocked");
    await expect(row).toContainText("Bloqueado");
    await expect(
      page.getByTestId("estudio-blocked-note-study-blocked"),
    ).toContainText("Gate 0 PIT bloqueado");
    await page.getByTestId("estudio-open-study-blocked").click();
    await expect(page.getByTestId("study-detail-view")).toBeVisible();
    await expect(page.getByTestId("study-blocked-banner")).toContainText(
      "Bloqueado",
    );
    await expect(page.getByTestId("study-validation-status")).toContainText(
      "Bloqueado",
    );
    await expect(page.getByTestId("study-metric-netReturnPct")).toContainText(
      "Sin dato",
    );
    await expect(page.getByTestId("study-metric-trades")).toContainText(
      "Sin dato",
    );
    await expect(page.getByTestId("study-causality-not-run")).toContainText(
      "Causalidad no ejecutada",
    );
    await page.getByTestId("study-view-evidence").click();
    const blocked = page.getByTestId("study-pit-blocked");
    await expect(blocked).toBeVisible();
    await expect(blocked).toContainText("PIT bloqueado");
    await expect(blocked).toContainText("sector_2020_03");
    await expect(blocked).toContainText("PIT sectorial: Bloqueado");
    await expect(
      page.getByText("Simulación superada correctamente", { exact: true }),
    ).toHaveCount(0);
  });

  test("E2E-UI-03: completed con dailyCurve vacío advierte resultado incompleto y exporta huecos", async ({
    page,
  }) => {
    await installEstudiosMock(page, {
      getCatalog: () => makeCatalogRaw([incompleteStudyRaw()]),
    });
    await openEstudios(page);
    await page.getByTestId("estudio-open-study-incomplete").click();
    await expect(page.getByTestId("study-detail-view")).toBeVisible();
    await expect(page.getByTestId("study-run-status")).toContainText(
      "Completado",
    );
    await expect(page.getByTestId("study-validation-status")).toContainText(
      "Inconcluso",
    );
    const banner = page.getByTestId("study-incomplete-banner");
    await expect(banner).toContainText("curva de capital vacía");
    await expect(page.getByTestId("study-charts-empty")).toContainText(
      "Sin datos",
    );
    await expect(page.getByTestId("study-metric-netReturnPct")).toContainText(
      "Sin dato",
    );
    await expect(page.getByTestId("study-data-gaps")).toContainText("gap_2024");
    const exported = await downloadExport(page);
    expect(exported.filename).toBe("estudio-study-incomplete.json");
    expect(JSON.stringify(exported.json)).toContain('"equity":[]');
    expect(JSON.stringify(exported.json)).toContain("gap_2024");
    expect(JSON.stringify(exported.json)).toContain(
      "mode_b_without_research_trials",
    );
    expect(JSON.stringify(exported.json)).not.toContain('"netReturnPct":0');
  });

  test("E2E-UI-04: comparar estudios con periodos/universo distintos advierte y muestra diferencias", async ({
    page,
  }) => {
    const beta = makeStudyRaw({
      studyId: "study-beta",
      name: "Beta distinto",
      benchmark: "S&P 500",
      costs: "broker_costs",
      universe: ["AAA", "BBB", "CCC"],
      period: { t0: "2021-01-04", t1: "2025-12-31", timezone: "Europe/Madrid" },
    });
    await installEstudiosMock(page, {
      getCatalog: () =>
        makeCatalogRaw([
          makeStudyRaw({ studyId: "study-alpha", name: "Alpha" }),
          beta,
        ]),
    });
    await openEstudios(page);
    await page.getByTestId("estudio-compare-check-study-alpha").check();
    await page.getByTestId("estudio-compare-check-study-beta").check();
    await page.getByTestId("estudios-compare-selected").click();
    await expect(page.getByTestId("study-compare-view")).toBeVisible();
    await expect(page).toHaveURL(/compare=study-alpha%2Cstudy-beta/);
    const warning = page.getByTestId("study-not-comparable-warning");
    await expect(warning).toBeVisible();
    await expect(warning).toContainText("No son directamente comparables");
    const differences = page.getByTestId("study-differences-panel");
    await expect(differences).toContainText("Periodo");
    await expect(differences).toContainText("Universo");
    await expect(differences).toContainText("Benchmark");
    await expect(differences).toContainText("Costes");
    await expect(differences).toContainText("S&P 500");
    await expect(differences).toContainText("broker_costs");
  });

  test("E2E-UI-05: cambio de cuenta durante polling aísla datos, URL y polling de la cuenta anterior", async ({
    page,
  }) => {
    const requests: CatalogRequest[] = [];
    const accounts = makeAccounts();
    const getCatalog = (accountId: string) =>
      accountId === "acc-a"
        ? makeCatalogRaw(
            [
              makeStudyRaw({
                studyId: "study-alpha",
                name: "Alpha cuenta A",
                runStatus: "running",
                validationStatus: "NOT_RUN",
              }),
            ],
            { referenceDate: "2026-12-17" },
          )
        : makeCatalogRaw(
            [
              makeStudyRaw({
                studyId: "study-beta",
                name: "Beta cuenta B",
                runStatus: "completed",
                validationStatus: "PASS",
              }),
            ],
            { referenceDate: "2026-12-18" },
          );
    await installEstudiosMock(page, {
      getCatalog,
      accounts,
      requests,
    });
    await page.goto("/auto/analisis?tab=estudios&study=study-alpha");
    await expect(page.getByTestId("study-detail-view")).toHaveAttribute(
      "data-study-id",
      "study-alpha",
    );
    await expect(page.getByTestId("estudios-reference-date")).toContainText(
      "2026-12-17",
    );
    await expect
      .poll(() => requests.filter((r) => r.accountId === "acc-a").length)
      .toBeGreaterThan(0);

    const selector = page.getByTestId("account-scope-selector");
    await expect(selector).toBeVisible();
    await selector.selectOption("acc-b");

    await expect(page.getByTestId("estudio-row-study-beta")).toBeVisible();
    await expect(page.getByTestId("estudio-row-study-alpha")).toHaveCount(0);
    await expect(page.getByTestId("study-detail-view")).toHaveCount(0);
    await expect(page).not.toHaveURL(/study=study-alpha/);
    await expect(page.getByTestId("estudios-reference-date")).toContainText(
      "2026-12-18",
    );
    await expect(page.getByTestId("estudios-account-id")).toContainText(
      "Cuenta activa: acc-b",
    );
    expect(requests.some((r) => r.accountId === "acc-b")).toBe(true);

    const requestsForAAfterSwitch = requests.filter(
      (r) => r.accountId === "acc-a",
    ).length;
    await page.waitForTimeout(2300);
    expect(requests.filter((r) => r.accountId === "acc-a").length).toBe(
      requestsForAAfterSwitch,
    );
  });

  test("E2E-UI-06: Modo B singleton advierte falta de competencia y la exportación conserva códigos", async ({
    page,
  }) => {
    const base = makeStudyRaw();
    await installEstudiosMock(page, {
      getCatalog: () =>
        makeCatalogRaw([
          makeStudyRaw({
            studyId: "study-singleton",
            name: "Singleton Modo B",
            pool: {
              size: 1,
              source: "research_trials_top_k",
              maxPerSymbol: 1,
              competitive: false,
            },
            diagnostics: {
              ...(base.diagnostics as Record<string, unknown>),
              declaredGaps: ["lab_pool_singleton_no_competition"],
            },
            evidence: {
              ...(base.evidence as Record<string, unknown>),
              notMeasured: ["mode_b_without_research_trials"],
            },
          }),
        ]),
    });
    await openEstudios(
      page,
      "/auto/analisis?tab=estudios&study=study-singleton",
    );
    const warning = page.getByTestId("study-mode-b-warning");
    await expect(warning).toBeVisible();
    await expect(warning).toContainText("Modo B sin ensayos de investigación");
    await expect(warning).toContainText("Pool LAB con un solo candidato");
    await expect(page.getByTestId("study-mode-b-singleton-pool")).toContainText(
      "sin competencia entre estrategias",
    );
    const exported = await downloadExport(page);
    expect(JSON.stringify(exported.json)).toContain(
      "lab_pool_singleton_no_competition",
    );
    expect(JSON.stringify(exported.json)).toContain(
      "mode_b_without_research_trials",
    );
    expect(
      JSON.stringify(
        (exported.json as { modeBWarnings?: unknown }).modeBWarnings,
      ),
    ).toContain("lab_pool_singleton_no_competition");
  });

  test("E2E-UI-07: posiciones abiertas separadas de operaciones cerradas y exportación coherente", async ({
    page,
  }) => {
    await installEstudiosMock(page, {
      getCatalog: () => makeCatalogRaw([makeStudyRaw()]),
    });
    await openEstudios(page, "/auto/analisis?tab=estudios&study=study-alpha");
    await expect(page.getByTestId("study-detail-view")).toBeVisible();
    const closed = page.getByTestId("study-closed-operations");
    const open = page.getByTestId("study-open-positions");
    await expect(closed).toContainText("Cerrada");
    await expect(closed.getByTestId("study-operation-row")).toHaveCount(2);
    await expect(open.getByTestId("study-operation-row")).toHaveCount(1);
    await expect(open).toContainText("Abierta");
    await expect(page.getByTestId("study-realized-pnl")).toContainText(
      "700,00 EUR",
    );
    await expect(page.getByTestId("study-unrealized-pnl")).toContainText(
      "Sin dato",
    );
    await expect(closed).not.toContainText("CCC");
    await expect(open).toContainText("CCC");

    const exported = await downloadExport(page);
    const json = exported.json as {
      positions?: Record<string, number>;
      operations?: { outcome?: string; netPnl?: number | null }[];
    };
    expect(json.positions).toEqual({ CCC: 5 });
    expect(
      json.operations?.filter((op) => op.outcome === "closed"),
    ).toHaveLength(2);
    expect(json.operations?.filter((op) => op.outcome === "open")).toHaveLength(
      1,
    );
    expect(
      json.operations?.find((op) => op.outcome === "open")?.netPnl,
    ).toBeNull();
  });

  test("E2E-UI-08: exportación JSON coincide con la evidencia mostrada y contiene identidad/hashes/divisa", async ({
    page,
  }) => {
    await installEstudiosMock(page, {
      getCatalog: () => makeCatalogRaw([makeStudyRaw()]),
    });
    await openEstudios(
      page,
      "/auto/analisis?tab=estudios&study=study-alpha&view=evidence",
    );
    const shown = await page.getByTestId("study-evidence-json").textContent();
    const exported = await downloadExport(page, "study-evidence-export-button");
    expect(exported.filename).toBe("estudio-study-alpha.json");
    expect(exported.text).toBe(shown);
    expect(exported.json).toMatchObject({
      schemaVersion: "dia-d-study-view-v1",
      studyId: "study-alpha",
      currency: "EUR",
    });
    expect(exported.json).toHaveProperty(
      "identity.inputHash",
      "input-hash-alpha",
    );
    expect(exported.json).toHaveProperty(
      "identity.bindingContextDigest",
      "binding-digest-alpha",
    );
    expect(exported.json).toHaveProperty("evidence.frozen.lookback", 20);
    expect(exported.json).toHaveProperty("evidence.inputs.lookback", 20);
    expect(exported.json).toHaveProperty("notMeasured");
    expect(exported.json).toHaveProperty("declaredGaps");
  });

  test("E2E-UI-09: 1.000 operaciones y 2.000 días responden con paginación y cursor", async ({
    page,
  }) => {
    const series = makeSeries(2000);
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
    await installEstudiosMock(page, {
      getCatalog: () =>
        makeCatalogRaw([
          makeStudyRaw({
            operations,
            positions: {},
            fills: [],
            series,
          }),
        ]),
    });
    await openEstudios(page, "/auto/analisis?tab=estudios&study=study-alpha");
    await expect(page.getByTestId("study-detail-view")).toBeVisible();
    const pageInfo = page.getByTestId(
      "study-closed-operations-table-page-info",
    );
    await expect(pageInfo).toContainText(
      "Mostrando 1–25 de 1000 · Página 1 de 40",
    );
    await expect(page.getByTestId("study-operation-row")).toHaveCount(25);
    await page.getByTestId("study-closed-operations-table-next").click();
    await expect(pageInfo).toContainText(
      "Mostrando 26–50 de 1000 · Página 2 de 40",
    );
    await expect(page.getByTestId("study-operation-row")).toHaveCount(25);

    const svg = page.getByTestId("study-equity-chart-svg");
    await expect(svg).toBeVisible();
    await expect(svg).toHaveAttribute("data-gap-count", "0");
    await expect(page.getByTestId("study-chart-cursor")).toHaveAttribute(
      "max",
      "1999",
    );
    await page.getByTestId("study-chart-cursor").evaluate((element, value) => {
      const input = element as HTMLInputElement;
      const descriptor = Object.getOwnPropertyDescriptor(
        HTMLInputElement.prototype,
        "value",
      );
      descriptor?.set?.call(input, String(value));
      input.dispatchEvent(new Event("input", { bubbles: true }));
    }, 1500);
    await expect(page.getByTestId("study-chart-cursor-label")).toContainText(
      series.equity[1500]?.day ?? "",
    );
    await expect(
      page.getByTestId("study-equity-chart-cursor-value"),
    ).toContainText("EUR");
  });

  test("E2E-UI-10: axe sin violaciones críticas/graves, teclado y foco visible", async ({
    page,
  }) => {
    const accounts = makeAccounts();
    await installEstudiosMock(page, {
      getCatalog: () =>
        makeCatalogRaw([
          makeStudyRaw({ studyId: "study-alpha", name: "Alpha" }),
          makeStudyRaw({
            studyId: "study-beta",
            name: "Beta",
            validationStatus: "INCONCLUSIVE",
            validationReason: "Muestra insuficiente",
          }),
        ]),
      accounts,
    });
    await openEstudios(page);
    await expectNoCriticalSerious(
      page,
      "/auto/analisis?tab=estudios (listado)",
    );

    const checkbox = page.getByTestId("estudio-compare-check-study-alpha");
    await checkbox.focus();
    await page.keyboard.press("Space");
    await expect(checkbox).toBeChecked();

    const refresh = page.getByTestId("estudios-refresh");
    await refresh.focus();
    await expect(refresh).toBeFocused();
    const focusStyle = await refresh.evaluate((element) => {
      const style = getComputedStyle(element);
      return {
        outlineStyle: style.outlineStyle,
        outlineWidth: style.outlineWidth,
      };
    });
    expect(focusStyle.outlineStyle).not.toBe("none");
    expect(focusStyle.outlineWidth).not.toBe("0px");

    await page.getByTestId("estudio-open-study-alpha").click();
    await expect(page.getByTestId("study-detail-view")).toBeVisible();
    await expectNoCriticalSerious(page, "estudio-alpha (detalle)");

    const cursor = page.getByTestId("study-chart-cursor");
    await cursor.focus();
    const cursorBefore = await page
      .getByTestId("study-chart-cursor-label")
      .textContent();
    await page.keyboard.press("ArrowRight");
    await expect(page.getByTestId("study-chart-cursor-label")).not.toHaveText(
      cursorBefore ?? "",
    );

    await page.getByTestId("study-view-walk-forward").focus();
    await page.keyboard.press("Enter");
    await expect(page.getByTestId("study-walk-forward")).toBeVisible();
    await page.getByTestId("study-view-evidence").click();
    await expect(page.getByTestId("study-evidence-view")).toBeVisible();
    await expectNoCriticalSerious(page, "estudio-alpha (evidencias)");
  });

  test("responsive: 1366×768, 1600×900, 1920×1080 y tablet sin desbordamiento horizontal", async ({
    page,
  }) => {
    await installEstudiosMock(page, {
      getCatalog: () => makeCatalogRaw([makeStudyRaw()]),
    });
    await openEstudios(page, "/auto/analisis?tab=estudios&study=study-alpha");
    await expect(page.getByTestId("study-detail-view")).toBeVisible();
    for (const viewport of [
      { width: 1366, height: 768 },
      { width: 1600, height: 900 },
      { width: 1920, height: 1080 },
      { width: 768, height: 1024 },
    ]) {
      await page.setViewportSize(viewport);
      await expect(page.getByTestId("study-metric-netReturnPct")).toBeVisible();
      await expect(page.getByTestId("study-equity-chart-svg")).toBeVisible();
      const overflow = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        clientWidth: document.documentElement.clientWidth,
      }));
      expect(
        overflow.scrollWidth,
        `overflow horizontal en ${viewport.width}×${viewport.height}`,
      ).toBeLessThanOrEqual(overflow.clientWidth + 1);
    }
  });

  test("E2E-PRI-01 (mock): iniciar, cancelar y reanudar estudio sintético; perfil real bloqueado", async ({
    page,
  }) => {
    let state: "idle" | "running" | "cancelled" | "completed" = "idle";
    const actions: { action: string; payload: unknown }[] = [];
    let catalogRaw = makeCatalogRaw([
      makeStudyRaw({
        studyId: "study-real",
        name: "Estudio perfil real",
        profile: "real",
        runStatus: "running",
        validationStatus: "NOT_RUN",
      }),
    ]);
    const buildCatalog = () => {
      const studies: unknown[] = [
        makeStudyRaw({
          studyId: "study-real",
          name: "Estudio perfil real",
          profile: "real",
          runStatus: "running",
          validationStatus: "NOT_RUN",
        }),
      ];
      if (state !== "idle") {
        studies.push(
          makeStudyRaw({
            studyId: "study-e2e-run",
            name: "Estudio sintético E2E",
            profile: "synthetic",
            runStatus:
              state === "running"
                ? "running"
                : state === "cancelled"
                  ? "cancelled"
                  : "completed",
            validationStatus: state === "completed" ? "PASS" : "NOT_RUN",
            validationReason:
              state === "cancelled" ? "Cancelado por el usuario" : null,
            metrics:
              state === "completed"
                ? makeStudyRaw().metrics
                : { netReturnPct: null, trades: null },
            series: state === "completed" ? makeSeries(5) : undefined,
            dailyCurve: [],
          }),
        );
      }
      catalogRaw = makeCatalogRaw(studies);
    };
    await installEstudiosMock(page, {
      getCatalog: () => catalogRaw,
      onAction: (action, payload) => {
        actions.push({ action, payload });
        if (action === "start") {
          state = "running";
        } else if (action === "cancel") {
          state = "cancelled";
        } else if (action === "resume") {
          state = "completed";
        }
        buildCatalog();
      },
    });
    await openEstudios(page);
    await expect(page.getByTestId("estudio-row-study-real")).toBeVisible();

    await page.getByTestId("estudios-start-run").click();
    await expect
      .poll(() => actions.some((item) => item.action === "start"))
      .toBe(true);
    const startAction = actions.find((item) => item.action === "start");
    expect(startAction?.payload).toEqual({
      body: { profile: "synthetic", mode: "B" },
    });
    const runRow = page.getByTestId("estudio-row-study-e2e-run");
    await expect(runRow).toBeVisible();
    await expect(page.getByTestId("estudio-run-study-e2e-run")).toContainText(
      "En ejecución",
    );

    await page.getByTestId("estudio-open-study-e2e-run").click();
    await expect(page.getByTestId("study-profile")).toContainText(
      "Perfil: synthetic",
    );
    const cancel = page.getByTestId("study-cancel-run");
    await expect(cancel).toBeVisible();
    await cancel.click();
    await expect
      .poll(() => actions.some((item) => item.action === "cancel"))
      .toBe(true);
    expect(actions.find((item) => item.action === "cancel")?.payload).toEqual({
      studyId: "study-e2e-run",
    });
    await expect(page.getByTestId("study-run-status")).toContainText(
      "Cancelado",
    );
    await expect(page.getByTestId("study-run-status")).not.toContainText(
      "Completado",
    );

    const resume = page.getByTestId("study-resume-run");
    await expect(resume).toBeVisible();
    await resume.click();
    await expect
      .poll(() => actions.some((item) => item.action === "resume"))
      .toBe(true);
    expect(actions.find((item) => item.action === "resume")?.payload).toEqual({
      studyId: "study-e2e-run",
    });
    await expect(page.getByTestId("study-run-status")).toContainText(
      "Completado",
    );
    await expect(page.getByTestId("study-validation-status")).toContainText(
      "Superado",
    );
    expect(actions.filter((item) => item.action === "start")).toHaveLength(1);
    expect(actions.filter((item) => item.action === "cancel")).toHaveLength(1);
    expect(actions.filter((item) => item.action === "resume")).toHaveLength(1);
    // Mock: no acredita worker real; el perfil real sigue bloqueado.
    await expect(page.getByTestId("study-cancel-run")).toHaveCount(0);

    await page.getByTestId("study-back").click();
    await page.getByTestId("estudio-open-study-real").click();
    await expect(page.getByTestId("study-real-run-blocked")).toContainText(
      "Perfil real bloqueado hasta Gate 0 PASS",
    );
    await expect(page.getByTestId("study-cancel-run")).toHaveCount(0);
    await expect(page.getByTestId("study-resume-run")).toHaveCount(0);
  });

  test("E2E-PRI-02 (mock): estudio completed incompleto no se presenta como satisfactorio y exporta gaps/notMeasured", async ({
    page,
  }) => {
    await installEstudiosMock(page, {
      getCatalog: () =>
        makeCatalogRaw([
          makeStudyRaw({ studyId: "study-complete", name: "Estudio completo" }),
          incompleteStudyRaw(),
        ]),
    });
    await openEstudios(page);
    const row = page.getByTestId("estudio-row-study-incomplete");
    await expect(row).toContainText("Inconcluso");
    await expect(row).toContainText("Completado");
    await page.getByTestId("estudio-open-study-incomplete").click();
    await expect(page.getByTestId("study-not-passed-banner")).toBeVisible();
    const banner = page.getByTestId("study-incomplete-banner");
    await expect(banner).toContainText("curva de capital vacía");
    await expect(banner).toContainText("parámetros congelados");
    await expect(page.getByTestId("study-validation-status")).toContainText(
      "Inconcluso",
    );
    await expect(page.getByTestId("study-run-status")).toContainText(
      "Completado",
    );
    await expect(page.getByTestId("study-metric-netReturnPct")).toContainText(
      "Sin dato",
    );
    await expect(page.getByTestId("study-metric-trades")).toContainText("3");
    await expect(page.getByTestId("study-charts-empty")).toContainText(
      "Sin datos",
    );
    await expect(page.getByTestId("study-data-gaps")).toContainText("gap_2024");
    await expect(page.getByTestId("study-omitted-tests")).toContainText(
      "stress_test",
    );
    await expect(
      page.getByText("Completado correctamente", { exact: true }),
    ).toHaveCount(0);
    await expect(
      page.getByText("Simulación superada", { exact: true }),
    ).toHaveCount(0);

    await page.getByTestId("study-view-evidence").click();
    await expect(page.getByTestId("study-evidence-incomplete")).toContainText(
      "Evidencia incompleta",
    );
    const gaps = page.getByTestId("study-evidence-gaps");
    await expect(gaps).toContainText("sector_2020_03");
    await expect(gaps).toContainText("gap_2024");
    await expect(page.getByTestId("study-not-measured")).toContainText(
      "mode_b_without_research_trials",
    );
    const shown = await page.getByTestId("study-evidence-json").textContent();
    const exported = await downloadExport(page, "study-evidence-export-button");
    expect(exported.text).toBe(shown);
    const serialized = JSON.stringify(exported.json);
    expect(serialized).toContain('"netReturnPct":null');
    expect(serialized).not.toContain('"netReturnPct":0');
    expect(serialized).toContain("mode_b_without_research_trials");
    expect(serialized).toContain("gap_2024");
    expect(serialized).toContain("sector_2020_03");
    expect(serialized).toContain('"equity":[]');

    await page.getByTestId("study-back").click();
    await page.getByTestId("estudio-compare-check-study-complete").check();
    await page.getByTestId("estudio-compare-check-study-incomplete").check();
    await page.getByTestId("estudios-compare-selected").click();
    await expect(page.getByTestId("study-compare-view")).toBeVisible();
    await expect(page.getByTestId("study-rank-study-complete")).toContainText(
      "#1",
    );
    await expect(page.getByTestId("study-rank-study-incomplete")).toContainText(
      "—",
    );
    await expect(page.getByTestId("study-compare-winner")).toContainText(
      "Estudio completo",
    );
    await expect(page.getByTestId("study-compare-winner")).not.toContainText(
      "Incompleto",
    );
  });
});

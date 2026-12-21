/**
 * MERCADO / DECISIÓN · acceso directo a DÍA-D y realimentación visible (mock).
 *
 * Recorre el viaje completo sin backend:
 * 1. En `/trading`, el chip `DÍA-D` del gráfico y el enlace de DECISIÓN apuntan al
 *    mismo `/auto/simular-valor?symbol=AAPL&instrumentId=inst-aapl&from=mercado`.
 * 2. El enlace de DECISIÓN abre el simulador con origen `desde Mercado`; al lanzar
 *    el run se muestra reproductor + panel de realimentación.
 * 3. `Volver a DECISIÓN` vuelve a `/trading`, invalida/refresca dictamen y TOP, y
 *    pinta el resumen del último viaje (veredicto, asientos, dictamen invalidado y
 *    candado virtual `activationAllowed=false`).
 * 4. Se comprueban superficies dock, maximizada y estrecha (403×900) y se guardan
 *    capturas en `docs/engineering/evidence/mercado-dia-d-2026-12-21/`.
 *
 * Run (auto-arranca Vite; API simulada):
 *   $env:E2E_RUN="1"; pnpm --filter @bolsa/web exec playwright test gp-e2e-mercado-dia-d
 * Contra servidor ya levantado:
 *   $env:PLAYWRIGHT_BASE_URL="http://localhost:5173"; pnpm --filter @bolsa/web exec playwright test gp-e2e-mercado-dia-d
 */
import { mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import AxeBuilder from "@axe-core/playwright";
import { test, expect, type Page } from "@playwright/test";
import { e2eEnabled, E2E_SKIP_REASON } from "./fixtures";
import { E2E_INSTRUMENT_ID, E2E_SYMBOL } from "./helpers/ids";
import { seedMercadoBrowserState } from "./helpers/mercado";
import {
  S5_SCENARIOS,
  installS5Scenario,
} from "./helpers/s5-decision-scenarios";

const DESKTOP = { width: 1440, height: 900 } as const;
const NARROW = { width: 403, height: 900 } as const;
const TODAY = new Date().toISOString().slice(0, 10);

const evidenceDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../../docs/engineering/evidence/mercado-dia-d-2026-12-21",
);

function saveEvidence(name: string): string {
  mkdirSync(evidenceDir, { recursive: true });
  return path.join(evidenceDir, name);
}

const OHLCV_BARS = [
  {
    timestamp: "2024-01-02T00:00:00.000Z",
    open: 118,
    high: 121,
    low: 117,
    close: 120,
    volume: 1_000_000,
    adjClose: null,
    source: "e2e",
  },
  {
    timestamp: "2024-01-03T00:00:00.000Z",
    open: 120,
    high: 123,
    low: 119,
    close: 121,
    volume: 1_000_000,
    adjClose: null,
    source: "e2e",
  },
  {
    timestamp: "2024-01-04T00:00:00.000Z",
    open: 121,
    high: 126,
    low: 120,
    close: 125,
    volume: 1_000_000,
    adjClose: null,
    source: "e2e",
  },
];

type CompletedRun = {
  id: string;
  accountId: string;
  status: string;
  payload: Record<string, unknown>;
  progress: Record<string, unknown>;
  result: Record<string, unknown>;
  error: null;
  inputHash: null;
  attempt: number;
  createdAt: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  heartbeatAt: string | null;
  created: boolean;
};

function completedRun(
  symbol: string,
  payload: Record<string, unknown>,
): CompletedRun {
  return {
    id: "value-sim-e2e",
    accountId: "default-account-seed",
    status: "completed",
    payload: { ...payload, valueSymbol: symbol, mode: payload.mode ?? "B" },
    progress: {
      day: "2024-01-04",
      index: 2,
      usedTradingDays: 3,
      requestedTradingDays: 3,
    },
    result: {
      honestyLabel: payload.mode === "A" ? "hindsight" : "walk-forward",
      studyExperiment: payload.mode === "A" ? "counterfactual" : "walk_forward",
      feedbackApplied: true,
      feedbackJournalRecorded: true,
      feedbackJournal: [
        {
          id: "ddj-e2e-1",
          action: "reweight_up",
          status: "applied",
          when: "2026-12-21T10:00:00Z",
          why: "El viaje DÍA-D confirmó neto y exceso vs B&H positivos.",
          runId: "value-sim-e2e",
          experiment: "walk_forward",
        },
      ],
      valueSymbol: symbol,
      requestedWindow: {
        t0: payload.t0 ?? "2024-01-02",
        t1: payload.t1 ?? TODAY,
        requestedTradingDays: 3,
      },
      effectiveWindow: {
        t0: payload.t0 ?? "2024-01-02",
        t1: payload.t1 ?? TODAY,
        effectiveTradingDays: 3,
        usedTradingDays: 3,
      },
      dailyCurve: [
        {
          day: "2024-01-02",
          cash: 100000,
          equity: 100000,
          positions: {},
          marks: {},
          fills: [],
          approvedBuys: [symbol],
          approvedSells: [],
          exitReasonCodes: [],
          queuedFills: [],
          vetoReasonCodes: [],
          decisions: 1,
          regime: "neutral",
        },
        {
          day: "2024-01-03",
          cash: 60000,
          equity: 101200,
          positions: { [symbol]: 10 },
          marks: { [symbol]: 120 },
          fills: [
            {
              symbol,
              side: "BUY",
              quantity: 10,
              open: 119,
              fillPrice: 120,
              commission: 1,
              decisionDay: "2024-01-02",
              decisionPrice: 118,
              cashDelta: -1201,
              status: "filled",
              exitReasonCodes: [],
            },
          ],
          approvedBuys: [symbol],
          approvedSells: [],
          exitReasonCodes: ["stop_loss"],
          queuedFills: [],
          vetoReasonCodes: [],
          decisions: 2,
          regime: "risk_off",
        },
        {
          day: "2024-01-04",
          cash: 70000,
          equity: 102500,
          positions: {},
          marks: { [symbol]: 125 },
          fills: [
            {
              symbol,
              side: "SELL",
              quantity: 10,
              open: 124,
              fillPrice: 125,
              commission: 1,
              decisionDay: "2024-01-03",
              decisionPrice: 124,
              cashDelta: 1249,
              status: "filled",
              exitReasonCodes: ["take_profit"],
            },
          ],
          approvedBuys: [],
          approvedSells: [symbol],
          exitReasonCodes: ["take_profit"],
          queuedFills: [],
          vetoReasonCodes: [],
          decisions: 1,
          regime: "risk_on",
        },
      ],
      metrics: {
        netReturnPct: 2.5,
        maxDrawdownPct: -1.2,
        sharpeRatio: 1.1,
        buyHoldReturnPct: 1.0,
        excessVsBuyHoldPct: 1.5,
        returnBasis: "net_reference_costs",
        curveBasis: "mark_to_market",
        closedRoundTrips: [{ symbol }],
      },
      valueVerdict: {
        verdict: "CONFIRMED",
        signal: "dia_d_confirmed",
        reason: "beats_buy_and_hold",
        netReturnPct: 2.5,
        excessVsBuyHoldPct: 1.5,
        closedRoundTrips: 1,
        minClosedRoundTrips: 1,
        strategyDefinitionId: "def-e2e",
        strategyVersion: "1",
        source: "server",
      },
      feedbackActions: [
        {
          kind: "reweight_up",
          applied: true,
          reason: "in_sim",
          weightMultiplier: 1.1,
        },
        {
          kind: "replace_finalist_1",
          applied: true,
          reason: "walk_forward_preset",
        },
      ],
      notes: ["DINERO VIRTUAL · no escribe política activa."],
    },
    error: null,
    inputHash: null,
    attempt: 1,
    createdAt: null,
    startedAt: null,
    finishedAt: null,
    heartbeatAt: null,
    created: true,
  };
}

type LatestFeedback = {
  runId: string;
  symbol: string;
  instrumentId: string | null;
  diaD: string | null;
  today: string | null;
  studyExperiment: string | null;
  createdAt: string | null;
  finishedAt: string | null;
  valueVerdict: Record<string, unknown> | null;
  feedbackApplied: boolean | null;
  feedbackJournalRecorded: boolean | null;
  feedbackSkipReason: string | null;
  feedbackJournal: Record<string, unknown>[];
  dictamenReview: Record<string, unknown> | null;
  requestedWindow: Record<string, unknown> | null;
  effectiveWindow: Record<string, unknown> | null;
  activationAllowed: boolean;
};

function latestFromRun(
  symbol: string,
  instrumentId: string | null,
  run: CompletedRun,
): LatestFeedback {
  const payload = run.payload;
  const result = run.result;
  return {
    runId: run.id,
    symbol,
    instrumentId:
      typeof payload.valueInstrumentId === "string"
        ? payload.valueInstrumentId
        : instrumentId,
    diaD: typeof payload.t0 === "string" ? payload.t0 : "2024-01-02",
    today: typeof payload.t1 === "string" ? payload.t1 : TODAY,
    studyExperiment:
      typeof result.studyExperiment === "string"
        ? result.studyExperiment
        : null,
    createdAt: null,
    finishedAt: "2026-12-21T10:00:00.000Z",
    valueVerdict:
      result.valueVerdict && typeof result.valueVerdict === "object"
        ? (result.valueVerdict as Record<string, unknown>)
        : null,
    feedbackApplied: true,
    feedbackJournalRecorded: true,
    feedbackSkipReason: null,
    feedbackJournal: [
      {
        id: "ddj-e2e-1",
        action: "reweight_up",
        status: "applied",
        why: "El viaje DÍA-D confirmó neto y exceso vs B&H positivos.",
      },
      {
        id: "ddj-e2e-2",
        action: "replace_finalist_1",
        status: "applied",
        why: "La Finalista #1 se sustituyó por la estrategia confirmada.",
      },
    ],
    dictamenReview: {
      invalidatedAsOf: TODAY,
      reason: "dia_d_study_feedback",
    },
    requestedWindow:
      result.requestedWindow && typeof result.requestedWindow === "object"
        ? (result.requestedWindow as Record<string, unknown>)
        : null,
    effectiveWindow:
      result.effectiveWindow && typeof result.effectiveWindow === "object"
        ? (result.effectiveWindow as Record<string, unknown>)
        : null,
    activationAllowed: false,
  };
}

function publishedTop() {
  return {
    data: {
      id: "top-e2e-feedback",
      instrumentId: E2E_INSTRUMENT_ID,
      symbol: E2E_SYMBOL,
      timeframe: "1d",
      status: "active",
      evidenceLevel: "lab_validated",
      version: 1,
      artifactType: "ART-INSTRUMENT-TOP",
      schemaVersion: "1.0.0",
      createdAt: "2026-12-21T10:00:00.000Z",
      updatedAt: "2026-12-21T10:00:00.000Z",
      coachFacts: null,
      coachHeadline: "Realimentado por viaje DÍA-D value-sim-e2e",
      periodLabel: null,
      slots: [
        {
          rank: 1,
          label: "SMA E2E confirmada",
          source: "optimized",
          score: 88,
          stars: 4,
          strategyDefinitionId: "def-e2e",
          totalReturnPct: 2.5,
        },
      ],
    },
  };
}

type DiaDDiaFeedbackState = {
  latest: LatestFeedback | null;
  currentRun: CompletedRun | null;
  published: boolean;
  latestRequests: Array<{ symbol: string | null; instrumentId: string | null }>;
  runPosts: Record<string, unknown>[];
  strategyTopRequests: number;
};

async function installMercadoDiaDMocks(
  page: Page,
  opts?: { initialLatest?: LatestFeedback | null },
): Promise<DiaDDiaFeedbackState> {
  await installS5Scenario(page, S5_SCENARIOS[0]!);

  const state: DiaDDiaFeedbackState = {
    latest: opts?.initialLatest ?? null,
    currentRun: null,
    published: Boolean(opts?.initialLatest),
    latestRequests: [],
    runPosts: [],
    strategyTopRequests: 0,
  };

  // Las rutas registradas después tienen prioridad sobre las de S5.
  await page.route("**/api/lists/estudio/quotes", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: [
          {
            id: E2E_INSTRUMENT_ID,
            symbol: E2E_SYMBOL,
            yahooSymbol: E2E_SYMBOL,
            name: "Apple E2E",
            exchange: "NASDAQ",
            currency: "USD",
            isActive: true,
            meta: {
              barCount: OHLCV_BARS.length,
              lastSync: "2024-01-04T00:00:00.000Z",
              lastClose: 125,
              changePct: 3.3,
            },
          },
        ],
      }),
    });
  });

  await page.route("**/api/portfolio-auto-policy/saved", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([]),
    });
  });

  await page.route("**/api/instruments/*/ohlcv*", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: OHLCV_BARS,
        meta: { timeframe: "1d", count: OHLCV_BARS.length },
      }),
    });
  });

  await page.route(
    "**/api/dia-d-sim/value-feedback/latest**",
    async (route) => {
      const url = new URL(route.request().url());
      state.latestRequests.push({
        symbol: url.searchParams.get("symbol"),
        instrumentId: url.searchParams.get("instrumentId"),
      });
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ data: state.latest, notes: [] }),
      });
    },
  );

  await page.route("**/api/dia-d-sim/runs**", async (route) => {
    const request = route.request();
    const method = request.method().toUpperCase();
    const pathname = new URL(request.url()).pathname;
    if (method === "POST" && pathname === "/api/dia-d-sim/runs") {
      const body = JSON.parse(request.postData() ?? "{}") as Record<
        string,
        unknown
      >;
      state.runPosts.push(body);
      const symbol =
        typeof body.valueSymbol === "string"
          ? body.valueSymbol.toUpperCase()
          : E2E_SYMBOL;
      const instrumentId =
        typeof body.valueInstrumentId === "string"
          ? body.valueInstrumentId
          : E2E_INSTRUMENT_ID;
      const run = completedRun(symbol, body);
      state.currentRun = run;
      state.latest = latestFromRun(symbol, instrumentId, run);
      state.published = true;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(run),
      });
      return;
    }
    if (method === "GET" && /^\/api\/dia-d-sim\/runs\/[^/]+$/.test(pathname)) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(state.currentRun ?? completedRun(E2E_SYMBOL, {})),
      });
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ data: { runs: [], notes: [] } }),
    });
  });

  await page.route("**/api/instruments/*/strategy-top*", async (route) => {
    state.strategyTopRequests += 1;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(state.published ? publishedTop() : { data: null }),
    });
  });

  return state;
}

async function openDecisionLabSection(
  page: Page,
  surface: "dock" | "narrow" | "maximized",
): Promise<void> {
  const sectionId = surface === "dock" ? "seguimientoDia" : "lab";
  const section = page.getByTestId(`operativa-section-${sectionId}`);
  await expect(section).toBeVisible({ timeout: 25_000 });
  // Dock: `Seguimiento del día`; maximizada/estrecha: `Seguimiento Lab`.
  // `operativa-section-lab` es la sección interior cuando el dock abre el grupo
  // que ya la contiene.
  const header = section.getByRole("button").first();
  if ((await header.getAttribute("aria-expanded")) !== "true") {
    await header.click();
  }
  await expect(section.getByTestId("decision-dia-d-sim-link")).toBeVisible();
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

async function expectNoHorizontalOverflow(
  locator: ReturnType<Page["locator"]>,
  label: string,
) {
  const metrics = await locator.evaluate((el) => ({
    scrollWidth: el.scrollWidth,
    clientWidth: el.clientWidth,
  }));
  expect(
    metrics.scrollWidth,
    `${label} desborda horizontalmente (${metrics.scrollWidth} > ${metrics.clientWidth})`,
  ).toBeLessThanOrEqual(metrics.clientWidth + 1);
}

test.describe("MERCADO / DECISIÓN · acceso DÍA-D y realimentación visible", () => {
  test.beforeEach(() => {
    test.skip(!e2eEnabled(), E2E_SKIP_REASON);
  });

  test("dock 1440×900 · DECISIÓN → DÍA-D → Volver a DECISIÓN con resumen y refresco", async ({
    page,
  }) => {
    await page.setViewportSize(DESKTOP);
    const state = await installMercadoDiaDMocks(page);
    await seedMercadoBrowserState(page, { operativaMaximized: false });

    const opinionQueryBodies: Array<Record<string, unknown>> = [];
    page.on("request", (request) => {
      if (
        request.method().toUpperCase() === "POST" &&
        new URL(request.url()).pathname ===
          "/api/instrument-daily-opinions/query"
      ) {
        try {
          opinionQueryBodies.push(
            JSON.parse(request.postData() ?? "{}") as Record<string, unknown>,
          );
        } catch {
          /* ignore non-JSON */
        }
      }
    });

    await page.goto("/trading");

    const panel = page.getByTestId("trading-operativa-panel");
    await expect(panel).toBeVisible({ timeout: 25_000 });
    await expect(panel).toHaveAttribute("data-surface", "dock");

    const chartLink = page.getByTestId("chart-dia-d-link");
    await expect(chartLink).toBeVisible({ timeout: 25_000 });

    await openDecisionLabSection(page, "dock");
    const decisionLink = page.getByTestId("decision-dia-d-sim-link");
    await expect(decisionLink).toBeVisible();
    await expect(decisionLink).toContainText(
      "Simular DÍA-D del valor (virtual)",
    );
    await expect(decisionLink).toHaveAttribute("data-symbol", E2E_SYMBOL);
    await expect(decisionLink).toHaveAttribute(
      "href",
      `/auto/simular-valor?symbol=${E2E_SYMBOL}&instrumentId=${E2E_INSTRUMENT_ID}&from=mercado`,
    );
    expect(await decisionLink.getAttribute("href")).toBe(
      await chartLink.getAttribute("href"),
    );
    expect(await decisionLink.getAttribute("aria-label")).toContain(
      `DÍA-D de ${E2E_SYMBOL}`,
    );
    await expect(page.getByTestId("decision-dia-d-doors-note")).toContainText(
      "Simular DÍA-D = película virtual por valor",
    );
    await expect(page.getByTestId("decision-dia-d-doors-note")).toContainText(
      "Verificar D→hoy = replay LAB",
    );
    await expect(
      page.getByTestId("decision-dia-d-feedback-empty"),
    ).toBeVisible();
    await expect(
      page.getByTestId("decision-dia-d-feedback-virtual-lock"),
    ).toContainText("activationAllowed=false");
    await expectNoHorizontalOverflow(panel, "panel DECISIÓN dock");

    await page.screenshot({
      path: saveEvidence("mercado-dia-d-dock-1440x900.png"),
    });
    await expectNoCriticalSerious(page, "dock con acceso DÍA-D");

    await decisionLink.click();
    await expect(page).toHaveURL(/\/auto\/simular-valor/);
    await expect(page).toHaveURL(/from=mercado/);
    await expect(page).toHaveURL(new RegExp(`symbol=${E2E_SYMBOL}`));

    await expect(page.getByTestId("simular-valor-active-value")).toContainText(
      "desde Mercado",
    );

    await page.getByTestId("value-dia-d-sim-launch").click();

    await expect(page.getByTestId("value-dia-d-movie")).toBeVisible({
      timeout: 20_000,
    });
    await expect(page.getByTestId("value-dia-d-banner-exit")).toContainText(
      "Volver a DECISIÓN",
    );
    await expect(page.getByTestId("value-dia-d-feedback")).toBeVisible();
    await expect(page.getByTestId("value-dia-d-feedback")).toContainText(
      /CONFIRMADO|Funciona/i,
    );

    // Si la película pinta botón de paso, avanzamos hasta HOY para la captura.
    const nextButton = page.getByTestId("value-dia-d-next");
    if (await nextButton.isVisible().catch(() => false)) {
      await nextButton.click();
      await nextButton.click();
    }
    await page.screenshot({
      path: saveEvidence("mercado-dia-d-simulador-1440x900.png"),
    });

    expect(state.runPosts).toHaveLength(1);
    expect(state.runPosts[0]).toMatchObject({
      valueSymbol: E2E_SYMBOL,
      valueInstrumentId: E2E_INSTRUMENT_ID,
      mode: "B",
    });

    const latestRequestCountBeforeReturn = state.latestRequests.length;
    const topRequestCountBeforeReturn = state.strategyTopRequests;

    await page.getByTestId("value-dia-d-banner-exit").click();
    await expect(page).toHaveURL(/\/trading$/);
    await expect(panel).toBeVisible({ timeout: 25_000 });
    await expect(panel).toHaveAttribute("data-surface", "dock");
    await openDecisionLabSection(page, "dock");

    const summary = page.getByTestId("decision-dia-d-feedback");
    await expect(summary).toBeVisible();
    await expect(summary).toHaveAttribute("data-verdict", "CONFIRMED");
    await expect(summary).toHaveAttribute("data-feedback-applied", "true");
    await expect(
      page.getByTestId("decision-dia-d-feedback-verdict"),
    ).toContainText("Funciona");
    await expect(page.getByTestId("decision-dia-d-feedback-net")).toHaveText(
      "+2,50 %",
    );
    await expect(page.getByTestId("decision-dia-d-feedback-excess")).toHaveText(
      "+1,50 %",
    );
    await expect(
      page.getByTestId("decision-dia-d-feedback-journal-reweight_up"),
    ).toContainText("Aplicado");
    await expect(
      page.getByTestId("decision-dia-d-feedback-journal-replace_finalist_1"),
    ).toContainText("Aplicado");
    await expect(
      page.getByTestId("decision-dia-d-feedback-dictamen-invalidated"),
    ).toContainText("invalidado");
    await expect(
      page.getByTestId("decision-dia-d-feedback-virtual-lock"),
    ).toContainText("no enciende AUTO/PAPER");
    await expect(
      page.getByTestId("decision-dia-d-feedback-virtual-lock"),
    ).toContainText("activationAllowed=false");

    // La vuelta refresca la verdad: TOP actualizado y resumen DÍA-D releído.
    await expect
      .poll(() => state.latestRequests.length)
      .toBeGreaterThan(latestRequestCountBeforeReturn);
    const latestRequest = state.latestRequests[state.latestRequests.length - 1];
    expect(latestRequest).toEqual({
      symbol: E2E_SYMBOL,
      instrumentId: E2E_INSTRUMENT_ID,
    });
    await expect
      .poll(() => state.strategyTopRequests)
      .toBeGreaterThan(topRequestCountBeforeReturn);
    await expect(
      panel.getByText(/#1 SMA E2E confirmada/).first(),
    ).toBeVisible();
    await expect
      .poll(() => opinionQueryBodies.some((body) => body.forceRefresh === true))
      .toBe(true);

    await expectNoHorizontalOverflow(panel, "panel DECISIÓN dock con resumen");
    await page.screenshot({
      path: saveEvidence("mercado-dia-d-dock-resumen-1440x900.png"),
    });
    await expectNoCriticalSerious(page, "dock con resumen DÍA-D");
  });

  test("dock 1440×900 · el chip DÍA-D del gráfico abre el mismo viaje", async ({
    page,
  }) => {
    await page.setViewportSize(DESKTOP);
    await installMercadoDiaDMocks(page);
    await seedMercadoBrowserState(page, { operativaMaximized: false });
    await page.goto("/trading");

    const chartLink = page.getByTestId("chart-dia-d-link");
    await expect(chartLink).toBeVisible({ timeout: 25_000 });
    await expect(chartLink).toContainText("DÍA-D");
    await page.screenshot({
      path: saveEvidence("mercado-dia-d-chart-chip-1440x900.png"),
    });

    await chartLink.click();
    await expect(page).toHaveURL(
      new RegExp(
        `/auto/simular-valor\\?symbol=${E2E_SYMBOL}&instrumentId=${E2E_INSTRUMENT_ID}&from=mercado$`,
      ),
    );
    await expect(page.getByTestId("simular-valor-active-value")).toContainText(
      "desde Mercado",
    );
  });

  test("maximizada 1440×900 · acceso DÍA-D y resumen visibles", async ({
    page,
  }) => {
    await page.setViewportSize(DESKTOP);
    const demoRun = completedRun(E2E_SYMBOL, {
      t0: "2024-01-02",
      t1: TODAY,
      valueInstrumentId: E2E_INSTRUMENT_ID,
      mode: "B",
    });
    const initialLatest = latestFromRun(E2E_SYMBOL, E2E_INSTRUMENT_ID, demoRun);
    await installMercadoDiaDMocks(page, { initialLatest });
    await seedMercadoBrowserState(page, { operativaMaximized: true });
    await page.goto("/trading");

    const panel = page.getByTestId("trading-operativa-panel");
    await expect(panel).toBeVisible({ timeout: 25_000 });
    await expect(panel).toHaveAttribute("data-surface", "maximized");

    await openDecisionLabSection(page, "maximized");
    const decisionLink = page.getByTestId("decision-dia-d-sim-link");
    await expect(decisionLink).toBeVisible();
    await expect(decisionLink).toHaveAttribute(
      "href",
      `/auto/simular-valor?symbol=${E2E_SYMBOL}&instrumentId=${E2E_INSTRUMENT_ID}&from=mercado`,
    );
    await expect(page.getByTestId("decision-dia-d-doors-note")).toBeVisible();

    const summary = page.getByTestId("decision-dia-d-feedback");
    await expect(summary).toBeVisible();
    await expect(summary).toHaveAttribute("data-verdict", "CONFIRMED");
    await expect(
      page.getByTestId("decision-dia-d-feedback-journal-reweight_up"),
    ).toBeVisible();
    await expect(
      page.getByTestId("decision-dia-d-feedback-virtual-lock"),
    ).toContainText("activationAllowed=false");
    await expectNoHorizontalOverflow(panel, "panel DECISIÓN maximizada");

    await page.screenshot({
      path: saveEvidence("mercado-dia-d-maximizada-1440x900.png"),
    });
    await expectNoCriticalSerious(
      page,
      "maximizada con acceso y resumen DÍA-D",
    );
  });

  test("estrecha 403×900 · acceso y resumen sin desbordar", async ({
    page,
  }) => {
    await page.setViewportSize(NARROW);
    await installMercadoDiaDMocks(page);
    await seedMercadoBrowserState(page, { operativaMaximized: true });
    await page.goto("/trading");

    const panel = page.getByTestId("trading-operativa-panel");
    await expect(panel).toBeVisible({ timeout: 25_000 });
    await expect(panel).toHaveAttribute("data-surface", "narrow");

    await openDecisionLabSection(page, "narrow");
    const decisionLink = page.getByTestId("decision-dia-d-sim-link");
    await expect(decisionLink).toBeVisible();
    await expect(decisionLink).toContainText(
      "Simular DÍA-D del valor (virtual)",
    );
    await expect(
      page.getByTestId("decision-dia-d-feedback-empty"),
    ).toBeVisible();
    await expect(page.getByTestId("decision-dia-d-doors-note")).toBeVisible();
    await expectNoHorizontalOverflow(panel, "panel DECISIÓN estrecho");
    await expectNoHorizontalOverflow(
      page.getByTestId("decision-dia-d-feedback"),
      "resumen DÍA-D estrecho",
    );

    await page.screenshot({
      path: saveEvidence("mercado-dia-d-narrow-403x900.png"),
    });

    await decisionLink.click();
    await expect(page).toHaveURL(/\/auto\/simular-valor/);
    await expect(page).toHaveURL(/from=mercado/);
    await expect(page.getByTestId("simular-valor-active-value")).toContainText(
      "desde Mercado",
    );

    // El viaje también cierra la vuelta en superficie estrecha.
    await page.getByTestId("value-dia-d-sim-launch").click();
    await expect(page.getByTestId("value-dia-d-movie")).toBeVisible({
      timeout: 20_000,
    });
    await expect(page.getByTestId("value-dia-d-banner-exit")).toContainText(
      "Volver a DECISIÓN",
    );
    await page.getByTestId("value-dia-d-banner-exit").click();
    await expect(page).toHaveURL(/\/trading$/);
    await expect(panel).toHaveAttribute("data-surface", "narrow");
  });
});

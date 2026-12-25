/**
 * DÍA-D por valor — gráficos del Sim Walk y película de velas (mock).
 *
 * Verifica en navegador los componentes visuales reales:
 * - tarjeta ESTUDIO: reproductor SVG del Sim Walk (curva de equity/caja y cursor);
 * - pantalla completa: película de velas (BacktestReplayChart), HUD, curva de
 *   patrimonio, tabla de operaciones y resumen al llegar a HOY;
 * - sincronización del cursor/fecha con el paso de barras.
 *
 * Guarda capturas de evidencia en `docs/engineering/evidence/dia-d-estudio-2026-12-19/`.
 *
 * Run (auto-starts Vite):
 *   E2E_RUN=1 pnpm e2e -- gp-e2e-value-dia-d-sim-graphics
 */
import { mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { test, expect, type Page } from "@playwright/test";
import {
  e2eEnabled,
  E2E_SKIP_REASON,
  installAutoDailyFlowMocks,
} from "./fixtures";

const SNAPSHOT = {
  animations: "disabled" as const,
  maxDiffPixelRatio: 0.05,
};

const evidenceDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../../docs/engineering/evidence/dia-d-estudio-2026-12-19",
);

function saveEvidence(name: string) {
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

function completedRun(symbol: string, payload: Record<string, unknown>) {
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
      feedbackJournal: [
        {
          id: "ddj-e2e-1",
          action: "reweight_up",
          when: "2026-12-19T10:00:00Z",
          why: "El viaje DÍA-D confirmó neto y exceso vs B&H positivos.",
          runId: "value-sim-e2e",
          experiment: payload.mode === "A" ? "counterfactual" : "walk_forward",
        },
      ],
      labPoolSource: "research_trials_top_k",
      labPoolMaxPerSymbol: 1,
      valueSymbol: symbol,
      strategyIdentity: {
        source: "research_trials_top_k",
        candidates: ["def-e2e"],
      },
      policyIdentity: { frozen: true, source: "policy_frozen_in_run" },
      declaredGaps: ["lab_pool_singleton_no_competition"],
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
          queuedFills: [
            {
              symbol,
              side: "BUY",
              quantity: 5,
              fillDay: "2024-01-04",
              decisionDay: "2024-01-03",
              status: "queued_open_d1",
            },
          ],
          vetoReasonCodes: ["max_positions"],
          decisions: 2,
          regime: "risk_off",
          daySpent: 1200,
          weekSpent: 1200,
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
          daySpent: 0,
          weekSpent: 0,
        },
      ],
      metrics: {
        netReturnPct: 12.5,
        maxDrawdownPct: -4.2,
        sharpeRatio: 1.2345,
        buyHoldReturnPct: 5.5,
        excessVsBuyHoldPct: 7.0,
        returnBasis: "net_reference_costs",
        curveBasis: "mark_to_market",
        closedRoundTrips: [{ symbol }, { symbol }],
      },
      valueVerdict: {
        verdict: "CONFIRMED",
        signal: "dia_d_confirmed",
        reason: "beats_buy_and_hold",
        netReturnPct: 12.5,
        excessVsBuyHoldPct: 7.0,
        closedRoundTrips: 2,
        minClosedRoundTrips: 2,
        strategyDefinitionId: "def-e2e",
        strategyVersion: "1",
        proposedActions: [
          {
            kind: "dia_d_confirmed",
            label: "Confirmar estrategia del valor",
            detail: "Registra que la estrategia batió a comprar y mantener.",
          },
        ],
        source: "server",
      },
      feedbackActions: [
        {
          kind: "reweight_up",
          applied: true,
          reason: "in_sim",
          weightMultiplier: 1.1,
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

async function installGraphicsMocks(page: Page) {
  await installAutoDailyFlowMocks(page);

  await page.route("**/api/lists/estudio/quotes", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: [
          { id: "inst-aapl-e2e", symbol: "AAPL", name: "Apple E2E" },
          { id: "inst-acs-e2e", symbol: "ACS", name: "ACS Actividades" },
          { id: "inst-gap-e2e", symbol: "GAP", name: "Gap E2E" },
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

  await page.route("**/api/dia-d-sim/runs**", async (route) => {
    const request = route.request();
    const method = request.method().toUpperCase();
    const path = new URL(request.url()).pathname;
    if (method === "POST" && path === "/api/dia-d-sim/runs") {
      const body = JSON.parse(request.postData() ?? "{}") as Record<
        string,
        unknown
      >;
      const symbol =
        typeof body.valueSymbol === "string"
          ? body.valueSymbol.toUpperCase()
          : "AAPL";
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(completedRun(symbol, body)),
      });
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(completedRun("AAPL", {})),
    });
  });

  await page.route("**/api/research/dia-d-session-evidence", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ ok: true }),
    });
  });
}

test.describe("DÍA-D por valor — gráficos y película de velas (mock)", () => {
  test.use({ viewport: { width: 1440, height: 1000 } });

  test.beforeEach(async ({ page }) => {
    test.skip(!e2eEnabled(), E2E_SKIP_REASON);
    test.skip(
      Boolean(process.env.CI),
      "pixel goldens are host-OS (win32); run locally for graphical certification",
    );
    await installGraphicsMocks(page);
    mkdirSync(evidenceDir, { recursive: true });
  });

  test("ESTUDIO: reproductor SVG del Sim Walk sincroniza cursor y fecha", async ({
    page,
  }) => {
    await page.goto("/auto-monitor?mode=daily");
    const row = page.locator(
      "[data-testid='estudio-daily-value'][data-symbol='AAPL']",
    );
    await expect(row).toBeVisible();
    await row.getByTestId("estudio-value-dia-d-tab-simulate").click();
    const sim = row.getByTestId("value-dia-d-simulator");
    await sim.getByTestId("value-dia-d-sim-launch").click();

    await expect(sim.getByTestId("value-dia-d-sim-player")).toBeVisible();
    const curve = sim.getByTestId("value-dia-d-sim-equity-curve");
    await expect(curve).toBeVisible();
    await expect(
      curve.locator('[data-testid="value-dia-d-sim-equity-line"]'),
    ).toBeVisible();
    await expect(
      curve.locator('[data-testid="value-dia-d-sim-cash-line"]'),
    ).toBeVisible();
    const cursor = sim.getByTestId("value-dia-d-sim-curve-cursor");
    await expect(cursor).toHaveAttribute("data-day", "2024-01-02");
    await expect(sim.getByTestId("value-dia-d-sim-sequence")).toContainText(
      "DÍA-D 2026-09-29 → 2024-01-02 → HOY",
    );

    await sim.getByTestId("value-dia-d-sim-next").click();
    await expect(cursor).toHaveAttribute("data-day", "2024-01-03");
    await expect(sim.getByTestId("value-dia-d-sim-date-header")).toContainText(
      "Fecha simulada 2024-01-03",
    );
    await expect(sim.getByTestId("value-dia-d-sim-summary")).toBeVisible();
    await expect(
      sim.getByTestId("value-dia-d-sim-summary-experiment"),
    ).toContainText("Walk-forward");

    await expect(sim).toHaveScreenshot("estudio-sim-svg-player.png", SNAPSHOT);
    await page.screenshot({
      path: saveEvidence("01-estudio-sim-svg-player.png"),
      fullPage: true,
    });
  });

  test("pantalla completa: película de velas, HUD, equity, operaciones y resumen", async ({
    page,
  }) => {
    await page.goto(
      "/auto/simular-valor?symbol=AAPL&instrumentId=inst-aapl-e2e&diaD=2026-09-29&from=estudio",
    );
    await expect(page.getByTestId("auto-simular-valor-page")).toBeVisible();
    const sim = page.getByTestId("value-dia-d-simulator");
    await sim.getByTestId("value-dia-d-sim-launch").click();

    const movie = page.getByTestId("value-dia-d-movie");
    await expect(movie).toBeVisible();

    // Película de velas real (lightweight-charts dibuja en canvas).
    const chartSurface = page.locator(
      '[aria-label="Replay manual del backtest sobre velas"]',
    );
    await expect(chartSurface).toBeVisible();
    await expect(chartSurface.locator("canvas").first()).toBeVisible();
    // HUD de la película.
    await expect(movie).toContainText("Datos temporales");
    await expect(page.getByTestId("value-dia-d-movie-day")).toContainText(
      "Qué hizo la APP el 2024-01-02",
    );
    // Curva de patrimonio (BacktestEquityChart) y tabla de operaciones.
    const equity = page.locator(
      '[aria-label="Curva de patrimonio del backtest"]',
    );
    await expect(equity).toBeVisible();
    await expect(equity.locator("svg, canvas").first()).toBeVisible();
    const tradesHeading = movie.getByRole("heading", { name: "Operaciones" });
    await expect(tradesHeading).toBeVisible();
    const tradeRows = tradesHeading
      .locator("xpath=ancestor::section")
      .locator("tbody tr");
    await expect(tradeRows).toHaveCount(2);
    await expect(tradeRows.nth(0)).toContainText(/buy/i);
    await expect(tradeRows.nth(1)).toContainText(/sell/i);

    await expect(movie).toHaveScreenshot(
      "value-dia-d-movie-initial.png",
      SNAPSHOT,
    );
    await page.screenshot({
      path: saveEvidence("02-value-dia-d-movie-inicial.png"),
      fullPage: true,
    });

    // Sincronización de cursor/fecha con los controles de la película.
    await page.getByLabel("Barra siguiente").click();
    await expect(page.getByTestId("value-dia-d-movie-day")).toContainText(
      "Qué hizo la APP el 2024-01-03",
    );
    await page.getByLabel("Barra siguiente").click();
    await expect(page.getByTestId("value-dia-d-movie-day")).toContainText(
      "Qué hizo la APP el 2024-01-04",
    );
    await expect(
      page.getByTestId("value-dia-d-movie-reached-today"),
    ).toBeVisible();
    await expect(page.getByTestId("value-dia-d-sim-summary")).toBeVisible();
    await expect(page.getByTestId("value-dia-d-sim-summary")).toContainText(
      "+12,50 %",
    );
    await expect(
      page.getByTestId("value-dia-d-sim-summary-experiment"),
    ).toContainText("Walk-forward");
    const feedback = page.getByTestId("value-dia-d-feedback");
    await expect(feedback).toBeVisible();
    await expect(feedback).toHaveAttribute("data-verdict", "CONFIRMED");
    await expect(feedback).toContainText("activationAllowed=false");
    await expect(
      feedback.getByTestId("value-dia-d-feedback-journal-reweight_up"),
    ).toBeVisible();

    await expect(movie).toHaveScreenshot(
      "value-dia-d-movie-today.png",
      SNAPSHOT,
    );
    await page.screenshot({
      path: saveEvidence("03-value-dia-d-movie-hoy.png"),
      fullPage: true,
    });
    await page.screenshot({
      path: saveEvidence("05-diario-aplicado.png"),
      fullPage: true,
    });
  });

  test("picker compacto: listbox, buscador, horizonte 5 años y etiquetas", async ({
    page,
  }) => {
    await page.goto("/auto/simular-valor");
    const picker = page.getByTestId("simular-valor-picker");
    await expect(picker).toBeVisible();
    await expect(page.getByTestId("simular-valor-listbox")).toBeVisible();
    await expect(page.getByTestId("simular-valor-search")).toBeVisible();
    await expect(page.getByRole("button", { name: /^ACS/ })).toHaveCount(0);
    await expect(
      page.getByRole("option", { name: /AAPL · Apple E2E/ }),
    ).toBeVisible();

    await page.screenshot({
      path: saveEvidence("00-simular-valor-picker.png"),
      fullPage: true,
    });

    await page.getByTestId("simular-valor-search").fill("ACS");
    await expect(
      page.getByRole("option", { name: /ACS · ACS Actividades/ }),
    ).toBeVisible();
    await expect(page.getByRole("option", { name: /AAPL/ })).toHaveCount(0);
    await page.getByTestId("simular-valor-listbox").selectOption("ACS");
    await expect(page).toHaveURL(/symbol=ACS/);
    await expect(page.getByTestId("simular-valor-active-value")).toContainText(
      "Valor en estudio: ACS",
    );

    const sim = page.getByTestId("value-dia-d-simulator");
    await expect(sim).toBeVisible();
    const today = new Date().toISOString().slice(0, 10);
    const fiveYears = (() => {
      const d = new Date(`${today}T00:00:00.000Z`);
      d.setUTCFullYear(d.getUTCFullYear() - 5);
      return d.toISOString().slice(0, 10);
    })();
    await expect(sim.getByTestId("value-dia-d-sim-date")).toHaveValue(
      fiveYears,
    );
    await sim.getByTestId("value-dia-d-sim-horizon-1y").click();
    const oneYear = (() => {
      const d = new Date(`${today}T00:00:00.000Z`);
      d.setUTCDate(d.getUTCDate() - 365);
      return d.toISOString().slice(0, 10);
    })();
    await expect(sim.getByTestId("value-dia-d-sim-date")).toHaveValue(oneYear);
    await sim.getByTestId("value-dia-d-sim-horizon-5y").click();
    await expect(sim.getByTestId("value-dia-d-sim-date")).toHaveValue(
      fiveYears,
    );

    await expect(
      sim.getByTestId("value-dia-d-sim-honesty-title"),
    ).toContainText("Walk-forward");
    await sim.getByTestId("value-dia-d-sim-mode-a").click();
    await expect(
      sim.getByTestId("value-dia-d-sim-honesty-title"),
    ).toContainText("Contrafactual");

    await page.screenshot({
      path: saveEvidence("04-horizontes-etiquetas.png"),
      fullPage: true,
    });
  });
});

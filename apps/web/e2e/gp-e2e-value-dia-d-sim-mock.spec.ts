/**
 * DÍA-D por valor — simulación AUTO D→hoy con reproductor día a día (mock).
 *
 * Verifica en navegador que:
 * - ESTUDIO expone la simulación D→hoy visible conservando la verificación de un día;
 * - el POST es por valor (valueSymbol + universe=[símbolo], Modo B, sin preset/barras);
 * - el reproductor cambia la fecha del cursor y al final muestra el resumen;
 * - CARTERA reutiliza el mismo componente desde la acción compacta de cada posición.
 *
 * Run (auto-starts Vite):
 *   E2E_RUN=1 pnpm e2e -- gp-e2e-value-dia-d-sim
 */
import { test, expect, type Page } from "@playwright/test";
import {
  e2eEnabled,
  E2E_SKIP_REASON,
  installAutoDailyFlowMocks,
} from "./fixtures";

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
      honestyLabel: "walk-forward",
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
        closedRoundTrips: [{ symbol }],
      },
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

async function installValueSimRoutes(
  page: Page,
  opts: { portfolioPosition?: boolean } = {},
) {
  await installAutoDailyFlowMocks(page);
  const state: {
    lastPost: Record<string, unknown> | null;
    run: ReturnType<typeof completedRun> | null;
  } = { lastPost: null, run: null };

  await page.route("**/api/portfolio-auto-policy/saved", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([]),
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
      state.lastPost = body;
      const symbol =
        typeof body.valueSymbol === "string"
          ? body.valueSymbol.toUpperCase()
          : "AAPL";
      state.run = completedRun(symbol, body);
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(state.run),
      });
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(state.run ?? completedRun("AAPL", {})),
    });
  });

  if (opts.portfolioPosition) {
    await page.route("**/api/portfolio", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            accountId: "default-account-seed",
            portfolio: { cash: 100000, totalEquity: 101050 },
            positions: [
              {
                id: "pos-e2e-aapl",
                instrumentId: "inst-aapl-e2e",
                symbol: "AAPL",
                name: "Apple E2E",
                quantity: 10,
                avgCost: 100,
                lastPrice: 105,
                marketValue: 1050,
                unrealizedPnl: 50,
                unrealizedPnlPct: 5,
                sector: null,
                operational: null,
              },
            ],
            totalMarketValue: 1050,
            totalCost: 1000,
            totalUnrealizedPnl: 50,
            totalEquity: 101050,
          },
        }),
      });
    });
  }
  return state;
}

test.describe("DÍA-D por valor — simulación AUTO D→hoy (mock)", () => {
  test("ESTUDIO: DÍA-D visible, lanzar, reproducir día a día y resumen", async ({
    page,
  }) => {
    test.skip(!e2eEnabled(), E2E_SKIP_REASON);
    const state = await installValueSimRoutes(page);
    await page.goto("/auto-monitor?mode=daily");

    const row = page.locator(
      "[data-testid='estudio-daily-value'][data-symbol='AAPL']",
    );
    await expect(row).toBeVisible();
    // La verificación de un día sigue visible y conserva su testid.
    await expect(row.getByTestId("estudio-chain-dia-d-verify")).toBeVisible();

    await row.getByTestId("estudio-value-dia-d-tab-simulate").click();
    const sim = row.getByTestId("value-dia-d-simulator");
    await expect(sim).toBeVisible();
    await expect(sim.getByTestId("value-dia-d-sim-date")).toHaveValue(
      "2026-09-29",
    );
    await expect(sim.getByTestId("value-dia-d-sim-honesty")).toContainText(
      "Dinero virtual",
    );
    await expect(
      sim.getByTestId("value-dia-d-sim-honesty-scope"),
    ).toContainText("No es PAPER ni autoriza dinero real");

    await sim.getByTestId("value-dia-d-sim-launch").click();
    await expect.poll(() => state.lastPost?.valueSymbol ?? null).toBe("AAPL");
    expect(state.lastPost?.universe).toEqual(["AAPL"]);
    expect(state.lastPost?.mode).toBe("B");
    expect(state.lastPost).not.toHaveProperty("preset");
    expect(state.lastPost).not.toHaveProperty("executables");
    expect(state.lastPost).not.toHaveProperty("barsBySymbol");

    await expect(sim.getByTestId("value-dia-d-sim-sequence")).toContainText(
      "DÍA-D 2026-09-29 → 2024-01-02 → HOY",
    );
    await expect(sim.getByTestId("value-dia-d-sim-day-counter")).toHaveText(
      "día 1/3",
    );

    await sim.getByTestId("value-dia-d-sim-next").click();
    await expect(sim.getByTestId("value-dia-d-sim-sequence")).toContainText(
      "2026-09-29 → 2024-01-03 → HOY",
    );
    await expect(sim.getByTestId("value-dia-d-sim-positions")).toContainText(
      "AAPL: 10 @ 120,00",
    );

    await sim.getByTestId("value-dia-d-sim-next").click();
    await expect(sim.getByTestId("value-dia-d-sim-day-counter")).toHaveText(
      "día 3/3",
    );
    const summary = sim.getByTestId("value-dia-d-sim-summary");
    await expect(summary).toBeVisible();
    await expect(summary).toContainText("+12,50 %");
    await expect(
      sim.getByTestId("value-dia-d-sim-summary-drawdown"),
    ).toHaveText("-4,20 %");
    await expect(
      sim.getByTestId("value-dia-d-sim-strategy-identity"),
    ).toContainText("research_trials_top_k");
  });

  test("CARTERA: la acción por posición abre el mismo simulador", async ({
    page,
  }) => {
    test.skip(!e2eEnabled(), E2E_SKIP_REASON);
    const state = await installValueSimRoutes(page, {
      portfolioPosition: true,
    });
    await page.goto("/auto/cartera");

    const action = page.getByTestId("ops-value-sim-AAPL");
    await expect(action).toBeVisible();
    await action.click();

    const sim = page.getByTestId("value-dia-d-simulator");
    await expect(sim).toBeVisible();
    await expect(sim).toHaveAttribute("data-symbol", "AAPL");
    await expect(
      sim.getByTestId("value-dia-d-sim-default-date-note"),
    ).toContainText("30 días");
    await sim.getByTestId("value-dia-d-sim-launch").click();
    await expect.poll(() => state.lastPost?.valueSymbol ?? null).toBe("AAPL");
    expect(state.lastPost?.universe).toEqual(["AAPL"]);

    await expect(sim.getByTestId("value-dia-d-sim-player")).toBeVisible();
    await sim.getByTestId("value-dia-d-sim-next").click();
    await expect(sim.getByTestId("value-dia-d-sim-sequence")).toContainText(
      "2024-01-03",
    );
    await sim.getByTestId("value-dia-d-sim-next").click();
    await expect(sim.getByTestId("value-dia-d-sim-summary")).toContainText(
      "+12.50%",
    );
  });
});

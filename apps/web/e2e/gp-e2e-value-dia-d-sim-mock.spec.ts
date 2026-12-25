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

function completedRun(
  symbol: string,
  payload: Record<string, unknown>,
  opts: { partial?: boolean } = {},
) {
  const partial = opts.partial === true;
  return {
    id: "value-sim-e2e",
    accountId: "default-account-seed",
    status: "completed",
    payload: { ...payload, valueSymbol: symbol, mode: payload.mode ?? "B" },
    progress: {
      day: "2024-01-04",
      index: 2,
      usedTradingDays: partial ? 36 : 3,
      requestedTradingDays: 3,
    },
    result: {
      honestyLabel: payload.mode === "A" ? "hindsight" : "walk-forward",
      studyExperiment: payload.mode === "A" ? "counterfactual" : "walk_forward",
      feedbackApplied: !partial,
      feedbackJournal: partial
        ? []
        : [
            {
              id: "ddj-e2e-1",
              action: "reweight_up",
              when: "2026-12-19T10:00:00Z",
              why: "El viaje DÍA-D confirmó neto y exceso vs B&H positivos.",
              runId: "value-sim-e2e",
              experiment:
                payload.mode === "A" ? "counterfactual" : "walk_forward",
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
      declaredGaps: partial
        ? ["fa_pit_missing"]
        : ["lab_pool_singleton_no_competition"],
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

async function advancePageSimToToday(page: Page) {
  const movie = page.getByTestId("value-dia-d-movie");
  const player = page.getByTestId("value-dia-d-sim-player");
  await expect(movie.or(player)).toBeVisible();
  if (await movie.isVisible()) {
    await page.getByLabel("Barra siguiente").click();
    await page.getByLabel("Barra siguiente").click();
    await expect(
      page.getByTestId("value-dia-d-movie-reached-today"),
    ).toBeVisible();
    return;
  }
  await player.getByTestId("value-dia-d-sim-next").click();
  await player.getByTestId("value-dia-d-sim-next").click();
  await expect(page.getByTestId("value-dia-d-sim-summary")).toBeVisible();
}

async function installValueSimRoutes(
  page: Page,
  opts: { portfolioPosition?: boolean; partial?: boolean } = {},
) {
  await installAutoDailyFlowMocks(page);
  const state: {
    lastPost: Record<string, unknown> | null;
    lastFeedback: Record<string, unknown> | null;
    run: ReturnType<typeof completedRun> | null;
  } = { lastPost: null, lastFeedback: null, run: null };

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
      state.run = completedRun(symbol, body, { partial: opts.partial });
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
      body: JSON.stringify(
        state.run ?? completedRun("AAPL", {}, { partial: opts.partial }),
      ),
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
    await page.route("**/api/portfolio/transactions**", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: [
            {
              id: "tx-open-aapl",
              type: "buy",
              instrumentId: "inst-aapl-e2e",
              symbol: "AAPL",
              quantity: 10,
              price: 100,
              total: 1000,
              executedAt: "2025-06-15T14:30:00.000Z",
            },
          ],
        }),
      });
    });
  }

  await page.route("**/api/portfolio-auto-feedback/apply", async (route) => {
    const body = JSON.parse(route.request().postData() ?? "{}") as Record<
      string,
      unknown
    >;
    state.lastFeedback = body;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        actions: [{ kind: body.kind, applied: true }],
      }),
    });
  });

  await page.route("**/api/research/dia-d-session-evidence", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ ok: true }),
    });
  });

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

    // Verificación DÍA-D del valor: evidencia completa (9 pasos, OOS, límites, alcance).
    await row.getByTestId("estudio-chain-dia-d-verify").click();
    const artifact = row.getByTestId("estudio-chain-dia-d-artifact");
    await expect(artifact).toBeVisible();
    await expect(
      artifact.locator('[data-testid="estudio-chain-dia-d-step"]'),
    ).toHaveCount(9);
    await expect(artifact.getByTestId("estudio-chain-dia-d-oos")).toContainText(
      "cerrados 1",
    );
    await expect(
      artifact.getByTestId("estudio-chain-dia-d-limits"),
    ).toContainText("Sandbox read-only");
    await expect(
      artifact.getByTestId("estudio-chain-dia-d-artifact-scope"),
    ).toHaveAttribute("data-scope-kind", "watch");
    await expect(
      artifact.getByTestId("estudio-chain-dia-d-artifact-scope"),
    ).toHaveAttribute("data-scope-instruments", "AAPL");

    // Día festivo manual: se declara la sesión anterior resuelta.
    await row.getByTestId("estudio-chain-dia-d-day-input").fill("2025-01-01");
    await expect(
      row.getByTestId("estudio-chain-dia-d-session-resolution"),
    ).toContainText("D solicitado 2025-01-01");
    await expect(
      row.getByTestId("estudio-chain-dia-d-session-resolution"),
    ).toContainText("2024-12-31");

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
    // En la tarjeta ESTUDIO el resumen y veredicto aparecen al completar (sin avanzar).
    const summary = sim.getByTestId("value-dia-d-sim-summary");
    await expect(summary).toBeVisible();
    await expect(summary).toContainText("+12,50 %");
    await expect(
      sim.getByTestId("value-dia-d-sim-card-verdict"),
    ).toHaveAttribute("data-verdict", "CONFIRMED");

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
    await expect(summary).toBeVisible();
    await expect(summary).toContainText("+12,50 %");
    await expect(
      sim.getByTestId("value-dia-d-sim-summary-drawdown"),
    ).toHaveText("-4,20 %");
    await expect(
      sim.getByTestId("value-dia-d-sim-strategy-identity"),
    ).toContainText("research_trials_top_k");
  });

  test("ESTUDIO sin ciclo: el valor GAP arranca con fecha pasada y muestra resumen en tarjeta", async ({
    page,
  }) => {
    test.skip(!e2eEnabled(), E2E_SKIP_REASON);
    const state = await installValueSimRoutes(page);
    await page.goto("/auto-monitor?mode=daily");

    const row = page.locator(
      "[data-testid='estudio-daily-value'][data-symbol='GAP']",
    );
    await expect(row).toBeVisible();
    await row.getByTestId("estudio-value-dia-d-tab-simulate").click();

    const sim = row.getByTestId("value-dia-d-simulator");
    await expect(sim).toBeVisible();
    const today = new Date().toISOString().slice(0, 10);
    const expectedFallback = (() => {
      const d = new Date(`${today}T00:00:00.000Z`);
      d.setUTCFullYear(d.getUTCFullYear() - 5);
      return d.toISOString().slice(0, 10);
    })();
    const dateInput = sim.getByTestId("value-dia-d-sim-date");
    await expect(dateInput).toHaveValue(expectedFallback);
    expect((await dateInput.inputValue()) < today).toBe(true);
    await expect(
      sim.getByTestId("value-dia-d-sim-default-date-note"),
    ).toContainText("5 años");

    await sim.getByTestId("value-dia-d-sim-launch").click();
    await expect.poll(() => state.lastPost?.valueSymbol ?? null).toBe("GAP");
    expect(state.lastPost?.t0).toBe(expectedFallback);
    expect(state.lastPost?.t0).not.toBe(today);
    expect(state.lastPost?.universe).toEqual(["GAP"]);

    const summary = sim.getByTestId("value-dia-d-sim-summary");
    await expect(summary).toBeVisible();
    await expect(sim.getByTestId("value-dia-d-sim-card-verdict")).toBeVisible();
  });

  test("CARTERA: la acción por posición abre el viaje con DÍA-D = apertura", async ({
    page,
  }) => {
    test.skip(!e2eEnabled(), E2E_SKIP_REASON);
    const state = await installValueSimRoutes(page, {
      portfolioPosition: true,
    });
    await page.goto("/auto/cartera");

    const action = page.getByTestId("ops-value-sim-AAPL");
    await expect(action).toBeVisible();
    await expect
      .poll(async () => action.getAttribute("href"))
      .toContain("diaD=2025-06-15");
    await action.click();

    await expect(page).toHaveURL(/\/auto\/simular-valor\?/);
    const pageRoot = page.getByTestId("auto-simular-valor-page");
    await expect(pageRoot).toBeVisible();

    const sim = page.getByTestId("value-dia-d-simulator");
    await expect(sim).toBeVisible();
    await expect(sim).toHaveAttribute("data-symbol", "AAPL");
    await expect(sim.getByTestId("value-dia-d-sim-date")).toHaveValue(
      "2025-06-15",
    );
    await expect(sim.getByTestId("value-dia-d-sim-dia-d-origin")).toContainText(
      "apertura",
    );

    await sim.getByTestId("value-dia-d-sim-launch").click();
    await expect.poll(() => state.lastPost?.valueSymbol ?? null).toBe("AAPL");
    expect(state.lastPost?.universe).toEqual(["AAPL"]);
    expect(state.lastPost?.t0).toBe("2025-06-15");

    const banner = page.getByTestId("value-dia-d-banner");
    await expect(banner).toBeVisible();
    await expect(banner.getByTestId("value-dia-d-banner-today")).toBeVisible();
    await expect(
      banner.getByTestId("value-dia-d-banner-simulated"),
    ).toBeVisible();

    await advancePageSimToToday(page);
    await expect(sim.getByTestId("value-dia-d-sim-summary")).toContainText(
      "+12,50 %",
    );

    const feedback = page.getByTestId("value-dia-d-feedback");
    await expect(feedback).toBeVisible();
    await expect(feedback).toHaveAttribute("data-verdict", "CONFIRMED");
    await expect(feedback).toContainText("activationAllowed=false");
    await expect(
      feedback.getByTestId("value-dia-d-feedback-journal-reweight_up"),
    ).toBeVisible();
    await expect(
      page.getByTestId("value-dia-d-sim-summary-experiment"),
    ).toContainText("Walk-forward");
  });

  test("SIMULAR VALOR: listbox, buscador, horizonte 5 años y etiquetas de experimento", async ({
    page,
  }) => {
    test.skip(!e2eEnabled(), E2E_SKIP_REASON);
    const state = await installValueSimRoutes(page);
    await page.goto("/auto/simular-valor");

    const picker = page.getByTestId("simular-valor-picker");
    await expect(picker).toBeVisible();
    await expect(page.getByTestId("simular-valor-listbox")).toBeVisible();
    await expect(page.getByTestId("simular-valor-search")).toBeVisible();
    await expect(page.getByRole("button", { name: /^ACS/ })).toHaveCount(0);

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

    await sim.getByTestId("value-dia-d-sim-launch").click();
    await expect.poll(() => state.lastPost?.valueSymbol ?? null).toBe("ACS");
    expect(state.lastPost?.mode).toBe("A");
    await advancePageSimToToday(page);
    await expect(
      page.getByTestId("value-dia-d-sim-summary-experiment"),
    ).toContainText("Contrafactual");
    await expect(page.getByTestId("value-dia-d-feedback")).toContainText(
      "activationAllowed=false",
    );
  });

  test("SIMULAR VALOR: un run parcial no escribe diario ni aplica feedback", async ({
    page,
  }) => {
    test.skip(!e2eEnabled(), E2E_SKIP_REASON);
    const state = await installValueSimRoutes(page, { partial: true });
    await page.goto(
      "/auto/simular-valor?symbol=GAP&instrumentId=inst-gap-e2e&from=estudio",
    );
    const sim = page.getByTestId("value-dia-d-simulator");
    await expect(sim).toBeVisible();
    await sim.getByTestId("value-dia-d-sim-launch").click();
    await expect.poll(() => state.lastPost?.valueSymbol ?? null).toBe("GAP");
    await advancePageSimToToday(page);
    const feedback = page.getByTestId("value-dia-d-feedback");
    await expect(feedback).toBeVisible();
    await expect(
      feedback.getByTestId("value-dia-d-feedback-journal-empty"),
    ).toContainText("solo informe");
    await expect(feedback).toContainText("activationAllowed=false");
    expect(state.lastFeedback).toBeNull();
  });

  test("SIMULAR VALOR: preflight PIT incompleto o bloqueado no habilita el lanzamiento", async ({
    page,
  }) => {
    test.skip(!e2eEnabled(), E2E_SKIP_REASON);
    await installValueSimRoutes(page);
    await page.route("**/api/dia-d-sim/pit-preflight**", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ data: [] }),
      });
    });
    await page.goto(
      "/auto/simular-valor?symbol=AAPL&instrumentId=inst-aapl-e2e&from=estudio",
    );
    const launch = page.getByTestId("value-dia-d-sim-launch");
    await expect(launch).toBeVisible();
    await expect(launch).toBeDisabled();

    await page.unroute("**/api/dia-d-sim/pit-preflight**");
    await page.route("**/api/dia-d-sim/pit-preflight**", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          schemaVersion: "dia-d-sim-pit-preflight-v1",
          ok: false,
          t0: "2026-09-29",
          gaps: ["fa_pit_missing"],
          blockingGaps: ["fa_pit_missing"],
          warnings: [],
          gapMessages: ["Sin dato todavía"],
          summary: { total: 1, ready: 0, blocked: 1 },
          instruments: [],
        }),
      });
    });
    await page.reload();
    await expect(page.getByTestId("value-dia-d-sim-launch")).toBeDisabled();
  });
});

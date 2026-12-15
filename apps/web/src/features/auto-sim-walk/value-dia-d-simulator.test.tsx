import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ValueDiaDSimulator } from "@/features/auto-sim-walk/value-dia-d-simulator";

const apiMocks = vi.hoisted(() => ({
  createDiaDSimRun: vi.fn(),
  getDiaDSimRun: vi.fn(),
  cancelDiaDSimRun: vi.fn(),
  listSavedPortfolioAutoPolicies: vi.fn(),
}));

vi.mock("@/features/accounts/use-active-account", () => ({
  useActiveAccount: () => ({
    effectiveAccountId: "acc-1",
    account: { id: "acc-1" },
    isLoading: false,
    accounts: [],
  }),
}));

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    status = 400;
  },
  api: apiMocks,
}));

const TODAY = new Date().toISOString().slice(0, 10);

function completedRun(overrides: Record<string, unknown> = {}) {
  return {
    id: "run-1",
    accountId: "acc-1",
    status: "completed",
    payload: { valueSymbol: "AAA", mode: "B" },
    progress: {
      usedTradingDays: 3,
      requestedTradingDays: 3,
      day: "2024-01-04",
    },
    result: {
      honestyLabel: "walk-forward",
      labPoolSource: "research_trials_top_k",
      labPoolMaxPerSymbol: 1,
      valueSymbol: "AAA",
      dailyCurve: [
        {
          day: "2024-01-02",
          cash: 10000,
          equity: 10000,
          positions: {},
          marks: {},
          fills: [],
          approvedBuys: ["AAA"],
          approvedSells: [],
          exitReasonCodes: [],
          queuedFills: [],
          vetoReasonCodes: [],
          decisions: 1,
          regime: "neutral",
        },
        {
          day: "2024-01-03",
          cash: 6000,
          equity: 10120,
          positions: { AAA: 10 },
          marks: { AAA: 12 },
          fills: [
            {
              symbol: "AAA",
              side: "BUY",
              quantity: 10,
              open: 11.9,
              fillPrice: 12,
              commission: 1,
              decisionDay: "2024-01-02",
              decisionPrice: 11.8,
              cashDelta: -120.0,
              status: "filled",
              exitReasonCodes: [],
            },
          ],
          approvedBuys: ["AAA"],
          approvedSells: [],
          exitReasonCodes: ["stop_loss"],
          queuedFills: [
            {
              symbol: "AAA",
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
          daySpent: 120,
          weekSpent: 120,
        },
        {
          day: "2024-01-04",
          cash: 7000,
          equity: 10250,
          positions: {},
          marks: { AAA: 12.5 },
          fills: [
            {
              symbol: "AAA",
              side: "SELL",
              quantity: 10,
              open: 12.4,
              fillPrice: 12.5,
              commission: 1,
              decisionDay: "2024-01-03",
              decisionPrice: 12.4,
              cashDelta: 125.0,
              status: "filled",
              exitReasonCodes: ["take_profit"],
            },
          ],
          approvedBuys: [],
          approvedSells: ["AAA"],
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
        closedRoundTrips: [{ symbol: "AAA" }],
      },
      strategyIdentity: {
        source: "research_trials_top_k",
        candidates: ["def-1"],
      },
      policyIdentity: { frozen: true, source: "policy_frozen_in_run" },
      declaredGaps: ["lab_pool_singleton_no_competition"],
      notes: ["DINERO VIRTUAL"],
    },
    error: null,
    attempt: 1,
    created: true,
    ...overrides,
  };
}

function renderSim(
  props: {
    symbol?: string;
    defaultDiaD?: string | null;
    onClose?: () => void;
  } = {},
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ValueDiaDSimulator
        symbol={props.symbol ?? "AAA"}
        defaultDiaD={props.defaultDiaD ?? "2024-01-02"}
        onClose={props.onClose}
      />
    </QueryClientProvider>,
  );
}

async function launchWith(run: unknown) {
  apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
  apiMocks.getDiaDSimRun.mockResolvedValue(run);
  renderSim();
  fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));
  await waitFor(() =>
    expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
  );
}

beforeEach(() => {
  apiMocks.createDiaDSimRun.mockReset();
  apiMocks.getDiaDSimRun.mockReset();
  apiMocks.cancelDiaDSimRun.mockReset();
  apiMocks.listSavedPortfolioAutoPolicies.mockReset();
  apiMocks.listSavedPortfolioAutoPolicies.mockResolvedValue([]);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("ValueDiaDSimulator", () => {
  it("muestra DÍA-D inicial y hoy real, y lanza POST por valor en Modo B", async () => {
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(completedRun());
    apiMocks.getDiaDSimRun.mockResolvedValue(completedRun());
    renderSim({ defaultDiaD: "2024-01-02" });

    expect(screen.getByTestId("value-dia-d-sim-today").textContent).toContain(
      `Hoy real ${TODAY}`,
    );
    const dateInput = screen.getByTestId(
      "value-dia-d-sim-date",
    ) as HTMLInputElement;
    expect(dateInput.value).toBe("2024-01-02");
    expect(screen.getByTestId("value-dia-d-sim-honesty").textContent).toContain(
      "Dinero virtual",
    );

    fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));
    await waitFor(() =>
      expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
    );
    const body = apiMocks.createDiaDSimRun.mock.calls[0]?.[0];
    expect(body).toMatchObject({
      t0: "2024-01-02",
      t1: TODAY,
      universe: ["AAA"],
      valueSymbol: "AAA",
      mode: "B",
      labPoolTopK: 5,
      savedPolicyId: null,
    });
    expect(body).not.toHaveProperty("preset");
    expect(body).not.toHaveProperty("executables");
    expect(body).not.toHaveProperty("barsBySymbol");
    expect(body).not.toHaveProperty("policy");
  });

  it("Play modifica la fecha y los datos por día; Pausa, Anterior y Siguiente", async () => {
    await launchWith(completedRun());
    await screen.findByTestId("value-dia-d-sim-player");

    expect(
      screen.getByTestId("value-dia-d-sim-sequence").textContent,
    ).toContain("DÍA-D 2024-01-02 → 2024-01-02 → HOY");
    expect(screen.getByTestId("value-dia-d-sim-day-counter").textContent).toBe(
      "día 1/3",
    );
    expect(screen.queryByTestId("value-dia-d-sim-summary")).toBeNull();

    fireEvent.click(screen.getByTestId("value-dia-d-sim-next"));
    expect(
      screen.getByTestId("value-dia-d-sim-sequence").textContent,
    ).toContain("2024-01-02 → 2024-01-03 → HOY");
    expect(screen.getByTestId("value-dia-d-sim-day-counter").textContent).toBe(
      "día 2/3",
    );
    expect(
      screen.getByTestId("value-dia-d-sim-positions").textContent,
    ).toContain("AAA: 10 @ 12.00");
    expect(
      screen.getByTestId("value-dia-d-sim-exit-reasons").textContent,
    ).toContain("stop_loss");
    expect(
      screen.getByTestId("value-dia-d-sim-queued-fills").textContent,
    ).toContain("AAA");
    expect(screen.getByTestId("value-dia-d-sim-caps").textContent).toContain(
      "120.00",
    );
    expect(screen.getByTestId("value-dia-d-sim-fills").textContent).toContain(
      "BUY AAA 10 @ 12.00",
    );
    expect(screen.getByTestId("value-dia-d-sim-vetos").textContent).toContain(
      "max_positions",
    );

    fireEvent.click(screen.getByTestId("value-dia-d-sim-prev"));
    expect(screen.getByTestId("value-dia-d-sim-day-counter").textContent).toBe(
      "día 1/3",
    );

    vi.useFakeTimers({ shouldAdvanceTime: true });
    fireEvent.click(screen.getByTestId("value-dia-d-sim-play"));
    expect(screen.getByTestId("value-dia-d-sim-play").textContent).toBe(
      "Pausa",
    );
    act(() => {
      vi.advanceTimersByTime(800);
    });
    expect(screen.getByTestId("value-dia-d-sim-day-counter").textContent).toBe(
      "día 2/3",
    );
    fireEvent.click(screen.getByTestId("value-dia-d-sim-play"));
    expect(screen.getByTestId("value-dia-d-sim-play").textContent).toBe("Play");
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(screen.getByTestId("value-dia-d-sim-day-counter").textContent).toBe(
      "día 2/3",
    );
    vi.useRealTimers();

    fireEvent.click(screen.getByTestId("value-dia-d-sim-next"));
    expect(screen.getByTestId("value-dia-d-sim-day-counter").textContent).toBe(
      "día 3/3",
    );
  });

  it("al llegar al final muestra el resumen y la evidencia de solo lectura", async () => {
    await launchWith(completedRun());
    await screen.findByTestId("value-dia-d-sim-player");
    fireEvent.click(screen.getByTestId("value-dia-d-sim-slider"));
    fireEvent.change(screen.getByTestId("value-dia-d-sim-slider"), {
      target: { value: "2" },
    });

    const summary = await screen.findByTestId("value-dia-d-sim-summary");
    expect(summary.textContent).toContain("+12.50%");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-drawdown").textContent,
    ).toBe("-4.20%");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-sharpe").textContent,
    ).toBe("1.2345");
    expect(screen.getByTestId("value-dia-d-sim-summary-bh").textContent).toBe(
      "+5.50%",
    );
    expect(
      screen.getByTestId("value-dia-d-sim-summary-excess").textContent,
    ).toBe("+7.00%");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-trades").textContent,
    ).toContain("2");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-honesty").textContent,
    ).toBe("walk-forward");
    expect(
      screen.getByTestId("value-dia-d-sim-strategy-identity").textContent,
    ).toContain("research_trials_top_k");
    expect(
      screen.getByTestId("value-dia-d-sim-policy-identity").textContent,
    ).toContain("frozen");
    expect(
      screen.getByTestId("value-dia-d-sim-declared-gaps").textContent,
    ).toContain("lab_pool_singleton_no_competition");
    expect(screen.getByTestId("value-dia-d-sim-export")).toBeTruthy();
  });

  it("queued declara worker apagado y permite cancelar", async () => {
    const queued = {
      ...completedRun(),
      status: "queued",
      result: {},
      progress: {},
    };
    apiMocks.cancelDiaDSimRun.mockResolvedValueOnce({
      ...queued,
      status: "cancelled",
    });
    await launchWith(queued);

    await screen.findByTestId("value-dia-d-sim-worker-off");
    expect(screen.getByTestId("value-dia-d-sim-status").textContent).toContain(
      "En cola",
    );
    expect(
      screen.getByTestId("value-dia-d-sim-worker-off").textContent,
    ).toContain("DIA_D_SIM_RUN_WORKER_ENABLED=false");

    fireEvent.click(screen.getByTestId("value-dia-d-sim-cancel"));
    await waitFor(() =>
      expect(apiMocks.cancelDiaDSimRun).toHaveBeenCalledWith("run-1"),
    );
  });

  it("un fallo strategy_not_resolved se declara cerrado y sin preset silencioso", async () => {
    const failed = {
      ...completedRun(),
      status: "failed",
      result: {},
      error:
        "strategy_not_resolved: no hay trial PIT ni propuesta durable para AAA",
    };
    await launchWith(failed);

    const error = await screen.findByTestId("value-dia-d-sim-run-error");
    expect(error.getAttribute("role")).toBe("alert");
    expect(error.textContent).toContain("strategy_not_resolved");
    expect(error.textContent).toContain("no se usa ningún preset por defecto");
  });

  it("un run completado sin dailyCurve declara hueco, no inventa días", async () => {
    await launchWith(
      completedRun({
        result: { honestyLabel: "walk-forward", dailyCurve: [], metrics: {} },
      }),
    );

    const empty = await screen.findByTestId("value-dia-d-sim-empty");
    expect(empty.textContent).toContain("Sin dato todavía");
    expect(screen.queryByTestId("value-dia-d-sim-summary")).toBeNull();
  });

  it("Modo A se ofrece etiquetado como hindsight y no envía labPoolTopK", async () => {
    apiMocks.createDiaDSimRun.mockResolvedValueOnce({
      ...completedRun(),
      status: "queued",
      result: {},
    });
    apiMocks.getDiaDSimRun.mockResolvedValue({
      ...completedRun(),
      status: "queued",
      result: {},
    });
    renderSim();
    fireEvent.click(screen.getByTestId("value-dia-d-sim-mode-a"));
    expect(screen.getByTestId("value-dia-d-sim-honesty").textContent).toContain(
      "Modo A",
    );
    fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));
    await waitFor(() =>
      expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
    );
    const body = apiMocks.createDiaDSimRun.mock.calls[0]?.[0];
    expect(body?.mode).toBe("A");
    expect(body).not.toHaveProperty("labPoolTopK");
  });
});

import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

import { SIM_WALK_HONESTY_TITLE } from "@/features/auto-sim-walk/sim-walk-honesty";

const state = vi.hoisted(() => ({
  accountId: "acc-1" as string | null,
  runs: [] as Array<Record<string, unknown>>,
}));

vi.mock("@/features/accounts/use-active-account", () => ({
  useActiveAccount: () => ({
    effectiveAccountId: state.accountId,
    account: state.accountId ? { id: state.accountId } : null,
    isLoading: false,
    accounts: [],
  }),
}));

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    status = 400;
  },
  api: {
    listDiaDSimRuns: vi.fn(async () => ({
      runs: state.runs,
      notes: [],
    })),
    getDiaDSimRun: vi.fn(async (id: string) => {
      const found = state.runs.find((run) => run.id === id);
      if (!found) throw new Error("missing");
      return found;
    }),
    createDiaDSimRun: vi.fn(),
    cancelDiaDSimRun: vi.fn(),
    getPortfolioAutoPolicy: vi.fn(async () => ({
      accountId: "acc-1",
      enabled: false,
      maxRiskPerTradePct: 1,
      maxPositionPct: 20,
      riskBudgetPct: 6,
      buyNotionalMin: 100,
      buyNotionalMax: 5000,
      sellNotionalMin: 100,
      portfolioGrossMax: null,
      cashReserveMin: 0,
      buyNotionalDayMax: null,
      buyNotionalWeekMax: null,
      maxOpenPositions: 8,
      maxSectorExposurePct: 40,
      maxSingleNamePct: 20,
      minNamesTarget: 3,
      autoAdoptTopRank: 3,
      autoRotateOnDegrade: false,
      requireLabValidated: true,
      feedbackMode: "advisory",
      armedAt: null,
      updatedAt: null,
      actor: null,
      version: 1,
      isDefault: true,
    })),
  },
}));

import { api } from "@/lib/api";
import { SimWalkPanel } from "@/features/auto-sim-walk/sim-walk-panel";

function renderPanel(path = "/auto/sistema?tab=sim-walk") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <SimWalkPanel />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  state.accountId = "acc-1";
  state.runs = [];
  vi.mocked(api.createDiaDSimRun).mockReset();
  vi.mocked(api.listDiaDSimRuns).mockClear();
});

afterEach(cleanup);

describe("SimWalkPanel", () => {
  it("muestra el banner hindsight en vacío", async () => {
    renderPanel();
    await waitFor(() => {
      expect(screen.getByTestId("sim-walk-honesty-banner")).toBeTruthy();
    });
    expect(screen.getByTestId("sim-walk-honesty-title").textContent).toBe(
      SIM_WALK_HONESTY_TITLE,
    );
    expect(screen.getByTestId("sim-walk-virtual-money")).toBeTruthy();
    expect(document.body.textContent).not.toContain("simulate_saved_policy");
  });

  it("en queued muestra motor apagado y progreso leído del DTO", async () => {
    state.runs = [
      {
        id: "run-q",
        accountId: "acc-1",
        status: "queued",
        payload: {},
        progress: { usedTradingDays: 0, requestedTradingDays: 12 },
        result: {},
        attempt: 0,
      },
    ];
    renderPanel("/auto/sistema?tab=sim-walk&run=run-q");
    await waitFor(() => {
      expect(screen.getByTestId("sim-walk-worker-off")).toBeTruthy();
    });
    expect(screen.getByTestId("sim-walk-run-progress").textContent).toContain(
      "0 / 12 días",
    );
    expect(screen.getByTestId("sim-walk-honesty-banner")).toBeTruthy();
  });

  it("reproductor recorre dailyCurve y no inventa métricas", async () => {
    state.runs = [
      {
        id: "run-done",
        accountId: "acc-1",
        status: "completed",
        payload: {},
        progress: { usedTradingDays: 2, requestedTradingDays: 2 },
        result: {
          honestyLabel: "hindsight",
          barsSource: "postgres:ohlcv_bars",
          schemaVersion: "dia-d-sim-walk-v5",
          truncated: false,
          aborted: false,
          dailyCurve: [
            {
              day: "2024-01-02",
              cash: 100000,
              equity: 100000,
              positions: {},
              vetoReasonCodes: [],
            },
            {
              day: "2024-01-03",
              cash: 98000,
              equity: 101200,
              positions: { SAN: 10 },
              vetoReasonCodes: ["cap_day"],
            },
          ],
          metrics: { netReturn: 0.012 },
          notes: ["Modo A = hindsight"],
        },
        attempt: 1,
      },
    ];
    renderPanel("/auto/sistema?tab=sim-walk&run=run-done");
    await waitFor(() => {
      expect(screen.getByTestId("sim-walk-player-day").textContent).toContain(
        "2024-01-02",
      );
    });
    expect(screen.getByTestId("sim-walk-honesty-banner")).toBeTruthy();
    expect(screen.getByTestId("sim-walk-bars-source").textContent).toContain(
      "postgres:ohlcv_bars",
    );
    expect(screen.getByTestId("sim-walk-detail-honesty").textContent).toBe(
      "hindsight",
    );
    expect(screen.getByTestId("sim-walk-metrics").textContent).toContain(
      "netReturn",
    );
    fireEvent.click(screen.getByTestId("sim-walk-player-next"));
    expect(screen.getByTestId("sim-walk-player-day").textContent).toContain(
      "2024-01-03",
    );
    expect(screen.getByTestId("sim-walk-player-equity").textContent).toContain(
      "101200",
    );
    expect(screen.getByTestId("sim-walk-player-vetos").textContent).toContain(
      "cap_day",
    );
    expect(screen.queryByTestId("sim-walk-worker-off")).toBeNull();
  });

  it("encola con política activa y modo A, sin barsBySymbol", async () => {
    vi.mocked(api.createDiaDSimRun).mockResolvedValue({
      id: "run-new",
      accountId: "acc-1",
      status: "queued",
      payload: {},
      progress: {},
      result: {},
      attempt: 0,
      created: true,
    });
    renderPanel();
    fireEvent.change(screen.getByTestId("sim-walk-universe"), {
      target: { value: "SAN.MC" },
    });
    fireEvent.click(screen.getByTestId("sim-walk-submit"));
    await waitFor(() => {
      expect(api.createDiaDSimRun).toHaveBeenCalled();
    });
    const body = vi.mocked(api.createDiaDSimRun).mock.calls[0]?.[0];
    expect(body?.mode).toBe("A");
    expect(body?.universe).toEqual(["SAN.MC"]);
    expect(body).not.toHaveProperty("barsBySymbol");
    expect(body).not.toHaveProperty("barsSource");
    expect(body?.policy).toBeTruthy();
  });
});

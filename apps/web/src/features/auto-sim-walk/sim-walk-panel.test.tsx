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

import {
  SIM_WALK_HONESTY_TITLE,
  SIM_WALK_HONESTY_TITLE_B,
  SIM_WALK_MODE_B_SCORE_NOTE,
  SIM_WALK_QUEUED_WAITING,
  SIM_WALK_WORKER_OFF,
} from "@/features/auto-sim-walk/sim-walk-honesty";
import { ApiError } from "@/lib/api";

const state = vi.hoisted(() => ({
  accountId: "acc-1" as string | null,
  runs: [] as Array<Record<string, unknown>>,
  savedPolicies: [] as Array<{ id: string; name: string }>,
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
    constructor(message: string, status = 400) {
      super(message);
      this.status = status;
    }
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
    getDiaDSimWorkerStatus: vi.fn(async () => ({
      schemaVersion: "dia-d-sim-worker-status-v1",
      workerEnabled: true,
      schedulerAlive: true,
      workerRunning: true,
      canProcess: true,
      reason: "ok",
      message: "Worker DIA-D listo.",
      activationAllowed: false,
    })),
    cancelDiaDSimRun: vi.fn(),
    listSavedPortfolioAutoPolicies: vi.fn(async () => state.savedPolicies),
    getPortfolioAutoPolicy: vi.fn(),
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
  state.savedPolicies = [];
  vi.mocked(api.createDiaDSimRun).mockReset();
  vi.mocked(api.cancelDiaDSimRun).mockReset();
  vi.mocked(api.listDiaDSimRuns).mockClear();
  vi.mocked(api.listSavedPortfolioAutoPolicies).mockClear();
  vi.mocked(api.getPortfolioAutoPolicy).mockClear();
  vi.mocked(api.getDiaDSimWorkerStatus).mockReset();
  vi.mocked(api.getDiaDSimWorkerStatus).mockResolvedValue({
    schemaVersion: "dia-d-sim-worker-status-v1",
    workerEnabled: true,
    schedulerAlive: true,
    workerRunning: true,
    canProcess: true,
    reason: "ok",
    message: "Worker DIA-D listo.",
    activationAllowed: false,
  });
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

  it("en queued con worker listo espera turno y no declara el motor apagado", async () => {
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
      expect(screen.getByTestId("sim-walk-queued-waiting")).toBeTruthy();
    });
    expect(screen.getByTestId("sim-walk-queued-waiting").textContent).toBe(
      SIM_WALK_QUEUED_WAITING,
    );
    expect(screen.queryByTestId("sim-walk-worker-off")).toBeNull();
    expect(screen.getByTestId("sim-walk-run-progress").textContent).toContain(
      "0 / 12 días",
    );
    expect(screen.getByTestId("sim-walk-honesty-banner")).toBeTruthy();
  });

  it("en queued con worker no disponible declara el motor apagado", async () => {
    vi.mocked(api.getDiaDSimWorkerStatus).mockResolvedValue({
      schemaVersion: "dia-d-sim-worker-status-v1",
      workerEnabled: false,
      schedulerAlive: false,
      workerRunning: false,
      canProcess: false,
      reason: "dia_d_worker_disabled",
      message: "El worker de simulacion DIA-D esta apagado.",
      activationAllowed: false,
    });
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
    expect(screen.getByTestId("sim-walk-worker-off").textContent).toBe(
      SIM_WALK_WORKER_OFF,
    );
    expect(screen.queryByTestId("sim-walk-queued-waiting")).toBeNull();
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
    expect(screen.queryByTestId("sim-walk-queued-waiting")).toBeNull();
  });

  it("encola sin policy inline: el servidor usa la activa", async () => {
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
    await waitFor(() => {
      expect(
        (screen.getByTestId("sim-walk-submit") as HTMLButtonElement).disabled,
      ).toBe(false);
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
    expect(body?.policy).toBeUndefined();
    expect(body?.savedPolicyId).toBeNull();
    expect(body?.allowSectorAsOfFallback).toBe(true);
    expect(body).not.toHaveProperty("maxTradingDays");
    expect(
      screen.getByTestId("sim-walk-max-days").getAttribute("max"),
    ).toBeNull();
    expect(api.getPortfolioAutoPolicy).not.toHaveBeenCalled();
  });

  it("envía maxTradingDays solo si se informa y permite desmarcar fallback sectorial", async () => {
    vi.mocked(api.createDiaDSimRun).mockResolvedValue({
      id: "run-days",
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
    fireEvent.change(screen.getByTestId("sim-walk-max-days"), {
      target: { value: "500" },
    });
    fireEvent.click(screen.getByTestId("sim-walk-sector-fallback"));
    await waitFor(() => {
      expect(
        (screen.getByTestId("sim-walk-submit") as HTMLButtonElement).disabled,
      ).toBe(false);
    });
    fireEvent.click(screen.getByTestId("sim-walk-submit"));
    await waitFor(() => {
      expect(api.createDiaDSimRun).toHaveBeenCalled();
    });
    const body = vi.mocked(api.createDiaDSimRun).mock.calls[0]?.[0];
    expect(body?.maxTradingDays).toBe(500);
    expect(body).not.toHaveProperty("allowSectorAsOfFallback");
  });

  it("run completado con ventana limitada muestra aviso de rango solicitado vs efectivo", async () => {
    state.runs = [
      {
        id: "run-short",
        accountId: "acc-1",
        status: "completed",
        payload: { t0: "2020-01-01", t1: "2026-12-19" },
        progress: { usedTradingDays: 1, requestedTradingDays: 1 },
        result: {
          honestyLabel: "walk-forward",
          dailyCurve: [],
          metrics: {},
          notes: [],
          requestedWindow: { t0: "2020-01-01", t1: "2026-12-19" },
          effectiveWindow: {
            t0: "2026-10-30",
            t1: "2026-12-18",
            sessions: 35,
          },
          windowFallback: {
            limited: true,
            reasons: ["strategy_pit_available_from"],
            backfill: {
              attempted: true,
              status: "unavailable",
              detail: "provider_disabled",
            },
          },
        },
        attempt: 1,
      },
    ];
    renderPanel("/auto/sistema?tab=sim-walk&run=run-short");
    const warning = await screen.findByTestId(
      "sim-walk-range-fallback-warning",
    );
    expect(warning.getAttribute("role")).toBe("note");
    expect(warning.textContent).toContain("2020-01-01 → 2026-12-19");
    expect(warning.textContent).toContain("2026-10-30 → 2026-12-18");
    expect(warning.textContent).toContain("35 sesiones");
    expect(warning.textContent).toContain("estrategia PIT");
    expect(warning.textContent).toContain("no fue posible");
  });

  it("Modo B: banner walk-forward, nota CPCV_v1 + K penalty y POST mode B", async () => {
    vi.mocked(api.createDiaDSimRun).mockResolvedValue({
      id: "run-b",
      accountId: "acc-1",
      status: "queued",
      payload: {},
      progress: {},
      result: {},
      attempt: 0,
      created: true,
    });
    renderPanel();
    fireEvent.click(screen.getByTestId("sim-walk-mode-b"));
    await waitFor(() => {
      expect(screen.getByTestId("sim-walk-honesty-title").textContent).toBe(
        SIM_WALK_HONESTY_TITLE_B,
      );
    });
    expect(screen.getByTestId("sim-walk-mode-b-note").textContent).toBe(
      SIM_WALK_MODE_B_SCORE_NOTE,
    );
    expect(screen.getByTestId("sim-walk-lab-pool-top-k")).toBeTruthy();
    expect(
      (screen.getByTestId("sim-walk-lab-pool-top-k") as HTMLInputElement).value,
    ).toBe("5");
    fireEvent.change(screen.getByTestId("sim-walk-lab-pool-top-k"), {
      target: { value: "3" },
    });
    fireEvent.change(screen.getByTestId("sim-walk-universe"), {
      target: { value: "SAN.MC" },
    });
    await waitFor(() => {
      expect(
        (screen.getByTestId("sim-walk-submit") as HTMLButtonElement).disabled,
      ).toBe(false);
    });
    fireEvent.click(screen.getByTestId("sim-walk-submit"));
    await waitFor(() => {
      expect(api.createDiaDSimRun).toHaveBeenCalled();
    });
    const body = vi.mocked(api.createDiaDSimRun).mock.calls[0]?.[0];
    expect(body?.mode).toBe("B");
    expect(body?.universe).toEqual(["SAN.MC"]);
    expect(body?.labPoolTopK).toBe(3);
  });

  it("Modo A no muestra ni envía labPoolTopK", async () => {
    vi.mocked(api.createDiaDSimRun).mockResolvedValue({
      id: "run-a",
      accountId: "acc-1",
      status: "queued",
      payload: {},
      progress: {},
      result: {},
      attempt: 0,
      created: true,
    });
    renderPanel();
    expect(screen.queryByTestId("sim-walk-lab-pool-top-k")).toBeNull();
    fireEvent.change(screen.getByTestId("sim-walk-universe"), {
      target: { value: "SAN.MC" },
    });
    await waitFor(() => {
      expect(
        (screen.getByTestId("sim-walk-submit") as HTMLButtonElement).disabled,
      ).toBe(false);
    });
    fireEvent.click(screen.getByTestId("sim-walk-submit"));
    await waitFor(() => {
      expect(api.createDiaDSimRun).toHaveBeenCalled();
    });
    const body = vi.mocked(api.createDiaDSimRun).mock.calls[0]?.[0];
    expect(body?.mode).toBe("A");
    expect(body).not.toHaveProperty("labPoolTopK");
  });

  it("no encola si el worker DIA-D no puede procesar", async () => {
    vi.mocked(api.getDiaDSimWorkerStatus).mockResolvedValueOnce({
      schemaVersion: "dia-d-sim-worker-status-v1",
      workerEnabled: false,
      schedulerAlive: false,
      workerRunning: false,
      canProcess: false,
      reason: "dia_d_worker_disabled",
      message: "El worker de simulacion DIA-D esta apagado.",
      activationAllowed: false,
    });
    renderPanel();
    fireEvent.change(screen.getByTestId("sim-walk-universe"), {
      target: { value: "SAN.MC" },
    });
    await waitFor(() => {
      expect(screen.getByTestId("sim-walk-worker-blocked")).toBeTruthy();
    });
    expect(
      (screen.getByTestId("sim-walk-submit") as HTMLButtonElement).disabled,
    ).toBe(true);
    fireEvent.click(screen.getByTestId("sim-walk-submit"));
    expect(api.createDiaDSimRun).not.toHaveBeenCalled();
  });

  it("resultado walk-forward muestra banner Modo B aunque el selector sea A", async () => {
    state.runs = [
      {
        id: "run-wf",
        accountId: "acc-1",
        status: "completed",
        payload: {},
        progress: { usedTradingDays: 1, requestedTradingDays: 1 },
        result: {
          honestyLabel: "walk-forward",
          barsSource: "postgres:ohlcv_bars",
          dailyCurve: [],
          metrics: {},
          notes: [],
        },
        attempt: 1,
      },
    ];
    renderPanel("/auto/sistema?tab=sim-walk&run=run-wf");
    await waitFor(() => {
      expect(screen.getByTestId("sim-walk-detail-honesty").textContent).toBe(
        "walk-forward",
      );
    });
    expect(screen.getByTestId("sim-walk-honesty-title").textContent).toBe(
      SIM_WALK_HONESTY_TITLE_B,
    );
    expect(screen.queryByTestId("sim-walk-worker-off")).toBeNull();
    expect(screen.queryByTestId("sim-walk-queued-waiting")).toBeNull();
  });

  it("selector de política guardada envía savedPolicyId sin policy", async () => {
    state.savedPolicies = [{ id: "saved-1", name: "Conservadora" }];
    vi.mocked(api.createDiaDSimRun).mockResolvedValue({
      id: "run-saved",
      accountId: "acc-1",
      status: "queued",
      payload: {},
      progress: {},
      result: {},
      attempt: 0,
      created: true,
    });
    renderPanel();
    await waitFor(() => {
      expect(api.listSavedPortfolioAutoPolicies).toHaveBeenCalled();
    });
    fireEvent.change(screen.getByTestId("sim-walk-universe"), {
      target: { value: "ITX.MC" },
    });
    fireEvent.change(screen.getByTestId("sim-walk-saved-policy"), {
      target: { value: "saved-1" },
    });
    await waitFor(() => {
      expect(
        (screen.getByTestId("sim-walk-submit") as HTMLButtonElement).disabled,
      ).toBe(false);
    });
    fireEvent.click(screen.getByTestId("sim-walk-submit"));
    await waitFor(() => {
      expect(api.createDiaDSimRun).toHaveBeenCalled();
    });
    const body = vi.mocked(api.createDiaDSimRun).mock.calls[0]?.[0];
    expect(body?.savedPolicyId).toBe("saved-1");
    expect(body?.policy).toBeUndefined();
  });

  it("poll pausado muestra Reanudar y al pulsar vuelve a consultar", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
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
      expect(screen.getByTestId("sim-walk-queued-waiting")).toBeTruthy();
    });
    // Cap de poll en cola = 5 min.
    await vi.advanceTimersByTimeAsync(5 * 60 * 1000 + 20_000);
    await waitFor(() => {
      expect(screen.getByTestId("sim-walk-poll-resume")).toBeTruthy();
    });
    const listCallsBefore = vi.mocked(api.listDiaDSimRuns).mock.calls.length;
    fireEvent.click(screen.getByTestId("sim-walk-poll-resume"));
    await waitFor(() => {
      expect(vi.mocked(api.listDiaDSimRuns).mock.calls.length).toBeGreaterThan(
        listCallsBefore,
      );
    });
    expect(screen.queryByTestId("sim-walk-poll-resume")).toBeNull();
    vi.useRealTimers();
  });

  it("cancel fallido muestra error y el botón se deshabilita en pending", async () => {
    state.runs = [
      {
        id: "run-q",
        accountId: "acc-1",
        status: "queued",
        payload: {},
        progress: {},
        result: {},
        attempt: 0,
      },
    ];
    let resolveCancel: ((value: unknown) => void) | undefined;
    vi.mocked(api.cancelDiaDSimRun).mockImplementation(
      () =>
        new Promise((resolve, reject) => {
          resolveCancel = () => reject(new ApiError("cancel failed", 500));
        }),
    );
    renderPanel("/auto/sistema?tab=sim-walk&run=run-q");
    await waitFor(() => {
      expect(screen.getByTestId("sim-walk-cancel")).toBeTruthy();
    });
    fireEvent.click(screen.getByTestId("sim-walk-cancel"));
    await waitFor(() => {
      expect(
        (screen.getByTestId("sim-walk-cancel") as HTMLButtonElement).disabled,
      ).toBe(true);
    });
    resolveCancel?.(null);
    await waitFor(() => {
      expect(screen.getByTestId("sim-walk-cancel-error").textContent).toContain(
        "cancel failed",
      );
    });
  });
});

import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ValueDiaDSimulator } from "@/features/auto-sim-walk/value-dia-d-simulator";

const apiMocks = vi.hoisted(() => ({
  createDiaDSimRun: vi.fn(),
  getDiaDSimRun: vi.fn(),
  cancelDiaDSimRun: vi.fn(),
  listSavedPortfolioAutoPolicies: vi.fn(),
}));

const accountState = vi.hoisted(() => ({
  accountId: "acc-1" as string | null,
}));

vi.mock("@/features/accounts/use-active-account", () => ({
  useActiveAccount: () => ({
    effectiveAccountId: accountState.accountId,
    account: accountState.accountId ? { id: accountState.accountId } : null,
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

function runForSymbol(
  symbol: string,
  overrides: {
    id?: string;
    created?: boolean;
    payload?: Record<string, unknown>;
    result?: Record<string, unknown>;
  } = {},
) {
  const base = completedRun();
  return {
    ...base,
    ...(overrides.id ? { id: overrides.id } : {}),
    ...(overrides.created !== undefined ? { created: overrides.created } : {}),
    payload: {
      ...base.payload,
      valueSymbol: symbol,
      mode: "B",
      t0: "2024-01-02",
      t1: TODAY,
      ...(overrides.payload ?? {}),
    },
    result: {
      ...(base.result as Record<string, unknown>),
      valueSymbol: symbol,
      ...(overrides.result ?? {}),
    },
  };
}

async function readBlobText(blob: Blob): Promise<string> {
  return await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(blob);
  });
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
  const defaultDiaD = "defaultDiaD" in props ? props.defaultDiaD : "2024-01-02";
  const ui = (
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ValueDiaDSimulator
          symbol={props.symbol ?? "AAA"}
          defaultDiaD={defaultDiaD}
          onClose={props.onClose}
        />
      </MemoryRouter>
    </QueryClientProvider>
  );
  const view = render(ui);
  return {
    rerenderSim: (
      nextProps: {
        symbol?: string;
        defaultDiaD?: string | null;
        onClose?: () => void;
      } = props,
    ) => {
      const nextDefaultDiaD =
        "defaultDiaD" in nextProps ? nextProps.defaultDiaD : "2024-01-02";
      view.rerender(
        <QueryClientProvider client={client}>
          <MemoryRouter>
            <ValueDiaDSimulator
              symbol={nextProps.symbol ?? "AAA"}
              defaultDiaD={nextDefaultDiaD}
              onClose={nextProps.onClose}
            />
          </MemoryRouter>
        </QueryClientProvider>,
      );
    },
  };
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
  accountState.accountId = "acc-1";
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
    ).toContain("AAA: 10 @ 12,00");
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
    expect(summary.textContent).toContain("+12,50 %");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-drawdown").textContent,
    ).toBe("-4,20 %");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-sharpe").textContent,
    ).toBe("1.2345");
    expect(screen.getByTestId("value-dia-d-sim-summary-bh").textContent).toBe(
      "+5,50 %",
    );
    expect(
      screen.getByTestId("value-dia-d-sim-summary-excess").textContent,
    ).toBe("+7,00 %");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-fills").textContent,
    ).toBe("2");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-closed-trips").textContent,
    ).toBe("1");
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

  it("un run existente de otro símbolo no se presenta ni se exporta como del seleccionado", async () => {
    const foreign = {
      ...runForSymbol("AAPL", { id: "run-aapl", created: false }),
    };
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(foreign);
    apiMocks.getDiaDSimRun.mockResolvedValue(foreign);
    renderSim({ symbol: "AAA" });

    fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));

    const conflict = await screen.findByTestId(
      "value-dia-d-sim-symbol-conflict",
    );
    expect(conflict.getAttribute("role")).toBe("alert");
    expect(conflict.textContent).toContain("AAPL");
    expect(conflict.textContent).toContain("AAA");
    expect(conflict.textContent).toContain("run-aapl");
    expect(screen.queryByTestId("value-dia-d-sim-run")).toBeNull();
    expect(screen.queryByTestId("value-dia-d-sim-player")).toBeNull();
    expect(screen.queryByTestId("value-dia-d-sim-summary")).toBeNull();
    expect(screen.queryByTestId("value-dia-d-sim-export")).toBeNull();
    expect(apiMocks.getDiaDSimRun).not.toHaveBeenCalled();
  });

  it("si result.valueSymbol discrepa del payload/solicitado, falla cerrado", async () => {
    const mismatch = runForSymbol("AAA", {
      id: "run-mismatch",
      created: false,
      result: { valueSymbol: "BBBB" },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(mismatch);
    renderSim({ symbol: "AAA" });

    fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));

    const conflict = await screen.findByTestId(
      "value-dia-d-sim-symbol-conflict",
    );
    expect(conflict.textContent).toContain("BBBB");
    expect(screen.queryByTestId("value-dia-d-sim-player")).toBeNull();
  });

  it("un GET con identidad ajena tampoco se presenta como el símbolo seleccionado", async () => {
    const self = runForSymbol("AAA", { id: "run-1", created: true });
    const foreignDetail = runForSymbol("AAPL", {
      id: "run-1",
      created: true,
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(self);
    apiMocks.getDiaDSimRun.mockResolvedValueOnce(foreignDetail);
    renderSim({ symbol: "AAA" });

    fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));

    const conflict = await screen.findByTestId(
      "value-dia-d-sim-symbol-conflict",
    );
    expect(conflict.textContent).toContain("AAPL");
    expect(screen.queryByTestId("value-dia-d-sim-player")).toBeNull();
  });

  it("congela DÍA-D del run: editar el formulario no cambia cabecera, resumen ni exportación", async () => {
    const frozenRun = runForSymbol("AAA", {
      id: "run-frozen",
      created: true,
      payload: { t0: "2024-01-03", t1: TODAY },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(frozenRun);
    apiMocks.getDiaDSimRun.mockResolvedValue(frozenRun);
    renderSim({ symbol: "AAA", defaultDiaD: "2024-01-02" });

    fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));
    await screen.findByTestId("value-dia-d-sim-player");

    fireEvent.change(screen.getByTestId("value-dia-d-sim-date"), {
      target: { value: "2024-01-05" },
    });
    expect(
      (screen.getByTestId("value-dia-d-sim-date") as HTMLInputElement).value,
    ).toBe("2024-01-05");
    expect(
      screen.getByTestId("value-dia-d-sim-sequence").textContent,
    ).toContain("DÍA-D 2024-01-03 → 2024-01-02");

    fireEvent.change(screen.getByTestId("value-dia-d-sim-slider"), {
      target: { value: "2" },
    });
    const summary = await screen.findByTestId("value-dia-d-sim-summary");
    expect(summary.textContent).toContain("DÍA-D 2024-01-03");

    const blobs: Blob[] = [];
    const downloads: string[] = [];
    const originalCreate = URL.createObjectURL;
    const originalRevoke = URL.revokeObjectURL;
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      writable: true,
      value: (blob: Blob) => {
        blobs.push(blob);
        return "blob:test";
      },
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      writable: true,
      value: () => undefined,
    });
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(function captureDownload(this: HTMLAnchorElement) {
        downloads.push(this.download);
      });
    try {
      fireEvent.click(screen.getByTestId("value-dia-d-sim-export"));
      await waitFor(() => expect(blobs).toHaveLength(1));
      const parsed = JSON.parse(await readBlobText(blobs[0] as Blob)) as Record<
        string,
        unknown
      >;
      expect(parsed.symbol).toBe("AAA");
      expect(parsed.diaD).toBe("2024-01-03");
      expect(parsed.today).toBe(TODAY);
      expect(parsed.runId).toBe("run-frozen");
      expect(downloads[0]).toContain("2024-01-03");
      expect(downloads[0]).not.toContain("2024-01-05");
    } finally {
      clickSpy.mockRestore();
      Object.defineProperty(URL, "createObjectURL", {
        configurable: true,
        writable: true,
        value: originalCreate,
      });
      Object.defineProperty(URL, "revokeObjectURL", {
        configurable: true,
        writable: true,
        value: originalRevoke,
      });
    }
  });

  it("cambiar de cuenta limpia la política guardada seleccionada y no la envía a la nueva cuenta", async () => {
    const run = runForSymbol("AAA", { id: "run-acc-2", created: true });
    apiMocks.listSavedPortfolioAutoPolicies.mockResolvedValue([
      { id: "pol-1", name: "Política 1" },
    ]);
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    const { rerenderSim } = renderSim();

    await screen.findByRole("option", { name: "Política 1" });
    const select = screen.getByTestId(
      "value-dia-d-sim-policy",
    ) as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "pol-1" } });
    expect(select.value).toBe("pol-1");

    accountState.accountId = "acc-2";
    apiMocks.listSavedPortfolioAutoPolicies.mockResolvedValue([
      { id: "pol-2", name: "Política 2" },
    ]);
    rerenderSim();
    await waitFor(() => expect(select.value).toBe(""));
    await screen.findByRole("option", { name: "Política 2" });

    fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));
    await waitFor(() =>
      expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
    );
    expect(apiMocks.createDiaDSimRun.mock.calls[0]?.[0]).toMatchObject({
      savedPolicyId: null,
    });
  });

  it("distingue error de carga de políticas de una lista vacía", async () => {
    apiMocks.listSavedPortfolioAutoPolicies.mockRejectedValueOnce(
      new Error("network down"),
    );
    renderSim();

    const error = await screen.findByTestId("value-dia-d-sim-policies-error");
    expect(error.getAttribute("role")).toBe("alert");
    expect(error.textContent).toContain("No se pudieron cargar");
    expect(screen.queryByTestId("value-dia-d-sim-policies-empty")).toBeNull();
  });

  it("presenta el error de lectura del run sin ocultarlo tras el último estado conocido", async () => {
    const run = runForSymbol("AAA", { id: "run-read-error", created: true });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockRejectedValueOnce(new Error("network down"));
    renderSim();

    fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));

    const readError = await screen.findByTestId("value-dia-d-sim-read-error");
    expect(readError.getAttribute("role")).toBe("alert");
    expect(readError.textContent).toContain("último estado conocido");
    expect(readError.textContent).toContain("no equivale");
  });

  it("la curva separa tramos en huecos y muestra leyenda de equity y caja", async () => {
    const base = completedRun();
    const baseResult = base.result as {
      dailyCurve: Array<Record<string, unknown>>;
    } & Record<string, unknown>;
    const template = baseResult.dailyCurve[0] as Record<string, unknown>;
    const row = (day: string, equity: number | null, cash: number | null) => ({
      ...template,
      day,
      equity,
      cash,
      positions: {},
      marks: {},
      fills: [],
      approvedBuys: [],
      approvedSells: [],
      exitReasonCodes: [],
      queuedFills: [],
      vetoReasonCodes: [],
    });
    const gapRun = runForSymbol("AAA", {
      id: "run-gaps",
      created: true,
      result: {
        dailyCurve: [
          row("2024-01-02", 100, 100),
          row("2024-01-03", 110, 90),
          row("2024-01-04", null, null),
          row("2024-01-05", 120, 80),
          row("2024-01-06", 130, 70),
        ],
      },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(gapRun);
    apiMocks.getDiaDSimRun.mockResolvedValue(gapRun);
    renderSim();

    fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));
    await screen.findByTestId("value-dia-d-sim-player");

    const equityLines = screen.getAllByTestId("value-dia-d-sim-equity-line");
    expect(equityLines).toHaveLength(2);
    for (const line of equityLines) {
      expect(line.tagName.toLowerCase()).toBe("polyline");
      expect((line.getAttribute("points") ?? "").split(" ")).toHaveLength(2);
    }
    const cashLines = screen.getAllByTestId("value-dia-d-sim-cash-line");
    expect(cashLines).toHaveLength(2);
    expect(
      screen.getAllByTestId("value-dia-d-sim-curve-gap-marker"),
    ).toHaveLength(1);
    const legend = screen.getByTestId("value-dia-d-sim-curve-legend");
    expect(legend.textContent).toContain("Equity");
    expect(legend.textContent).toContain("Caja");
  });

  it("sin fecha de referencia muestra el aviso de fecha predeterminada y limita el máximo a ayer", async () => {
    renderSim({ defaultDiaD: null });

    const note = screen.getByTestId("value-dia-d-sim-default-date-note");
    expect(note.textContent).toContain("30 días");
    const dateInput = screen.getByTestId(
      "value-dia-d-sim-date",
    ) as HTMLInputElement;
    const yesterday = new Date(`${TODAY}T00:00:00Z`);
    yesterday.setUTCDate(yesterday.getUTCDate() - 1);
    expect(dateInput.max).toBe(yesterday.toISOString().slice(0, 10));

    fireEvent.change(dateInput, { target: { value: TODAY } });
    expect(dateInput.checkValidity()).toBe(false);
    fireEvent.submit(screen.getByTestId("value-dia-d-sim-form"));
    const error = await screen.findByTestId("value-dia-d-sim-error");
    expect(error.textContent).toContain("anterior a hoy");
    expect(apiMocks.createDiaDSimRun).not.toHaveBeenCalled();
  });

  it("el resumen separa fills de operaciones cerradas y declara el hueco si no constan", async () => {
    const base = completedRun();
    const metrics = {
      ...(base.result.metrics as Record<string, unknown>),
    };
    delete metrics.closedRoundTrips;
    const run = runForSymbol("AAA", {
      id: "run-no-trips",
      created: true,
      result: { metrics },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim();

    fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));
    await screen.findByTestId("value-dia-d-sim-player");
    fireEvent.change(screen.getByTestId("value-dia-d-sim-slider"), {
      target: { value: "2" },
    });
    await screen.findByTestId("value-dia-d-sim-summary");

    expect(
      screen.getByTestId("value-dia-d-sim-summary-fills").textContent,
    ).toBe("2");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-closed-trips").textContent,
    ).toBe("Sin dato todavía");
  });
});

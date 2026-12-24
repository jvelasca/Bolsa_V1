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
import { STUDY_POLICY_SELECTION } from "@/features/auto-sim-walk/value-dia-d-study-policy";

const DEFAULT_STUDY_POLICY = {
  enabled: true,
  buyNotionalMax: 100000,
  maxPositionPct: 95,
  maxSingleNamePct: 95,
  maxRiskPerTradePct: 10,
  maxOpenPositions: 1,
};

const apiMocks = vi.hoisted(() => ({
  createDiaDSimRun: vi.fn(),
  getDiaDSimRun: vi.fn(),
  cancelDiaDSimRun: vi.fn(),
  listSavedPortfolioAutoPolicies: vi.fn(),
  getPortfolioAutoPolicy: vi.fn(),
  persistDiaDSessionEvidence: vi.fn(),
  getDiaDSimPitPreflight: vi.fn(),
  getDiaDSimWorkerStatus: vi.fn(),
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

function readyPreflight(
  overrides: {
    ok?: boolean;
    earliest?: string | null;
    symbol?: string;
    gaps?: string[];
    messages?: string[];
    warnings?: string[];
    warningMessages?: string[];
  } = {},
) {
  const symbol = overrides.symbol ?? "AAA";
  const gaps = overrides.gaps ?? [];
  const messages = overrides.messages ?? [];
  return {
    schemaVersion: "dia-d-sim-pit-preflight-v1",
    ok: overrides.ok ?? true,
    t0: "2024-01-02",
    gaps: [],
    blockingGaps: [],
    warnings: overrides.warnings ?? [],
    gapMessages: [],
    summary: {
      total: 1,
      ready: gaps.length === 0 ? 1 : 0,
      blocked: gaps.length === 0 ? 0 : 1,
    },
    instruments: [
      {
        key: symbol,
        instrumentId: `inst-${symbol.toLowerCase()}`,
        symbol,
        exchange: "BME",
        currency: "EUR",
        sector: "industrials",
        sectorAsOf: "2021-11-11",
        faSchemaVersion: "fa_statement_pack_v2",
        faPitStatus: gaps.includes("fa_pit_missing") ? "missing" : "ok",
        faPitReady: !gaps.includes("fa_pit_missing"),
        faFirstAvailableAt: "2021-02-23",
        warmupDate: "2021-08-26",
        liquidityDate: "2021-08-26",
        earliestCertifiableDate:
          "earliest" in overrides ? overrides.earliest : "2021-11-11",
        earliestCertifiableDateGaps: [],
        barsAvailable: 120,
        validSessions: 120,
        liquidityNotional: 1_000_000,
        gaps,
        blockingGaps: gaps,
        warnings: overrides.warnings ?? [],
        messages,
        warningMessages: overrides.warningMessages ?? [],
      },
    ],
    universeMode: "value",
    universeSource: "argument:symbol",
    allowSectorAsOfFallback: true,
  };
}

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
      studyExperiment: "walk_forward",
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
    instrumentId?: string | null;
    variant?: "card" | "page";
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
          instrumentId={props.instrumentId ?? null}
          variant={props.variant}
        />
      </MemoryRouter>
    </QueryClientProvider>
  );
  const view = render(ui);
  return {
    client,
    rerenderSim: (
      nextProps: {
        symbol?: string;
        defaultDiaD?: string | null;
        onClose?: () => void;
        instrumentId?: string | null;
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
              instrumentId={nextProps.instrumentId ?? null}
            />
          </MemoryRouter>
        </QueryClientProvider>,
      );
    },
  };
}

async function waitPreflightReady() {
  await waitFor(() => {
    expect(
      screen
        .getByTestId("value-dia-d-sim-preflight")
        .getAttribute("data-ready"),
    ).toBe("true");
  });
}

async function clickLaunch() {
  await waitPreflightReady();
  fireEvent.click(screen.getByTestId("value-dia-d-sim-launch"));
}

async function launchWith(run: unknown) {
  apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
  apiMocks.getDiaDSimRun.mockResolvedValue(run);
  renderSim();
  await clickLaunch();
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
  apiMocks.getPortfolioAutoPolicy.mockReset();
  apiMocks.getPortfolioAutoPolicy.mockResolvedValue({
    accountId: "acc-1",
    enabled: true,
    isDefault: true,
  });
  apiMocks.persistDiaDSessionEvidence.mockReset();
  apiMocks.persistDiaDSessionEvidence.mockResolvedValue({});
  apiMocks.getDiaDSimPitPreflight.mockReset();
  apiMocks.getDiaDSimPitPreflight.mockResolvedValue(readyPreflight());
  apiMocks.getDiaDSimWorkerStatus.mockReset();
  apiMocks.getDiaDSimWorkerStatus.mockResolvedValue({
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
    // Los textos técnicos quedan agrupados en "Alcance y límites" sin perder sus testids.
    expect(screen.getByTestId("value-dia-d-sim-scope-details")).toBeTruthy();
    expect(
      screen.getByTestId("value-dia-d-sim-honesty-scope").closest("details"),
    ).toBe(screen.getByTestId("value-dia-d-sim-scope-details"));
    expect(
      screen
        .getByTestId("value-dia-d-sim-range-fallback-hint")
        .closest("details"),
    ).toBe(screen.getByTestId("value-dia-d-sim-scope-details"));
    expect(
      screen.getByTestId("value-dia-d-sim-sector-fallback").closest("details"),
    ).toBeNull();
    expect(
      screen.getByTestId("value-dia-d-sim-sector-fallback-details").textContent,
    ).toContain("pit_sector_missing_as_of_fallback");

    await clickLaunch();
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
    expect(body?.policy).toMatchObject(DEFAULT_STUDY_POLICY);
    expect(body).not.toHaveProperty("allowSectorAsOfFallback");
    expect(body).not.toHaveProperty("maxTradingDays");
  });

  it("muestra aviso de rango solicitado vs disponible, usa fechas efectivas y lo exporta", async () => {
    const limited = runForSymbol("AAA", {
      id: "run-limited",
      created: true,
      payload: { t0: "2020-01-01", t1: TODAY },
      result: {
        requestedWindow: { t0: "2020-01-01", t1: TODAY },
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
            status: "failed",
            detail: "timeout",
          },
        },
        declaredGaps: [
          "requested_range_clamped_to_available",
          "requested_range_backfill_unavailable",
        ],
      },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(limited);
    apiMocks.getDiaDSimRun.mockResolvedValue(limited);
    apiMocks.getDiaDSimPitPreflight.mockResolvedValue(
      readyPreflight({ earliest: "2020-01-01" }),
    );
    renderSim({ defaultDiaD: "2020-01-01" });

    await clickLaunch();
    const warning = await screen.findByTestId(
      "value-dia-d-sim-range-fallback-warning",
    );
    expect(warning.getAttribute("role")).toBe("note");
    expect(warning.textContent).toContain("Solicitado: 2020-01-01 →");
    expect(warning.textContent).toContain(
      "Simulado con el máximo de datos disponible: 2026-10-30 → 2026-12-18 (35 sesiones)",
    );
    expect(warning.textContent).toContain("estrategia PIT");
    expect(warning.textContent).toContain("no fue posible");
    expect(
      screen.getByTestId("value-dia-d-sim-sequence").textContent,
    ).toContain("DÍA-D 2026-10-30");

    const blobs: Blob[] = [];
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
      .mockImplementation(() => undefined);
    try {
      fireEvent.change(screen.getByTestId("value-dia-d-sim-slider"), {
        target: { value: "2" },
      });
      await screen.findByTestId("value-dia-d-sim-summary");
      fireEvent.click(screen.getByTestId("value-dia-d-sim-export"));
      await waitFor(() => expect(blobs).toHaveLength(1));
      const parsed = JSON.parse(await readBlobText(blobs[0] as Blob)) as Record<
        string,
        unknown
      >;
      expect(parsed.studyExperimentLabel).toContain("Walk-forward");
      expect(parsed.activationAllowed).toBe(false);
      expect(parsed.requestedWindow).toEqual({ t0: "2020-01-01", t1: TODAY });
      expect(parsed.effectiveWindow).toEqual({
        t0: "2026-10-30",
        t1: "2026-12-18",
        sessions: 35,
      });
      expect(parsed.windowFallback).toMatchObject({ limited: true });
      const run = parsed.run as { warnings?: string[] };
      expect(run.warnings?.join(" ")).toContain("2020-01-01");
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

  it("muestra aviso si el resultado se truncó por maxTradingDays", async () => {
    const truncated = runForSymbol("AAA", {
      id: "run-truncated",
      created: true,
      result: { truncated: true },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(truncated);
    apiMocks.getDiaDSimRun.mockResolvedValue(truncated);
    renderSim();
    await clickLaunch();
    const warning = await screen.findByTestId(
      "value-dia-d-sim-truncated-warning",
    );
    expect(warning.getAttribute("role")).toBe("note");
    expect(warning.textContent).toContain("tope de días de trading");
    expect(
      screen.queryByTestId("value-dia-d-sim-range-fallback-warning"),
    ).toBeNull();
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
    // En tarjeta (ESTUDIO) el resumen completo está visible desde que el run completa,
    // sin esperar a que la película llegue al último día.
    const cardSummary = screen.getByTestId("value-dia-d-sim-summary");
    expect(cardSummary.textContent).toContain("Resumen final");
    expect(cardSummary.textContent).toContain("Retorno neto");
    expect(screen.getByTestId("value-dia-d-sim-card-verdict")).toBeTruthy();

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
      screen.getByTestId("value-dia-d-sim-summary-experiment").textContent,
    ).toContain("Walk-forward");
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

  it("running con avance real pinta reloj, tiempo transcurrido y barra determinada", async () => {
    const running = {
      ...completedRun(),
      status: "running",
      result: {},
      progress: {
        usedTradingDays: 2,
        requestedTradingDays: 10,
        day: "2024-01-03",
      },
      createdAt: new Date(Date.now() - 120_000).toISOString(),
      startedAt: new Date(Date.now() - 61_000).toISOString(),
    };
    await launchWith(running);

    const card = await screen.findByTestId("value-dia-d-sim-progress-bar");
    expect(card.getAttribute("role")).toBe("status");
    expect(card.getAttribute("aria-busy")).toBe("true");
    expect(card.getAttribute("data-status")).toBe("running");
    expect(card.getAttribute("data-indeterminate")).toBeNull();
    const bar = screen.getByRole("progressbar", {
      name: "Progreso de la simulación",
    });
    expect(bar).toHaveAttribute("aria-valuenow", "20");
    expect(bar).not.toHaveAttribute("aria-valuetext");
    const elapsed = screen.getByTestId("value-dia-d-sim-elapsed");
    expect(elapsed.textContent).toMatch(/^En curso · \d{2}:\d{2}$/);
    expect(screen.getByTestId("value-dia-d-sim-status").textContent).toContain(
      "En curso",
    );
    expect(
      screen.getByTestId("value-dia-d-sim-progress").textContent,
    ).toContain("2 / 10 días");
    expect(screen.getByTestId("value-dia-d-sim-cancel")).toBeTruthy();
    // La configuración queda plegada mientras hay un run activo.
    expect(screen.queryByTestId("value-dia-d-sim-form")).toBeNull();
    fireEvent.click(screen.getByTestId("value-dia-d-sim-toggle-config"));
    expect(screen.getByTestId("value-dia-d-sim-form")).toBeTruthy();
  });

  it("running sin avance declarado pinta barra indeterminada sin porcentaje inventado", async () => {
    const running = {
      ...completedRun(),
      status: "running",
      result: {},
      progress: {},
    };
    await launchWith(running);

    const card = await screen.findByTestId("value-dia-d-sim-progress-bar");
    expect(card.getAttribute("data-indeterminate")).toBe("true");
    expect(card.textContent).toContain("sin avance declarado");
    const bar = screen.getByRole("progressbar", {
      name: "Progreso de la simulación",
    });
    expect(bar).toHaveAttribute("aria-valuetext", "Sin dato de avance todavía");
    expect(bar).not.toHaveAttribute("aria-valuenow");
    expect(screen.queryByTestId("value-dia-d-sim-elapsed")).toBeNull();
    expect(card.textContent).not.toContain("%");
  });

  it("queued espera con reloj, sin animación de avance ni porcentaje inventado", async () => {
    const queued = {
      ...completedRun(),
      status: "queued",
      result: {},
      progress: {},
      createdAt: new Date(Date.now() - 61_000).toISOString(),
    };
    await launchWith(queued);

    const card = await screen.findByTestId("value-dia-d-sim-progress-bar");
    expect(card.getAttribute("data-status")).toBe("queued");
    expect(card.getAttribute("data-indeterminate")).toBeNull();
    expect(card.textContent).toContain("En cola: esperando turno");
    expect(screen.getByTestId("value-dia-d-sim-elapsed").textContent).toMatch(
      /^En cola · \d{2}:\d{2}$/,
    );
    const bar = screen.getByRole("progressbar", {
      name: "Progreso de la simulación",
    });
    expect(bar).not.toHaveAttribute("aria-valuetext");
    expect(bar).toHaveAttribute("aria-valuenow", "0");
    expect(card.textContent).not.toContain("%");
    expect(screen.getByTestId("value-dia-d-sim-queued-waiting")).toBeTruthy();
    expect(screen.queryByTestId("value-dia-d-sim-worker-off")).toBeNull();
    expect(screen.getByTestId("value-dia-d-sim-cancel")).toBeTruthy();
  });

  it("queued con worker listo espera turno y permite cancelar", async () => {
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

    await screen.findByTestId("value-dia-d-sim-queued-waiting");
    expect(screen.getByTestId("value-dia-d-sim-status").textContent).toContain(
      "En cola",
    );
    expect(
      screen.getByTestId("value-dia-d-sim-queued-waiting").textContent,
    ).toContain("espera turno del motor de simulación");
    expect(
      screen.getByTestId("value-dia-d-sim-queued-waiting").textContent,
    ).not.toContain("DIA_D_SIM_RUN_WORKER_ENABLED=false");

    fireEvent.click(screen.getByTestId("value-dia-d-sim-cancel"));
    await waitFor(() =>
      expect(apiMocks.cancelDiaDSimRun).toHaveBeenCalledWith("run-1"),
    );
  });

  it("queued declara worker apagado cuando el consumidor no puede procesar", async () => {
    const queued = {
      ...completedRun(),
      status: "queued",
      result: {},
      progress: {},
    };
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(queued);
    apiMocks.getDiaDSimRun.mockResolvedValue(queued);
    const { client } = renderSim();
    await clickLaunch();
    await waitFor(() =>
      expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
    );
    await screen.findByTestId("value-dia-d-sim-queued-waiting");

    apiMocks.getDiaDSimWorkerStatus.mockResolvedValue({
      schemaVersion: "dia-d-sim-worker-status-v1",
      workerEnabled: false,
      schedulerAlive: false,
      workerRunning: false,
      canProcess: false,
      reason: "dia_d_worker_disabled",
      message: "El worker de simulacion DIA-D esta apagado.",
      activationAllowed: false,
    });
    await client.invalidateQueries({
      queryKey: ["value-dia-d-worker-status"],
    });

    await screen.findByTestId("value-dia-d-sim-worker-off");
    expect(
      screen.getByTestId("value-dia-d-sim-worker-off").textContent,
    ).toContain("DIA_D_SIM_RUN_WORKER_ENABLED=false");
    expect(screen.queryByTestId("value-dia-d-sim-queued-waiting")).toBeNull();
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

  it("el contrafactual se ofrece etiquetado y no envía labPoolTopK", async () => {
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
      "Contrafactual",
    );
    await clickLaunch();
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

    await clickLaunch();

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

    await clickLaunch();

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

    await clickLaunch();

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

    await clickLaunch();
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
    await waitFor(() => expect(select.value).toBe(STUDY_POLICY_SELECTION));
    await screen.findByRole("option", { name: "Política 2" });

    await clickLaunch();
    await waitFor(() =>
      expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
    );
    expect(apiMocks.createDiaDSimRun.mock.calls[0]?.[0]).toMatchObject({
      savedPolicyId: null,
    });
    expect(apiMocks.createDiaDSimRun.mock.calls[0]?.[0]?.policy).toMatchObject(
      DEFAULT_STUDY_POLICY,
    );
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

    await clickLaunch();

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

    await clickLaunch();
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
    expect(note.textContent).toContain("5 años");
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

  it("una fecha por defecto igual a HOY cae a la fecha de respaldo pasada (no se envía hoy)", () => {
    renderSim({ defaultDiaD: TODAY });
    const note = screen.getByTestId("value-dia-d-sim-default-date-note");
    expect(note.textContent).toContain("5 años");
    const dateInput = screen.getByTestId(
      "value-dia-d-sim-date",
    ) as HTMLInputElement;
    const expected = new Date(`${TODAY}T00:00:00Z`);
    expected.setUTCFullYear(expected.getUTCFullYear() - 5);
    const fallback = expected.toISOString().slice(0, 10);
    expect(dateInput.value).toBe(fallback);
    expect(dateInput.value < TODAY).toBe(true);
    expect(screen.queryByTestId("value-dia-d-sim-dia-d-origin")).toBeNull();
  });

  it("envía valueInstrumentId y el fallback sectorial solo si se marca", async () => {
    const run = runForSymbol("AAA", {
      id: "run-inst",
      created: true,
      payload: { valueInstrumentId: "inst-aaa" },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim({ symbol: "AAA", instrumentId: "inst-aaa" });

    const fallback = screen.getByTestId(
      "value-dia-d-sim-sector-fallback",
    ) as HTMLInputElement;
    expect(fallback.checked).toBe(false);
    fireEvent.click(fallback);
    expect(fallback.checked).toBe(true);

    await clickLaunch();
    await waitFor(() =>
      expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
    );
    const body = apiMocks.createDiaDSimRun.mock.calls[0]?.[0];
    expect(body).toMatchObject({
      valueSymbol: "AAA",
      valueInstrumentId: "inst-aaa",
      allowSectorAsOfFallback: true,
    });
  });

  it("no envía valueInstrumentId ni fallback si no constan o quedan desmarcados", async () => {
    const run = runForSymbol("AAA", { id: "run-plain", created: true });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim({ symbol: "AAA", instrumentId: null });

    const fallback = screen.getByTestId(
      "value-dia-d-sim-sector-fallback",
    ) as HTMLInputElement;
    expect(fallback.checked).toBe(false);

    await clickLaunch();
    await waitFor(() =>
      expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
    );
    const body = apiMocks.createDiaDSimRun.mock.calls[0]?.[0];
    expect(body).not.toHaveProperty("valueInstrumentId");
    expect(body).not.toHaveProperty("allowSectorAsOfFallback");
  });

  it("muestra aviso ámbar del hueco sectorial declarado y la fecha real usada", async () => {
    const run = runForSymbol("AAA", {
      id: "run-fallback-gap",
      created: true,
      payload: { valueInstrumentId: "inst-aaa" },
      result: {
        declaredGaps: ["pit_sector_missing_as_of_fallback"],
        bindingContext: {
          AAA: { sector: "financial services", sectorAsOf: "2026-12-18" },
        },
      },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim({ symbol: "AAA", instrumentId: "inst-aaa" });

    await clickLaunch();
    const warning = await screen.findByTestId(
      "value-dia-d-sim-sector-fallback-warning",
    );
    expect(warning.getAttribute("role")).toBe("note");
    expect(warning.textContent).toContain("Hueco PIT declarado");
    expect(warning.textContent).toContain("2026-12-18");
    expect(warning.textContent).toContain("liquidez");
    expect(warning.textContent).toContain("DÍA-D");
  });

  it("acepta el símbolo canónico del run si valueInstrumentId coincide y avisa del mismatch", async () => {
    const stale = runForSymbol("SAN.PA", {
      id: "run-stale",
      created: true,
      payload: {
        valueSymbol: "SAN",
        valueInstrumentId: "inst-sanofi",
      },
      result: {
        declaredGaps: ["pit_instrument_symbol_mismatch"],
        valueSymbol: "SAN.PA",
      },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(stale);
    apiMocks.getDiaDSimRun.mockResolvedValue(stale);
    renderSim({ symbol: "SAN", instrumentId: "inst-sanofi" });

    await clickLaunch();
    const warning = await screen.findByTestId(
      "value-dia-d-sim-symbol-mismatch-warning",
    );
    expect(warning.textContent).toContain("pit_instrument_symbol_mismatch");
    expect(screen.queryByTestId("value-dia-d-sim-symbol-conflict")).toBeNull();
    expect(screen.getByTestId("value-dia-d-sim-player")).toBeTruthy();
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

    await clickLaunch();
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

  it("los botones de horizonte cambian el DÍA-D a 1 año, 5 años o máximo certificado", async () => {
    renderSim({ defaultDiaD: null });
    const dateInput = screen.getByTestId(
      "value-dia-d-sim-date",
    ) as HTMLInputElement;
    const five = new Date(`${TODAY}T00:00:00Z`);
    five.setUTCFullYear(five.getUTCFullYear() - 5);
    expect(dateInput.value).toBe(five.toISOString().slice(0, 10));

    fireEvent.click(screen.getByTestId("value-dia-d-sim-horizon-1y"));
    const one = new Date(`${TODAY}T00:00:00Z`);
    one.setUTCDate(one.getUTCDate() - 365);
    expect(dateInput.value).toBe(one.toISOString().slice(0, 10));

    fireEvent.click(screen.getByTestId("value-dia-d-sim-horizon-5y"));
    expect(dateInput.value).toBe(five.toISOString().slice(0, 10));

    fireEvent.click(screen.getByTestId("value-dia-d-sim-horizon-max"));
    await waitFor(() =>
      expect(
        screen.getByTestId("value-dia-d-sim-preflight-earliest").textContent,
      ).toContain("2021-11-11"),
    );
    fireEvent.click(screen.getByTestId("value-dia-d-sim-horizon-max"));
    expect(dateInput.value).toBe("2021-11-11");
  });

  it("bloquea el lanzamiento cuando el worker DIA-D no puede procesar", async () => {
    apiMocks.getDiaDSimWorkerStatus.mockResolvedValue({
      schemaVersion: "dia-d-sim-worker-status-v1",
      workerEnabled: false,
      schedulerAlive: false,
      workerRunning: false,
      canProcess: false,
      reason: "dia_d_worker_disabled",
      message: "El worker de simulacion DIA-D esta apagado.",
      activationAllowed: false,
    });
    renderSim({ defaultDiaD: "2024-01-02" });
    const launch = (await screen.findByTestId(
      "value-dia-d-sim-launch",
    )) as HTMLButtonElement;
    await waitFor(() => expect(launch.disabled).toBe(true));
    expect(
      screen.getByTestId("value-dia-d-sim-preflight-blocked").textContent,
    ).toContain("apagado");
    expect(apiMocks.createDiaDSimRun).not.toHaveBeenCalled();
  });

  it("bloquea el lanzamiento cuando el preflight PIT no está listo y explica el motivo", async () => {
    const blocked = readyPreflight({
      ok: false,
      gaps: ["fa_pit_missing"],
      messages: [
        "Sin dato todavía: falta FA PIT v2 con availableAt oficial ≤ DÍA-D.",
      ],
    });
    apiMocks.getDiaDSimPitPreflight.mockResolvedValue(blocked);
    renderSim({ defaultDiaD: "2024-01-02" });

    const panel = await screen.findByTestId("value-dia-d-sim-preflight");
    await waitFor(() => expect(panel.getAttribute("data-ok")).toBe("false"));
    expect(panel.textContent).toContain("Sin dato todavía");
    expect(
      screen.getByTestId("value-dia-d-sim-preflight-messages").textContent,
    ).toContain("falta FA PIT v2");
    const launch = screen.getByTestId(
      "value-dia-d-sim-launch",
    ) as HTMLButtonElement;
    expect(launch.disabled).toBe(true);
    expect(
      screen.getByTestId("value-dia-d-sim-preflight-blocked").textContent,
    ).toContain("Sin dato todavía");
    expect(apiMocks.createDiaDSimRun).not.toHaveBeenCalled();
  });

  it("bloquea el lanzamiento mientras el preflight PIT sigue cargando", async () => {
    let resolvePreflight: (value: unknown) => void = () => {};
    apiMocks.getDiaDSimPitPreflight.mockReturnValue(
      new Promise((resolve) => {
        resolvePreflight = resolve;
      }),
    );
    renderSim({ defaultDiaD: "2024-01-02" });

    const panel = await screen.findByTestId("value-dia-d-sim-preflight");
    expect(panel.getAttribute("data-ready")).toBe("false");
    expect(panel.textContent).toContain("consultando cobertura");
    const launch = screen.getByTestId(
      "value-dia-d-sim-launch",
    ) as HTMLButtonElement;
    expect(launch.disabled).toBe(true);
    expect(
      screen.getByTestId("value-dia-d-sim-preflight-blocked").textContent,
    ).toContain("mientras se consulta el preflight");
    fireEvent.submit(screen.getByTestId("value-dia-d-sim-form"));
    const error = await screen.findByTestId("value-dia-d-sim-error");
    expect(error.textContent).toContain("todavía se está consultando");
    expect(apiMocks.createDiaDSimRun).not.toHaveBeenCalled();
    resolvePreflight(readyPreflight());
    await waitPreflightReady();
  });

  it("bloquea el lanzamiento si el preflight PIT devuelve null", async () => {
    apiMocks.getDiaDSimPitPreflight.mockResolvedValue(null);
    renderSim({ defaultDiaD: "2024-01-02" });

    const panel = await screen.findByTestId("value-dia-d-sim-preflight");
    await waitFor(() => expect(panel.textContent).toContain("no consultado"));
    expect(panel.getAttribute("data-ready")).toBe("false");
    const launch = screen.getByTestId(
      "value-dia-d-sim-launch",
    ) as HTMLButtonElement;
    expect(launch.disabled).toBe(true);
    expect(
      screen.getByTestId("value-dia-d-sim-preflight-blocked").textContent,
    ).toContain("no está consultado");
    fireEvent.submit(screen.getByTestId("value-dia-d-sim-form"));
    const error = await screen.findByTestId("value-dia-d-sim-error");
    expect(error.textContent).toContain("no está consultado");
    expect(apiMocks.createDiaDSimRun).not.toHaveBeenCalled();
  });

  it("bloquea el lanzamiento si falla la consulta del preflight PIT", async () => {
    apiMocks.getDiaDSimPitPreflight.mockRejectedValue(new Error("PIT caído"));
    renderSim({ defaultDiaD: "2024-01-02" });

    const panel = await screen.findByTestId("value-dia-d-sim-preflight");
    const preflightError = await screen.findByTestId(
      "value-dia-d-sim-preflight-error",
    );
    expect(preflightError.textContent).toContain("PIT caído");
    expect(panel.getAttribute("data-ready")).toBe("false");
    expect(panel.textContent).toContain("no se pudo verificar");
    const launch = screen.getByTestId(
      "value-dia-d-sim-launch",
    ) as HTMLButtonElement;
    expect(launch.disabled).toBe(true);
    expect(
      screen.getByTestId("value-dia-d-sim-preflight-blocked").textContent,
    ).toContain("no se pudo verificar");
    fireEvent.submit(screen.getByTestId("value-dia-d-sim-form"));
    const error = await screen.findByTestId("value-dia-d-sim-error");
    expect(error.textContent).toContain(
      "No se pudo verificar el preflight PIT: PIT caído",
    );
    expect(apiMocks.createDiaDSimRun).not.toHaveBeenCalled();
  });

  it("solo permite lanzar con preflight PIT ok=true", async () => {
    const run = runForSymbol("AAA", { id: "run-preflight-ok", created: true });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim({ defaultDiaD: "2024-01-02" });

    await waitPreflightReady();
    const panel = screen.getByTestId("value-dia-d-sim-preflight");
    expect(panel.getAttribute("data-ok")).toBe("true");
    const launch = screen.getByTestId(
      "value-dia-d-sim-launch",
    ) as HTMLButtonElement;
    expect(launch.disabled).toBe(false);
    await clickLaunch();
    await waitFor(() =>
      expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
    );
  });

  it("clampa el DÍA-D editado a la fecha mínima certificable del preflight", async () => {
    apiMocks.getDiaDSimPitPreflight.mockResolvedValue(
      readyPreflight({ earliest: "2021-11-11" }),
    );
    renderSim({ defaultDiaD: "2024-01-02" });
    const earliest = await screen.findByTestId(
      "value-dia-d-sim-preflight-earliest",
    );
    expect(earliest.textContent).toContain("2021-11-11");

    const dateInput = screen.getByTestId(
      "value-dia-d-sim-date",
    ) as HTMLInputElement;
    expect(dateInput.min).toBe("2021-11-11");
    fireEvent.change(dateInput, { target: { value: "2020-01-01" } });
    expect(dateInput.value).toBe("2021-11-11");
  });

  it("muestra los huecos declarados con copy legible en el panel de realimentación", async () => {
    const run = runForSymbol("AAA", {
      id: "run-gaps-copy",
      created: true,
      result: {
        declaredGaps: ["fa_pit_missing", "pit_sector_missing_as_of_fallback"],
        feedbackApplied: false,
        feedbackJournal: [],
        studyExperiment: "walk_forward",
      },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim({ variant: "page", instrumentId: "inst-aaa" });
    await clickLaunch();
    const gaps = await screen.findByTestId("value-dia-d-feedback-gaps");
    expect(gaps.textContent).toContain("falta FA PIT v2");
    expect(gaps.textContent).toContain("Fallback sectorial declarado");
    expect(gaps.textContent).toContain("fa_pit_missing");
  });

  it("sin studyExperiment declara hueco aunque haya honestyLabel o modo A", async () => {
    const run = runForSymbol("AAA", {
      id: "run-sin-exp",
      created: true,
      payload: { mode: "A" },
      result: {
        honestyLabel: "hindsight",
        studyExperiment: null,
        valueSymbol: "AAA",
      },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim();
    fireEvent.click(screen.getByTestId("value-dia-d-sim-mode-a"));
    await clickLaunch();
    await screen.findByTestId("value-dia-d-sim-player");
    fireEvent.change(screen.getByTestId("value-dia-d-sim-slider"), {
      target: { value: "2" },
    });
    await screen.findByTestId("value-dia-d-sim-summary");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-experiment").textContent,
    ).toBe("Sin dato todavía");
    expect(
      screen.getByTestId("value-dia-d-sim-honesty-title").textContent,
    ).toBe("Experimento sin dato declarado");
    expect(
      screen.getByTestId("value-dia-d-sim-study-experiment").textContent,
    ).not.toContain("counterfactual");
  });

  it("el contrafactual etiqueta métricas y no se presenta como walk-forward", async () => {
    const run = runForSymbol("AAA", {
      id: "run-cf",
      created: true,
      payload: { mode: "A" },
      result: {
        honestyLabel: "hindsight",
        studyExperiment: "counterfactual",
      },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim();
    fireEvent.click(screen.getByTestId("value-dia-d-sim-mode-a"));
    await clickLaunch();
    await screen.findByTestId("value-dia-d-sim-player");
    fireEvent.change(screen.getByTestId("value-dia-d-sim-slider"), {
      target: { value: "2" },
    });
    await screen.findByTestId("value-dia-d-sim-summary");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-experiment").textContent,
    ).toContain("Contrafactual");
    expect(
      screen.getByTestId("value-dia-d-sim-summary-experiment").textContent,
    ).not.toContain("Walk-forward");
    expect(
      screen.getByTestId("value-dia-d-sim-study-experiment").textContent,
    ).toContain("counterfactual");
  });

  it("guardar evidencia conserva studyExperiment en modo y métricas", async () => {
    const run = runForSymbol("AAA", {
      id: "run-ev",
      created: true,
      payload: { mode: "A", valueInstrumentId: "inst-aaa" },
      result: {
        honestyLabel: "hindsight",
        studyExperiment: "counterfactual",
      },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim({ variant: "page", instrumentId: "inst-aaa" });
    fireEvent.click(screen.getByTestId("value-dia-d-sim-mode-a"));
    await clickLaunch();
    await screen.findByTestId("value-dia-d-sim-player");
    fireEvent.change(screen.getByTestId("value-dia-d-sim-slider"), {
      target: { value: "2" },
    });
    await screen.findByTestId("value-dia-d-feedback-save-evidence");
    fireEvent.click(screen.getByTestId("value-dia-d-feedback-save-evidence"));
    await waitFor(() =>
      expect(apiMocks.persistDiaDSessionEvidence).toHaveBeenCalledTimes(1),
    );
    const body = apiMocks.persistDiaDSessionEvidence.mock.calls[0]?.[0];
    expect(body?.mode).toBe("auto-sim-walk-A");
    expect(body?.evidence?.studyExperiment).toBe("counterfactual");
    expect(body?.evidence?.metrics?.mode).toBe("auto-sim-walk-A");
    expect(body?.evidence?.metrics?.studyExperiment).toBe("counterfactual");
  });

  it("al completar el run invalida dictamen, TOP, feedback y el resumen DÍA-D", async () => {
    const { client } = renderSim({ variant: "page", instrumentId: "inst-aaa" });
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const run = runForSymbol("AAA", {
      id: "run-invalidate",
      result: {
        feedbackApplied: true,
        feedbackJournal: [{ id: "j", action: "reweight_up" }],
      },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    await clickLaunch();

    await waitFor(() => {
      for (const queryKey of [
        ["instrument-daily-opinions"],
        ["instrument-strategy-top"],
        ["portfolio-auto-feedback"],
        ["portfolio-auto-feedback-state"],
        ["dia-d-value-feedback-latest"],
      ]) {
        expect(invalidateSpy).toHaveBeenCalledWith({ queryKey });
      }
    });
  });

  it("un run parcial declara que no se escribió operativa", async () => {
    const run = runForSymbol("AAA", {
      id: "run-partial",
      created: true,
      result: {
        declaredGaps: ["fa_pit_missing"],
        feedbackApplied: false,
        feedbackJournal: [],
        studyExperiment: "walk_forward",
      },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim({ variant: "page", instrumentId: "inst-aaa" });
    await clickLaunch();
    const empty = await screen.findByTestId(
      "value-dia-d-feedback-journal-empty",
    );
    expect(empty.textContent).toContain("No se escribió operativa");
  });

  it("avisa y bloquea el lanzamiento con política activa deshabilitada; ofrece estudio virtual", async () => {
    apiMocks.getPortfolioAutoPolicy.mockResolvedValue({
      accountId: "acc-1",
      enabled: false,
      isDefault: true,
    });
    const run = runForSymbol("AAA", { id: "run-study", created: true });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim();
    fireEvent.change(screen.getByTestId("value-dia-d-sim-policy"), {
      target: { value: "" },
    });

    const warning = await screen.findByTestId(
      "value-dia-d-sim-policy-disabled-warning",
    );
    expect(warning.getAttribute("role")).toBe("alert");
    expect(warning.textContent).toContain("portfolio_auto_policy_disabled");
    expect(warning.textContent).toContain("0 operaciones");
    await waitPreflightReady();
    const launch = screen.getByTestId(
      "value-dia-d-sim-launch",
    ) as HTMLButtonElement;
    expect(launch.disabled).toBe(true);
    expect(
      screen.getByTestId("value-dia-d-sim-policy-disabled-blocked").textContent,
    ).toContain("Lanzamiento bloqueado");

    // Confirmación explícita desbloquea sin convertir a política inline.
    fireEvent.click(
      screen.getByTestId("value-dia-d-sim-confirm-disabled-policy"),
    );
    expect(launch.disabled).toBe(false);
    fireEvent.click(launch);
    await waitFor(() =>
      expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
    );
    const confirmedBody = apiMocks.createDiaDSimRun.mock.calls[0]?.[0];
    expect(confirmedBody?.savedPolicyId).toBeNull();
    expect(confirmedBody).not.toHaveProperty("policy");

    // Cambiar a estudio virtual elimina el aviso y envía política inline habilitada.
    apiMocks.createDiaDSimRun.mockClear();
    fireEvent.change(screen.getByTestId("value-dia-d-sim-policy"), {
      target: {
        value: "__estudio_virtual__",
      },
    });
    expect(
      screen.queryByTestId("value-dia-d-sim-policy-disabled-warning"),
    ).toBeNull();
    expect(
      screen.getByTestId("value-dia-d-sim-study-policy-panel"),
    ).toBeTruthy();
    expect(
      screen.getByTestId("value-dia-d-sim-study-policy-note").textContent,
    ).toContain("no modifica la política activa");
    await clickLaunch();
    await waitFor(() =>
      expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
    );
    const studyBody = apiMocks.createDiaDSimRun.mock.calls[0]?.[0];
    expect(studyBody?.savedPolicyId).toBeNull();
    expect(studyBody?.policy).toMatchObject({
      enabled: true,
      buyNotionalMax: 100000,
      maxPositionPct: 95,
      maxSingleNamePct: 95,
      riskBudgetPct: 10,
      maxRiskPerTradePct: 10,
      maxOpenPositions: 1,
    });
    expect(studyBody?.policy).not.toHaveProperty("accountId");
    expect(studyBody?.policy).not.toHaveProperty("version");
    expect(studyBody).not.toHaveProperty("maxTradingDays");
  });

  it("envía el perfil concentrado mono-valor con sizing de estudio y enabled=true", async () => {
    apiMocks.getPortfolioAutoPolicy.mockResolvedValue({
      accountId: "acc-1",
      enabled: false,
      isDefault: true,
      buyNotionalMax: 5000,
      maxOpenPositions: 10,
      feedbackMode: "governed",
    });
    const run = runForSymbol("AAA", { id: "run-concentrado", created: true });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(run);
    apiMocks.getDiaDSimRun.mockResolvedValue(run);
    renderSim();
    fireEvent.change(screen.getByTestId("value-dia-d-sim-policy"), {
      target: { value: "" },
    });
    await screen.findByTestId("value-dia-d-sim-policy-disabled-warning");
    fireEvent.change(screen.getByTestId("value-dia-d-sim-policy"), {
      target: { value: "__estudio_virtual__" },
    });
    fireEvent.change(screen.getByTestId("value-dia-d-sim-study-profile"), {
      target: { value: "estudio_concentrado" },
    });
    await clickLaunch();
    await waitFor(() =>
      expect(apiMocks.createDiaDSimRun).toHaveBeenCalledTimes(1),
    );
    const body = apiMocks.createDiaDSimRun.mock.calls[0]?.[0];
    expect(body?.savedPolicyId).toBeNull();
    expect(body?.policy).toMatchObject({
      enabled: true,
      buyNotionalMax: 100000,
      maxPositionPct: 95,
      maxSingleNamePct: 95,
      riskBudgetPct: 10,
      maxRiskPerTradePct: 10,
      maxOpenPositions: 1,
      targetPositions: 1,
      minNamesTarget: 1,
      maxSectorExposurePct: 95,
      maxCorrelationClusterExposurePct: 95,
      cashReserveMin: 0,
      feedbackMode: "governed",
    });
  });

  it("detecta política guardada deshabilitada y también permite cambiar a estudio virtual", async () => {
    apiMocks.listSavedPortfolioAutoPolicies.mockResolvedValue([
      {
        id: "pol-off",
        name: "Política apagada",
        payload: { enabled: false, buyNotionalMax: 5000 },
      },
    ]);
    renderSim();
    await screen.findByRole("option", { name: "Política apagada" });
    fireEvent.change(screen.getByTestId("value-dia-d-sim-policy"), {
      target: { value: "pol-off" },
    });
    const warning = await screen.findByTestId(
      "value-dia-d-sim-policy-disabled-warning",
    );
    expect(warning.textContent).toContain("enabled=false");
    fireEvent.click(
      screen.getByTestId("value-dia-d-sim-use-study-policy-from-warning"),
    );
    expect(
      screen.queryByTestId("value-dia-d-sim-policy-disabled-warning"),
    ).toBeNull();
    expect(
      (screen.getByTestId("value-dia-d-sim-study-profile") as HTMLSelectElement)
        .value,
    ).toBe("estudio_concentrado");
  });

  it("muestra banner de causa cuando el run congeló enabled=false y hubo 0 fills", async () => {
    const zeroFillsRun = runForSymbol("AAA", {
      id: "run-zero-disabled",
      created: true,
      result: {
        policyIdentity: {
          frozen: true,
          source: "policy_frozen_in_run",
          knobs: { enabled: false, buyNotionalMax: 5000 },
        },
        dailyCurve: [
          {
            day: "2024-01-02",
            cash: 10000,
            equity: 10000,
            positions: {},
            marks: {},
            fills: [],
            approvedBuys: [],
            approvedSells: [],
            exitReasonCodes: [],
            queuedFills: [],
            vetoReasonCodes: ["portfolio_auto_policy_disabled"],
            decisions: 1,
            regime: "neutral",
          },
        ],
      },
    });
    apiMocks.createDiaDSimRun.mockResolvedValueOnce(zeroFillsRun);
    apiMocks.getDiaDSimRun.mockResolvedValue(zeroFillsRun);
    renderSim();
    await clickLaunch();

    const banner = await screen.findByTestId(
      "value-dia-d-sim-policy-disabled-zero-fills",
    );
    expect(banner.getAttribute("role")).toBe("note");
    expect(banner.textContent).toContain("0 operaciones");
    expect(banner.textContent).toContain("portfolio_auto_policy_disabled");
    fireEvent.click(
      screen.getByTestId("value-dia-d-sim-use-study-policy-result"),
    );
    expect(
      screen.getByTestId("value-dia-d-sim-study-policy-panel"),
    ).toBeTruthy();
  });
});

/**
 * A-09 — integración real decisión/journal → DTO API → validador TS → paneles.
 *
 * El fixture `tests/fixtures/data-quality/vectors.json` es generado por Python:
 * `journalEntry` (payload durable `auto_entry_decision` con `dataQuality`) →
 * `decisionDto` (DTO real del endpoint del monitor) → contrato validado y
 * pintado en `AutoNoTradePanel` y `DecisionExplainPanel`. Un contrato manipulado
 * (con el mismo DTO pero valor alterado) debe rechazarse en ambos paneles.
 */

import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import type {
  DataQualityContractV1,
  DecisionJournalStudyViewV1,
} from "@bolsa/shared";
import { buildDecisionExplainView } from "@bolsa/shared";

const state = vi.hoisted(() => ({
  monitor: {
    view: null as unknown,
    isLoading: false,
    isError: false,
    readState: "ok",
  },
}));

vi.mock("@/features/accounts/use-active-account", () => ({
  useActiveAccount: () => ({
    effectiveAccountId: "acc-1",
    account: { id: "acc-1" },
    isLoading: false,
  }),
}));

vi.mock("@/features/auto-monitor/use-auto-operational-monitor", () => ({
  useAutoOperationalMonitor: () => state.monitor,
}));

vi.mock("@/features/mesa/use-mesa-entries-blocked", () => ({
  useMesaEntriesBlocked: () => ({
    entriesBlocked: false,
    killOn: false,
    vetoed: 0,
    incidentCount: 0,
    incidentsFailed: false,
    paperDExecuteEnv: false,
  }),
}));

vi.mock("@/lib/api", () => ({
  api: { getPaperDeskDailyReport: vi.fn() },
}));

import { api } from "@/lib/api";
import { AutoNoTradePanel } from "@/features/auto/auto-no-trade-panel";
import { DecisionExplainPanel } from "@/features/trading/decision-explain-panel";
import { loadDataQualityVectors } from "@/test/data-quality-vectors";

type DailyResp = Awaited<ReturnType<typeof api.getPaperDeskDailyReport>>;

function cloneContract(contract: DataQualityContractV1): DataQualityContractV1 {
  return JSON.parse(JSON.stringify(contract)) as DataQualityContractV1;
}

function localToday(): string {
  const date = new Date();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

function monitorWithQuality(dataQuality: unknown) {
  const day = localToday();
  return {
    view: {
      cycles: [
        {
          cycleId: "cyc-pipeline",
          closed: false,
          closedMeasurement: "COMPLETE",
          result: null,
          steps: [
            {
              id: "RISK",
              state: "reached",
              measurement: "COMPLETE",
              note: null,
              at: `${day}T10:00:00Z`,
            },
          ],
          decision: {
            decisionId: "dec-2026-12-16-AAPL",
            approved: false,
            action: "HOLD",
            measurement: "COMPLETE",
            dataQuality,
          },
        },
      ],
      signalHolds: [],
    },
    isLoading: false,
    isError: false,
    readState: "ok",
  };
}

function renderAutoPanel() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <AutoNoTradePanel />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function study(): DecisionJournalStudyViewV1 {
  return {
    instrumentId: "inst-aapl",
    symbol: "AAPL",
    hasOperationalPlan: true,
    tradePlanStatus: "WATCH",
    studiedAt: "2026-12-16T09:00:00.000Z",
    opinion: "neutral",
    strength: 5,
    strengthBand: "neutral",
    decisionSummary: "Esperar confirmación.",
    direction: "long",
    status: "in_progress",
    action: "wait",
    entry: null,
    stop: null,
    target1: null,
    target2: null,
    expectedRR: null,
    riskAmount: null,
    initialRiskR: null,
    positionValue: null,
    quantity: null,
    invalidation: [],
    trends: [],
    consensus: { bullish: 0, bearish: 0, neutral: 0, total: 0 },
    indicators: {},
  } as unknown as DecisionJournalStudyViewV1;
}

beforeEach(() => {
  const vectors = loadDataQualityVectors();
  state.monitor = monitorWithQuality(
    cloneContract(vectors.pipeline.decisionDto.dataQuality),
  );
  vi.mocked(api.getPaperDeskDailyReport).mockResolvedValue({
    data: {
      estudioStatus: "ok",
      estudioCount: 35,
      autoDesk: {
        entry: { status: "executed", proposed: 1, executed: 1, skipped: [] },
        jitDenies: {},
      },
    },
  } as unknown as DailyResp);
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("A-09 · pipeline decisión/journal → DTO API → validador TS → UI", () => {
  it("el contrato real del DTO llega a AutoNoTradePanel con 0, null y Unicode", async () => {
    renderAutoPanel();
    const zero = await screen.findByTestId(
      "auto-no-trade-data-quality-field-marketData",
    );
    expect(zero.dataset.qualityState).toBe("available");
    expect(zero.textContent).toContain("0");
    expect(zero.textContent).not.toContain("Desconocido");

    const absent = screen.getByTestId("auto-no-trade-data-quality-field-quote");
    expect(absent.dataset.qualityState).toBe("null");
    expect(absent.textContent).toContain("Nulo (sin valor)");
    expect(absent.textContent).not.toContain("0");

    const unicode = screen.getByTestId(
      "auto-no-trade-data-quality-field-señal",
    );
    expect(unicode.textContent).toContain("Alcista — €");
  });

  it("un contrato manipulado del DTO se rechaza en AutoNoTradePanel sin mostrar el valor falso", async () => {
    const vectors = loadDataQualityVectors();
    const tampered = cloneContract(vectors.pipeline.decisionDto.dataQuality);
    tampered.fields.marketData.value = 999;
    state.monitor = monitorWithQuality(tampered);

    renderAutoPanel();
    const block = await screen.findByTestId("auto-no-trade-data-quality");
    expect(block.dataset.qualityState).toBe("invalid_contract");
    expect(block.textContent).toContain("Contrato de calidad inválido");
    expect(block.textContent).not.toContain("999");
    const field = screen.getByTestId(
      "auto-no-trade-data-quality-field-marketData",
    );
    expect(field.dataset.qualityState).toBe("invalid_contract");
    expect(field.textContent).not.toContain("999");
    expect(field.textContent).not.toContain("0");
  });

  it("sin contrato en la decisión el panel declara ausencia fail-closed (no «Sin contrato» permanente)", async () => {
    state.monitor = monitorWithQuality(null);
    renderAutoPanel();
    const block = await screen.findByTestId("auto-no-trade-data-quality");
    expect(block.dataset.qualityState).toBe("available");
    expect(block.textContent).toContain("warning");
    expect(block.textContent).toContain("bloquea apertura");
    expect(block.textContent).not.toContain("Sin contrato de calidad");
    const absent = screen.getByTestId(
      "auto-no-trade-data-quality-field-marketData",
    );
    expect(absent.textContent).toContain("Desconocido");
    expect(absent.textContent).not.toContain("0");
  });

  it("el contrato real llega a DecisionExplainPanel a través de buildDecisionExplainView", () => {
    const vectors = loadDataQualityVectors();
    const quality = cloneContract(vectors.pipeline.decisionDto.dataQuality);
    const view = buildDecisionExplainView({
      study: study(),
      dataQuality: quality,
    });
    render(<DecisionExplainPanel view={view} />);
    const panel = screen.getByTestId("decision-explain-section-data-quality");
    expect(
      within(panel).getByTestId("decision-explain-data-quality-marketData")
        .parentElement!.textContent,
    ).toContain("0");
    expect(
      within(panel).getByTestId("decision-explain-data-quality-quote")
        .parentElement!.textContent,
    ).toContain("Nulo (sin valor)");
  });

  it("un contrato manipulado se rechaza en DecisionExplainPanel", () => {
    const vectors = loadDataQualityVectors();
    const tampered = cloneContract(vectors.pipeline.decisionDto.dataQuality);
    tampered.fields.marketData.value = 999;
    const view = buildDecisionExplainView({
      study: study(),
      dataQuality: tampered,
    });
    render(<DecisionExplainPanel view={view} />);
    expect(
      screen.getByTestId("decision-explain-data-quality-status").textContent,
    ).toBe("Contrato de calidad inválido");
    const panel = screen.getByTestId("decision-explain-section-data-quality");
    expect(panel.textContent).not.toContain("999");
    expect(panel.textContent).not.toContain("0");
  });
});

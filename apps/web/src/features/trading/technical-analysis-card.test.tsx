import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { TechnicalAnalysisCard } from "@/features/trading/technical-analysis-card";

const mocks = vi.hoisted(() => ({
  getTechnicalAnalysis: vi.fn(),
  getLearningOverview: vi.fn(),
  listTechnicalAnalysisProfileVersions: vi.fn(),
  ackLearningExperiment: vi.fn(),
  vetoLearningExperiment: vi.fn(),
  rollbackTechnicalAnalysisProfile: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    status: number;
    constructor(message: string, status: number) {
      super(message);
      this.status = status;
    }
  },
  api: {
    getTechnicalAnalysis: mocks.getTechnicalAnalysis,
    ackTechnicalAnalysisImprovement: vi.fn(),
    vetoTechnicalAnalysisImprovement: vi.fn(),
    getLearningOverview: mocks.getLearningOverview,
    listTechnicalAnalysisProfileVersions:
      mocks.listTechnicalAnalysisProfileVersions,
    ackLearningExperiment: mocks.ackLearningExperiment,
    vetoLearningExperiment: mocks.vetoLearningExperiment,
    rollbackTechnicalAnalysisProfile: mocks.rollbackTechnicalAnalysisProfile,
  },
}));

beforeEach(() => {
  mocks.getLearningOverview.mockResolvedValue({
    data: {
      corpusKind: "replay",
      liveSeparate: true,
      corpora: 1,
      hypotheses: 2,
      experiments: 2,
      awaitingAck: 0,
      holdoutAccesses: 0,
      decisions: { CONFIRMADA: 0, REFUTADA: 2, INCONCLUSA: 0 },
      proposals: [],
      recentExperiments: [],
      activationAllowed: false,
    },
  });
  mocks.listTechnicalAnalysisProfileVersions.mockResolvedValue({
    data: { activeVersionId: null, activeVersion: null, n: 0, versions: [] },
  });
  mocks.ackLearningExperiment.mockResolvedValue({
    data: { status: "acknowledged" },
  });
  mocks.vetoLearningExperiment.mockResolvedValue({
    data: { status: "vetoed" },
  });
  mocks.rollbackTechnicalAnalysisProfile.mockResolvedValue({ data: {} });
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function renderCard() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <TechnicalAnalysisCard instrumentId="inst-1" timeframe="1d" />
    </QueryClientProvider>,
  );
}

describe("TechnicalAnalysisCard", () => {
  it("muestra la publicación existente sin confundirla con ausencia", async () => {
    mocks.getTechnicalAnalysis.mockResolvedValue({
      data: {
        id: "ta-1",
        status: "threshold_held",
        publication: {
          measured: true,
          direction: "bullish",
          mediasMovilesPct: 66.7,
          indicadoresTecnicosPct: 60,
          gaps: [],
        },
        news: { gap: "Sin noticias todavía.", items: [] },
      },
    });

    renderCard();

    const card = await screen.findByTestId("technical-analysis-card");
    expect(card.textContent).toContain("Ficha de análisis · UMBRAL CONSERVADO");
    expect(card.textContent).toContain("Alcista");
    expect(card.textContent).toContain("66.7 %");
    expect(
      screen.queryByTestId("technical-analysis-no-publication"),
    ).toBeNull();
    expect(screen.queryByTestId("technical-analysis-empty")).toBeNull();
    expect(screen.queryByTestId("technical-analysis-error")).toBeNull();
  });

  it("declara ausencia de publicación sin presentarla como análisis neutro", async () => {
    mocks.getTechnicalAnalysis.mockResolvedValue({
      data: {
        id: "ta-2",
        status: "unmeasured",
        publication: null,
      },
    });

    renderCard();

    const state = await screen.findByTestId(
      "technical-analysis-no-publication",
    );
    expect(state.textContent).toContain("no tiene publicación técnica todavía");
    expect(state.textContent).not.toContain("Neutro");
    expect(screen.queryByTestId("technical-analysis-card")).toBeNull();
    expect(screen.queryByTestId("technical-analysis-empty")).toBeNull();
    expect(screen.queryByTestId("technical-analysis-error")).toBeNull();
  });

  it("trata una respuesta vacía como estado vacío, no como ficha", async () => {
    mocks.getTechnicalAnalysis.mockResolvedValue({ data: [] });

    renderCard();

    const empty = await screen.findByTestId("technical-analysis-empty");
    expect(empty.textContent).toContain("no contiene una ficha válida");
    expect(screen.queryByTestId("technical-analysis-card")).toBeNull();
    expect(
      screen.queryByTestId("technical-analysis-no-publication"),
    ).toBeNull();
    expect(screen.queryByTestId("technical-analysis-error")).toBeNull();
  });

  it("mantiene el error de API separado de la ausencia de publicación", async () => {
    mocks.getTechnicalAnalysis.mockRejectedValue(
      new ApiError("Instrumento no encontrado", 404),
    );

    renderCard();

    const error = await screen.findByTestId("technical-analysis-error");
    expect(error.textContent).toContain("Instrumento no encontrado");
    expect(screen.queryByTestId("technical-analysis-card")).toBeNull();
    expect(
      screen.queryByTestId("technical-analysis-no-publication"),
    ).toBeNull();
    expect(screen.queryByTestId("technical-analysis-empty")).toBeNull();
  });

  it("muestra horizonte de 20 velas, panel de aprendizaje y ACK solo para experimento validado", async () => {
    mocks.getTechnicalAnalysis.mockResolvedValue({
      data: {
        id: "ta-3",
        status: "threshold_held",
        publication: {
          measured: true,
          direction: "bullish",
          mediasMovilesPct: 66.7,
          indicadoresTecnicosPct: 60,
          profileVersion: 3,
          gaps: [],
        },
      },
    });
    mocks.getLearningOverview.mockResolvedValue({
      data: {
        corpusKind: "replay",
        liveSeparate: true,
        corpora: 1,
        hypotheses: 2,
        experiments: 2,
        awaitingAck: 1,
        holdoutAccesses: 1,
        decisions: { CONFIRMADA: 1, REFUTADA: 1, INCONCLUSA: 0 },
        proposals: [
          {
            hypothesisId: "hyp-1",
            family: "thresholds",
            status: "preregistered",
            preregistrationHash: "abcdef1234567890",
            observedPattern: "baja veracidad",
            proposedChange: { bullishMinPct: 62, bearishMaxPct: 38 },
          },
        ],
        recentExperiments: [
          {
            experimentId: "exp-ok",
            hypothesisId: "hyp-1",
            hypothesisFamily: "thresholds",
            status: "validated_awaiting_ack",
            decision: "CONFIRMADA",
            gates: { development: true, holdout: true },
            reasons: [],
            ackEligible: true,
            requiresHumanAck: true,
            artifactHash: "1111aaaa2222bbbb",
            activationAllowed: false,
          },
          {
            experimentId: "exp-rejected",
            hypothesisId: "hyp-0",
            hypothesisFamily: "thresholds",
            status: "rejected_by_development_gate",
            decision: "REFUTADA",
            reasons: ["La cobertura empeora materialmente."],
            ackEligible: false,
            requiresHumanAck: false,
            artifactHash: "3333cccc4444dddd",
            activationAllowed: false,
          },
        ],
        activationAllowed: false,
      },
    });
    mocks.listTechnicalAnalysisProfileVersions.mockResolvedValue({
      data: {
        activeVersionId: "ver-3",
        activeVersion: {
          id: "ver-3",
          version: 3,
          engineVersion: "analysis_engine_experimental_v1",
          indicatorPack: "analysis_pack_v3",
          parentVersionId: "ver-2",
        },
        n: 3,
        versions: [],
      },
    });

    renderCard();

    const horizon = await screen.findByTestId("technical-analysis-horizon");
    expect(horizon.textContent).toContain("Horizonte de medición: 20 velas");
    expect(horizon.textContent).toContain("v3");
    const panel = await screen.findByTestId("technical-analysis-learning");
    expect(panel.textContent).toContain("corpus replay separado");
    expect(panel.textContent).toContain("CONFIRMADA 1");
    expect(panel.textContent).toContain("REFUTADA 1");
    expect(panel.textContent).toContain("baja veracidad");
    expect(panel.textContent).toContain("La cobertura empeora materialmente.");
    const ackButtons = await screen.findAllByTestId(
      "technical-analysis-learning-ack",
    );
    expect(ackButtons).toHaveLength(1);
    expect(screen.getByTestId("technical-analysis-learning-veto")).toBeTruthy();
    expect(screen.queryByText(/exp-rejected.*ACK/i)).toBeNull();
    fireEvent.click(ackButtons[0]);
    await waitFor(() =>
      expect(mocks.ackLearningExperiment).toHaveBeenCalledWith("exp-ok"),
    );
    const rollback = await screen.findByTestId(
      "technical-analysis-learning-rollback",
    );
    fireEvent.click(rollback);
    await waitFor(() =>
      expect(mocks.rollbackTechnicalAnalysisProfile).toHaveBeenCalledWith(
        "ver-3",
        "ver-2",
        "ui_governed_rollback",
      ),
    );
  });

  it("no ofrece ACK ni rollback cuando no hay experimento validado ni versión anterior", async () => {
    mocks.getTechnicalAnalysis.mockResolvedValue({
      data: {
        id: "ta-4",
        status: "threshold_held",
        publication: {
          measured: true,
          direction: "bullish",
          mediasMovilesPct: 66.7,
          indicadoresTecnicosPct: 60,
          profileVersion: 1,
          gaps: [],
        },
      },
    });

    renderCard();

    const panel = await screen.findByTestId("technical-analysis-learning");
    expect(panel.textContent).toContain("Dictamen: CONFIRMADA 0");
    expect(screen.queryByTestId("technical-analysis-learning-ack")).toBeNull();
    expect(
      screen.queryByTestId("technical-analysis-learning-rollback"),
    ).toBeNull();
  });

  it("muestra fundamental_pit_v1 separado con guard, procedencia y huecos sin tocar la ficha técnica", async () => {
    mocks.getTechnicalAnalysis.mockResolvedValue({
      data: {
        id: "ta-5",
        status: "threshold_held",
        publication: {
          measured: true,
          direction: "bullish",
          mediasMovilesPct: 66.7,
          indicadoresTecnicosPct: 60,
          profileVersion: 1,
          gaps: [],
        },
        fundamentalPit: {
          contract: "fundamental_pit_v1",
          schemaVersion: "fundamental_pit_v1",
          asOf: "2026-12-24",
          status: "gap",
          usableForScoring: false,
          consumable: false,
          contractHashValid: true,
          requestedMode: "complete",
          guard: {
            guard: "fundamental_pit_consumption_guard_v1",
            mode: "complete",
            consumable: false,
            blockingReasons: ["status: gap"],
          },
          completeness: {
            level: "gap",
            complete: false,
            missingEssentialFields: ["income.revenue"],
            coverage: null,
            confidence: null,
          },
          provenance: {
            statementPackSchema: null,
            statementAvailableAt: null,
            pointInTime: "blocked",
          },
          gaps: ["fa_pit_missing"],
          separateFromTechnicalEngine: true,
          independentOfNewsChannel: true,
        },
      },
    });

    renderCard();

    const fundamental = await screen.findByTestId(
      "technical-analysis-fundamental-pit",
    );
    expect(fundamental.textContent).toContain(
      "Análisis fundamental PIT (separado)",
    );
    expect(fundamental.textContent).toContain("gap");
    expect(fundamental.textContent).toContain("consumible=false");
    expect(fundamental.textContent).toContain("fa_pit_missing");
    expect(fundamental.textContent).toContain(
      "Un hueco no se rellena ni vota.",
    );
    expect(fundamental.textContent).toContain("status: gap");
    const card = await screen.findByTestId("technical-analysis-card");
    expect(card.textContent).toContain("Ficha de análisis · UMBRAL CONSERVADO");
    expect(card.textContent).toContain("66.7 %");
  });
});

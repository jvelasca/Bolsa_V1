import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { TechnicalAnalysisCard } from "@/features/trading/technical-analysis-card";

const mocks = vi.hoisted(() => ({
  getTechnicalAnalysis: vi.fn(),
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
  },
}));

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
});

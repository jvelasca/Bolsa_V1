/**
 * Panel de valores — error real con detalle vs. estado vacío.
 *
 * Un fallo al cargar la lista debe mostrarse como error (`role="alert"`) con el
 * detalle del backend, sin confundirse con el estado vacío de Estudio.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {},
  api: {
    getLists: vi.fn(),
    getPortfolio: vi.fn(),
    getListQuotes: vi.fn(),
    getInstruments: vi.fn(),
    searchInstruments: vi.fn(),
  },
}));

vi.mock("@/features/trading/lists-tab/list-search-box", () => ({
  ListSearchBox: () => <div data-testid="list-search-box-stub" />,
}));

vi.mock("@/features/trading/lists-tab/list-carousel", () => ({
  ListCarousel: () => <div data-testid="list-carousel-stub" />,
}));

vi.mock("@/features/trading/lists-tab/list-column-layout-context", () => ({
  ListColumnLayoutProvider: ({ children }: { children: React.ReactNode }) => (
    <>{children}</>
  ),
  useListColumnLayoutContext: () => ({}),
}));

vi.mock(
  "@/features/trading/lists-tab/list-recommendation-scores-context",
  () => ({
    ListRecommendationScoresProvider: ({
      children,
    }: {
      children: React.ReactNode;
    }) => <>{children}</>,
    useListRecommendationScoresMap: () => new Map(),
  }),
);

vi.mock("@/features/trading/lists-tab/list-operativa-phase-context", () => ({
  ListOperativaPhaseProvider: ({ children }: { children: React.ReactNode }) => (
    <>{children}</>
  ),
}));

vi.mock("@/features/trading/use-pending-orders", () => ({
  usePendingOrders: () => ({ pendingOrders: [] }),
}));

vi.mock("@/features/trading/estudio-supervision-panel", () => ({
  EstudioListSupervisionBanner: () => <div data-testid="estudio-banner-stub" />,
}));

import { ListValuesPanel } from "@/features/trading/lists-tab/list-values-panel";
import { api } from "@/lib/api";

beforeEach(() => {
  vi.mocked(api.getInstruments).mockResolvedValue({ data: [] } as never);
  vi.mocked(api.searchInstruments).mockResolvedValue({
    catalog: [],
    external: [],
  } as never);
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function makeList(id: string, name: string, source: string) {
  return {
    id,
    name,
    source,
    itemCount: 0,
    updatedAt: "2026-12-17T18:00:00Z",
    kind: null,
    universeCode: null,
    lastSyncedAt: null,
  };
}

function renderPanel() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/trading"]}>
        <ListValuesPanel />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("ListValuesPanel — error vs estado vacío", () => {
  it("muestra error con detalle del backend cuando falla la carga de la lista", async () => {
    vi.mocked(api.getLists).mockResolvedValue({
      data: [makeList("ibex35", "IBEX 35", "catalog")],
    } as never);
    vi.mocked(api.getPortfolio).mockResolvedValue({
      data: { positions: [] },
    } as never);
    vi.mocked(api.getListQuotes).mockRejectedValue(
      new Error("Calendario A-07 no disponible"),
    );

    renderPanel();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Error al cargar lista");
    expect(alert.textContent).toContain("Calendario A-07 no disponible");
  });

  it("muestra el estado vacío de Estudio cuando la consulta responde vacía", async () => {
    vi.mocked(api.getLists).mockResolvedValue({
      data: [makeList("estudio", "Estudio", "custom")],
    } as never);
    vi.mocked(api.getPortfolio).mockResolvedValue({
      data: { positions: [] },
    } as never);
    vi.mocked(api.getListQuotes).mockResolvedValue({ data: [] } as never);

    renderPanel();

    expect(
      await screen.findByText(/Selecciona valores en Visualizados/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("no muestra el estado vacío de Estudio junto al error", async () => {
    vi.mocked(api.getLists).mockResolvedValue({
      data: [makeList("estudio", "Estudio", "custom")],
    } as never);
    vi.mocked(api.getPortfolio).mockResolvedValue({
      data: { positions: [] },
    } as never);
    vi.mocked(api.getListQuotes).mockRejectedValue(
      new Error("Calendario A-07 no disponible"),
    );

    renderPanel();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Error al cargar lista");
    expect(screen.queryByText(/Selecciona valores en Visualizados/)).toBeNull();
  });
});

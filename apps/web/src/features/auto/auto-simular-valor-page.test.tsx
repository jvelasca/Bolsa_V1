/**
 * AUTO · SIMULAR VALOR — picker de valores: error de carga vs estado vacío real.
 *
 * El picker combina Cartera y Estudio. Un fallo de consulta debe mostrarse como
 * error explícito (no como «no hay valores») y nombrar la fuente que falló.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

vi.mock("@/lib/api", () => ({
  api: {
    getPortfolio: vi.fn(),
    getListQuotes: vi.fn(),
    searchInstruments: vi.fn(),
    getTransactions: vi.fn(),
  },
}));

vi.mock("@/features/auto-sim-walk/value-dia-d-banner", () => ({
  ValueDiaDBanner: () => <div data-testid="value-dia-d-banner-stub" />,
}));

vi.mock("@/features/auto-sim-walk/value-dia-d-simulator", () => ({
  ValueDiaDSimulator: () => <div data-testid="value-dia-d-simulator-stub" />,
}));

import { AutoSimularValorPage } from "@/features/auto/auto-simular-valor-page";
import { api } from "@/lib/api";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/auto/simular-valor"]}>
        <AutoSimularValorPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("AutoSimularValorPage — picker de valores", () => {
  it("muestra error explícito cuando falla Cartera y nombra la fuente", async () => {
    vi.mocked(api.getPortfolio).mockRejectedValue(new Error("500"));
    vi.mocked(api.getListQuotes).mockResolvedValue({ data: [] } as never);

    renderPage();

    const alert = await screen.findByTestId("simular-valor-picker-error");
    expect(alert.getAttribute("role")).toBe("alert");
    expect(alert.textContent).toContain("Cartera");
    expect(alert.textContent).not.toContain("Estudio.");
    expect(
      screen.queryByText(/No hay valores en Cartera ni en Estudio/),
    ).toBeNull();
  });

  it("nombra Cartera y Estudio cuando fallan ambas consultas", async () => {
    vi.mocked(api.getPortfolio).mockRejectedValue(new Error("500"));
    vi.mocked(api.getListQuotes).mockRejectedValue(new Error("500"));

    renderPage();

    const alert = await screen.findByTestId("simular-valor-picker-error");
    expect(alert.textContent).toContain("Cartera ni Estudio");
  });

  it("muestra estado vacío real (sin alerta) cuando ambas consultas responden vacías", async () => {
    vi.mocked(api.getPortfolio).mockResolvedValue({
      data: { positions: [] },
    } as never);
    vi.mocked(api.getListQuotes).mockResolvedValue({ data: [] } as never);

    renderPage();

    expect(
      await screen.findByText(
        "No hay valores en Cartera ni en Estudio. Escribe un símbolo.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByTestId("simular-valor-picker-error")).toBeNull();
  });
});

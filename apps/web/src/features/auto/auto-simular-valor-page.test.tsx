/**
 * AUTO · SIMULAR VALOR — picker de valores: error de carga vs estado vacío real.
 *
 * El picker combina Cartera y Estudio. Un fallo de consulta debe mostrarse como
 * error explícito (no como «no hay valores») y nombrar la fuente que falló.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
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

const simulatorProps = vi.hoisted(() => ({
  current: null as Record<string, unknown> | null,
}));

vi.mock("@/features/auto-sim-walk/value-dia-d-simulator", () => ({
  ValueDiaDSimulator: (props: Record<string, unknown>) => {
    simulatorProps.current = props;
    return (
      <div
        data-testid="value-dia-d-simulator-stub"
        data-instrument-id={String(props.instrumentId ?? "")}
      />
    );
  },
}));

import { AutoSimularValorPage } from "@/features/auto/auto-simular-valor-page";
import { api } from "@/lib/api";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function renderPage(initialEntry = "/auto/simular-valor") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialEntry]}>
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

  it("propaga el instrumentId de la URL al simulador DÍA-D por valor", async () => {
    vi.mocked(api.getPortfolio).mockResolvedValue({
      data: { positions: [] },
    } as never);
    vi.mocked(api.getListQuotes).mockResolvedValue({ data: [] } as never);
    simulatorProps.current = null;

    renderPage(
      "/auto/simular-valor?symbol=SAN&instrumentId=cmvqgdwcp0000xn4gvuf7pqvl&diaD=2026-11-18",
    );

    const stub = await screen.findByTestId("value-dia-d-simulator-stub");
    expect(stub.getAttribute("data-instrument-id")).toBe(
      "cmvqgdwcp0000xn4gvuf7pqvl",
    );
    expect(simulatorProps.current).toMatchObject({
      symbol: "SAN",
      instrumentId: "cmvqgdwcp0000xn4gvuf7pqvl",
      defaultDiaD: "2026-11-18",
    });
  });

  it("propaga el origen mercado desde el enlace del gráfico de Mercado", async () => {
    vi.mocked(api.getPortfolio).mockResolvedValue({
      data: { positions: [] },
    } as never);
    vi.mocked(api.getListQuotes).mockResolvedValue({ data: [] } as never);
    simulatorProps.current = null;

    renderPage(
      "/auto/simular-valor?symbol=SAN&instrumentId=ins-san&from=mercado",
    );

    await screen.findByTestId("value-dia-d-simulator-stub");
    expect(simulatorProps.current).toMatchObject({
      symbol: "SAN",
      instrumentId: "ins-san",
      origin: "mercado",
    });
    expect(
      screen.getByTestId("simular-valor-active-value").textContent,
    ).toContain("desde Mercado");
  });

  it("usa listbox y buscador en lugar del muro de chips", async () => {
    vi.mocked(api.getPortfolio).mockResolvedValue({
      data: {
        positions: [
          {
            symbol: "SAN",
            instrumentId: "san-id",
            name: "Banco Santander",
          },
        ],
      },
    } as never);
    vi.mocked(api.getListQuotes).mockResolvedValue({
      data: [
        { id: "acs-id", symbol: "ACS", name: "ACS Actividades" },
        { id: "itx-id", symbol: "ITX", name: "Inditex" },
      ],
    } as never);

    renderPage();

    expect(await screen.findByTestId("simular-valor-listbox")).toBeTruthy();
    expect(screen.getByTestId("simular-valor-search")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^ACS/ })).toBeNull();
    expect(
      await screen.findByRole("option", { name: /SAN · Banco Santander/ }),
    ).toBeTruthy();
    expect(
      screen.getByRole("option", { name: /ACS · ACS Actividades/ }),
    ).toBeTruthy();

    fireEvent.change(screen.getByTestId("simular-valor-search"), {
      target: { value: "ACS" },
    });
    expect(
      screen.getByRole("option", { name: /ACS · ACS Actividades/ }),
    ).toBeTruthy();
    expect(screen.queryByRole("option", { name: /ITX/ })).toBeNull();
    expect(screen.queryByRole("option", { name: /SAN/ })).toBeNull();

    fireEvent.change(screen.getByTestId("simular-valor-listbox"), {
      target: { value: "ACS" },
    });
    expect(
      await screen.findByTestId("value-dia-d-simulator-stub"),
    ).toBeTruthy();
    expect(screen.getByText(/Valor en estudio: ACS/)).toBeTruthy();
    expect(simulatorProps.current).toMatchObject({
      symbol: "ACS",
      instrumentId: "acs-id",
    });
    // Con símbolo activo el picker se pliega en una fila compacta.
    expect(screen.queryByTestId("simular-valor-picker")).toBeNull();
    expect(screen.getByTestId("simular-valor-active-value")).toBeTruthy();
    fireEvent.click(screen.getByTestId("simular-valor-change"));
    expect(screen.getByTestId("simular-valor-picker")).toBeTruthy();
    fireEvent.click(screen.getByTestId("simular-valor-picker-close"));
    expect(screen.queryByTestId("simular-valor-picker")).toBeNull();
  });

  it("permite un símbolo manual fuera de Cartera y Estudio", async () => {
    vi.mocked(api.getPortfolio).mockResolvedValue({
      data: { positions: [] },
    } as never);
    vi.mocked(api.getListQuotes).mockResolvedValue({ data: [] } as never);
    vi.mocked(api.searchInstruments).mockResolvedValue({
      catalog: [{ id: "ibe-id", symbol: "IBE" }],
    } as never);

    renderPage();
    await screen.findByText(
      "No hay valores en Cartera ni en Estudio. Escribe un símbolo.",
    );
    fireEvent.change(screen.getByTestId("simular-valor-symbol-input"), {
      target: { value: "ibe" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Usar símbolo" }));
    expect(
      await screen.findByTestId("value-dia-d-simulator-stub"),
    ).toBeTruthy();
    expect(simulatorProps.current).toMatchObject({ symbol: "IBE" });
  });
});

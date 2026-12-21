/**
 * AUTO · SIMULAR VALOR — picker de valores: error de carga vs estado vacío real.
 *
 * El picker combina Cartera y Estudio. Un fallo de consulta debe mostrarse como
 * error explícito (no como «no hay valores») y nombrar la fuente que falló.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, useLocation } from "react-router-dom";

vi.mock("@/lib/api", () => ({
  api: {
    getPortfolio: vi.fn(),
    getListQuotes: vi.fn(),
    searchInstruments: vi.fn(),
    getTransactions: vi.fn(),
    getDiaDSimPitPreflight: vi.fn(),
  },
}));

const bannerProps = vi.hoisted(() => ({
  current: null as Record<string, unknown> | null,
}));

vi.mock("@/features/auto-sim-walk/value-dia-d-banner", () => ({
  ValueDiaDBanner: (props: Record<string, unknown>) => {
    bannerProps.current = props;
    return (
      <div data-testid="value-dia-d-banner-stub">
        <button
          type="button"
          data-testid="value-dia-d-banner-exit-stub"
          onClick={props.onExit as (() => void) | undefined}
        >
          {String(props.exitLabel ?? "Volver a hoy")}
        </button>
      </div>
    );
  },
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
  vi.mocked(api.getDiaDSimPitPreflight).mockReset();
});

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location-probe">{location.pathname}</div>;
}

function renderPage(initialEntry = "/auto/simular-valor") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const view = render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <AutoSimularValorPage />
        <LocationProbe />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { ...view, client };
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

  it("desde Mercado vuelve a /trading con etiqueta Volver a DECISIÓN e invalida cachés", async () => {
    vi.mocked(api.getPortfolio).mockResolvedValue({
      data: { positions: [] },
    } as never);
    vi.mocked(api.getListQuotes).mockResolvedValue({ data: [] } as never);
    bannerProps.current = null;

    const { client } = renderPage(
      "/auto/simular-valor?symbol=SAN&instrumentId=ins-san&from=mercado",
    );
    await screen.findByTestId("value-dia-d-simulator-stub");
    expect(bannerProps.current?.exitLabel).toBe("Volver a DECISIÓN");
    expect(screen.getByTestId("value-dia-d-banner-exit-stub").textContent).toBe(
      "Volver a DECISIÓN",
    );

    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    fireEvent.click(screen.getByTestId("value-dia-d-banner-exit-stub"));

    expect(await screen.findByTestId("location-probe")).toHaveTextContent(
      "/trading",
    );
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

  it("marca cada opción de Estudio como lista o «Sin dato todavía» según el preflight", async () => {
    vi.mocked(api.getPortfolio).mockResolvedValue({
      data: { positions: [] },
    } as never);
    vi.mocked(api.getListQuotes).mockResolvedValue({
      data: [
        { id: "acs-id", symbol: "ACS", name: "ACS Actividades" },
        { id: "itx-id", symbol: "ITX", name: "Inditex" },
      ],
    } as never);
    vi.mocked(api.getDiaDSimPitPreflight).mockResolvedValue({
      schemaVersion: "dia-d-sim-pit-preflight-v1",
      ok: false,
      t0: "2026-12-21",
      gaps: [],
      blockingGaps: [],
      warnings: [],
      gapMessages: [],
      summary: { total: 2, ready: 1, blocked: 1 },
      universeMode: "estudio",
      universeSource: "lista:estudio",
      instruments: [
        {
          key: "ACS",
          instrumentId: "acs-id",
          symbol: "ACS",
          exchange: "BME",
          currency: "EUR",
          sector: "industrials",
          sectorAsOf: "2021-11-11",
          faPitStatus: "ok",
          faPitReady: true,
          faFirstAvailableAt: "2021-04-05",
          earliestCertifiableDate: "2021-11-11",
          barsAvailable: 120,
          validSessions: 120,
          liquidityNotional: 1_000_000,
          gaps: [],
          blockingGaps: [],
          warnings: [],
          messages: [],
        },
        {
          key: "ITX",
          instrumentId: "itx-id",
          symbol: "ITX",
          exchange: "XETRA",
          currency: "EUR",
          sector: null,
          sectorAsOf: null,
          faPitStatus: "missing",
          faPitReady: false,
          earliestCertifiableDate: null,
          barsAvailable: 120,
          validSessions: 120,
          liquidityNotional: 1_000_000,
          gaps: ["sector_missing", "fa_pit_missing"],
          blockingGaps: ["sector_missing", "fa_pit_missing"],
          warnings: [],
          messages: [
            "Sin dato todavía: falta observación sectorial PIT con fecha ≤ DÍA-D.",
          ],
        },
      ],
    } as never);

    renderPage();

    const acs = await screen.findByTestId("simular-valor-option-ACS");
    await waitFor(() => expect(acs.textContent).toContain("Listo PIT"));
    expect(acs.getAttribute("data-pit-status")).toBe("ready");
    expect(acs.textContent).toContain("desde 2021-11-11");
    const itx = screen.getByTestId("simular-valor-option-ITX");
    expect(itx.textContent).toContain("Sin dato todavía");
    expect(itx.getAttribute("data-pit-status")).toBe("blocked");
    expect(
      screen.getByTestId("simular-valor-estudio-preflight-summary").textContent,
    ).toContain("1/2 listos");
    expect(
      screen.getByTestId("simular-valor-estudio-preflight-summary").textContent,
    ).toContain("1 con «Sin dato todavía»");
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

import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import { ChartDiaDLink } from "@/features/charts/chart-dia-d-link";

afterEach(cleanup);

describe("ChartDiaDLink", () => {
  it("enlaza al viaje DÍA-D del valor activo con origen mercado", () => {
    render(
      <MemoryRouter>
        <ChartDiaDLink symbol=" san " instrumentId="ins-san" />
      </MemoryRouter>,
    );

    const link = screen.getByTestId("chart-dia-d-link");
    expect(link.tagName).toBe("A");
    expect(link.textContent).toContain("DÍA-D");
    expect(link.getAttribute("aria-label")).toBe(
      "Abrir viaje en el tiempo DÍA-D de SAN (dinero virtual)",
    );
    expect(link.getAttribute("title")).toBe(
      "Abrir viaje en el tiempo DÍA-D de SAN (dinero virtual)",
    );
    const href = link.getAttribute("href") ?? "";
    expect(href.startsWith("/auto/simular-valor?")).toBe(true);
    const params = new URLSearchParams(href.split("?")[1]);
    expect(params.get("symbol")).toBe("SAN");
    expect(params.get("instrumentId")).toBe("ins-san");
    expect(params.get("from")).toBe("mercado");
  });

  it("omite instrumentId si no se conoce y no pinta nada sin símbolo", () => {
    const { rerender } = render(
      <MemoryRouter>
        <ChartDiaDLink symbol="AAPL" />
      </MemoryRouter>,
    );
    const params = new URLSearchParams(
      (screen.getByTestId("chart-dia-d-link").getAttribute("href") ?? "").split(
        "?",
      )[1],
    );
    expect(params.get("instrumentId")).toBeNull();
    expect(params.get("from")).toBe("mercado");

    rerender(
      <MemoryRouter>
        <ChartDiaDLink symbol="   " />
      </MemoryRouter>,
    );
    expect(screen.queryByTestId("chart-dia-d-link")).toBeNull();
  });
});

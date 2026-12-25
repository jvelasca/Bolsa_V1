import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ListSyncStatusCell } from "@/features/trading/lists-tab/list-sync-status-cell";

afterEach(cleanup);

function makeItem(freshnessStatus: "current" | "unknown") {
  return {
    id: "inst-1",
    symbol: "SAN",
    yahooSymbol: "SAN.MC",
    name: "Banco Santander",
    exchange: "BME",
    country: "ES",
    currency: "EUR",
    sector: null,
    isin: null,
    isActive: true,
    meta: {
      barCount: 10,
      lastSync: {
        status: "success",
        syncedAt: "2026-12-17T18:00:00Z",
        error: null,
      },
      lastClose: 5,
      changePct: 1,
      lastBarDate: "2026-12-17",
      freshnessStatus,
      expectedLastBarDate: freshnessStatus === "unknown" ? null : "2026-12-17",
    },
  } as Parameters<typeof ListSyncStatusCell>[0]["item"];
}

describe("ListSyncStatusCell", () => {
  it("muestra frescura no determinada sin icono de error cuando falta calendario", () => {
    render(<ListSyncStatusCell item={makeItem("unknown")} />);

    const icon = screen.getByLabelText("Frescura no determinada");
    expect(icon).toBeInTheDocument();
    expect(screen.queryByLabelText("Error de sincronización")).toBeNull();
    const wrapper = icon.closest("span[title]");
    expect(wrapper?.getAttribute("title")).toContain(
      "sin calendario de mercado",
    );
  });

  it("mantiene el check para datos al día", () => {
    render(<ListSyncStatusCell item={makeItem("current")} />);
    expect(screen.getByLabelText("Datos al día")).toBeInTheDocument();
  });
});

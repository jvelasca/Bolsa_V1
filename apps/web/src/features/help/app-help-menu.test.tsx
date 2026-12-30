/**
 * Tests — menú de Ayuda: abre el diálogo y permite recorrer las 17 secciones.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";
import { AppHelpMenu } from "@/features/help/app-help-menu";
import { HELP_SECTIONS } from "@/features/help/help-registry";

afterEach(() => cleanup());

function renderMenu() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <AppHelpMenu />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("AppHelpMenu", () => {
  it("opens all 17 registry sections from the menu", () => {
    renderMenu();

    for (const section of HELP_SECTIONS) {
      fireEvent.click(screen.getByRole("button", { name: "Ayuda" }));
      const item = screen.getByRole("menuitem", { name: section.label });
      fireEvent.click(item);
      expect(
        screen.getByRole("dialog", { name: section.label }),
      ).toBeInTheDocument();
      // Cerrar el diálogo antes de abrir la siguiente sección (hay dos botones
      // «Cerrar»: fondo y X del encabezado).
      const closeButtons = screen.getAllByRole("button", { name: "Cerrar" });
      fireEvent.click(closeButtons[closeButtons.length - 1]);
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    }
  });
});

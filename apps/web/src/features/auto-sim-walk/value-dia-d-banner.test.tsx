import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ValueDiaDBanner } from "@/features/auto-sim-walk/value-dia-d-banner";
import { useValueDiaDSessionStore } from "@/stores/value-dia-d-session-store";

afterEach(() => {
  cleanup();
  useValueDiaDSessionStore.getState().close();
});

describe("ValueDiaDBanner", () => {
  it("no pinta nada sin sesión abierta", () => {
    const { container } = render(<ValueDiaDBanner />);
    expect(container).toBeEmptyDOMElement();
  });

  it("muestra fecha simulada frente a hoy real y el contador de días", () => {
    useValueDiaDSessionStore.getState().open({
      symbol: "AAPL",
      diaD: "2024-01-02",
      today: "2024-03-01",
      mode: "B",
      policyLabel: "política activa",
      phase: "completed",
      runId: "run-1",
    });
    useValueDiaDSessionStore.getState().update({
      cursorDay: "2024-01-15",
      cursorIndex: 9,
      totalDays: 40,
    });

    render(<ValueDiaDBanner />);

    expect(screen.getByTestId("value-dia-d-banner")).toHaveAttribute(
      "data-simulated-day",
      "2024-01-15",
    );
    expect(screen.getByTestId("value-dia-d-banner-simulated").textContent).toBe(
      "15/01/2024",
    );
    expect(screen.getByTestId("value-dia-d-banner-today").textContent).toBe(
      "01/03/2024",
    );
    expect(
      screen.getByTestId("value-dia-d-banner-day-counter").textContent,
    ).toBe("día 10/40");
    expect(screen.getByTestId("value-dia-d-banner-progress")).toHaveAttribute(
      "aria-valuenow",
      "25",
    );
    expect(
      screen.getByTestId("value-dia-d-banner-progress"),
    ).not.toHaveAttribute("data-indeterminate");
    expect(
      screen.getByTestId("value-dia-d-banner-phase").querySelector("svg"),
    ).toBeNull();
  });

  it("running sin cursor usa reloj y barra indeterminada sin porcentaje falso", () => {
    useValueDiaDSessionStore.getState().open({
      symbol: "AAPL",
      diaD: "2024-01-02",
      today: "2024-03-01",
      mode: "B",
      policyLabel: "política activa",
      phase: "running",
      runId: "run-1",
    });

    render(<ValueDiaDBanner />);

    const banner = screen.getByTestId("value-dia-d-banner");
    expect(banner.getAttribute("aria-busy")).toBe("true");
    const phase = screen.getByTestId("value-dia-d-banner-phase");
    expect(phase.textContent).toContain("Simulando día a día");
    expect(phase.querySelector("svg")).not.toBeNull();
    const bar = screen.getByTestId("value-dia-d-banner-progress");
    expect(bar.getAttribute("data-indeterminate")).toBe("true");
    expect(bar).toHaveAttribute(
      "aria-valuetext",
      "Simulación en curso: sin dato de avance todavía",
    );
    expect(bar).not.toHaveAttribute("aria-valuenow");
  });

  it("la salida usa la etiqueta del origen y dispara onExit", () => {
    useValueDiaDSessionStore.getState().open({
      symbol: "AAPL",
      diaD: "2024-01-02",
      today: "2024-03-01",
      mode: "B",
      policyLabel: "política activa",
      phase: "completed",
      runId: "run-1",
    });
    const onExit = vi.fn();
    render(<ValueDiaDBanner onExit={onExit} exitLabel="Volver a DECISIÓN" />);

    const exit = screen.getByTestId("value-dia-d-banner-exit");
    expect(exit.textContent).toBe("Volver a DECISIÓN");
    fireEvent.click(exit);
    expect(onExit).toHaveBeenCalledTimes(1);
  });

  it("queued no anima avance y mantiene la barra en cero", () => {
    useValueDiaDSessionStore.getState().open({
      symbol: "AAPL",
      diaD: "2024-01-02",
      today: "2024-03-01",
      mode: "B",
      policyLabel: "política activa",
      phase: "queued",
      runId: "run-1",
    });

    render(<ValueDiaDBanner />);

    const phase = screen.getByTestId("value-dia-d-banner-phase");
    expect(phase.textContent).toContain("En cola");
    expect(phase.querySelector("svg")).not.toBeNull();
    const bar = screen.getByTestId("value-dia-d-banner-progress");
    expect(bar).not.toHaveAttribute("data-indeterminate");
    expect(bar).toHaveAttribute("aria-valuenow", "0");
  });
});

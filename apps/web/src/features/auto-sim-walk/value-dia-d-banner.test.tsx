import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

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
  });
});

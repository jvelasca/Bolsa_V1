import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ValueDiaDFeedbackPanel } from "@/features/auto-sim-walk/value-dia-d-feedback-panel";
import type { ValueVerdictView } from "@/features/auto-sim-walk/value-dia-d-feedback-model";

afterEach(() => {
  cleanup();
});

const verdict: ValueVerdictView = {
  verdict: "CONFIRMED",
  signal: "dia_d_confirmed",
  reason: "beats_buy_and_hold",
  netReturnPct: 12.5,
  excessVsBuyHoldPct: 4,
  closedRoundTrips: 3,
  minClosedRoundTrips: 2,
  strategyDefinitionId: "def-1",
  strategyVersion: "2",
  proposedActions: [
    {
      kind: "dia_d_confirmed",
      label: "Confirmar estrategia del valor",
      detail: "Registra que la estrategia batió a comprar y mantener.",
    },
  ],
  source: "server",
};

describe("ValueDiaDFeedbackPanel", () => {
  it("muestra el diario ya aplicado y no pide confirmación", () => {
    render(
      <ValueDiaDFeedbackPanel
        verdict={verdict}
        simActions={[]}
        symbol="AAPL"
        instrumentId="inst-1"
        runId="run-1"
        diaD="2024-01-02"
        today="2024-03-01"
        feedbackApplied
        journal={[
          {
            id: "ddj_1",
            action: "reweight_up",
            when: "2026-12-19T10:00:00Z",
            why: "El viaje DÍA-D confirmó neto y exceso vs B&H positivos.",
            runId: "run-1",
            experiment: "walk_forward",
          },
        ]}
        onSaveEvidence={null}
      />,
    );

    expect(
      screen.getByTestId("value-dia-d-feedback-journal-reweight_up")
        .textContent,
    ).toContain("subió el peso");
    expect(screen.getByTestId("value-dia-d-feedback").textContent).toContain(
      "walk_forward",
    );
    expect(screen.getByTestId("value-dia-d-feedback").textContent).toContain(
      "activationAllowed=false",
    );
    expect(
      screen.queryByTestId("value-dia-d-feedback-apply-dia_d_confirmed"),
    ).toBeNull();
  });

  it("un run parcial declara que no se escribió operativa", () => {
    render(
      <ValueDiaDFeedbackPanel
        verdict={verdict}
        simActions={[]}
        symbol="AAPL"
        instrumentId="inst-1"
        runId="run-1"
        diaD="2024-01-02"
        today="2024-03-01"
        feedbackApplied={false}
        journal={[]}
        onSaveEvidence={null}
      />,
    );
    expect(
      screen.getByTestId("value-dia-d-feedback-journal-empty").textContent,
    ).toContain("No se escribió operativa");
  });
});

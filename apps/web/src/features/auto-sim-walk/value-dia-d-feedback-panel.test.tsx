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

  it("muestra los huecos declarados con texto legible y su código", () => {
    render(
      <ValueDiaDFeedbackPanel
        verdict={verdict}
        simActions={[]}
        symbol="SAN"
        instrumentId="inst-san"
        runId="run-1"
        diaD="2024-01-02"
        today="2024-03-01"
        feedbackApplied={false}
        journal={[]}
        declaredGaps={["fa_pit_missing", "pit_sector_missing_as_of_fallback"]}
        onSaveEvidence={null}
      />,
    );
    const gaps = screen.getByTestId("value-dia-d-feedback-gaps");
    expect(gaps.textContent).toContain("falta FA PIT v2");
    expect(gaps.textContent).toContain("Fallback sectorial declarado");
    expect(gaps.textContent).toContain("fa_pit_missing");
  });

  it("muestra la recomendación virtual para la posición abierta y su escalera", () => {
    render(
      <ValueDiaDFeedbackPanel
        verdict={verdict}
        simActions={[]}
        symbol="SAN"
        instrumentId="inst-san"
        runId="run-1"
        diaD="2024-01-02"
        today="2024-03-01"
        feedbackApplied
        journal={[
          {
            id: "ddj-open",
            action: "open_position_advice",
            why: "Posición sin plan.",
          },
        ]}
        openPositionRecommendation={{
          action: "HOLD",
          reason: "Estrategia confirmada pero sin plan (OPEN_UNPROTECTED).",
          openPosition: {
            protectionState: "OPEN_UNPROTECTED",
            warning:
              "Protección ausente (OPEN_UNPROTECTED): sin stop estructural.",
          },
          levels: { proposedStop: 10.0225, target1: 11.0775, target2: 11.605 },
          ladder: [
            {
              stage: "STOP",
              label: "Stop de emergencia propuesto",
              price: 10.0225,
              action: "EXIT",
              rationale: "Propuesta virtual.",
            },
          ],
        }}
        onSaveEvidence={null}
      />,
    );

    const panel = screen.getByTestId("value-dia-d-feedback-open-position");
    expect(panel.dataset.action).toBe("HOLD");
    expect(panel.dataset.protection).toBe("OPEN_UNPROTECTED");
    expect(
      screen.getByTestId("value-dia-d-feedback-open-position-warning")
        .textContent,
    ).toContain("OPEN_UNPROTECTED");
    expect(
      screen.getByTestId("value-dia-d-feedback-open-position-stop").textContent,
    ).toContain("10,02");
    expect(
      screen.getByTestId("value-dia-d-feedback-open-position-step-STOP")
        .textContent,
    ).toContain("Propuesta virtual");
    expect(
      screen.getByTestId("value-dia-d-feedback-journal-open_position_advice")
        .textContent,
    ).toContain("posición abierta");
  });
});

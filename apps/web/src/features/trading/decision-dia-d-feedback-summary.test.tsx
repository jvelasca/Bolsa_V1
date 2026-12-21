import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import { DecisionDiaDFeedbackSummary } from "@/features/trading/decision-dia-d-feedback-summary";
import type { LatestValueDiaDFeedbackDto } from "@/lib/api";

afterEach(() => cleanup());

function latest(
  overrides: Partial<LatestValueDiaDFeedbackDto> = {},
): LatestValueDiaDFeedbackDto {
  return {
    runId: "run-1",
    symbol: "SAN",
    instrumentId: "inst-san",
    diaD: "2024-01-02",
    today: "2024-06-30",
    studyExperiment: "walk_forward",
    createdAt: null,
    finishedAt: null,
    valueVerdict: {
      verdict: "CONFIRMED",
      reason: "beats_buy_and_hold",
      netReturnPct: 12.5,
      excessVsBuyHoldPct: 7,
      closedRoundTrips: 2,
    },
    feedbackApplied: true,
    feedbackJournalRecorded: true,
    feedbackSkipReason: null,
    feedbackJournal: [
      {
        id: "ddj-1",
        action: "reweight_up",
        status: "applied",
        reason: "in_sim",
        why: "El viaje confirmó neto y exceso positivos.",
      },
    ],
    dictamenReview: null,
    requestedWindow: null,
    effectiveWindow: null,
    activationAllowed: false,
    ...overrides,
  };
}

function renderSummary(
  props: Partial<Parameters<typeof DecisionDiaDFeedbackSummary>[0]> = {},
) {
  return render(
    <MemoryRouter>
      <DecisionDiaDFeedbackSummary
        symbol={props.symbol ?? "SAN"}
        instrumentId={props.instrumentId ?? "inst-san"}
        latest={props.latest === undefined ? null : props.latest}
        loading={props.loading}
        error={props.error}
      />
    </MemoryRouter>,
  );
}

describe("DecisionDiaDFeedbackSummary", () => {
  it("sin viaje muestra estado vacío, CTA al simulador y candado virtual", () => {
    renderSummary();

    expect(screen.getByTestId("decision-dia-d-feedback-empty")).toBeTruthy();
    const cta = screen.getByTestId("decision-dia-d-feedback-empty-cta");
    expect(cta.getAttribute("href")).toBe(
      "/auto/simular-valor?symbol=SAN&instrumentId=inst-san&from=mercado",
    );
    expect(
      screen.getByTestId("decision-dia-d-feedback-virtual-lock").textContent,
    ).toContain("activationAllowed=false");
  });

  it("pinta carga y error sin romper el panel", () => {
    renderSummary({ loading: true });
    expect(screen.getByTestId("decision-dia-d-feedback-loading")).toBeTruthy();
    cleanup();

    renderSummary({ error: true });
    expect(screen.getByTestId("decision-dia-d-feedback-error")).toBeTruthy();
    expect(
      screen.getByTestId("decision-dia-d-feedback-virtual-lock").textContent,
    ).toContain("no enciende AUTO/PAPER");
  });

  it("run no certificable declara que no escribió realimentación y el motivo", () => {
    renderSummary({
      latest: latest({
        valueVerdict: null,
        feedbackApplied: false,
        feedbackJournalRecorded: false,
        feedbackSkipReason: "run_not_certifiable",
        feedbackJournal: [],
      }),
    });

    const info = screen.getByTestId("decision-dia-d-feedback-not-certifiable");
    expect(info.textContent).toContain("Run informativo");
    expect(info.textContent).toContain("contrato de certificación");
    expect(screen.queryByTestId("decision-dia-d-feedback-journal")).toBeNull();
  });

  it("run CONFIRMED muestra veredicto, métricas, asiento aplicado y dictamen invalidado", () => {
    renderSummary({
      latest: latest({
        dictamenReview: {
          invalidatedAsOf: "2024-06-30",
          reason: "dia_d_study_feedback",
        },
      }),
    });

    expect(screen.getByTestId("decision-dia-d-feedback").dataset.verdict).toBe(
      "CONFIRMED",
    );
    expect(
      screen.getByTestId("decision-dia-d-feedback-verdict").textContent,
    ).toContain("Funciona");
    expect(screen.getByTestId("decision-dia-d-feedback-net").textContent).toBe(
      "+12,50 %",
    );
    expect(
      screen.getByTestId("decision-dia-d-feedback-excess").textContent,
    ).toBe("+7,00 %");
    expect(
      screen.getByTestId("decision-dia-d-feedback-round-trips").textContent,
    ).toBe("2");
    const entry = screen.getByTestId(
      "decision-dia-d-feedback-journal-reweight_up",
    );
    expect(entry.dataset.status).toBe("applied");
    expect(entry.textContent).toContain("Aplicado");
    expect(
      screen.getByTestId("decision-dia-d-feedback-dictamen-invalidated")
        .textContent,
    ).toContain("2024-06-30");
    expect(
      screen.getByTestId("decision-dia-d-feedback-open").getAttribute("href"),
    ).toBe(
      "/auto/simular-valor?symbol=SAN&diaD=2024-01-02&instrumentId=inst-san&from=mercado",
    );
  });

  it("run REFUTED muestra asientos de congelación y re-Lab", () => {
    renderSummary({
      latest: latest({
        valueVerdict: {
          verdict: "REFUTED",
          reason: "negative_net_return",
          netReturnPct: -8.25,
          excessVsBuyHoldPct: -11.5,
          closedRoundTrips: 4,
        },
        feedbackJournal: [
          { id: "a", action: "enqueue_relab", status: "applied", why: "x" },
          { id: "b", action: "freeze_buys", status: "applied", why: "y" },
        ],
      }),
    });

    expect(screen.getByTestId("decision-dia-d-feedback").dataset.verdict).toBe(
      "REFUTED",
    );
    expect(
      screen.getByTestId("decision-dia-d-feedback-verdict").textContent,
    ).toContain("No funciona");
    expect(screen.getByTestId("decision-dia-d-feedback-net").textContent).toBe(
      "-8,25 %",
    );
    expect(
      screen.getByTestId("decision-dia-d-feedback-journal-enqueue_relab")
        .dataset.status,
    ).toBe("applied");
    expect(
      screen.getByTestId("decision-dia-d-feedback-journal-freeze_buys").dataset
        .status,
    ).toBe("applied");
  });

  it("run sin cambios aplicados lo declara sin inventar éxito", () => {
    renderSummary({
      latest: latest({
        feedbackApplied: false,
        feedbackJournalRecorded: true,
        feedbackJournal: [
          { id: "s", action: "reweight_up", status: "suppressed", why: "x" },
        ],
      }),
    });

    expect(
      screen.getByTestId("decision-dia-d-feedback-no-changes").textContent,
    ).toContain("Sin cambios aplicados");
    expect(
      screen.getByTestId("decision-dia-d-feedback-journal-reweight_up").dataset
        .status,
    ).toBe("suppressed");
  });

  it("muestra la recomendación de posición abierta sin protección y su escalera virtual", () => {
    renderSummary({
      latest: latest({
        openPositionRecommendation: {
          action: "HOLD",
          reason:
            "La estrategia #1 está confirmada, pero la posición no tiene plan (OPEN_UNPROTECTED).",
          virtualOnly: true,
          mutatesPosition: false,
          createsOrders: false,
          strategy: { presetKey: "sma_crossover" },
          faState: { status: "OK" },
          openPosition: {
            protectionState: "OPEN_UNPROTECTED",
            hasPlan: false,
            currentStop: null,
            warning:
              "Protección ausente (OPEN_UNPROTECTED): la posición no tiene stop estructural ni T1/T2 vigentes.",
          },
          levels: {
            proposedStop: 10.0225,
            target1: 11.0775,
            target2: 11.605,
            trailWidth: "medium",
            trailDistanceR: 1,
            invalidationPrice: 10.0225,
          },
          ladder: [
            {
              stage: "STOP",
              label: "Stop de emergencia propuesto (−5 %)",
              price: 10.0225,
              action: "EXIT",
              quantity: 100,
              rationale: "Propuesta virtual de protección.",
            },
            {
              stage: "T1",
              label: "Objetivo 1",
              price: 11.0775,
              action: "REDUCE",
              quantity: 30,
              rationale: "Reducir 30 %.",
            },
            {
              stage: "INVALIDATION",
              label: "Invalidación de tesis",
              price: 10.0225,
              action: "EXIT",
              quantity: 100,
              rationale: "Salida de la estrategia #1.",
            },
          ],
        },
      }),
    });

    const panel = screen.getByTestId("decision-dia-d-feedback-open-position");
    expect(panel.dataset.action).toBe("HOLD");
    expect(panel.dataset.protection).toBe("OPEN_UNPROTECTED");
    expect(panel.textContent).toContain("Mantener con protección");
    expect(
      screen.getByTestId("decision-dia-d-feedback-open-position-warning")
        .textContent,
    ).toContain("OPEN_UNPROTECTED");
    expect(
      screen.getByTestId("decision-dia-d-feedback-open-position-protection")
        .textContent,
    ).toContain("OPEN_UNPROTECTED");
    expect(
      screen.getByTestId("decision-dia-d-feedback-open-position-stop")
        .textContent,
    ).toContain("10,02");
    expect(
      screen.getByTestId("decision-dia-d-feedback-open-position-t1")
        .textContent,
    ).toContain("11,08");
    expect(
      screen.getByTestId("decision-dia-d-feedback-open-position-t2")
        .textContent,
    ).toContain("11,61");
    expect(
      screen.getByTestId("decision-dia-d-feedback-open-position-step-STOP"),
    ).toBeTruthy();
    expect(
      screen.getByTestId(
        "decision-dia-d-feedback-open-position-step-INVALIDATION",
      ).textContent,
    ).toContain("Salida de la estrategia #1");
    expect(
      screen.getByTestId("decision-dia-d-feedback-open-position-virtual-lock")
        .textContent,
    ).toContain("no modifica la posición ni crea órdenes");
  });
});

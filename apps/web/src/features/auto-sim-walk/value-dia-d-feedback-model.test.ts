import { describe, expect, it } from "vitest";

import {
  deriveValueVerdict,
  parseSimFeedbackActions,
  parseValueVerdict,
  VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS,
} from "@/features/auto-sim-walk/value-dia-d-feedback-model";
import type { SimWalkResultView } from "@/features/auto-sim-walk/sim-walk-model";

function result(overrides: Partial<SimWalkResultView> = {}): SimWalkResultView {
  return {
    honestyLabel: "walk-forward",
    barsSource: null,
    labPoolSource: null,
    labPoolMaxPerSymbol: null,
    valueSymbol: "AAPL",
    schemaVersion: null,
    truncated: null,
    aborted: null,
    metrics: {
      netReturnPct: 12.5,
      excessVsBuyHoldPct: 4,
      closedRoundTrips: [{}, {}],
    },
    strategyIdentity: {
      strategyDefinitionId: "def-1",
      strategyVersion: "2",
    },
    policyIdentity: null,
    declaredGaps: [],
    notes: [],
    dailyCurve: [],
    signalEvalStats: null,
    contrast: null,
    decisionContrast: null,
    ...overrides,
  };
}

describe("value-dia-d-feedback-model", () => {
  it("deriveValueVerdict confirma cuando bate a B&H con ops suficientes", () => {
    const verdict = deriveValueVerdict(result());
    expect(verdict.verdict).toBe("CONFIRMED");
    expect(verdict.signal).toBe("dia_d_confirmed");
    expect(verdict.source).toBe("client");
    expect(verdict.proposedActions.map((a) => a.kind)).toEqual([
      "dia_d_confirmed",
    ]);
    expect(verdict.minClosedRoundTrips).toBe(
      VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS,
    );
  });

  it("deriveValueVerdict refuta y propone re-lab cuando pierde vs B&H", () => {
    const verdict = deriveValueVerdict(
      result({
        metrics: {
          netReturnPct: 1,
          excessVsBuyHoldPct: -3,
          closedRoundTrips: [{}, {}],
        },
      }),
    );
    expect(verdict.verdict).toBe("REFUTED");
    expect(verdict.signal).toBe("dia_d_refuted");
    expect(verdict.proposedActions.map((a) => a.kind)).toEqual([
      "dia_d_refuted",
      "relab_enqueued",
    ]);
  });

  it("parseValueVerdict prefiere el veredicto sellado en servidor", () => {
    const view = parseValueVerdict(
      {
        valueVerdict: {
          verdict: "REFUTED",
          signal: "dia_d_refuted",
          reason: "lags_buy_and_hold",
          netReturnPct: -1,
          excessVsBuyHoldPct: -2,
          closedRoundTrips: 3,
          minClosedRoundTrips: 2,
          strategyDefinitionId: "server-def",
          strategyVersion: "9",
          proposedActions: [
            { kind: "dia_d_refuted" },
            { kind: "relab_enqueued" },
          ],
        },
      },
      result(),
    );
    expect(view.source).toBe("server");
    expect(view.verdict).toBe("REFUTED");
    expect(view.strategyDefinitionId).toBe("server-def");
    expect(view.proposedActions.map((a) => a.kind)).toEqual([
      "dia_d_refuted",
      "relab_enqueued",
    ]);
  });

  it("parseSimFeedbackActions lee filas tipadas del run", () => {
    expect(
      parseSimFeedbackActions({
        feedbackActions: [
          {
            kind: "reweight_down",
            applied: true,
            reason: "loss",
            weightMultiplier: 0.5,
          },
          { kind: null },
        ],
      }),
    ).toEqual([
      {
        kind: "reweight_down",
        applied: true,
        reason: "loss",
        weightMultiplier: 0.5,
      },
    ]);
  });
});

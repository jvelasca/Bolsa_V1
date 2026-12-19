import { describe, expect, it } from "vitest";

import { SIM_WALK_HONESTY_LABEL } from "@/features/auto-sim-walk/sim-walk-honesty";
import {
  formatSimWalkProgress,
  formatWindowFallbackWarning,
  honestyLabelOrDefault,
  studyExperimentLabel,
  STUDY_EXPERIMENT_LABEL_COUNTERFACTUAL,
  STUDY_EXPERIMENT_LABEL_WALK_FORWARD,
  isSimWalkActive,
  isSimWalkPollPaused,
  metricNumber,
  parseSimWalkProgress,
  parseSimWalkResult,
  parseUniverse,
  SIM_WALK_DETAIL_POLL_MS,
  SIM_WALK_GAP,
  SIM_WALK_QUEUED_POLL_CAP_MS,
  SIM_WALK_RUNNING_POLL_CAP_MS,
  simWalkRefetchIntervalMs,
} from "@/features/auto-sim-walk/sim-walk-model";

describe("sim-walk-model", () => {
  it("lee progreso solo de used/requested/day y no inventa", () => {
    expect(formatSimWalkProgress(parseSimWalkProgress(undefined))).toBe(
      SIM_WALK_GAP,
    );
    expect(
      formatSimWalkProgress(
        parseSimWalkProgress({
          usedTradingDays: 3,
          requestedTradingDays: 10,
          day: "2024-01-05",
        }),
      ),
    ).toBe("3 / 10 días · último día 2024-01-05");
  });

  it("parsea dailyCurve sin interpolar días ausentes", () => {
    const result = parseSimWalkResult({
      honestyLabel: "hindsight",
      dailyCurve: [
        { day: "2024-01-02", cash: 99, equity: 101, positions: { SAN: 2 } },
        { notADay: true },
      ],
      metrics: { netReturn: 0.12 },
    });
    expect(result.dailyCurve).toHaveLength(1);
    expect(result.dailyCurve[0]?.day).toBe("2024-01-02");
    expect(result.dailyCurve[0]?.equity).toBe(101);
    expect(result.metrics?.netReturn).toBe(0.12);
  });

  it("parsea labPoolSource y labPoolMaxPerSymbol del resultado", () => {
    const result = parseSimWalkResult({
      labPoolSource: "executables_fallback",
      labPoolMaxPerSymbol: 1,
    });
    expect(result.labPoolSource).toBe("executables_fallback");
    expect(result.labPoolMaxPerSymbol).toBe(1);
    const empty = parseSimWalkResult({});
    expect(empty.labPoolSource).toBeNull();
    expect(empty.labPoolMaxPerSymbol).toBeNull();
  });

  it("parsea exitReasonCodes, marks, queuedFills, fills, cupos e identidades", () => {
    const result = parseSimWalkResult({
      valueSymbol: "aaa",
      strategyIdentity: { source: "research_trials_top_k" },
      policyIdentity: { frozen: true },
      declaredGaps: ["lab_pool_singleton_no_competition"],
      dailyCurve: [
        {
          day: "2024-01-03",
          cash: 90,
          equity: 110,
          positions: { AAA: 2 },
          marks: { AAA: 10 },
          fills: [
            {
              symbol: "AAA",
              side: "SELL",
              quantity: 2,
              open: 9.8,
              fillPrice: 10,
              commission: 0.5,
              decisionDay: "2024-01-02",
              decisionPrice: 9.9,
              cashDelta: 20,
              status: "filled",
              exitReasonCodes: ["take_profit"],
            },
          ],
          approvedBuys: ["AAA"],
          approvedSells: ["AAA"],
          exitReasonCodes: ["stop_loss", "take_profit"],
          queuedFills: [
            {
              symbol: "AAA",
              side: "BUY",
              quantity: 1,
              fillDay: "2024-01-04",
              decisionDay: "2024-01-03",
              status: "queued_open_d1",
            },
          ],
          vetoReasonCodes: ["max_positions"],
          decisions: 3,
          regime: "neutral",
          daySpent: 25,
          weekSpent: 75,
        },
      ],
    });
    expect(result.valueSymbol).toBe("aaa");
    expect(result.strategyIdentity).toEqual({
      source: "research_trials_top_k",
    });
    expect(result.policyIdentity).toEqual({ frozen: true });
    expect(result.declaredGaps).toEqual(["lab_pool_singleton_no_competition"]);
    const row = result.dailyCurve[0]!;
    expect(row.marks).toEqual({ AAA: 10 });
    expect(row.exitReasonCodes).toEqual(["stop_loss", "take_profit"]);
    expect(row.queuedFills[0]).toMatchObject({
      symbol: "AAA",
      side: "BUY",
      quantity: 1,
      fillDay: "2024-01-04",
    });
    expect(row.fills[0]).toMatchObject({
      symbol: "AAA",
      side: "SELL",
      fillPrice: 10,
      exitReasonCodes: ["take_profit"],
    });
    expect(row.daySpent).toBe(25);
    expect(row.weekSpent).toBe(75);
  });

  it("metricNumber corrige claves actuales y acepta alias compatibles", () => {
    expect(
      metricNumber(
        { netReturnPct: 12.5, maxDrawdownPct: -4.2, sharpeRatio: 1.2 },
        "netReturn",
      ),
    ).toBe(12.5);
    expect(
      metricNumber({ totalReturn: 0.1, maxDrawdown: -0.2 }, "maxDrawdown"),
    ).toBe(-0.2);
    expect(metricNumber({ totalReturn: 0.1 }, "netReturn")).toBe(0.1);
    expect(metricNumber(null, "sharpe")).toBeNull();
  });

  it("métricas ausentes quedan hueco, no cero", () => {
    const empty = parseSimWalkResult({});
    expect(empty.metrics).toBeNull();
    expect(honestyLabelOrDefault(empty.honestyLabel)).toBe(
      SIM_WALK_HONESTY_LABEL,
    );
    expect(studyExperimentLabel(empty.studyExperiment)).toBe(SIM_WALK_GAP);
  });

  it("etiqueta walk-forward y contrafactual sin mezclarlos", () => {
    expect(studyExperimentLabel("walk_forward")).toBe(
      STUDY_EXPERIMENT_LABEL_WALK_FORWARD,
    );
    expect(studyExperimentLabel("counterfactual")).toBe(
      STUDY_EXPERIMENT_LABEL_COUNTERFACTUAL,
    );
    expect(studyExperimentLabel(null)).toBe(SIM_WALK_GAP);
    expect(studyExperimentLabel(undefined)).toBe(SIM_WALK_GAP);
    expect(studyExperimentLabel("")).toBe(SIM_WALK_GAP);
    expect(studyExperimentLabel("desconocido")).toBe(SIM_WALK_GAP);
  });

  it("no infiere el experimento desde honestyLabel si falta studyExperiment", () => {
    const result = parseSimWalkResult({
      honestyLabel: "hindsight",
      metrics: {},
    });
    expect(result.studyExperiment).toBeNull();
    expect(studyExperimentLabel(result.studyExperiment)).toBe(SIM_WALK_GAP);
    expect(studyExperimentLabel(result.studyExperiment)).not.toContain(
      "Contrafactual",
    );
  });

  it("universo se normaliza y queued/running son activos", () => {
    expect(parseUniverse("san.mc, ITX.MC")).toEqual(["SAN.MC", "ITX.MC"]);
    expect(isSimWalkActive("queued")).toBe(true);
    expect(isSimWalkActive("completed")).toBe(false);
  });

  it("parsea ventana solicitada/efectiva y compone aviso de rango limitado", () => {
    const result = parseSimWalkResult({
      requestedWindow: { t0: "2020-01-01", t1: "2026-12-19" },
      effectiveWindow: {
        t0: "2026-10-30",
        t1: "2026-12-18",
        sessions: 35,
      },
      windowFallback: {
        limited: true,
        reasons: ["strategy_pit_available_from"],
        backfill: {
          attempted: true,
          status: "completed",
          detail: "bars_added=12",
        },
      },
    });
    expect(result.requestedWindow).toEqual({
      t0: "2020-01-01",
      t1: "2026-12-19",
    });
    expect(result.effectiveWindow).toEqual({
      t0: "2026-10-30",
      t1: "2026-12-18",
      sessions: 35,
    });
    expect(result.windowFallback?.limited).toBe(true);
    const warning = formatWindowFallbackWarning(result);
    expect(warning).toContain("Solicitado: 2020-01-01 → 2026-12-19");
    expect(warning).toContain(
      "Simulado con el máximo de datos disponible: 2026-10-30 → 2026-12-18 (35 sesiones)",
    );
    expect(warning).toContain("estrategia PIT");
    expect(warning).toContain("Se completó el histórico");

    const unlimited = parseSimWalkResult({
      windowFallback: { limited: false, reasons: [] },
    });
    expect(formatWindowFallbackWarning(unlimited)).toBeNull();
    expect(parseSimWalkResult({}).requestedWindow).toBeNull();
  });

  it("polling se corta tras el tope de queued/running", () => {
    const t0 = 1_000_000;
    expect(
      simWalkRefetchIntervalMs(
        "queued",
        t0,
        t0 + 1_000,
        SIM_WALK_DETAIL_POLL_MS,
      ),
    ).toBe(SIM_WALK_DETAIL_POLL_MS);
    expect(
      simWalkRefetchIntervalMs(
        "queued",
        t0,
        t0 + SIM_WALK_QUEUED_POLL_CAP_MS,
        SIM_WALK_DETAIL_POLL_MS,
      ),
    ).toBe(false);
    expect(
      isSimWalkPollPaused("queued", t0, t0 + SIM_WALK_QUEUED_POLL_CAP_MS),
    ).toBe(true);
    expect(
      simWalkRefetchIntervalMs(
        "running",
        t0,
        t0 + SIM_WALK_RUNNING_POLL_CAP_MS - 1,
        SIM_WALK_DETAIL_POLL_MS,
      ),
    ).toBe(SIM_WALK_DETAIL_POLL_MS);
    expect(simWalkRefetchIntervalMs("completed", t0, t0 + 1, 2000)).toBe(false);
  });
});

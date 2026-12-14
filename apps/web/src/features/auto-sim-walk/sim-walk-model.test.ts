import { describe, expect, it } from "vitest";

import { SIM_WALK_HONESTY_LABEL } from "@/features/auto-sim-walk/sim-walk-honesty";
import {
  formatSimWalkProgress,
  honestyLabelOrDefault,
  isSimWalkActive,
  isSimWalkPollPaused,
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

  it("métricas ausentes quedan hueco, no cero", () => {
    const empty = parseSimWalkResult({});
    expect(empty.metrics).toBeNull();
    expect(honestyLabelOrDefault(empty.honestyLabel)).toBe(
      SIM_WALK_HONESTY_LABEL,
    );
  });

  it("universo se normaliza y queued/running son activos", () => {
    expect(parseUniverse("san.mc, ITX.MC")).toEqual(["SAN.MC", "ITX.MC"]);
    expect(isSimWalkActive("queued")).toBe(true);
    expect(isSimWalkActive("completed")).toBe(false);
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

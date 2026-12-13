import { describe, expect, it } from "vitest";

import { SIM_WALK_HONESTY_LABEL } from "@/features/auto-sim-walk/sim-walk-honesty";
import {
  formatSimWalkProgress,
  honestyLabelOrDefault,
  isSimWalkActive,
  parseSimWalkProgress,
  parseSimWalkResult,
  parseUniverse,
  SIM_WALK_GAP,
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
});

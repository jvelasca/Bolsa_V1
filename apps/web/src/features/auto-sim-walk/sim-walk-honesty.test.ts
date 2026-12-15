import { describe, expect, it } from "vitest";

import {
  honestyCopyForMode,
  SIM_WALK_HONESTY_BODY,
  SIM_WALK_HONESTY_BODY_B,
  SIM_WALK_HONESTY_LABEL,
  SIM_WALK_HONESTY_LABEL_B,
  SIM_WALK_HONESTY_TITLE,
  SIM_WALK_HONESTY_TITLE_B,
  SIM_WALK_MODE_A,
  SIM_WALK_MODE_B,
  SIM_WALK_MODE_B_SCORE_NOTE,
} from "@/features/auto-sim-walk/sim-walk-honesty";

describe("sim-walk-honesty", () => {
  it("honestyCopyForMode distingue A hindsight y B walk-forward", () => {
    expect(honestyCopyForMode(SIM_WALK_MODE_A)).toEqual({
      title: SIM_WALK_HONESTY_TITLE,
      body: SIM_WALK_HONESTY_BODY,
    });
    expect(honestyCopyForMode(SIM_WALK_MODE_B)).toEqual({
      title: SIM_WALK_HONESTY_TITLE_B,
      body: SIM_WALK_HONESTY_BODY_B,
    });
    expect(SIM_WALK_MODE_B).toBe("B");
    expect(SIM_WALK_HONESTY_LABEL).toBe("hindsight");
    expect(SIM_WALK_HONESTY_LABEL_B).toBe("walk-forward");
  });

  it("Modo B honesty menciona pool top-K, CPCV_v1 + K penalty y REFERENCE_COSTS", () => {
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/top-K|research_trials/i);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/trial_score_cpcv_v1/);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/K penalty/i);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/LAB optimize CPCV\/PBO/);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/REFERENCE_COSTS/);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/TradingCost/);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/N=1/);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/t0/);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/sesgo/i);
    expect(SIM_WALK_MODE_B_SCORE_NOTE).toMatch(/trial_score_cpcv_v1/);
    expect(SIM_WALK_MODE_B_SCORE_NOTE).toMatch(/K penalty/);
    expect(SIM_WALK_MODE_B_SCORE_NOTE).toMatch(/process-local/);
    expect(SIM_WALK_MODE_B_SCORE_NOTE).toMatch(/N=1/);
    expect(SIM_WALK_MODE_B_SCORE_NOTE).toMatch(/t0/);
    expect(SIM_WALK_MODE_B_SCORE_NOTE).toMatch(/REFERENCE_COSTS/);
    expect(SIM_WALK_MODE_B_SCORE_NOTE).toMatch(/TradingCost/);
  });
});

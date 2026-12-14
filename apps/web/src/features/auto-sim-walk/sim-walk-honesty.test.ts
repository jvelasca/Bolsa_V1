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

  it("Modo B honesty menciona pool top-K y ≠ CPCV; avisa singleton N=1", () => {
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/top-K|research_trials/i);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/CPCV\/OOS/);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/N=1/);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/t0/);
    expect(SIM_WALK_HONESTY_BODY_B).toMatch(/sesgo/i);
    expect(SIM_WALK_MODE_B_SCORE_NOTE).toMatch(/trial_score PIT/);
    expect(SIM_WALK_MODE_B_SCORE_NOTE).toMatch(/N=1/);
    expect(SIM_WALK_MODE_B_SCORE_NOTE).toMatch(/t0/);
    expect(SIM_WALK_MODE_B_SCORE_NOTE).toMatch(/REFERENCE_COSTS/);
  });
});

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
});

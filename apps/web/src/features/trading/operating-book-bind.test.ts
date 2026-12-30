import { afterEach, describe, expect, it } from "vitest";
import { defaultOperatingBook } from "@bolsa/shared";
import {
  bindOperatingBook,
  getBoundOperatingBook,
  unbindOperatingBook,
} from "@/features/trading/operating-book-bind";
import { loadDemoBookPrefs } from "@/features/trading/demo-book-prefs";
import { loadAutoArm } from "@/features/trading/demo-book-auto-arm";

describe("operating-book-bind — modo por cuenta", () => {
  afterEach(() => {
    unbindOperatingBook();
    localStorage.clear();
  });

  it("al conmutar de cuenta el modo SEMI/AUTO sigue al libro ligado", () => {
    bindOperatingBook("acc-semi", {
      ...defaultOperatingBook(),
      mode: "semi",
      autoArmed: false,
    });
    expect(loadDemoBookPrefs().mode).toBe("semi");
    expect(loadAutoArm().armed).toBe(false);

    bindOperatingBook("acc-auto", {
      ...defaultOperatingBook(),
      mode: "auto",
      autoArmed: true,
      autoArmedAt: "2026-12-30T00:00:00.000Z",
    });
    expect(loadDemoBookPrefs().mode).toBe("auto");
    expect(loadAutoArm().armed).toBe(true);
    expect(getBoundOperatingBook()?.mode).toBe("auto");
  });
});

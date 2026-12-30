import { afterEach, describe, expect, it } from "vitest";
import { defaultOperatingBook } from "@bolsa/shared";
import {
  bindOperatingBook,
  getBoundOperatingBook,
  operatingBookFromLegacyLocalStorage,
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

  it("la migración legado no traslada autoArmed global a la cuenta", () => {
    localStorage.setItem(
      "bolsa-demo-book-prefs-v1",
      JSON.stringify({ mode: "auto", maxOpenPositions: 8 }),
    );
    localStorage.setItem(
      "bolsa-demo-book-auto-arm-v1",
      JSON.stringify({ armed: true, armedAt: "2026-12-30T00:00:00.000Z" }),
    );
    const migrated = operatingBookFromLegacyLocalStorage();
    expect(migrated.autoArmed).toBe(false);
    expect(migrated.mode).toBe("semi");
  });
});

import { describe, expect, it } from "vitest";
import {
  defaultOperatingBook,
  normalizeOperatingBook,
  operatingBookModeLabel,
} from "./operating-book.js";

describe("operating-book", () => {
  it("defaults to SEMI unarmed", () => {
    const d = defaultOperatingBook();
    expect(d.mode).toBe("semi");
    expect(d.autoArmed).toBe(false);
  });

  it("coerces unarmed auto to semi", () => {
    const n = normalizeOperatingBook({ mode: "auto", autoArmed: false });
    expect(n.mode).toBe("semi");
    expect(n.autoArmed).toBe(false);
  });

  it("keeps armed auto", () => {
    const n = normalizeOperatingBook({
      mode: "auto",
      autoArmed: true,
      autoArmedAt: "2026-12-30T00:00:00.000Z",
    });
    expect(n.mode).toBe("auto");
    expect(operatingBookModeLabel(n)).toBe("AUTO");
  });
});

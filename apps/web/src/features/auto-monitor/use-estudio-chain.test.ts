import { describe, expect, it } from "vitest";

import { diaDValueDay } from "@/features/auto-monitor/use-estudio-chain";

describe("diaDValueDay", () => {
  it("elige el máximo entryDay real aunque los ciclos no vengan ordenados", () => {
    const chainValue = {
      cycles: [
        { entryDay: "2026-10-10" },
        { entryDay: "2026-10-16" },
        { entryDay: "2026-10-12" },
      ],
    };
    const result = diaDValueDay({
      chainValue: chainValue as never,
      barDate: "2026-10-17",
    });
    expect(result).toEqual({ day: "2026-10-16", source: "cycle" });
  });

  it("ignora entryDay vacíos y cae a la vela del parte", () => {
    const chainValue = {
      cycles: [{ entryDay: "   " }, { entryDay: null }, { entryDay: "" }],
    };
    const result = diaDValueDay({
      chainValue: chainValue as never,
      barDate: "2026-10-17",
    });
    expect(result).toEqual({ day: "2026-10-17", source: "bar" });
  });

  it("sin ciclo ni vela declara que no hay día", () => {
    expect(diaDValueDay({ chainValue: undefined, barDate: null })).toEqual({
      day: null,
      source: "none",
    });
  });
});

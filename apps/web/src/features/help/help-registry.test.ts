/**
 * Tests — registro de Ayuda: 17 secciones únicas, fuentes existentes en disco y
 * sincronía de fecha con docs/HELP.md.
 */

import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { describe, expect, it } from "vitest";
import { HELP_CONTENT_AS_OF } from "@/features/help/help-content-as-of";
import { HELP_SECTIONS, trackingSections } from "@/features/help/help-registry";

function findRepoRoot(start: string): string {
  let current = start;
  for (let i = 0; i < 6; i += 1) {
    if (existsSync(join(current, "docs", "HELP.md"))) return current;
    const parent = dirname(current);
    if (parent === current) break;
    current = parent;
  }
  throw new Error(`No se encontró la raíz del repo desde ${start}`);
}

const REPO_ROOT = findRepoRoot(process.cwd());

describe("help-registry", () => {
  it("declares 17 unique sections with non-empty labels and sources", () => {
    expect(HELP_SECTIONS).toHaveLength(17);
    const ids = HELP_SECTIONS.map((s) => s.id);
    expect(new Set(ids).size).toBe(17);
    for (const section of HELP_SECTIONS) {
      expect(section.label.trim().length).toBeGreaterThan(0);
      expect(section.sources.length).toBeGreaterThan(0);
      expect(["guide", "tracking", "about"]).toContain(section.kind);
    }
    const expectedIds = [
      "guide",
      "workflow",
      "accounts",
      "trading",
      "watchlist",
      "value-analysis",
      "backtesting",
      "auto",
      "auto-simular",
      "auto-monitor",
      "technical-analysis",
      "learning",
      "ai",
      "data",
      "charts-status",
      "fiscal",
      "about",
    ];
    expect(ids).toEqual(expectedIds);
  });

  it("every declared source exists on disk", () => {
    const missing: string[] = [];
    for (const section of HELP_SECTIONS) {
      for (const source of section.sources) {
        const absolute = join(REPO_ROOT, source.path);
        if (!existsSync(absolute)) {
          missing.push(`${section.id} -> ${source.path}`);
        }
      }
    }
    expect(missing).toEqual([]);
  });

  it("every tracking section references at least one tracker source", () => {
    const tracking = trackingSections();
    expect(tracking.length).toBeGreaterThan(0);
    for (const section of tracking) {
      expect(section.sources.some((source) => source.role === "tracker")).toBe(
        true,
      );
    }
  });

  it("HELP_CONTENT_AS_OF matches the sync date in docs/HELP.md", () => {
    const helpDoc = readFileSync(join(REPO_ROOT, "docs", "HELP.md"), "utf8");
    expect(helpDoc).toContain(
      `\`HELP_CONTENT_AS_OF\` = **${HELP_CONTENT_AS_OF}**`,
    );
  });
});

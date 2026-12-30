/**
 * Libro operativo por cuenta virtual (MANUAL / SEMI / AUTO).
 * SoT: servidor (`settings_json.operatingBook`). El navegador solo cachea.
 */

export type OperatingBookMode = "manual" | "semi" | "auto";

export type OperatingBookCountryPrefer =
  | "home_first"
  | "europe_first"
  | "global_ok";

export type OperatingBookV1 = {
  mode: OperatingBookMode;
  autoArmed: boolean;
  autoArmedAt: string | null;
  maxOpenPositions: number;
  defaultSizePctOfCash: number;
  countryPrefer: OperatingBookCountryPrefer;
};

export const OPERATING_BOOK_MAX_OPEN_MIN = 1;
export const OPERATING_BOOK_MAX_OPEN_MAX = 40;
export const OPERATING_BOOK_SIZE_PCT_MIN = 1;
export const OPERATING_BOOK_SIZE_PCT_MAX = 100;

export const OPERATING_BOOK_MODE_LABEL: Record<OperatingBookMode, string> = {
  manual: "MANUAL",
  semi: "SEMI",
  auto: "AUTO",
};

export function defaultOperatingBook(): OperatingBookV1 {
  return {
    mode: "semi",
    autoArmed: false,
    autoArmedAt: null,
    maxOpenPositions: 10,
    defaultSizePctOfCash: 10,
    countryPrefer: "home_first",
  };
}

function clampInt(
  n: number,
  min: number,
  max: number,
  fallback: number,
): number {
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, Math.round(n)));
}

export function normalizeOperatingBook(raw: unknown): OperatingBookV1 {
  const d = defaultOperatingBook();
  if (!raw || typeof raw !== "object") return d;
  const o = raw as Partial<OperatingBookV1>;
  const mode: OperatingBookMode =
    o.mode === "manual" || o.mode === "semi" || o.mode === "auto"
      ? o.mode
      : d.mode;
  const autoArmed = o.autoArmed === true && mode === "auto";
  const countryPrefer: OperatingBookCountryPrefer =
    o.countryPrefer === "home_first" ||
    o.countryPrefer === "europe_first" ||
    o.countryPrefer === "global_ok"
      ? o.countryPrefer
      : d.countryPrefer;
  return {
    mode: mode === "auto" && !autoArmed ? "semi" : mode,
    autoArmed,
    autoArmedAt:
      autoArmed && typeof o.autoArmedAt === "string" ? o.autoArmedAt : null,
    maxOpenPositions: clampInt(
      typeof o.maxOpenPositions === "number"
        ? o.maxOpenPositions
        : d.maxOpenPositions,
      OPERATING_BOOK_MAX_OPEN_MIN,
      OPERATING_BOOK_MAX_OPEN_MAX,
      d.maxOpenPositions,
    ),
    defaultSizePctOfCash: clampInt(
      typeof o.defaultSizePctOfCash === "number"
        ? o.defaultSizePctOfCash
        : d.defaultSizePctOfCash,
      OPERATING_BOOK_SIZE_PCT_MIN,
      OPERATING_BOOK_SIZE_PCT_MAX,
      d.defaultSizePctOfCash,
    ),
    countryPrefer,
  };
}

export function operatingBookModeLabel(
  book: OperatingBookV1 | null | undefined,
): string {
  const mode = book?.mode ?? "semi";
  return OPERATING_BOOK_MODE_LABEL[mode] ?? "SEMI";
}

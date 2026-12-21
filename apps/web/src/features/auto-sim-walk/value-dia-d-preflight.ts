/**
 * Preflight PIT del viaje DÍA-D: copy legible, fecha mínima certificable y
 * decisión de bloqueo. La UI nunca muestra códigos opacos como único motivo.
 */

import type {
  PitPreflightInstrumentDto,
  PitPreflightResponseDto,
} from "@/lib/api";

export const PIT_PREFLIGHT_QUERY_KEY = "value-dia-d-pit-preflight" as const;
export const ESTUDIO_PREFLIGHT_QUERY_KEY = "estudio-pit-preflight" as const;

export const PREFLIGHT_GAP_COPY: Record<string, string> = {
  universe_empty: "Sin dato todavía: el universo consultado está vacío.",
  t0_invalid: "La fecha DÍA-D solicitada no es válida.",
  t0_before_earliest_certifiable:
    "El DÍA-D solicitado es anterior a la fecha mínima certificable.",
  sector_missing:
    "Sin dato todavía: falta observación sectorial PIT con fecha ≤ DÍA-D.",
  sector_after_t0:
    "La observación sectorial disponible es posterior al DÍA-D solicitado.",
  sector_as_of_invalid: "La fecha de la observación sectorial no es válida.",
  sector_provenance_missing:
    "La observación sectorial no declara fuente y referencia verificables.",
  liquidity_missing:
    "Sin liquidez calculable: faltan al menos 20 sesiones válidas ≤ DÍA-D con precio y volumen.",
  currency_unknown: "Divisa del instrumento desconocida.",
  contract_currency_unknown: "Divisa del instrumento desconocida.",
  currency_mixed:
    "El universo mezcla divisas y no es simulable en un solo run.",
  fa_pit_missing:
    "Sin dato todavía: falta FA PIT v2 con availableAt oficial ≤ DÍA-D.",
  fa_distress:
    "FA en distress: el filtro fundamental veta compras nuevas (aviso).",
  source_not_available_for_market:
    "Sin dato todavía: fuente PIT oficial de sector no incorporada para este mercado.",
  fa_source_not_available_for_market:
    "Sin dato todavía: fuente FA PIT oficial no incorporada para este mercado.",
  pit_sector_missing_as_of_fallback:
    "Fallback sectorial declarado: se usa la última observación disponible y su fecha real es posterior al DÍA-D.",
  warmup_sessions_insufficient:
    "Aún no hay 60 sesiones válidas para completar el warmup del embudo.",
  liquidity_sessions_insufficient:
    "Aún no hay 20 sesiones válidas para calcular la liquidez ADV20.",
  estudio_list_missing:
    "Sin dato todavía: la lista ESTUDIO no existe en el catálogo.",
  estudio_list_empty: "Sin dato todavía: la lista ESTUDIO está vacía.",
  pit_instrument_missing:
    "Sin dato todavía: el instrumento no existe en el catálogo canónico.",
  instrument_missing:
    "Sin dato todavía: el instrumento no existe en el catálogo canónico.",
};

export function pitGapCopy(code: string): string {
  const text = code.trim();
  if (!text) return "";
  if (text.startsWith("currency_mixed:")) {
    return `El universo mezcla divisas (${text.slice("currency_mixed:".length)}) y no es simulable en un solo run.`;
  }
  if (text.startsWith("pit_instrument_missing")) {
    return (
      PREFLIGHT_GAP_COPY.pit_instrument_missing ??
      "Sin dato todavía: el instrumento no existe en el catálogo canónico."
    );
  }
  return PREFLIGHT_GAP_COPY[text] ?? text;
}

export function preflightRowMessages(
  row: PitPreflightInstrumentDto | null | undefined,
): string[] {
  if (!row) return [];
  const messages = (row.messages ?? [])
    .map((item) => item.trim())
    .filter(Boolean);
  if (messages.length > 0) return dedupe(messages);
  return dedupe((row.gaps ?? []).map(pitGapCopy).filter(Boolean));
}

export function preflightRowWarningMessages(
  row: PitPreflightInstrumentDto | null | undefined,
): string[] {
  if (!row) return [];
  const messages = (row.warningMessages ?? [])
    .map((item) => item.trim())
    .filter(Boolean);
  if (messages.length > 0) return dedupe(messages);
  return dedupe((row.warnings ?? []).map(pitGapCopy).filter(Boolean));
}

export function preflightBlockingMessages(
  preflight: PitPreflightResponseDto | null | undefined,
): string[] {
  if (!preflight) return [];
  const top = (preflight.gapMessages ?? [])
    .map((item) => item.trim())
    .filter(Boolean);
  if (top.length > 0) return dedupe(top);
  return dedupe((preflight.gaps ?? []).map(pitGapCopy).filter(Boolean));
}

export function preflightSummaryMessages(
  preflight: PitPreflightResponseDto | null | undefined,
): string[] {
  if (!preflight) return [];
  const out: string[] = [];
  for (const message of preflightBlockingMessages(preflight)) out.push(message);
  for (const row of preflight.instruments ?? []) {
    for (const message of preflightRowMessages(row)) out.push(message);
  }
  return dedupe(out);
}

export function primaryPreflightRow(
  preflight: PitPreflightResponseDto | null | undefined,
  input?: { symbol?: string | null; instrumentId?: string | null },
): PitPreflightInstrumentDto | null {
  const rows = preflight?.instruments ?? [];
  if (rows.length === 0) return null;
  const wantedId = input?.instrumentId?.trim().toLowerCase();
  const wantedSymbol = input?.symbol?.trim().toUpperCase();
  const match = rows.find(
    (row) =>
      (wantedId && row.instrumentId?.trim().toLowerCase() === wantedId) ||
      (wantedSymbol && row.symbol?.trim().toUpperCase() === wantedSymbol) ||
      (wantedSymbol && row.key?.trim().toUpperCase() === wantedSymbol),
  );
  return match ?? rows[0] ?? null;
}

export function earliestCertifiableDateOf(
  row: PitPreflightInstrumentDto | null | undefined,
): string | null {
  const raw = row?.earliestCertifiableDate?.trim();
  return raw && /^\d{4}-\d{2}-\d{2}$/.test(raw) ? raw : null;
}

export function clampToEarliest(
  date: string,
  earliest: string | null | undefined,
): string {
  if (!earliest) return date;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(earliest)) return date;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return earliest;
  return date < earliest ? earliest : date;
}

export function preflightIsBlocked(
  preflight: PitPreflightResponseDto | null | undefined,
): boolean {
  return Boolean(preflight && preflight.ok === false);
}

export function preflightBlockingCopy(
  preflight: PitPreflightResponseDto | null | undefined,
): string | null {
  if (!preflightIsBlocked(preflight)) return null;
  const messages = preflightSummaryMessages(preflight);
  if (messages.length === 0) {
    return "Sin dato todavía: el preflight PIT no está listo para lanzar.";
  }
  return messages.join(" ");
}

export function estudioPreflightBadge(
  preflight: PitPreflightResponseDto | null | undefined,
  option: { symbol: string; instrumentId?: string | null },
): { ready: boolean | null; label: string | null; reason: string | null } {
  if (!preflight) return { ready: null, label: null, reason: null };
  const row = primaryPreflightRow(preflight, {
    symbol: option.symbol,
    instrumentId: option.instrumentId,
  });
  if (!row) {
    return {
      ready: false,
      label: "Sin dato todavía",
      reason: "Sin dato todavía: el preflight PIT no incluyó este valor.",
    };
  }
  if ((row.gaps ?? []).length === 0) {
    const earliest = earliestCertifiableDateOf(row);
    return {
      ready: true,
      label: earliest ? `Listo PIT · desde ${earliest}` : "Listo PIT",
      reason: null,
    };
  }
  const reason = preflightRowMessages(row).join(" ");
  return {
    ready: false,
    label: "Sin dato todavía",
    reason: reason || "Sin dato todavía: preflight PIT incompleto.",
  };
}

function dedupe(values: string[]): string[] {
  return Array.from(new Set(values));
}

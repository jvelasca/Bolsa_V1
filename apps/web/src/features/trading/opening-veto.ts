/**
 * Veto de apertura (DS-03 / DS-05 / OR-4) → copy accionable en la UI.
 *
 * El backend responde ``403`` con ``{"code":"risk_veto","message":<copy ES>,
 * "reasons":[...]}``. ``ApiError`` conserva ``reasons``, así que aquí se decide
 * qué se muestra y si se puede ofrecer la acción que desbloquea el caso
 * («Adoptar estrategia TOP #1»).
 *
 * @see apps/api-python/src/bolsa_api/api/v1/opening_veto_copy.py
 * @see docs/adr/020-operating-mandate-tenure.md
 */

import type { InstrumentStrategyTopV1 } from "@bolsa/shared";
import { api, ApiError } from "@/lib/api";
import { setAdoption } from "@/features/platform/strategy-adoption";
import { pushMandateToServer } from "@/features/platform/operating-mandate-sync";

export type { OpeningVetoHint } from "@/features/trading/opening-veto-hints";
export { describeOpeningVeto } from "@/features/trading/opening-veto-hints";

const NO_OPEN_TENURE = "account_mandate:no_open_tenure";

export function openingVetoReasons(err: unknown): string[] | undefined {
  return err instanceof ApiError ? err.reasons : undefined;
}

export function isMissingMandateVeto(err: unknown): boolean {
  const reasons = openingVetoReasons(err);
  return Boolean(reasons?.some((r) => r.startsWith(NO_OPEN_TENURE)));
}

/** Slot #1 con estrategia del TOP (o el primero que tenga estrategia). */
export function topSlotForAdoption(
  top: InstrumentStrategyTopV1 | null | undefined,
) {
  if (!top?.slots?.length) return null;
  const byRank = top.slots.find((s) => s.rank === 1);
  const candidates = byRank ? [byRank, ...top.slots] : top.slots;
  return candidates.find((s) => Boolean(s.strategyDefinitionId)) ?? null;
}

export type AdoptTopResult =
  | { ok: true; label: string | null }
  | { ok: false; reason: string };

/**
 * Abre mandato con el Finalista TOP #1 del instrumento y **espera** el push a la
 * BD (el trade se re-evalúa contra PostgreSQL: sin push, el reintento vuelve a
 * vetar por falta de tenure).
 */
export async function adoptTopStrategy(opts: {
  instrumentId: string;
  accountId: string;
  timeframe?: string;
}): Promise<AdoptTopResult> {
  const { instrumentId, accountId } = opts;
  if (!instrumentId || !accountId) {
    return { ok: false, reason: "Selecciona una cuenta activa." };
  }
  let top: InstrumentStrategyTopV1 | null = null;
  try {
    const res = await api.getInstrumentStrategyTop(
      instrumentId,
      opts.timeframe ?? "1d",
    );
    top = res.data ?? null;
  } catch {
    return {
      ok: false,
      reason: "No se pudo leer el TOP del instrumento (¿API caída?).",
    };
  }
  const slot = topSlotForAdoption(top);
  if (!slot?.strategyDefinitionId) {
    return {
      ok: false,
      reason:
        "Este valor no tiene Finalista TOP #1 con estrategia. Ejecuta el Laboratorio y fija el slot antes de operar.",
    };
  }
  setAdoption({
    instrumentId,
    accountId,
    state: "adoptada",
    strategyDefinitionId: slot.strategyDefinitionId,
    strategyLabel: slot.label ?? null,
    timeframe: opts.timeframe ?? top?.timeframe ?? "1d",
    actor: "user",
    reason: "adopt",
    sourceTopId: top?.id ?? null,
    sourceTopVersion: top?.version ?? null,
    evidenceLevel:
      top?.evidenceLevel === "lab_validated" ||
      top?.evidenceLevel === "in_sample_only"
        ? top.evidenceLevel
        : null,
  });
  await pushMandateToServer(accountId);
  return { ok: true, label: slot.label ?? null };
}

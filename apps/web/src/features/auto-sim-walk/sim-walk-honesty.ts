/**
 * Honestidad Modo A / Modo B — Sim Walk (ADR-056).
 * Copy fijo: no se presenta el resultado simulado como el de la cuenta real.
 */

export const SIM_WALK_HONESTY_TITLE =
  "Modo A = retrospectiva (hindsight)" as const;

export const SIM_WALK_HONESTY_BODY =
  "Política y conjunto de estrategias congelados. Estresa cupos, pesos y vetos. No es el resultado real de la cuenta ni una prueba de calidad de selección." as const;

export const SIM_WALK_HONESTY_TITLE_B = "Modo B = walk-forward" as const;

export const SIM_WALK_HONESTY_BODY_B =
  "Política y un pool top-K de research_trials se reseleccionan semanalmente con datos ≤ D (competencia entre candidatos cuando N>1). El pool de membresía se fija en t0 (sesgo de selección del ledger; no se amplía mid-walk). El score LAB es trial_score in-sample PIT: no mide calidad de selección CPCV/OOS. Si el pool queda en N=1, es solo filtro de elegibilidad." as const;

export const SIM_WALK_MODE_B_SCORE_NOTE =
  "Modo B: pool LAB top-K fijado en t0 (membresía con sesgo de ledger) + score trial_score PIT in-sample ≠ CPCV/OOS. Walk y score comparten REFERENCE_COSTS. Con N=1 no hay competencia entre estrategias." as const;

export const SIM_WALK_LAB_POOL_SOURCE_LABEL = "Origen del pool LAB" as const;

export const SIM_WALK_LAB_POOL_FALLBACK_NOTE =
  "Sin competencia entre estrategias: pool N=1 (solo filtro de elegibilidad)." as const;

export const SIM_WALK_LAB_POOL_MULTI_NOTE =
  "Competencia entre candidatos del pool top-K (score LAB ≠ CPCV/OOS)." as const;

export const SIM_WALK_VIRTUAL_MONEY =
  "Dinero virtual: no utiliza dinero real ni envía órdenes al broker." as const;

export const SIM_WALK_WORKER_OFF =
  "El motor de simulación está apagado por defecto (DIA_D_SIM_RUN_WORKER_ENABLED=false). Un run en cola no avanza hasta que un operador lo encienda en local." as const;

export const SIM_WALK_MODE_A = "A" as const;
export const SIM_WALK_MODE_B = "B" as const;
export const SIM_WALK_HONESTY_LABEL = "hindsight" as const;
export const SIM_WALK_HONESTY_LABEL_B = "walk-forward" as const;

export type SimWalkMode = typeof SIM_WALK_MODE_A | typeof SIM_WALK_MODE_B;

export function honestyCopyForMode(mode: SimWalkMode): {
  title: string;
  body: string;
} {
  if (mode === SIM_WALK_MODE_B) {
    return {
      title: SIM_WALK_HONESTY_TITLE_B,
      body: SIM_WALK_HONESTY_BODY_B,
    };
  }
  return {
    title: SIM_WALK_HONESTY_TITLE,
    body: SIM_WALK_HONESTY_BODY,
  };
}

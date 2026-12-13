/**
 * Honestidad Modo A — Sim Walk S4 (ADR-056).
 * Copy fijo: no se presenta el resultado simulado como el de la cuenta real.
 */

export const SIM_WALK_HONESTY_TITLE =
  "Modo A = retrospectiva (hindsight)" as const;

export const SIM_WALK_HONESTY_BODY =
  "Política y conjunto de estrategias congelados. Estresa cupos, pesos y vetos. No es el resultado real de la cuenta ni una prueba de calidad de selección." as const;

export const SIM_WALK_VIRTUAL_MONEY =
  "Dinero virtual: no utiliza dinero real ni envía órdenes al broker." as const;

export const SIM_WALK_WORKER_OFF =
  "El motor de simulación está apagado por defecto (DIA_D_SIM_RUN_WORKER_ENABLED=false). Un run en cola no avanza hasta que un operador lo encienda en local." as const;

export const SIM_WALK_MODE_A = "A" as const;
export const SIM_WALK_HONESTY_LABEL = "hindsight" as const;

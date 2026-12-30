/**
 * Operativa AUTO — modo AUTO / «Modo AUTO» (cuenta).
 * Thaw BETA-D (ADR-023 Accepted 2026-08-25): UI seleccionable tras armado local.
 * Execute sigue detrás de `PAPER_D_EXECUTE=1` (opt-in; default off).
 * V1.33 A-β: paridad SEMI (TradePlan TRIGGERED + risk_signature); solo salta Confirm.
 * V1.42 F8: productiza posture — arm ≠ execute; mismos objetos SEMI.
 *
 * No confundir con Lista AUTO del Laboratorio (`list-auto-activity-store`).
 */

/** Flag de producto: pill AUTO habilitada tras thaw BETA-D. */
export const DEMO_BOOK_AUTO_UI_ENABLED = true;

/** Etiqueta si un build legacy desactiva el flag. */
export const DEMO_BOOK_AUTO_UNAVAILABLE_LABEL = "No disponible";

/** Tooltip de mesa — Modo AUTO condicionado. */
export const DEMO_BOOK_AUTO_TOOLTIP =
  "Modo AUTO: escribe «ACTIVAR AUTO» para armar esta cuenta. Arm ≠ execute: armado ≠ ejecución. Execute solo con PAPER_D_EXECUTE=1 y worker AUTO enabled. Kill switch para AUTO. ≠ broker real.";

/** Líneas de riesgo del panel. */
export const DEMO_BOOK_AUTO_RISK_LINES = [
  "Modo AUTO = mismos objetos que SEMI; omite firma humana (F8). No broker live · no sizing paralelo.",
  "Armado UI (frase ACTIVAR AUTO) obligatorio; execute solo con PAPER_D_EXECUTE=1 + Gate / kill switch.",
  "Con PAPER_D_EXECUTE=0: «AUTO armado · ejecución off». Aperturas: TradePlan TRIGGERED + risk_signature.",
] as const;

/** Pie del panel Config operativa. */
export const DEMO_BOOK_AUTO_FOOTER =
  "SEMI = Confirm humano. Modo AUTO = armar «ACTIVAR AUTO» en ESTA cuenta · armado ≠ ejecución · bandas € en servidor · kill switch para.";

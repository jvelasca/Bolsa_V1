/**
 * F8 — derive PAPER AUTO / SEMI posture from demo-book prefs + arm + kill-switch env.
 * Arm ≠ execute. «ejecutando en virtual» exige worker AUTO enabled + execute autorizado.
 */

import { buildPaperAutoPosture, type PaperAutoPostureV1 } from "@bolsa/shared";
import { loadAutoArm } from "@/features/trading/demo-book-auto-arm";
import {
  loadDemoBookPrefs,
  type DemoBookMode,
} from "@/features/trading/demo-book-prefs";

export function resolvePaperAutoPosture(input?: {
  bookMode?: DemoBookMode | null;
  autoArmed?: boolean | null;
  paperDExecuteEnv?: boolean | null;
  /** Kill switch efectivo: AUTO se detiene. */
  killOn?: boolean | null;
  /** Eco `GET /api/health` `auto_runtime.worker_enabled`. Ausente = OFF. */
  workerEnabled?: boolean | null;
}): PaperAutoPostureV1 {
  // Con `autoArmed`/`bookMode` explícitos (hook reactivo) NO se relee localStorage: la
  // lectura imperativa congelaría el valor y divergiría del estado real.
  const bookMode = input?.bookMode ?? loadDemoBookPrefs().mode;
  const autoArmed = input?.autoArmed ?? loadAutoArm().armed;
  const killOn = input?.killOn === true;
  const executeAuthorized =
    input?.paperDExecuteEnv === true &&
    input?.workerEnabled === true &&
    !killOn;
  return buildPaperAutoPosture({
    bookMode,
    autoArmed,
    paperDExecuteEnv: executeAuthorized,
  });
}

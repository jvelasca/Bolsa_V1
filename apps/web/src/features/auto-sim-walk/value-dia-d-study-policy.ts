/**
 * Política de estudio virtual para la simulación DÍA-D por valor.
 *
 * Se envía inline en `POST /api/dia-d-sim/runs` y queda congelada solo dentro
 * del run. No se guarda, promueve ni aplica a la política activa de la cuenta.
 */

export const STUDY_POLICY_SELECTION = "__estudio_virtual__" as const;

export type StudyPolicyProfileId = "estudio_20" | "estudio_concentrado";

export type StudyPolicyProfile = {
  id: StudyPolicyProfileId;
  label: string;
  description: string;
  overrides: Record<string, unknown>;
};

export const STUDY_POLICY_PROFILES: Record<
  StudyPolicyProfileId,
  StudyPolicyProfile
> = {
  estudio_20: {
    id: "estudio_20",
    label: "Estudio 20 (hasta 20.000 € por compra)",
    description:
      "Mantiene la política base con hasta 20.000 € por compra y un 20 % máximo por posición.",
    overrides: {
      enabled: true,
      buyNotionalMax: 20000,
      maxPositionPct: 20,
      maxSingleNamePct: 20,
      riskBudgetPct: 10,
      maxRiskPerTradePct: 2,
    },
  },
  estudio_concentrado: {
    id: "estudio_concentrado",
    label: "Estudio concentrado mono-valor (hasta 100.000 €)",
    description:
      "Perfil de estudio para simular un único valor sin el tope de 5.000 € por compra: hasta 95 % por posición (deja margen para comisión, spread y slippage) y una sola posición abierta.",
    overrides: {
      enabled: true,
      buyNotionalMax: 100000,
      maxPositionPct: 95,
      maxSingleNamePct: 95,
      riskBudgetPct: 10,
      maxRiskPerTradePct: 10,
      maxOpenPositions: 1,
      targetPositions: 1,
      minNamesTarget: 1,
      maxSectorExposurePct: 95,
      maxCorrelationClusterExposurePct: 95,
      cashReserveMin: 0,
    },
  },
};

export const DEFAULT_STUDY_POLICY_PROFILE: StudyPolicyProfileId =
  "estudio_concentrado";

const SERVER_MANAGED_POLICY_KEYS = new Set([
  "accountId",
  "isDefault",
  "version",
  "armedAt",
  "updatedAt",
  "actor",
  "id",
  "createdAt",
  "name",
  "notes",
]);

export function isVirtualStudySelection(value: string): boolean {
  return value === STUDY_POLICY_SELECTION;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  return value as Record<string, unknown>;
}

/**
 * Lee `enabled` de una política activa (`{ enabled }`) o de una fila de
 * política guardada (`{ payload: { enabled } }`). Devuelve `null` si no consta.
 */
export function policyEnabledOf(raw: unknown): boolean | null {
  const record = asRecord(raw);
  if (!record) return null;
  if (typeof record.enabled === "boolean") return record.enabled;
  const payload = asRecord(record.payload);
  if (payload && typeof payload.enabled === "boolean") {
    return payload.enabled;
  }
  return null;
}

/**
 * Construye la política inline del run de estudio a partir de la política base
 * (activa o guardada), eliminando metadatos gestionados por servidor y
 * aplicando los knobs del perfil elegido con `enabled=true`.
 */
export function buildVirtualStudyPolicy(
  basePolicy: unknown,
  profileId: StudyPolicyProfileId = DEFAULT_STUDY_POLICY_PROFILE,
): Record<string, unknown> {
  const record = asRecord(basePolicy);
  const nestedPayload = asRecord(record?.payload);
  const source =
    record?.enabled !== undefined ? record : (nestedPayload ?? record);
  const base: Record<string, unknown> = {};
  if (source) {
    for (const [key, value] of Object.entries(source)) {
      if (SERVER_MANAGED_POLICY_KEYS.has(key)) continue;
      if (key === "payload") continue;
      base[key] = value;
    }
  }
  const profile = STUDY_POLICY_PROFILES[profileId];
  return {
    ...base,
    ...profile.overrides,
    enabled: true,
  };
}

/**
 * Detecta el caso típico de 0 operaciones: el run congeló una política con
 * `enabled=false` y por tanto el motor bloquea todas las compras.
 */
export function isPolicyDisabledZeroFills(
  policyIdentity: unknown,
  totalFills: number,
): boolean {
  if (totalFills > 0) return false;
  const identity = asRecord(policyIdentity);
  if (!identity) return false;
  const knobs = asRecord(identity.knobs);
  const enabled = policyEnabledOf(knobs ?? identity);
  return enabled === false;
}

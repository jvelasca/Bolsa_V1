/**
 * Motivos del veto de apertura (DS-03 / DS-05 / OR-4) → copy accionable.
 *
 * Módulo PURO (sin imports de `@/lib/api` ni de adopción): lo consumen tanto el
 * diálogo de orden (a partir del ``403``) como el monitor de órdenes pendientes
 * (a partir de ``reasons`` en el ``200`` del fill). Sin esta separación, importar
 * el mapeo desde el monitor arrastraba el cliente HTTP y la adopción al resolver
 * del fill, que debe poder probarse aislado.
 *
 * @see apps/api-python/src/bolsa_api/api/v1/opening_veto_copy.py
 * @see docs/adr/020-operating-mandate-tenure.md
 */

export type OpeningVetoHint = {
  /** Título corto para el banner de error. */
  title: string;
  /** Qué hacer, en imperativo y con el sitio concreto de la app. */
  action: string;
  /** ¿La acción que lo arregla es adoptar una estrategia? */
  canAdopt: boolean;
};

const NO_OPEN_TENURE = "account_mandate:no_open_tenure";

/** Copy por prefijo del motivo. El primero que casa gana. */
const HINTS: ReadonlyArray<[prefix: string, hint: OpeningVetoHint]> = [
  [
    NO_OPEN_TENURE,
    {
      title: "Falta mandato abierto para este valor",
      action:
        "Una apertura necesita que el valor tenga una estrategia adoptada (mandato). Adóptala y reintenta: la orden se volverá a enviar con el mandato en vigor.",
      canAdopt: true,
    },
  ],
  [
    "account_mandate:unavailable",
    {
      title: "No se pudo comprobar el mandato",
      action:
        "Reintenta en unos segundos; si persiste, revisa la conexión con la API.",
      canAdopt: false,
    },
  ],
  [
    "reconciliation:lifecycle_lag",
    {
      title: "Lifecycle aún aplicando el último fill",
      action:
        "Espera unos segundos y reintenta: el outbox está drenando el evento de la posición.",
      canAdopt: false,
    },
  ],
  [
    "reconciliation:lifecycle_drift",
    {
      title: "PositionState y lifecycle no cuadran",
      action:
        "La cuenta está bloqueada hasta reconciliar. Abre Integridad → lifecycle y resuelve el drift antes de abrir posiciones.",
      canAdopt: false,
    },
  ],
  [
    "reconciliation:lifecycle_blocked",
    {
      title: "Eventos de lifecycle bloqueados",
      action:
        "Hay filas muertas en el outbox. Reintenta desde Integridad antes de abrir.",
      canAdopt: false,
    },
  ],
  [
    "reconciliation:portfolio_drift",
    {
      title: "Cartera y ledger no cuadran",
      action: "Reconcilia la cartera (Integridad) antes de abrir posiciones.",
      canAdopt: false,
    },
  ],
  [
    "reconciliation:live_unavailable",
    {
      title: "Ledger LIVE no disponible",
      action: "Revisa la conexión con el bróker real o vuelve a modo papel.",
      canAdopt: false,
    },
  ],
  [
    "reconciliation:live_drift",
    {
      title: "Ledger LIVE descuadrado",
      action: "Reconcilia contra el bróker real antes de abrir.",
      canAdopt: false,
    },
  ],
  [
    "incident:unresolved",
    {
      title: "Incidente operativo abierto",
      action: "Resuélvelo en Incidentes y reintenta.",
      canAdopt: false,
    },
  ],
  [
    "data_freshness:",
    {
      title: "Datos del valor obsoletos",
      action: "Sincroniza el instrumento (botón Sincronizar) y reintenta.",
      canAdopt: false,
    },
  ],
  [
    "kill_switch",
    {
      title: "Kill switch activo",
      action: "Desactiva el kill switch de riesgo si procede y reintenta.",
      canAdopt: false,
    },
  ],
];

export function describeOpeningVeto(
  reasons: string[] | undefined,
): OpeningVetoHint | null {
  for (const reason of reasons ?? []) {
    const lowered = reason.toLowerCase();
    const hit = HINTS.find(([prefix]) => lowered.startsWith(prefix));
    if (hit) return hit[1];
  }
  if (!reasons?.length) return null;
  return {
    title: "La apertura no pasa el gate de riesgo",
    action: `Motivo: ${reasons.join(", ")}.`,
    canAdopt: false,
  };
}

/**
 * Claves de caché que la realimentación DÍA-D por valor puede cambiar.
 *
 * Un run certificable puede sustituir la Finalista #1, invalidar el dictamen de
 * hoy, tocar pesos/congelados de la operativa virtual y registrarse en el diario.
 * Por eso se invalidan todas al completar el run y al volver a Mercado.
 */

import type { QueryClient } from "@tanstack/react-query";

export const LATEST_VALUE_DIA_D_FEEDBACK_QUERY_KEY =
  "dia-d-value-feedback-latest" as const;

export const DIA_D_DECISION_QUERY_KEYS: readonly (readonly unknown[])[] = [
  ["instrument-daily-opinions"],
  ["instrument-strategy-top"],
  ["portfolio-auto-feedback"],
  ["portfolio-auto-feedback-state"],
  [LATEST_VALUE_DIA_D_FEEDBACK_QUERY_KEY],
];

export async function invalidateDiaDDecisionQueries(
  queryClient: QueryClient,
): Promise<void> {
  await Promise.all(
    DIA_D_DECISION_QUERY_KEYS.map((queryKey) =>
      queryClient.invalidateQueries({ queryKey }),
    ),
  );
}

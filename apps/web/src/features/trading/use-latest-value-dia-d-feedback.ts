/**
 * Último feedback DÍA-D por valor para el resumen visible en DECISIÓN.
 */

import { useQuery } from "@tanstack/react-query";

import { LATEST_VALUE_DIA_D_FEEDBACK_QUERY_KEY } from "@/features/auto-sim-walk/dia-d-feedback-cache";
import { api } from "@/lib/api";

export function useLatestValueDiaDFeedback({
  instrumentId,
  symbol,
  accountId,
  enabled = true,
}: {
  instrumentId?: string | null;
  symbol?: string | null;
  accountId?: string | null;
  enabled?: boolean;
}) {
  const normalizedInstrumentId = instrumentId?.trim() || null;
  const normalizedSymbol = symbol?.trim().toUpperCase() || null;
  const normalizedAccountId = accountId?.trim() || null;
  return useQuery({
    queryKey: [
      LATEST_VALUE_DIA_D_FEEDBACK_QUERY_KEY,
      normalizedAccountId,
      normalizedInstrumentId,
      normalizedSymbol,
    ],
    queryFn: () =>
      api.getLatestValueDiaDFeedback({
        instrumentId: normalizedInstrumentId,
        symbol: normalizedSymbol,
        accountId: normalizedAccountId,
      }),
    enabled:
      enabled &&
      Boolean(normalizedAccountId) &&
      Boolean(normalizedInstrumentId || normalizedSymbol),
    staleTime: 15_000,
    retry: false,
  });
}

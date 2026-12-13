/**
 * DÍA-D walker calendario — hooks read-only (T0→Di, mercado + libro AUTO).
 */

import { useQuery } from "@tanstack/react-query";
import type { DiaDWalkListV1, DiaDWalkStepV1 } from "@bolsa/shared";
import { api } from "@/lib/api";
import { useActiveAccount } from "@/features/accounts/use-active-account";

type RawList = Awaited<ReturnType<typeof api.getAutoDiaDWalkDays>>;
type RawStep = Awaited<ReturnType<typeof api.getAutoDiaDWalkStep>>;

function toList(raw: RawList): DiaDWalkListV1 {
  return {
    readOnly: raw.readOnly ?? true,
    schemaVersion: raw.schemaVersion ?? "dia-d-walk-v1",
    t0: raw.t0 ?? null,
    toDay: raw.toDay ?? null,
    days: raw.days ?? [],
    watch: raw.watch ?? [],
    notes: raw.notes ?? [],
  };
}

function toStep(raw: RawStep): DiaDWalkStepV1 {
  const planned = (raw.planned ?? {}) as Record<string, unknown>;
  const market = (raw.market ?? {}) as Record<string, unknown>;
  const book = (raw.book ?? {}) as Record<string, unknown>;
  const historical = (book["historical"] ?? {}) as Record<string, unknown>;
  const counterfactual = (book["counterfactual"] ?? {}) as Record<
    string,
    unknown
  >;
  return {
    available: raw.available,
    readOnly: raw.readOnly ?? true,
    schemaVersion: raw.schemaVersion ?? "dia-d-walk-v1",
    t0: raw.t0,
    cursor: raw.cursor,
    toDay: raw.toDay ?? null,
    index: raw.index ?? null,
    label: raw.label ?? null,
    prevDay: raw.prevDay ?? null,
    nextDay: raw.nextDay ?? null,
    days: raw.days ?? [],
    watch: raw.watch ?? [],
    planned: {
      available: Boolean(planned["available"]),
      source: (planned["source"] as string | null) ?? null,
      verdict: (planned["verdict"] as string | null) ?? null,
      match: typeof planned["match"] === "number" ? planned["match"] : null,
      divergent:
        typeof planned["divergent"] === "number" ? planned["divergent"] : null,
      notMeasured:
        typeof planned["notMeasured"] === "number"
          ? planned["notMeasured"]
          : null,
      steps: Array.isArray(planned["steps"])
        ? (planned["steps"] as DiaDWalkStepV1["planned"]["steps"])
        : [],
      reason: (planned["reason"] as string | null) ?? null,
    },
    market: {
      available: Boolean(market["available"]),
      dayReturnPct:
        typeof market["dayReturnPct"] === "number"
          ? market["dayReturnPct"]
          : null,
      cumulativeBuyHoldPct:
        typeof market["cumulativeBuyHoldPct"] === "number"
          ? market["cumulativeBuyHoldPct"]
          : null,
      symbols: Array.isArray(market["symbols"])
        ? (market["symbols"] as DiaDWalkStepV1["market"]["symbols"])
        : [],
      symbolsMeasured:
        typeof market["symbolsMeasured"] === "number"
          ? market["symbolsMeasured"]
          : 0,
      reason: (market["reason"] as string | null) ?? null,
    },
    book: {
      historical: {
        available: Boolean(historical["available"]),
        fillsCount:
          typeof historical["fillsCount"] === "number"
            ? historical["fillsCount"]
            : null,
        dayPnl:
          typeof historical["dayPnl"] === "number"
            ? historical["dayPnl"]
            : null,
        cumulativePnl:
          typeof historical["cumulativePnl"] === "number"
            ? historical["cumulativePnl"]
            : null,
        fills: Array.isArray(historical["fills"])
          ? (historical[
              "fills"
            ] as DiaDWalkStepV1["book"]["historical"]["fills"])
          : [],
        reason: (historical["reason"] as string | null) ?? null,
      },
      counterfactual: {
        available: Boolean(counterfactual["available"]),
        kind: String(counterfactual["kind"] ?? "buy_hold_from_t0"),
        dayReturnPct:
          typeof counterfactual["dayReturnPct"] === "number"
            ? counterfactual["dayReturnPct"]
            : null,
        cumulativeReturnPct:
          typeof counterfactual["cumulativeReturnPct"] === "number"
            ? counterfactual["cumulativeReturnPct"]
            : null,
        symbolsMeasured:
          typeof counterfactual["symbolsMeasured"] === "number"
            ? counterfactual["symbolsMeasured"]
            : null,
        reason: (counterfactual["reason"] as string | null) ?? null,
      },
    },
    limits: raw.limits ?? [],
    notes: raw.notes ?? [],
  };
}

export function useAutoDiaDWalkDays(t0: string | null, symbols?: string) {
  const { effectiveAccountId } = useActiveAccount();
  return useQuery({
    queryKey: ["auto-dia-d-walk-days", effectiveAccountId, t0, symbols ?? ""],
    queryFn: async () =>
      toList(
        await api.getAutoDiaDWalkDays({
          t0: t0 || undefined,
          symbols: symbols || undefined,
        }),
      ),
    enabled: Boolean(effectiveAccountId),
  });
}

export function useAutoDiaDWalkStep(
  t0: string | null,
  cursor: string | null,
  symbols?: string,
) {
  const { effectiveAccountId } = useActiveAccount();
  return useQuery({
    queryKey: [
      "auto-dia-d-walk-step",
      effectiveAccountId,
      t0,
      cursor,
      symbols ?? "",
    ],
    queryFn: async () =>
      toStep(
        await api.getAutoDiaDWalkStep({
          t0: t0!,
          cursor: cursor!,
          symbols: symbols || undefined,
        }),
      ),
    enabled: Boolean(effectiveAccountId && t0 && cursor),
  });
}

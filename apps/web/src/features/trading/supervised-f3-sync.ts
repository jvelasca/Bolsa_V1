/**
 * Sync SEMI Confirm F3 cola ↔ PostgreSQL.
 * sessionStorage = cache; BD = SoT multi-dispositivo / multi-cuenta.
 *
 * @see docs/engineering/semi-demo-book-impl-slice1-2026-08-03.md
 */

import { api } from "@/lib/api";
import { getActiveAccountId } from "@/stores/active-account-store";
import {
  type SupervisedQueueItem,
  useSupervisedF3QueueStore,
} from "@/stores/supervised-f3-queue-store";

let syncTimer: number | null = null;
let pushWired = false;
let hydrating = false;
let boundAccountId: string | null = null;
let hydrateGeneration = 0;

function cancelScheduledPush(): void {
  if (syncTimer) {
    clearTimeout(syncTimer);
    syncTimer = null;
  }
}

function asItems(raw: unknown): SupervisedQueueItem[] {
  if (!Array.isArray(raw)) return [];
  return raw.filter(
    (x): x is SupervisedQueueItem =>
      !!x &&
      typeof x === "object" &&
      typeof (x as SupervisedQueueItem).id === "string" &&
      !!(x as SupervisedQueueItem).payload &&
      typeof (x as SupervisedQueueItem).payload === "object",
  );
}

/**
 * P2.8: serialización tipada → DTO de wire sin scattered `as unknown as`.
 * P2.6 (R-2): `SupervisedQueueItem` y `SupervisedF3QueueItemDto` son ahora el
 * mismo tipo compartido (hogar canónico en @bolsa/shared), por lo que la
 * asignación de `payload` es directa, sin cast. El wire sigue siendo un blob
 * JSON opaco round-trip del BE: tipar no cambia el valor serializado.
 */
function toF3ItemDto(item: SupervisedQueueItem) {
  return {
    id: item.id,
    enqueuedAt: item.enqueuedAt,
    scanId: item.scanId,
    symbol: item.symbol,
    origin: item.origin,
    payload: item.payload,
  };
}

function localBundle() {
  const s = useSupervisedF3QueueStore.getState();
  return {
    items: s.items.map(toF3ItemDto),
    activeId: s.activeId,
  };
}

function applyServerBundle(
  accountId: string,
  rawItems: unknown,
  rawActiveId: unknown,
): void {
  if (boundAccountId && boundAccountId !== accountId) return;
  const items = asItems(rawItems);
  const activeId =
    typeof rawActiveId === "string" && items.some((i) => i.id === rawActiveId)
      ? rawActiveId
      : (items[0]?.id ?? null);
  useSupervisedF3QueueStore.setState({ items, activeId });
}

/** Pull BD → store (BD gana). No escribe la cola de otra cuenta. */
export async function hydrateSupervisedF3FromServer(
  accountId: string,
): Promise<void> {
  if (!accountId) return;
  if (!boundAccountId) boundAccountId = accountId;
  const gen = hydrateGeneration;
  hydrating = true;
  try {
    const res = await api.getAccountSupervisedF3(accountId);
    if (gen !== hydrateGeneration || boundAccountId !== accountId) return;
    applyServerBundle(accountId, res.data.items, res.data.activeId);
  } catch {
    // Offline / API down: la cola en memoria ya se vació al conmutar.
  } finally {
    if (gen === hydrateGeneration) hydrating = false;
  }
}

export async function pushSupervisedF3ToServer(
  accountId: string,
): Promise<void> {
  if (!accountId || hydrating) return;
  if (boundAccountId && boundAccountId !== accountId) return;
  if (getActiveAccountId() && getActiveAccountId() !== accountId) return;
  try {
    await api.syncAccountSupervisedF3(accountId, localBundle());
  } catch {
    // Retry on next write / hydrate.
  }
}

export function scheduleSupervisedF3Push(accountId?: string | null): void {
  if (hydrating) return;
  const id = accountId ?? getActiveAccountId();
  if (!id) return;
  if (boundAccountId && boundAccountId !== id) return;
  const gen = hydrateGeneration;
  cancelScheduledPush();
  syncTimer = window.setTimeout(() => {
    syncTimer = null;
    if (gen !== hydrateGeneration || hydrating) return;
    if (boundAccountId && boundAccountId !== id) return;
    void pushSupervisedF3ToServer(id);
  }, 450);
}

/**
 * BD es SoT. Al conmutar se vacía la cola local y no se empuja la de la
 * cuenta anterior a la nueva.
 */
export async function ensureSupervisedF3Hydrated(
  accountId: string,
): Promise<void> {
  if (!accountId) return;
  const gen = ++hydrateGeneration;
  hydrating = true;
  boundAccountId = accountId;
  cancelScheduledPush();
  useSupervisedF3QueueStore.setState({ items: [], activeId: null });
  try {
    const res = await api.getAccountSupervisedF3(accountId);
    if (gen !== hydrateGeneration) return;
    applyServerBundle(accountId, res.data.items, res.data.activeId);
  } catch {
    // Offline: la cola queda vacía hasta el siguiente hydrate.
  } finally {
    if (gen === hydrateGeneration) hydrating = false;
  }
}

export function wireSupervisedF3PushSubscriptions(): void {
  if (pushWired || typeof window === "undefined") return;
  pushWired = true;
  useSupervisedF3QueueStore.subscribe(() => {
    scheduleSupervisedF3Push();
  });
}

/** Test helper: reset module flags. */
export function _resetSupervisedF3SyncForTests(): void {
  cancelScheduledPush();
  pushWired = false;
  hydrating = false;
  boundAccountId = null;
  hydrateGeneration = 0;
}

/**
 * Enlace del libro operativo a la cuenta activa.
 * Tests sin bind siguen usando localStorage global (legado).
 */

import {
  defaultOperatingBook,
  normalizeOperatingBook,
  type OperatingBookV1,
} from "@bolsa/shared";
import { api } from "@/lib/api";

export const OPERATING_BOOK_BIND_EVENT = "bolsa-operating-book-bind";

type BoundState = {
  accountId: string;
  book: OperatingBookV1;
};

let bound: BoundState | null = null;
const persistTimers = new Map<string, number>();

function emit(): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(OPERATING_BOOK_BIND_EVENT));
}

export function getBoundOperatingAccountId(): string | null {
  return bound?.accountId ?? null;
}

export function getBoundOperatingBook(): OperatingBookV1 | null {
  return bound?.book ?? null;
}

export function bindOperatingBook(
  accountId: string,
  book: OperatingBookV1,
): void {
  bound = { accountId, book: normalizeOperatingBook(book) };
  emit();
}

export function unbindOperatingBook(): void {
  bound = null;
  emit();
}

export function patchBoundOperatingBook(
  patch: Partial<OperatingBookV1>,
): OperatingBookV1 | null {
  if (!bound) return null;
  const next = normalizeOperatingBook({ ...bound.book, ...patch });
  bound = { accountId: bound.accountId, book: next };
  emit();
  schedulePersist(bound.accountId, next);
  return next;
}

function schedulePersist(accountId: string, book: OperatingBookV1): void {
  if (typeof window === "undefined") return;
  const prev = persistTimers.get(accountId);
  if (prev) window.clearTimeout(prev);
  const timer = window.setTimeout(() => {
    persistTimers.delete(accountId);
    void api.patchAccountOperatingBook(accountId, book).catch(() => {
      // Offline: el bind local sigue; el próximo PATCH reintenta.
    });
  }, 200);
  persistTimers.set(accountId, timer);
}

export async function persistOperatingBookNow(
  accountId: string,
  book: OperatingBookV1,
): Promise<OperatingBookV1> {
  const saved = await api.patchAccountOperatingBook(
    accountId,
    normalizeOperatingBook(book),
  );
  if (bound?.accountId === accountId) {
    bound = { accountId, book: normalizeOperatingBook(saved.operatingBook) };
    emit();
  }
  return normalizeOperatingBook(saved.operatingBook);
}

export function operatingBookFromLegacyLocalStorage(): OperatingBookV1 {
  const d = defaultOperatingBook();
  try {
    const raw = localStorage.getItem("bolsa-demo-book-prefs-v1");
    const armRaw = localStorage.getItem("bolsa-demo-book-auto-arm-v1");
    const prefs = raw ? (JSON.parse(raw) as Record<string, unknown>) : {};
    const arm = armRaw ? (JSON.parse(armRaw) as { armed?: boolean }) : {};
    return normalizeOperatingBook({
      mode: prefs.mode,
      autoArmed: arm.armed === true,
      autoArmedAt:
        typeof (arm as { armedAt?: unknown }).armedAt === "string"
          ? (arm as { armedAt: string }).armedAt
          : null,
      maxOpenPositions: prefs.maxOpenPositions,
      defaultSizePctOfCash: prefs.defaultSizePctOfCash,
      countryPrefer: prefs.countryPrefer,
    });
  } catch {
    return d;
  }
}

export function subscribeOperatingBookBind(listener: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  window.addEventListener(OPERATING_BOOK_BIND_EVENT, listener);
  return () => window.removeEventListener(OPERATING_BOOK_BIND_EVENT, listener);
}

/**
 * Hidrata el libro operativo de la cuenta activa desde el servidor.
 * Si aún no está persistido, migra el localStorage legado una sola vez.
 */

import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useActiveAccount } from "@/features/accounts/use-active-account";
import {
  bindOperatingBook,
  operatingBookFromLegacyLocalStorage,
  persistOperatingBookNow,
  unbindOperatingBook,
} from "@/features/trading/operating-book-bind";
import { api } from "@/lib/api";

export function OperatingBookHost() {
  const { account, effectiveAccountId } = useActiveAccount();
  const qc = useQueryClient();

  useEffect(() => {
    if (!effectiveAccountId || !account) {
      unbindOperatingBook();
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        if (account.operatingBook) {
          if (!cancelled) bindOperatingBook(account.id, account.operatingBook);
          return;
        }
        const remote = await api.getAccountOperatingBook(account.id);
        if (cancelled) return;
        if (remote.persisted) {
          bindOperatingBook(account.id, remote.operatingBook);
          return;
        }
        const migrated = operatingBookFromLegacyLocalStorage();
        bindOperatingBook(account.id, migrated);
        await persistOperatingBookNow(account.id, migrated);
        void qc.invalidateQueries({ queryKey: ["accounts"] });
      } catch {
        if (!cancelled) {
          bindOperatingBook(
            account.id,
            account.operatingBook ?? operatingBookFromLegacyLocalStorage(),
          );
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [account, effectiveAccountId, qc]);

  return null;
}

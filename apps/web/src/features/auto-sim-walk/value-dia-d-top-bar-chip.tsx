/**
 * Chip «VIAJE EN EL TIEMPO» de la barra superior: visible mientras hay una
 * simulación DÍA-D por valor abierta, para que la fecha simulada nunca se
 * confunda con la de hoy aunque el banner quede fuera de vista.
 */
import { History } from "lucide-react";
import { Link } from "react-router-dom";

import { valueDiaDSimHref } from "@/features/auto/auto-nav";
import { useValueDiaDSessionStore } from "@/stores/value-dia-d-session-store";

function formatEs(iso: string | null): string {
  if (!iso || !/^\d{4}-\d{2}-\d{2}/.test(iso)) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${y}`;
}

export function ValueDiaDTopBarChip() {
  const session = useValueDiaDSessionStore((s) => s.session);
  if (!session) return null;
  const simulated = session.cursorDay ?? session.diaD;
  return (
    <Link
      to={valueDiaDSimHref({ symbol: session.symbol, diaD: session.diaD })}
      className="flex items-center gap-1 rounded-md border border-red-600 bg-red-600 px-2 py-1 text-[11px] font-bold uppercase tracking-wide text-white shadow-sm hover:bg-red-700"
      title={`Viaje en el tiempo: ${session.symbol} · fecha simulada ${formatEs(simulated)} · hoy real ${formatEs(session.today)}`}
      data-testid="value-dia-d-top-bar-chip"
      data-simulated-day={simulated}
    >
      <History className="h-3.5 w-3.5 shrink-0" aria-hidden />
      <span className="hidden md:inline">Viaje en el tiempo</span>
      <span className="font-mono normal-case">
        {session.symbol} · {formatEs(simulated)}
      </span>
    </Link>
  );
}

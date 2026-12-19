/**
 * Acceso directo al viaje en el tiempo DÍA-D del valor activo del gráfico.
 *
 * Es un enlace de navegación (no una orden ni dinero real): abre `/auto/simular-valor`
 * con el símbolo e instrumentId ya resueltos y origen `mercado`.
 */

import { History } from "lucide-react";
import { Link } from "react-router-dom";

import { valueDiaDSimHref } from "@/features/auto/auto-nav";
import { cn } from "@/lib/utils";

export function ChartDiaDLink({
  symbol,
  instrumentId,
  className,
}: {
  symbol: string;
  instrumentId?: string | null;
  className?: string;
}) {
  const normalized = symbol.trim().toUpperCase();
  if (!normalized) return null;
  const label = `Abrir viaje en el tiempo DÍA-D de ${normalized} (dinero virtual)`;
  return (
    <Link
      to={valueDiaDSimHref({
        symbol: normalized,
        instrumentId,
        from: "mercado",
      })}
      title={label}
      aria-label={label}
      data-testid="chart-dia-d-link"
      data-symbol={normalized}
      className={cn(
        "inline-flex h-[1.375rem] shrink-0 items-center gap-1 rounded border border-red-600/60 bg-red-600/10 px-1.5 text-[11px] font-semibold leading-none text-red-700 transition-colors hover:bg-red-600/20 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring dark:text-red-300",
        className,
      )}
    >
      <History className="h-3.5 w-3.5 shrink-0" aria-hidden />
      <span>DÍA-D</span>
    </Link>
  );
}

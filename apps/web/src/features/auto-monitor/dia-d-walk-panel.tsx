/**
 * DÍA-D walker calendario T0→Di — contraste planificado vs realidad C
 * (mercado OHLCV/B&H + libro AUTO histórico vs contrafactual).
 */

import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, RefreshCw } from "lucide-react";
import type { DiaDWalkStepV1 } from "@bolsa/shared";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  useAutoDiaDWalkDays,
  useAutoDiaDWalkStep,
} from "@/features/auto-monitor/use-dia-d-walk";

function formatPct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${Math.round(value * 100) / 100} %`;
}

function formatMoney(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${(Math.round(value * 100) / 100).toLocaleString("es-ES")} €`;
}

function Gap({ reason }: { reason: string | null | undefined }) {
  return (
    <span className="text-muted-foreground" title={reason ?? undefined}>
      —{reason ? ` (${reason})` : ""}
    </span>
  );
}

function PlannedColumn({ step }: { step: DiaDWalkStepV1 }) {
  const planned = step.planned;
  if (!planned.available) {
    return (
      <div data-testid="dia-d-walk-planned">
        <h3 className="text-sm font-semibold">Planificado</h3>
        <p className="mt-2 text-sm text-muted-foreground">
          Sin artefacto DÍA-D AUTO este día
          {planned.reason ? ` · ${planned.reason}` : ""}.
        </p>
      </div>
    );
  }
  return (
    <div data-testid="dia-d-walk-planned">
      <h3 className="text-sm font-semibold">Planificado</h3>
      <p className="mt-1 text-xs text-muted-foreground">
        Fuente: {planned.source ?? "—"} · veredicto{" "}
        <span className="font-mono text-foreground">
          {planned.verdict ?? "—"}
        </span>
      </p>
      <dl className="mt-2 grid grid-cols-3 gap-2 text-xs">
        <div>
          <dt className="text-muted-foreground">MATCH</dt>
          <dd className="font-mono">{planned.match ?? "—"}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">DIVERGENT</dt>
          <dd className="font-mono">{planned.divergent ?? "—"}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">NO MEDIDO</dt>
          <dd className="font-mono">{planned.notMeasured ?? "—"}</dd>
        </div>
      </dl>
      {planned.steps.length > 0 ? (
        <ul className="mt-3 space-y-1 text-xs">
          {planned.steps.map((row) => (
            <li
              key={row.step}
              className="flex justify-between gap-2 border-t border-border/50 py-1"
            >
              <span>{row.step}</span>
              <span className="font-mono text-muted-foreground">
                {row.verdict}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function MarketColumn({ step }: { step: DiaDWalkStepV1 }) {
  const market = step.market;
  return (
    <div data-testid="dia-d-walk-market">
      <h3 className="text-sm font-semibold">Mercado</h3>
      <p className="mt-1 text-xs text-muted-foreground">
        OHLCV / buy&amp;hold del watch desde T0
      </p>
      {!market.available ? (
        <p className="mt-2 text-sm">
          <Gap reason={market.reason} />
        </p>
      ) : (
        <>
          <dl className="mt-2 grid grid-cols-2 gap-2 text-xs">
            <div>
              <dt className="text-muted-foreground">Retorno día</dt>
              <dd className="font-mono">{formatPct(market.dayReturnPct)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">B&amp;H acumulado</dt>
              <dd className="font-mono">
                {formatPct(market.cumulativeBuyHoldPct)}
              </dd>
            </div>
          </dl>
          {market.symbols.length > 0 ? (
            <table className="mt-3 w-full text-left text-xs">
              <thead>
                <tr className="text-muted-foreground">
                  <th className="py-1 pr-2 font-medium">Símbolo</th>
                  <th className="py-1 pr-2 font-medium text-right">Close</th>
                  <th className="py-1 font-medium text-right">Δ día</th>
                </tr>
              </thead>
              <tbody>
                {market.symbols.map((row) => (
                  <tr key={row.symbol} className="border-t border-border/50">
                    <td className="py-1 pr-2">{row.symbol}</td>
                    <td className="py-1 pr-2 text-right font-mono">
                      {row.close ?? "—"}
                    </td>
                    <td className="py-1 text-right font-mono">
                      {formatPct(row.dayReturnPct)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </>
      )}
    </div>
  );
}

function BookColumn({ step }: { step: DiaDWalkStepV1 }) {
  const { historical, counterfactual } = step.book;
  return (
    <div data-testid="dia-d-walk-book">
      <h3 className="text-sm font-semibold">Libro AUTO</h3>
      <p className="mt-1 text-xs text-muted-foreground">
        Histórico durable vs contrafactual B&amp;H desde T0
      </p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <div data-testid="dia-d-walk-book-historical">
          <h4 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Histórico
          </h4>
          {!historical.available ? (
            <p className="mt-1 text-sm">
              <Gap reason={historical.reason} />
            </p>
          ) : (
            <dl className="mt-1 space-y-1 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Fills del día</dt>
                <dd className="font-mono">{historical.fillsCount ?? "—"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">P&amp;L día</dt>
                <dd className="font-mono">{formatMoney(historical.dayPnl)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">P&amp;L acum. T0</dt>
                <dd className="font-mono">
                  {formatMoney(historical.cumulativePnl)}
                </dd>
              </div>
            </dl>
          )}
        </div>
        <div data-testid="dia-d-walk-book-counterfactual">
          <h4 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Contrafactual
          </h4>
          {!counterfactual.available ? (
            <p className="mt-1 text-sm">
              <Gap reason={counterfactual.reason} />
            </p>
          ) : (
            <dl className="mt-1 space-y-1 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Tipo</dt>
                <dd className="font-mono text-[11px]">{counterfactual.kind}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Retorno día</dt>
                <dd className="font-mono">
                  {formatPct(counterfactual.dayReturnPct)}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Retorno acum.</dt>
                <dd className="font-mono">
                  {formatPct(counterfactual.cumulativeReturnPct)}
                </dd>
              </div>
            </dl>
          )}
        </div>
      </div>
    </div>
  );
}

export function DiaDWalkPanel() {
  const [t0Input, setT0Input] = useState("");
  const [t0, setT0] = useState<string | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);

  const daysQuery = useAutoDiaDWalkDays(t0);
  const stepQuery = useAutoDiaDWalkStep(t0, cursor);

  const days = useMemo(
    () => daysQuery.data?.days ?? [],
    [daysQuery.data?.days],
  );
  const step = stepQuery.data;

  const suggestionDays = useMemo(() => {
    if (t0) return days;
    return daysQuery.data?.days ?? [];
  }, [t0, days, daysQuery.data?.days]);

  const onAnchor = () => {
    const day = t0Input.trim();
    if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) return;
    setT0(day);
    setCursor(day);
  };

  const goPrev = () => {
    if (step?.prevDay) setCursor(step.prevDay);
  };
  const goNext = () => {
    if (step?.nextDay) setCursor(step.nextDay);
  };

  return (
    <div className="space-y-4" data-testid="dia-d-walk-panel">
      <Card>
        <CardContent className="space-y-3 pt-4">
          <div>
            <h2 className="font-serif text-lg font-semibold tracking-tight">
              Walker DÍA-D
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Calendario T0→D0, D1,… con contraste doble: mercado y libro AUTO
              (DINERO VIRTUAL, read-only).
            </p>
          </div>

          <div className="flex flex-wrap items-end gap-2">
            <label className="text-xs">
              <span className="mb-1 block text-muted-foreground">
                T0 (ancla)
              </span>
              <input
                type="date"
                data-testid="dia-d-walk-t0"
                className="h-8 rounded-md border border-border bg-background px-2 text-sm"
                value={t0Input}
                onChange={(e) => setT0Input(e.target.value)}
              />
            </label>
            <Button
              type="button"
              size="sm"
              data-testid="dia-d-walk-anchor"
              onClick={onAnchor}
            >
              Anclar T0
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              data-testid="dia-d-walk-refresh"
              onClick={() => {
                void daysQuery.refetch();
                void stepQuery.refetch();
              }}
              disabled={daysQuery.isFetching || stepQuery.isFetching}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Actualizar
            </Button>
          </div>

          {!t0 && suggestionDays.length > 0 ? (
            <p className="text-xs text-muted-foreground">
              Días con artefacto DÍA-D (sugerencia de ancla):{" "}
              {suggestionDays.slice(0, 8).join(", ")}
              {suggestionDays.length > 8 ? "…" : ""}
            </p>
          ) : null}

          {t0 ? (
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                data-testid="dia-d-walk-prev"
                onClick={goPrev}
                disabled={!step?.prevDay}
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Anterior
              </Button>
              <div
                className="min-w-[10rem] text-center text-sm"
                data-testid="dia-d-walk-cursor"
              >
                <span className="font-semibold">{step?.label ?? "—"}</span>
                <span className="mx-2 text-muted-foreground">·</span>
                <span className="font-mono">{cursor ?? "—"}</span>
              </div>
              <Button
                type="button"
                size="sm"
                variant="outline"
                data-testid="dia-d-walk-next"
                onClick={goNext}
                disabled={!step?.nextDay}
              >
                Siguiente
                <ChevronRight className="h-3.5 w-3.5" />
              </Button>
              {days.length > 0 ? (
                <span className="text-xs text-muted-foreground">
                  {days.length} días trading en ventana
                </span>
              ) : null}
            </div>
          ) : null}

          {daysQuery.data?.notes?.length || step?.notes?.length ? (
            <ul className="text-xs text-amber-700 dark:text-amber-400">
              {[...(daysQuery.data?.notes ?? []), ...(step?.notes ?? [])].map(
                (note) => (
                  <li key={note}>{note}</li>
                ),
              )}
            </ul>
          ) : null}
        </CardContent>
      </Card>

      {stepQuery.isLoading && t0 && cursor ? (
        <p className="text-sm text-muted-foreground">Cargando paso…</p>
      ) : null}

      {step && step.available ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card>
            <CardContent className="pt-4">
              <PlannedColumn step={step} />
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4">
              <MarketColumn step={step} />
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4">
              <BookColumn step={step} />
            </CardContent>
          </Card>
        </div>
      ) : null}

      {step && !step.available ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid="dia-d-walk-unavailable"
        >
          Paso no disponible
          {step.notes.length ? `: ${step.notes.join(", ")}` : "."}
        </p>
      ) : null}
    </div>
  );
}

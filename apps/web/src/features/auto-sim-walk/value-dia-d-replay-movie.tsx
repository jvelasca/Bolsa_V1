/**
 * Película DÍA-D → hoy por valor con los mismos componentes que «Verificar D→hoy» de
 * Backtesting: velas con marcas de compra/venta, transporte ▶/pasos/velocidad, HUD de
 * saldo y posición, evolución del dinero y tabla de operaciones, todo sincronizado con
 * el cursor. La tarjeta del día explica POR QUÉ la APP hizo cada cosa ese día.
 */

import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQuery } from "@tanstack/react-query";

import { BacktestEquityChart } from "@/features/backtests/backtest-equity-chart";
import { BacktestMovieHud } from "@/features/backtests/backtest-movie-hud";
import { computeMovieTradeStats } from "@/features/backtests/backtest-movie-stats";
import { BacktestReplayChart } from "@/features/backtests/backtest-replay-chart";
import { useBacktestHudPrefs } from "@/features/backtests/use-backtest-hud-prefs";
import { DiaDTradesPanel } from "@/features/trading/dia-d-trades-panel";
import {
  buildSimWalkReplayDetail,
  curveIndexAtCursor,
} from "@/features/auto-sim-walk/sim-walk-to-replay";
import type {
  SimWalkDailyRow,
  SimWalkResultView,
} from "@/features/auto-sim-walk/sim-walk-model";
import { api } from "@/lib/api";
import { useValueDiaDSessionStore } from "@/stores/value-dia-d-session-store";

export type ValueDiaDReplayMovieProps = {
  runId: string;
  symbol: string;
  instrumentId: string;
  result: SimWalkResultView;
  initialCapital?: number | null;
  /** Tarjeta del día (régimen, vetos, decisiones…) para la fila del cursor. */
  renderDayCard: (
    row: SimWalkDailyRow,
    prev: SimWalkDailyRow | null,
  ) => ReactNode;
  /** Resumen final al llegar a HOY. */
  renderSummary: (finalRow: SimWalkDailyRow) => ReactNode;
  /** Sin velas OHLCV: el contenedor cae al reproductor simple. */
  fallback: ReactNode;
};

export function ValueDiaDReplayMovie({
  runId,
  symbol,
  instrumentId,
  result,
  initialCapital,
  renderDayCard,
  renderSummary,
  fallback,
}: ValueDiaDReplayMovieProps) {
  const curve = result.dailyCurve;
  const hudPrefs = useBacktestHudPrefs();
  const updateSession = useValueDiaDSessionStore((s) => s.update);
  const [replayCursor, setReplayCursor] = useState<string | null>(null);
  const [barIndex, setBarIndex] = useState(0);
  const [barTotal, setBarTotal] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [atEnd, setAtEnd] = useState(false);
  const [focusTimestamp, setFocusTimestamp] = useState<string | null>(null);

  const ohlcvQuery = useQuery({
    queryKey: ["value-dia-d-ohlcv", instrumentId, curve.length],
    queryFn: () =>
      api.getOhlcv(
        instrumentId,
        Math.min(10_000, Math.max(120, curve.length + 80)),
        "1d",
      ),
    enabled: Boolean(instrumentId) && curve.length > 0,
    staleTime: 60_000,
  });
  const bars = useMemo(() => ohlcvQuery.data?.data ?? [], [ohlcvQuery.data]);

  const detail = useMemo(
    () =>
      buildSimWalkReplayDetail({
        runId,
        symbol,
        instrumentId,
        result,
        bars,
        initialCapital,
      }),
    [runId, symbol, instrumentId, result, bars, initialCapital],
  );

  const curveIndex = curveIndexAtCursor(curve, replayCursor);
  const row = curveIndex >= 0 ? curve[curveIndex]! : null;
  const prevRow = curveIndex > 0 ? curve[curveIndex - 1]! : null;
  const reachedToday = atEnd && !playing;

  useEffect(() => {
    if (!row) return;
    updateSession({
      cursorDay: row.day,
      cursorIndex: curveIndex,
      totalDays: curve.length,
    });
  }, [row, curveIndex, curve.length, updateSession]);

  const handleCursor = useCallback(
    (
      timestamp: string | null,
      meta: {
        playing: boolean;
        atEnd: boolean;
        barIndex: number;
        barTotal: number;
      },
    ) => {
      setReplayCursor(timestamp);
      setPlaying(meta.playing);
      setAtEnd(meta.atEnd);
      setBarIndex(meta.barIndex);
      setBarTotal(meta.barTotal);
    },
    [],
  );

  const movieStats = useMemo(
    () => (detail ? computeMovieTradeStats(detail.trades, replayCursor) : null),
    [detail, replayCursor],
  );

  if (ohlcvQuery.isLoading) {
    return (
      <p
        className="text-xs text-muted-foreground"
        data-testid="value-dia-d-movie-loading"
      >
        Cargando velas del valor para la película…
      </p>
    );
  }
  if (!detail || bars.length === 0 || ohlcvQuery.isError) {
    return <>{fallback}</>;
  }

  const markBar = replayCursor
    ? bars.find((bar) => bar.timestamp === replayCursor)
    : bars.at(-1);
  const balance = row?.equity ?? detail.initialCash;
  const returnPct =
    detail.initialCash > 0
      ? ((balance - detail.initialCash) / detail.initialCash) * 100
      : 0;

  return (
    <div className="space-y-3" data-testid="value-dia-d-movie">
      <div className="flex flex-col gap-3 xl:flex-row">
        <div className="min-w-0 flex-1 rounded-md border border-border bg-card p-2">
          <BacktestReplayChart
            key={detail.id}
            detail={detail}
            bars={bars}
            initialShowAll={false}
            height={380}
            onReplayCursorChange={handleCursor}
            focusTimestamp={focusTimestamp}
            cursorFavorites={hudPrefs.prefs.cursorFavorites}
            onToggleCursorFavorite={hudPrefs.toggleCursorFavorite}
            cursorPanelPos={hudPrefs.prefs.cursorPanelPos}
            onCursorPanelPosChange={hudPrefs.setCursorPanelPos}
            movieHud={
              movieStats ? (
                <BacktestMovieHud
                  inline
                  cursorTimestamp={replayCursor}
                  barIndex={barIndex}
                  barTotal={barTotal || detail.barCount}
                  playing={playing}
                  atEnd={atEnd}
                  balance={balance}
                  returnPct={returnPct}
                  stats={movieStats}
                  totalOps={detail.tradeCount}
                  markPrice={markBar?.close ?? null}
                  favorites={hudPrefs.prefs.temporalFavorites}
                  onToggleFavorite={hudPrefs.toggleTemporalFavorite}
                />
              ) : null
            }
          />
        </div>
        <aside
          className="w-full shrink-0 space-y-2 rounded-md border border-border bg-card p-2 xl:w-[22rem]"
          data-testid="value-dia-d-movie-day"
          aria-label="Qué hizo la APP este día"
        >
          <p className="text-xs font-semibold">
            Qué hizo la APP el {row?.day ?? "—"}
          </p>
          {row ? renderDayCard(row, prevRow) : null}
        </aside>
      </div>

      <div className="grid gap-3 lg:grid-cols-2">
        <section className="rounded-md border border-border bg-card p-2">
          <h3 className="mb-1 text-[11px] font-medium">Evolución del dinero</h3>
          {detail.equityCurve && detail.equityCurve.length > 0 ? (
            <BacktestEquityChart
              points={detail.equityCurve}
              trades={detail.trades}
              initialCash={detail.initialCash}
              focusTimestamp={focusTimestamp}
              untilTimestamp={replayCursor}
              height={220}
            />
          ) : (
            <p className="text-[11px] text-muted-foreground">
              Sin curva de patrimonio.
            </p>
          )}
        </section>
        <div className="flex max-h-[260px] min-h-[160px] rounded-md border border-border bg-card">
          <DiaDTradesPanel
            detail={detail}
            state="ready"
            replayCursor={replayCursor}
            focusTimestamp={focusTimestamp}
            onFocusTimestamp={setFocusTimestamp}
          />
        </div>
      </div>

      {reachedToday && curve.length > 0 ? (
        <div data-testid="value-dia-d-movie-reached-today">
          {renderSummary(curve.at(-1)!)}
        </div>
      ) : (
        <p className="text-[11px] text-muted-foreground">
          Pulsa ▶ para avanzar día a día desde el DÍA-D. El resumen final y la
          realimentación aparecen al llegar a HOY (o con «Todo»).
        </p>
      )}
    </div>
  );
}

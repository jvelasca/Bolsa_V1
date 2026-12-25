/**
 * Gráficos sincronizados del análisis detallado de un estudio.
 * No interpola huecos: cada tramo continuo es una polilínea independiente.
 */

import { useMemo, useState } from "react";
import {
  formatStudyAmount,
  formatStudyPct,
  STUDY_GAP,
  type StudyPoint,
  type StudyViewModel,
} from "@/features/estudios/study-model";
import { cn } from "@/lib/utils";

type ChartKind = "money" | "pct";

type SeriesDefinition = {
  key: "equity" | "drawdown" | "exposure";
  title: string;
  testId: string;
  kind: ChartKind;
};

const SERIES: readonly SeriesDefinition[] = [
  {
    key: "equity",
    title: "Evolución del capital (equity)",
    testId: "study-equity-chart",
    kind: "money",
  },
  {
    key: "drawdown",
    title: "Drawdown",
    testId: "study-drawdown-chart",
    kind: "pct",
  },
  {
    key: "exposure",
    title: "Exposición de cartera",
    testId: "study-exposure-chart",
    kind: "pct",
  },
];

function formatPointValue(
  value: number | null | undefined,
  kind: ChartKind,
  currency: string | null,
): string {
  if (value == null || !Number.isFinite(value)) return STUDY_GAP;
  if (kind === "money") return formatStudyAmount(value, currency);
  return formatStudyPct(value);
}

function scalePoints(
  points: StudyPoint[],
  width: number,
  height: number,
): { segments: { x: number; y: number }[][]; gaps: number[] } {
  const values = points
    .map((point) => point.value)
    .filter(
      (value): value is number => value != null && Number.isFinite(value),
    );
  const min = values.length > 0 ? Math.min(...values) : 0;
  const max = values.length > 0 ? Math.max(...values) : 0;
  const span = max - min || 1;
  const padX = 8;
  const padY = 10;
  const plotW = width - padX * 2;
  const plotH = height - padY * 2;
  const xFor = (index: number) =>
    padX +
    (points.length <= 1 ? plotW / 2 : (index / (points.length - 1)) * plotW);
  const yFor = (value: number) => padY + plotH - ((value - min) / span) * plotH;
  const segments: { x: number; y: number }[][] = [];
  const gaps: number[] = [];
  let current: { x: number; y: number }[] = [];
  points.forEach((point, index) => {
    if (point.value == null || !Number.isFinite(point.value)) {
      gaps.push(index);
      if (current.length > 0) {
        segments.push(current);
        current = [];
      }
      return;
    }
    current.push({ x: xFor(index), y: yFor(point.value) });
  });
  if (current.length > 0) segments.push(current);
  return { segments, gaps };
}

function StudySeriesChart({
  definition,
  points,
  cursorIndex,
  onCursorChange,
  currency,
  sharedLength,
}: {
  definition: SeriesDefinition;
  points: StudyPoint[] | null;
  cursorIndex: number;
  onCursorChange: (index: number) => void;
  currency: string | null;
  sharedLength: number;
}) {
  const width = 600;
  const height = 160;
  const geometry = useMemo(
    () => (points ? scalePoints(points, width, height) : null),
    [points],
  );
  const status =
    points == null
      ? "absent"
      : points.length === 0
        ? "absent"
        : geometry && geometry.gaps.length > 0
          ? "partial"
          : "complete";
  const pointAtCursor = points?.[cursorIndex] ?? null;
  const cursorValue =
    pointAtCursor == null
      ? STUDY_GAP
      : formatPointValue(pointAtCursor.value, definition.kind, currency);
  const cursorDay = pointAtCursor?.day ?? null;
  const plotW = width - 16;
  const cursorX =
    sharedLength > 1 && cursorIndex >= 0
      ? 8 +
        (Math.min(cursorIndex, sharedLength - 1) / (sharedLength - 1)) * plotW
      : width / 2;

  const handleMouseMove = (event: React.MouseEvent<SVGSVGElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    if (!rect || rect.width <= 0 || sharedLength <= 1) return;
    const ratio = Math.min(
      1,
      Math.max(0, (event.clientX - rect.left) / rect.width),
    );
    onCursorChange(Math.round(ratio * (sharedLength - 1)));
  };

  return (
    <section
      className="space-y-2 rounded-lg border border-border bg-card p-3"
      data-testid={definition.testId}
      aria-label={definition.title}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h4 className="text-sm font-medium">{definition.title}</h4>
        <p className="text-xs text-muted-foreground">
          <span data-testid={`${definition.testId}-status`}>
            {status === "complete"
              ? "Serie completa"
              : status === "partial"
                ? "Serie parcial (con huecos)"
                : "Sin datos"}
          </span>
          {" · "}
          <span data-testid={`${definition.testId}-currency`}>
            Divisa: {currency ?? STUDY_GAP}
          </span>
        </p>
      </div>
      <p className="text-xs">
        Cursor {cursorDay ?? STUDY_GAP}:{" "}
        <strong data-testid={`${definition.testId}-cursor-value`}>
          {cursorValue}
        </strong>
      </p>
      {points == null || points.length === 0 || !geometry ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid={`${definition.testId}-empty`}
        >
          Sin datos
        </p>
      ) : (
        <svg
          role="img"
          aria-label={`${definition.title}, ${points.length} días, ${geometry.gaps.length} huecos`}
          viewBox={`0 0 ${width} ${height}`}
          className="h-36 w-full text-primary"
          data-testid={`${definition.testId}-svg`}
          data-gap-count={geometry.gaps.length}
          onMouseMove={handleMouseMove}
        >
          <title>{definition.title}</title>
          <line
            x1={8}
            x2={8}
            y1={10}
            y2={150}
            className="stroke-border"
            strokeDasharray="2 4"
          />
          <line
            x1={width - 8}
            x2={width - 8}
            y1={10}
            y2={150}
            className="stroke-border"
            strokeDasharray="2 4"
          />
          {geometry.gaps.map((gapIndex) => (
            <line
              key={`gap-${gapIndex}`}
              data-testid={`${definition.testId}-gap-${gapIndex}`}
              x1={8 + (gapIndex / Math.max(1, points.length - 1)) * plotW}
              x2={8 + (gapIndex / Math.max(1, points.length - 1)) * plotW}
              y1={10}
              y2={150}
              className="stroke-muted-foreground/40"
              strokeDasharray="3 3"
            />
          ))}
          {geometry.segments.map((segment, index) => (
            <polyline
              key={`segment-${index}`}
              data-testid={`${definition.testId}-segment-${index}`}
              points={segment.map((p) => `${p.x},${p.y}`).join(" ")}
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          ))}
          <line
            data-testid={`${definition.testId}-cursor-line`}
            x1={cursorX}
            x2={cursorX}
            y1={6}
            y2={height - 6}
            className="stroke-primary/60"
            strokeWidth={1}
          />
        </svg>
      )}
    </section>
  );
}

export function StudyCapitalCharts({ study }: { study: StudyViewModel }) {
  const series = study.series;
  const sharedLength = useMemo(() => {
    const lengths = SERIES.map((def) => series?.[def.key]?.length ?? 0);
    return Math.max(0, ...lengths);
  }, [series]);
  const [cursorIndex, setCursorIndex] = useState(0);
  const safeCursor =
    sharedLength > 0 ? Math.min(cursorIndex, sharedLength - 1) : 0;
  const days = series?.equity ?? series?.drawdown ?? series?.exposure ?? null;
  const dayLabel = days?.[safeCursor]?.day ?? STUDY_GAP;
  const currency = series?.currency ?? study.currency ?? null;

  return (
    <section className="space-y-3" data-testid="study-capital-charts">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold">Evolución del capital</h3>
        <p
          className="text-xs text-muted-foreground"
          data-testid="study-charts-currency"
        >
          Divisa: {currency ?? STUDY_GAP}
        </p>
      </div>
      {sharedLength === 0 ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid="study-charts-empty"
        >
          Sin datos
        </p>
      ) : (
        <div className="space-y-2 rounded-lg border border-border bg-muted/20 p-3">
          <label
            className="block text-xs font-medium"
            htmlFor="study-chart-cursor"
          >
            Cursor temporal compartido (equity · drawdown · exposición):{" "}
            <span data-testid="study-chart-cursor-label">{dayLabel}</span>
          </label>
          <input
            id="study-chart-cursor"
            data-testid="study-chart-cursor"
            type="range"
            min={0}
            max={Math.max(0, sharedLength - 1)}
            step={1}
            value={safeCursor}
            onChange={(event) => setCursorIndex(Number(event.target.value))}
            aria-valuetext={`Día ${safeCursor + 1} de ${sharedLength}, ${dayLabel}`}
            className="w-full accent-primary"
          />
        </div>
      )}
      <div className="grid gap-3 lg:grid-cols-3">
        {SERIES.map((definition) => (
          <StudySeriesChart
            key={definition.key}
            definition={definition}
            points={series?.[definition.key] ?? null}
            cursorIndex={safeCursor}
            onCursorChange={setCursorIndex}
            currency={currency}
            sharedLength={sharedLength}
          />
        ))}
      </div>
    </section>
  );
}

export function SeriesStatusBadge({ points }: { points: StudyPoint[] | null }) {
  const status =
    points == null || points.length === 0
      ? "ausente"
      : points.some((point) => point.value == null)
        ? "parcial"
        : "completa";
  return (
    <span
      className={cn(
        "rounded border px-1.5 py-0.5 text-[10px] font-medium",
        status === "completa" && "border-primary/40 text-primary",
        status === "parcial" &&
          "border-amber-500/50 text-amber-700 dark:text-amber-300",
        status === "ausente" && "border-border text-muted-foreground",
      )}
    >
      {status}
    </span>
  );
}

export function StudyOverlayChart({
  series,
}: {
  series: {
    studyId: string;
    points: StudyPoint[] | null;
    currency: string | null;
  }[];
}) {
  const width = 640;
  const height = 180;
  const geometry = useMemo(() => {
    const allValues = series
      .flatMap((item) => item.points ?? [])
      .map((point) => point.value)
      .filter(
        (value): value is number => value != null && Number.isFinite(value),
      );
    const min = allValues.length > 0 ? Math.min(...allValues) : 0;
    const max = allValues.length > 0 ? Math.max(...allValues) : 0;
    const span = max - min || 1;
    const padX = 8;
    const padY = 10;
    const plotW = width - padX * 2;
    const plotH = height - padY * 2;
    return series.map((item) => {
      const points = item.points ?? [];
      const maxLen = Math.max(1, points.length - 1);
      const segments: { x: number; y: number }[][] = [];
      let current: { x: number; y: number }[] = [];
      points.forEach((point, index) => {
        if (point.value == null || !Number.isFinite(point.value)) {
          if (current.length > 0) {
            segments.push(current);
            current = [];
          }
          return;
        }
        current.push({
          x: padX + (points.length <= 1 ? plotW / 2 : (index / maxLen) * plotW),
          y: padY + plotH - ((point.value - min) / span) * plotH,
        });
      });
      if (current.length > 0) segments.push(current);
      return { studyId: item.studyId, segments };
    });
  }, [series]);

  const strokes = ["currentColor", "#b45309", "#0369a1", "#be185d"];

  if (series.every((item) => item.points == null || item.points.length === 0)) {
    return (
      <p
        className="text-sm text-muted-foreground"
        data-testid="study-compare-curves-empty"
      >
        Sin datos
      </p>
    );
  }

  return (
    <svg
      role="img"
      aria-label="Curvas de capital superpuestas"
      viewBox={`0 0 ${width} ${height}`}
      className="h-44 w-full"
      data-testid="study-compare-curves"
    >
      {geometry.map((item, seriesIndex) =>
        item.segments.map((segment, segmentIndex) => (
          <polyline
            key={`${item.studyId}-${segmentIndex}`}
            data-testid={`study-compare-series-${item.studyId}-${segmentIndex}`}
            points={segment.map((p) => `${p.x},${p.y}`).join(" ")}
            fill="none"
            stroke={strokes[seriesIndex % strokes.length]}
            strokeWidth={2}
          />
        )),
      )}
    </svg>
  );
}

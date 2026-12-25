/**
 * S6 — comparar ≥2 runs Sim Walk sin mutar la política activa.
 */

import { useMemo, useState } from "react";

import {
  formatMetricValue,
  honestyLabelOrDefault,
  metricNumber,
  parseSimWalkResult,
  SIM_WALK_GAP,
  SIM_WALK_METRIC_KEYS,
  type DiaDSimRunDto,
} from "@/features/auto-sim-walk/sim-walk-model";

const COMPARE_METRIC_ROWS = [
  { label: "netReturnPct (retorno neto %)", kind: "netReturn" },
  { label: "maxDrawdownPct (%)", kind: "maxDrawdown" },
  { label: "sharpeRatio", kind: "sharpe" },
  { label: "buyHoldReturnPct (%)", kind: "buyHold" },
  { label: "excessVsBuyHoldPct (%)", kind: "excessVsBuyHold" },
] as const satisfies ReadonlyArray<{
  label: string;
  kind: keyof typeof SIM_WALK_METRIC_KEYS;
}>;

const COMPARE_BASIS_KEYS = ["returnBasis", "curveBasis"] as const;

function modeLabel(run: DiaDSimRunDto): string {
  const raw = run.payload?.mode;
  return typeof raw === "string" && raw.trim() ? raw.trim() : "?";
}

export function SimWalkCompare({ runs }: { runs: DiaDSimRunDto[] }) {
  const completed = useMemo(
    () => runs.filter((run) => run.status === "completed"),
    [runs],
  );
  const [leftId, setLeftId] = useState("");
  const [rightId, setRightId] = useState("");

  const left = completed.find((run) => run.id === leftId) ?? null;
  const right = completed.find((run) => run.id === rightId) ?? null;
  const leftResult = left ? parseSimWalkResult(left.result) : null;
  const rightResult = right ? parseSimWalkResult(right.result) : null;

  if (completed.length < 2) {
    return (
      <div
        className="rounded-lg border border-border px-4 py-3"
        data-testid="sim-walk-compare"
      >
        <p className="text-sm font-medium">Comparar políticas (S6)</p>
        <p className="text-sm text-muted-foreground">
          Necesitas al menos dos runs completados para comparar métricas.
        </p>
      </div>
    );
  }

  return (
    <div
      className="space-y-3 rounded-lg border border-border px-4 py-3"
      data-testid="sim-walk-compare"
    >
      <p className="text-sm font-medium">Comparar políticas (S6)</p>
      <p className="text-xs text-muted-foreground">
        Solo lectura: no escribe la política activa. Sharpe rf=0; returnBasis =
        net_reference_costs (REFERENCE_COSTS; ≠ TradingCost de broker).
      </p>
      <div className="grid gap-2 sm:grid-cols-2">
        <label className="text-sm">
          Run A
          <select
            className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1"
            value={leftId}
            onChange={(e) => setLeftId(e.target.value)}
            data-testid="sim-walk-compare-left"
          >
            <option value="">—</option>
            {completed.map((run) => (
              <option key={run.id} value={run.id}>
                {run.id.slice(0, 8)} · {modeLabel(run)}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          Run B
          <select
            className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1"
            value={rightId}
            onChange={(e) => setRightId(e.target.value)}
            data-testid="sim-walk-compare-right"
          >
            <option value="">—</option>
            {completed.map((run) => (
              <option key={run.id} value={run.id}>
                {run.id.slice(0, 8)} · {modeLabel(run)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {leftResult && rightResult ? (
        <table className="w-full text-sm" data-testid="sim-walk-compare-table">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th className="py-1">Métrica</th>
              <th className="py-1">Run A</th>
              <th className="py-1">Run B</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className="py-1">Honestidad</td>
              <td>{honestyLabelOrDefault(leftResult.honestyLabel)}</td>
              <td>{honestyLabelOrDefault(rightResult.honestyLabel)}</td>
            </tr>
            {COMPARE_METRIC_ROWS.map((row) => (
              <tr key={row.kind}>
                <td className="py-1">{row.label}</td>
                <td>
                  {formatMetricValue(
                    metricNumber(leftResult.metrics, row.kind) ?? SIM_WALK_GAP,
                  )}
                </td>
                <td>
                  {formatMetricValue(
                    metricNumber(rightResult.metrics, row.kind) ?? SIM_WALK_GAP,
                  )}
                </td>
              </tr>
            ))}
            {COMPARE_BASIS_KEYS.map((key) => (
              <tr key={key}>
                <td className="py-1">{key}</td>
                <td>
                  {formatMetricValue(leftResult.metrics?.[key] ?? SIM_WALK_GAP)}
                </td>
                <td>
                  {formatMetricValue(
                    rightResult.metrics?.[key] ?? SIM_WALK_GAP,
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="text-sm text-muted-foreground">
          Elige dos runs completados.
        </p>
      )}
    </div>
  );
}

/**
 * Config durable de cartera AUTO (bandas € + % + diversificación + realimentación).
 * SoT = servidor (`/api/portfolio-auto-policy`); localStorage deja de ser la fuente.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import { useActiveAccount } from "@/features/accounts/use-active-account";
import { cn } from "@/lib/utils";

type Policy = {
  accountId: string;
  enabled: boolean;
  referenceCapital: number;
  profitReinvestEnabled: boolean;
  profitReinvestThresholdPct: number;
  profitReinvestHysteresisPct: number;
  profitReinvestMaxIncrementPct: number;
  maxRiskPerTradePct: number;
  maxPositionPct: number;
  riskBudgetPct: number;
  buyNotionalMin: number;
  buyNotionalMax: number;
  sellNotionalMin: number;
  sellNotionalMax: number | null;
  portfolioGrossMax: number | null;
  cashReserveMin: number;
  buyNotionalDayMax: number | null;
  buyNotionalWeekMax: number | null;
  maxOpenPositions: number;
  targetPositions: number;
  maxSectorExposurePct: number;
  maxSingleNamePct: number;
  minNamesTarget: number;
  maxPairwiseCorrelation: number;
  correlationLookbackDays: number;
  correlationMinObservations: number;
  correlationClusterThreshold: number;
  maxCorrelationClusterExposurePct: number;
  rebalanceBandPct: number;
  minRebalanceNotional: number;
  rotationMinEdgeBps: number;
  maxRotationsPerDay: number;
  autoAdoptTopRank: number;
  autoRotateOnDegrade: boolean;
  requireLabValidated: boolean;
  feedbackMode: "off" | "advisory" | "governed";
  isDefault: boolean;
  version: number;
};

type Props = { className?: string; compact?: boolean };

export function PortfolioAutoPolicyPanel({ className, compact }: Props) {
  const { account } = useActiveAccount();
  const accountId = account?.id;
  const qc = useQueryClient();

  const policyQ = useQuery({
    queryKey: ["portfolio-auto-policy", accountId],
    queryFn: () => api.getPortfolioAutoPolicy(accountId!),
    enabled: Boolean(accountId),
  });

  const feedbackQ = useQuery({
    queryKey: ["portfolio-auto-feedback", accountId],
    queryFn: () => api.getPortfolioAutoFeedback(accountId!),
    enabled: Boolean(accountId),
    refetchInterval: 30_000,
  });

  const feedbackStateQ = useQuery({
    queryKey: ["portfolio-auto-feedback-state", accountId],
    queryFn: () => api.getPortfolioAutoFeedbackState(accountId!),
    enabled: Boolean(accountId),
    refetchInterval: 30_000,
    retry: false,
  });

  const saveMut = useMutation({
    mutationFn: (body: Partial<Policy>) =>
      api.putPortfolioAutoPolicy(accountId!, body),
    onSuccess: () => {
      void qc.invalidateQueries({
        queryKey: ["portfolio-auto-policy", accountId],
      });
    },
  });

  const policy = policyQ.data as Policy | undefined;

  function patch(partial: Partial<Policy>) {
    if (!policy) return;
    saveMut.mutate({ ...partial });
  }

  if (!accountId) {
    return (
      <p className="text-xs text-muted-foreground">
        Selecciona una cuenta para configurar la cartera AUTO.
      </p>
    );
  }

  if (policyQ.isLoading || !policy) {
    return (
      <p
        className="text-xs text-muted-foreground"
        data-testid="portfolio-auto-policy-loading"
      >
        Cargando política de cartera…
      </p>
    );
  }

  const openNames = feedbackQ.data?.length ?? 0;

  return (
    <div
      className={cn(
        "space-y-2 rounded-md border border-border/80 bg-muted/20 p-2",
        compact ? "text-[11px]" : "text-sm",
        className,
      )}
      data-testid="portfolio-auto-policy-panel"
    >
      <div className="space-y-0.5">
        <p className="text-sm font-semibold text-foreground">
          Cartera AUTO (virtual)
        </p>
        <p className="text-xs text-muted-foreground">
          DINERO VIRTUAL. Bandas € + % en servidor. Armado AUTO omite Confirm;
          la ejecución exige PAPER_D_EXECUTE, worker AUTO y kill-switch off.
        </p>
      </div>

      <label className="flex items-center gap-2 text-xs">
        <input
          type="checkbox"
          checked={policy.enabled}
          onChange={(e) => patch({ enabled: e.target.checked })}
          data-testid="portfolio-auto-policy-enabled"
        />
        Política AUTO habilitada
        {policy.isDefault ? (
          <span className="text-muted-foreground">(defaults)</span>
        ) : (
          <span className="text-muted-foreground">v{policy.version}</span>
        )}
      </label>

      {!policy.enabled ? (
        <p
          className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-xs text-amber-900 dark:text-amber-100"
          data-testid="portfolio-auto-policy-disabled-banner"
          role="status"
        >
          AUTO sin política activa: no abrirá compras.
        </p>
      ) : null}

      {feedbackStateQ.isError ? (
        <p
          className="rounded border border-red-500/40 bg-red-500/10 px-2 py-1 text-xs text-red-900 dark:text-red-100"
          data-testid="portfolio-auto-feedback-unavailable-banner"
          role="status"
        >
          Feedback ilegible: AUTO no abrirá compras (fail-closed).
        </p>
      ) : null}

      {feedbackStateQ.data &&
      (feedbackStateQ.data.portfolioFrozen ||
        feedbackStateQ.data.buyFrozen.length > 0) ? (
        <p
          className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-xs text-amber-900 dark:text-amber-100"
          data-testid="portfolio-auto-feedback-frozen-banner"
          role="status"
        >
          {feedbackStateQ.data.portfolioFrozen
            ? "Compras congeladas a nivel cartera (caja/gross)."
            : `Compras congeladas (${feedbackStateQ.data.buyFrozen.length} clave${
                feedbackStateQ.data.buyFrozen.length === 1 ? "" : "s"
              }).`}
        </p>
      ) : null}

      <div
        className={cn("grid gap-1.5", compact ? "grid-cols-1" : "grid-cols-2")}
      >
        <NumField
          label="Compra min €"
          value={policy.buyNotionalMin}
          onChange={(n) => patch({ buyNotionalMin: n })}
          testId="buy-notional-min"
        />
        <NumField
          label="Compra max €"
          value={policy.buyNotionalMax}
          onChange={(n) => patch({ buyNotionalMax: n })}
          testId="buy-notional-max"
        />
        <NullableNumField
          label="Cupo BUY día €"
          value={policy.buyNotionalDayMax}
          onChange={(n) => patch({ buyNotionalDayMax: n })}
          testId="buy-notional-day-max"
        />
        <NullableNumField
          label="Cupo BUY semana €"
          value={policy.buyNotionalWeekMax}
          onChange={(n) => patch({ buyNotionalWeekMax: n })}
          testId="buy-notional-week-max"
        />
        <p className="text-muted-foreground col-span-full text-xs leading-snug">
          Cupos en EUR brutos (UTC día / semana ISO). Cuentan compras + reservas
          vivas; el asignador conjunto reparte proporcionalmente a los pesos
          objetivo. Base: riesgo sobre C_ref y pesos/topes sobre D_t.
        </p>
        <NumField
          label="Capital referencia C_ref €"
          value={policy.referenceCapital}
          onChange={(n) => patch({ referenceCapital: n })}
          testId="reference-capital"
        />
        <label className="flex items-center gap-2 text-xs">
          <input
            type="checkbox"
            checked={policy.profitReinvestEnabled}
            onChange={(e) => patch({ profitReinvestEnabled: e.target.checked })}
            data-testid="profit-reinvest-enabled"
          />
          Reinversión de beneficios (opt-in)
        </label>
        <NumField
          label="Umbral reinversión % C_ref"
          value={policy.profitReinvestThresholdPct}
          onChange={(n) => patch({ profitReinvestThresholdPct: n })}
          step={0.5}
          testId="profit-reinvest-threshold"
        />
        <NumField
          label="Histéresis reinversión pp"
          value={policy.profitReinvestHysteresisPct}
          onChange={(n) => patch({ profitReinvestHysteresisPct: n })}
          step={0.5}
          testId="profit-reinvest-hysteresis"
        />
        <NumField
          label="Tope incremento D_t % C_ref"
          value={policy.profitReinvestMaxIncrementPct}
          onChange={(n) => patch({ profitReinvestMaxIncrementPct: n })}
          step={1}
          testId="profit-reinvest-max-increment"
        />
        <NumField
          label="Venta min €"
          value={policy.sellNotionalMin}
          onChange={(n) => patch({ sellNotionalMin: n })}
          testId="sell-notional-min"
        />
        <NullableNumField
          label="Venta discrecional max €"
          value={policy.sellNotionalMax}
          onChange={(n) => patch({ sellNotionalMax: n })}
          testId="sell-notional-max"
        />
        <NullableNumField
          label="Exposición bruta máx. €"
          value={policy.portfolioGrossMax}
          onChange={(n) => patch({ portfolioGrossMax: n })}
          testId="portfolio-gross-max"
        />
        <NumField
          label="Reserva caja €"
          value={policy.cashReserveMin}
          onChange={(n) => patch({ cashReserveMin: n })}
          testId="cash-reserve-min"
        />
        <NumField
          label="% riesgo / op (C_ref)"
          value={policy.maxRiskPerTradePct}
          onChange={(n) => patch({ maxRiskPerTradePct: n })}
          step={0.1}
          testId="max-risk-pct"
        />
        <NumField
          label="% máx. posición (C_ref/riesgo)"
          value={policy.maxPositionPct}
          onChange={(n) => patch({ maxPositionPct: n })}
          testId="max-position-pct"
        />
        <NumField
          label="% máx. single name (D_t)"
          value={policy.maxSingleNamePct}
          onChange={(n) => patch({ maxSingleNamePct: n })}
          testId="max-single-name-pct"
        />
        <NumField
          label="% presupuesto riesgo (C_ref)"
          value={policy.riskBudgetPct}
          onChange={(n) => patch({ riskBudgetPct: n })}
          step={0.5}
          testId="risk-budget-pct"
        />
        <NumField
          label="Máx. posiciones"
          value={policy.maxOpenPositions}
          onChange={(n) => patch({ maxOpenPositions: Math.round(n) })}
          testId="max-open-positions"
        />
        <NumField
          label="Objetivo posiciones"
          value={policy.targetPositions}
          onChange={(n) => patch({ targetPositions: Math.round(n) })}
          testId="target-positions"
        />
        <NumField
          label="Mín. nombres objetivo"
          value={policy.minNamesTarget}
          onChange={(n) => patch({ minNamesTarget: Math.round(n) })}
          testId="min-names-target"
        />
        <NumField
          label="% máx. sector (D_t)"
          value={policy.maxSectorExposurePct}
          onChange={(n) => patch({ maxSectorExposurePct: n })}
          testId="max-sector-pct"
        />
        <NumField
          label="% máx. par correlación"
          value={policy.maxPairwiseCorrelation}
          onChange={(n) => patch({ maxPairwiseCorrelation: n })}
          step={0.05}
          testId="max-pairwise-correlation"
        />
        <NumField
          label="Ventana correlación sesiones"
          value={policy.correlationLookbackDays}
          onChange={(n) => patch({ correlationLookbackDays: Math.round(n) })}
          testId="correlation-lookback-days"
        />
        <NumField
          label="Mín. observaciones correlación"
          value={policy.correlationMinObservations}
          onChange={(n) => patch({ correlationMinObservations: Math.round(n) })}
          testId="correlation-min-observations"
        />
        <NumField
          label="Umbral grupo correlación"
          value={policy.correlationClusterThreshold}
          onChange={(n) => patch({ correlationClusterThreshold: n })}
          step={0.05}
          testId="correlation-cluster-threshold"
        />
        <NumField
          label="% tope grupo correlacionado (D_t)"
          value={policy.maxCorrelationClusterExposurePct}
          onChange={(n) => patch({ maxCorrelationClusterExposurePct: n })}
          testId="max-correlation-cluster-pct"
        />
        <NumField
          label="Banda rebalanceo pp"
          value={policy.rebalanceBandPct}
          onChange={(n) => patch({ rebalanceBandPct: n })}
          step={0.5}
          testId="rebalance-band-pct"
        />
        <NumField
          label="Mín. rebalanceo €"
          value={policy.minRebalanceNotional}
          onChange={(n) => patch({ minRebalanceNotional: n })}
          testId="min-rebalance-notional"
        />
        <NumField
          label="Umbral rotación bps"
          value={policy.rotationMinEdgeBps}
          onChange={(n) => patch({ rotationMinEdgeBps: n })}
          testId="rotation-min-edge-bps"
        />
        <NumField
          label="Máx. rotaciones / día"
          value={policy.maxRotationsPerDay}
          onChange={(n) => patch({ maxRotationsPerDay: Math.round(n) })}
          testId="max-rotations-per-day"
        />
        <NumField
          label="TOP auto-adopt (1–3)"
          value={policy.autoAdoptTopRank}
          onChange={(n) =>
            patch({ autoAdoptTopRank: Math.min(3, Math.max(1, Math.round(n))) })
          }
          testId="auto-adopt-rank"
        />
      </div>

      <label className="flex flex-col gap-0.5 text-xs">
        <span className="text-muted-foreground">Realimentación</span>
        <select
          value={policy.feedbackMode}
          onChange={(e) =>
            patch({
              feedbackMode: e.target.value as Policy["feedbackMode"],
            })
          }
          className="rounded border border-border bg-background px-1.5 py-1"
          data-testid="feedback-mode"
        >
          <option value="governed">Gobernada (escribe)</option>
          <option value="advisory">Solo aviso</option>
          <option value="off">Off</option>
        </select>
      </label>

      <label className="flex items-center gap-2 text-xs">
        <input
          type="checkbox"
          checked={policy.autoRotateOnDegrade}
          onChange={(e) => patch({ autoRotateOnDegrade: e.target.checked })}
        />
        Rotar mandato si degrada
      </label>

      <label className="flex items-center gap-2 text-xs">
        <input
          type="checkbox"
          checked={policy.requireLabValidated}
          onChange={(e) => patch({ requireLabValidated: e.target.checked })}
          data-testid="require-lab-validated"
        />
        Exigir validación LAB
      </label>

      <p
        className="text-[10px] text-muted-foreground"
        data-testid="portfolio-auto-feedback-strip"
      >
        AUTO gestiona hasta {policy.maxOpenPositions} valores (objetivo{" "}
        {policy.targetPositions}, mínimo de ranking {policy.minNamesTarget}).{" "}
        C_ref {policy.referenceCapital.toLocaleString("es-ES")} € · riesgo sobre
        C_ref y pesos sobre D_t. Eventos de realimentación recientes:{" "}
        {openNames}.{saveMut.isPending ? " Guardando…" : null}
        {saveMut.isError ? " Error al guardar." : null}
      </p>
    </div>
  );
}

function NullableNumField({
  label,
  value,
  onChange,
  step = 1,
  testId,
}: {
  label: string;
  value: number | null;
  onChange: (n: number | null) => void;
  step?: number;
  testId: string;
}) {
  return (
    <label className="flex flex-col gap-0.5 text-xs">
      <span className="text-muted-foreground">{label}</span>
      <input
        type="number"
        step={step}
        placeholder="sin cupo"
        value={value == null || !Number.isFinite(value) ? "" : value}
        onChange={(e) => {
          const raw = e.target.value.trim();
          if (raw === "") {
            onChange(null);
            return;
          }
          const n = Number(raw);
          onChange(Number.isFinite(n) ? n : null);
        }}
        className="rounded border border-border bg-background px-1.5 py-1"
        data-testid={testId}
      />
    </label>
  );
}

function NumField({
  label,
  value,
  onChange,
  step = 1,
  testId,
}: {
  label: string;
  value: number;
  onChange: (n: number) => void;
  step?: number;
  testId: string;
}) {
  return (
    <label className="flex flex-col gap-0.5 text-xs">
      <span className="text-muted-foreground">{label}</span>
      <input
        type="number"
        step={step}
        value={Number.isFinite(value) ? value : 0}
        onChange={(e) => onChange(Number(e.target.value))}
        className="rounded border border-border bg-background px-1.5 py-1 text-foreground"
        data-testid={testId}
      />
    </label>
  );
}

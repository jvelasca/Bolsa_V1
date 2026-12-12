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
  maxRiskPerTradePct: number;
  maxPositionPct: number;
  riskBudgetPct: number;
  buyNotionalMin: number;
  buyNotionalMax: number;
  sellNotionalMin: number;
  portfolioGrossMax: number | null;
  cashReserveMin: number;
  buyNotionalDayMax: number | null;
  buyNotionalWeekMax: number | null;
  maxOpenPositions: number;
  maxSectorExposurePct: number;
  maxSingleNamePct: number;
  minNamesTarget: number;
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
          DINERO VIRTUAL. Bandas € + % en servidor. AUTO compra/vende sin
          Confirm con kill-switch.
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
          vivas; una venta el mismo día no libera el cupo. El ranking consume el
          remanente en orden (sin reparto por pesos).
        </p>
        <NumField
          label="Venta min €"
          value={policy.sellNotionalMin}
          onChange={(n) => patch({ sellNotionalMin: n })}
          testId="sell-notional-min"
        />
        <NumField
          label="Reserva caja €"
          value={policy.cashReserveMin}
          onChange={(n) => patch({ cashReserveMin: n })}
          testId="cash-reserve-min"
        />
        <NumField
          label="% riesgo / op"
          value={policy.maxRiskPerTradePct}
          onChange={(n) => patch({ maxRiskPerTradePct: n })}
          step={0.1}
          testId="max-risk-pct"
        />
        <NumField
          label="% máx. posición"
          value={policy.maxPositionPct}
          onChange={(n) => patch({ maxPositionPct: n })}
          testId="max-position-pct"
        />
        <NumField
          label="Máx. posiciones"
          value={policy.maxOpenPositions}
          onChange={(n) => patch({ maxOpenPositions: Math.round(n) })}
          testId="max-open-positions"
        />
        <NumField
          label="Mín. nombres objetivo"
          value={policy.minNamesTarget}
          onChange={(n) => patch({ minNamesTarget: Math.round(n) })}
          testId="min-names-target"
        />
        <NumField
          label="% máx. sector"
          value={policy.maxSectorExposurePct}
          onChange={(n) => patch({ maxSectorExposurePct: n })}
          testId="max-sector-pct"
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

      <p
        className="text-[10px] text-muted-foreground"
        data-testid="portfolio-auto-feedback-strip"
      >
        AUTO gestiona hasta {policy.maxOpenPositions} valores (objetivo ≥{" "}
        {policy.minNamesTarget}). Eventos de realimentación recientes:{" "}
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

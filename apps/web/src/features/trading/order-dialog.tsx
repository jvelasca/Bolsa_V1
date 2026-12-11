import { useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { createIdempotencyKey } from "@bolsa/shared";
import { absentDataLabel } from "@/components/absent-data";
import {
  Dialog,
  DialogTabs,
  FieldRow,
  checkboxClassName,
  inputClassName,
} from "@/components/ui/dialog";
import { ExpiryDateTimeField } from "@/components/ui/expiry-datetime-field";
import { defaultExpiryFromNow } from "@/lib/datetime-input";
import { formatPrice } from "@/features/charts/chart-utils";
import { parseLocalizedNumber } from "@/lib/format";
import {
  useActiveAccount,
  useActiveAccountSettings,
} from "@/features/accounts/use-active-account";
import { useEffectiveBrokerVenue } from "@/features/accounts/use-effective-broker-venue";
import { useMesaEntriesBlocked } from "@/features/mesa/use-mesa-entries-blocked";
import { TradeConfirmPanel } from "@/features/trading/trade-confirm-panel";
import { TradeFeeBreakdown } from "@/features/trading/trade-fee-breakdown";
import { useTradeNotional } from "@/features/trading/use-trade-notional";
import { linkTradeToMandate } from "@/features/platform/operating-mandate";
import { pushMandateToServer } from "@/features/platform/operating-mandate-sync";
import {
  adoptTopStrategy,
  describeOpeningVeto,
  isMissingMandateVeto,
  openingVetoReasons,
  type OpeningVetoHint,
} from "@/features/trading/opening-veto";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";
import { usePendingOrders } from "@/features/trading/use-pending-orders";
import { useTradePreferencesStore } from "@/stores/trade-preferences-store";
import { useTradingUiStore } from "@/stores/trading-ui-store";
import type { OrderDialogPreset } from "@/stores/trading-ui-store";
import {
  ENTRIES_BLOCKED_CTA_LABEL,
  ENTRIES_BLOCKED_PROPOSE_MSG,
} from "@bolsa/shared";

type OrderMode = "market" | "stop_limit";
type SizeMode = "volume" | "value";
type PendingConfirm =
  | { kind: "market"; side: "buy" | "sell" }
  | { kind: "pending"; side: "buy" | "sell" };

export function OrderDialog() {
  const instrument = useTradingUiStore((s) => s.orderInstrument);
  const orderPreset = useTradingUiStore((s) => s.orderPreset);
  const orderSideHint = useTradingUiStore((s) => s.orderSideHint);
  const close = useTradingUiStore((s) => s.closeOrderDialog);
  const addPendingOrder = usePendingOrders().addPendingOrder;
  const queryClient = useQueryClient();
  const confirmBeforeTrade = useTradePreferencesStore(
    (s) => s.confirmBeforeTrade,
  );
  const {
    settings,
    currency: accountCurrency,
    accountName,
  } = useActiveAccountSettings();
  const { effectiveAccountId } = useActiveAccount();
  const { entriesBlocked } = useMesaEntriesBlocked();
  const brokerVenue = useEffectiveBrokerVenue();
  const [mode, setMode] = useState<OrderMode>("market");
  const [sizeMode, setSizeMode] = useState<SizeMode>("volume");
  const [volume, setVolume] = useState("10");
  const [value, setValue] = useState("1000");
  const [limitPrice, setLimitPrice] = useState("");
  const [useExpiry, setUseExpiry] = useState(false);
  const [expiryDate, setExpiryDate] = useState("");
  const [expiryTime, setExpiryTime] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [veto, setVeto] = useState<OpeningVetoHint | null>(null);
  const [vetoCanAdopt, setVetoCanAdopt] = useState(false);
  const [adopting, setAdopting] = useState(false);
  const retryRef = useRef<(() => void) | null>(null);
  const [pendingConfirm, setPendingConfirm] = useState<PendingConfirm | null>(
    null,
  );

  // V2.88.85+ (H1 UX) — preset al abrir desde la CTA de salida MANUAL:
  // precarga volumen + lado y pre-arma la firma humana (no ejecuta sola).
  const appliedPresetRef = useRef<OrderDialogPreset | null>(null);
  useEffect(() => {
    if (!orderPreset) {
      appliedPresetRef.current = null;
      return;
    }
    if (appliedPresetRef.current === orderPreset) return;
    appliedPresetRef.current = orderPreset;
    setMode("market");
    setSizeMode("volume");
    setVolume(String(orderPreset.quantity));
    setError(null);
    setPendingConfirm({ kind: "market", side: orderPreset.side });
  }, [orderPreset]);

  // V/C del gráfico: abrir limpio y solo orientar el lado. El preset de la CTA
  // de salida mantiene su pre-armado explícito (no se pisa con este efecto).
  useEffect(() => {
    if (!orderSideHint || orderPreset) return;
    setPendingConfirm(null);
    setError(null);
  }, [orderSideHint, orderPreset]);

  const lastPrice = instrument?.meta.lastClose ?? 0;
  const instrumentCurrency = instrument?.currency ?? accountCurrency;

  function resolveQuantity() {
    if (sizeMode === "volume") {
      const parsedVolume = parseLocalizedNumber(volume);
      return parsedVolume !== null && parsedVolume > 0 ? parsedVolume : 0;
    }
    const amount = parseLocalizedNumber(value) ?? 0;
    return lastPrice > 0 ? Math.floor(amount / lastPrice) : 0;
  }

  const qty = resolveQuantity();
  const executionPrice =
    pendingConfirm?.kind === "pending"
      ? parseLocalizedNumber(limitPrice) || lastPrice
      : lastPrice;

  const { needsFx, fxLabel, notionalAccount, isFxLoading, yahooSymbol } =
    useTradeNotional(instrumentCurrency, accountCurrency, qty, executionPrice);

  const tradeMutation = useMutation({
    mutationFn: async (body: {
      instrumentId: string;
      type: "buy" | "sell";
      quantity: number;
      price: number;
      idempotencyKey: string;
    }) => {
      // DS-03: el gate se evalúa contra PostgreSQL. El mandato vive en
      // localStorage con push diferido (400 ms), así que adoptar y operar
      // seguido vetaba con `account_mandate:no_open_tenure`. Se fuerza el push
      // antes de enviar la orden (idempotente; best-effort si la API no responde).
      if (effectiveAccountId) {
        try {
          await pushMandateToServer(effectiveAccountId);
        } catch {
          /* el gate responderá con el motivo real si falta */
        }
      }
      return api.executeTrade(body);
    },
    onSuccess: async (res, vars) => {
      const txId = res?.data?.transaction?.id;
      if (txId && effectiveAccountId) {
        linkTradeToMandate({
          transactionId: txId,
          instrumentId: vars.instrumentId,
          accountId: effectiveAccountId,
        });
      }
      await queryClient.invalidateQueries({ queryKey: ["portfolio"] });
      await queryClient.invalidateQueries({ queryKey: ["transactions"] });
      await queryClient.invalidateQueries({ queryKey: ["ledger"] });
      await queryClient.invalidateQueries({ queryKey: ["account-summary"] });
      retryRef.current = null;
      setPendingConfirm(null);
      close();
    },
    onError: (err: Error) => {
      setError(err.message);
      setVeto(describeOpeningVeto(openingVetoReasons(err)));
      setVetoCanAdopt(isMissingMandateVeto(err));
    },
  });

  if (!instrument) return null;

  const activeInstrument = instrument;
  const estValueInstrument =
    sizeMode === "volume"
      ? qty * lastPrice
      : (parseLocalizedNumber(value) ?? 0);
  const feeNotional =
    notionalAccount != null && Number.isFinite(notionalAccount)
      ? notionalAccount
      : qty * lastPrice;

  function validateOrder(): string | null {
    if (!Number.isFinite(qty) || qty <= 0) return "Indica un volumen válido.";
    if (mode === "market" && lastPrice <= 0)
      return "No hay precio de referencia para ejecutar.";
    if (mode === "stop_limit") {
      const limit = parseLocalizedNumber(limitPrice);
      if (limit === null || limit <= 0)
        return "Indica un precio límite válido.";
    }
    if (needsFx && isFxLoading)
      return "Espera el tipo de cambio para confirmar.";
    if (needsFx && notionalAccount == null)
      return "No se pudo obtener el tipo de cambio.";
    return null;
  }

  function executeMarket(side: "buy" | "sell") {
    retryRef.current = () => executeMarket(side);
    setVeto(null);
    setVetoCanAdopt(false);
    tradeMutation.mutate({
      instrumentId: activeInstrument.id,
      type: side,
      quantity: qty,
      price: lastPrice,
      idempotencyKey: createIdempotencyKey(),
    });
  }

  /**
   * Desbloqueo guiado del veto DS-03: adopta el Finalista TOP #1, espera el push
   * a la BD y repite exactamente la orden que falló.
   */
  async function adoptAndRetry() {
    if (!effectiveAccountId) {
      setError("Selecciona una cuenta activa.");
      return;
    }
    setAdopting(true);
    const res = await adoptTopStrategy({
      instrumentId: activeInstrument.id,
      accountId: effectiveAccountId,
    });
    setAdopting(false);
    if (!res.ok) {
      setError(res.reason);
      return;
    }
    setError(null);
    setVeto(null);
    setVetoCanAdopt(false);
    retryRef.current?.();
  }

  async function executePending(side: "buy" | "sell") {
    const limit = parseLocalizedNumber(limitPrice) ?? 0;
    const expiryAt =
      useExpiry && expiryDate
        ? new Date(`${expiryDate}T${expiryTime || "23:59"}:00`).toISOString()
        : null;

    try {
      await addPendingOrder({
        instrumentId: activeInstrument.id,
        symbol: activeInstrument.symbol,
        side,
        quantity: qty,
        limitPrice: limit,
        expiryAt,
      });
      setPendingConfirm(null);
      close();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo registrar la orden pendiente.",
      );
    }
  }

  function requestAction(side: "buy" | "sell") {
    setError(null);
    if (side === "buy" && entriesBlocked) {
      setError(ENTRIES_BLOCKED_PROPOSE_MSG);
      return;
    }
    const validationError = validateOrder();
    if (validationError) {
      setError(validationError);
      return;
    }

    const action: PendingConfirm =
      mode === "market" ? { kind: "market", side } : { kind: "pending", side };

    if (confirmBeforeTrade) {
      setPendingConfirm(action);
      return;
    }

    if (mode === "market") {
      executeMarket(side);
    } else {
      void executePending(side);
    }
  }

  function confirmPendingAction() {
    if (!pendingConfirm) return;
    if (pendingConfirm.side === "buy" && entriesBlocked) {
      setError(ENTRIES_BLOCKED_PROPOSE_MSG);
      setPendingConfirm(null);
      return;
    }
    if (pendingConfirm.kind === "market") {
      executeMarket(pendingConfirm.side);
    } else {
      void executePending(pendingConfirm.side);
    }
  }

  const busy = tradeMutation.isPending;

  if (pendingConfirm) {
    return (
      <Dialog
        open
        onClose={() => {
          if (!busy) setPendingConfirm(null);
        }}
        title={`Confirmar — ${activeInstrument.symbol}`}
        description={activeInstrument.name}
        className="max-w-md"
      >
        <TradeConfirmPanel
          details={{
            symbol: activeInstrument.symbol,
            name: activeInstrument.name,
            side: pendingConfirm.side,
            quantity: qty,
            price: executionPrice,
            instrumentCurrency,
            accountCurrency,
            accountName,
            notional: feeNotional,
            settings,
            isFxConversion: needsFx,
            orderLabel:
              pendingConfirm.kind === "pending"
                ? `${pendingConfirm.side === "buy" ? "Compra" : "Venta"} a precio`
                : undefined,
          }}
          error={veto ? `${veto.title}. ${veto.action}` : error}
          isPending={busy}
          venue={brokerVenue}
          onConfirm={confirmPendingAction}
          onCancel={() => setPendingConfirm(null)}
        />
      </Dialog>
    );
  }

  return (
    <Dialog
      open
      onClose={close}
      title={`Operar — ${activeInstrument.symbol}`}
      description={activeInstrument.name}
      className="max-w-lg"
    >
      <p className="mb-3 text-xs text-muted-foreground">
        Último: {lastPrice ? formatPrice(lastPrice) : absentDataLabel()} ·{" "}
        {instrumentCurrency}
      </p>

      <DialogTabs
        tabs={[
          { id: "market", label: "Orden de mercado" },
          { id: "stop_limit", label: "Orden pendiente a precio" },
        ]}
        active={mode}
        onChange={(id) => setMode(id as OrderMode)}
      />

      {mode === "stop_limit" && (
        <div className="mb-4 space-y-3">
          <p className="text-[10px] text-muted-foreground">
            No es un stop de posición: solo se ejecuta si el mercado alcanza
            este precio. El stop del plan vive en la posición (cuando exista),
            no aquí.
          </p>
          <FieldRow label="Precio límite">
            <input
              className={inputClassName}
              value={limitPrice}
              onChange={(e) => setLimitPrice(e.target.value)}
              placeholder="0,00"
            />
          </FieldRow>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className={checkboxClassName}
              checked={useExpiry}
              onChange={(e) => {
                const checked = e.target.checked;
                setUseExpiry(checked);
                if (checked) {
                  const defaults = defaultExpiryFromNow();
                  setExpiryDate(defaults.date);
                  setExpiryTime(defaults.time);
                }
              }}
            />
            Fecha de vencimiento
          </label>
          {useExpiry && (
            <ExpiryDateTimeField
              date={expiryDate}
              time={expiryTime}
              onDateChange={setExpiryDate}
              onTimeChange={setExpiryTime}
            />
          )}
        </div>
      )}

      <div className="mb-4 space-y-3">
        <div className="flex gap-2 text-xs">
          <button
            type="button"
            onClick={() => setSizeMode("volume")}
            className={cn(
              "rounded px-2 py-1",
              sizeMode === "volume"
                ? "bg-primary text-primary-foreground"
                : "bg-muted",
            )}
          >
            Volumen (acciones)
          </button>
          <button
            type="button"
            onClick={() => setSizeMode("value")}
            className={cn(
              "rounded px-2 py-1",
              sizeMode === "value"
                ? "bg-primary text-primary-foreground"
                : "bg-muted",
            )}
          >
            Valor mercado ({accountCurrency})
          </button>
        </div>
        {sizeMode === "volume" ? (
          <FieldRow
            label="Volumen"
            hint={`Valor estimado: ${Number.isFinite(estValueInstrument) ? formatPrice(estValueInstrument) : absentDataLabel()} ${instrumentCurrency}${notionalAccount != null ? ` ≈ ${formatPrice(notionalAccount)} ${accountCurrency}` : ""}`}
          >
            <input
              className={inputClassName}
              value={volume}
              onChange={(e) => setVolume(e.target.value)}
            />
          </FieldRow>
        ) : (
          <FieldRow
            label={`Valor mercado (${accountCurrency})`}
            hint={`Acciones aprox.: ${lastPrice > 0 && Number.isFinite(estValueInstrument) ? Math.floor(estValueInstrument / lastPrice) : absentDataLabel()}`}
          >
            <input
              className={inputClassName}
              value={value}
              onChange={(e) => setValue(e.target.value)}
            />
          </FieldRow>
        )}
      </div>

      <div className="mb-4 space-y-2 rounded border border-border bg-muted/20 p-3">
        {accountName && (
          <p className="text-[10px] text-muted-foreground">
            Cuenta: <span className="text-foreground">{accountName}</span> (
            {accountCurrency})
          </p>
        )}
        <TradeFeeBreakdown
          notional={feeNotional}
          settings={settings}
          currency={accountCurrency}
          isFxConversion={needsFx}
        />
        <p className="text-[10px] text-muted-foreground">
          Divisa instrumento: {instrumentCurrency}
          {" · "}
          Tipo de cambio: {needsFx ? fxLabel : `1,00 (${accountCurrency})`}
          {needsFx && yahooSymbol && (
            <span className="ml-1 opacity-60">· {yahooSymbol}</span>
          )}
        </p>
        {!confirmBeforeTrade && (
          <p className="text-[10px] text-amber-600/90">
            Confirmación desactivada — la orden se ejecutará al pulsar
            Compra/Venta.
          </p>
        )}
      </div>

      {error && (
        <div
          role="alert"
          data-testid="order-error"
          className="mb-3 space-y-2 rounded border border-destructive/40 bg-destructive/5 px-3 py-2"
        >
          <p className="text-xs font-semibold text-destructive">
            {veto ? veto.title : error}
          </p>
          <p className="text-[11px] text-muted-foreground">
            {veto ? veto.action : error}
          </p>
          {veto && (
            <p className="text-[10px] text-muted-foreground/80">
              Detalle del gate: {error}
            </p>
          )}
          {vetoCanAdopt && (
            <button
              type="button"
              disabled={adopting || busy}
              data-testid="order-adopt-top-retry"
              onClick={() => void adoptAndRetry()}
              className="rounded bg-primary px-2 py-1 text-[11px] font-semibold text-primary-foreground disabled:opacity-50"
            >
              {adopting
                ? "Adoptando estrategia…"
                : "Adoptar estrategia TOP #1 y reintentar"}
            </button>
          )}
        </div>
      )}

      {orderSideHint && (
        <p
          id="order-side-hint"
          data-testid="order-side-hint"
          data-side={orderSideHint}
          className="mb-2 rounded border border-primary/30 bg-primary/5 px-2 py-1 text-[11px] text-muted-foreground"
        >
          Lado preseleccionado:{" "}
          <span className="font-semibold text-foreground">
            {orderSideHint === "buy" ? "Compra" : "Venta"}
          </span>
          . Revisa el volumen; la confirmación sigue siendo tuya.
        </p>
      )}

      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          disabled={busy}
          data-testid="order-side-sell"
          data-side-hint={orderSideHint === "sell" ? "true" : undefined}
          aria-describedby={orderSideHint ? "order-side-hint" : undefined}
          autoFocus={orderSideHint === "sell"}
          className={cn(
            "rounded-lg bg-red-600/90 py-3 text-sm font-semibold text-white hover:bg-red-600 disabled:opacity-50",
            orderSideHint === "sell" &&
              "ring-2 ring-red-400 ring-offset-2 ring-offset-background",
          )}
          onClick={() => requestAction("sell")}
        >
          {mode === "market" ? "VENTA" : "VENTA A PRECIO"}{" "}
          {lastPrice ? formatPrice(lastPrice) : ""}
        </button>
        <button
          type="button"
          disabled={busy || entriesBlocked}
          title={entriesBlocked ? ENTRIES_BLOCKED_PROPOSE_MSG : undefined}
          data-testid="order-side-buy"
          data-side-hint={orderSideHint === "buy" ? "true" : undefined}
          aria-describedby={orderSideHint ? "order-side-hint" : undefined}
          autoFocus={orderSideHint === "buy" && !entriesBlocked}
          className={cn(
            "rounded-lg bg-emerald-600/90 py-3 text-sm font-semibold text-white hover:bg-emerald-600 disabled:opacity-50",
            orderSideHint === "buy" &&
              "ring-2 ring-emerald-400 ring-offset-2 ring-offset-background",
          )}
          onClick={() => requestAction("buy")}
        >
          {entriesBlocked
            ? ENTRIES_BLOCKED_CTA_LABEL
            : mode === "market"
              ? "COMPRA"
              : "COMPRA A PRECIO"}{" "}
          {!entriesBlocked && lastPrice ? formatPrice(lastPrice) : ""}
        </button>
      </div>
    </Dialog>
  );
}

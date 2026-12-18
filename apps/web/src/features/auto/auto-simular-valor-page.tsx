/**
 * AUTO · SIMULAR VALOR — viaje en el tiempo DÍA-D → hoy para un valor de CARTERA o ESTUDIO.
 *
 * Igual que «Verificar D→hoy» de Backtesting, pero con la operativa COMPLETA de la APP
 * (Sim Walk: política congelada, régimen, vetos, cupos, reselección top-K): se fija un
 * DÍA-D, AUTO opera día a día hasta hoy en dinero virtual y la película muestra qué hizo y
 * con qué resultado. Al final, la realimentación propone (no impone) ajustes para hoy.
 *
 * URL: `?symbol=SYM&diaD=YYYY-MM-DD&instrumentId=…&from=cartera|estudio|lista|monitor`.
 */

import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";

import { ESTUDIO_LIST_ID } from "@bolsa/shared";

import { AutoSectionHeading } from "@/components/layout/auto-workspace-layout";
import { Button } from "@/components/ui/button";
import { AUTO_SECTION_COPY } from "@/features/auto/auto-copy";
import {
  AUTO_CARTERA_PATH,
  type ValueDiaDSimOrigin,
} from "@/features/auto/auto-nav";
import { ValueDiaDBanner } from "@/features/auto-sim-walk/value-dia-d-banner";
import { ValueDiaDSimulator } from "@/features/auto-sim-walk/value-dia-d-simulator";
import { positionOpenDateFromTransactions } from "@/features/auto-sim-walk/sim-walk-to-replay";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useActiveAccountQueryKey } from "@/stores/active-account-store";
import { useValueDiaDSessionStore } from "@/stores/value-dia-d-session-store";

const ORIGIN_LABEL: Record<ValueDiaDSimOrigin, string> = {
  cartera: "Cartera",
  estudio: "Estudio",
  lista: "Lista",
  monitor: "Monitor",
};

function isIsoDate(value: string | null): value is string {
  return Boolean(value && /^\d{4}-\d{2}-\d{2}$/.test(value));
}

type PickerOption = {
  symbol: string;
  instrumentId: string;
  name: string;
  origin: "cartera" | "estudio";
};

export function AutoSimularValorPage() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const accountScope = useActiveAccountQueryKey();
  const symbol = params.get("symbol")?.trim().toUpperCase() || null;
  const diaDParam = params.get("diaD");
  const instrumentIdParam = params.get("instrumentId")?.trim() || null;
  const fromParam = params.get("from") as ValueDiaDSimOrigin | null;
  const [manualSymbol, setManualSymbol] = useState("");

  const fullBleed = useValueDiaDSessionStore(
    (s) => s.session?.fullBleed ?? false,
  );
  const closeSession = useValueDiaDSessionStore((s) => s.close);
  useEffect(() => () => closeSession(), [closeSession]);
  useEffect(() => {
    if (!symbol) closeSession();
  }, [symbol, closeSession]);

  const portfolioQuery = useQuery({
    queryKey: ["portfolio", accountScope],
    queryFn: () => api.getPortfolio(),
    staleTime: 15_000,
  });
  const estudioQuery = useQuery({
    queryKey: ["list-quotes", ESTUDIO_LIST_ID],
    queryFn: () => api.getListQuotes(ESTUDIO_LIST_ID),
    staleTime: 30_000,
  });

  const options: PickerOption[] = useMemo(() => {
    const out: PickerOption[] = [];
    const seen = new Set<string>();
    for (const pos of portfolioQuery.data?.data.positions ?? []) {
      const sym = pos.symbol.trim().toUpperCase();
      if (seen.has(sym)) continue;
      seen.add(sym);
      out.push({
        symbol: sym,
        instrumentId: pos.instrumentId,
        name: pos.name,
        origin: "cartera",
      });
    }
    for (const item of estudioQuery.data?.data ?? []) {
      const sym = item.symbol.trim().toUpperCase();
      if (seen.has(sym)) continue;
      seen.add(sym);
      out.push({
        symbol: sym,
        instrumentId: item.id,
        name: item.name,
        origin: "estudio",
      });
    }
    return out;
  }, [portfolioQuery.data, estudioQuery.data]);

  const known = symbol
    ? (options.find((opt) => opt.symbol === symbol) ?? null)
    : null;
  const inPortfolio = known?.origin === "cartera";

  const searchQuery = useQuery({
    queryKey: ["instrument-search", symbol],
    queryFn: () => api.searchInstruments(symbol as string),
    enabled: Boolean(symbol && !instrumentIdParam && !known),
    staleTime: 60_000,
  });
  const searchedId =
    searchQuery.data?.catalog.find(
      (item) => item.symbol.trim().toUpperCase() === symbol,
    )?.id ?? null;
  const instrumentId = instrumentIdParam ?? known?.instrumentId ?? searchedId;

  const pickerFailed = portfolioQuery.isError || estudioQuery.isError;
  const pickerLoading = portfolioQuery.isLoading || estudioQuery.isLoading;
  const pickerFailedSources =
    portfolioQuery.isError && estudioQuery.isError
      ? "Cartera ni Estudio"
      : portfolioQuery.isError
        ? "Cartera"
        : "Estudio";

  const transactionsQuery = useQuery({
    queryKey: ["portfolio-transactions", accountScope, 500],
    queryFn: () => api.getTransactions(500),
    enabled: Boolean(symbol && inPortfolio && !isIsoDate(diaDParam)),
    staleTime: 30_000,
  });
  const openDate = useMemo(() => {
    if (!symbol || !transactionsQuery.data) return null;
    return positionOpenDateFromTransactions(
      transactionsQuery.data.data,
      instrumentId,
      symbol,
    );
  }, [symbol, instrumentId, transactionsQuery.data]);

  const defaultDiaD = isIsoDate(diaDParam) ? diaDParam : openDate;
  const defaultDiaDNote = isIsoDate(diaDParam)
    ? fromParam === "cartera"
      ? `DÍA-D = fecha de apertura de la posición (${diaDParam}).`
      : `DÍA-D recibido desde ${fromParam ? ORIGIN_LABEL[fromParam] : "el enlace"} (${diaDParam}).`
    : openDate
      ? `DÍA-D = fecha de apertura de tu posición en ${symbol} (${openDate}). Puedes cambiarlo.`
      : null;
  const waitingOpenDate =
    inPortfolio && !isIsoDate(diaDParam) && transactionsQuery.isLoading;

  const selectSymbol = (opt: {
    symbol: string;
    instrumentId?: string | null;
    origin?: ValueDiaDSimOrigin;
  }) => {
    const next = new URLSearchParams({ symbol: opt.symbol });
    if (opt.instrumentId) next.set("instrumentId", opt.instrumentId);
    if (opt.origin) next.set("from", opt.origin);
    setParams(next);
  };

  const exitToToday = () => {
    closeSession();
    if (fromParam === "cartera") navigate(AUTO_CARTERA_PATH);
    else setParams(new URLSearchParams());
  };

  return (
    <div
      className={cn(
        "space-y-4",
        fullBleed &&
          "fixed inset-0 z-50 overflow-auto bg-background p-4 shadow-2xl",
      )}
      data-testid="auto-simular-valor-page"
      data-full-bleed={fullBleed ? "true" : "false"}
    >
      {!fullBleed ? (
        <AutoSectionHeading
          title={AUTO_SECTION_COPY.simular.title}
          description={AUTO_SECTION_COPY.simular.description}
        />
      ) : null}

      <ValueDiaDBanner onExit={exitToToday} />

      {!fullBleed ? (
        <section
          className="space-y-2 rounded-lg border border-border bg-card px-4 py-3"
          data-testid="simular-valor-picker"
          aria-label="Elegir valor"
        >
          <p className="text-sm font-semibold">
            {symbol ? `Valor en estudio: ${symbol}` : "1 · Elige el valor"}
            {fromParam ? (
              <span className="ml-2 rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                desde {ORIGIN_LABEL[fromParam] ?? fromParam}
              </span>
            ) : null}
          </p>
          <div className="flex flex-wrap gap-1.5">
            {options.map((opt) => (
              <button
                key={opt.symbol}
                type="button"
                onClick={() => selectSymbol(opt)}
                className={cn(
                  "rounded-md border px-2 py-1 text-xs",
                  opt.symbol === symbol
                    ? "border-red-600 bg-red-600 text-white"
                    : "border-border hover:bg-accent",
                )}
                title={opt.name}
                data-testid={`simular-valor-option-${opt.symbol}`}
                data-origin={opt.origin}
              >
                {opt.symbol}
                <span className="ml-1 text-[9px] uppercase opacity-70">
                  {opt.origin === "cartera" ? "cartera" : "estudio"}
                </span>
              </button>
            ))}
            {options.length === 0 && !pickerLoading && pickerFailed ? (
              <p
                className="text-xs text-destructive"
                role="alert"
                data-testid="simular-valor-picker-error"
              >
                No se pudieron cargar los valores de {pickerFailedSources}.
                Puedes escribir un símbolo manualmente.
              </p>
            ) : null}
            {options.length === 0 && !pickerLoading && !pickerFailed ? (
              <p className="text-xs text-muted-foreground">
                No hay valores en Cartera ni en Estudio. Escribe un símbolo.
              </p>
            ) : null}
          </div>
          <form
            className="flex flex-wrap items-center gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              const sym = manualSymbol.trim().toUpperCase();
              if (sym) selectSymbol({ symbol: sym });
            }}
          >
            <input
              value={manualSymbol}
              onChange={(event) => setManualSymbol(event.target.value)}
              placeholder="Otro símbolo (p. ej. SAN)"
              className="w-48 rounded-md border border-border bg-background px-2 py-1 text-sm"
              aria-label="Símbolo"
              data-testid="simular-valor-symbol-input"
            />
            <Button type="submit" size="sm" variant="outline">
              Usar símbolo
            </Button>
          </form>
        </section>
      ) : null}

      {symbol ? (
        waitingOpenDate ? (
          <p className="text-xs text-muted-foreground">
            Buscando la fecha de apertura de tu posición en {symbol}…
          </p>
        ) : (
          <ValueDiaDSimulator
            key={`${symbol}-${defaultDiaD ?? "default"}`}
            symbol={symbol}
            defaultDiaD={defaultDiaD}
            defaultDiaDNote={defaultDiaDNote}
            instrumentId={instrumentId}
            variant="page"
            origin={fromParam}
          />
        )
      ) : (
        <p
          className="rounded-lg border border-dashed border-border px-4 py-6 text-center text-sm text-muted-foreground"
          data-testid="simular-valor-empty"
        >
          Elige un valor de tu Cartera o de Estudio para viajar a su DÍA-D.
        </p>
      )}
    </div>
  );
}

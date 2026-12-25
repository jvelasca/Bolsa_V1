/**
 * AUTO · SIMULAR VALOR — viaje en el tiempo DÍA-D → hoy para un valor de CARTERA o ESTUDIO.
 *
 * Estudio largo por valor: gate de calidad, horizonte 1 año / 5 años / máximo certificado,
 * contrafactual (reglas de hoy) o walk-forward (embudo ≤ D, opera #1). Distinto de
 * Verificar D→hoy del Laboratorio. Dinero virtual. Tras run certificable, realimentación
 * automática con diario.
 *
 * URL: `?symbol=SYM&diaD=YYYY-MM-DD&instrumentId=…&from=cartera|estudio|lista|monitor|mercado`.
 */

import { useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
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
import { invalidateDiaDDecisionQueries } from "@/features/auto-sim-walk/dia-d-feedback-cache";
import { ValueDiaDSimulator } from "@/features/auto-sim-walk/value-dia-d-simulator";
import {
  ESTUDIO_PREFLIGHT_QUERY_KEY,
  estudioPreflightBadge,
} from "@/features/auto-sim-walk/value-dia-d-preflight";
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
  mercado: "Mercado",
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
  const queryClient = useQueryClient();
  const accountScope = useActiveAccountQueryKey();
  const symbol = params.get("symbol")?.trim().toUpperCase() || null;
  const diaDParam = params.get("diaD");
  const instrumentIdParam = params.get("instrumentId")?.trim() || null;
  const fromParam = params.get("from") as ValueDiaDSimOrigin | null;
  const [manualSymbol, setManualSymbol] = useState("");
  const [pickerQuery, setPickerQuery] = useState("");
  const [showPicker, setShowPicker] = useState(false);

  useEffect(() => {
    if (!symbol) setShowPicker(false);
  }, [symbol]);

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
  const selectorT0 = useMemo(
    () =>
      isIsoDate(diaDParam) ? diaDParam : new Date().toISOString().slice(0, 10),
    [diaDParam],
  );
  const estudioPreflightQuery = useQuery({
    queryKey: [ESTUDIO_PREFLIGHT_QUERY_KEY, selectorT0],
    queryFn: async () => {
      if (typeof api.getDiaDSimPitPreflight !== "function") return null;
      return (
        (await api.getDiaDSimPitPreflight({
          universe: "estudio",
          t0: selectorT0,
        })) ?? null
      );
    },
    enabled: Boolean((estudioQuery.data?.data ?? []).length > 0),
    staleTime: 60_000,
  });
  const estudioPreflight = estudioPreflightQuery.data ?? null;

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

  const filteredOptions: PickerOption[] = useMemo(() => {
    const query = pickerQuery.trim().toLowerCase();
    const matched = query
      ? options.filter(
          (opt) =>
            opt.symbol.toLowerCase().includes(query) ||
            opt.name.toLowerCase().includes(query),
        )
      : options;
    if (known && !matched.some((opt) => opt.symbol === known.symbol)) {
      return [known, ...matched];
    }
    return matched;
  }, [options, pickerQuery, known]);
  const carteraOptions = filteredOptions.filter(
    (opt) => opt.origin === "cartera",
  );
  const estudioOptions = filteredOptions.filter(
    (opt) => opt.origin === "estudio",
  );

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
    setShowPicker(false);
  };

  const exitToToday = () => {
    closeSession();
    if (fromParam === "cartera") {
      navigate(AUTO_CARTERA_PATH);
      return;
    }
    if (fromParam === "mercado") {
      void invalidateDiaDDecisionQueries(queryClient);
      navigate("/trading");
      return;
    }
    setParams(new URLSearchParams());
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

      <ValueDiaDBanner
        onExit={exitToToday}
        exitLabel={fromParam === "mercado" ? "Volver a DECISIÓN" : undefined}
      />

      {!fullBleed && symbol && !showPicker ? (
        <section
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-card px-4 py-2.5"
          data-testid="simular-valor-active-value"
          aria-label="Valor seleccionado"
        >
          <p className="text-sm font-semibold">
            Valor en estudio: {symbol}
            {known?.name ? ` · ${known.name}` : ""}
            {fromParam ? (
              <span className="ml-2 rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                desde {ORIGIN_LABEL[fromParam] ?? fromParam}
              </span>
            ) : null}
          </p>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => setShowPicker(true)}
            data-testid="simular-valor-change"
          >
            Cambiar valor
          </Button>
        </section>
      ) : null}

      {!fullBleed && (!symbol || showPicker) ? (
        <section
          className="space-y-2 rounded-lg border border-border bg-card px-4 py-3"
          data-testid="simular-valor-picker"
          aria-label="Elegir valor"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-semibold">
              {symbol
                ? `Valor en estudio: ${symbol}${known?.name ? ` · ${known.name}` : ""}`
                : "1 · Elige el valor"}
              {fromParam ? (
                <span className="ml-2 rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                  desde {ORIGIN_LABEL[fromParam] ?? fromParam}
                </span>
              ) : null}
            </p>
            {symbol ? (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => setShowPicker(false)}
                data-testid="simular-valor-picker-close"
              >
                Listo
              </Button>
            ) : null}
          </div>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
            <label className="min-w-[12rem] flex-1 text-xs">
              Buscar en Cartera o Estudio
              <input
                value={pickerQuery}
                onChange={(event) => setPickerQuery(event.target.value)}
                placeholder="Símbolo o nombre (p. ej. ACS)"
                className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1 text-sm"
                aria-label="Buscar valor"
                data-testid="simular-valor-search"
              />
            </label>
            <label className="min-w-[16rem] flex-[2] text-xs">
              Listado de valores
              <select
                className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1 text-sm"
                size={8}
                value={symbol ?? ""}
                aria-label="Elegir valor de Cartera o Estudio"
                data-testid="simular-valor-listbox"
                onChange={(event) => {
                  const nextSymbol = event.target.value.trim().toUpperCase();
                  const opt = options.find((row) => row.symbol === nextSymbol);
                  if (opt) selectSymbol(opt);
                }}
              >
                <option value="" disabled>
                  {pickerLoading ? "Cargando valores…" : "Selecciona un valor"}
                </option>
                {carteraOptions.length > 0 ? (
                  <optgroup label="Cartera">
                    {carteraOptions.map((opt) => (
                      <option
                        key={`cartera-${opt.symbol}`}
                        value={opt.symbol}
                        data-testid={`simular-valor-option-${opt.symbol}`}
                        data-origin={opt.origin}
                      >
                        {opt.symbol} · {opt.name}
                      </option>
                    ))}
                  </optgroup>
                ) : null}
                {estudioOptions.length > 0 ? (
                  <optgroup label="Estudio">
                    {estudioOptions.map((opt) => {
                      const badge = estudioPreflightBadge(estudioPreflight, {
                        symbol: opt.symbol,
                        instrumentId: opt.instrumentId,
                      });
                      return (
                        <option
                          key={`estudio-${opt.symbol}`}
                          value={opt.symbol}
                          data-testid={`simular-valor-option-${opt.symbol}`}
                          data-origin={opt.origin}
                          data-pit-status={
                            badge.ready === true
                              ? "ready"
                              : badge.ready === false
                                ? "blocked"
                                : undefined
                          }
                          title={badge.reason ?? undefined}
                        >
                          {opt.symbol} · {opt.name}
                          {badge.label ? ` · ${badge.label}` : ""}
                        </option>
                      );
                    })}
                  </optgroup>
                ) : null}
              </select>
            </label>
          </div>
          {estudioPreflight && estudioOptions.length > 0 ? (
            <p
              className="text-[11px] text-muted-foreground"
              data-testid="simular-valor-estudio-preflight-summary"
            >
              Preflight PIT de Estudio ({estudioPreflight.t0}):{" "}
              {estudioPreflight.summary.ready}/{estudioPreflight.summary.total}{" "}
              listos · {estudioPreflight.summary.blocked} con «Sin dato
              todavía».
            </p>
          ) : null}
          {options.length === 0 && !pickerLoading && pickerFailed ? (
            <p
              className="text-xs text-destructive"
              role="alert"
              data-testid="simular-valor-picker-error"
            >
              No se pudieron cargar los valores de {pickerFailedSources}. Puedes
              escribir un símbolo manualmente.
            </p>
          ) : null}
          {options.length === 0 && !pickerLoading && !pickerFailed ? (
            <p className="text-xs text-muted-foreground">
              No hay valores en Cartera ni en Estudio. Escribe un símbolo.
            </p>
          ) : null}
          {options.length > 0 && filteredOptions.length === 0 ? (
            <p
              className="text-xs text-muted-foreground"
              data-testid="simular-valor-search-empty"
            >
              Ningún valor de Cartera o Estudio coincide con «
              {pickerQuery.trim()}».
            </p>
          ) : null}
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
          Elige un valor en el listado de Cartera o Estudio, o búscalo, para
          viajar a su DÍA-D.
        </p>
      )}
    </div>
  );
}

/**
 * Detalle de una cuenta en el hub Cuentas (resumen · posiciones · movimientos · config).
 *
 * Pestaña Config incluye bloque **Operativa** (`DemoBookModePanel`: Manual/SEMI/AUTO)
 * para la cuenta activa. Deep-link desde barra de estado Trading:
 * `/accounts?selected=<id>&tab=config&focus=operativa`.
 *
 * @see docs/engineering/estudio-process-status-ui-2026-08-06.md §6
 * @see docs/engineering/demo-operating-modes-brief-2026-08-03.md
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDownToLine,
  ArrowUpFromLine,
  FileJson,
  FileSpreadsheet,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { createIdempotencyKey } from "@bolsa/shared";
import type { InvestmentAccountDto, LedgerEntryDto } from "@bolsa/shared";
import {
  POLICY_TEMPLATE_LABELS,
  describeCommissionPreset,
  describeCommissionProfile,
  describeTaxProfile,
  formatLedgerEntryLabel,
  ledgerAmountTone,
  ledgerEntryHint,
} from "@bolsa/shared";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { inputClassName } from "@/components/ui/dialog";
import { IconButton } from "@/components/ui/icon-button";
import { AccountInvestorProfileSelect } from "@/features/accounts/account-investor-profile-select";
import { AccountSettingsDialog } from "@/features/accounts/account-settings-dialog";
import {
  exportLedgerCsv,
  exportLedgerJson,
  fetchAllLedgerEntries,
} from "@/features/accounts/ledger-export";
import { formatPaperLabEvidence } from "@/features/accounts/paper-lab-evidence";
import { PAPER_PATH_LAB } from "@/features/settings/paper-paths-copy";
import { useActivateAccount } from "@/features/accounts/use-active-account";
import { formatPrice } from "@/features/charts/chart-utils";
import {
  ABSENT_DATA_NOT_AVAILABLE,
  absentDataLabel,
} from "@/components/absent-data";
import { DemoBookModePanel } from "@/features/trading/demo-book-mode-panel";
import { api } from "@/lib/api";
import { formatDateTimeCompact, parseLocalizedNumber } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useActiveAccountStore } from "@/stores/active-account-store";

type DetailTab = "resumen" | "posiciones" | "movimientos" | "config";

type AccountDetailPanelProps = {
  account: InvestmentAccountDto;
  onDelete: () => void;
  /** Deep-link desde barra de estado (`?tab=config`). */
  initialTab?: DetailTab;
  /** Resalta bloque Operativa (`?focus=operativa`). */
  focus?: string | null;
};

function parseDetailTab(raw: string | null | undefined): DetailTab | null {
  if (
    raw === "resumen" ||
    raw === "posiciones" ||
    raw === "movimientos" ||
    raw === "config"
  ) {
    return raw;
  }
  return null;
}

export function AccountDetailPanel({
  account,
  onDelete,
  initialTab,
  focus,
}: AccountDetailPanelProps) {
  const queryClient = useQueryClient();
  const activeAccountId = useActiveAccountStore((s) => s.activeAccountId);
  const activateAccount = useActivateAccount();
  const isWorkingAccount = activeAccountId === account.id;
  const [tab, setTab] = useState<DetailTab>(
    () => parseDetailTab(initialTab) ?? "resumen",
  );
  const [editName, setEditName] = useState(account.name);
  const [editDescription, setEditDescription] = useState(
    account.description ?? "",
  );
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [cashTab, setCashTab] = useState<"deposit" | "withdraw">("deposit");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // CTA-D4: «Usar ahora» no tenía canal de error; un 4xx/5xx quedaba invisible.
  const [activateError, setActivateError] = useState<string | null>(null);
  // CTA-D6: el backend ignora un nombre vacío, así que la UI no puede decir «guardado».
  const [nameError, setNameError] = useState<string | null>(null);
  const [exportingLedger, setExportingLedger] = useState(false);
  // F1 (R-10): key de idempotencia cacheada por operación de depósito/retirada en
  // curso. Se genera al disparar el movimiento y se reutiliza en retries del mismo
  // intento; se limpia al confirmar éxito o al cambiar de tipo de movimiento.
  const cashIdemKeyRef = useRef<string | null>(null);
  const operativaRef = useRef<HTMLDivElement>(null);
  const profileRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    cashIdemKeyRef.current = null;
  }, [cashTab]);

  const isClosed = account.status === "closed";
  const isSimulated = account.type === "simulated";
  const isPaper = account.type === "paper";

  useEffect(() => {
    setEditName(account.name);
    setEditDescription(account.description ?? "");
    setError(null);
    setMessage(null);
    setActivateError(null);
    setNameError(null);
  }, [account.id, account.name, account.description]);

  useEffect(() => {
    const next = parseDetailTab(initialTab);
    if (next) setTab(next);
  }, [initialTab, account.id]);

  useEffect(() => {
    if (tab !== "config") return;
    const target =
      focus === "operativa"
        ? operativaRef.current
        : focus === "perfil"
          ? profileRef.current
          : null;
    if (!target) return;
    const t = window.setTimeout(() => {
      target.scrollIntoView({
        behavior: "smooth",
        block: "nearest",
      });
    }, 80);
    return () => window.clearTimeout(t);
  }, [tab, focus, account.id]);

  // `?focus=perfil` es un deep-link al bloque de asignación: si no se pidió otra pestaña,
  // abre Configuración directamente.
  useEffect(() => {
    if (focus === "perfil" && !parseDetailTab(initialTab)) setTab("config");
  }, [focus, initialTab, account.id]);

  // COM-D10: deep-link `/accounts?selected=<id>&tab=config&focus=fiscal` abre el
  // diálogo de configuración directamente en la pestaña Fiscal, en vez de obligar a
  // buscar el botón «Editar comisiones y fiscal».
  useEffect(() => {
    if (tab !== "config" || focus !== "fiscal") return;
    if (isClosed) return;
    setSettingsOpen(true);
  }, [tab, focus, account.id, isClosed]);

  const summaryQuery = useQuery({
    queryKey: ["account-summary", account.id],
    queryFn: async () => (await api.getAccountSummary(account.id)).data,
  });

  const profilesQuery = useQuery({
    queryKey: ["investor-profiles"],
    queryFn: async () => (await api.listInvestorProfiles()).data,
  });

  const portfolioQuery = useQuery({
    queryKey: ["portfolio", account.id],
    // CTA-D1: el header debe ser el de ESTA cuenta. Sin argumento, el middleware
    // inyecta el de la cuenta Activa y la pestaña pintaba la cartera de otra.
    queryFn: () => api.getPortfolio(account.id),
    enabled: !isClosed,
  });

  const ledgerQuery = useQuery({
    queryKey: ["ledger", account.id],
    queryFn: async () => (await api.getAccountLedger(account.id, 30)).data,
  });

  const summary = summaryQuery.data;
  const portfolio = portfolioQuery.data?.data;
  const ledger = ledgerQuery.data ?? [];

  // CTA-D8: un fallo de lectura no es «dato ausente» ni «lista vacía». La cuenta
  // cerrada tampoco tiene resumen/posiciones (la API resuelve solo cuentas activas),
  // pero conserva el historial de movimientos.
  const figuresUnavailable = isClosed || summaryQuery.isError;
  const figuresAbsentKind = figuresUnavailable
    ? ("not_available" as const)
    : ("not_measured" as const);

  const activeProfile =
    (profilesQuery.data ?? []).find(
      (p) => p.profileId === account.activeProfileId,
    ) ?? null;
  const activeProfileTemplate = activeProfile
    ? (POLICY_TEMPLATE_LABELS[
        activeProfile.selectedPolicyTemplateId as keyof typeof POLICY_TEMPLATE_LABELS
      ] ?? activeProfile.selectedPolicyTemplateId)
    : null;

  function goToProfileBlock() {
    setTab("config");
    window.setTimeout(() => {
      profileRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "nearest",
      });
    }, 80);
  }

  /** CTA-D4: activar es una escritura explícita con éxito Y fallo visibles. */
  function handleActivate() {
    setActivateError(null);
    setMessage(null);
    void activateAccount.mutateAsync(account.id).then(
      () => {
        setMessage("Cuenta Activa cambiada. Se restaurará al reabrir la app.");
      },
      (err: unknown) => {
        setActivateError(
          err instanceof Error
            ? err.message
            : "No se pudo cambiar la Cuenta Activa.",
        );
      },
    );
  }

  /** CTA-D6: el nombre vacío no viaja; el backend lo ignora y mentiría el «guardado». */
  function handleSaveData() {
    setError(null);
    setMessage(null);
    if (!editName.trim()) {
      setNameError("El nombre no puede estar vacío.");
      return;
    }
    setNameError(null);
    void updateMutation.mutateAsync();
  }

  async function handleExportLedger(format: "csv" | "json") {
    setExportingLedger(true);
    setError(null);
    try {
      const { entries, truncated } = await fetchAllLedgerEntries(
        async (limit, offset) =>
          (await api.getAccountLedger(account.id, limit, offset)).data ?? [],
      );
      const label = account.name?.trim() || account.id;
      if (format === "csv") exportLedgerCsv(entries, label);
      else exportLedgerJson(entries, label);
      if (!entries.length) {
        setMessage(
          `Sin movimientos que exportar (${format.toUpperCase()} vacío).`,
        );
      } else if (truncated) {
        setMessage(
          `Exportados ${entries.length} movimientos (${format.toUpperCase()}; tope de paginación — puede haber más en cuenta).`,
        );
      } else {
        setMessage(
          `Exportados ${entries.length} movimientos (${format.toUpperCase()}).`,
        );
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo exportar el historial de movimientos.",
      );
    } finally {
      setExportingLedger(false);
    }
  }

  const updateMutation = useMutation({
    mutationFn: () =>
      api.updateAccount(account.id, {
        name: editName.trim(),
        description: editDescription.trim() || null,
      }),
    onSuccess: () => {
      setError(null);
      setMessage("Datos actualizados.");
      void queryClient.invalidateQueries({ queryKey: ["accounts"] });
      void queryClient.invalidateQueries({ queryKey: ["account-summaries"] });
    },
    onError: (e: Error) => setError(e.message),
  });

  const closeMutation = useMutation({
    mutationFn: () => api.closeAccount(account.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["accounts"] });
      void queryClient.invalidateQueries({ queryKey: ["account-summaries"] });
      setMessage("Cuenta cerrada. El historial se conserva para auditoría.");
    },
    onError: (e: Error) => setError(e.message),
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteAccount(account.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["accounts"] });
      void queryClient.invalidateQueries({ queryKey: ["account-summaries"] });
      onDelete();
    },
    onError: (e: Error) => setError(e.message),
  });

  const cashMutation = useMutation({
    mutationFn: async () => {
      const parsed = parseLocalizedNumber(amount);
      if (parsed === null || parsed <= 0) {
        throw new Error("Importe inválido");
      }
      if (!cashIdemKeyRef.current)
        cashIdemKeyRef.current = createIdempotencyKey();
      const idemKey = cashIdemKeyRef.current;
      if (cashTab === "deposit") {
        return api.depositCash(account.id, {
          amount: parsed,
          note: note.trim() || null,
          idempotencyKey: idemKey,
        });
      }
      return api.withdrawCash(account.id, {
        amount: parsed,
        note: note.trim() || null,
        idempotencyKey: idemKey,
      });
    },
    onSuccess: () => {
      cashIdemKeyRef.current = null;
      setAmount("");
      setNote("");
      setMessage("Movimiento registrado.");
      void queryClient.invalidateQueries({
        queryKey: ["account-summary", account.id],
      });
      void queryClient.invalidateQueries({
        queryKey: ["portfolio", account.id],
      });
      void queryClient.invalidateQueries({ queryKey: ["ledger", account.id] });
    },
    onError: (e: Error) => setError(e.message),
  });

  const tabs: { id: DetailTab; label: string }[] = [
    { id: "resumen", label: "Resumen" },
    { id: "posiciones", label: "Posiciones" },
    { id: "movimientos", label: "Movimientos" },
    { id: "config", label: "Configuración" },
  ];

  return (
    <div className="flex min-h-[480px] flex-col rounded-lg border border-border bg-card">
      <div className="border-b border-border px-4 py-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold">{account.name}</h2>
              {isWorkingAccount && !isClosed && (
                <span className="rounded bg-primary/15 px-1.5 py-0.5 text-[10px] uppercase tracking-wide text-primary">
                  Activa
                </span>
              )}
            </div>
            <p className="text-xs text-muted-foreground">
              {isSimulated
                ? "Demo"
                : isPaper
                  ? "Paper (futuro · broker)"
                  : "Live (reservado)"}{" "}
              · {account.currency}
              {isClosed ? " · cerrada" : ""}
            </p>
            <p
              className="mt-1 text-xs text-muted-foreground"
              data-testid="account-detail-profile"
            >
              Perfil:{" "}
              {activeProfile ? (
                <span className="text-foreground">
                  {activeProfile.name} · {activeProfileTemplate}
                </span>
              ) : profilesQuery.isPending ? (
                <span className="text-muted-foreground">Cargando…</span>
              ) : profilesQuery.isError ? (
                // CTA-D2: sin catálogo no se puede afirmar «legacy» ni «sin perfil».
                <span className="text-muted-foreground">
                  {ABSENT_DATA_NOT_AVAILABLE}
                </span>
              ) : account.activeProfileId ? (
                <span className="text-amber-700 dark:text-amber-300">
                  fuera del catálogo (perfil legacy)
                </span>
              ) : (
                <span className="text-amber-700 dark:text-amber-300">
                  Sin perfil (Moderado por defecto)
                </span>
              )}
              {!isClosed ? (
                <button
                  type="button"
                  className="ml-2 text-primary hover:underline"
                  onClick={goToProfileBlock}
                >
                  Cambiar →
                </button>
              ) : null}
            </p>
            {profilesQuery.isError ? (
              <p
                role="alert"
                data-testid="account-profile-error"
                className="mt-1 text-xs text-amber-800 dark:text-amber-300"
              >
                No se pudo cargar el catálogo de perfiles
                {profilesQuery.error instanceof Error
                  ? `: ${profilesQuery.error.message}`
                  : "."}{" "}
                «{ABSENT_DATA_NOT_AVAILABLE}» no significa que la cuenta no
                tenga perfil.{" "}
                <button
                  type="button"
                  className="underline"
                  onClick={() => void profilesQuery.refetch()}
                >
                  Reintentar
                </button>
              </p>
            ) : null}
            {isPaper && account.strategyDefinitionId && (
              <p className="mt-1 text-xs text-muted-foreground">
                Estrategia:{" "}
                <Link
                  to="/backtests?tab=strategies"
                  className="font-mono text-primary hover:underline"
                >
                  {account.strategyDefinitionId}
                </Link>
                {account.sourceBacktestRunId ? (
                  <>
                    {" "}
                    · backtest{" "}
                    <span className="font-mono">
                      {account.sourceBacktestRunId.slice(0, 8)}…
                    </span>
                  </>
                ) : null}
              </p>
            )}
            {isPaper && (
              <p
                className="mt-1.5 text-[11px] text-muted-foreground"
                title={
                  account.labEvidence?.note ??
                  "Provenance lab al desplegar. No es gate de producción ni auto-live."
                }
              >
                Evidencia lab:{" "}
                <span className="text-foreground">
                  {formatPaperLabEvidence(account.labEvidence)}
                </span>
                {" · "}
                {PAPER_PATH_LAB.accountNote}
              </p>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {!isClosed && !isWorkingAccount && (
              <button
                type="button"
                data-testid="account-activate"
                disabled={activateAccount.isPending}
                onClick={handleActivate}
                className="rounded-md bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground disabled:opacity-50"
              >
                Usar ahora
              </button>
            )}
            <Link
              to="/history"
              className="text-xs text-primary hover:underline"
            >
              Historial completo
            </Link>
            <Link
              to="/fiscal"
              // CTA-D7: `/fiscal` informa de la cuenta Activa, no de la seleccionada.
              // El enlace no puede insinuar lo contrario.
              title={
                isWorkingAccount
                  ? undefined
                  : "El informe fiscal se calcula con la cuenta Activa de la app. Usa «Usar ahora» en esta cuenta para cambiarla."
              }
              className="text-xs text-muted-foreground hover:text-primary"
            >
              {isWorkingAccount
                ? "Informe fiscal"
                : "Informe fiscal (cuenta activa)"}
            </Link>
          </div>
        </div>
        {activateError ? (
          <p
            role="alert"
            data-testid="account-activate-error"
            className="mt-2 flex flex-wrap items-center gap-2 rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-xs text-destructive"
          >
            No se pudo cambiar la Cuenta Activa: {activateError}
            <button
              type="button"
              className="underline"
              onClick={handleActivate}
            >
              Reintentar
            </button>
          </p>
        ) : null}
        {isClosed ? (
          <p
            data-testid="account-closed-notice"
            className="mt-2 rounded-md border border-border bg-muted/20 px-3 py-2 text-xs text-muted-foreground"
          >
            Cuenta cerrada: el resumen y las posiciones no están disponibles. Se
            conserva el historial de movimientos para auditoría.
          </p>
        ) : null}
        <div className="mt-3 flex gap-1">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={cn(
                "rounded-md px-3 py-1 text-sm",
                tab === t.id
                  ? "bg-primary/15 text-primary"
                  : "text-muted-foreground hover:bg-accent",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 overflow-auto p-4">
        {message && <p className="mb-3 text-sm text-success">{message}</p>}
        {error && <p className="mb-3 text-sm text-destructive">{error}</p>}

        {tab === "resumen" && (
          <div className="space-y-3">
            {summaryQuery.isError ? (
              <p
                role="alert"
                data-testid="account-summary-error"
                className="flex flex-wrap items-center gap-2 rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-xs text-destructive"
              >
                No se pudo cargar el resumen de esta cuenta
                {summaryQuery.error instanceof Error
                  ? `: ${summaryQuery.error.message}`
                  : "."}{" "}
                Las cifras se muestran como «{ABSENT_DATA_NOT_AVAILABLE}», no
                como cero.{" "}
                <button
                  type="button"
                  className="underline"
                  onClick={() => void summaryQuery.refetch()}
                >
                  Reintentar
                </button>
              </p>
            ) : null}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Metric
                label="Patrimonio"
                value={
                  summary
                    ? formatPrice(summary.totalEquity)
                    : absentDataLabel(figuresAbsentKind)
                }
              />
              <Metric
                label="Efectivo"
                value={
                  summary
                    ? formatPrice(summary.cash)
                    : absentDataLabel(figuresAbsentKind)
                }
              />
              <Metric
                label="P&amp;L no realizado"
                value={
                  summary
                    ? formatPrice(summary.totalUnrealizedPnl)
                    : absentDataLabel(figuresAbsentKind)
                }
                tone={
                  summary
                    ? summary.totalUnrealizedPnl >= 0
                      ? "positive"
                      : "negative"
                    : undefined
                }
              />
              <Metric
                label="Posiciones"
                value={
                  summary
                    ? String(summary.positionsCount)
                    : absentDataLabel(figuresAbsentKind)
                }
              />
              <Metric
                label="P&amp;L realizado"
                value={
                  summary?.totalRealizedPnl != null
                    ? formatPrice(summary.totalRealizedPnl)
                    : absentDataLabel(figuresAbsentKind)
                }
                tone={
                  summary?.totalRealizedPnl != null
                    ? summary.totalRealizedPnl >= 0
                      ? "positive"
                      : "negative"
                    : undefined
                }
              />
            </div>
          </div>
        )}

        {tab === "posiciones" && (
          <div className="space-y-2">
            {portfolioQuery.isError ? (
              <p
                role="alert"
                data-testid="account-portfolio-error"
                className="flex flex-wrap items-center gap-2 rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-xs text-destructive"
              >
                No se pudieron cargar las posiciones de esta cuenta
                {portfolioQuery.error instanceof Error
                  ? `: ${portfolioQuery.error.message}`
                  : "."}{" "}
                <button
                  type="button"
                  className="underline"
                  onClick={() => void portfolioQuery.refetch()}
                >
                  Reintentar
                </button>
              </p>
            ) : null}
            {!isClosed && portfolioQuery.isPending ? (
              <p className="text-sm text-muted-foreground">
                Cargando posiciones…
              </p>
            ) : null}
            {!isClosed &&
            !portfolioQuery.isPending &&
            !portfolioQuery.isError &&
            portfolio?.positions.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Sin posiciones abiertas.
              </p>
            ) : null}
            {isClosed ? (
              <p className="text-sm text-muted-foreground">
                No disponible: cuenta cerrada.
              </p>
            ) : null}
            {portfolio?.positions.map((pos) => (
              <div
                key={pos.id}
                className="flex justify-between rounded-md border border-border/60 px-3 py-2 text-sm"
              >
                <span>
                  <Link
                    to={`/instruments/${pos.instrumentId}`}
                    className="font-medium hover:text-primary"
                  >
                    {pos.symbol}
                  </Link>
                  <span className="ml-2 text-muted-foreground">
                    {pos.quantity} uds.
                  </span>
                </span>
                <span className="tabular-nums">
                  {formatPrice(pos.marketValue)}
                </span>
              </div>
            ))}
          </div>
        )}

        {tab === "movimientos" && (
          <div className="space-y-4">
            {!isClosed && (
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm">
                    Capital externo (simulado)
                  </CardTitle>
                  <CardDescription>
                    Depósitos y retiradas en modo demo
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-wrap items-end gap-2">
                  <button
                    type="button"
                    onClick={() => setCashTab("deposit")}
                    data-testid="account-cash-deposit"
                    className={cn(
                      "inline-flex h-9 min-w-[7.5rem] items-center justify-center gap-1.5 rounded-md border px-3 py-2 text-xs font-medium",
                      cashTab === "deposit"
                        ? "border-primary bg-primary/10 text-primary"
                        : "border-border text-muted-foreground hover:border-primary/40 hover:text-foreground",
                    )}
                  >
                    <ArrowDownToLine className="h-4 w-4" /> Depósito
                  </button>
                  <button
                    type="button"
                    onClick={() => setCashTab("withdraw")}
                    data-testid="account-cash-withdraw"
                    className={cn(
                      "inline-flex h-9 min-w-[7.5rem] items-center justify-center gap-1.5 rounded-md border px-3 py-2 text-xs font-medium",
                      cashTab === "withdraw"
                        ? "border-primary bg-primary/10 text-primary"
                        : "border-border text-muted-foreground hover:border-primary/40 hover:text-foreground",
                    )}
                  >
                    <ArrowUpFromLine className="h-4 w-4" /> Retirada
                  </button>
                  <input
                    className={cn(inputClassName, "h-9 w-28")}
                    placeholder="Importe"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                  />
                  <input
                    className={cn(inputClassName, "h-9 min-w-[140px] flex-1")}
                    placeholder="Nota"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                  />
                  <button
                    type="button"
                    disabled={cashMutation.isPending}
                    onClick={() => void cashMutation.mutateAsync()}
                    className="inline-flex h-9 items-center justify-center rounded-md bg-primary px-3 py-2 text-xs font-medium text-primary-foreground"
                  >
                    Confirmar
                  </button>
                </CardContent>
              </Card>
            )}
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs text-muted-foreground">
                Los importes negativos (rojo) salen de tu efectivo; los
                positivos (verde) lo aumentan. Cada fila muestra fecha y hora.
              </p>
              <div className="flex shrink-0 items-center gap-0.5">
                <IconButton
                  icon={FileSpreadsheet}
                  title="Exportar movimientos a CSV"
                  data-testid="ledger-export-csv"
                  disabled={exportingLedger}
                  onClick={() => void handleExportLedger("csv")}
                  className="h-7 w-7"
                />
                <IconButton
                  icon={FileJson}
                  title="Exportar movimientos a JSON"
                  data-testid="ledger-export-json"
                  disabled={exportingLedger}
                  onClick={() => void handleExportLedger("json")}
                  className="h-7 w-7"
                />
              </div>
            </div>
            {ledgerQuery.isError ? (
              <p
                role="alert"
                data-testid="account-ledger-error"
                className="flex flex-wrap items-center gap-2 rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-xs text-destructive"
              >
                No se pudo cargar el historial de movimientos
                {ledgerQuery.error instanceof Error
                  ? `: ${ledgerQuery.error.message}`
                  : "."}{" "}
                <button
                  type="button"
                  className="underline"
                  onClick={() => void ledgerQuery.refetch()}
                >
                  Reintentar
                </button>
              </p>
            ) : null}
            {!ledgerQuery.isPending &&
            !ledgerQuery.isError &&
            ledger.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Sin movimientos registrados.
              </p>
            ) : null}
            <ul className="space-y-2 text-sm" data-testid="account-ledger-list">
              {ledger.map((entry) => (
                <LedgerMovementRow key={entry.id} entry={entry} />
              ))}
            </ul>
          </div>
        )}

        {tab === "config" && (
          <div className="space-y-4">
            <div className="rounded-md border border-border bg-muted/20 p-3 text-sm text-muted-foreground">
              <p className="font-medium text-foreground">Cuenta Activa</p>
              <p className="mt-1">
                Es la que usa Trading, la barra inferior y las operaciones. Se
                guarda al cerrar la app y se restaura al volver. Las demás
                cuentas quedan disponibles para cambiar cuando quieras (otras
                demos / mercados). Paper broker = futuro.
                {isWorkingAccount ? (
                  <span className="text-primary"> Esta es la activa.</span>
                ) : (
                  !isClosed && (
                    <>
                      {" "}
                      <button
                        type="button"
                        className="text-primary underline-offset-2 hover:underline disabled:opacity-50"
                        disabled={activateAccount.isPending}
                        onClick={handleActivate}
                      >
                        Usar ahora
                      </button>
                    </>
                  )
                )}
              </p>
            </div>
            <div
              ref={operativaRef}
              id="account-operativa"
              data-testid="account-operativa-block"
              className={cn(
                "rounded-md border border-border p-3",
                focus === "operativa" && "ring-2 ring-primary/40",
              )}
            >
              <p className="mb-1 text-sm font-semibold text-foreground">
                Modo de operativa
              </p>
              <p className="mb-2 text-xs text-muted-foreground">
                Este modo pertenece solo a{" "}
                <strong className="text-foreground">{account.name}</strong>.
                SEMI: la app propone y tú firmas en Confirmar. AUTO: se
                configura y se arma en esta cuenta; la ejecución exige
                PAPER_D_EXECUTE y worker AUTO. No se configura en el panel
                DECISIÓN de cada instrumento.
              </p>
              {!isClosed ? (
                <>
                  {!isWorkingAccount ? (
                    <p
                      className="mb-2 text-xs text-amber-800 dark:text-amber-200"
                      data-testid="account-operativa-inactive-hint"
                    >
                      Guardado en esta cuenta. Pulsa «Usar ahora» para operar
                      con ella. El escritorio (listas, gráficos, Laboratorio) no
                      cambia al conmutar.
                    </p>
                  ) : null}
                  <DemoBookModePanel
                    accountId={account.id}
                    accountName={account.name}
                    operatingBook={account.operatingBook ?? null}
                    isActiveAccount={isWorkingAccount}
                  />
                </>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Cuenta cerrada: no se puede cambiar la operativa.
                </p>
              )}
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex flex-col gap-1 text-sm">
                <span className="text-muted-foreground">Nombre</span>
                <input
                  className={inputClassName}
                  value={editName}
                  disabled={isClosed}
                  aria-invalid={nameError != null}
                  onChange={(e) => {
                    setEditName(e.target.value);
                    if (nameError) setNameError(null);
                  }}
                />
              </label>
              <label className="flex flex-col gap-1 text-sm sm:col-span-2">
                <span className="text-muted-foreground">Descripción</span>
                <input
                  className={inputClassName}
                  value={editDescription}
                  disabled={isClosed}
                  onChange={(e) => setEditDescription(e.target.value)}
                />
              </label>
            </div>
            {!isClosed && (
              <div className="space-y-2">
                {nameError ? (
                  <p
                    data-testid="account-name-error"
                    className="text-sm text-destructive"
                  >
                    {nameError}
                  </p>
                ) : null}
                <button
                  type="button"
                  onClick={handleSaveData}
                  className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-accent"
                >
                  Guardar datos
                </button>
              </div>
            )}
            {!isClosed ? (
              <div ref={profileRef} data-testid="account-profile-block">
                <AccountInvestorProfileSelect
                  accountId={account.id}
                  activeProfileId={account.activeProfileId}
                />
              </div>
            ) : null}
            <div
              className="rounded-md border border-border bg-muted/20 p-3 text-sm"
              data-testid="account-fiscal-summary"
            >
              <p className="font-medium">Comisiones y fiscal</p>
              {account.settings ? (
                <>
                  <p className="mt-1 text-xs text-muted-foreground">
                    <span className="text-foreground">
                      {account.settings.commission.label}
                    </span>
                    {" · "}
                    {account.settings.commission.presetId === "custom"
                      ? describeCommissionProfile(account.settings.commission, {
                          currency: account.currency,
                        })
                      : describeCommissionPreset(
                          account.settings.commission.presetId,
                          { currency: account.currency },
                        )}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    <span className="text-foreground">Fiscal</span>
                    {" · "}
                    {describeTaxProfile(account.settings.tax)}
                  </p>
                </>
              ) : (
                <p className="text-muted-foreground">{absentDataLabel()}</p>
              )}
              {!isClosed && (
                <button
                  type="button"
                  onClick={() => setSettingsOpen(true)}
                  className="mt-2 text-primary hover:underline"
                >
                  Editar comisiones y fiscal →
                </button>
              )}
            </div>
            <div className="border-t border-border pt-4">
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
                Gestión contable (demo)
              </p>
              {!isClosed && (
                <button
                  type="button"
                  onClick={() => {
                    if (
                      window.confirm(
                        "¿Cerrar esta cuenta? Se conservará el historial para auditoría.",
                      )
                    ) {
                      void closeMutation.mutateAsync();
                    }
                  }}
                  className="mr-2 rounded-md border border-amber-500/50 px-3 py-1.5 text-sm text-amber-400 hover:bg-amber-500/10"
                >
                  Cerrar cuenta
                </button>
              )}
              {isSimulated && isClosed && (
                <button
                  type="button"
                  onClick={() => {
                    if (
                      window.confirm(
                        "¿Eliminar definitivamente esta cuenta demo? Esta acción no se puede deshacer.",
                      )
                    ) {
                      void deleteMutation.mutateAsync();
                    }
                  }}
                  className="rounded-md border border-destructive/50 px-3 py-1.5 text-sm text-destructive hover:bg-destructive/10"
                >
                  Eliminar cuenta (demo)
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      <AccountSettingsDialog
        account={account}
        open={settingsOpen}
        initialTab={focus === "fiscal" ? "tax" : "commissions"}
        onClose={() => setSettingsOpen(false)}
      />
    </div>
  );
}

export function LedgerMovementRow({ entry }: { entry: LedgerEntryDto }) {
  const hint = ledgerEntryHint(entry);
  // P1-04 — coste/entrada/neutral por papel del asiento, no por signo del importe.
  const tone = ledgerAmountTone(entry);
  return (
    <li
      className="flex items-start justify-between gap-3 border-b border-border/40 py-2"
      data-testid="ledger-movement-row"
    >
      <div className="min-w-0">
        <p className="font-medium">{formatLedgerEntryLabel(entry)}</p>
        <p
          className="text-xs tabular-nums text-muted-foreground"
          data-testid="ledger-movement-datetime"
        >
          {formatDateTimeCompact(entry.executedAt)}
          {Number.isFinite(entry.balanceAfter) ? (
            <span className="ml-2">
              · saldo {formatPrice(entry.balanceAfter)}
            </span>
          ) : null}
        </p>
        {entry.description && (
          <p className="text-xs text-muted-foreground">{entry.description}</p>
        )}
        {hint && !entry.description && (
          <p className="text-xs text-muted-foreground">{hint}</p>
        )}
        {entry.symbol && (
          <p className="text-xs text-muted-foreground">
            {entry.symbol}
            {entry.quantity != null && entry.price != null
              ? ` · ${entry.quantity} × ${formatPrice(entry.price)}`
              : ""}
          </p>
        )}
      </div>
      <span
        data-tone={tone}
        className={cn(
          "shrink-0 tabular-nums",
          tone === "cost" && "text-destructive",
          tone === "in" && "text-success",
        )}
      >
        {formatPrice(entry.amount)}
      </span>
    </li>
  );
}

function Metric({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone?: "positive" | "negative";
}) {
  return (
    <div className="rounded-md border border-border/60 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p
        className={cn(
          "text-lg font-semibold tabular-nums",
          tone === "positive" && "text-success",
          tone === "negative" && "text-destructive",
        )}
      >
        {value}
      </p>
    </div>
  );
}

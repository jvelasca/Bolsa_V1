import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import type {
  InvestmentAccountDto,
  InvestmentAccountType,
  PaperLabEvidenceSnapshot,
} from "@bolsa/shared";
import {
  ACCOUNT_ORIGIN_LABEL,
  POLICY_TEMPLATE_LABELS,
  accountOriginKind,
  listCloseableDevExtraAccounts,
} from "@bolsa/shared";
import { ABSENT_DATA_NOT_AVAILABLE } from "@/components/absent-data";
import { AccountDetailPanel } from "@/features/accounts/account-detail-panel";
import { formatPaperLabEvidence } from "@/features/accounts/paper-lab-evidence";
import { formatPrice } from "@/features/charts/chart-utils";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useActiveAccountStore } from "@/stores/active-account-store";
import { useUiStore } from "@/stores/ui-store";

function accountTypeLabel(type: InvestmentAccountType): string {
  if (type === "simulated") return "Demo";
  if (type === "paper") return "Paper (futuro · broker)";
  return "Live (reservado)";
}

function AccountListItem({
  account,
  selected,
  onSelect,
  isWorking,
  totalEquity,
  profileLabel,
}: {
  account: InvestmentAccountDto;
  selected: boolean;
  onSelect: () => void;
  isWorking?: boolean;
  totalEquity?: number;
  /** `null` = la cuenta no tiene perfil activo (el Policy Gate cae a moderate). */
  profileLabel?: string | null;
}) {
  const origin = accountOriginKind(account);
  return (
    <button
      type="button"
      onClick={onSelect}
      className={cn(
        "w-full rounded-lg border px-3 py-3 text-left transition-colors",
        selected
          ? "border-primary bg-primary/10"
          : "border-border hover:bg-accent/40",
        account.status === "closed" && "opacity-70",
      )}
      data-testid={`account-list-item-${account.id}`}
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="font-medium">{account.name}</p>
          <p className="text-xs text-muted-foreground">
            {account.currency} · {accountTypeLabel(account.type)}
            {account.status === "closed" ? " · cerrada" : ""}
            {" · "}
            <span
              className={cn(
                origin === "seed" && "text-sky-700 dark:text-sky-300",
                origin === "lab_paper" && "text-amber-700 dark:text-amber-300",
              )}
            >
              {ACCOUNT_ORIGIN_LABEL[origin]}
            </span>
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-end gap-0.5">
          {isWorking && account.status === "active" && (
            <span
              className="text-[10px] uppercase text-primary"
              title="La app opera con esta cuenta"
            >
              Activa
            </span>
          )}
        </div>
      </div>
      {totalEquity != null && (
        <p className="mt-1 text-sm tabular-nums text-muted-foreground">
          {formatPrice(totalEquity)}
        </p>
      )}
      <p
        className={cn(
          "mt-1 text-[11px]",
          profileLabel
            ? "text-muted-foreground"
            : "text-amber-700 dark:text-amber-300",
        )}
        data-testid={`account-list-profile-${account.id}`}
      >
        {profileLabel
          ? `Perfil: ${profileLabel}`
          : "Sin perfil (el motor usa Moderado por defecto)"}
      </p>
    </button>
  );
}

type HubFilter = "demo" | "paper" | "all";

export function AccountsPage() {
  const queryClient = useQueryClient();
  const activeAccountId = useActiveAccountStore((s) => s.activeAccountId);
  const openWizard = useUiStore((s) => s.openCreateAccountWizard);
  const [searchParams, setSearchParams] = useSearchParams();
  const location = useLocation();
  const deployState = location.state as {
    paperLabEvidence?: PaperLabEvidenceSnapshot | null;
    paperDeployNote?: string;
  } | null;
  const [showClosed, setShowClosed] = useState(false);
  const [closeExtrasResult, setCloseExtrasResult] = useState<string | null>(
    null,
  );
  const [deployBanner, setDeployBanner] = useState<string | null>(
    deployState?.paperDeployNote
      ? `${deployState.paperDeployNote} ${formatPaperLabEvidence(deployState.paperLabEvidence)}`
      : null,
  );

  useEffect(() => {
    if (!deployState?.paperDeployNote) return;
    setDeployBanner(
      `${deployState.paperDeployNote} ${formatPaperLabEvidence(deployState.paperLabEvidence)}`,
    );
  }, [deployState?.paperDeployNote, deployState?.paperLabEvidence]);

  const hubFilter: HubFilter = useMemo(() => {
    const raw = searchParams.get("type");
    if (raw === "paper") return "paper";
    if (raw === "all") return "all";
    return "demo";
  }, [searchParams]);

  const accountsQuery = useQuery({
    queryKey: ["accounts"],
    queryFn: async () => (await api.getAccounts()).data,
  });
  const summariesQuery = useQuery({
    queryKey: ["account-summaries"],
    queryFn: async () => (await api.getAccountSummaries()).data,
    staleTime: 30_000,
  });
  const profilesQuery = useQuery({
    queryKey: ["investor-profiles"],
    queryFn: async () => (await api.listInvestorProfiles()).data,
  });

  const accounts = useMemo(
    () => accountsQuery.data ?? [],
    [accountsQuery.data],
  );
  const equityByAccountId = useMemo(() => {
    const map = new Map<string, number>();
    for (const summary of summariesQuery.data ?? []) {
      map.set(summary.account.id, summary.totalEquity);
    }
    return map;
  }, [summariesQuery.data]);

  const positionsCountById = useMemo(() => {
    const map = new Map<string, number>();
    for (const summary of summariesQuery.data ?? []) {
      map.set(summary.account.id, summary.positionsCount ?? 0);
    }
    return map;
  }, [summariesQuery.data]);

  const profileLabelById = useMemo(() => {
    const map = new Map<string, string>();
    for (const profile of profilesQuery.data ?? []) {
      const template =
        POLICY_TEMPLATE_LABELS[
          profile.selectedPolicyTemplateId as keyof typeof POLICY_TEMPLATE_LABELS
        ] ?? profile.selectedPolicyTemplateId;
      map.set(profile.profileId, `${profile.name} · ${template}`);
    }
    return map;
  }, [profilesQuery.data]);

  /**
   * CTA-D2: con el catálogo caído no se puede afirmar «perfil no visible»; la
   * etiqueta honesta es el rótulo de dato no disponible. Con el catálogo cargado,
   * un id ausente sí es un perfil fuera de catálogo.
   */
  function profileLabelFor(account: InvestmentAccountDto): string | null {
    if (!account.activeProfileId) return null;
    const known = profileLabelById.get(account.activeProfileId);
    if (known) return known;
    return profilesQuery.isError
      ? ABSENT_DATA_NOT_AVAILABLE
      : "perfil no visible";
  }

  const closeableDevExtras = useMemo(
    () => listCloseableDevExtraAccounts(accounts, positionsCountById),
    [accounts, positionsCountById],
  );

  const closeDevExtrasMutation = useMutation({
    mutationFn: async (ids: string[]) => {
      const closed: string[] = [];
      const failed: string[] = [];
      for (const id of ids) {
        try {
          await api.closeAccount(id);
          closed.push(id);
        } catch {
          failed.push(id);
        }
      }
      return { closed, failed };
    },
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({ queryKey: ["accounts"] });
      await queryClient.invalidateQueries({ queryKey: ["account-summaries"] });
      const parts = [
        result.closed.length > 0
          ? `Cerradas ${result.closed.length} demos de desarrollo.`
          : null,
        result.failed.length > 0 ? `Fallaron ${result.failed.length}.` : null,
        "Purga física de cerradas: ⚙ → BD.",
      ].filter(Boolean);
      setCloseExtrasResult(parts.join(" "));
    },
  });

  const filteredAccounts = useMemo(() => {
    if (hubFilter === "paper")
      return accounts.filter((a) => a.type === "paper");
    if (hubFilter === "demo")
      return accounts.filter((a) => a.type === "simulated");
    return accounts;
  }, [accounts, hubFilter]);

  const activeAccounts = useMemo(
    () => filteredAccounts.filter((a) => a.status === "active"),
    [filteredAccounts],
  );
  const closedAccounts = useMemo(
    () => filteredAccounts.filter((a) => a.status === "closed"),
    [filteredAccounts],
  );

  const demoActiveCount = useMemo(
    () =>
      accounts.filter((a) => a.type === "simulated" && a.status === "active")
        .length,
    [accounts],
  );
  const paperActiveCount = useMemo(
    () =>
      accounts.filter((a) => a.type === "paper" && a.status === "active")
        .length,
    [accounts],
  );

  const [selectedId, setSelectedId] = useState<string | null>(
    searchParams.get("selected"),
  );

  useEffect(() => {
    void api.ensureDefaultInvestorProfiles().then(() => {
      void queryClient.invalidateQueries({ queryKey: ["investor-profiles"] });
    });
  }, [queryClient]);

  useEffect(() => {
    const fromUrl = searchParams.get("selected");
    setSelectedId(fromUrl);
  }, [searchParams]);

  // La selección vive dentro del filtro vigente: si la cuenta seleccionada (o la activa) no
  // está en esta pestaña, la lista y el detalle no pueden mostrar cuentas distintas.
  const effectiveSelectedId = useMemo(() => {
    const isInFilter = (id: string | null | undefined): id is string =>
      id != null && filteredAccounts.some((a) => a.id === id);
    const candidates: (string | null)[] = [
      selectedId,
      activeAccountId,
      activeAccounts.find((a) => a.isDefault)?.id ?? null,
      activeAccounts[0]?.id ?? null,
      filteredAccounts[0]?.id ?? null,
    ];
    return candidates.find(isInFilter) ?? null;
  }, [selectedId, activeAccountId, activeAccounts, filteredAccounts]);

  const selectedAccount =
    filteredAccounts.find((a) => a.id === effectiveSelectedId) ?? null;

  const activeAccount = accounts.find((a) => a.id === activeAccountId) ?? null;
  const activeOutsideFilter =
    activeAccount != null &&
    !filteredAccounts.some((a) => a.id === activeAccount.id);

  /**
   * Seleccionar SOLO navega: no toca la cuenta activa de la app. Activar es la acción
   * explícita «Usar ahora» de la ficha.
   */
  function selectAccount(accountId: string) {
    setSelectedId(accountId);
    const params = new URLSearchParams(searchParams);
    params.set("selected", accountId);
    // El foco pertenece a la ficha anterior; se descarta al cambiar de cuenta.
    params.delete("focus");
    setSearchParams(params, { replace: true });
  }

  function setHubFilter(next: HubFilter) {
    const params = new URLSearchParams(searchParams);
    if (next === "demo") params.delete("type");
    else params.set("type", next);
    setSearchParams(params);
  }

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-xl space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Cuentas</h1>
          <p className="text-sm text-muted-foreground">
            La <span className="text-foreground">Activa</span> es la única con
            la que opera el libro virtual (caja, posiciones, Confirmar, modo
            AUTO/SEMI y perfil). Listas, gráficos y Laboratorio son el
            escritorio y no cambian al conmutar. Hoy: solo cuentas{" "}
            <span className="text-foreground">DEMO</span> con dinero virtual.
          </p>
          <p
            className="text-[11px] text-muted-foreground"
            data-testid="accounts-hygiene-hint"
          >
            Si ves demos o Paper · Lab de más (desarrollo), ciérralas aquí y
            luego purga cerradas en ⚙ → BD. No borres la{" "}
            <span className="text-foreground">Demo canónica</span> salvo reset
            intencional.
          </p>
          {closeableDevExtras.length > 0 ? (
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <button
                type="button"
                data-testid="accounts-close-dev-extras"
                disabled={closeDevExtrasMutation.isPending}
                className="rounded-md border border-amber-500/40 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-900 hover:bg-amber-500/20 disabled:opacity-50 dark:text-amber-100"
                onClick={() => {
                  const n = closeableDevExtras.length;
                  const ok = window.confirm(
                    `¿Cerrar ${n} cuenta(s) demo de desarrollo sin posiciones abiertas?\n\n` +
                      "No incluye la Demo canónica ni Paper. " +
                      "Después puedes purgar cerradas en ⚙ → BD.",
                  );
                  if (!ok) return;
                  closeDevExtrasMutation.mutate(
                    closeableDevExtras.map((a) => a.id),
                  );
                }}
              >
                {closeDevExtrasMutation.isPending
                  ? "Cerrando…"
                  : `Cerrar extras de desarrollo (${closeableDevExtras.length})`}
              </button>
              {closeExtrasResult ? (
                <p
                  className="text-[11px] text-muted-foreground"
                  data-testid="accounts-close-dev-extras-result"
                >
                  {closeExtrasResult}
                </p>
              ) : null}
            </div>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg border border-border p-0.5">
            {(
              [
                { id: "demo" as const, label: `Demo (${demoActiveCount})` },
                {
                  id: "paper" as const,
                  label: `Paper futuro (${paperActiveCount})`,
                },
                { id: "all" as const, label: "Todas" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                className={cn(
                  "rounded-md px-3 py-1.5 text-sm",
                  hubFilter === tab.id
                    ? "bg-accent text-primary"
                    : "text-muted-foreground",
                )}
                onClick={() => setHubFilter(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={openWizard}
            className="inline-flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm text-muted-foreground hover:bg-accent hover:text-foreground"
          >
            <Plus className="h-4 w-4" />
            Nueva demo
          </button>
        </div>
      </div>

      {accountsQuery.isError ? (
        <div
          role="alert"
          data-testid="accounts-load-error"
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-destructive/40 bg-destructive/5 px-3 py-2 text-xs text-destructive"
        >
          <p>
            No se pudieron cargar las cuentas
            {accountsQuery.error instanceof Error
              ? `: ${accountsQuery.error.message}`
              : "."}
          </p>
          <button
            type="button"
            className="underline"
            onClick={() => void accountsQuery.refetch()}
          >
            Reintentar
          </button>
        </div>
      ) : null}

      {summariesQuery.isError ? (
        <p
          role="alert"
          data-testid="accounts-summaries-error"
          className="rounded-lg border border-amber-500/40 bg-amber-500/5 px-3 py-2 text-xs text-amber-800 dark:text-amber-300"
        >
          No se pudieron cargar los resúmenes: el saldo y el número de
          posiciones pueden faltar o estar desactualizados.
        </p>
      ) : null}

      {profilesQuery.isError ? (
        <p
          role="alert"
          data-testid="accounts-profiles-error"
          className="flex flex-wrap items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-500/5 px-3 py-2 text-xs text-amber-800 dark:text-amber-300"
        >
          No se pudo cargar el catálogo de perfiles
          {profilesQuery.error instanceof Error
            ? `: ${profilesQuery.error.message}`
            : "."}{" "}
          Las cuentas se marcan como «{ABSENT_DATA_NOT_AVAILABLE}», no como «sin
          perfil».{" "}
          <button
            type="button"
            className="underline"
            onClick={() => void profilesQuery.refetch()}
          >
            Reintentar
          </button>
        </p>
      ) : null}

      {activeOutsideFilter && activeAccount ? (
        <p
          data-testid="accounts-active-outside-filter"
          className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-2 text-xs text-muted-foreground"
        >
          La cuenta activa es{" "}
          <span className="font-medium text-foreground">
            {activeAccount.name}
          </span>{" "}
          y no está en esta pestaña. La app sigue operando con ella; cámbiala en
          su ficha con «Usar ahora».
        </p>
      ) : null}

      {deployBanner && (
        <div className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-2 text-xs text-muted-foreground">
          <p>
            <span className="font-medium text-foreground">
              Desplegado en demo activa.{" "}
            </span>
            {deployBanner}
          </p>
          <button
            type="button"
            className="text-primary hover:underline"
            onClick={() => setDeployBanner(null)}
          >
            Cerrar
          </button>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[minmax(240px,300px)_1fr]">
        <aside className="space-y-3">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Activas ({activeAccounts.length})
          </p>
          <div className="space-y-2">
            {activeAccounts.length === 0 ? (
              <p className="rounded-lg border border-dashed border-border px-3 py-6 text-center text-sm text-muted-foreground">
                {accountsQuery.isError
                  ? "No se pudieron cargar las cuentas."
                  : hubFilter === "paper"
                    ? "Aún no hay cuentas Paper. Se crean al desplegar una estrategia desde Backtesting."
                    : "No hay cuentas demo activas."}
              </p>
            ) : (
              activeAccounts.map((account) => (
                <AccountListItem
                  key={account.id}
                  account={account}
                  selected={account.id === effectiveSelectedId}
                  isWorking={account.id === activeAccountId}
                  totalEquity={equityByAccountId.get(account.id)}
                  profileLabel={profileLabelFor(account)}
                  onSelect={() => selectAccount(account.id)}
                />
              ))
            )}
          </div>

          {closedAccounts.length > 0 && (
            <div className="pt-1">
              <button
                type="button"
                className="text-xs text-muted-foreground underline-offset-2 hover:underline"
                onClick={() => setShowClosed((v) => !v)}
              >
                {showClosed
                  ? "Ocultar cerradas"
                  : `Mostrar cerradas (${closedAccounts.length})`}
              </button>
              {showClosed && (
                <div className="mt-2 space-y-2">
                  {closedAccounts.map((account) => (
                    <AccountListItem
                      key={account.id}
                      account={account}
                      selected={account.id === effectiveSelectedId}
                      totalEquity={equityByAccountId.get(account.id)}
                      profileLabel={profileLabelFor(account)}
                      onSelect={() => selectAccount(account.id)}
                    />
                  ))}
                </div>
              )}
            </div>
          )}
        </aside>

        <section>
          {selectedAccount ? (
            <AccountDetailPanel
              key={selectedAccount.id}
              account={selectedAccount}
              onDelete={() => setSelectedId(null)}
              initialTab={(() => {
                const t = searchParams.get("tab");
                return t === "config" ||
                  t === "resumen" ||
                  t === "posiciones" ||
                  t === "movimientos"
                  ? t
                  : undefined;
              })()}
              focus={searchParams.get("focus")}
            />
          ) : (
            <div className="flex min-h-[320px] items-center justify-center rounded-lg border border-dashed border-border text-sm text-muted-foreground">
              Selecciona una cuenta a la izquierda.
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

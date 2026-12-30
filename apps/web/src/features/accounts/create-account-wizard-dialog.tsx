import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type {
  AccountSettings,
  CommissionPresetId,
  CreateInvestmentAccountRequestDto,
  ExperienceLevel,
  ProfileHorizon,
  RiskTolerance,
  SuggestablePolicyTemplateId,
  TaxJurisdiction,
} from "@bolsa/shared";
import {
  COST_BASIS_LABELS,
  POLICY_TEMPLATE_LABELS,
  TAX_PRESETS,
  calculateTradeFees,
  declaredRiskMismatchesTemplate,
  describeTaxProfile,
  resolveCommissionProfile,
  suggestPolicyTemplateFromDeclared,
} from "@bolsa/shared";
import { Dialog, FieldRow, inputClassName } from "@/components/ui/dialog";
import {
  InvestorProfilePicker,
  profileUsageByAccount,
} from "@/features/accounts/investor-profile-picker";
import { AccountWizardIdentityStep } from "@/features/accounts/account-wizard-identity-step";
import { AccountWizardCapitalStep } from "@/features/accounts/account-wizard-capital-step";
import { AccountWizardCommissionsStep } from "@/features/accounts/account-wizard-commissions-step";
import { AccountWizardTaxStep } from "@/features/accounts/account-wizard-tax-step";
import { AccountWizardReviewStep } from "@/features/accounts/account-wizard-review-step";
import { formatPrice } from "@/features/charts/chart-utils";
import { parseLocalizedNumber } from "@/lib/format";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useActiveAccountStore } from "@/stores/active-account-store";
import { useUiStore } from "@/stores/ui-store";

const STEPS = [
  { id: "identity", label: "Identidad" },
  { id: "capital", label: "Capital" },
  { id: "profile", label: "Perfil" },
  { id: "commissions", label: "Comisiones" },
  { id: "tax", label: "Fiscal" },
  { id: "review", label: "Revisión" },
] as const;

type StepId = (typeof STEPS)[number]["id"];

const HORIZON_OPTIONS: { id: ProfileHorizon; label: string }[] = [
  { id: "intraday", label: "Intradía" },
  { id: "swing", label: "Swing" },
  { id: "position", label: "Posicional" },
  { id: "long_term", label: "Largo plazo" },
];

const RISK_OPTIONS: { id: RiskTolerance; label: string; hint: string }[] = [
  { id: "low", label: "Baja", hint: "Preservar capital" },
  { id: "moderate", label: "Moderada", hint: "Equilibrio" },
  { id: "high", label: "Alta", hint: "Mayor volatilidad" },
];

const EXPERIENCE_OPTIONS: { id: ExperienceLevel; label: string }[] = [
  { id: "novice", label: "Principiante" },
  { id: "intermediate", label: "Intermedio" },
  { id: "advanced", label: "Avanzado" },
  { id: "professional", label: "Profesional" },
];

const OBJECTIVE_OPTIONS = [
  { id: "preservation", label: "Preservación" },
  { id: "income", label: "Renta" },
  { id: "growth", label: "Crecimiento" },
  { id: "speculation", label: "Especulación" },
] as const;

type ProfileMode = "new" | "existing";

interface FormState {
  name: string;
  description: string;
  currency: string;
  initialDeposit: string;
  leverage: string;
  marginCallLevelPct: string;
  portfolioName: string;
  portfolioDescription: string;
  strategyTag: string;
  profileMode: ProfileMode;
  existingProfileId: string;
  profileName: string;
  horizon: ProfileHorizon;
  riskTolerance: RiskTolerance;
  experience: ExperienceLevel;
  objectives: string[];
  maxAcceptableLossPct: string;
  acknowledgeRiskMismatch: boolean;
  commissionPresetId: CommissionPresetId;
  taxJurisdiction: TaxJurisdiction;
  stampDutyBuyPct: string;
  dividendWithholdingPct: string;
  costBasisMethod: "fifo" | "average";
  notes: string;
}

const INITIAL_FORM: FormState = {
  name: "",
  description: "",
  currency: "EUR",
  initialDeposit: "100000",
  leverage: "1",
  marginCallLevelPct: "100",
  portfolioName: "Cartera principal",
  portfolioDescription: "",
  strategyTag: "core",
  profileMode: "existing",
  existingProfileId: "",
  profileName: "",
  horizon: "swing",
  riskTolerance: "moderate",
  experience: "intermediate",
  objectives: ["growth"],
  maxAcceptableLossPct: "",
  acknowledgeRiskMismatch: false,
  commissionPresetId: "standard_es",
  taxJurisdiction: "ES",
  stampDutyBuyPct: "0.2",
  dividendWithholdingPct: "19",
  costBasisMethod: "fifo",
  notes: "",
};

function buildSettings(form: FormState): AccountSettings {
  const commission = resolveCommissionProfile(form.commissionPresetId);
  const taxBase = TAX_PRESETS[form.taxJurisdiction];
  return {
    commission,
    tax: {
      ...taxBase,
      jurisdiction: form.taxJurisdiction,
      costBasisMethod: form.costBasisMethod,
      stampDutyBuyPct: Number(form.stampDutyBuyPct) || 0,
      dividendWithholdingPct: Number(form.dividendWithholdingPct) || 0,
    },
    notes: form.notes.trim() || null,
  };
}

function buildPayload(form: FormState): CreateInvestmentAccountRequestDto {
  const base: CreateInvestmentAccountRequestDto = {
    name: form.name.trim(),
    description: form.description.trim() || null,
    currency: form.currency,
    baseCurrency: form.currency,
    initialDeposit: parseLocalizedNumber(form.initialDeposit) ?? 0,
    leverage: Number(form.leverage) || 1,
    marginCallLevelPct: Number(form.marginCallLevelPct) || 100,
    portfolioName: form.portfolioName.trim() || "Cartera principal",
    portfolioDescription: form.portfolioDescription.trim() || null,
    strategyTag: form.strategyTag,
    settings: buildSettings(form),
  };

  if (form.profileMode === "existing" && form.existingProfileId) {
    return {
      ...base,
      activeProfileId: form.existingProfileId,
      acknowledgeRiskMismatch: form.acknowledgeRiskMismatch,
    };
  }

  const suggested = suggestPolicyTemplateFromDeclared({
    horizon: form.horizon,
    riskTolerance: form.riskTolerance,
    experience: form.experience,
  });
  const profileName =
    form.profileName.trim() ||
    `Perfil · ${form.name.trim()}`.slice(0, 80) ||
    "Perfil por defecto";

  return {
    ...base,
    investorProfile: {
      name: profileName,
      horizon: form.horizon,
      riskTolerance: form.riskTolerance,
      experience: form.experience,
      objectives: form.objectives.length ? form.objectives : ["growth"],
      maxAcceptableLossPct: form.maxAcceptableLossPct.trim()
        ? Number(form.maxAcceptableLossPct)
        : null,
      suggestedPolicyTemplateId: suggested,
      selectedPolicyTemplateId: suggested,
      acknowledgeRiskMismatch: form.acknowledgeRiskMismatch,
    },
    acknowledgeRiskMismatch: form.acknowledgeRiskMismatch,
  };
}

function StepIndicator({ current }: { current: StepId }) {
  const index = STEPS.findIndex((s) => s.id === current);
  return (
    <div className="mb-6 flex flex-wrap gap-2">
      {STEPS.map((step, i) => (
        <div
          key={step.id}
          className={cn(
            "rounded-full px-2.5 py-0.5 text-[10px] font-medium uppercase tracking-wide",
            i === index
              ? "bg-primary text-primary-foreground"
              : i < index
                ? "bg-primary/20 text-primary"
                : "bg-muted text-muted-foreground",
          )}
        >
          {step.label}
        </div>
      ))}
    </div>
  );
}

export function CreateAccountWizardDialog() {
  const open = useUiStore((s) => s.createAccountWizardOpen);
  const close = useUiStore((s) => s.closeCreateAccountWizard);
  const queryClient = useQueryClient();
  const setActiveAccountId = useActiveAccountStore((s) => s.setActiveAccountId);

  const [step, setStep] = useState<StepId>("identity");
  const [form, setForm] = useState<FormState>(INITIAL_FORM);
  const [error, setError] = useState<string | null>(null);

  const profilesQuery = useQuery({
    queryKey: ["investor-profiles"],
    queryFn: async () => (await api.listInvestorProfiles()).data,
    enabled: open,
  });
  const accountsQuery = useQuery({
    queryKey: ["accounts"],
    queryFn: async () => (await api.getAccounts()).data,
    enabled: open,
  });

  const settings = useMemo(() => buildSettings(form), [form]);
  const sampleFees = useMemo(
    () =>
      calculateTradeFees(5000, "buy", settings, { currency: form.currency }),
    [settings, form.currency],
  );
  const suggestedTemplate = useMemo(
    () =>
      suggestPolicyTemplateFromDeclared({
        horizon: form.horizon,
        riskTolerance: form.riskTolerance,
        experience: form.experience,
      }),
    [form.horizon, form.riskTolerance, form.experience],
  );

  const catalogProfiles = profilesQuery.data ?? [];
  const selectedCatalog = catalogProfiles.find(
    (p) => p.profileId === form.existingProfileId,
  );
  const profileUsage = profileUsageByAccount(accountsQuery.data ?? []);

  const createMutation = useMutation({
    mutationFn: (payload: CreateInvestmentAccountRequestDto) =>
      api.createAccount(payload),
    onSuccess: async (response) => {
      // CTA-D9: primero el refresco de la lista y DESPUÉS la Activa local. Al revés,
      // `useActiveAccount` compara el id con su caché de `["accounts"]`, aún sin la
      // cuenta recién creada, la da por inexistente y revierte la Activa al fallback.
      await queryClient.invalidateQueries({ queryKey: ["accounts"] });
      setActiveAccountId(response.data.id);
      try {
        await api.setDefaultAccount(response.data.id);
      } catch {
        /* Activa local ya fijada; espejo servidor best-effort */
      }
      void queryClient.invalidateQueries({ queryKey: ["account-summaries"] });
      void queryClient.invalidateQueries({ queryKey: ["portfolio"] });
      void queryClient.invalidateQueries({ queryKey: ["investor-profiles"] });
      setForm(INITIAL_FORM);
      setStep("identity");
      setError(null);
      close();
    },
    onError: (err: Error) => setError(err.message),
  });

  function patch(values: Partial<FormState>) {
    setForm((prev) => ({ ...prev, ...values }));
    setError(null);
  }

  // Catálogo primero: al abrir / al cargar, preseleccionar un perfil existente
  useEffect(() => {
    if (!open || profilesQuery.isLoading) return;
    const list = profilesQuery.data ?? [];
    if (list.length === 0) {
      setForm((prev) =>
        prev.profileMode === "existing"
          ? { ...prev, profileMode: "new" }
          : prev,
      );
      return;
    }
    setForm((prev) => {
      if (prev.existingProfileId) return prev;
      return {
        ...prev,
        profileMode: "existing",
        existingProfileId: list[0]!.profileId,
      };
    });
  }, [open, profilesQuery.isLoading, profilesQuery.data]);

  function toggleObjective(id: string) {
    setForm((prev) => {
      const has = prev.objectives.includes(id);
      const next = has
        ? prev.objectives.filter((o) => o !== id)
        : [...prev.objectives, id];
      return { ...prev, objectives: next.length ? next : ["growth"] };
    });
    setError(null);
  }

  function validateStep(current: StepId): string | null {
    if (current === "identity" && !form.name.trim())
      return "Indica un nombre para la cuenta.";
    if (current === "capital") {
      const deposit = parseLocalizedNumber(form.initialDeposit);
      if (deposit == null || deposit <= 0)
        return "El depósito inicial debe ser mayor que cero.";
      const lev = Number(form.leverage);
      if (!Number.isFinite(lev) || lev < 1 || lev > 10)
        return "Apalancamiento entre 1 y 10.";
    }
    if (
      current === "profile" &&
      form.profileMode === "existing" &&
      !form.existingProfileId
    ) {
      return "Elige un perfil del catálogo o crea uno nuevo.";
    }
    if (current === "profile" && form.profileMode === "new") {
      const raw = form.maxAcceptableLossPct.trim();
      if (raw) {
        const loss = Number(raw);
        if (!Number.isFinite(loss) || loss < 0 || loss > 100) {
          return "Pérdida máxima aceptable debe estar entre 0 y 100.";
        }
      }
    }
    if (current === "profile") {
      const mismatch =
        form.profileMode === "existing" && selectedCatalog
          ? declaredRiskMismatchesTemplate(
              selectedCatalog.declared.riskTolerance,
              selectedCatalog.selectedPolicyTemplateId,
            )
          : declaredRiskMismatchesTemplate(
              form.riskTolerance,
              suggestPolicyTemplateFromDeclared({
                horizon: form.horizon,
                riskTolerance: form.riskTolerance,
                experience: form.experience,
              }),
            );
      if (mismatch && !form.acknowledgeRiskMismatch) {
        return "Confirma el mandato: riesgo bajo con plantilla Swing agresivo.";
      }
    }
    return null;
  }

  function goNext() {
    const msg = validateStep(step);
    if (msg) {
      setError(msg);
      return;
    }
    const idx = STEPS.findIndex((s) => s.id === step);
    if (idx < STEPS.length - 1) setStep(STEPS[idx + 1]!.id);
  }

  function goBack() {
    const idx = STEPS.findIndex((s) => s.id === step);
    if (idx > 0) setStep(STEPS[idx - 1]!.id);
  }

  function handleClose() {
    if (createMutation.isPending) return;
    close();
  }

  function profileReviewLabel(): string {
    if (form.profileMode === "existing" && selectedCatalog) {
      const tpl =
        POLICY_TEMPLATE_LABELS[
          selectedCatalog.selectedPolicyTemplateId as SuggestablePolicyTemplateId
        ] ?? selectedCatalog.selectedPolicyTemplateId;
      return `${selectedCatalog.name} · ${tpl}`;
    }
    const tpl = POLICY_TEMPLATE_LABELS[suggestedTemplate];
    const name =
      form.profileName.trim() ||
      (form.name.trim() ? `Perfil · ${form.name.trim()}` : "Nuevo perfil");
    return `${name} · ${tpl} · ${form.riskTolerance}`;
  }

  return (
    <Dialog
      open={open}
      onClose={handleClose}
      title="Nueva cuenta demo"
      description="Simulación local — capital, perfil inversor, comisiones y fiscal."
      className="max-w-2xl"
    >
      <StepIndicator current={step} />

      {step === "identity" && (
        <AccountWizardIdentityStep
          name={form.name}
          description={form.description}
          currency={form.currency}
          onPatch={patch}
        />
      )}

      {step === "capital" && (
        <AccountWizardCapitalStep
          initialDeposit={form.initialDeposit}
          leverage={form.leverage}
          marginCallLevelPct={form.marginCallLevelPct}
          onPatch={patch}
        />
      )}

      {step === "profile" && (
        <div className="space-y-4">
          <div>
            <p className="text-sm font-medium text-foreground">
              Perfil inversor de esta cuenta
            </p>
            <p className="mt-1 text-sm text-muted-foreground">
              Cada cuenta tiene{" "}
              <span className="text-foreground">un solo perfil activo</span> del
              catálogo (Policy Gate). Elige uno existente o crea uno nuevo. No
              confundir con el preset de comisiones del paso siguiente.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {(
              [
                { id: "existing" as const, label: "Del catálogo" },
                { id: "new" as const, label: "Crear nuevo" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() =>
                  patch({
                    profileMode: opt.id,
                    existingProfileId:
                      opt.id === "existing" &&
                      !form.existingProfileId &&
                      catalogProfiles[0]
                        ? catalogProfiles[0].profileId
                        : form.existingProfileId,
                  })
                }
                className={cn(
                  "rounded-md border px-3 py-1.5 text-sm transition-colors",
                  form.profileMode === opt.id
                    ? "border-primary bg-primary/10 text-foreground"
                    : "border-border text-muted-foreground hover:bg-accent/40",
                )}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {form.profileMode === "existing" ? (
            <div className="space-y-2">
              <InvestorProfilePicker
                value={form.existingProfileId}
                onChange={(profileId) =>
                  patch({
                    existingProfileId: profileId,
                    acknowledgeRiskMismatch: false,
                  })
                }
                disabled={createMutation.isPending}
                usedByAccounts={profileUsage}
                maxHeightClassName="max-h-64"
              />
              <p className="text-[11px] text-muted-foreground">
                El perfil elegido se asignará a esta cuenta al crearla; no
                cambia ninguna otra.
              </p>
              {selectedCatalog ? (
                <p className="text-xs text-muted-foreground">
                  Seleccionado:{" "}
                  <span className="font-medium text-foreground">
                    {selectedCatalog.name}
                  </span>
                  {" · "}
                  {POLICY_TEMPLATE_LABELS[
                    selectedCatalog.selectedPolicyTemplateId as SuggestablePolicyTemplateId
                  ] ?? selectedCatalog.selectedPolicyTemplateId}
                </p>
              ) : null}
              {selectedCatalog &&
              declaredRiskMismatchesTemplate(
                selectedCatalog.declared.riskTolerance,
                selectedCatalog.selectedPolicyTemplateId,
              ) ? (
                <label className="flex items-start gap-2 text-xs text-amber-800 dark:text-amber-200">
                  <input
                    type="checkbox"
                    data-testid="wizard-existing-profile-mismatch-ack"
                    checked={form.acknowledgeRiskMismatch}
                    onChange={(e) =>
                      patch({ acknowledgeRiskMismatch: e.target.checked })
                    }
                  />
                  Confirmo riesgo bajo con plantilla Swing agresivo.
                </label>
              ) : null}
              <button
                type="button"
                className="text-xs text-primary hover:underline"
                onClick={() =>
                  useUiStore.getState().openPlatformConfig("investor-profile")
                }
              >
                Gestionar catálogo →
              </button>
            </div>
          ) : (
            <div className="space-y-4">
              <p className="text-xs text-muted-foreground">
                Se creará un perfil nuevo en el catálogo y se asignará a esta
                cuenta.
              </p>
              <FieldRow
                label="Nombre del perfil (opcional)"
                hint="Si lo dejas vacío: «Perfil · {nombre de la cuenta}»"
              >
                <input
                  className={inputClassName}
                  value={form.profileName}
                  onChange={(e) => patch({ profileName: e.target.value })}
                  placeholder={
                    form.name.trim()
                      ? `Perfil · ${form.name.trim()}`
                      : "Perfil · Cuenta demo"
                  }
                />
              </FieldRow>

              <div>
                <p className="mb-2 text-xs text-muted-foreground">
                  Tolerancia al riesgo
                </p>
                <div className="grid gap-2 sm:grid-cols-3">
                  {RISK_OPTIONS.map((opt) => (
                    <label
                      key={opt.id}
                      className={cn(
                        "flex cursor-pointer flex-col rounded-lg border p-3 transition-colors",
                        form.riskTolerance === opt.id
                          ? "border-primary bg-primary/5"
                          : "border-border hover:bg-accent/40",
                      )}
                    >
                      <input
                        type="radio"
                        name="riskTolerance"
                        className="sr-only"
                        checked={form.riskTolerance === opt.id}
                        onChange={() => patch({ riskTolerance: opt.id })}
                      />
                      <span className="text-sm font-medium">{opt.label}</span>
                      <span className="text-[11px] text-muted-foreground">
                        {opt.hint}
                      </span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <FieldRow label="Horizonte">
                  <select
                    className={inputClassName}
                    value={form.horizon}
                    onChange={(e) =>
                      patch({ horizon: e.target.value as ProfileHorizon })
                    }
                  >
                    {HORIZON_OPTIONS.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </FieldRow>
                <FieldRow label="Experiencia">
                  <select
                    className={inputClassName}
                    value={form.experience}
                    onChange={(e) =>
                      patch({ experience: e.target.value as ExperienceLevel })
                    }
                  >
                    {EXPERIENCE_OPTIONS.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </FieldRow>
              </div>

              <div>
                <p className="mb-2 text-xs text-muted-foreground">Objetivos</p>
                <div className="flex flex-wrap gap-2">
                  {OBJECTIVE_OPTIONS.map((o) => {
                    const on = form.objectives.includes(o.id);
                    return (
                      <button
                        key={o.id}
                        type="button"
                        onClick={() => toggleObjective(o.id)}
                        className={cn(
                          "rounded-md border px-2.5 py-1 text-xs transition-colors",
                          on
                            ? "border-primary bg-primary/10 text-foreground"
                            : "border-border text-muted-foreground hover:bg-accent/40",
                        )}
                      >
                        {o.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <FieldRow
                label="Pérdida máxima aceptable (%)"
                hint="Opcional. No sustituye los límites de la plantilla; deja constancia de tu tolerancia."
              >
                <input
                  className={inputClassName}
                  value={form.maxAcceptableLossPct}
                  onChange={(e) =>
                    patch({ maxAcceptableLossPct: e.target.value })
                  }
                  placeholder="p. ej. 12"
                  inputMode="decimal"
                />
              </FieldRow>

              <p className="rounded-md border border-dashed border-border p-3 text-xs text-muted-foreground">
                Plantilla de política sugerida:{" "}
                <span className="font-medium text-foreground">
                  {POLICY_TEMPLATE_LABELS[suggestedTemplate]}
                </span>
                . Puedes afinarla después en Configuración → Perfil inversor.
              </p>
              {declaredRiskMismatchesTemplate(
                form.riskTolerance,
                suggestedTemplate,
              ) ? (
                <label className="flex items-start gap-2 text-xs text-amber-800 dark:text-amber-200">
                  <input
                    type="checkbox"
                    data-testid="wizard-profile-mismatch-ack"
                    checked={form.acknowledgeRiskMismatch}
                    onChange={(e) =>
                      patch({ acknowledgeRiskMismatch: e.target.checked })
                    }
                  />
                  Confirmo riesgo bajo con plantilla Swing agresivo.
                </label>
              ) : null}
            </div>
          )}
        </div>
      )}

      {step === "commissions" && (
        <AccountWizardCommissionsStep
          commissionPresetId={form.commissionPresetId}
          sampleFees={sampleFees}
          currency={form.currency}
          onPatch={patch}
        />
      )}

      {step === "tax" && (
        <AccountWizardTaxStep
          taxJurisdiction={form.taxJurisdiction}
          costBasisMethod={form.costBasisMethod}
          stampDutyBuyPct={form.stampDutyBuyPct}
          dividendWithholdingPct={form.dividendWithholdingPct}
          tax={settings.tax}
          notes={form.notes}
          onPatch={patch}
          onJurisdictionChange={(j) => {
            const preset = TAX_PRESETS[j];
            patch({
              taxJurisdiction: j,
              stampDutyBuyPct: String(preset.stampDutyBuyPct),
              dividendWithholdingPct: String(preset.dividendWithholdingPct),
              costBasisMethod: preset.costBasisMethod,
            });
          }}
        />
      )}

      {step === "review" && (
        <AccountWizardReviewStep
          rows={[
            ["Cuenta", form.name],
            ["Moneda", form.currency],
            [
              "Depósito inicial",
              formatPrice(parseLocalizedNumber(form.initialDeposit) ?? 0),
            ],
            ["Apalancamiento", `${form.leverage}x`],
            ["Perfil inversor", profileReviewLabel()],
            ["Comisiones", settings.commission.label],
            [
              "Coste de una compra de 5.000",
              `${formatPrice(sampleFees.total, form.currency)} · comisión ${formatPrice(
                sampleFees.commission,
                form.currency,
              )} + IVA ${formatPrice(
                sampleFees.vatOnCommission,
                form.currency,
              )} + transmisiones ${formatPrice(
                sampleFees.stampDuty,
                form.currency,
              )}`,
            ],
            ["Fiscal", describeTaxProfile(settings.tax)],
            [
              "Método de coste",
              COST_BASIS_LABELS[form.costBasisMethod] ?? form.costBasisMethod,
            ],
          ]}
        />
      )}

      {error && <p className="mt-4 text-sm text-destructive">{error}</p>}

      <div className="mt-6 flex items-center justify-between gap-2 border-t border-border pt-4">
        <button
          type="button"
          onClick={step === "identity" ? handleClose : goBack}
          className="inline-flex items-center gap-1 rounded-md border border-border px-3 py-2 text-sm hover:bg-accent"
        >
          <ChevronLeft className="h-4 w-4" />
          {step === "identity" ? "Cancelar" : "Atrás"}
        </button>
        {step === "review" ? (
          <button
            type="button"
            disabled={createMutation.isPending}
            onClick={() => {
              const msg = validateStep("profile");
              if (msg) {
                setError(msg);
                setStep("profile");
                return;
              }
              void createMutation.mutateAsync(buildPayload(form));
            }}
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
          >
            {createMutation.isPending ? "Creando cuenta…" : "Crear cuenta"}
          </button>
        ) : (
          <button
            type="button"
            onClick={goNext}
            className="inline-flex items-center gap-1 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
          >
            Siguiente
            <ChevronRight className="h-4 w-4" />
          </button>
        )}
      </div>
    </Dialog>
  );
}

export function openCreateAccountWizard() {
  useUiStore.getState().openCreateAccountWizard();
}

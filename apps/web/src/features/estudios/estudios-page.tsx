/**
 * Centro de estudios — pantalla de solo lectura accesible desde
 * `/auto/analisis?tab=estudios` (y deep-links `study`, `compare`, `view`).
 *
 * No modifica navegación ni gobernanza: informa, comparativa y exporta
 * evidencia. Cambiar de cuenta limpia la selección y re-keya la consulta para
 * no mostrar nunca datos de la cuenta anterior.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { TechnicalDetail } from "@/components/technical-detail";
import { useActiveAccount } from "@/features/accounts/use-active-account";
import {
  cancelStudyRun,
  loadEstudiosCatalog,
  resumeStudyRun,
  startSyntheticStudyRun,
  type EstudiosCatalogLoader,
} from "@/features/estudios/estudios-source";
import {
  downloadStudyExport,
  formatStudyPct,
  formatStudyTimestamp,
  STUDY_EMPTY,
  STUDY_GAP,
  STUDY_STATUS_MESSAGES,
  runStatusLabel,
  studyCheckCounts,
  validationStatusLabel,
  type StudyCatalog,
  type StudyViewModel,
} from "@/features/estudios/study-model";
import { StudyCompareView } from "@/features/estudios/study-compare-view";
import {
  StudyDetailView,
  type StudyDetailSubview,
} from "@/features/estudios/study-detail-view";

function parseCompareIds(raw: string | null): string[] {
  if (!raw) return [];
  return Array.from(
    new Set(
      raw
        .split(",")
        .map((id) => id.trim())
        .filter(Boolean),
    ),
  );
}

function parseDetailView(raw: string | null): StudyDetailSubview {
  return raw === "walk-forward" || raw === "evidence" ? raw : "detail";
}

function identityLabel(record: Record<string, unknown> | null): string {
  if (!record) return STUDY_GAP;
  const keys = ["name", "strategy", "version", "hash", "id"];
  const parts: string[] = [];
  for (const key of keys) {
    const value = record[key];
    if (typeof value === "string" && value.trim()) parts.push(value.trim());
    else if (typeof value === "number" && Number.isFinite(value))
      parts.push(String(value));
  }
  return parts.length > 0 ? parts.join(" · ") : JSON.stringify(record);
}

function StudyListRow({
  study,
  checked,
  onToggleCompare,
  onOpen,
  onEvidence,
}: {
  study: StudyViewModel;
  checked: boolean;
  onToggleCompare: () => void;
  onOpen: () => void;
  onEvidence: () => void;
}) {
  const counts = studyCheckCounts(study);
  const blocked =
    study.validationStatus === "BLOCKED" ||
    study.dataQuality?.sectorPitStatus === "BLOCKED";
  const currency = study.currency ?? study.dataQuality?.currency ?? null;
  const quality = study.dataQuality;
  const checkText = `Superadas ${counts.passed} · Fallidas ${counts.failed} · Inconclusas ${counts.inconclusive} · No ejecutadas ${counts.notRun} · Bloqueadas ${counts.blocked} · Omitidas ${counts.skipped}`;

  return (
    <tr
      className="border-t border-border/60 align-top"
      data-testid={`estudio-row-${study.studyId}`}
      data-study-id={study.studyId}
    >
      <td className="px-2 py-2">
        <input
          type="checkbox"
          checked={checked}
          onChange={onToggleCompare}
          aria-label={`Comparar ${study.name ?? study.studyId}`}
          data-testid={`estudio-compare-check-${study.studyId}`}
        />
      </td>
      <td className="px-2 py-2">
        <p className="font-medium">{study.name ?? study.studyId}</p>
        <p className="text-[11px] text-muted-foreground">{study.studyId}</p>
        {study.profile ? (
          <p className="text-[11px] text-muted-foreground">
            Perfil: {study.profile}
          </p>
        ) : null}
      </td>
      <td className="px-2 py-2 text-xs">
        {formatStudyTimestamp(study.createdAt, study.period?.timezone ?? null)}
      </td>
      <td className="px-2 py-2 text-xs">
        {study.period
          ? `${study.period.t0 ?? STUDY_GAP} → ${study.period.t1 ?? STUDY_GAP} (${study.period.timezone ?? STUDY_GAP})`
          : STUDY_GAP}
      </td>
      <td className="px-2 py-2 text-xs">
        {study.universe == null
          ? STUDY_GAP
          : study.universe.length === 0
            ? "0 instrumentos"
            : `${study.universe.length} instrumentos`}
      </td>
      <td className="px-2 py-2 text-xs">
        <span data-testid={`estudio-status-${study.studyId}`}>
          {study.validationStatus === "NOT_RUN"
            ? "No evaluada"
            : validationStatusLabel(study.validationStatus)}
        </span>
        {blocked ? (
          <p
            className="mt-1 rounded border border-destructive/50 bg-destructive/10 p-1 text-[11px]"
            data-testid={`estudio-blocked-note-${study.studyId}`}
          >
            <strong>Bloqueado</strong>
            {": "}
            {study.validationReason ?? STUDY_STATUS_MESSAGES.pitBlocked}
          </p>
        ) : study.validationStatus !== "PASS" && study.validationReason ? (
          <p className="mt-1 text-[11px] text-muted-foreground">
            {study.validationReason}
          </p>
        ) : null}
        <p
          className="text-[11px] text-muted-foreground"
          data-testid={`estudio-run-${study.studyId}`}
        >
          {runStatusLabel(study.runStatus)}
        </p>
      </td>
      <td className="px-2 py-2 text-xs">
        {quality
          ? `PIT: ${
              quality.sectorPitStatus
                ? validationStatusLabel(quality.sectorPitStatus)
                : STUDY_GAP
            } · ADV20: ${formatStudyPct(quality.adv20Coverage)} · Divisa: ${currency ?? STUDY_GAP} · Huecos: ${
              quality.sectorPitGaps == null
                ? STUDY_GAP
                : quality.sectorPitGaps.length
            }`
          : STUDY_GAP}
      </td>
      <td className="px-2 py-2 text-xs">
        <p data-testid={`estudio-strategy-${study.studyId}`}>
          {identityLabel(study.strategy)}
        </p>
        <p className="text-muted-foreground">
          Política: {identityLabel(study.policy)}
        </p>
      </td>
      <td
        className="px-2 py-2 text-xs"
        data-testid={`estudio-checks-${study.studyId}`}
      >
        {study.evidence ? checkText : STUDY_GAP}
      </td>
      <td className="px-2 py-2 text-xs">
        <div className="flex flex-col gap-1">
          <button
            type="button"
            className="rounded border border-border px-2 py-0.5"
            onClick={onOpen}
            data-testid={`estudio-open-${study.studyId}`}
          >
            Ver detalle
          </button>
          <button
            type="button"
            className="rounded border border-border px-2 py-0.5"
            onClick={onEvidence}
            data-testid={`estudio-evidence-${study.studyId}`}
          >
            Evidencias
          </button>
          <button
            type="button"
            className="rounded border border-border px-2 py-0.5"
            onClick={() => downloadStudyExport(study)}
            data-testid={`estudio-export-${study.studyId}`}
          >
            Exportar JSON
          </button>
        </div>
      </td>
    </tr>
  );
}

export function EstudiosCenter({
  loader = loadEstudiosCatalog,
}: {
  loader?: EstudiosCatalogLoader;
}) {
  const {
    effectiveAccountId,
    account,
    isLoading: accountLoading,
    isError: accountError,
    refetch: refetchAccount,
  } = useActiveAccount();
  const [searchParams, setSearchParams] = useSearchParams();
  const [compareSelection, setCompareSelection] = useState<string[]>([]);
  const prevAccountRef = useRef<string | null>(null);
  const queryClient = useQueryClient();

  const catalogQuery = useQuery({
    queryKey: ["estudios", "catalog", effectiveAccountId],
    queryFn: ({ signal }) => loader(effectiveAccountId as string, signal),
    enabled: Boolean(effectiveAccountId),
    staleTime: 0,
    refetchInterval: (query) => {
      const data = query.state.data as StudyCatalog | undefined;
      const hasActive = data?.studies.some(
        (study) =>
          study.runStatus === "queued" || study.runStatus === "running",
      );
      return hasActive ? 2000 : false;
    },
  });

  const refreshCatalog = () =>
    queryClient.invalidateQueries({
      queryKey: ["estudios", "catalog", effectiveAccountId],
    });

  const startMutation = useMutation({
    mutationFn: () => startSyntheticStudyRun(effectiveAccountId as string),
    onSuccess: () => {
      void refreshCatalog();
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (studyId: string) =>
      cancelStudyRun(effectiveAccountId as string, studyId),
    onSuccess: () => {
      void refreshCatalog();
    },
  });

  const resumeMutation = useMutation({
    mutationFn: (studyId: string) =>
      resumeStudyRun(effectiveAccountId as string, studyId),
    onSuccess: () => {
      void refreshCatalog();
    },
  });

  const runActionPending = cancelMutation.isPending || resumeMutation.isPending;
  const runActionError =
    cancelMutation.error instanceof Error
      ? cancelMutation.error.message
      : resumeMutation.error instanceof Error
        ? resumeMutation.error.message
        : null;

  const updateParams = (mutator: (params: URLSearchParams) => void): void => {
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        mutator(next);
        return next;
      },
      { replace: true },
    );
  };

  useEffect(() => {
    const previous = prevAccountRef.current;
    if (previous && effectiveAccountId && previous !== effectiveAccountId) {
      setCompareSelection([]);
      updateParams((params) => {
        params.delete("study");
        params.delete("compare");
        params.delete("view");
      });
    }
    prevAccountRef.current = effectiveAccountId ?? null;
    // `updateParams` sólo usa setSearchParams estable; el cambio de cuenta es el disparador.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [effectiveAccountId]);

  const catalog: StudyCatalog | null = catalogQuery.data ?? null;
  const studies = useMemo(() => catalog?.studies ?? [], [catalog]);
  const studyIdParam = searchParams.get("study");
  const compareIds = useMemo(
    () => parseCompareIds(searchParams.get("compare")),
    [searchParams],
  );
  const detailView = parseDetailView(searchParams.get("view"));

  const openStudy = (id: string, view: StudyDetailSubview = "detail") => {
    updateParams((params) => {
      params.delete("compare");
      params.set("study", id);
      if (view === "detail") params.delete("view");
      else params.set("view", view);
    });
  };

  const openCompare = (ids: string[]) => {
    if (ids.length === 0) return;
    updateParams((params) => {
      params.delete("study");
      params.delete("view");
      params.set("compare", ids.join(","));
    });
  };

  const backToList = () => {
    updateParams((params) => {
      params.delete("study");
      params.delete("compare");
      params.delete("view");
    });
  };

  const selectDetailView = (view: StudyDetailSubview) => {
    updateParams((params) => {
      if (view === "detail") params.delete("view");
      else params.set("view", view);
    });
  };

  const selectedStudy = studyIdParam
    ? (studies.find((study) => study.studyId === studyIdParam) ?? null)
    : null;
  const selectedCompareStudies = compareIds
    .map((id) => studies.find((study) => study.studyId === id))
    .filter((study): study is StudyViewModel => study != null);

  const referenceDateText = catalog
    ? `${catalog.referenceDate ?? STUDY_GAP}${
        catalog.referenceTimezone
          ? ` (${catalog.referenceTimezone})`
          : ` (zona horaria ${STUDY_GAP.toLowerCase()})`
      }`
    : STUDY_GAP;

  return (
    <div className="space-y-4" data-testid="estudios-center">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold">Centro de estudios</h2>
          <p className="text-xs text-muted-foreground">
            Investigación, comparación y auditoría de estudios. Solo lectura: no
            activa AUTO/PAPER ni autoriza dinero real.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <p data-testid="estudios-reference-date">
            Fecha de referencia:{" "}
            <strong>
              {catalogQuery.isSuccess ? referenceDateText : STUDY_GAP}
            </strong>
          </p>
          <button
            type="button"
            className="rounded border border-border px-2 py-1"
            onClick={() => void catalogQuery.refetch()}
            disabled={!effectiveAccountId || catalogQuery.isFetching}
            data-testid="estudios-refresh"
          >
            Actualizar
          </button>
        </div>
      </div>

      {accountLoading ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid="estudios-loading-account"
        >
          Cargando cuenta…
        </p>
      ) : accountError ? (
        <div
          role="alert"
          className="rounded-lg border border-destructive/50 bg-destructive/10 p-3 text-sm"
          data-testid="estudios-account-error"
        >
          <p>
            No se pudo leer la cuenta activa; no se muestra una lista vacía.
          </p>
          <button
            type="button"
            className="mt-1 rounded border border-border px-2 py-0.5 text-xs"
            onClick={() => refetchAccount()}
          >
            Reintentar cuenta
          </button>
        </div>
      ) : !effectiveAccountId ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid="estudios-no-account"
        >
          Sin cuenta activa: selecciona una cuenta para consultar sus estudios.
        </p>
      ) : catalogQuery.isLoading ? (
        <p
          className="text-sm text-muted-foreground"
          data-testid="estudios-loading"
        >
          Cargando estudios…
        </p>
      ) : catalogQuery.isError ? (
        <div
          role="alert"
          className="rounded-lg border border-destructive/50 bg-destructive/10 p-3 text-sm"
          data-testid="estudios-error"
        >
          <p>
            No se pudieron cargar los estudios:{" "}
            {catalogQuery.error instanceof Error
              ? catalogQuery.error.message
              : "error desconocido"}
          </p>
          <button
            type="button"
            className="mt-1 rounded border border-border px-2 py-0.5 text-xs"
            onClick={() => void catalogQuery.refetch()}
            data-testid="estudios-retry"
          >
            Reintentar
          </button>
        </div>
      ) : catalog ? (
        <>
          {catalog.invalid.length > 0 || catalog.warnings.length > 0 ? (
            <TechnicalDetail testId="estudios-catalog-technical">
              {catalog.invalid.length > 0 ? (
                <div data-testid="estudios-invalid-entries">
                  <p className="font-medium">
                    Entradas rechazadas (fail-closed): {catalog.invalid.length}
                  </p>
                  <ul className="list-disc pl-4">
                    {catalog.invalid.map((entry) => (
                      <li key={entry.index}>
                        Estudio #{entry.index}: {entry.error}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {catalog.warnings.length > 0 ? (
                <ul
                  className="list-disc pl-4"
                  data-testid="estudios-catalog-warnings"
                >
                  {catalog.warnings.map((warning, index) => (
                    <li key={`${warning}-${index}`}>{warning}</li>
                  ))}
                </ul>
              ) : null}
            </TechnicalDetail>
          ) : null}

          {studyIdParam ? (
            selectedStudy ? (
              <StudyDetailView
                key={selectedStudy.studyId}
                study={selectedStudy}
                view={detailView}
                onSelectView={selectDetailView}
                onBack={backToList}
                onCancelRun={
                  effectiveAccountId
                    ? () => cancelMutation.mutate(selectedStudy.studyId)
                    : undefined
                }
                onResumeRun={
                  effectiveAccountId
                    ? () => resumeMutation.mutate(selectedStudy.studyId)
                    : undefined
                }
                runActionPending={runActionPending}
                runActionError={runActionError}
              />
            ) : (
              <div
                className="rounded-lg border border-border bg-card p-3 text-sm"
                data-testid="estudio-not-found"
              >
                <p>Estudio no encontrado en la cuenta activa.</p>
                <button
                  type="button"
                  className="mt-1 rounded border border-border px-2 py-0.5 text-xs"
                  onClick={backToList}
                >
                  Volver al centro de estudios
                </button>
              </div>
            )
          ) : compareIds.length > 0 ? (
            selectedCompareStudies.length > 0 ? (
              <StudyCompareView
                studies={selectedCompareStudies}
                onBack={backToList}
                onOpenStudy={(id) => openStudy(id)}
              />
            ) : (
              <div
                className="rounded-lg border border-border bg-card p-3 text-sm"
                data-testid="estudio-compare-empty"
              >
                <p>
                  Sin datos: ninguno de los estudios seleccionados está
                  disponible.
                </p>
                <button
                  type="button"
                  className="mt-1 rounded border border-border px-2 py-0.5 text-xs"
                  onClick={backToList}
                >
                  Volver al centro de estudios
                </button>
              </div>
            )
          ) : studies.length === 0 ? (
            <div
              className="rounded-lg border border-border bg-card p-4 text-sm"
              data-testid="estudios-empty"
            >
              <p className="font-medium">{STUDY_EMPTY}</p>
              <p className="mt-1 text-xs text-muted-foreground">
                {STUDY_STATUS_MESSAGES.emptyCatalog}
              </p>
              <p className="mt-1 text-xs text-muted-foreground">
                Gate 0 PIT histórico: BLOCKED. No se rellena con ceros ni
                estudios ficticios.
              </p>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-muted-foreground">
                  {studies.length} estudios disponibles · orden estable de
                  catálogo
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    className="rounded border border-border px-2 py-1 text-xs disabled:opacity-50"
                    disabled={startMutation.isPending}
                    onClick={() => startMutation.mutate()}
                    title="Crea un estudio sintético de validación; no usa datos reales ni activa AUTO/PAPER."
                    data-testid="estudios-start-run"
                  >
                    {startMutation.isPending
                      ? "Iniciando estudio…"
                      : "Nuevo estudio sintético"}
                  </button>
                  <button
                    type="button"
                    className="rounded border border-border px-2 py-1 text-xs disabled:opacity-50"
                    disabled={compareSelection.length < 2}
                    onClick={() => openCompare(compareSelection)}
                    aria-describedby="estudios-compare-hint"
                    data-testid="estudios-compare-selected"
                  >
                    Comparar seleccionados ({compareSelection.length})
                  </button>
                </div>
              </div>
              <p
                id="estudios-compare-hint"
                className="text-[11px] text-muted-foreground"
                data-testid="estudios-compare-hint"
              >
                {compareSelection.length < 2
                  ? "Selecciona al menos dos estudios para habilitar la comparación."
                  : "Puedes comparar los estudios seleccionados; si las condiciones difieren se advertirá."}
              </p>
              {startMutation.isError ? (
                <p
                  role="alert"
                  className="text-xs text-destructive"
                  data-testid="estudios-start-error"
                >
                  No se pudo iniciar el estudio:{" "}
                  {startMutation.error instanceof Error
                    ? startMutation.error.message
                    : "error desconocido"}
                </p>
              ) : null}
              <div className="overflow-x-auto rounded-lg border border-border">
                <table
                  className="min-w-full text-left text-xs"
                  data-testid="estudios-list"
                >
                  <caption className="sr-only">
                    Lista de estudios con estado de validación, calidad de datos
                    y pruebas
                  </caption>
                  <thead className="bg-muted/30 text-muted-foreground">
                    <tr>
                      <th scope="col" className="px-2 py-1.5 font-medium">
                        Comparar
                      </th>
                      <th scope="col" className="px-2 py-1.5 font-medium">
                        Estudio
                      </th>
                      <th scope="col" className="px-2 py-1.5 font-medium">
                        Fecha de ejecución
                      </th>
                      <th scope="col" className="px-2 py-1.5 font-medium">
                        Periodo
                      </th>
                      <th scope="col" className="px-2 py-1.5 font-medium">
                        Universo
                      </th>
                      <th scope="col" className="px-2 py-1.5 font-medium">
                        Estado / validación
                      </th>
                      <th scope="col" className="px-2 py-1.5 font-medium">
                        Calidad de datos
                      </th>
                      <th scope="col" className="px-2 py-1.5 font-medium">
                        Estrategia y política
                      </th>
                      <th scope="col" className="px-2 py-1.5 font-medium">
                        Pruebas
                      </th>
                      <th scope="col" className="px-2 py-1.5 font-medium">
                        Acciones
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {studies.map((study) => (
                      <StudyListRow
                        key={study.studyId}
                        study={study}
                        checked={compareSelection.includes(study.studyId)}
                        onToggleCompare={() =>
                          setCompareSelection((current) =>
                            current.includes(study.studyId)
                              ? current.filter((id) => id !== study.studyId)
                              : [...current, study.studyId],
                          )
                        }
                        onOpen={() => openStudy(study.studyId)}
                        onEvidence={() => openStudy(study.studyId, "evidence")}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
              {account ? (
                <p
                  className="text-[11px] text-muted-foreground"
                  data-testid="estudios-account-id"
                >
                  Cuenta activa: {account.id}
                </p>
              ) : null}
            </>
          )}
        </>
      ) : null}
    </div>
  );
}

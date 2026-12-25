/**
 * Adaptador de lectura del centro de estudios.
 *
 * El backend todavía no publica un contrato de estudios propio; el frontend
 * define aquí el punto único de carga (GET /api/auto/estudios) y el mapeo
 * fail-closed a `StudyViewModel` vive en `study-model.ts`. No se añaden rutas
 * que alteren gobernanza ni activación: solo lectura.
 */

import { resolveApiBaseUrl } from "@/lib/api-base-url";
import type { StudyCatalog } from "@/features/estudios/study-model";
import { parseStudyCatalog } from "@/features/estudios/study-model";

export const ESTUDIOS_API_PATH = "/api/auto/estudios";

export class EstudiosLoadError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
    this.name = "EstudiosLoadError";
  }
}

export type EstudiosCatalogLoader = (
  accountId: string,
  signal?: AbortSignal,
) => Promise<StudyCatalog>;

export async function fetchEstudiosRaw(
  accountId: string,
  signal?: AbortSignal,
): Promise<unknown> {
  const base = resolveApiBaseUrl();
  const response = await fetch(`${base}${ESTUDIOS_API_PATH}`, {
    method: "GET",
    headers: {
      "X-Account-Id": accountId,
      Accept: "application/json",
    },
    credentials: "include",
    signal,
  });
  if (!response.ok) {
    let detail = "";
    try {
      const body = (await response.json()) as unknown;
      if (body && typeof body === "object" && "detail" in body) {
        const raw = (body as { detail: unknown }).detail;
        detail = typeof raw === "string" ? raw : JSON.stringify(raw);
      }
    } catch {
      detail = "";
    }
    throw new EstudiosLoadError(
      `No se pudieron cargar los estudios (${response.status})${detail ? `: ${detail}` : ""}`,
      response.status,
    );
  }
  return response.json() as Promise<unknown>;
}

export const loadEstudiosCatalog: EstudiosCatalogLoader = async (
  accountId,
  signal,
) => parseStudyCatalog(await fetchEstudiosRaw(accountId, signal));

async function postEstudiosAction(
  accountId: string,
  path: string,
  body?: Record<string, unknown>,
): Promise<unknown> {
  const base = resolveApiBaseUrl();
  const response = await fetch(`${base}${ESTUDIOS_API_PATH}${path}`, {
    method: "POST",
    headers: {
      "X-Account-Id": accountId,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    credentials: "include",
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    let detail = "";
    try {
      const payload = (await response.json()) as unknown;
      if (payload && typeof payload === "object" && "detail" in payload) {
        const raw = (payload as { detail: unknown }).detail;
        detail = typeof raw === "string" ? raw : JSON.stringify(raw);
      }
    } catch {
      detail = "";
    }
    throw new EstudiosLoadError(
      `La acción sobre el estudio falló (${response.status})${detail ? `: ${detail}` : ""}`,
      response.status,
    );
  }
  return response.json().catch(() => ({})) as Promise<unknown>;
}

/**
 * Controles de ejecución (perfil synthetic). El backend real todavía no
 * publica estas rutas: en local fallan de forma honesta sin simular éxito.
 */
export function startSyntheticStudyRun(accountId: string): Promise<unknown> {
  return postEstudiosAction(accountId, "/runs", {
    profile: "synthetic",
    mode: "B",
  });
}

export function cancelStudyRun(
  accountId: string,
  studyId: string,
): Promise<unknown> {
  return postEstudiosAction(
    accountId,
    `/runs/${encodeURIComponent(studyId)}/cancel`,
  );
}

export function resumeStudyRun(
  accountId: string,
  studyId: string,
): Promise<unknown> {
  return postEstudiosAction(
    accountId,
    `/runs/${encodeURIComponent(studyId)}/resume`,
  );
}

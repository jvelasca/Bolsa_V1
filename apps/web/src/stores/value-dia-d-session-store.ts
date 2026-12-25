/**
 * Sesión «viaje en el tiempo» — simulación DÍA-D por valor (Sim Walk con `valueSymbol`).
 *
 * Vive sólo en memoria: alimenta el banner rojo de la página y el chip de la barra
 * superior mientras la simulación está abierta. No se persiste: al recargar, la página
 * reabre el run desde la URL/servidor, no desde un estado local caducado.
 */

import { create } from "zustand";

export type ValueDiaDSessionPhase =
  | "setup"
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export type ValueDiaDSession = {
  symbol: string;
  diaD: string;
  /** Hoy real al lanzar (fecha fin fija del run). */
  today: string;
  mode: "A" | "B";
  policyLabel: string;
  phase: ValueDiaDSessionPhase;
  runId: string | null;
  /** Día que la película está mostrando (o último día simulado por el worker). */
  cursorDay: string | null;
  /** 0-based dentro de la curva diaria; `null` sin curva. */
  cursorIndex: number | null;
  totalDays: number | null;
  fullBleed: boolean;
};

type ValueDiaDSessionState = {
  session: ValueDiaDSession | null;
  open: (
    session: Omit<
      ValueDiaDSession,
      "cursorDay" | "cursorIndex" | "totalDays" | "fullBleed" | "runId"
    > & { runId?: string | null },
  ) => void;
  update: (patch: Partial<ValueDiaDSession>) => void;
  close: () => void;
};

export const useValueDiaDSessionStore = create<ValueDiaDSessionState>(
  (set) => ({
    session: null,
    open: (session) =>
      set((state) => ({
        session: {
          runId: null,
          cursorDay: null,
          cursorIndex: null,
          totalDays: null,
          fullBleed: state.session?.fullBleed ?? false,
          ...session,
        },
      })),
    update: (patch) =>
      set((state) =>
        state.session ? { session: { ...state.session, ...patch } } : state,
      ),
    close: () => set({ session: null }),
  }),
);

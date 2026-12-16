/**
 * V1.36 — cockpit Mercado fase POSICIÓN (integración UI).
 */

import { cleanup, render, screen, fireEvent } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { ReactElement } from "react";
import type {
  InstrumentDailyOpinionV1,
  OperationalPlanViewV1,
  PositionDto,
} from "@bolsa/shared";
import { OperativaCockpitCard } from "@/features/trading/operativa-cockpit-card";
import type { InstrumentOperationalContextV1 } from "@/features/trading/use-instrument-operational-context";
import { stubNarrowViewport, stubWideViewport } from "@/lib/test-viewport";
import { vectorContract } from "@/test/data-quality-vectors";

const useInstrumentOperationalContext = vi.fn();

const portfolioReconStatusFromReport = vi.fn(() => "ok");

vi.mock("@/features/trading/use-instrument-operational-context", () => ({
  useInstrumentOperationalContext: (...args: unknown[]) =>
    useInstrumentOperationalContext(...args),
}));

vi.mock("@/features/operational-console/use-ops-self-eval", () => ({
  useOpsSelfEval: () => ({ data: undefined, isLoading: false }),
  portfolioReconStatusFromReport: (...args: unknown[]) =>
    portfolioReconStatusFromReport(...args),
}));

const useMesaEntriesBlocked = vi.fn(() => ({
  entriesBlocked: false,
  killOn: false,
  vetoed: 0,
  incidentCount: 0,
  incidentsFailed: false,
  paperDExecuteEnv: false,
}));

vi.mock("@/features/mesa/use-mesa-entries-blocked", () => ({
  useMesaEntriesBlocked: (...args: unknown[]) => useMesaEntriesBlocked(...args),
}));

vi.mock("@/features/trading/use-position-journey-readout", () => ({
  usePositionJourneyReadout: () => null,
}));

vi.mock("@/features/accounts/use-active-account", () => ({
  useActiveAccount: () => ({
    effectiveAccountId: "acc-1",
    account: { id: "acc-1" },
    isLoading: false,
  }),
}));

vi.mock("@/stores/supervised-f3-queue-store", () => ({
  useSupervisedF3QueueStore: (
    sel: (s: {
      enqueue: () => string;
      setActive: () => void;
      items: unknown[];
    }) => unknown,
  ) => sel({ enqueue: vi.fn(() => "q1"), setActive: vi.fn(), items: [] }),
}));

vi.mock("@/stores/trading-layout-store", () => ({
  useTradingLayoutStore: (
    sel: (s: {
      operationsOpen: boolean;
      toggleOperations: () => void;
    }) => unknown,
  ) => sel({ operationsOpen: false, toggleOperations: vi.fn() }),
}));

vi.mock("@/features/confirm/confirm-drawer", () => ({
  openConfirmDrawer: vi.fn(),
  formatConfirmDrawerCtaLabel: () => "Revisar Confirm",
}));

vi.mock("@/features/trading/demo-book-prefs", () => ({
  loadDemoBookPrefs: () => ({ mode: "semi" }),
  demoBookAllowsEnqueueConfirm: () => true,
}));

vi.mock("@/features/trading/use-demo-book-prefs", () => ({
  useDemoBookPrefs: () => ({ mode: "semi" }),
}));

vi.mock("@/features/trading/demo-book-auto-arm", () => ({
  loadAutoArm: () => ({ armed: false, armedAt: null, confirmPhrase: null }),
  useAutoArmArmed: () => false,
}));

const useMercadoDecisionSurfacePrefs = vi.fn(() => ({ placement: "panel" }));

vi.mock("@/features/trading/use-mercado-decision-surface-prefs", () => ({
  useMercadoDecisionSurfacePrefs: (...args: unknown[]) =>
    useMercadoDecisionSurfacePrefs(...args),
  useSetDecisionSurfacePlacement: () => vi.fn(),
}));

afterEach(() => cleanup());

function plan(
  partial: Partial<OperationalPlanViewV1> = {},
): OperationalPlanViewV1 {
  return {
    phase: "position",
    phaseLabel: "Posición activa",
    direction: "long",
    entry: 100,
    stopVigente: 95,
    stopInicial: 95,
    target1: 105,
    target2: 110,
    target1Reached: false,
    target2Reached: false,
    target1Touched: false,
    target1Managed: false,
    target2Touched: false,
    target2Managed: false,
    expectedRR: 2,
    riskR: 1,
    currentPrice: 102,
    unrealizedR: 0.4,
    trailingActive: false,
    trailingPeakMfeR: null,
    trailingPeakPrice: null,
    trailingStopHint: null,
    trailingDistanceR: null,
    exitAuthorityHint: null,
    hasPlan: true,
    emptyCopy: "Sin plan operativo",
    ...partial,
  };
}

function openPosition(
  operationalOverrides: Record<string, unknown> = {},
): PositionDto {
  return {
    id: "p1",
    instrumentId: "inst-aapl",
    symbol: "AAPL",
    name: "Apple",
    quantity: 10,
    avgCost: 100,
    lastPrice: 102,
    marketValue: 1020,
    unrealizedPnl: 20,
    unrealizedPnlPct: 2,
    operational: {
      status: "PROTECTED",
      direction: "long",
      tradePlanId: "tp-1",
      plannedEntry: 100,
      actualEntry: 100,
      initialStop: 95,
      currentStop: 95,
      target1: 105,
      target2: 110,
      unrealizedR: 0.4,
      ...operationalOverrides,
    },
  };
}

function posicionContext(
  overrides: Partial<InstrumentOperationalContextV1> = {},
): InstrumentOperationalContextV1 {
  return {
    instrumentId: "inst-aapl",
    accountId: "acc-1",
    phase: "posicion",
    plan: plan(),
    showsPlanLevels: true,
    trailing: {
      show: false,
      stopVigente: 95,
      stopSugerido: null,
      applied: false,
      label: "↗ Trailing sugerido",
      stopVigenteLabel: "Stop operativo",
      stopSugeridoLabel: "Stop sugerido",
      statusLabel: null,
    },
    study: null,
    originStudy: null,
    position: openPosition(),
    positionMeasured: true,
    portfolioError: false,
    studiesMeasured: true,
    studiesError: false,
    studiesTruncated: false,
    inEstudio: true,
    inConfirmQueue: false,
    confirmQueueCount: 0,
    orderPendingFill: false,
    submitIntent: null,
    loading: false,
    ...overrides,
  };
}

function renderCockpit(ui: ReactElement) {
  return render(ui);
}

describe("OperativaCockpitCard POSICIÓN V1.40", () => {
  beforeEach(() => {
    portfolioReconStatusFromReport.mockReturnValue("ok");
    useInstrumentOperationalContext.mockReturnValue(posicionContext());
    useMesaEntriesBlocked.mockReturnValue({
      entriesBlocked: false,
      killOn: false,
      vetoed: 0,
      incidentCount: 0,
      incidentsFailed: false,
      paperDExecuteEnv: false,
    });
  });

  it("shows phase Posición and decision surface (V1.61)", () => {
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    const cockpit = screen.getByTestId("operativa-cockpit");
    expect(cockpit.getAttribute("data-phase")).toBe("posicion");
    expect(cockpit.getAttribute("data-instrument-id")).toBe("inst-aapl");
    expect(cockpit.getAttribute("data-symbol")).toBe("AAPL");
    expect(cockpit.getAttribute("data-position-id")).toBe("p1");
    expect(cockpit.getAttribute("data-trade-plan-id")).toBe("tp-1");
    expect(screen.getByTestId("operativa-cockpit-phase").textContent).toBe(
      "Posición",
    );
    expect(screen.getByTestId("position-operational-star-card")).toBeTruthy();
    expect(screen.queryByTestId("position-operating-summary")).toBeNull();
    expect(screen.getByTestId("position-decision-headline").textContent).toBe(
      "Protegida",
    );
    expect(
      screen.getByTestId("operativa-cockpit-pov-state").textContent,
    ).toMatch(/protegid/i);
    expect(screen.getByTestId("position-decision-stop")).toBeTruthy();
    expect(screen.getByTestId("position-decision-t1")).toBeTruthy();
    expect(screen.getByTestId("position-decision-t2")).toBeTruthy();
  });

  it("GP-V161-03: omits OperationalPlanView in posición (levels on surface)", () => {
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(screen.queryByTestId("operativa-cockpit-plan-AAPL")).toBeNull();
    expect(screen.getByTestId("position-decision-pnl")).toBeTruthy();
    expect(screen.getByTestId("position-decision-price")).toBeTruthy();
  });

  it("shows PLAN DE LA POSICIÓN (not separate Exit Route) in posición", () => {
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(screen.queryByTestId("exit-route-AAPL")).toBeNull();
    expect(screen.getByTestId("operator-position-plan")).toBeTruthy();
    expect(screen.getByTestId("mission-step-stop").textContent).toMatch(
      /Protección/,
    );
    expect(screen.getByTestId("mission-step-t1").textContent).toMatch(/T1/);
  });

  it("shows single primary CTA Mantener in posición (no secondary exit buttons)", () => {
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(
      screen.getByTestId("operativa-cockpit-pov-action").textContent,
    ).toMatch(/Mantener/i);
    expect(screen.getAllByText("Mantener").length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByTestId("position-exit-reduce-AAPL")).toBeNull();
    expect(screen.queryByTestId("position-exit-full-AAPL")).toBeNull();
  });

  it("does not show entry summary in preparada phase — Entry Decision Surface (V1.62)", () => {
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        phase: "preparada",
        position: null,
        showsPlanLevels: true,
        study: {
          instrumentId: "inst-aapl",
          symbol: "AAPL",
          hasOperationalPlan: true,
          tradePlanStatus: "ARMED",
          studiedAt: "2026-08-31T09:00:00.000Z",
          entry: 100,
          stop: 94,
          target1: 112,
          target2: 124,
        } as never,
      }),
    );
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(
      screen.getByTestId("operativa-cockpit").getAttribute("data-phase"),
    ).toBe("preparada");
    expect(screen.queryByTestId("entry-operating-summary")).toBeNull();
    expect(screen.getByTestId("entry-decision-surface")).toBeTruthy();
    expect(screen.getByTestId("entry-decision-headline").textContent).toBe(
      "AAPL · Oportunidad · Esperar trigger",
    );
    expect(
      screen.getByTestId("operativa-cockpit-entry-action").textContent,
    ).toMatch(/Preparar operación/i);
    expect(screen.queryByTestId("operativa-cockpit-plan-AAPL")).toBeNull();
  });

  it("entriesBlocked → Entradas bloqueadas on preparada", () => {
    useMesaEntriesBlocked.mockReturnValue({
      entriesBlocked: true,
      killOn: true,
      vetoed: 0,
      incidentCount: 0,
      incidentsFailed: false,
      paperDExecuteEnv: false,
    });
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        phase: "preparada",
        position: null,
        showsPlanLevels: true,
        study: {
          instrumentId: "inst-aapl",
          symbol: "AAPL",
          hasOperationalPlan: true,
          tradePlanStatus: "ARMED",
          studiedAt: "2026-08-31T09:00:00.000Z",
          entry: 100,
          stop: 94,
          target1: 112,
          target2: 124,
        } as never,
      }),
    );
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(
      screen.getByTestId("operativa-cockpit-entry-action").textContent,
    ).toMatch(/Entradas bloqueadas/i);
    expect(screen.getByTestId("entry-operating-phrase").textContent).toMatch(
      /bloqueadas/i,
    );
  });
});

describe("OperativaCockpitCard V1.62 Entry Decision Surface", () => {
  beforeEach(() => {
    portfolioReconStatusFromReport.mockReturnValue("ok");
    useMesaEntriesBlocked.mockReturnValue({
      entriesBlocked: false,
      killOn: false,
      vetoed: 0,
      incidentCount: 0,
      incidentsFailed: false,
      paperDExecuteEnv: false,
    });
  });

  it("GP-V162-02: disparada uses amber tone", () => {
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        phase: "disparada",
        position: null,
        showsPlanLevels: true,
        study: {
          instrumentId: "inst-aapl",
          symbol: "AAPL",
          hasOperationalPlan: true,
          tradePlanStatus: "TRIGGERED",
          studiedAt: "2026-08-31T09:00:00.000Z",
          entry: 100,
          stop: 94,
          target1: 112,
          target2: 124,
        } as never,
      }),
    );
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(
      screen.getByTestId("entry-decision-surface").getAttribute("data-tone"),
    ).toBe("amber");
  });

  it("GP-V162-05: DECISIÓN and EJECUCIÓN visible on entry surface", () => {
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        phase: "preparada",
        position: null,
        showsPlanLevels: true,
        study: {
          instrumentId: "inst-aapl",
          symbol: "AAPL",
          hasOperationalPlan: true,
          tradePlanStatus: "ARMED",
          studiedAt: "2026-08-31T09:00:00.000Z",
          entry: 100,
          stop: 94,
          target1: 112,
          target2: 124,
        } as never,
      }),
    );
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(screen.getByTestId("entry-decision-execution").textContent).toMatch(
      /Ejecución/i,
    );
    expect(
      screen.getByTestId("operativa-cockpit-entry-action").textContent,
    ).toMatch(/Decisión/i);
  });

  it("GP-V172: why panel shows score + LONG and no COMPRAR", () => {
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        phase: "preparada",
        position: null,
        showsPlanLevels: true,
        study: {
          instrumentId: "inst-aapl",
          symbol: "AAPL",
          hasOperationalPlan: true,
          tradePlanStatus: "ARMED",
          studiedAt: "2026-08-31T09:00:00.000Z",
          opinion: "bullish",
          strength: 8.7,
          action: "recommend_long",
          entry: 100,
          stop: 94,
          target1: 112,
          target2: 124,
          expectedRR: 2,
          riskAmount: 250,
          invalidation: ["Cierre < 94"],
          trends: [
            { key: "short_term", display: "Tendencia alcista", value: "up" },
          ],
        } as never,
      }),
    );
    renderCockpit(
      <OperativaCockpitCard
        instrumentId="inst-aapl"
        symbol="AAPL"
        markPrice={101.5}
      />,
    );
    fireEvent.click(screen.getByTestId("operativa-cockpit-why"));
    expect(screen.getByTestId("decision-explain-score").textContent).toMatch(
      /AAPL · 8,7\/10/,
    );
    expect(screen.getByTestId("decision-explain-direction").textContent).toBe(
      "LONG",
    );
    expect(
      screen.getByTestId("decision-explain-direction").textContent,
    ).not.toMatch(/COMPRAR|BUY/i);
    expect(screen.getByTestId("decision-explain-entry-distance")).toBeTruthy();
    expect(screen.getByTestId("entry-decision-mark")).toBeTruthy();
    expect(screen.getByTestId("entry-decision-distance")).toBeTruthy();
    expect(screen.queryByText(/Ideal/i)).toBeNull();
    expect(screen.queryByText(/Máxima/i)).toBeNull();
  });
});

describe("OperativaCockpitCard V1.61 Decision Surface", () => {
  beforeEach(() => {
    portfolioReconStatusFromReport.mockReturnValue("ok");
    useInstrumentOperationalContext.mockReturnValue(posicionContext());
    useMesaEntriesBlocked.mockReturnValue({
      entriesBlocked: false,
      killOn: false,
      vetoed: 0,
      incidentCount: 0,
      incidentsFailed: false,
      paperDExecuteEnv: false,
    });
  });

  it("GP-V161-02: drift uses rose tone on decision surface", () => {
    portfolioReconStatusFromReport.mockReturnValue("drift");
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        position: openPosition({
          status: "PROTECTED",
          currentStop: 98,
        }),
      }),
    );
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    const card = screen.getByTestId("position-operational-star-card");
    expect(card.getAttribute("data-tone")).toBe("rose");
    expect(screen.getByTestId("position-decision-headline").textContent).toBe(
      "Recon drift",
    );
  });

  it("GP-V161-05: DECISIÓN and EJECUCIÓN lines visible", () => {
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(
      screen.getByTestId("position-decision-execution").textContent,
    ).toMatch(/Ejecución/i);
    expect(
      screen.getByTestId("operativa-cockpit-pov-action").textContent,
    ).toMatch(/Decisión/i);
  });
});

describe("OperativaCockpitCard POV star card V1.60", () => {
  beforeEach(() => {
    portfolioReconStatusFromReport.mockReturnValue("ok");
    useInstrumentOperationalContext.mockReturnValue(posicionContext());
    useMesaEntriesBlocked.mockReturnValue({
      entriesBlocked: false,
      killOn: false,
      vetoed: 0,
      incidentCount: 0,
      incidentsFailed: false,
      paperDExecuteEnv: false,
    });
  });

  it("GP-V160-01/02: T2_READY vs T2_EXECUTED en operativa-cockpit-pov-state", () => {
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        position: openPosition({
          status: "PARTIAL",
          remainingQuantity: 7,
          target1Leg: {
            status: "executed",
            fillId: "tx-t1",
            at: "2026-09-01T11:00:00.000Z",
          },
          target2Leg: {
            status: "triggered",
            at: "2026-09-01T13:00:00.000Z",
          },
        }),
      }),
    );
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    const povState = screen.getByTestId("operativa-cockpit-pov-state");
    expect(povState.getAttribute("data-state")).toBe("T2_READY");
    expect(povState.getAttribute("data-pov-state")).toBe("T2_READY");
    expect(povState.textContent).toMatch(/mesa MONITOR/i);
    expect(screen.getByTestId("position-decision-headline").textContent).toBe(
      "T2 alcanzado",
    );
    expect(screen.getByTestId("operativa-cockpit-phase").textContent).toBe(
      "Posición · T2 listo",
    );

    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        position: openPosition({
          status: "PARTIAL",
          remainingQuantity: 3,
          target1Leg: {
            status: "executed",
            fillId: "tx-t1",
            at: "2026-09-01T11:00:00.000Z",
          },
          target2Leg: {
            status: "executed",
            fillId: "tx-t2",
            at: "2026-09-01T14:00:00.000Z",
          },
        }),
      }),
    );
    cleanup();
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    const executed = screen.getByTestId("operativa-cockpit-pov-state");
    expect(executed.getAttribute("data-state")).toBe("T2_EXECUTED");
    expect(executed.getAttribute("data-pov-state")).toBe("T2_EXECUTED");
    expect(executed.textContent).toMatch(/T2 ejecutado/i);
    expect(screen.getByTestId("operativa-cockpit-phase").textContent).toBe(
      "Posición · T2 ejecutado",
    );
  });

  it("GP-V160-02: RECONCILIATION_DRIFT copy + recon chip CRITICAL (≠ unavailable)", () => {
    portfolioReconStatusFromReport.mockReturnValue("drift");
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        position: openPosition({
          status: "PROTECTED",
          currentStop: 98,
          revisions: [
            {
              revisionId: "r1",
              at: "2026-09-01T10:00:00.000Z",
              previousStop: 95,
              nextStop: 98,
              previousStatus: "OPEN",
              nextStatus: "PROTECTED",
              origin: "protect",
              reason: "protect",
            },
          ],
        }),
      }),
    );
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    const povState = screen.getByTestId("operativa-cockpit-pov-state");
    expect(povState.getAttribute("data-state")).toBe("RECONCILIATION_DRIFT");
    expect(povState.getAttribute("data-pov-state")).toBe(
      "RECONCILIATION_DRIFT",
    );
    expect(povState.textContent).toMatch(/discrepancia de cartera/i);
    expect(povState.textContent).not.toMatch(/RECONCILIATION_ERROR/);
    const recon = screen.getByTestId("operativa-cockpit-recon");
    expect(recon.getAttribute("data-recon")).toBe("CRITICAL");
    expect(screen.getByTestId("operativa-cockpit-phase").textContent).toBe(
      "Posición · Recon drift",
    );
  });

  it("GP-V160-03/04: stop history colapsable con data-testid", () => {
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        position: openPosition({
          status: "PROTECTED",
          currentStop: 102,
          revisions: [
            {
              revisionId: "r1",
              at: "2026-09-01T10:00:00.000Z",
              previousStop: 95,
              nextStop: 98,
              previousStatus: "OPEN",
              nextStatus: "PROTECTED",
              origin: "protect",
              reason: "protect",
            },
            {
              revisionId: "r2",
              at: "2026-09-01T12:00:00.000Z",
              previousStop: 98,
              nextStop: 102,
              previousStatus: "PROTECTED",
              nextStatus: "PROTECTED",
              origin: "trail",
              reason: "trail",
            },
          ],
        }),
      }),
    );
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(screen.queryByTestId("operativa-cockpit-stop-history")).toBeNull();
    fireEvent.click(
      screen.getByTestId("operativa-cockpit-stop-history-toggle"),
    );
    const history = screen.getByTestId("operativa-cockpit-stop-history");
    expect(history.textContent).toMatch(/Protect/);
    expect(history.textContent).toMatch(/Trail #1/);
    expect(history.textContent).toMatch(/102\.00/);
  });
});

describe("OperativaCockpitCard honesty wiring (V1.41.2)", () => {
  it("passes entriesBlocked, gateStatus and orderPending into builders", () => {
    const src = readFileSync(
      resolve(__dirname, "operativa-cockpit-card.tsx"),
      "utf8",
    );
    expect(src).toMatch(/useMesaEntriesBlocked/);
    expect(src).toMatch(/entriesBlocked,/);
    expect(src).toMatch(/gateStatus: opinion\?\.gateStatus/);
    expect(src).toMatch(/orderPending: context\.orderPendingFill/);
  });

  it("feeds orderPendingFill into summaries for ExecutionState (V1.42 F2)", () => {
    const src = readFileSync(
      resolve(__dirname, "operativa-cockpit-card.tsx"),
      "utf8",
    );
    expect(src).toMatch(/orderPending: context\.orderPendingFill/);
  });

  it("feeds submitIntent into summaries + UNKNOWN → Ver operaciones (V1.42 F2b)", () => {
    const src = readFileSync(
      resolve(__dirname, "operativa-cockpit-card.tsx"),
      "utf8",
    );
    expect(src).toMatch(/submitIntent=\{context\.submitIntent\}/);
    expect(src).toMatch(/buildExecutionState|buildPositionOperatingTruth/);
    expect(src).toMatch(/unknownExecution/);
    expect(src).toMatch(/Ver operaciones/);
  });

  it("uses PositionOperatingTruth on open-position path (V1.42 F3)", () => {
    const src = readFileSync(
      resolve(__dirname, "operativa-cockpit-card.tsx"),
      "utf8",
    );
    expect(src).toMatch(/buildPositionOperatingTruth/);
    expect(src).not.toMatch(/pot=\{positionPot\}/);
  });

  it("chrome DECISIÓN + CONTEXTO→ESTADO→ACCIÓN (V1.42 F5)", () => {
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    const cockpit = screen.getByTestId("operativa-cockpit");
    expect(cockpit.getAttribute("aria-label")).toBe("DECISIÓN · AAPL");
    expect(screen.getByTestId("decision-contexto")).toBeTruthy();
    expect(screen.getByTestId("decision-estado")).toBeTruthy();
    expect(screen.getByTestId("decision-accion")).toBeTruthy();
    const src = readFileSync(
      resolve(__dirname, "operativa-cockpit-card.tsx"),
      "utf8",
    );
    expect(src).toMatch(/mapPovPrimaryActionToExitCtaKind|positionPov/);
    expect(src).toMatch(/Confirm es la única firma/);
    expect(src).toMatch(/Ranking ≠ BUY/);
  });

  it("single primary CTA: disparada + cola Confirm does not dual-propose (V1.42 F5)", () => {
    const src = readFileSync(
      resolve(__dirname, "operativa-cockpit-card.tsx"),
      "utf8",
    );
    expect(src).toMatch(/inConfirmPath/);
    expect(src).toMatch(/showPropose/);
    expect(src).toMatch(/!inConfirmPath/);
  });
});

describe("OperativaCockpitCard V1.63 Decision Surface placement", () => {
  beforeEach(() => {
    portfolioReconStatusFromReport.mockReturnValue("ok");
    useMesaEntriesBlocked.mockReturnValue({
      entriesBlocked: false,
      killOn: false,
      vetoed: 0,
      incidentCount: 0,
      incidentsFailed: false,
      paperDExecuteEnv: false,
    });
    useMercadoDecisionSurfacePrefs.mockReturnValue({ placement: "panel" });
    useInstrumentOperationalContext.mockReturnValue(posicionContext());
  });

  it("GP-V163-02: panel mode shows decision surface cards; hint hidden", () => {
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(screen.getByTestId("position-operational-star-card")).toBeTruthy();
    expect(screen.queryByTestId("decision-surface-on-chart-hint")).toBeNull();
    expect(
      screen.getByTestId("decision-surface-placement-toggle"),
    ).toBeTruthy();
  });

  it("GP-V163-03: chart mode shows hint; hides decision surface cards in ESTADO", () => {
    useMercadoDecisionSurfacePrefs.mockReturnValue({ placement: "chart" });
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(screen.getByTestId("decision-surface-on-chart-hint")).toBeTruthy();
    expect(screen.queryByTestId("position-operational-star-card")).toBeNull();
    expect(screen.queryByTestId("entry-decision-surface")).toBeNull();
  });

  it("GP-V163-05: ACCIÓN CTA present in panel and chart modes", () => {
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(screen.getByTestId("decision-accion")).toBeTruthy();
    expect(screen.getByTestId("operativa-cockpit-pov-action")).toBeTruthy();
    expect(screen.queryByText(/^COMPRAR$/i)).toBeNull();

    useMercadoDecisionSurfacePrefs.mockReturnValue({ placement: "chart" });
    cleanup();
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(screen.getByTestId("decision-accion")).toBeTruthy();
    expect(screen.getByText("Mantener")).toBeTruthy();
    expect(screen.queryByText(/^COMPRAR$/i)).toBeNull();
  });
});

describe("OperativaCockpitCard — aviso de entradas bloqueadas", () => {
  beforeEach(() => {
    portfolioReconStatusFromReport.mockReturnValue("ok");
    useMercadoDecisionSurfacePrefs.mockReturnValue({ placement: "panel" });
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        phase: "vigilar",
        position: null,
        plan: plan({ phase: "none", hasPlan: false }),
      }),
    );
  });

  it("muestra el aviso y no desactiva la CTA de Confirm", () => {
    useMesaEntriesBlocked.mockReturnValue({
      entriesBlocked: true,
      killOn: true,
      vetoed: 0,
      incidentCount: 0,
      incidentsFailed: false,
      paperDExecuteEnv: false,
    });
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(
      screen.getByTestId("operativa-cockpit-blocked-hint").textContent,
    ).toMatch(/Entradas bloqueadas/i);
    expect(screen.getByTestId("operativa-cockpit-cta-vigilar")).toBeTruthy();
  });

  it("con entradas bloqueadas y fase propuesta, Confirm existe y sigue habilitado", () => {
    useMesaEntriesBlocked.mockReturnValue({
      entriesBlocked: true,
      killOn: true,
      vetoed: 0,
      incidentCount: 0,
      incidentsFailed: false,
      paperDExecuteEnv: false,
    });
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        phase: "propuesta",
        position: null,
        showsPlanLevels: true,
        study: {
          instrumentId: "inst-aapl",
          symbol: "AAPL",
          hasOperationalPlan: true,
          tradePlanStatus: "ARMED",
          studiedAt: "2026-11-11T09:00:00.000Z",
          entry: 100,
          stop: 94,
          target1: 112,
          target2: 124,
        } as never,
      }),
    );
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );

    // La firma del cierre es la única puerta que el bloqueo no puede cerrar.
    const confirm = screen.getByTestId("operativa-cockpit-cta-confirm");
    expect((confirm as HTMLButtonElement).disabled).toBe(false);
    expect(confirm.textContent?.trim().length).toBeGreaterThan(0);
  });

  it("no muestra el aviso sin bloqueo", () => {
    useMesaEntriesBlocked.mockReturnValue({
      entriesBlocked: false,
      killOn: false,
      vetoed: 0,
      incidentCount: 0,
      incidentsFailed: false,
      paperDExecuteEnv: false,
    });
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(screen.queryByTestId("operativa-cockpit-blocked-hint")).toBeNull();
  });
});

describe("OperativaCockpitCard V2.47 — móvil", () => {
  beforeEach(() => {
    portfolioReconStatusFromReport.mockReturnValue("ok");
    useMesaEntriesBlocked.mockReturnValue({
      entriesBlocked: false,
      killOn: false,
      vetoed: 0,
      incidentCount: 0,
      incidentsFailed: false,
      paperDExecuteEnv: false,
    });
    useMercadoDecisionSurfacePrefs.mockReturnValue({ placement: "panel" });
    useInstrumentOperationalContext.mockReturnValue(posicionContext());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("en teléfono declara el ancho y el disparador de «¿Por qué?» ocupa la fila", () => {
    stubNarrowViewport();
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    const root = screen.getByTestId("operativa-cockpit");
    expect(root.getAttribute("data-cabin-width")).toBe("narrow");
    // La composición de 4 niveles y la fase no cambian con el ancho.
    expect(root.getAttribute("data-cabin-composition")).toBe("4-levels");
    expect(screen.getByTestId("decision-accion")).toBeTruthy();
    expect(screen.getByTestId("operativa-cockpit-why").className).toMatch(
      /w-full/,
    );
  });

  it("en escritorio el disparador de «¿Por qué?» conserva su ancho natural", () => {
    stubWideViewport();
    renderCockpit(
      <OperativaCockpitCard instrumentId="inst-aapl" symbol="AAPL" />,
    );
    expect(
      screen.getByTestId("operativa-cockpit").getAttribute("data-cabin-width"),
    ).toBe("wide");
    expect(screen.getByTestId("operativa-cockpit-why").className).not.toMatch(
      /w-full/,
    );
  });
});

describe("OperativaCockpitCard — alta en Estudio (guarda de doble clic)", () => {
  function descubiertoContext(): InstrumentOperationalContextV1 {
    return {
      instrumentId: "inst-aapl",
      accountId: "acc-1",
      phase: "descubierto",
      plan: plan({ hasPlan: false, emptyCopy: "Sin plan operativo" }),
      showsPlanLevels: false,
      trailing: {
        show: false,
        stopVigente: null,
        stopSugerido: null,
        applied: false,
        label: "",
        stopVigenteLabel: "",
        stopSugeridoLabel: "",
        statusLabel: null,
      },
      study: null,
      originStudy: null,
      position: null,
      positionMeasured: true,
      portfolioError: false,
      studiesMeasured: true,
      studiesError: false,
      studiesTruncated: false,
      inEstudio: false,
      inConfirmQueue: false,
      confirmQueueCount: 0,
      orderPendingFill: false,
      submitIntent: null,
      loading: false,
    };
  }

  beforeEach(() => {
    useMercadoDecisionSurfacePrefs.mockReturnValue({ placement: "panel" });
    useInstrumentOperationalContext.mockReturnValue(descubiertoContext());
  });

  it("con el alta en vuelo la CTA queda deshabilitada y no dispara", () => {
    const onAddToEstudio = vi.fn();
    renderCockpit(
      <OperativaCockpitCard
        instrumentId="inst-aapl"
        symbol="AAPL"
        onAddToEstudio={onAddToEstudio}
        addToEstudioPending
      />,
    );

    const cta = screen.getByTestId("operativa-cockpit-cta-estudio");
    expect(cta).toBeDisabled();
    expect(cta.textContent).toContain("Dando de alta…");
    fireEvent.click(cta);
    expect(onAddToEstudio).not.toHaveBeenCalled();
  });

  it("sin pendiente la CTA dispara el alta una vez", () => {
    const onAddToEstudio = vi.fn();
    renderCockpit(
      <OperativaCockpitCard
        instrumentId="inst-aapl"
        symbol="AAPL"
        onAddToEstudio={onAddToEstudio}
      />,
    );

    const cta = screen.getByTestId("operativa-cockpit-cta-estudio");
    expect(cta).not.toBeDisabled();
    fireEvent.click(cta);
    expect(onAddToEstudio).toHaveBeenCalledTimes(1);
  });
});

describe("OperativaCockpitCard A-09 dataQuality de la opinión", () => {
  function opinionWithQuality(
    quality: InstrumentDailyOpinionV1["dataQuality"],
  ): InstrumentDailyOpinionV1 {
    return {
      id: "ido-1",
      instrumentId: "inst-aapl",
      accountId: "acc-1",
      asOfBarDate: "2026-12-16",
      stance: "hold_watch",
      dictamenStars: 3,
      strategyStars: 4,
      ioScore: 55,
      faScore: 70,
      taScore: 60,
      distress: false,
      reasons: ["neutral_no_position"],
      gateStatus: "PASS",
      topId: "top_inst-aapl",
      topVersion: 1,
      source: "on_demand",
      engineVersion: "opinion_v1",
      dataQuality: quality,
      idempotencyKey: "inst-aapl|2026-12-16|on_demand|acc-1",
      computedAt: "2026-12-16T18:00:00.000Z",
      createdAt: "2026-12-16T18:00:00.000Z",
      updatedAt: "2026-12-16T18:00:00.000Z",
    };
  }

  function renderWithOpinion(opinion: InstrumentDailyOpinionV1) {
    useInstrumentOperationalContext.mockReturnValue(
      posicionContext({
        phase: "preparada",
        position: null,
        showsPlanLevels: true,
        study: {
          instrumentId: "inst-aapl",
          symbol: "AAPL",
          hasOperationalPlan: true,
          tradePlanStatus: "ARMED",
          studiedAt: "2026-12-16T09:00:00.000Z",
          opinion: "bullish",
          strength: 8.7,
          action: "recommend_long",
          entry: 100,
          stop: 94,
          target1: 112,
          target2: 124,
          expectedRR: 2,
          riskAmount: 250,
          invalidation: ["Cierre < 94"],
          trends: [
            { key: "short_term", display: "Tendencia alcista", value: "up" },
          ],
        } as never,
      }),
    );
    renderCockpit(
      <OperativaCockpitCard
        instrumentId="inst-aapl"
        symbol="AAPL"
        opinion={opinion}
      />,
    );
    fireEvent.click(screen.getByTestId("operativa-cockpit-why"));
  }

  beforeEach(() => {
    portfolioReconStatusFromReport.mockReturnValue("ok");
    useMesaEntriesBlocked.mockReturnValue({
      entriesBlocked: false,
      killOn: false,
      vetoed: 0,
      incidentCount: 0,
      incidentsFailed: false,
      paperDExecuteEnv: false,
    });
  });

  it("propaga opinion.dataQuality válido hasta buildDecisionExplainView y el panel", () => {
    const quality = vectorContract(
      "all-states-zero-null-empty-unknown-not-evaluated-unavailable-stale",
    );
    renderWithOpinion(opinionWithQuality(quality));

    expect(
      screen.getByTestId("decision-explain-data-quality-zero").parentElement!
        .textContent,
    ).toContain("0");
    expect(
      screen.getByTestId("decision-explain-data-quality-stale").parentElement!
        .textContent,
    ).toContain("12.5");
  });

  it("declara ausencia fail-closed si la opinión no trae dataQuality", () => {
    renderWithOpinion(opinionWithQuality(null));

    const summary = screen.getByTestId(
      "decision-explain-data-quality-summary",
    ).textContent!;
    expect(summary).toContain("bloquea apertura");
    expect(
      screen.getByTestId("decision-explain-data-quality-marketData")
        .parentElement!.textContent,
    ).toContain("Desconocido");
    expect(
      screen.queryByTestId("decision-explain-data-quality-zero"),
    ).toBeNull();
  });

  it("rechaza un dataQuality manipulado de la opinión sin publicar sus valores", () => {
    const tampered = JSON.parse(
      JSON.stringify(
        vectorContract(
          "all-states-zero-null-empty-unknown-not-evaluated-unavailable-stale",
        ),
      ),
    );
    tampered.fields.zero.value = 999;
    renderWithOpinion(
      opinionWithQuality(
        tampered as unknown as InstrumentDailyOpinionV1["dataQuality"],
      ),
    );

    expect(
      screen.getByTestId("decision-explain-data-quality-status").textContent,
    ).toBe("Contrato de calidad inválido");
    expect(
      screen.getByTestId("decision-explain-section-data-quality").textContent,
    ).not.toContain("999");
  });
});

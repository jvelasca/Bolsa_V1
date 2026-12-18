import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ValueDiaDFeedbackPanel } from "@/features/auto-sim-walk/value-dia-d-feedback-panel";
import type { ValueVerdictView } from "@/features/auto-sim-walk/value-dia-d-feedback-model";

const applyPortfolioAutoFeedback = vi.fn();

vi.mock("@/features/accounts/use-active-account", () => ({
  useActiveAccount: () => ({
    account: null,
    effectiveAccountId: "acc-1",
    accounts: [],
    isLoading: false,
  }),
}));

vi.mock("@/lib/api", () => ({
  api: {
    applyPortfolioAutoFeedback: (...args: unknown[]) =>
      applyPortfolioAutoFeedback(...args),
  },
}));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const verdict: ValueVerdictView = {
  verdict: "CONFIRMED",
  signal: "dia_d_confirmed",
  reason: "beats_buy_and_hold",
  netReturnPct: 12.5,
  excessVsBuyHoldPct: 4,
  closedRoundTrips: 3,
  minClosedRoundTrips: 2,
  strategyDefinitionId: "def-1",
  strategyVersion: "2",
  proposedActions: [
    {
      kind: "dia_d_confirmed",
      label: "Confirmar estrategia del valor",
      detail: "Registra que la estrategia batió a comprar y mantener.",
    },
  ],
  source: "server",
};

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ValueDiaDFeedbackPanel
        verdict={verdict}
        simActions={[]}
        symbol="AAPL"
        instrumentId="inst-1"
        runId="run-1"
        diaD="2024-01-02"
        today="2024-03-01"
        onSaveEvidence={null}
      />
    </QueryClientProvider>,
  );
}

describe("ValueDiaDFeedbackPanel", () => {
  it("no aplica nada hasta confirmar el diálogo", async () => {
    applyPortfolioAutoFeedback.mockResolvedValue({ actions: [{ kind: "ok" }] });
    renderPanel();

    fireEvent.click(
      screen.getByTestId("value-dia-d-feedback-apply-dia_d_confirmed"),
    );
    expect(applyPortfolioAutoFeedback).not.toHaveBeenCalled();

    fireEvent.click(screen.getByTestId("confirm-action-cancel"));
    expect(applyPortfolioAutoFeedback).not.toHaveBeenCalled();

    fireEvent.click(
      screen.getByTestId("value-dia-d-feedback-apply-dia_d_confirmed"),
    );
    fireEvent.click(screen.getByTestId("confirm-action-accept"));

    await waitFor(() =>
      expect(applyPortfolioAutoFeedback).toHaveBeenCalledWith(
        "acc-1",
        expect.objectContaining({
          kind: "dia_d_confirmed",
          instrumentId: "inst-1",
          strategyDefinitionId: "def-1",
        }),
      ),
    );
  });
});

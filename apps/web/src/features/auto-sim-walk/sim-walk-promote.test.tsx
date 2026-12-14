import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    status = 400;
    constructor(message: string, status = 400) {
      super(message);
      this.status = status;
    }
  },
  api: {
    promoteSavedPortfolioAutoPolicy: vi.fn(),
  },
}));

import { api } from "@/lib/api";
import { SimWalkPromote } from "@/features/auto-sim-walk/sim-walk-promote";
import type { DiaDSimRunDto } from "@/features/auto-sim-walk/sim-walk-model";

function renderPromote(run: DiaDSimRunDto) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <SimWalkPromote run={run} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.mocked(api.promoteSavedPortfolioAutoPolicy).mockReset();
});

afterEach(cleanup);

describe("SimWalkPromote S6", () => {
  it("promote → armed=false / enabled=false en la respuesta", async () => {
    vi.mocked(api.promoteSavedPortfolioAutoPolicy).mockResolvedValue({
      armed: false,
      enabled: false,
      message:
        "Promote aplicado con enabled=false (armed=false). Activa con PUT si procede.",
      policy: { enabled: false },
    } as never);

    const run = {
      id: "run-1",
      accountId: "acc-1",
      status: "completed",
      payload: { savedPolicyId: "saved-abc" },
      progress: {},
      result: {},
      attempt: 1,
    } as DiaDSimRunDto;

    renderPromote(run);
    fireEvent.click(screen.getByTestId("sim-walk-promote-confirm-disarm"));
    fireEvent.click(screen.getByTestId("sim-walk-promote-confirm-enable"));
    fireEvent.click(screen.getByTestId("sim-walk-promote-submit"));

    await waitFor(() => {
      expect(api.promoteSavedPortfolioAutoPolicy).toHaveBeenCalledWith(
        "saved-abc",
        { actor: "sim-walk-s6" },
      );
    });
    await waitFor(() => {
      expect(screen.getByTestId("sim-walk-promote-ok").textContent).toMatch(
        /armed=false|enabled=false/i,
      );
    });
    const result = await vi.mocked(api.promoteSavedPortfolioAutoPolicy).mock
      .results[0]?.value;
    expect(result?.armed).toBe(false);
    expect(result?.enabled).toBe(false);
  });
});

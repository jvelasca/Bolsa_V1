import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  _resetSupervisedF3SyncForTests,
  ensureSupervisedF3Hydrated,
} from "@/features/trading/supervised-f3-sync";
import { useSupervisedF3QueueStore } from "@/stores/supervised-f3-queue-store";

const mocks = vi.hoisted(() => ({
  getAccountSupervisedF3: vi.fn(),
  syncAccountSupervisedF3: vi.fn(),
  getActiveAccountId: vi.fn(() => "acc-b"),
}));

vi.mock("@/lib/api", () => ({
  api: {
    getAccountSupervisedF3: mocks.getAccountSupervisedF3,
    syncAccountSupervisedF3: mocks.syncAccountSupervisedF3,
  },
}));

vi.mock("@/stores/active-account-store", () => ({
  getActiveAccountId: mocks.getActiveAccountId,
}));

describe("supervised-f3-sync — cola por cuenta", () => {
  beforeEach(() => {
    _resetSupervisedF3SyncForTests();
    useSupervisedF3QueueStore.setState({ items: [], activeId: null });
    mocks.getAccountSupervisedF3.mockReset();
    mocks.syncAccountSupervisedF3.mockReset();
    mocks.syncAccountSupervisedF3.mockResolvedValue({ data: {} });
    mocks.getActiveAccountId.mockReturnValue("acc-b");
  });

  afterEach(() => {
    _resetSupervisedF3SyncForTests();
    useSupervisedF3QueueStore.setState({ items: [], activeId: null });
  });

  it("al conmutar no reutiliza la cola de la cuenta anterior", async () => {
    useSupervisedF3QueueStore.setState({
      items: [
        {
          id: "old-1",
          enqueuedAt: "2026-12-30T00:00:00.000Z",
          scanId: "scan-old",
          symbol: "AAA",
          origin: "manual",
          payload: { symbol: "AAA" },
        },
      ],
      activeId: "old-1",
    });
    mocks.getAccountSupervisedF3.mockResolvedValue({
      data: {
        items: [
          {
            id: "new-1",
            enqueuedAt: "2026-12-30T01:00:00.000Z",
            scanId: "scan-new",
            symbol: "BBB",
            origin: "manual",
            payload: { symbol: "BBB" },
          },
        ],
        activeId: "new-1",
      },
    });

    await ensureSupervisedF3Hydrated("acc-b");

    expect(mocks.getAccountSupervisedF3).toHaveBeenCalledWith("acc-b");
    expect(useSupervisedF3QueueStore.getState().items.map((i) => i.id)).toEqual(
      ["new-1"],
    );
    expect(useSupervisedF3QueueStore.getState().activeId).toBe("new-1");
  });

  it("al conmutar no empuja la cola anterior a la cuenta nueva", async () => {
    vi.useFakeTimers();
    const { wireSupervisedF3PushSubscriptions } =
      await import("@/features/trading/supervised-f3-sync");
    wireSupervisedF3PushSubscriptions();
    useSupervisedF3QueueStore.setState({
      items: [
        {
          id: "old-1",
          enqueuedAt: "2026-12-30T00:00:00.000Z",
          scanId: "scan-old",
          symbol: "AAA",
          origin: "manual",
          payload: { symbol: "AAA" },
        },
      ],
      activeId: "old-1",
    });
    mocks.getAccountSupervisedF3.mockResolvedValue({
      data: { items: [], activeId: null },
    });

    const pending = ensureSupervisedF3Hydrated("acc-b");
    await pending;
    await vi.runAllTimersAsync();

    expect(mocks.syncAccountSupervisedF3).not.toHaveBeenCalledWith(
      "acc-b",
      expect.objectContaining({
        items: [expect.objectContaining({ id: "old-1" })],
      }),
    );
    expect(useSupervisedF3QueueStore.getState().items).toEqual([]);
    vi.useRealTimers();
  });
});

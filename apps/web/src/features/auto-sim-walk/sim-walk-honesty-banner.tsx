import {
  SIM_WALK_HONESTY_BODY,
  SIM_WALK_HONESTY_TITLE,
  SIM_WALK_VIRTUAL_MONEY,
} from "@/features/auto-sim-walk/sim-walk-honesty";

export function SimWalkHonestyBanner({
  barsSource,
}: {
  barsSource?: string | null;
}) {
  return (
    <div
      role="note"
      data-testid="sim-walk-honesty-banner"
      className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm"
    >
      <p className="font-semibold" data-testid="sim-walk-honesty-title">
        {SIM_WALK_HONESTY_TITLE}
      </p>
      <p className="mt-1 text-muted-foreground">{SIM_WALK_HONESTY_BODY}</p>
      <p
        className="mt-1 text-muted-foreground"
        data-testid="sim-walk-virtual-money"
      >
        {SIM_WALK_VIRTUAL_MONEY}
      </p>
      {barsSource ? (
        <p
          className="mt-1 text-xs text-muted-foreground"
          data-testid="sim-walk-bars-source"
        >
          Origen de barras: {barsSource}
        </p>
      ) : null}
    </div>
  );
}

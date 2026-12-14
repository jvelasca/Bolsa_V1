import {
  honestyCopyForMode,
  SIM_WALK_HONESTY_LABEL_B,
  SIM_WALK_MODE_A,
  SIM_WALK_MODE_B,
  SIM_WALK_VIRTUAL_MONEY,
  type SimWalkMode,
} from "@/features/auto-sim-walk/sim-walk-honesty";

export function SimWalkHonestyBanner({
  barsSource,
  mode,
  honestyLabel,
}: {
  barsSource?: string | null;
  mode?: SimWalkMode;
  honestyLabel?: string | null;
}) {
  const effectiveMode: SimWalkMode =
    mode === SIM_WALK_MODE_B || honestyLabel === SIM_WALK_HONESTY_LABEL_B
      ? SIM_WALK_MODE_B
      : SIM_WALK_MODE_A;
  const { title, body } = honestyCopyForMode(effectiveMode);

  return (
    <div
      role="note"
      data-testid="sim-walk-honesty-banner"
      className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm"
    >
      <p className="font-semibold" data-testid="sim-walk-honesty-title">
        {title}
      </p>
      <p
        className="mt-1 text-muted-foreground"
        data-testid="sim-walk-honesty-body"
      >
        {body}
      </p>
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

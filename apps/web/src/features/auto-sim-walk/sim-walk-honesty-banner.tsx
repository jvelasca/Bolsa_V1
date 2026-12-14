import {
  honestyCopyForMode,
  SIM_WALK_HONESTY_LABEL_B,
  SIM_WALK_LAB_POOL_FALLBACK_NOTE,
  SIM_WALK_LAB_POOL_MULTI_NOTE,
  SIM_WALK_LAB_POOL_SOURCE_LABEL,
  SIM_WALK_MODE_A,
  SIM_WALK_MODE_B,
  SIM_WALK_VIRTUAL_MONEY,
  type SimWalkMode,
} from "@/features/auto-sim-walk/sim-walk-honesty";

const LAB_POOL_FALLBACK = "executables_fallback";

export function SimWalkHonestyBanner({
  barsSource,
  labPoolSource,
  labPoolMaxPerSymbol,
  mode,
  honestyLabel,
}: {
  barsSource?: string | null;
  labPoolSource?: string | null;
  labPoolMaxPerSymbol?: number | null;
  mode?: SimWalkMode;
  honestyLabel?: string | null;
}) {
  const effectiveMode: SimWalkMode =
    mode === SIM_WALK_MODE_B || honestyLabel === SIM_WALK_HONESTY_LABEL_B
      ? SIM_WALK_MODE_B
      : SIM_WALK_MODE_A;
  const { title, body } = honestyCopyForMode(effectiveMode);
  const noCompetition =
    labPoolSource === LAB_POOL_FALLBACK ||
    (typeof labPoolMaxPerSymbol === "number" && labPoolMaxPerSymbol <= 1);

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
      {labPoolSource ? (
        <p
          className="mt-1 text-xs text-muted-foreground"
          data-testid="sim-walk-lab-pool-source"
        >
          {SIM_WALK_LAB_POOL_SOURCE_LABEL}: {labPoolSource}
        </p>
      ) : null}
      {labPoolSource && noCompetition ? (
        <p
          className="mt-1 text-xs font-medium text-amber-800 dark:text-amber-200"
          data-testid="sim-walk-lab-pool-no-competition"
        >
          {SIM_WALK_LAB_POOL_FALLBACK_NOTE}
        </p>
      ) : null}
      {labPoolSource && !noCompetition ? (
        <p
          className="mt-1 text-xs text-muted-foreground"
          data-testid="sim-walk-lab-pool-multi"
        >
          {SIM_WALK_LAB_POOL_MULTI_NOTE}
        </p>
      ) : null}
    </div>
  );
}

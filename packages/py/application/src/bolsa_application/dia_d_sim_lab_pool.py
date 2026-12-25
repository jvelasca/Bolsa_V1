"""Sim Walk Mode B — pool multi-candidato desde research_trials top-K.

Cierra el hallazgo de honestidad: el pack producto ya no debe emitir N=1
vía ``_lab_pool_from_executables`` como camino nominal. El score semanal
sigue siendo ``trial_score`` PIT (``score_sim_lab_candidates_on_pit_bars``);
este módulo solo construye el **pool de membresía** (≠ CPCV/OOS).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from bolsa_application.dia_d_sim_lab_reselect import SimLabCandidate
from bolsa_application.dia_d_sim_signal_provider import FrozenExecutableBinding
from bolsa_application.strategy_executable_definition import build_executable_definition

__all__ = [
    "DEFAULT_LAB_POOL_TOP_K",
    "HARD_MAX_LAB_POOL_TOP_K",
    "LAB_POOL_SOURCE_CLIENT",
    "LAB_POOL_SOURCE_EXECUTABLES_FALLBACK",
    "LAB_POOL_SOURCE_RESEARCH_TRIALS",
    "LAB_POOL_SOURCE_STUDY_FUNNEL",
    "ListTrialsForSymbol",
    "SimLabPoolBuildResult",
    "TrialLike",
    "build_sim_lab_pool_from_research_trials",
    "clamp_lab_pool_top_k",
    "lab_candidates_to_payload",
    "max_lab_pool_cardinality_per_symbol",
    "parse_lab_candidates_payload",
    "trial_to_sim_lab_candidate",
]

DEFAULT_LAB_POOL_TOP_K = 5
HARD_MAX_LAB_POOL_TOP_K = 10

LAB_POOL_SOURCE_RESEARCH_TRIALS = "research_trials_top_k"
LAB_POOL_SOURCE_CLIENT = "client_lab_candidates"
LAB_POOL_SOURCE_EXECUTABLES_FALLBACK = "executables_fallback"
LAB_POOL_SOURCE_STUDY_FUNNEL = "study_funnel_pit"


class TrialLike(Protocol):
    """Vista mínima de un research trial (dominio o stub de test)."""

    id: str
    instrument_id: str
    params: Mapping[str, Any] | dict[str, Any]

    @property
    def preset_key(self) -> str | None: ...

    @property
    def strategy_name(self) -> str | None: ...

    @property
    def strategy_definition_id(self) -> str | None: ...

    @property
    def is_score(self) -> float | None: ...

    @property
    def fail_code(self) -> str | None: ...


ListTrialsForSymbol = Callable[..., Sequence[Any]]
"""``(instrument_id, *, date_to, limit, sort=\"is_score\") -> Sequence[trial-like]``.

Callers must list with ``sort=\"is_score\"`` (SQL rank). In-memory
``_rank_trials_for_pool`` remains a safety net for stubs. Injected by the
worker (port); application layer does not import SQLAlchemy.
"""


@dataclass(frozen=True, slots=True)
class SimLabPoolBuildResult:
    candidates: tuple[SimLabCandidate, ...]
    source: str
    top_k: int
    skipped: int
    max_per_symbol: int


def clamp_lab_pool_top_k(raw: Any, *, default: int = DEFAULT_LAB_POOL_TOP_K) -> int:
    """Entero 1..HARD_MAX; fail-closed a ``default`` si no parsea."""
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = int(default)
    if value < 1:
        return 1
    if value > HARD_MAX_LAB_POOL_TOP_K:
        return HARD_MAX_LAB_POOL_TOP_K
    return value


def max_lab_pool_cardinality_per_symbol(
    candidates: Sequence[SimLabCandidate],
) -> int:
    """Máximo de candidatos por símbolo (honestidad / hash)."""
    counts: dict[str, int] = {}
    for cand in candidates:
        sym = str(cand.symbol or "").strip().upper()
        if not sym:
            continue
        counts[sym] = counts.get(sym, 0) + 1
    return max(counts.values()) if counts else 0


def trial_to_sim_lab_candidate(
    trial: Any,
    *,
    symbol: str | None = None,
) -> SimLabCandidate | None:
    """Convierte un trial a ``SimLabCandidate``; ``None`` si no es ejecutable."""
    fail = getattr(trial, "fail_code", None)
    if fail is not None and str(fail).strip():
        return None

    sym = str(
        symbol
        or getattr(trial, "instrument_id", None)
        or ""
    ).strip().upper()
    if not sym:
        return None

    params_raw = getattr(trial, "params", None)
    if not isinstance(params_raw, Mapping) or not params_raw:
        return None
    params = dict(params_raw)

    nested_def = params.get("definition")
    family = (
        getattr(trial, "preset_key", None)
        or getattr(trial, "strategy_name", None)
        or params.get("presetKey")
        or params.get("strategyFamily")
        or params.get("family")
    )
    grid = {k: v for k, v in params.items() if k != "definition"}
    executable = build_executable_definition(
        str(family) if family is not None else None,
        grid if grid else None,
    )
    if executable is None and isinstance(nested_def, Mapping) and nested_def:
        executable = dict(nested_def)
    if executable is None:
        return None

    trial_id = str(getattr(trial, "id", "") or "").strip()
    def_id = (
        str(getattr(trial, "strategy_definition_id", None) or "").strip()
        or trial_id
        or None
    )
    preset = str(getattr(trial, "preset_key", None) or "").strip() or None
    if not preset:
        preset = str(executable.get("presetKey") or "").strip() or None

    exe_out = dict(executable)
    if def_id and not str(exe_out.get("id") or "").strip():
        exe_out["id"] = def_id
    if preset and not str(exe_out.get("presetKey") or "").strip():
        exe_out["presetKey"] = preset

    binding = FrozenExecutableBinding(
        executable=exe_out,
        strategy_definition_id=def_id,
        strategy_preset_key=preset,
    )
    # Membership only; weekly PIT rescore fills ``score``.
    return SimLabCandidate(symbol=sym, binding=binding, score=None)


def build_sim_lab_pool_from_research_trials(
    universe: Sequence[str],
    *,
    list_trials_for_symbol: ListTrialsForSymbol,
    date_to: str,
    top_k: int = DEFAULT_LAB_POOL_TOP_K,
) -> SimLabPoolBuildResult:
    """Top-K trials convertibles por símbolo as-of ``date_to`` (fail-closed skips)."""
    capped = clamp_lab_pool_top_k(top_k)
    as_of = str(date_to or "").strip()[:10]
    # Fetch buffer so failed conversions still leave room for top-K.
    fetch_limit = min(HARD_MAX_LAB_POOL_TOP_K * 3, max(capped * 3, capped))
    pool: list[SimLabCandidate] = []
    skipped = 0

    for raw_sym in universe:
        sym = str(raw_sym or "").strip().upper()
        if not sym:
            continue
        trials = list(
            list_trials_for_symbol(
                sym,
                date_to=as_of,
                limit=fetch_limit,
                sort="is_score",
            )
            or ()
        )
        ranked = _rank_trials_for_pool(trials)
        taken = 0
        for trial in ranked:
            if taken >= capped:
                break
            cand = trial_to_sim_lab_candidate(trial, symbol=sym)
            if cand is None:
                skipped += 1
                continue
            pool.append(cand)
            taken += 1

    candidates = tuple(pool)
    return SimLabPoolBuildResult(
        candidates=candidates,
        source=LAB_POOL_SOURCE_RESEARCH_TRIALS,
        top_k=capped,
        skipped=skipped,
        max_per_symbol=max_lab_pool_cardinality_per_symbol(candidates),
    )


def parse_lab_candidates_payload(
    raw: Any,
    *,
    universe: Sequence[str] | None = None,
) -> tuple[SimLabCandidate, ...]:
    """Parsea ``labCandidates`` del cliente/pack; fail-closed ante filas inválidas."""
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return ()
    universe_set = {
        str(s).strip().upper() for s in (universe or ()) if str(s).strip()
    }
    out: list[SimLabCandidate] = []
    per_symbol: dict[str, int] = {}
    for row in raw:
        if not isinstance(row, Mapping):
            continue
        sym = str(row.get("symbol") or "").strip().upper()
        if not sym:
            continue
        if universe_set and sym not in universe_set:
            continue
        if per_symbol.get(sym, 0) >= HARD_MAX_LAB_POOL_TOP_K:
            continue
        executable_raw = row.get("executable") or row.get("definition")
        if not isinstance(executable_raw, Mapping) or not executable_raw:
            continue
        executable = dict(executable_raw)
        def_id = (
            str(
                row.get("strategyDefinitionId")
                or row.get("strategy_definition_id")
                or executable.get("id")
                or ""
            ).strip()
            or None
        )
        version = row.get("strategyVersion")
        if version is None:
            version = row.get("strategy_version")
        preset = (
            str(
                row.get("strategyPresetKey")
                or row.get("strategy_preset_key")
                or executable.get("presetKey")
                or ""
            ).strip()
            or None
        )
        edge_raw = row.get("edge")
        try:
            edge = float(edge_raw) if edge_raw is not None else 0.5
        except (TypeError, ValueError):
            edge = 0.5
        score = _optional_float(row.get("score"))
        min_close = _optional_float(
            row.get("minClose") if "minClose" in row else row.get("min_close")
        )
        if def_id and not str(executable.get("id") or "").strip():
            executable["id"] = def_id
        binding = FrozenExecutableBinding(
            executable=executable,
            strategy_definition_id=def_id,
            strategy_version=(
                str(version).strip() if version is not None and str(version).strip() else None
            ),
            strategy_preset_key=preset,
            edge=edge,
        )
        out.append(
            SimLabCandidate(
                symbol=sym,
                binding=binding,
                score=score,
                min_close=min_close,
            )
        )
        per_symbol[sym] = per_symbol.get(sym, 0) + 1
    return tuple(out)


def lab_candidates_to_payload(
    candidates: Sequence[SimLabCandidate],
) -> list[dict[str, Any]]:
    """Serializa candidatos para el pack hermético del worker."""
    rows: list[dict[str, Any]] = []
    for cand in candidates:
        binding = cand.binding
        row: dict[str, Any] = {
            "symbol": str(cand.symbol or "").strip().upper(),
            "executable": dict(binding.executable),
            "edge": float(binding.edge),
        }
        if binding.strategy_definition_id:
            row["strategyDefinitionId"] = binding.strategy_definition_id
        if binding.strategy_version:
            row["strategyVersion"] = binding.strategy_version
        if binding.strategy_preset_key:
            row["strategyPresetKey"] = binding.strategy_preset_key
        if cand.score is not None:
            row["score"] = float(cand.score)
        if cand.min_close is not None:
            row["minClose"] = float(cand.min_close)
        rows.append(row)
    return rows


def _optional_float(raw: Any) -> float | None:
    if raw is None:
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return value


def _rank_trials_for_pool(trials: Sequence[Any]) -> list[Any]:
    """Ordena por ``is_score`` desc (ledger membership); empate por id asc."""

    def _key(trial: Any) -> tuple[float, str]:
        score = getattr(trial, "is_score", None)
        try:
            score_f = float(score) if score is not None else float("-inf")
        except (TypeError, ValueError):
            score_f = float("-inf")
        if score_f != score_f:
            score_f = float("-inf")
        tid = str(getattr(trial, "id", "") or "")
        return (-score_f, tid)

    return sorted(list(trials), key=_key)

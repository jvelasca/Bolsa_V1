"""Sim Walk S5.1 — reselección LAB point-in-time (hook semanal Mode B).

Sustituye el schedule stub como camino nominal: en frontera de semana ISO se
elige 1 binding por símbolo a partir de candidatos y barras ``<= D``.
Cero writes PG; el «adopt» es ``provider.rebind`` in-memory.

Fail-closed: sin barras PIT / sin elegibles → no rebind (sí avanza la week key).

``SimLabCandidate.score`` es la calidad de selección (ranking). El ``edge`` del
binding **no** rankea. Esto ≠ CPCV/LAB completo de producción.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from bolsa_application.closed_bars import clamp_bars_as_of
from bolsa_application.dia_d_sim_signal_provider import (
    FrozenExecutableBinding,
    RebindingExecutableSimSignalProvider,
    iso_week_key,
)

__all__ = [
    "RESELECTOR_ID_SCORE_ON_PIT",
    "SimLabCandidate",
    "SimLabReselector",
    "ScoreOnPitBarsReselector",
    "apply_weekly_lab_rebind",
    "lab_candidates_digest",
]

RESELECTOR_ID_SCORE_ON_PIT = "score-on-pit-bars-v2"


@dataclass(frozen=True, slots=True)
class SimLabCandidate:
    """Candidato LAB para un símbolo (binding + ranking PIT por ``score``).

    ``score`` = calidad de selección (obligatorio para elegibilidad). El
    ``binding.edge`` no rankea y no es fallback. ≠ CPCV prod completo.
    """

    symbol: str
    binding: FrozenExecutableBinding
    #: Ranking explícito LAB; sin ``score`` → no elegible (fail-closed).
    score: float | None = None
    #: Elegible solo si el último close PIT es ``>= min_close`` (fail-closed).
    min_close: float | None = None

    def canonical(self) -> dict[str, Any]:
        """Identity for ``labCandidatesDigest``.

        Covers ``executableId``, ``strategyVersion``, and a stable
        ``paramsHash`` of behavioral executable fields (presetKey /
        indicatorSpecs / entries / exits) — not the full raw body.
        """
        sym = str(self.symbol or "").strip().upper()
        binding = self.binding
        payload: dict[str, Any] = {
            "symbol": sym,
            "executableId": str(binding.executable.get("id") or ""),
            "strategyDefinitionId": binding.strategy_definition_id,
            "strategyVersion": binding.strategy_version,
            "edge": float(binding.edge),
            "paramsHash": _executable_params_hash(binding.executable),
        }
        if self.score is not None:
            payload["score"] = float(self.score)
        if self.min_close is not None:
            payload["minClose"] = float(self.min_close)
        return payload


def _executable_params_hash(executable: Mapping[str, Any] | None) -> str:
    """SHA-256 of stable behavioral subset of an executable definition."""
    raw = executable if isinstance(executable, Mapping) else {}
    subset = {
        "presetKey": raw.get("presetKey") or raw.get("preset_key"),
        "indicatorSpecs": raw.get("indicatorSpecs") or raw.get("indicator_specs"),
        "entries": raw.get("entries"),
        "exits": raw.get("exits"),
    }
    encoded = json.dumps(subset, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class SimLabReselector(Protocol):
    """Selecciona bindings vigentes con datos ``<= D``."""

    @property
    def reselector_id(self) -> str: ...

    def reselect(
        self,
        *,
        day: str,
        bars_by_symbol: Mapping[str, Sequence[Any]],
        universe: Sequence[str],
        candidates: Sequence[SimLabCandidate],
    ) -> Mapping[str, FrozenExecutableBinding]: ...


@dataclass(frozen=True, slots=True)
class ScoreOnPitBarsReselector:
    """Ranking PIT: ``min_close`` + ``score`` explícito (único criterio).

    Sin ``score`` → no elegible (fail-closed, igual que fallos de
    ``min_close``). El ``binding.edge`` **no** rankea. No ejecuta CPCV/LAB
    completo de producción (S5.1 acotado). Usa solo barras ya clampeadas por
    el llamante. Empate: ``strategy_definition_id`` asc.
    """

    @property
    def reselector_id(self) -> str:
        return RESELECTOR_ID_SCORE_ON_PIT

    def reselect(
        self,
        *,
        day: str,
        bars_by_symbol: Mapping[str, Sequence[Any]],
        universe: Sequence[str],
        candidates: Sequence[SimLabCandidate],
    ) -> Mapping[str, FrozenExecutableBinding]:
        del day  # barras ya son ``<= D``
        by_symbol: dict[str, list[SimLabCandidate]] = {}
        for cand in candidates:
            sym = str(cand.symbol or "").strip().upper()
            if not sym:
                continue
            by_symbol.setdefault(sym, []).append(cand)

        selected: dict[str, FrozenExecutableBinding] = {}
        for raw_sym in universe:
            sym = str(raw_sym or "").strip().upper()
            if not sym:
                continue
            pool = by_symbol.get(sym) or []
            if not pool:
                continue
            bars = list(
                bars_by_symbol.get(sym)
                or bars_by_symbol.get(str(raw_sym).strip())
                or ()
            )
            last_close = _last_close(bars)
            ranked: list[tuple[float, str, FrozenExecutableBinding]] = []
            for cand in pool:
                if cand.score is None:
                    continue
                if cand.min_close is not None:
                    if last_close is None or float(last_close) < float(cand.min_close):
                        continue
                score = float(cand.score)
                def_id = str(cand.binding.strategy_definition_id or "")
                ranked.append((score, def_id, cand.binding))
            if not ranked:
                continue
            ranked.sort(key=lambda row: (-row[0], row[1]))
            selected[sym] = ranked[0][2]
        return selected


def lab_candidates_digest(candidates: Sequence[SimLabCandidate]) -> str:
    """Digest estable del pool de candidatos (entra en ``input_hash`` Mode B)."""
    payload = [c.canonical() for c in candidates]
    payload.sort(key=lambda row: (str(row.get("symbol") or ""), str(row.get("strategyDefinitionId") or "")))
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def apply_weekly_lab_rebind(
    provider: RebindingExecutableSimSignalProvider,
    reselector: SimLabReselector,
    candidates: Sequence[SimLabCandidate],
    *,
    day: str,
    last_week_key: str | None,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    universe: Sequence[str],
) -> tuple[str | None, bool]:
    """Rebind LAB solo al cambiar de semana ISO; barras clampeadas ``<= D``.

    La week key **sí** avanza aunque no haya entrada elegible (frontera de semana;
    hallazgo 3 del veredicto S5.0). Returns ``(week_key, rebound)``.
    """
    week_key = iso_week_key(day)
    if last_week_key == week_key:
        return week_key, False

    day_key = str(day or "").strip()[:10]
    pit: dict[str, list[Any]] = {}
    for raw in universe:
        sym = str(raw or "").strip()
        if not sym:
            continue
        upper = sym.upper()
        raw_bars = bars_by_symbol.get(upper) or bars_by_symbol.get(sym) or ()
        pit[upper] = clamp_bars_as_of(raw_bars, day_key)

    selected = reselector.reselect(
        day=day_key,
        bars_by_symbol=pit,
        universe=tuple(str(s).strip().upper() for s in universe if str(s).strip()),
        candidates=candidates,
    )
    if not selected:
        return week_key, False
    provider.rebind(selected)
    return week_key, True


def _bar_close(bar: Any) -> float | None:
    raw = None
    if isinstance(bar, Mapping):
        raw = bar.get("close")
    else:
        raw = getattr(bar, "close", None)
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return value


def _last_close(bars: Sequence[Any]) -> float | None:
    for bar in reversed(list(bars)):
        close = _bar_close(bar)
        if close is not None:
            return float(close)
    return None

"""Simulador DÍA-D (Sim Walk) — contrato S0: reloj point-in-time e inputs.

S0 ancla el reloj ``as_of=D``, el hash de entradas y la etiqueta de honestidad.
El bucle diario (S1+), API y UI quedan fuera de este módulo en el tip actual.

Ver ADR-056. Distinto del walker observacional ADR-055 (``dia_d_walk``).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Literal

from bolsa_application.closed_bars import clamp_bars_as_of, resolve_as_of

__all__ = [
    "SCHEMA_VERSION",
    "DEFAULT_WINDOW_MONTHS",
    "DEFAULT_MAX_TRADING_DAYS",
    "DEFAULT_INITIAL_CAPITAL",
    "DEFAULT_SLIPPAGE_BPS",
    "SimMode",
    "HonestyLabel",
    "SimClock",
    "SimRunInputs",
    "SimRunArtifact",
    "honesty_label_for",
    "input_hash",
    "bars_as_of",
    "default_t0_t1",
    "empty_artifact",
]

SCHEMA_VERSION = "dia-d-sim-walk-v0"

DEFAULT_WINDOW_MONTHS = 12
DEFAULT_MAX_TRADING_DAYS = 260
DEFAULT_INITIAL_CAPITAL = 100_000.0
DEFAULT_SLIPPAGE_BPS = 5.0

SimMode = Literal["A", "B"]
HonestyLabel = Literal["hindsight", "walk-forward"]


def honesty_label_for(mode: SimMode) -> HonestyLabel:
    """Modo A = hindsight; Modo B = walk-forward."""
    return "walk-forward" if mode == "B" else "hindsight"


@dataclass(frozen=True, slots=True)
class SimClock:
    """Reloj de simulación: decisión en cierre de ``D``; datos ``<= D``."""

    as_of: str  # YYYY-MM-DD

    @classmethod
    def from_day(cls, day: str | date | datetime) -> SimClock:
        return cls(as_of=resolve_as_of(day))

    def allows(self, bar_day: str) -> bool:
        day = str(bar_day or "").strip()[:10]
        return bool(day) and bool(self.as_of) and day <= self.as_of


@dataclass(frozen=True, slots=True)
class SimRunInputs:
    """Entradas canónicas de un run (S0). Sin I/O."""

    policy: Mapping[str, Any]
    mode: SimMode
    t0: str
    t1: str
    universe: tuple[str, ...]
    initial_capital: float = DEFAULT_INITIAL_CAPITAL
    slippage_bps: float = DEFAULT_SLIPPAGE_BPS
    seed: int = 0
    code_version: str = SCHEMA_VERSION
    max_trading_days: int = DEFAULT_MAX_TRADING_DAYS

    def honesty_label(self) -> HonestyLabel:
        return honesty_label_for(self.mode)


@dataclass(frozen=True, slots=True)
class SimRunArtifact:
    """Esquema parcial del artefacto de run (curva vacía hasta S1)."""

    schema_version: str
    inputs: SimRunInputs
    input_hash: str
    honesty_label: HonestyLabel
    daily_curve: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)
    notes: tuple[str, ...] = (
        "S0 contrato: sin bucle diario; daily_curve vacío hasta S1.",
        "DINERO VIRTUAL · workers AUTO OFF · no escribe política activa.",
    )


def bars_as_of(bars: Sequence[Any] | None, as_of: str | date | datetime | SimClock) -> list[Any]:
    """Barras con día ``<= as_of`` (misma guardia que producción: ``clamp_bars_as_of``)."""
    limit = as_of.as_of if isinstance(as_of, SimClock) else as_of
    return clamp_bars_as_of(bars, limit)


def _canonical_policy(policy: Mapping[str, Any]) -> dict[str, Any]:
    """Ordena claves de primer nivel para hash estable."""
    return {str(k): policy[k] for k in sorted(policy.keys(), key=str)}


def input_hash(inputs: SimRunInputs) -> str:
    """Hash estable de entradas (mismas entradas ⇒ mismo digest)."""
    payload = {
        "schema": SCHEMA_VERSION,
        "code_version": inputs.code_version,
        "mode": inputs.mode,
        "honesty": honesty_label_for(inputs.mode),
        "t0": inputs.t0,
        "t1": inputs.t1,
        "universe": list(inputs.universe),
        "initial_capital": float(inputs.initial_capital),
        "slippage_bps": float(inputs.slippage_bps),
        "seed": int(inputs.seed),
        "max_trading_days": int(inputs.max_trading_days),
        "policy": _canonical_policy(dict(inputs.policy)),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def default_t0_t1(*, as_of: date | None = None, months: int = DEFAULT_WINDOW_MONTHS) -> tuple[str, str]:
    """Ventana por defecto: ``months`` atrás hasta ``as_of`` (o hoy UTC date)."""
    end = as_of or date.today()
    # Aproximación calendario: 30 días × months (tope de negocio en max_trading_days).
    start = end - timedelta(days=30 * max(1, int(months)))
    return start.isoformat(), end.isoformat()


def empty_artifact(inputs: SimRunInputs) -> SimRunArtifact:
    """Artefacto S0: inputs + hash + etiqueta; curva diaria vacía."""
    digest = input_hash(inputs)
    return SimRunArtifact(
        schema_version=SCHEMA_VERSION,
        inputs=inputs,
        input_hash=digest,
        honesty_label=inputs.honesty_label(),
    )

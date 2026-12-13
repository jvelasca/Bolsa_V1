"""Casos de uso — runs async del Sim Walk (ADR-056 S3).

Encola / consulta / cancela. La ejecución vive en el worker; este módulo también
expone ``execute_sim_walk_pack`` (pack hermético → artefacto) para tests y worker.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Protocol

from bolsa_application.dia_d_sim_signal_provider import (
    FrozenExecutableBinding,
    FrozenExecutableSimSignalProvider,
)
from bolsa_application.dia_d_sim_walk import (
    SCHEMA_VERSION,
    make_sim_run_inputs,
    run_mode_a,
)
from bolsa_domain.entities.dia_d_sim_run import (
    SIM_RUN_STATUS_QUEUED,
    SIM_RUN_STATUS_RUNNING,
    DiaDSimRun,
)

__all__ = [
    "CancelDiaDSimRun",
    "DiaDSimRunRepository",
    "EnqueueDiaDSimRun",
    "EnqueueSimRunOutcome",
    "GetDiaDSimRun",
    "ListDiaDSimRuns",
    "artifact_to_result_dict",
    "execute_sim_walk_pack",
    "normalize_sim_run_payload",
]


@dataclass(frozen=True, slots=True)
class EnqueueSimRunOutcome:
    run: DiaDSimRun
    created: bool


class DiaDSimRunRepository(Protocol):
    async def get(self, run_id: str) -> DiaDSimRun | None: ...

    async def find_active(self, *, account_id: str) -> DiaDSimRun | None: ...

    async def enqueue_with_outcome(
        self, *, account_id: str, payload: dict[str, Any]
    ) -> EnqueueSimRunOutcome: ...

    async def list_for_account(
        self, *, account_id: str, limit: int = 20
    ) -> list[DiaDSimRun]: ...

    async def request_cancel(self, run_id: str) -> DiaDSimRun | None: ...


def normalize_sim_run_payload(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    """Valida/normaliza el payload de create. Fail-closed ante ventana inválida."""
    data = dict(raw or {})
    mode = str(data.get("mode") or "A").strip().upper() or "A"
    if mode != "A":
        raise ValueError("solo mode=A está soportado en S3 (Modo B = S5)")
    t0 = str(data.get("t0") or data.get("T0") or "").strip()[:10]
    t1 = str(data.get("t1") or data.get("T1") or "").strip()[:10]
    if not t0 or not t1:
        raise ValueError("t0 y t1 son obligatorios (YYYY-MM-DD)")
    try:
        d0 = date.fromisoformat(t0)
        d1 = date.fromisoformat(t1)
    except ValueError as exc:
        raise ValueError("t0/t1 inválidos (YYYY-MM-DD)") from exc
    if d1 < d0:
        raise ValueError("t1 debe ser >= t0")

    universe_raw = data.get("universe") or data.get("watch") or ()
    if isinstance(universe_raw, str):
        universe = [s.strip().upper() for s in universe_raw.split(",") if s.strip()]
    else:
        universe = [str(s).strip().upper() for s in universe_raw if str(s).strip()]
    if not universe:
        raise ValueError("universe obligatorio (al menos un símbolo)")

    policy = data.get("policy")
    saved_id = str(data.get("savedPolicyId") or data.get("saved_policy_id") or "").strip()
    if not isinstance(policy, Mapping) and not saved_id:
        raise ValueError("policy o savedPolicyId obligatorio")

    raw_capital = data.get("initialCapital")
    if raw_capital is None:
        raw_capital = data.get("initial_capital", 100_000.0)
    raw_slippage = data.get("slippageBps")
    if raw_slippage is None:
        raw_slippage = data.get("slippage_bps", 5.0)
    raw_max_days = data.get("maxTradingDays")
    if raw_max_days is None:
        raw_max_days = data.get("max_trading_days", 260)
    out: dict[str, Any] = {
        "mode": "A",
        "t0": t0,
        "t1": t1,
        "universe": universe,
        "initialCapital": float(raw_capital),
        "slippageBps": float(raw_slippage),
        "seed": int(data.get("seed") or 0),
        "maxTradingDays": int(raw_max_days),
        "computeContrast": bool(
            data.get("computeContrast") or data.get("compute_contrast") or False
        ),
        "preset": str(data.get("preset") or "sma_crossover").strip() or "sma_crossover",
    }
    if saved_id:
        out["savedPolicyId"] = saved_id
    if isinstance(policy, Mapping):
        out["policy"] = dict(policy)
    executables = data.get("executables") or data.get("executablesBySymbol")
    if isinstance(executables, Mapping) and executables:
        out["executables"] = dict(executables)
    bars = data.get("barsBySymbol") or data.get("bars_by_symbol")
    if isinstance(bars, Mapping) and bars:
        out["barsBySymbol"] = dict(bars)
    sectors = data.get("sectors") or data.get("sectorBySymbol")
    if isinstance(sectors, Mapping) and sectors:
        out["sectors"] = {str(k): str(v) for k, v in sectors.items() if v}
    fills = data.get("fills") or data.get("realFills")
    if isinstance(fills, Sequence) and not isinstance(fills, (str, bytes)):
        out["fills"] = [dict(row) for row in fills if isinstance(row, Mapping)]
    return out


def artifact_to_result_dict(artifact: Any) -> dict[str, Any]:
    """Serializa ``SimRunArtifact`` para ``result`` JSONB."""
    inputs = artifact.inputs
    return {
        "schemaVersion": artifact.schema_version,
        "honestyLabel": artifact.honesty_label,
        "inputHash": artifact.input_hash,
        "truncated": artifact.truncated,
        "aborted": bool(getattr(artifact, "aborted", False)),
        "requestedTradingDays": artifact.requested_trading_days,
        "usedTradingDays": artifact.used_trading_days,
        "portfolioFeedback": artifact.portfolio_feedback,
        "signalEvalStats": (
            dict(artifact.signal_eval_stats)
            if getattr(artifact, "signal_eval_stats", None)
            else None
        ),
        "inputs": {
            "mode": inputs.mode,
            "t0": inputs.t0,
            "t1": inputs.t1,
            "universe": list(inputs.universe),
            "initialCapital": inputs.initial_capital,
            "slippageBps": inputs.slippage_bps,
            "seed": inputs.seed,
            "codeVersion": inputs.code_version,
            "maxTradingDays": inputs.max_trading_days,
            "policy": dict(inputs.policy),
        },
        "dailyCurve": [dict(row) for row in artifact.daily_curve],
        "metrics": dict(artifact.metrics) if artifact.metrics else None,
        "contrast": (
            [dict(row) for row in artifact.contrast] if artifact.contrast else None
        ),
        "decisionContrast": (
            dict(artifact.decision_contrast) if artifact.decision_contrast else None
        ),
        "notes": list(artifact.notes),
    }


def _bindings_from_executables(
    executables: Mapping[str, Any],
) -> dict[str, FrozenExecutableBinding]:
    out: dict[str, FrozenExecutableBinding] = {}
    for symbol, raw in executables.items():
        if not isinstance(raw, Mapping):
            continue
        out[str(symbol).strip().upper()] = FrozenExecutableBinding(
            executable=dict(raw),
            strategy_definition_id=str(raw.get("id") or "").strip() or None,
            strategy_version=(
                str(raw.get("version") or "").strip() if raw.get("version") is not None else None
            ),
            strategy_preset_key=str(
                raw.get("presetKey") or raw.get("preset_key") or ""
            ).strip()
            or None,
        )
    return out


def execute_sim_walk_pack(
    pack: Mapping[str, Any],
    *,
    account_id: str = "sim-walk",
    should_abort: Callable[[], bool] | None = None,
    on_day_progress: Callable[[Mapping[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Ejecuta Modo A desde un pack hermético (policy + barras + executables)."""
    payload = normalize_sim_run_payload(pack)
    policy = payload.get("policy")
    if not isinstance(policy, Mapping):
        raise ValueError("policy requerida para execute_sim_walk_pack")
    bars_raw = payload.get("barsBySymbol") or {}
    if not isinstance(bars_raw, Mapping) or not bars_raw:
        raise ValueError("barsBySymbol requerido en el pack de ejecución")
    bars_by_symbol: dict[str, list[Any]] = {
        str(sym): list(rows) for sym, rows in bars_raw.items()
    }
    executables = payload.get("executables")
    if not isinstance(executables, Mapping) or not executables:
        from bolsa_analytics.signals.preset_catalog import (  # noqa: PLC0415
            strategy_definition_from_preset,
        )

        key = str(payload.get("preset") or "sma_crossover")
        executables = {
            symbol: strategy_definition_from_preset(key, [symbol])
            for symbol in payload["universe"]
        }
    provider = FrozenExecutableSimSignalProvider(
        bindings=_bindings_from_executables(executables)
    )
    inputs = make_sim_run_inputs(
        policy=dict(policy),
        mode="A",
        t0=payload["t0"],
        t1=payload["t1"],
        universe=tuple(payload["universe"]),
        initial_capital=float(payload["initialCapital"]),
        slippage_bps=float(payload["slippageBps"]),
        seed=int(payload["seed"]),
        max_trading_days=int(payload["maxTradingDays"]),
        code_version=SCHEMA_VERSION,
    )
    sectors_raw = payload.get("sectors")
    sector_by_symbol: dict[str, str] | None = None
    if isinstance(sectors_raw, Mapping) and sectors_raw:
        sector_by_symbol = {str(k): str(v) for k, v in sectors_raw.items() if v}
    fills = payload.get("fills") if isinstance(payload.get("fills"), list) else None
    artifact = run_mode_a(
        inputs,
        bars_by_symbol=bars_by_symbol,
        signal_provider=provider,
        account_id=account_id,
        real_fills=fills,
        compute_contrast=bool(payload.get("computeContrast")),
        sector_by_symbol=sector_by_symbol,
        should_abort=should_abort,
        on_day_progress=on_day_progress,
    )
    return artifact_to_result_dict(artifact)


class EnqueueDiaDSimRun:
    def __init__(self, repo: DiaDSimRunRepository) -> None:
        self._runs = repo

    async def execute_with_outcome(
        self, *, account_id: str, payload: Mapping[str, Any] | None
    ) -> EnqueueSimRunOutcome:
        if not account_id:
            raise ValueError("account_id requerido")
        normalized = normalize_sim_run_payload(payload)
        return await self._runs.enqueue_with_outcome(
            account_id=account_id, payload=normalized
        )


class GetDiaDSimRun:
    def __init__(self, repo: DiaDSimRunRepository) -> None:
        self._runs = repo

    async def execute(self, run_id: str, *, account_id: str | None) -> DiaDSimRun | None:
        if not account_id:
            return None
        run = await self._runs.get(run_id)
        if run is None:
            return None
        if run.account_id != account_id:
            return None
        return run


class ListDiaDSimRuns:
    def __init__(self, repo: DiaDSimRunRepository) -> None:
        self._runs = repo

    async def execute(self, *, account_id: str, limit: int = 20) -> list[DiaDSimRun]:
        if not account_id:
            return []
        return await self._runs.list_for_account(account_id=account_id, limit=limit)


class CancelDiaDSimRun:
    def __init__(self, repo: DiaDSimRunRepository) -> None:
        self._runs = repo

    async def execute(self, run_id: str, *, account_id: str) -> DiaDSimRun | None:
        if not account_id:
            return None
        run = await self._runs.get(run_id)
        if run is None or run.account_id != account_id:
            return None
        if run.status not in (SIM_RUN_STATUS_QUEUED, SIM_RUN_STATUS_RUNNING):
            return run
        return await self._runs.request_cancel(run_id)


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()

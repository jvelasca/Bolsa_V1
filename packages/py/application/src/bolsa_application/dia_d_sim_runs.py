"""Casos de uso — runs async del Sim Walk (ADR-056 S3).

Encola / consulta / cancela. La ejecución vive en el worker; este módulo también
expone ``execute_sim_walk_pack`` (pack hermético → artefacto) para tests y worker.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from typing import Any, Literal, Protocol

from bolsa_application.dia_d_sim_lab_pool import (
    DEFAULT_LAB_POOL_TOP_K,
    HARD_MAX_LAB_POOL_TOP_K,
    LAB_POOL_SOURCE_CLIENT,
    LAB_POOL_SOURCE_EXECUTABLES_FALLBACK,
    LAB_POOL_SOURCE_RESEARCH_TRIALS,
    LAB_POOL_SOURCE_STUDY_FUNNEL,
    clamp_lab_pool_top_k,
    max_lab_pool_cardinality_per_symbol,
    parse_lab_candidates_payload,
)
from bolsa_application.dia_d_sim_lab_reselect import SimLabCandidate
from bolsa_application.dia_d_sim_signal_provider import (
    FrozenExecutableBinding,
    FrozenExecutableSimSignalProvider,
    RebindingExecutableSimSignalProvider,
)
from bolsa_application.dia_d_sim_walk import (
    SCHEMA_VERSION,
    make_sim_run_inputs,
    run_mode_a,
    run_mode_b,
)
from bolsa_domain.entities.dia_d_sim_run import (
    SIM_RUN_STATUS_QUEUED,
    SIM_RUN_STATUS_RUNNING,
    DiaDSimRun,
)

__all__ = [
    "BARS_SOURCE_CLIENT",
    "BARS_SOURCE_POSTGRES",
    "BindingContextIncompleteError",
    "LIQUIDITY_ADV_WINDOW_SESSIONS",
    "LIQUIDITY_BASIS_OHLCV_ADV",
    "MAX_BARS_PER_SYMBOL",
    "MAX_CLIENT_PACK_BYTES",
    "MAX_DIA_D_SIM_TRADING_DAYS",
    "MAX_SERVER_BARS_PER_SYMBOL",
    "MAX_UNIVERSE_SYMBOLS",
    "MIN_LIQUIDITY_ADV_SESSIONS",
    "CancelDiaDSimRun",
    "DiaDSimRunRepository",
    "EnqueueDiaDSimRun",
    "EnqueueSimRunOutcome",
    "GetDiaDSimRun",
    "ListDiaDSimRuns",
    "VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS",
    "artifact_to_result_dict",
    "compute_ohlcv_liquidity_context",
    "derive_value_verdict",
    "execute_sim_walk_pack",
    "normalize_currency_code",
    "normalize_sim_run_payload",
    "normalize_value_symbol",
    "policy_knobs_from_active",
    "resolve_mode_b_lab_pool",
    "sanitize_policy_knobs",
    "strategy_identity_from_binding",
    "strategy_identity_from_executable",
    "strategy_identity_gaps",
]

# Umbrales del veredicto por valor (alineados con value-dia-d-feedback-model.ts).
VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS = 2

_POLICY_META_KEYS = (
    "accountId",
    "isDefault",
    "version",
    "armedAt",
    "updatedAt",
    "actor",
)

# Whitelist de knobs aceptados del cliente (misma familia que PortfolioAutoPolicy.to_dict).
_POLICY_KNOB_KEYS = frozenset(
    {
        "enabled",
        "maxRiskPerTradePct",
        "maxPositionPct",
        "riskBudgetPct",
        "buyNotionalMin",
        "buyNotionalMax",
        "sellNotionalMin",
        "portfolioGrossMax",
        "cashReserveMin",
        "buyNotionalDayMax",
        "buyNotionalWeekMax",
        "maxOpenPositions",
        "targetPositions",
        "maxSectorExposurePct",
        "maxSingleNamePct",
        "maxCorrelationClusterExposurePct",
        "minNamesTarget",
        "autoAdoptTopRank",
        "autoRotateOnDegrade",
        "requireLabValidated",
        "feedbackMode",
    }
)


def sanitize_policy_knobs(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    """Conserva solo knobs conocidos; elimina meta y claves desconocidas (fail-closed)."""
    if not isinstance(raw, Mapping):
        return {}
    out: dict[str, Any] = {}
    for key, value in raw.items():
        name = str(key)
        if name in _POLICY_META_KEYS:
            continue
        if name not in _POLICY_KNOB_KEYS:
            continue
        out[name] = value
    return out


def policy_knobs_from_active(active: Any) -> dict[str, Any]:
    """Copia knobs de la política activa sin metadatos de cuenta/versión/auditoría.

    Usado en el POST (congelar al encolar) y como fallback del worker.
    """
    if hasattr(active, "to_dict") and callable(active.to_dict):
        payload = dict(active.to_dict())
    elif isinstance(active, Mapping):
        payload = dict(active)
    else:
        payload = dict(active or {})
    return sanitize_policy_knobs(payload)

BARS_SOURCE_CLIENT = "client_supplied"
BARS_SOURCE_POSTGRES = "postgres:ohlcv_bars"
MAX_UNIVERSE_SYMBOLS = 64
MAX_BARS_PER_SYMBOL = 800
# Tope defensivo de lectura servidor/BD (payload interno trusted_pg): ~24 años de
# sesiones diarias. El tope de 800 se mantiene para packs enviados por cliente.
MAX_SERVER_BARS_PER_SYMBOL = 6000
# Tope de seguridad de sesiones de una simulación DÍA-D (separa del default 260).
MAX_DIA_D_SIM_TRADING_DAYS = 5000
MAX_CLIENT_PACK_BYTES = 2_000_000
LIQUIDITY_ADV_WINDOW_SESSIONS = 20
MIN_LIQUIDITY_ADV_SESSIONS = 20
LIQUIDITY_BASIS_OHLCV_ADV = "ohlcv_adv20_close_times_volume"
_VALUE_SYMBOL_RE = re.compile(r"^[A-Z0-9._-]{1,32}$")


class BindingContextIncompleteError(ValueError):
    """Contexto PIT congelado ausente/incompleto para un binding del Sim Walk."""


def _finite_positive(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    return number


def normalize_currency_code(raw: Any) -> str | None:
    """Divisa ISO-4217 de 3 letras; ``None`` si falta o es inválida (fail-closed)."""
    code = str(raw or "").strip().upper()
    if len(code) != 3 or not code.isalpha():
        return None
    return code


def _bar_day(bar: Any) -> str:
    raw = bar.get("timestamp") if isinstance(bar, Mapping) else getattr(bar, "timestamp", None)
    return str(raw or "").strip()[:10]


def compute_ohlcv_liquidity_context(
    bars: Sequence[Any],
    *,
    as_of: str,
    currency: str | None = None,
    window: int = LIQUIDITY_ADV_WINDOW_SESSIONS,
    min_samples: int = MIN_LIQUIDITY_ADV_SESSIONS,
    calendar_manifest: Any | None = None,
) -> dict[str, Any] | None:
    """ADV notional PIT desde OHLCV: media de ``close * volume`` de sesiones ``<= as_of``.

    A-03/A-05: frontera unificada con ``validate_ohlcv_bars``. Las barras
    estrictamente posteriores al corte se excluyen antes de validar (no contaminan
    el ADV ni alteran el contexto; la auditoría completa las rechaza). Duplicados
    exactos o de sesión, corruptas o no finitas, e incoherencias OHLC de filas
    visibles se rechazan con motivo estable y el contexto devuelve ``None``
    (fail-closed); nunca se oculta un duplicado con "última gana". Sin al menos
    ``min_samples`` sesiones válidas (o con divisa inválida) también devuelve ``None``.
    """
    from bolsa_market.ohlcv_integrity import validate_ohlcv_bars  # noqa: PLC0415

    cut = str(as_of or "").strip()[:10]
    if not cut:
        return None
    try:
        cut_date = date.fromisoformat(cut)
    except ValueError:
        return None
    normalized_currency: str | None = None
    if currency is not None:
        normalized_currency = normalize_currency_code(currency)
        if normalized_currency is None:
            return None
    visible_bars: list[Any] = []
    for bar in bars:
        day_text = _bar_day(bar)
        try:
            day_value = date.fromisoformat(day_text)
        except ValueError:
            # Timestamp inválido/ausente: se deja al validador para fallo cerrado.
            visible_bars.append(bar)
            continue
        if day_value > cut_date:
            continue
        visible_bars.append(bar)
    report = validate_ohlcv_bars(
        visible_bars,
        instrument_id="liquidity",
        timeframe="1d",
        as_of=cut_date,
        calendar_manifest=calendar_manifest,
    )
    if not report.ok:
        return None
    by_day: dict[str, float] = {}
    for row in report.accepted_rows():
        by_day[row.session.isoformat()] = row.close * row.volume
    if len(by_day) < max(1, int(min_samples)):
        return None
    selected_days = sorted(by_day.keys())[-max(1, int(window)) :]
    if len(selected_days) < max(1, int(min_samples)):
        return None
    mean = sum(by_day[day] for day in selected_days) / float(len(selected_days))
    if not math.isfinite(mean) or mean <= 0:
        return None
    out: dict[str, Any] = {
        "liquidityNotional": mean,
        "liquidityAsOf": selected_days[-1],
        "liquidityBasis": LIQUIDITY_BASIS_OHLCV_ADV,
        "liquiditySessions": len(selected_days),
    }
    if normalized_currency is not None:
        out["liquidityCurrency"] = normalized_currency
    return out


def normalize_value_symbol(raw: Any) -> str:
    """Normaliza un símbolo de run por valor; vacío si no se declaró."""
    text = str(raw or "").strip().upper()
    if not text:
        return ""
    if not _VALUE_SYMBOL_RE.match(text):
        raise ValueError("valueSymbol inválido (1–32 de A-Z, 0-9, . _ -)")
    return text


def strategy_identity_from_executable(
    executable: Mapping[str, Any],
    symbol: str | None = None,
    *,
    strategy_definition_id: str | None = None,
    strategy_version: str | None = None,
    strategy_preset_key: str | None = None,
) -> dict[str, Any]:
    """Identidad declarada de un ejecutable resuelto (sin inventar huecos)."""
    raw = dict(executable or {})
    def_id = (
        str(strategy_definition_id or "").strip()
        or str(raw.get("id") or "").strip()
        or None
    )
    version_raw: Any = strategy_version
    if version_raw is None and raw.get("version") is not None:
        version_raw = raw.get("version")
    version = (
        str(version_raw).strip()
        if version_raw is not None and str(version_raw).strip()
        else None
    )
    preset = (
        str(strategy_preset_key or "").strip()
        or str(raw.get("presetKey") or raw.get("preset_key") or "").strip()
        or None
    )
    return {
        "symbol": symbol,
        "strategyDefinitionId": def_id,
        "strategyVersion": version,
        "presetKey": preset,
    }


def strategy_identity_from_binding(
    binding: FrozenExecutableBinding,
    symbol: str | None = None,
) -> dict[str, Any]:
    """Identidad de un ``FrozenExecutableBinding`` (binding > ejecutable)."""
    return strategy_identity_from_executable(
        binding.executable,
        symbol,
        strategy_definition_id=binding.strategy_definition_id,
        strategy_version=binding.strategy_version,
        strategy_preset_key=binding.strategy_preset_key,
    )


def strategy_identity_gaps(identity: Mapping[str, Any]) -> list[str]:
    """Huecos declarados de identidad (nunca rellenados por la UI)."""
    gaps: list[str] = []
    raw_candidates = identity.get("candidates")
    rows: list[Mapping[str, Any]] = []
    if isinstance(raw_candidates, Sequence) and not isinstance(
        raw_candidates, (str, bytes)
    ):
        rows = [row for row in raw_candidates if isinstance(row, Mapping)]
    if not rows and (
        identity.get("strategyDefinitionId")
        or identity.get("presetKey")
        or identity.get("strategyVersion")
    ):
        rows = [identity]
    if not rows:
        gaps.append("strategy_identity_not_declared")
        return gaps
    if any(not str(row.get("strategyVersion") or "").strip() for row in rows):
        gaps.append("strategy_version_not_declared")
    if any(not str(row.get("strategyDefinitionId") or "").strip() for row in rows):
        gaps.append("strategy_definition_id_not_declared")
    return gaps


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


def _reject_untrusted_bars_source(data: Mapping[str, Any]) -> None:
    """``barsSource`` lo fija el servidor; el cliente no puede declarar Postgres."""
    raw = str(data.get("barsSource") or "").strip()
    if raw and raw != BARS_SOURCE_CLIENT:
        raise ValueError("barsSource no es un campo aceptado del cliente")


def _reject_untrusted_lab_pool_source(data: Mapping[str, Any]) -> None:
    """``labPoolSource`` lo fija el servidor; el cliente no puede declarar research_trials."""
    raw = str(data.get("labPoolSource") or "").strip()
    if raw and raw != LAB_POOL_SOURCE_CLIENT:
        raise ValueError("labPoolSource no es un campo aceptado del cliente")


def normalize_sim_run_payload(
    raw: Mapping[str, Any] | None,
    *,
    execution_bars_source: str | None = None,
    execution_lab_pool_source: str | None = None,
) -> dict[str, Any]:
    """Valida/normaliza el payload de create. Fail-closed ante ventana inválida."""
    data = dict(raw or {})
    trusted_pg = execution_bars_source == BARS_SOURCE_POSTGRES
    trusted_lab = execution_lab_pool_source in {
        LAB_POOL_SOURCE_RESEARCH_TRIALS,
        LAB_POOL_SOURCE_STUDY_FUNNEL,
    }
    mode = str(data.get("mode") or "A").strip().upper() or "A"
    if mode not in ("A", "B"):
        raise ValueError("mode debe ser A (hindsight) o B (walk-forward)")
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

    value_symbol = normalize_value_symbol(
        data.get("valueSymbol") or data.get("value_symbol")
    )
    raw_value_instrument_id = data.get("valueInstrumentId")
    if raw_value_instrument_id is None:
        raw_value_instrument_id = data.get("value_instrument_id")
    value_instrument_id = ""
    if raw_value_instrument_id is not None:
        if not isinstance(raw_value_instrument_id, str):
            raise ValueError("valueInstrumentId debe ser texto")
        value_instrument_id = raw_value_instrument_id.strip()
        if len(value_instrument_id) > 128:
            raise ValueError("valueInstrumentId supera 128 caracteres")
        if value_instrument_id and not value_symbol:
            raise ValueError("valueInstrumentId requiere valueSymbol")
    raw_allow_sector_fallback = data.get("allowSectorAsOfFallback")
    if raw_allow_sector_fallback is None:
        raw_allow_sector_fallback = data.get("allow_sector_as_of_fallback", False)
    if not isinstance(raw_allow_sector_fallback, bool):
        raise ValueError("allowSectorAsOfFallback debe ser booleano")
    if value_symbol and not trusted_pg:
        if data.get("preset"):
            raise ValueError(
                "valueSymbol resuelve la estrategia en servidor: preset no admitido"
            )
        if any(
            data.get(key)
            for key in (
                "executables",
                "executablesBySymbol",
                "barsBySymbol",
                "bars_by_symbol",
                "labCandidates",
                "lab_candidates",
            )
        ):
            raise ValueError(
                "valueSymbol resuelve estrategia y barras en servidor: no admite "
                "executables, barsBySymbol ni labCandidates del cliente"
            )

    universe_raw = data.get("universe") or data.get("watch") or ()
    if isinstance(universe_raw, str):
        universe = [s.strip().upper() for s in universe_raw.split(",") if s.strip()]
    else:
        universe = [str(s).strip().upper() for s in universe_raw if str(s).strip()]
    if value_symbol:
        if universe and universe != [value_symbol]:
            raise ValueError(
                "universe debe ser exactamente [valueSymbol] en un run por valor"
            )
        universe = [value_symbol]
    if not universe:
        raise ValueError("universe obligatorio (al menos un símbolo)")
    if len(universe) > MAX_UNIVERSE_SYMBOLS:
        raise ValueError(
            f"universe supera el tope de {MAX_UNIVERSE_SYMBOLS} símbolos"
        )

    policy = data.get("policy")
    saved_id = str(data.get("savedPolicyId") or data.get("saved_policy_id") or "").strip()
    # Sin policy ni savedPolicyId: el worker resuelve la política activa de la cuenta.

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
        "mode": mode,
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
    if value_symbol:
        out["valueSymbol"] = value_symbol
        if value_instrument_id:
            out["valueInstrumentId"] = value_instrument_id
    if raw_allow_sector_fallback:
        out["allowSectorAsOfFallback"] = True
    if trusted_pg:
        strategy_identity = data.get("strategyIdentity")
        if isinstance(strategy_identity, Mapping):
            out["strategyIdentity"] = dict(strategy_identity)
        declared_gaps = data.get("declaredGaps")
        if isinstance(declared_gaps, Sequence) and not isinstance(
            declared_gaps, (str, bytes)
        ):
            out["declaredGaps"] = [
                str(gap).strip() for gap in declared_gaps if str(gap).strip()
            ]
    if saved_id:
        out["savedPolicyId"] = saved_id
    if isinstance(policy, Mapping):
        knobs = sanitize_policy_knobs(policy)
        if knobs:
            # Fail-closed: tipos/rangos vía policy_from_dict (cuenta placeholder).
            from bolsa_application.portfolio_auto_policy import (  # noqa: PLC0415
                policy_from_dict,
            )

            policy_from_dict("__sim_run_validate__", knobs)
        out["policy"] = knobs
    universe_set = {str(s).strip().upper() for s in universe}
    executables = data.get("executables") or data.get("executablesBySymbol")
    if isinstance(executables, Mapping) and executables:
        exec_map = {
            str(k).strip().upper(): v
            for k, v in executables.items()
            if str(k).strip()
        }
        if len(exec_map) > MAX_UNIVERSE_SYMBOLS:
            raise ValueError(
                f"executables supera el tope de {MAX_UNIVERSE_SYMBOLS} símbolos"
            )
        extra_exec = sorted(sym for sym in exec_map if sym not in universe_set)
        if extra_exec:
            raise ValueError(
                "executables contiene símbolos fuera de universe: "
                + ",".join(extra_exec[:8])
            )
        out["executables"] = exec_map
    bars = data.get("barsBySymbol") or data.get("bars_by_symbol")
    if isinstance(bars, Mapping) and bars:
        bars_map: dict[str, Any] = {
            str(k).strip().upper(): v for k, v in bars.items() if str(k).strip()
        }
        if len(bars_map) > MAX_UNIVERSE_SYMBOLS:
            raise ValueError(
                f"barsBySymbol supera el tope de {MAX_UNIVERSE_SYMBOLS} símbolos"
            )
        extra_bars = sorted(sym for sym in bars_map if sym not in universe_set)
        if extra_bars:
            raise ValueError(
                "barsBySymbol contiene símbolos fuera de universe: "
                + ",".join(extra_bars[:8])
            )
        if not trusted_pg:
            _reject_untrusted_bars_source(data)
        bar_limit = MAX_SERVER_BARS_PER_SYMBOL if trusted_pg else MAX_BARS_PER_SYMBOL
        for sym, rows in bars_map.items():
            if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
                raise ValueError(f"barsBySymbol[{sym}] debe ser una lista de barras")
            if len(rows) > bar_limit:
                raise ValueError(
                    f"barsBySymbol[{sym}] supera el tope de {bar_limit} barras"
                )
        out["barsBySymbol"] = bars_map
        if not trusted_pg:
            out["barsSource"] = BARS_SOURCE_CLIENT
    client_blob = {
        "barsBySymbol": out.get("barsBySymbol") or {},
        "executables": out.get("executables") or {},
    }
    if not trusted_pg and (client_blob["barsBySymbol"] or client_blob["executables"]):
        encoded = json.dumps(client_blob, separators=(",", ":"), default=str).encode(
            "utf-8"
        )
        if len(encoded) > MAX_CLIENT_PACK_BYTES:
            raise ValueError(
                f"barsBySymbol+executables supera el tope de "
                f"{MAX_CLIENT_PACK_BYTES} bytes"
            )
    sectors = data.get("sectors") or data.get("sectorBySymbol")
    if isinstance(sectors, Mapping) and sectors:
        out["sectors"] = {str(k): str(v) for k, v in sectors.items() if v}
    binding_context = data.get("bindingContext") or data.get("binding_context")
    if isinstance(binding_context, Mapping) and binding_context:
        out["bindingContext"] = {
            str(k).strip().upper(): dict(v)
            for k, v in binding_context.items()
            if str(k).strip() and isinstance(v, Mapping)
        }
    fills = data.get("fills") or data.get("realFills")
    if isinstance(fills, Sequence) and not isinstance(fills, (str, bytes)):
        out["fills"] = [dict(row) for row in fills if isinstance(row, Mapping)]

    top_k_raw = data.get("labPoolTopK")
    if top_k_raw is None:
        top_k_raw = data.get("lab_pool_top_k")
    if top_k_raw is not None:
        out["labPoolTopK"] = clamp_lab_pool_top_k(
            top_k_raw, default=DEFAULT_LAB_POOL_TOP_K
        )
    elif mode == "B":
        out["labPoolTopK"] = DEFAULT_LAB_POOL_TOP_K

    lab_raw = data.get("labCandidates")
    if lab_raw is None:
        lab_raw = data.get("lab_candidates")
    if isinstance(lab_raw, Sequence) and not isinstance(lab_raw, (str, bytes)):
        parsed = parse_lab_candidates_payload(lab_raw, universe=universe)
        if parsed:
            # Cap total rows: HARD_MAX × universe size (fail-closed truncate).
            max_rows = HARD_MAX_LAB_POOL_TOP_K * max(1, len(universe))
            kept = parsed[:max_rows]
            from bolsa_application.dia_d_sim_lab_pool import (  # noqa: PLC0415
                lab_candidates_to_payload,
            )

            out["labCandidates"] = lab_candidates_to_payload(kept)
            if not trusted_lab:
                _reject_untrusted_lab_pool_source(data)
                out["labPoolSource"] = LAB_POOL_SOURCE_CLIENT
            else:
                out["labPoolSource"] = execution_lab_pool_source
    elif data.get("labPoolSource"):
        if not trusted_lab:
            _reject_untrusted_lab_pool_source(data)
            # Bare CLIENT without candidates is a no-op stamp (mirror barsSource).
            out["labPoolSource"] = LAB_POOL_SOURCE_CLIENT
        else:
            out["labPoolSource"] = execution_lab_pool_source
    return out


def _metric_number(metrics: Mapping[str, Any] | None, *keys: str) -> float | None:
    if not metrics:
        return None
    for key in keys:
        value = metrics.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)) and math.isfinite(float(value)):
            return float(value)
    return None


def _proposed_action(kind: str) -> dict[str, str]:
    copy = {
        "dia_d_confirmed": (
            "Confirmar estrategia del valor",
            "Registra que la estrategia batió a comprar y mantener desde el DÍA-D.",
        ),
        "dia_d_refuted": (
            "Refutar estrategia del valor",
            "Registra que la estrategia NO funcionó desde el DÍA-D.",
        ),
        "relab_enqueued": (
            "Encolar re-lab (reoptimizar parámetros)",
            "Pide al laboratorio recalcular los mejores parámetros del valor con datos hasta hoy.",
        ),
    }
    label, detail = copy[kind]
    return {"kind": kind, "label": label, "detail": detail}


def derive_value_verdict(
    *,
    metrics: Mapping[str, Any] | None,
    strategy_identity: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Veredicto sellado en servidor para un run por valor (CONFIRMED / REFUTED / INCONCLUSIVE).

    No aplica nada a la política activa: solo propone señales gobernadas
    (``dia_d_confirmed`` / ``dia_d_refuted`` / ``relab_enqueued``) para que la UI
    las muestre y el operador las confirme.
    """
    net = _metric_number(metrics, "netReturnPct", "netReturn", "totalReturn")
    excess = _metric_number(metrics, "excessVsBuyHoldPct", "excessVsBuyHold")
    trips_raw = (metrics or {}).get("closedRoundTrips") if metrics else None
    closed = len(trips_raw) if isinstance(trips_raw, Sequence) else 0
    identity = dict(strategy_identity or {})
    raw_seed = identity.get("seed")
    seed: Mapping[str, Any] = raw_seed if isinstance(raw_seed, Mapping) else {}
    strategy_id = (
        str(identity.get("strategyDefinitionId") or "").strip()
        or str(seed.get("strategyDefinitionId") or "").strip()
        or None
    )
    strategy_version = (
        str(identity.get("strategyVersion") or "").strip()
        or str(seed.get("strategyVersion") or "").strip()
        or None
    )
    base: dict[str, Any] = {
        "netReturnPct": net,
        "excessVsBuyHoldPct": excess,
        "closedRoundTrips": closed,
        "minClosedRoundTrips": VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS,
        "strategyDefinitionId": strategy_id,
        "strategyVersion": strategy_version,
        "source": "server",
    }
    if net is None or excess is None:
        return {
            **base,
            "verdict": "INCONCLUSIVE",
            "signal": None,
            "reason": "metrics_missing",
            "proposedActions": [_proposed_action("relab_enqueued")],
        }
    if closed < VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS:
        return {
            **base,
            "verdict": "INCONCLUSIVE",
            "signal": None,
            "reason": "insufficient_closed_round_trips",
            "proposedActions": [_proposed_action("relab_enqueued")],
        }
    if net > 0 and excess > 0:
        return {
            **base,
            "verdict": "CONFIRMED",
            "signal": "dia_d_confirmed",
            "reason": "beats_buy_and_hold",
            "proposedActions": [_proposed_action("dia_d_confirmed")],
        }
    if net < 0 or excess < 0:
        return {
            **base,
            "verdict": "REFUTED",
            "signal": "dia_d_refuted",
            "reason": "negative_net_return" if net < 0 else "lags_buy_and_hold",
            "proposedActions": [
                _proposed_action("dia_d_refuted"),
                _proposed_action("relab_enqueued"),
            ],
        }
    return {
        **base,
        "verdict": "INCONCLUSIVE",
        "signal": None,
        "reason": "flat_result",
        "proposedActions": [_proposed_action("relab_enqueued")],
    }


def artifact_to_result_dict(
    artifact: Any,
    *,
    bars_source: str | None = None,
    lab_pool_source: str | None = None,
    lab_pool_top_k: int | None = None,
    lab_pool_max_per_symbol: int | None = None,
) -> dict[str, Any]:
    """Serializa ``SimRunArtifact`` para ``result`` JSONB."""
    inputs = artifact.inputs
    out: dict[str, Any] = {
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
    calendar_descriptor = getattr(inputs, "calendar_descriptor", None)
    if calendar_descriptor is not None:
        out["inputs"]["calendar"] = dict(calendar_descriptor)
    feedback_actions = getattr(artifact, "feedback_actions", None)
    if feedback_actions is not None:
        out["feedbackActions"] = [dict(row) for row in feedback_actions]
    score_failures = getattr(artifact, "score_failures", None)
    if score_failures is not None:
        out["scoreFailures"] = [dict(row) for row in score_failures]
    rotation_events = getattr(artifact, "rotation_events", None)
    if rotation_events is not None:
        out["rotationEvents"] = [dict(row) for row in rotation_events]
    if bars_source:
        out["barsSource"] = str(bars_source)
    if lab_pool_source:
        out["labPoolSource"] = str(lab_pool_source)
    if lab_pool_top_k is not None:
        out["labPoolTopK"] = int(lab_pool_top_k)
    if lab_pool_max_per_symbol is not None:
        out["labPoolMaxPerSymbol"] = int(lab_pool_max_per_symbol)
    return out


def _context_value(row: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in row and row[key] is not None:
            return row[key]
    return None


def _validate_iso_date(raw: Any) -> str | None:
    text = str(raw or "").strip()[:10]
    if not text:
        return None
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        return None
    return parsed.isoformat()


def _validate_pit_date(raw: Any, *, as_of_date: date) -> str | None:
    parsed = _validate_iso_date(raw)
    if parsed is None:
        return None
    if date.fromisoformat(parsed) > as_of_date:
        return None
    return parsed


def _binding_context_entry(
    binding_context: Mapping[str, Any] | None,
    symbol: str,
    *,
    as_of: str,
    allow_sector_as_of_fallback: bool = False,
) -> dict[str, Any]:
    """Valida y normaliza el contexto PIT congelado de un símbolo (fail-closed)."""
    sym = str(symbol or "").strip().upper()
    cut = str(as_of or "").strip()[:10]
    missing: list[str] = []
    try:
        as_of_date = date.fromisoformat(cut)
    except ValueError:
        as_of_date = date.min
        missing.append("t0")
    row: Mapping[str, Any] | None = None
    if isinstance(binding_context, Mapping):
        raw = binding_context.get(sym) or binding_context.get(str(symbol).strip())
        if isinstance(raw, Mapping):
            row = raw
    if row is None:
        raise BindingContextIncompleteError(
            f"binding_context_incomplete: {sym} "
            "missing=sector,sectorAsOf,sectorSource,liquidityNotional,liquidityAsOf,"
            "liquidityBasis,liquiditySessions,currency,liquidityCurrency"
        )

    sector = str(_context_value(row, "sector") or "").strip()
    if not sector:
        missing.append("sector")
    raw_sector_as_of = _context_value(row, "sectorAsOf", "sector_as_of")
    sector_as_of = (
        _validate_iso_date(raw_sector_as_of)
        if allow_sector_as_of_fallback
        else _validate_pit_date(raw_sector_as_of, as_of_date=as_of_date)
    )
    if sector_as_of is None:
        missing.append("sectorAsOf")
    sector_source = str(
        _context_value(row, "sectorSource", "sector_source") or ""
    ).strip()
    if not sector_source:
        missing.append("sectorSource")

    liquidity = _finite_positive(
        _context_value(row, "liquidityNotional", "liquidity_notional")
    )
    if liquidity is None:
        missing.append("liquidityNotional")
    liquidity_as_of = _validate_pit_date(
        _context_value(row, "liquidityAsOf", "liquidity_as_of"),
        as_of_date=as_of_date,
    )
    if liquidity_as_of is None:
        missing.append("liquidityAsOf")
    liquidity_basis = str(
        _context_value(row, "liquidityBasis", "liquidity_basis") or ""
    ).strip()
    if not liquidity_basis:
        missing.append("liquidityBasis")
    sessions_raw = _context_value(row, "liquiditySessions", "liquidity_sessions")
    try:
        sessions = int(sessions_raw)
    except (TypeError, ValueError):
        sessions = 0
    if sessions <= 0:
        missing.append("liquiditySessions")
    currency = normalize_currency_code(
        _context_value(row, "currency", "liquidityCurrency", "liquidity_currency")
    )
    if currency is None:
        missing.append("currency")
    liquidity_currency = normalize_currency_code(
        _context_value(row, "liquidityCurrency", "liquidity_currency", "currency")
    )
    if liquidity_currency is None:
        missing.append("liquidityCurrency")
    if missing:
        raise BindingContextIncompleteError(
            f"binding_context_incomplete: {sym} missing={','.join(missing)}"
        )
    assert (
        liquidity is not None
        and sector_as_of is not None
        and liquidity_as_of is not None
        and currency is not None
        and liquidity_currency is not None
    )
    if currency != liquidity_currency:
        raise BindingContextIncompleteError(
            f"binding_context_incomplete: {sym} "
            f"currency_mismatch={currency},{liquidity_currency}"
        )
    out: dict[str, Any] = {
        "sector": sector,
        "sectorAsOf": sector_as_of,
        "sectorSource": sector_source,
        "liquidityNotional": float(liquidity),
        "liquidityAsOf": liquidity_as_of,
        "liquidityBasis": liquidity_basis,
        "liquiditySessions": sessions,
        "currency": currency,
        "liquidityCurrency": liquidity_currency,
    }
    for optional_key in (
        "sectorReference",
        "sectorSourceVersion",
        "sectorRetrievedAt",
    ):
        raw_optional = _context_value(
            row,
            optional_key,
            _snake_case(optional_key),
        )
        if raw_optional is not None:
            text = str(raw_optional).strip()
            if text:
                out[optional_key] = text
    return out


def _snake_case(name: str) -> str:
    out: list[str] = []
    for ch in name:
        if ch.isupper() and out:
            out.append("_")
        out.append(ch.lower())
    return "".join(out)


def _binding_from_context(
    binding: FrozenExecutableBinding,
    entry: Mapping[str, Any],
) -> FrozenExecutableBinding:
    return replace(
        binding,
        sector=str(entry["sector"]),
        liquidity_notional=float(entry["liquidityNotional"]),
        sector_as_of=str(entry["sectorAsOf"]),
        sector_source=str(entry["sectorSource"]),
        liquidity_as_of=str(entry["liquidityAsOf"]),
        liquidity_basis=str(entry["liquidityBasis"]),
        liquidity_sessions=int(entry["liquiditySessions"]),
        currency=str(entry["currency"]),
        liquidity_currency=str(entry["liquidityCurrency"]),
        sector_reference=(
            str(entry.get("sectorReference") or "").strip() or None
        ),
        sector_source_version=(
            str(entry.get("sectorSourceVersion") or "").strip() or None
        ),
        sector_retrieved_at=(
            str(entry.get("sectorRetrievedAt") or "").strip() or None
        ),
    )


def _bindings_from_executables(
    executables: Mapping[str, Any],
    *,
    binding_context: Mapping[str, Any] | None,
    as_of: str,
    allow_sector_as_of_fallback: bool = False,
) -> dict[str, FrozenExecutableBinding]:
    out: dict[str, FrozenExecutableBinding] = {}
    for symbol, raw in executables.items():
        if not isinstance(raw, Mapping):
            continue
        sym = str(symbol).strip().upper()
        entry = _binding_context_entry(
            binding_context,
            sym,
            as_of=as_of,
            allow_sector_as_of_fallback=allow_sector_as_of_fallback,
        )
        out[sym] = _binding_from_context(
            FrozenExecutableBinding(
                executable=dict(raw),
                strategy_definition_id=str(raw.get("id") or "").strip() or None,
                strategy_version=(
                    str(raw.get("version") or "").strip()
                    if raw.get("version") is not None
                    else None
                ),
                strategy_preset_key=str(
                    raw.get("presetKey") or raw.get("preset_key") or ""
                ).strip()
                or None,
            ),
            entry,
        )
    return out


def _lab_pool_from_executables(
    executables: Mapping[str, Any],
    *,
    binding_context: Mapping[str, Any] | None,
    as_of: str,
    allow_sector_as_of_fallback: bool = False,
) -> tuple[SimLabCandidate, ...]:
    """Último fallback Mode B: un candidato por símbolo (score=None; sin competencia)."""
    pool: list[SimLabCandidate] = []
    for symbol, binding in _bindings_from_executables(
        executables,
        binding_context=binding_context,
        as_of=as_of,
        allow_sector_as_of_fallback=allow_sector_as_of_fallback,
    ).items():
        pool.append(SimLabCandidate(symbol=symbol, binding=binding, score=None))
    return tuple(pool)


def _lab_pool_with_context(
    candidates: Sequence[SimLabCandidate],
    *,
    binding_context: Mapping[str, Any] | None,
    as_of: str,
    allow_sector_as_of_fallback: bool = False,
) -> tuple[SimLabCandidate, ...]:
    out: list[SimLabCandidate] = []
    for cand in candidates:
        entry = _binding_context_entry(
            binding_context,
            cand.symbol,
            as_of=as_of,
            allow_sector_as_of_fallback=allow_sector_as_of_fallback,
        )
        out.append(
            replace(cand, binding=_binding_from_context(cand.binding, entry))
        )
    return tuple(out)


def _binding_context_digest(context: Mapping[str, Any]) -> str:
    raw = json.dumps(
        {sym: dict(row) for sym, row in sorted(context.items())},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def resolve_mode_b_lab_pool(
    pack: Mapping[str, Any],
    *,
    executables: Mapping[str, Any],
    universe: Sequence[str],
    binding_context: Mapping[str, Any] | None = None,
    as_of: str = "",
    allow_sector_as_of_fallback: bool = False,
) -> tuple[tuple[SimLabCandidate, ...], str, int]:
    """Resuelve pool Mode B: client/prebuilt multi → fallback executables N=1.

    Returns ``(candidates, lab_pool_source, top_k)``.
    """
    top_k = clamp_lab_pool_top_k(
        pack.get("labPoolTopK"), default=DEFAULT_LAB_POOL_TOP_K
    )
    parsed = parse_lab_candidates_payload(
        pack.get("labCandidates"), universe=universe
    )
    if parsed:
        source = str(pack.get("labPoolSource") or LAB_POOL_SOURCE_CLIENT).strip()
        if source not in (
            LAB_POOL_SOURCE_CLIENT,
            LAB_POOL_SOURCE_RESEARCH_TRIALS,
            LAB_POOL_SOURCE_STUDY_FUNNEL,
        ):
            source = LAB_POOL_SOURCE_CLIENT
        return parsed, source or LAB_POOL_SOURCE_CLIENT, top_k
    # LAST FALLBACK — singleton / eligibility-only.
    return (
        _lab_pool_from_executables(
            executables,
            binding_context=binding_context,
            as_of=as_of,
            allow_sector_as_of_fallback=allow_sector_as_of_fallback,
        ),
        LAB_POOL_SOURCE_EXECUTABLES_FALLBACK,
        top_k,
    )


def _result_strategy_identity(
    *,
    mode: Literal["A", "B"],
    payload: Mapping[str, Any],
    bindings: Mapping[str, FrozenExecutableBinding],
    lab_pool: Sequence[SimLabCandidate],
    lab_source: str | None,
) -> dict[str, Any]:
    """Identidad de estrategia simulada para el resultado (sin inventar datos)."""
    existing = payload.get("strategyIdentity")
    if isinstance(existing, Mapping):
        return dict(existing)
    value_symbol = payload.get("valueSymbol")
    symbols = list(payload.get("universe") or [])
    candidates = [
        strategy_identity_from_binding(cand.binding, cand.symbol)
        for cand in lab_pool
    ]
    if not candidates:
        candidates = [
            strategy_identity_from_binding(bindings[sym], sym)
            for sym in symbols
            if sym in bindings
        ]
    if mode == "B":
        seed = None
        if symbols and symbols[0] in bindings:
            seed = strategy_identity_from_binding(bindings[symbols[0]], symbols[0])
        return {
            "mode": "B",
            "source": lab_source or LAB_POOL_SOURCE_EXECUTABLES_FALLBACK,
            "symbol": value_symbol,
            "asOf": payload.get("t0"),
            "topK": len(candidates) if lab_pool else None,
            "seed": seed,
            "candidates": candidates,
        }
    selected = candidates[0] if len(candidates) == 1 else None
    out: dict[str, Any] = {
        "mode": "A",
        "source": "value_server_resolved" if value_symbol else "pack_executables",
        "symbol": value_symbol,
        "asOf": payload.get("t0"),
        "candidates": candidates,
    }
    if selected:
        out["strategyDefinitionId"] = selected.get("strategyDefinitionId")
        out["strategyVersion"] = selected.get("strategyVersion")
        out["presetKey"] = selected.get("presetKey")
    return out


def execute_sim_walk_pack(
    pack: Mapping[str, Any],
    *,
    account_id: str = "sim-walk",
    bars_source: str | None = None,
    lab_pool_source: str | None = None,
    should_abort: Callable[[], bool] | None = None,
    on_day_progress: Callable[[Mapping[str, Any]], None] | None = None,
    calendar_manifest: Any | None = None,
    calendar_manifest_resolver: Callable[[], Any] | None = None,
    allow_legacy_calendar: bool = False,
    window_resolution: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Ejecuta Modo A o B desde un pack hermético (policy + barras + executables).

    A-07: en producción debe proporcionarse ``calendar_manifest`` o un
    ``calendar_manifest_resolver``; sin manifiesto falla cerrado salvo
    ``allow_legacy_calendar=True`` explícito (tests/compatibilidad).
    """
    if calendar_manifest is None and calendar_manifest_resolver is not None:
        calendar_manifest = calendar_manifest_resolver()
    calendar_descriptor_for_provenance: dict[str, Any] | None = None
    if calendar_manifest is not None:
        from bolsa_market.market_calendar import calendar_input_descriptor  # noqa: PLC0415

        calendar_descriptor_for_provenance = calendar_input_descriptor(
            [calendar_manifest]
        )
    backfill_provenance = _backfill_provenance(window_resolution)
    hash_provenance: dict[str, Any] | None = None
    if backfill_provenance is not None:
        hash_provenance = {"backfill": backfill_provenance}
        if calendar_descriptor_for_provenance is not None:
            hash_provenance["calendar"] = calendar_descriptor_for_provenance
    resolved_source = str(bars_source or "").strip() or BARS_SOURCE_CLIENT
    resolved_lab = str(lab_pool_source or "").strip() or None
    study_fa_by_day = pack.get("studyFaByDay") if isinstance(pack, Mapping) else None
    study_funnel_walk = bool(pack.get("studyFunnelWalk")) if isinstance(pack, Mapping) else False
    study_funnel_seed = pack.get("studyFunnel") if isinstance(pack, Mapping) else None
    quality_gate = pack.get("qualityGate") if isinstance(pack, Mapping) else None
    payload = normalize_sim_run_payload(
        pack,
        execution_bars_source=(
            BARS_SOURCE_POSTGRES
            if resolved_source == BARS_SOURCE_POSTGRES
            else None
        ),
        execution_lab_pool_source=(
            resolved_lab
            if resolved_lab
            in {LAB_POOL_SOURCE_RESEARCH_TRIALS, LAB_POOL_SOURCE_STUDY_FUNNEL}
            else None
        ),
    )
    policy = payload.get("policy")
    if not isinstance(policy, Mapping):
        raise ValueError("policy requerida para execute_sim_walk_pack")
    bars_raw = payload.get("barsBySymbol") or {}
    if not isinstance(bars_raw, Mapping) or not bars_raw:
        raise ValueError("barsBySymbol requerido en el pack de ejecución")
    bars_by_symbol: dict[str, list[Any]] = {
        str(sym): list(rows) for sym, rows in bars_raw.items()
    }
    value_symbol = str(payload.get("valueSymbol") or "").strip() or None
    mode_raw = str(payload.get("mode") or "A").strip().upper() or "A"
    mode: Literal["A", "B"] = "B" if mode_raw == "B" else "A"
    executables = payload.get("executables")
    if not isinstance(executables, Mapping) or not executables:
        if value_symbol:
            if mode == "B":
                parsed_pool = parse_lab_candidates_payload(
                    payload.get("labCandidates"),
                    universe=tuple(payload["universe"]),
                )
                if parsed_pool:
                    executables = {}
                    for cand in parsed_pool:
                        key_sym = str(cand.symbol).strip().upper()
                        executables.setdefault(key_sym, dict(cand.binding.executable))
                else:
                    raise ValueError(
                        f"strategy_not_resolved: {value_symbol} sin estrategia "
                        "resuelta en servidor"
                    )
            else:
                raise ValueError(
                    f"strategy_not_resolved: {value_symbol} sin estrategia "
                    "resuelta en servidor"
                )
        else:
            from bolsa_analytics.signals.preset_catalog import (  # noqa: PLC0415
                strategy_definition_from_preset,
            )

            key = str(payload.get("preset") or "sma_crossover")
            executables = {
                symbol: strategy_definition_from_preset(key, [symbol])
                for symbol in payload["universe"]
            }
    binding_context_raw = payload.get("bindingContext")
    binding_context_map = (
        binding_context_raw if isinstance(binding_context_raw, Mapping) else {}
    )
    as_of = str(payload["t0"])
    allow_sector_as_of_fallback = bool(payload.get("allowSectorAsOfFallback"))
    bindings = _bindings_from_executables(
        executables,
        binding_context=binding_context_map,
        as_of=as_of,
        allow_sector_as_of_fallback=allow_sector_as_of_fallback,
    )
    inputs = make_sim_run_inputs(
        policy=dict(policy),
        mode=mode,
        t0=payload["t0"],
        t1=payload["t1"],
        universe=tuple(payload["universe"]),
        initial_capital=float(payload["initialCapital"]),
        slippage_bps=float(payload["slippageBps"]),
        seed=int(payload["seed"]),
        max_trading_days=int(payload["maxTradingDays"]),
        code_version=SCHEMA_VERSION,
        input_provenance=hash_provenance,
    )
    fills = payload.get("fills") if isinstance(payload.get("fills"), list) else None
    compute_contrast = bool(payload.get("computeContrast"))
    result_lab_source: str | None = None
    result_lab_top_k: int | None = None
    result_lab_max: int | None = None
    lab_pool: tuple[SimLabCandidate, ...] = ()
    if mode == "B":
        lab_pool, lab_source, lab_top_k = resolve_mode_b_lab_pool(
            payload,
            executables=executables,
            universe=tuple(payload["universe"]),
            binding_context=binding_context_map,
            as_of=as_of,
            allow_sector_as_of_fallback=allow_sector_as_of_fallback,
        )
        lab_pool = _lab_pool_with_context(
            lab_pool,
            binding_context=binding_context_map,
            as_of=as_of,
            allow_sector_as_of_fallback=allow_sector_as_of_fallback,
        )
        result_lab_source = lab_source
        result_lab_top_k = lab_top_k
        result_lab_max = max_lab_pool_cardinality_per_symbol(lab_pool)
    used_context: dict[str, dict[str, Any]] = {}
    context_symbols = sorted(
        {
            *bindings.keys(),
            *(str(cand.symbol or "").strip().upper() for cand in lab_pool),
        }
    )
    for sym in context_symbols:
        used_context[sym] = _binding_context_entry(
            binding_context_map,
            sym,
            as_of=as_of,
            allow_sector_as_of_fallback=allow_sector_as_of_fallback,
        )
    sector_by_symbol: dict[str, str] | None = {
        sym: str(row["sector"]) for sym, row in used_context.items()
    } or None
    fa_map = study_fa_by_day if isinstance(study_fa_by_day, Mapping) else None

    def _fa_gate(day: str, symbol: str) -> Mapping[str, Any] | None:
        if fa_map is None:
            if value_symbol:
                return {"missing": True, "distress": False, "reason": "fa_pit_missing"}
            return None
        row = fa_map.get(day) or fa_map.get(str(day)[:10])
        if isinstance(row, Mapping):
            inner = (
                row.get(symbol)
                if symbol in row and isinstance(row.get(symbol), Mapping)
                else row
            )
            return inner if isinstance(inner, Mapping) else row
        return {"missing": True, "distress": False, "reason": "fa_pit_missing"}

    funnel_trace: list[dict[str, Any]] = []
    last_funnel: dict[str, Any] = (
        dict(study_funnel_seed) if isinstance(study_funnel_seed, Mapping) else {}
    )

    def _refresh_lab_pool(day: str) -> tuple[SimLabCandidate, ...]:
        from bolsa_application.dia_d_study_funnel import (  # noqa: PLC0415
            run_study_funnel_as_of,
        )

        symbol = str(value_symbol or (payload.get("universe") or ["?"])[0])
        bars = bars_by_symbol.get(symbol) or []
        built = run_study_funnel_as_of(symbol=symbol, bars=bars, as_of=day)
        # The weekly funnel rebuilds candidates without frozen PIT context.
        # Re-apply the validated context (same t0 semantics as the initial pool)
        # before the weekly rebind can replace the provider bindings.
        contextualized = _lab_pool_with_context(
            built.candidates,
            binding_context=binding_context_map,
            as_of=as_of,
            allow_sector_as_of_fallback=allow_sector_as_of_fallback,
        )
        applied_context: dict[str, dict[str, Any]] = {}
        for cand in contextualized:
            sym = str(cand.symbol or "").strip().upper()
            if not sym or sym in applied_context:
                continue
            row = used_context.get(sym)
            if row is None:
                row = _binding_context_entry(
                    binding_context_map,
                    sym,
                    as_of=as_of,
                    allow_sector_as_of_fallback=allow_sector_as_of_fallback,
                )
            applied_context[sym] = dict(row)
        funnel_row = built.as_dict()
        funnel_row["bindingContextApplied"] = True
        funnel_row["bindingContextDigest"] = _binding_context_digest(applied_context)
        last_funnel.clear()
        last_funnel.update(funnel_row)
        funnel_trace.append(funnel_row)
        return contextualized

    fa_gate = _fa_gate if (value_symbol and fa_map is not None) else None
    if mode == "B":
        # Seed bindings 1/symbol; first weekly rebind overwrites from the pool.
        provider_b = RebindingExecutableSimSignalProvider(bindings=dict(bindings))
        artifact = run_mode_b(
            inputs,
            bars_by_symbol=bars_by_symbol,
            signal_provider=provider_b,
            lab_candidates=lab_pool,
            rescore_on_rebind=True,
            lab_pool_source=lab_source,
            lab_pool_top_k=lab_top_k,
            account_id=account_id,
            real_fills=fills,
            compute_contrast=compute_contrast,
            sector_by_symbol=sector_by_symbol,
            should_abort=should_abort,
            on_day_progress=on_day_progress,
            calendar_manifest=calendar_manifest,
            allow_legacy_calendar=allow_legacy_calendar,
            fa_gate=fa_gate,
            refresh_lab_pool=_refresh_lab_pool if study_funnel_walk else None,
            funnel_trace=funnel_trace,
            hold_while_thesis_valid=bool(value_symbol),
            study_selection_ranking=bool(study_funnel_walk),
        )
    else:
        provider_a = FrozenExecutableSimSignalProvider(bindings=bindings)
        artifact = run_mode_a(
            inputs,
            bars_by_symbol=bars_by_symbol,
            signal_provider=provider_a,
            account_id=account_id,
            real_fills=fills,
            compute_contrast=compute_contrast,
            sector_by_symbol=sector_by_symbol,
            should_abort=should_abort,
            on_day_progress=on_day_progress,
            calendar_manifest=calendar_manifest,
            allow_legacy_calendar=allow_legacy_calendar,
            fa_gate=fa_gate,
            hold_while_thesis_valid=bool(value_symbol),
        )
    result = artifact_to_result_dict(
        artifact,
        bars_source=resolved_source,
        lab_pool_source=result_lab_source,
        lab_pool_top_k=result_lab_top_k,
        lab_pool_max_per_symbol=result_lab_max,
    )
    strategy_identity = _result_strategy_identity(
        mode=mode,
        payload=payload,
        bindings=bindings,
        lab_pool=lab_pool,
        lab_source=result_lab_source,
    )
    result["strategyIdentity"] = strategy_identity
    result["inputProvenance"] = _result_input_provenance(
        bars_source=resolved_source,
        calendar_descriptor=calendar_descriptor_for_provenance,
        window_resolution=window_resolution,
    )
    if value_symbol:
        result["valueSymbol"] = value_symbol
        metrics = result.get("metrics")
        result["valueVerdict"] = derive_value_verdict(
            metrics=metrics if isinstance(metrics, Mapping) else None,
            strategy_identity=strategy_identity,
        )
    result["policyIdentity"] = {
        "frozen": True,
        "source": (
            "saved_policy_snapshot"
            if payload.get("savedPolicyId")
            else "policy_frozen_in_run"
        ),
        "knobs": dict(policy),
    }
    result["bindingContext"] = used_context
    result["bindingContextDigest"] = _binding_context_digest(used_context)
    declared_gaps = list(payload.get("declaredGaps") or [])
    declared_gaps.extend(strategy_identity_gaps(strategy_identity))
    if allow_sector_as_of_fallback and any(
        str(row.get("sectorAsOf") or "") > as_of for row in used_context.values()
    ):
        declared_gaps.append("pit_sector_missing_as_of_fallback")
    if mode == "B" and (
        result_lab_source == LAB_POOL_SOURCE_EXECUTABLES_FALLBACK
        or (result_lab_max is not None and result_lab_max <= 1)
    ):
        declared_gaps.append("lab_pool_singleton_no_competition")
    result["declaredGaps"] = sorted(
        {str(gap).strip() for gap in declared_gaps if str(gap).strip()}
    )
    if isinstance(quality_gate, Mapping):
        result["qualityGate"] = dict(quality_gate)
        if quality_gate.get("passed") is False:
            gaps = set(result.get("declaredGaps") or [])
            gaps.update(str(r) for r in (quality_gate.get("reasons") or []) if str(r).strip())
            result["declaredGaps"] = sorted(gaps)
        for gap in quality_gate.get("gaps") or []:
            if str(gap).strip():
                gaps = set(result.get("declaredGaps") or [])
                gaps.add(str(gap).strip())
                result["declaredGaps"] = sorted(gaps)
    if last_funnel:
        result["studyFunnel"] = dict(last_funnel)
    if funnel_trace:
        result["studyFunnelHistory"] = list(funnel_trace)
    if last_funnel or study_funnel_walk or isinstance(study_funnel_seed, Mapping):
        from bolsa_application.dia_d_study_funnel import (  # noqa: PLC0415
            funnel_catalog_identity,
        )

        identity = funnel_catalog_identity()
        funnel_payload = (
            dict(result["studyFunnel"])
            if isinstance(result.get("studyFunnel"), Mapping)
            else None
        )
        if funnel_payload is not None:
            funnel_payload.update(identity)
            result["studyFunnel"] = funnel_payload
        if isinstance(result.get("studyFunnelHistory"), list):
            result["studyFunnelHistory"] = [
                {**dict(row), **identity} if isinstance(row, Mapping) else row
                for row in result["studyFunnelHistory"]
            ]
        strategy_identity = dict(result.get("strategyIdentity") or {})
        strategy_identity.update(identity)
        result["strategyIdentity"] = strategy_identity
        result.update(identity)
        notes = result.get("notes")
        if isinstance(notes, list):
            for note in (
                f"catalogVersion={identity['catalogVersion']}",
                f"catalogHash={identity['catalogHash']}",
                f"pitCatalogBasis={identity['pitCatalogBasis']}",
            ):
                if note not in notes:
                    notes.append(note)
    if value_symbol:
        study_experiment = "walk_forward" if mode == "B" else "counterfactual"
        result["studyExperiment"] = study_experiment
        metrics_payload = result.get("metrics")
        if isinstance(metrics_payload, Mapping):
            metrics_with_experiment = dict(metrics_payload)
            metrics_with_experiment["studyExperiment"] = study_experiment
            result["metrics"] = metrics_with_experiment
        fa_missing_days = 0
        if isinstance(fa_map, Mapping):
            for row in fa_map.values():
                if isinstance(row, Mapping) and row.get("missing"):
                    fa_missing_days += 1
        if isinstance(fa_map, Mapping) and fa_missing_days:
            gaps = set(result.get("declaredGaps") or [])
            gaps.add("fa_pit_missing")
            result["declaredGaps"] = sorted(gaps)
        result["priceBasis"] = "close"
        result["priceBasisNote"] = (
            "El walk marca a close; adj_close se exige en el gate de calidad "
            "y los splits/dividendos quedan declarados, no reescritos en fills."
        )
        fa_veto_days = 0
        for row in result.get("dailyCurve") or []:
            if isinstance(row, Mapping) and row.get("faVetoes"):
                fa_veto_days += 1
        result["faVetoDays"] = fa_veto_days
        checkpoints: list[dict[str, Any]] = []
        last_week: str | None = None
        from bolsa_application.dia_d_sim_signal_provider import iso_week_key

        for row in result.get("dailyCurve") or []:
            if not isinstance(row, Mapping):
                continue
            day = str(row.get("day") or "")[:10]
            if not day:
                continue
            week = iso_week_key(day)
            if week == last_week:
                continue
            last_week = week
            checkpoints.append(
                {
                    "day": day,
                    "week": week,
                    "equity": row.get("equity"),
                    "cash": row.get("cash"),
                }
            )
        if checkpoints:
            result["studyCheckpoints"] = checkpoints
    else:
        # Fuera del estudio por valor no hay experimento que declarar: hueco
        # explícito, nunca inferido.
        result["studyExperiment"] = None
    if window_resolution is not None:
        _apply_window_resolution_to_result(result, window_resolution)
    if bool(result.get("truncated")):
        gaps = set(result.get("declaredGaps") or [])
        gaps.add("trading_days_truncated_by_max_trading_days")
        result["declaredGaps"] = sorted(str(gap) for gap in gaps if str(gap))
    return result


def _backfill_provenance(
    resolution: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    """Resumen JSON-safe del backfill por símbolo cuando se intentó."""
    if not isinstance(resolution, Mapping):
        return None
    fallback = resolution.get("windowFallback")
    if not isinstance(fallback, Mapping):
        return None
    backfill = fallback.get("backfill")
    if not isinstance(backfill, Mapping) or not backfill.get("attempted"):
        return None
    per_symbol_raw = backfill.get("perSymbol")
    per_symbol: dict[str, dict[str, Any]] = {}
    if isinstance(per_symbol_raw, Mapping):
        for sym, row in sorted(
            ((str(k), v) for k, v in per_symbol_raw.items()), key=lambda item: item[0]
        ):
            if isinstance(row, Mapping):
                per_symbol[sym] = dict(row)
    return {
        "attempted": True,
        "status": str(backfill.get("status") or ""),
        "detail": str(backfill.get("detail") or ""),
        "perSymbol": per_symbol,
    }


def _result_input_provenance(
    *,
    bars_source: str,
    calendar_descriptor: Mapping[str, Any] | None,
    window_resolution: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Procedencia de inputs del run: fuente de barras, calendario y backfill."""
    provenance: dict[str, Any] = {
        "barsSource": bars_source,
        "calendarManifest": (
            dict(calendar_descriptor) if calendar_descriptor is not None else None
        ),
    }
    backfill = _backfill_provenance(window_resolution)
    if isinstance(window_resolution, Mapping):
        requested = window_resolution.get("requestedWindow")
        effective = window_resolution.get("effectiveWindow")
        fallback = window_resolution.get("windowFallback")
        fallback = fallback if isinstance(fallback, Mapping) else {}
        provenance["requestedWindow"] = (
            dict(requested) if isinstance(requested, Mapping) else None
        )
        provenance["effectiveWindow"] = (
            dict(effective) if isinstance(effective, Mapping) else None
        )
        provenance["windowLimited"] = bool(fallback.get("limited"))
        provenance["windowFallbackReasons"] = sorted(
            str(reason)
            for reason in (fallback.get("reasons") or [])
            if str(reason).strip()
        )
    provenance["backfill"] = (
        backfill
        if backfill is not None
        else {"attempted": False, "status": "not_needed", "detail": "", "perSymbol": {}}
    )
    return provenance


def _window_resolution_note(resolution: Mapping[str, Any]) -> str:
    requested = resolution.get("requestedWindow")
    requested = requested if isinstance(requested, Mapping) else {}
    effective = resolution.get("effectiveWindow")
    effective = effective if isinstance(effective, Mapping) else {}
    fallback = resolution.get("windowFallback")
    fallback = fallback if isinstance(fallback, Mapping) else {}
    reasons_raw = fallback.get("reasons")
    reasons = (
        [str(r) for r in reasons_raw if str(r).strip()]
        if isinstance(reasons_raw, Sequence) and not isinstance(reasons_raw, (str, bytes))
        else []
    )
    req_t0 = str(requested.get("t0") or "")
    req_t1 = str(requested.get("t1") or "")
    eff_t0 = str(effective.get("t0") or "")
    eff_t1 = str(effective.get("t1") or "")
    sessions = effective.get("sessions")
    note = (
        f"Ventana DÍA-D: solicitado {req_t0}..{req_t1}; "
        f"simulado {eff_t0}..{eff_t1} ({sessions} sesiones)"
    )
    if reasons:
        note += "; motivos: " + ", ".join(reasons)
    backfill = fallback.get("backfill")
    if isinstance(backfill, Mapping) and backfill.get("attempted"):
        detail = str(backfill.get("detail") or "").strip()
        note += (
            f"; backfill proveedor: {backfill.get('status') or 'unknown'}"
            + (f" ({detail})" if detail else "")
        )
    return note


def _apply_window_resolution_to_result(
    result: dict[str, Any], resolution: Mapping[str, Any]
) -> None:
    requested = resolution.get("requestedWindow")
    effective = resolution.get("effectiveWindow")
    fallback = resolution.get("windowFallback")
    if isinstance(requested, Mapping):
        result["requestedWindow"] = {
            "t0": str(requested.get("t0") or ""),
            "t1": str(requested.get("t1") or ""),
        }
    if isinstance(effective, Mapping):
        sessions = effective.get("sessions")
        result["effectiveWindow"] = {
            "t0": str(effective.get("t0") or ""),
            "t1": str(effective.get("t1") or ""),
            "sessions": int(sessions) if isinstance(sessions, (int, float)) else sessions,
        }
    if isinstance(fallback, Mapping):
        result["windowFallback"] = dict(fallback)
    gaps = set(str(gap).strip() for gap in (result.get("declaredGaps") or []) if str(gap).strip())
    limited = bool(fallback.get("limited")) if isinstance(fallback, Mapping) else False
    if limited:
        gaps.add("requested_range_clamped_to_available")
    if isinstance(fallback, Mapping):
        backfill = fallback.get("backfill")
        if isinstance(backfill, Mapping) and backfill.get("attempted") and str(
            backfill.get("status") or ""
        ) in {"failed", "unavailable"}:
            gaps.add("requested_range_backfill_unavailable")
    result["declaredGaps"] = sorted(gaps)
    notes = list(result.get("notes") or [])
    note = _window_resolution_note(resolution)
    if note:
        notes.append(note)
    result["notes"] = notes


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

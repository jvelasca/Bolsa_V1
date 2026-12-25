"""Auditoría de causalidad e invariancia del futuro — Gate 0 Sim Walk.

Dos modos:

- Pack hermético (``--pack``): ejecuta ``execute_sim_walk_pack`` dos veces en
  memoria (baseline y mutación/añadido de barras futuras) y exige igualdad del
  resultado completo tras el horizonte ``t1`` y del prefijo de curva ``<= D``
  para un día de decisión ``D``.
- Datos de BD (``--run-id`` o ``--t0`` + universo): comprobaciones estáticas de
  la curva/run y verificación de que los helpers PIT (liquidez y sector) no
  cambian al mutar datos futuros. Sin ``--pack`` la invariancia del motor queda
  ``NOT_RUN`` con motivo declarado, impidiendo un ``PASS`` engañoso.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta
from typing import Any

from bolsa_application.dia_d_sim_audit import build_audit_report, make_check
from bolsa_application.dia_d_sim_runs import (
    compute_ohlcv_liquidity_context,
    execute_sim_walk_pack,
)

__all__ = [
    "append_future_bars",
    "build_db_causality_report",
    "build_pack_causality_report",
    "mutate_bars_after_day",
    "static_causality_checks",
]

def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _as_mapping(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    return {}


def _as_int(value: Any) -> int | None:
    if not isinstance(value, (int, float, str, bytes)):
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _bar_day(bar: Any) -> str:
    raw = bar.get("timestamp") if isinstance(bar, Mapping) else getattr(bar, "timestamp", None)
    return str(raw or "").strip()[:10]


def _parse_date(raw: object) -> date | None:
    text = str(raw or "").strip()[:10]
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _finite_positive(raw: Any, fallback: float) -> float:
    if raw is None or isinstance(raw, bool):
        return fallback
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return fallback
    if value != value or value <= 0 or value in (float("inf"), float("-inf")):
        return fallback
    return value


def _synthetic_bar(day: str, close: float, volume: float) -> dict[str, Any]:
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": volume,
    }


def _bars_mapping(pack: Mapping[str, Any]) -> Mapping[str, Any]:
    raw = pack.get("barsBySymbol")
    return raw if isinstance(raw, Mapping) else {}


def append_future_bars(
    pack: Mapping[str, Any],
    *,
    after_day: str,
    count: int = 3,
    multiplier: float = 1000.0,
) -> dict[str, Any]:
    """Copia el pack añadiendo barras extremas posteriores a ``after_day``."""
    mutated = copy.deepcopy(dict(pack))
    base_date = _parse_date(after_day)
    if base_date is None:
        raise ValueError(f"after_day_invalid:{after_day!r}")
    bars_raw = _bars_mapping(pack)
    if not bars_raw:
        return mutated
    new_bars_by_symbol: dict[str, Any] = {}
    for symbol, raw_bars in bars_raw.items():
        bars = [dict(bar) for bar in raw_bars] if isinstance(raw_bars, Sequence) else []
        last_close = 100.0
        last_volume = 1_000.0
        for bar in bars:
            if isinstance(bar, Mapping):
                last_close = _finite_positive(bar.get("close"), last_close)
                last_volume = _finite_positive(bar.get("volume"), last_volume)
        for offset in range(1, max(1, int(count)) + 1):
            day = (base_date + timedelta(days=offset)).isoformat()
            bars.append(
                _synthetic_bar(
                    day,
                    round(last_close * float(multiplier), 6),
                    round(last_volume * float(multiplier), 6),
                )
            )
        new_bars_by_symbol[str(symbol)] = bars
    mutated["barsBySymbol"] = new_bars_by_symbol
    return mutated


def mutate_bars_after_day(
    pack: Mapping[str, Any],
    *,
    decision_day: str,
) -> tuple[dict[str, Any], int]:
    """Copia el pack mutando (o añadiendo si no hay) barras posteriores a ``D``."""
    mutated = copy.deepcopy(dict(pack))
    cut = _parse_date(decision_day)
    if cut is None:
        raise ValueError(f"decision_day_invalid:{decision_day!r}")
    bars_raw = _bars_mapping(pack)
    if not bars_raw:
        return mutated, 0
    mutated_count = 0
    new_bars_by_symbol: dict[str, Any] = {}
    for symbol, raw_bars in bars_raw.items():
        bars: list[dict[str, Any]] = []
        for raw_bar in raw_bars if isinstance(raw_bars, Sequence) else []:
            if not isinstance(raw_bar, Mapping):
                continue
            bar = dict(raw_bar)
            bar_day = _parse_date(_bar_day(bar))
            if bar_day is not None and bar_day > cut:
                last_close = _finite_positive(bar.get("close"), 100.0)
                last_volume = _finite_positive(bar.get("volume"), 1_000.0)
                new_close = round(last_close * 50.0, 6)
                new_volume = round(last_volume * 50.0, 6)
                bar["open"] = new_close
                bar["high"] = new_close
                bar["low"] = new_close
                bar["close"] = new_close
                bar["volume"] = new_volume
                mutated_count += 1
            bars.append(bar)
        new_bars_by_symbol[str(symbol)] = bars
    if mutated_count == 0 and new_bars_by_symbol:
        # Sin barras posteriores a D en el pack: se añade una sonda futura.
        probe_day = (cut + timedelta(days=1)).isoformat()
        first_symbol = next(iter(new_bars_by_symbol))
        bars = new_bars_by_symbol[first_symbol]
        last_close = 100.0
        last_volume = 1_000.0
        for bar in bars:
            if isinstance(bar, Mapping):
                last_close = _finite_positive(bar.get("close"), last_close)
                last_volume = _finite_positive(bar.get("volume"), last_volume)
        bars.append(
            _synthetic_bar(
                probe_day,
                round(last_close * 50.0, 6),
                round(last_volume * 50.0, 6),
            )
        )
        mutated_count += 1
    mutated["barsBySymbol"] = new_bars_by_symbol
    return mutated, mutated_count


def _normalize_universe(raw: Any) -> list[str]:
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Sequence):
        return []
    out: list[str] = []
    for item in raw:
        text = str(item or "").strip().upper()
        if text:
            out.append(text)
    return out


def _normalize_value_symbol(raw: Any) -> str:
    return str(raw or "").strip().upper()


def _day_text(raw: Any) -> str:
    return str(raw or "").strip()[:10]


def _observed(issues: Sequence[str], ok_text: str = "sin incidencias") -> str:
    if not issues:
        return ok_text
    head = "; ".join(issues[:10])
    if len(issues) > 10:
        head += f" (+{len(issues) - 10})"
    return head[:600]


def static_causality_checks(
    result: Mapping[str, Any],
    payload: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Checks estáticos de causalidad sobre la curva y el resultado de un run."""
    result_map = _as_mapping(result)
    inputs = _as_mapping(result_map.get("inputs"))
    payload_map = _as_mapping(payload)

    window_issues: list[str] = []
    fill_issues: list[str] = []
    frozen_issues: list[str] = []
    consistency_issues: list[str] = []

    t0_text = _day_text(inputs.get("t0") or payload_map.get("t0"))
    t1_text = _day_text(inputs.get("t1") or payload_map.get("t1"))
    t0_date = _parse_date(t0_text)
    t1_date = _parse_date(t1_text)
    if t0_date is None:
        window_issues.append(f"t0_invalid:{t0_text or '<empty>'}")
    if t1_date is None:
        window_issues.append(f"t1_invalid:{t1_text or '<empty>'}")
    if t0_date is not None and t1_date is not None and t0_date > t1_date:
        window_issues.append(f"window_inverted:{t0_text}>{t1_text}")

    raw_curve = result_map.get("dailyCurve")
    curve = (
        [row for row in raw_curve if isinstance(row, Mapping)]
        if isinstance(raw_curve, Sequence) and not isinstance(raw_curve, (str, bytes))
        else []
    )
    days: list[str] = []
    if not curve:
        window_issues.append("daily_curve_empty")
    for row in curve:
        day_text = _day_text(row.get("day"))
        day_date = _parse_date(day_text)
        if day_date is None:
            window_issues.append(f"curve_day_invalid:{day_text or '<empty>'}")
            continue
        if t0_date is not None and day_date < t0_date:
            window_issues.append(f"curve_day_before_t0:{day_text}")
        if t1_date is not None and day_date > t1_date:
            window_issues.append(f"curve_day_after_t1:{day_text}")
        if days and day_text <= days[-1]:
            window_issues.append(f"curve_day_not_increasing:{day_text}")
        days.append(day_text)

    used = result_map.get("usedTradingDays")
    used_int = _as_int(used)
    if used_int is None or used_int != len(curve):
        window_issues.append(f"used_trading_days_mismatch:{used}:{len(curve)}")
    metrics = result_map.get("metrics")
    if isinstance(metrics, Mapping) and metrics.get("tradingDays") is not None:
        metrics_days = _as_int(metrics.get("tradingDays"))
        if metrics_days is None:
            metrics_days = -1
        if metrics_days != len(curve):
            window_issues.append(f"metrics_trading_days_mismatch:{metrics.get('tradingDays')}:{len(curve)}")

    # decisionDay < fill day (y día de decisión = sesión previa de la curva).
    day_index = {day: index for index, day in enumerate(days)}
    for index, row in enumerate(curve):
        day_text = _day_text(row.get("day"))
        fills = row.get("fills")
        if isinstance(fills, Sequence) and not isinstance(fills, (str, bytes)):
            for fill in fills:
                if not isinstance(fill, Mapping):
                    continue
                symbol = str(fill.get("symbol") or "").strip()
                decision_day = _day_text(fill.get("decisionDay"))
                if not decision_day:
                    fill_issues.append(f"fill_missing_decision_day:{day_text}:{symbol or '?'}")
                    continue
                if decision_day >= day_text:
                    fill_issues.append(
                        f"decision_day_not_before_fill_day:{symbol}:{decision_day}>={day_text}"
                    )
                    continue
                if decision_day not in day_index or day_index[decision_day] >= index:
                    fill_issues.append(
                        f"decision_day_not_prior_curve_day:{symbol}:{decision_day}:{day_text}"
                    )
                    continue
                expected_previous = days[index - 1] if index > 0 else None
                if decision_day != expected_previous:
                    fill_issues.append(
                        f"decision_day_not_previous_session:{symbol}:{decision_day}:{day_text}"
                    )
        queued = row.get("queuedFills")
        if isinstance(queued, Sequence) and not isinstance(queued, (str, bytes)):
            for entry in queued:
                if not isinstance(entry, Mapping):
                    continue
                symbol = str(entry.get("symbol") or "").strip()
                decision_day = _day_text(entry.get("decisionDay"))
                fill_day = _day_text(entry.get("fillDay"))
                if decision_day != day_text:
                    fill_issues.append(
                        f"queued_decision_day_mismatch:{symbol}:{decision_day}:{day_text}"
                    )
                if fill_day:
                    if fill_day <= day_text:
                        fill_issues.append(
                            f"queued_fill_day_not_after_decision:{symbol}:{fill_day}<={day_text}"
                        )
                    elif fill_day not in day_index:
                        fill_issues.append(
                            f"queued_fill_day_outside_curve:{symbol}:{fill_day}"
                        )
                elif index != len(curve) - 1:
                    fill_issues.append(f"queued_fill_day_missing:{symbol}:{day_text}")

    # Contexto congelado: asOf <= t0.
    if t0_date is None:
        frozen_issues.append("t0_invalid")
    binding = result_map.get("bindingContext")
    if not isinstance(binding, Mapping) or not binding:
        frozen_issues.append("binding_context_missing")
        binding_map: dict[str, Mapping[str, Any]] = {}
    else:
        binding_map = {
            str(key).strip().upper(): value
            for key, value in binding.items()
            if isinstance(value, Mapping)
        }
        if len(binding_map) != len(binding):
            frozen_issues.append("binding_context_invalid_entry")
    universe = _normalize_universe(inputs.get("universe") or result_map.get("universe"))
    if not universe:
        frozen_issues.append("universe_missing")
    if t0_date is not None:
        for symbol in universe:
            context = binding_map.get(symbol)
            if context is None:
                frozen_issues.append(f"binding_missing:{symbol}")
                continue
            sector_as_of = _parse_date(context.get("sectorAsOf"))
            liquidity_as_of = _parse_date(context.get("liquidityAsOf"))
            if sector_as_of is None:
                frozen_issues.append(f"sector_as_of_missing:{symbol}")
            elif sector_as_of > t0_date:
                frozen_issues.append(f"sector_as_of_after_t0:{symbol}")
            if liquidity_as_of is None:
                frozen_issues.append(f"liquidity_as_of_missing:{symbol}")
            elif liquidity_as_of > t0_date:
                frozen_issues.append(f"liquidity_as_of_after_t0:{symbol}")
        identity = result_map.get("strategyIdentity")
        if isinstance(identity, Mapping):
            identity_as_of = _parse_date(identity.get("asOf"))
            if identity_as_of is not None and identity_as_of > t0_date:
                frozen_issues.append(f"strategy_identity_as_of_after_t0:{identity.get('asOf')}")

    # Payload vs result (inputs congelados en el run).
    payload_present = bool(payload_map)
    if not payload_present:
        consistency_status = "NOT_RUN"
        consistency_issues = []
    else:
        consistency_status = "PASS"
        result_t0 = _parse_date(inputs.get("t0"))
        result_t1 = _parse_date(inputs.get("t1"))
        payload_t0 = _parse_date(payload_map.get("t0"))
        payload_t1 = _parse_date(payload_map.get("t1"))
        if payload_t0 is not None and result_t0 is not None and payload_t0 != result_t0:
            consistency_issues.append(f"t0_mismatch:{payload_t0}>{result_t0}")
        if payload_t1 is not None and result_t1 is not None and payload_t1 != result_t1:
            consistency_issues.append(f"t1_mismatch:{payload_t1}>{result_t1}")
        payload_universe = _normalize_universe(payload_map.get("universe"))
        result_universe = _normalize_universe(inputs.get("universe") or result_map.get("universe"))
        if payload_universe and result_universe and payload_universe != result_universe:
            consistency_issues.append("universe_mismatch")
        payload_value_symbol = _normalize_value_symbol(payload_map.get("valueSymbol"))
        result_value_symbol = _normalize_value_symbol(result_map.get("valueSymbol"))
        if payload_value_symbol != result_value_symbol:
            consistency_issues.append(
                f"value_symbol_mismatch:{payload_value_symbol or '-'}>{result_value_symbol or '-'}"
            )
        payload_mode = str(payload_map.get("mode") or "A").strip().upper() or "A"
        result_mode = str(inputs.get("mode") or "A").strip().upper() or "A"
        if payload_mode != result_mode:
            consistency_issues.append(f"mode_mismatch:{payload_mode}>{result_mode}")
        if consistency_issues:
            consistency_status = "FAIL"

    return [
        make_check(
            "G0-CAUS-02",
            "PASS" if not window_issues else "FAIL",
            expected="curva dentro de [t0,t1], creciente y usedTradingDays == len(dailyCurve)",
            observed=_observed(window_issues),
            evidence={
                "t0": t0_text or None,
                "t1": t1_text or None,
                "curveDays": len(days),
                "usedTradingDays": used,
                "issues": sorted(set(window_issues)),
            },
        ),
        make_check(
            "G0-CAUS-03",
            "PASS" if not fill_issues else "FAIL",
            expected="decisionDay siempre anterior al día de fill y sesión previa de la curva",
            observed=_observed(fill_issues),
            evidence={"issues": sorted(set(fill_issues))},
        ),
        make_check(
            "G0-CAUS-04",
            "PASS" if not frozen_issues else "FAIL",
            expected="sectorAsOf y liquidityAsOf congelados <= t0",
            observed=_observed(frozen_issues),
            evidence={
                "universe": universe,
                "issues": sorted(set(frozen_issues)),
            },
        ),
        make_check(
            "G0-CAUS-05",
            consistency_status,
            expected="payload y result comparten t0/t1/universo/valueSymbol/modo",
            observed=(
                "payload_ausente"
                if consistency_status == "NOT_RUN"
                else _observed(consistency_issues)
            ),
            evidence={"issues": sorted(set(consistency_issues))},
            reason="payload_ausente" if consistency_status == "NOT_RUN" else None,
        ),
    ]


def _frozen_from_result(result: Mapping[str, Any] | None) -> dict[str, Any]:
    if not isinstance(result, Mapping):
        return {}
    inputs = _as_mapping(result.get("inputs"))
    return {
        "mode": inputs.get("mode"),
        "strategyIdentity": result.get("strategyIdentity"),
        "policyIdentity": result.get("policyIdentity"),
        "bindingContextDigest": result.get("bindingContextDigest"),
    }


def _pit_from_result(result: Mapping[str, Any] | None) -> dict[str, Any]:
    if not isinstance(result, Mapping):
        return {}
    binding_raw = result.get("bindingContext")
    binding = binding_raw if isinstance(binding_raw, Mapping) else {}
    sector_sources: set[str] = set()
    liquidity: dict[str, Any] = {}
    currencies: set[str] = set()
    for symbol in sorted(binding, key=str):
        context = binding[symbol]
        if not isinstance(context, Mapping):
            continue
        source = context.get("sectorSource")
        if source:
            sector_sources.add(str(source))
        currency = context.get("currency")
        if isinstance(currency, str) and currency.strip():
            currencies.add(currency.strip().upper())
        liquidity[str(symbol)] = {
            "liquidityNotional": context.get("liquidityNotional"),
            "liquidityAsOf": context.get("liquidityAsOf"),
            "liquiditySessions": context.get("liquiditySessions"),
            "liquidityBasis": context.get("liquidityBasis"),
            "liquidityCurrency": context.get("liquidityCurrency"),
        }
    declared_gaps = result.get("declaredGaps")
    gaps = (
        [str(gap) for gap in declared_gaps]
        if isinstance(declared_gaps, Sequence) and not isinstance(declared_gaps, (str, bytes))
        else []
    )
    ordered_currencies = sorted(currencies)
    return {
        "barsSource": result.get("barsSource"),
        "sectorSources": sorted(sector_sources),
        "liquidity": liquidity,
        "currency": (
            ordered_currencies[0]
            if len(ordered_currencies) == 1
            else (ordered_currencies or None)
        ),
        "gaps": gaps,
    }


def _diff_top_keys(left: Mapping[str, Any], right: Mapping[str, Any]) -> list[str]:
    keys = sorted(set(left) | set(right), key=str)
    out: list[str] = []
    for key in keys:
        left_value = left.get(key, "<missing>")
        right_value = right.get(key, "<missing>")
        if _canonical(left_value) != _canonical(right_value):
            out.append(str(key))
    return out


def _pack_bars_by_symbol(pack: Mapping[str, Any]) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = {}
    raw = _bars_mapping(pack)
    for symbol, bars in raw.items():
        out[str(symbol).strip().upper()] = (
            list(bars) if isinstance(bars, Sequence) and not isinstance(bars, (str, bytes)) else []
        )
    return out


def _binding_context_from_pack(pack: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    raw = pack.get("bindingContext")
    if not isinstance(raw, Mapping):
        return {}
    out: dict[str, Mapping[str, Any]] = {}
    for key, value in raw.items():
        if isinstance(value, Mapping):
            out[str(key).strip().upper()] = value
    return out


def _liquidity_invariance_checks(
    *,
    t0_text: str,
    bars_by_symbol: Mapping[str, Sequence[Any]],
    currency_by_symbol: Mapping[str, str | None] | None,
) -> list[dict[str, Any]]:
    issues: list[str] = []
    t0_date = _parse_date(t0_text)
    if not bars_by_symbol:
        issues.append("universe_empty")
    elif t0_date is None:
        issues.append(f"t0_invalid:{t0_text or '<empty>'}")
    else:
        probe_day = (t0_date + timedelta(days=1)).isoformat()
        probe = _synthetic_bar(probe_day, 1_000_000.0, 1_000_000.0)
        currencies = currency_by_symbol or {}
        for symbol in sorted(bars_by_symbol, key=str):
            bars = list(bars_by_symbol[symbol] or [])
            currency = currencies.get(str(symbol).strip().upper())
            base = compute_ohlcv_liquidity_context(
                bars,
                as_of=t0_text,
                currency=currency,
            )
            mutated = compute_ohlcv_liquidity_context(
                [*bars, probe],
                as_of=t0_text,
                currency=currency,
            )
            if _canonical(base) != _canonical(mutated):
                issues.append(f"future_bar_changed_liquidity:{symbol}")
            if base is not None:
                base_date = _parse_date(base.get("liquidityAsOf"))
                if base_date is None or base_date > t0_date:
                    issues.append(f"liquidity_as_of_after_t0:{symbol}")
    return [
        make_check(
            "G0-PIT-07",
            "PASS" if not issues else "FAIL",
            expected="barras futuras no alteran la liquidez ADV20 <= t0",
            observed=_observed(issues),
            evidence={
                "probeDay": (
                    (t0_date + timedelta(days=1)).isoformat() if t0_date else None
                ),
                "symbols": len(bars_by_symbol),
                "issues": sorted(set(issues)),
            },
        )
    ]


def _selection_as_of_map(selection: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for key, value in selection.items():
        if isinstance(value, Mapping):
            as_of = str(value.get("asOf") or value.get("as_of") or "")
            sector = str(value.get("sector") or "")
            source = str(value.get("source") or "")
        else:
            as_of = str(getattr(value, "as_of", "") or "")
            sector = str(getattr(value, "sector", "") or "")
            source = str(getattr(value, "source", "") or "")
        out[str(key)] = {"asOf": as_of[:10], "sector": sector, "source": source}
    return out


def _sector_invariance_check(
    *,
    t0_text: str,
    sector_rows: Sequence[Sequence[Any]] | None,
    sector_selector: Callable[..., Mapping[str, Any]] | None,
    universe: Sequence[str] | None = None,
) -> dict[str, Any]:
    if sector_selector is None:
        return make_check(
            "G0-PIT-02",
            "NOT_RUN",
            expected="observaciones futuras de sector no alteran la selección <= t0",
            observed="no ejecutado",
            evidence={},
            reason="selector_sector_no_disponible",
        )
    if sector_rows is None:
        return make_check(
            "G0-PIT-02",
            "NOT_RUN",
            expected="observaciones futuras de sector no alteran la selección <= t0",
            observed="no ejecutado",
            evidence={},
            reason="sin_datos_sector",
        )
    t0_date = _parse_date(t0_text)
    if t0_date is None:
        return make_check(
            "G0-PIT-02",
            "FAIL",
            expected="observaciones futuras de sector no alteran la selección <= t0",
            observed=f"t0_invalid:{t0_text or '<empty>'}",
            evidence={},
        )
    baseline_rows = [tuple(row) for row in sector_rows]
    if not baseline_rows:
        return make_check(
            "G0-PIT-02",
            "NOT_RUN",
            expected="observaciones futuras de sector no alteran la selección <= t0",
            observed="sin observaciones sectoriales que mutar",
            evidence={"historyRows": 0, "selectedInstruments": 0},
            reason="sin_observaciones_sector",
        )
    probe_instrument = (
        str(baseline_rows[0][0])
        if baseline_rows
        else (
            str(universe[0])
            if universe and len(universe) > 0
            else "__future_probe__"
        )
    )
    future_date = (t0_date + timedelta(days=30)).isoformat()
    probe_row = (
        probe_instrument,
        future_date,
        "future_probe_sector",
        "audit_future_probe",
        "audit:future-probe",
        "probe-1",
        f"{future_date}T00:00:00+00:00",
    )
    issues: list[str] = []
    try:
        baseline_selection = sector_selector(baseline_rows, as_of=t0_text)
        mutated_selection = sector_selector([*baseline_rows, probe_row], as_of=t0_text)
    except Exception as exc:  # noqa: BLE001 — el fallo del selector invalida el check
        return make_check(
            "G0-PIT-02",
            "FAIL",
            expected="observaciones futuras de sector no alteran la selección <= t0",
            observed=f"selector_error:{type(exc).__name__}",
            evidence={"error": str(exc)},
        )
    baseline_map = _selection_as_of_map(baseline_selection)
    mutated_map = _selection_as_of_map(mutated_selection)
    if baseline_map != mutated_map:
        issues.append("future_observation_changed_sector_selection")
    for iid, entry in baseline_map.items():
        selected_date = _parse_date(entry.get("asOf"))
        if selected_date is not None and selected_date > t0_date:
            issues.append(f"selected_sector_after_t0:{iid}")
    return make_check(
        "G0-PIT-02",
        "PASS" if not issues else "FAIL",
        expected="observaciones futuras de sector no alteran la selección <= t0",
        observed=_observed(issues),
        evidence={
            "historyRows": len(baseline_rows),
            "selectedInstruments": len(baseline_map),
            "futureProbeInstrumentId": probe_instrument,
            "futureProbeAsOf": future_date,
            "issues": sorted(set(issues)),
        },
    )


def build_pack_causality_report(
    pack: Mapping[str, Any],
    *,
    decision_day: str | None = None,
    sector_selector: Callable[..., Mapping[str, Any]] | None = None,
    code: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Ejecuta el pack baseline y mutado en memoria y emite el informe de causalidad."""
    valid_pack = pack if isinstance(pack, Mapping) else {}
    t0_text = _day_text(valid_pack.get("t0"))
    t1_text = _day_text(valid_pack.get("t1"))
    universe = _normalize_universe(valid_pack.get("universe"))
    mode = str(valid_pack.get("mode") or "A").strip().upper() or "A"
    inputs_summary = {
        "t0": t0_text or None,
        "t1": t1_text or None,
        "universe": universe,
        "mode": mode,
        "decisionDay": _day_text(decision_day) or None,
    }

    def _not_run_static(reason: str) -> list[dict[str, Any]]:
        return [
            make_check(
                check_id,
                "NOT_RUN",
                expected=expected,
                observed="no ejecutado",
                reason=reason,
            )
            for check_id, expected in (
                ("G0-CAUS-02", "curva dentro de [t0,t1] y usedTradingDays consistente"),
                ("G0-CAUS-03", "decisionDay anterior al fill"),
                ("G0-CAUS-04", "sectorAsOf/liquidityAsOf <= t0"),
                ("G0-CAUS-05", "payload y result consistentes"),
            )
        ]

    # El pack hermético de auditoría puede no declarar manifiesto de calendario:
    # se usa el modo legacy de forma explícita solo en este arnés de compatibilidad;
    # el motor de producción sigue fallando cerrado sin manifiesto.
    def _execute_pack(pack_to_run: Mapping[str, Any]) -> dict[str, Any]:
        return execute_sim_walk_pack(pack_to_run, allow_legacy_calendar=True)

    try:
        baseline = _execute_pack(valid_pack)
    except Exception as exc:  # noqa: BLE001 — se reporta como FAIL de auditoría
        error = f"{type(exc).__name__}: {exc}"
        error_checks = [
            make_check(
                "G0-PIT-09",
                "FAIL",
                expected="el pack baseline se ejecuta y es invariante al futuro",
                observed=f"baseline_error:{type(exc).__name__}",
                evidence={"error": error},
            ),
            make_check(
                "G0-CAUS-01",
                "NOT_RUN",
                expected="prefijo de curva <= D invariante",
                observed="no ejecutado",
                reason="baseline_error",
            ),
            *_not_run_static("baseline_error"),
        ]
        return build_audit_report(
            audit="causality",
            checks=error_checks,
            code=code,
            inputs=inputs_summary,
            issues=[f"baseline_error:{error}"],
        )

    checks: list[dict[str, Any]] = []
    pit_bars = _pack_bars_by_symbol(valid_pack)
    horizon_date: date | None = _parse_date(t1_text)
    for bars in pit_bars.values():
        for bar in bars:
            bar_day = _parse_date(_bar_day(bar))
            if bar_day is not None and (horizon_date is None or bar_day > horizon_date):
                horizon_date = bar_day
    horizon_text = (horizon_date or date.min).isoformat()

    # G0-PIT-09: mutación/añadido de barras posteriores al horizonte t1.
    full_issues: list[str] = []
    try:
        mutated_after_t1 = append_future_bars(valid_pack, after_day=horizon_text)
        mutated_result = _execute_pack(mutated_after_t1)
    except Exception as exc:  # noqa: BLE001
        mutated_result = None
        full_issues.append(f"mutated_error:{type(exc).__name__}:{exc}")
    diff_keys: list[str] = []
    if mutated_result is not None:
        diff_keys = _diff_top_keys(baseline, mutated_result)
        if diff_keys:
            full_issues.append(f"result_changed:{','.join(diff_keys)}")
    checks.append(
        make_check(
            "G0-PIT-09",
            "PASS" if not full_issues else "FAIL",
            expected="resultado completo idéntico al añadir/mutar barras posteriores a t1",
            observed=_observed(full_issues),
            evidence={
                "horizon": horizon_text,
                "baselineInputHash": baseline.get("inputHash"),
                "mutatedInputHash": (
                    mutated_result.get("inputHash") if mutated_result is not None else None
                ),
                "differingTopLevelKeys": diff_keys,
                "issues": sorted(set(full_issues)),
            },
        )
    )

    # G0-CAUS-01: prefijo <= D invariante al mutar barras posteriores a D.
    raw_curve = baseline.get("dailyCurve")
    curve_days = [
        _day_text(row.get("day"))
        for row in (raw_curve if isinstance(raw_curve, Sequence) else [])
        if isinstance(row, Mapping) and _day_text(row.get("day"))
    ]
    if decision_day is not None:
        chosen_day = _day_text(decision_day)
    elif len(curve_days) >= 2:
        chosen_day = curve_days[len(curve_days) // 2]
    else:
        chosen_day = None
    if not curve_days:
        checks.append(
            make_check(
                "G0-CAUS-01",
                "NOT_RUN",
                expected="prefijo de curva <= D idéntico tras mutar barras posteriores a D",
                observed="no ejecutado",
                evidence={"curveDays": 0},
                reason="curva_vacia",
            )
        )
    elif chosen_day is None:
        checks.append(
            make_check(
                "G0-CAUS-01",
                "NOT_RUN",
                expected="prefijo de curva <= D idéntico tras mutar barras posteriores a D",
                observed="no ejecutado",
                evidence={"curveDays": len(curve_days)},
                reason="curva_insuficiente_para_prefijo",
            )
        )
    elif chosen_day not in curve_days:
        checks.append(
            make_check(
                "G0-CAUS-01",
                "FAIL",
                expected="prefijo de curva <= D idéntico tras mutar barras posteriores a D",
                observed=f"decision_day_not_in_curve:{chosen_day}",
                evidence={"decisionDay": chosen_day, "curveDays": len(curve_days)},
            )
        )
    else:
        prefix_issues: list[str] = []
        mutated_count = 0
        try:
            mutated_after_d, mutated_count = mutate_bars_after_day(
                valid_pack, decision_day=chosen_day
            )
            mutated_d_result = _execute_pack(mutated_after_d)
        except Exception as exc:  # noqa: BLE001
            mutated_d_result = None
            prefix_issues.append(f"mutated_error:{type(exc).__name__}:{exc}")
        prefix_length = 0
        full_curve_changed = None
        if mutated_d_result is not None:
            baseline_curve = [
                row
                for row in (baseline.get("dailyCurve") or [])
                if isinstance(row, Mapping)
            ]
            mutated_curve = [
                row
                for row in (mutated_d_result.get("dailyCurve") or [])
                if isinstance(row, Mapping)
            ]
            baseline_prefix = [
                row for row in baseline_curve if _day_text(row.get("day")) <= chosen_day
            ]
            mutated_prefix = [
                row for row in mutated_curve if _day_text(row.get("day")) <= chosen_day
            ]
            prefix_length = len(baseline_prefix)
            if _canonical(baseline_prefix) != _canonical(mutated_prefix):
                prefix_issues.append("prefix_changed")
            full_curve_changed = _canonical(baseline_curve) != _canonical(mutated_curve)
            if prefix_length == 0:
                prefix_issues.append("prefix_empty")
        checks.append(
            make_check(
                "G0-CAUS-01",
                "PASS" if not prefix_issues else "FAIL",
                expected="prefijo de curva <= D idéntico tras mutar barras posteriores a D",
                observed=_observed(prefix_issues),
                evidence={
                    "decisionDay": chosen_day,
                    "prefixDays": prefix_length,
                    "mutatedBars": mutated_count,
                    "fullCurveChanged": full_curve_changed,
                    "issues": sorted(set(prefix_issues)),
                },
            )
        )

    checks.extend(static_causality_checks(baseline, payload=valid_pack))

    # Helpers PIT: liquidez y sector.
    currencies: dict[str, str | None] = {}
    for symbol, context in _binding_context_from_pack(valid_pack).items():
        raw_currency = context.get("currency") or context.get("liquidityCurrency")
        currencies[symbol] = (
            str(raw_currency).strip().upper()
            if isinstance(raw_currency, str) and raw_currency.strip()
            else None
        )
    checks.extend(
        _liquidity_invariance_checks(
            t0_text=t0_text,
            bars_by_symbol=pit_bars,
            currency_by_symbol=currencies,
        )
    )
    if sector_selector is not None:
        binding_context = _binding_context_from_pack(valid_pack)
        sector_rows: list[tuple[Any, ...]] = []
        for symbol in sorted(binding_context):
            context = binding_context[symbol]
            sector = str(context.get("sector") or "").strip()
            as_of = _day_text(context.get("sectorAsOf"))
            if not sector or not as_of:
                continue
            retrieved = f"{as_of}T00:00:00+00:00"
            sector_rows.append(
                (
                    symbol,
                    as_of,
                    sector,
                    str(context.get("sectorSource") or "binding_context"),
                    "binding_context_digest",
                    "frozen",
                    retrieved,
                )
            )
        checks.append(
            _sector_invariance_check(
                t0_text=t0_text,
                sector_rows=sector_rows,
                sector_selector=sector_selector,
                universe=universe,
            )
        )

    return build_audit_report(
        audit="causality",
        checks=checks,
        code=code,
        inputs=inputs_summary,
        frozen=_frozen_from_result(baseline),
        pit=_pit_from_result(baseline),
        issues=sorted(
            {
                f"{check['id']}: {check['observed']}"
                for check in checks
                if check["status"] == "FAIL"
            }
        ),
    )


def build_db_causality_report(
    *,
    run_id: str | None = None,
    run_present: bool = False,
    result: Mapping[str, Any] | None = None,
    payload: Mapping[str, Any] | None = None,
    t0: str | None = None,
    universe: Sequence[str] | None = None,
    universe_mode: str | None = None,
    universe_source: str | None = None,
    bars_by_symbol: Mapping[str, Sequence[Any]] | None = None,
    currency_by_symbol: Mapping[str, str | None] | None = None,
    sector_rows: Sequence[Sequence[Any]] | None = None,
    sector_selector: Callable[..., Mapping[str, Any]] | None = None,
    identity_error: str | None = None,
    code: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Auditoría de causalidad en modo BD (sin pack: invariancia motor NOT_RUN)."""
    checks: list[dict[str, Any]] = []
    t0_text = _day_text(t0)

    if identity_error or universe is not None:
        checks.append(
            make_check(
                "G0-PIT-10",
                "FAIL" if identity_error else "PASS",
                expected="resolución canónica única del universo",
                observed=identity_error or "resuelto",
                evidence={"universe": list(universe or [])},
            )
        )

    # Checks estáticos del run.
    if run_id is not None:
        if not run_present:
            checks.append(
                make_check(
                    "G0-CAUS-02",
                    "FAIL",
                    expected="run existente con resultado para auditar",
                    observed=f"run_missing:{run_id}",
                    evidence={"runId": run_id},
                )
            )
            for check_id, expected in (
                ("G0-CAUS-03", "decisionDay anterior al fill"),
                ("G0-CAUS-04", "sectorAsOf/liquidityAsOf <= t0"),
                ("G0-CAUS-05", "payload y result consistentes"),
            ):
                checks.append(
                    make_check(
                        check_id,
                        "NOT_RUN",
                        expected=expected,
                        observed="no ejecutado",
                        reason="run_missing",
                    )
                )
        elif not isinstance(result, Mapping) or not result:
            checks.append(
                make_check(
                    "G0-CAUS-02",
                    "FAIL",
                    expected="run con resultado no vacío",
                    observed="result_vacio",
                    evidence={"runId": run_id},
                )
            )
            for check_id, expected in (
                ("G0-CAUS-03", "decisionDay anterior al fill"),
                ("G0-CAUS-04", "sectorAsOf/liquidityAsOf <= t0"),
                ("G0-CAUS-05", "payload y result consistentes"),
            ):
                checks.append(
                    make_check(
                        check_id,
                        "NOT_RUN",
                        expected=expected,
                        observed="no ejecutado",
                        reason="result_vacio",
                    )
                )
        else:
            checks.extend(
                static_causality_checks(
                    result,
                    payload=payload if isinstance(payload, Mapping) and payload else None,
                )
            )
    else:
        for check_id, expected in (
            ("G0-CAUS-02", "curva dentro de [t0,t1] y usedTradingDays consistente"),
            ("G0-CAUS-03", "decisionDay anterior al fill"),
            ("G0-CAUS-04", "sectorAsOf/liquidityAsOf <= t0"),
            ("G0-CAUS-05", "payload y result consistentes"),
        ):
            checks.append(
                make_check(
                    check_id,
                    "NOT_RUN",
                    expected=expected,
                    observed="no ejecutado",
                    reason="sin_run_id",
                )
            )

    # Invariancia del motor: solo ejecutable con --pack.
    checks.append(
        make_check(
            "G0-PIT-09",
            "NOT_RUN",
            expected="resultado completo idéntico al mutar barras futuras",
            observed="no ejecutado",
            evidence={"engineInvarianceExecuted": False},
            reason="pack_no_proporcionado: usar --pack para ejecutar invariancia del motor",
        )
    )

    # Invariancia de liquidez.
    if identity_error:
        checks.append(
            make_check(
                "G0-PIT-07",
                "FAIL",
                expected="barras futuras no alteran la liquidez ADV20 <= t0",
                observed=identity_error,
                evidence={},
            )
        )
    elif bars_by_symbol is None:
        checks.append(
            make_check(
                "G0-PIT-07",
                "NOT_RUN",
                expected="barras futuras no alteran la liquidez ADV20 <= t0",
                observed="no ejecutado",
                reason="sin_datos_barras",
            )
        )
    else:
        checks.extend(
            _liquidity_invariance_checks(
                t0_text=t0_text,
                bars_by_symbol=bars_by_symbol,
                currency_by_symbol=currency_by_symbol,
            )
        )

    # Invariancia de la selección PIT de sector.
    if identity_error:
        checks.append(
            make_check(
                "G0-PIT-02",
                "FAIL",
                expected="observaciones futuras de sector no alteran la selección <= t0",
                observed=identity_error,
                evidence={},
            )
        )
    else:
        checks.append(
            _sector_invariance_check(
                t0_text=t0_text,
                sector_rows=sector_rows,
                sector_selector=sector_selector,
                universe=universe,
            )
        )

    result_map = result if isinstance(result, Mapping) else None
    issues = sorted(
        {
            f"{check['id']}: {check['observed']}"
            for check in checks
            if check["status"] == "FAIL"
        }
    )
    return build_audit_report(
        audit="causality",
        checks=checks,
        run_id=run_id,
        code=code,
        inputs={
            "t0": t0_text or None,
            "universe": list(universe or []),
            "universeMode": universe_mode,
            "universeSource": universe_source,
        },
        frozen=_frozen_from_result(result_map),
        pit=_pit_from_result(result_map),
        issues=issues,
    )

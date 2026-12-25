"""Auditoría PIT de integridad (lógica pura) — Gate 0 Sim Walk.

Reutiliza el preflight PIT y añade comprobaciones de solo lectura sobre el
historial de observaciones de sector, procedencia, fuentes prohibidas/backdating,
conflictos mismo día, ADV20, invariancia de OHLCV futuro, divisas e identidad.

Los estados siguen el contrato común: cualquier hueco obligatorio del preflight
produce ``FAIL`` en el check correspondiente (nunca ``INCONCLUSIVE``).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from typing import Any

from bolsa_application.dia_d_sim_audit import build_audit_report, make_check
from bolsa_application.dia_d_sim_pit_preflight import (
    PitPreflightInstrument,
    build_pit_preflight_report,
)
from bolsa_application.dia_d_sim_runs import compute_ohlcv_liquidity_context

__all__ = [
    "FORBIDDEN_SECTOR_SOURCES",
    "build_pit_integrity_report",
    "is_forbidden_sector_source",
]

FORBIDDEN_SECTOR_SOURCES = frozenset(
    {
        "instruments.sector",
        "instruments_sector",
        "instruments_current",
        "instruments.current",
        "catalog.sector",
        "catalog",
        "catalog_current",
        "catalog_current_sector",
        "current_catalog",
        "current_catalog_sector",
        "instrument_current_sector",
    }
)

_MIN_LIQUIDITY_SESSIONS = 20
_FUTURE_PROBE_REASON = "synthetic_future_probe"


def is_forbidden_sector_source(source: object) -> bool:
    """True si ``source`` equivale al catálogo actual (sector disfrazado de histórico)."""
    text = str(source or "").strip().lower()
    if not text:
        return False
    if text in FORBIDDEN_SECTOR_SOURCES:
        return True
    return text.startswith("instruments.sector")


def _parse_date(raw: object) -> date | None:
    text = str(raw or "").strip()[:10]
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _parse_datetime_day(raw: object) -> date | None:
    text = str(raw or "").strip()
    if not text:
        return None
    candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return _parse_date(text)
    return parsed.date()


def _pick(row: Mapping[str, Any], *keys: str) -> str:
    for key in keys:
        if key in row and row[key] is not None:
            return str(row[key]).strip()
    return ""


def _observation_fields(row: Mapping[str, Any]) -> dict[str, str]:
    return {
        "instrumentId": _pick(row, "instrumentId", "instrument_id"),
        "asOf": _pick(row, "asOf", "as_of")[:10],
        "sector": _pick(row, "sector"),
        "source": _pick(row, "source"),
        "sourceReference": _pick(row, "sourceReference", "source_reference"),
        "sourceVersion": _pick(row, "sourceVersion", "source_version"),
        "retrievedAt": _pick(row, "retrievedAt", "retrieved_at"),
    }


def _issue(issues: list[str], text: str) -> None:
    issues.append(text)


def _observed(issues: Sequence[str], ok_text: str = "sin incidencias") -> str:
    if not issues:
        return ok_text
    head = "; ".join(issues[:10])
    if len(issues) > 10:
        head += f" (+{len(issues) - 10})"
    return head[:600]


def _status(issues: Sequence[str]) -> str:
    return "PASS" if not issues else "FAIL"


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _bar_day(bar: Any) -> str:
    raw = bar.get("timestamp") if isinstance(bar, Mapping) else getattr(bar, "timestamp", None)
    return str(raw or "").strip()[:10]


def _synthetic_future_bar(t0_date: date) -> dict[str, Any]:
    day = (t0_date + timedelta(days=1)).isoformat()
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": 1_000_000.0,
        "high": 1_000_000.0,
        "low": 1_000_000.0,
        "close": 1_000_000.0,
        "volume": 1_000_000.0,
    }


def _selected_lookup(
    observations_as_of: Mapping[str, Mapping[str, Any]],
    instrument: PitPreflightInstrument,
) -> dict[str, str] | None:
    raw = observations_as_of.get(instrument.instrument_id)
    if raw is None:
        raw = observations_as_of.get(str(instrument.key or "").strip().upper())
    if not isinstance(raw, Mapping):
        return None
    return _observation_fields(raw)


def build_pit_integrity_report(
    *,
    t0: str,
    instruments: Sequence[PitPreflightInstrument],
    observations_as_of: Mapping[str, Mapping[str, Any]],
    observation_history: Sequence[Mapping[str, Any]],
    bars_by_symbol: Mapping[str, Sequence[Any]],
    future_bars_by_symbol: Mapping[str, Sequence[Any]] | None = None,
    identity_error: str | None = None,
    current_sector_by_instrument: Mapping[str, Any] | None = None,
    universe_mode: str | None = None,
    universe_source: str | None = None,
    code: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Construye el informe completo de auditoría PIT de solo lectura."""
    t0_text = str(t0 or "").strip()[:10]
    t0_date = _parse_date(t0_text)
    ordered = sorted(
        (item for item in instruments if isinstance(item, PitPreflightInstrument)),
        key=lambda item: str(item.key or "").strip().upper(),
    )
    preflight = build_pit_preflight_report(
        t0=t0_text,
        instruments=ordered,
        observations=observations_as_of,
        bars_by_symbol=bars_by_symbol,
    )

    resolution_issues: list[str] = []
    coherence_issues: list[str] = []
    coverage01_issues: list[str] = []
    sector02_issues: list[str] = []
    provenance03_issues: list[str] = []
    source04_issues: list[str] = []
    conflict05_issues: list[str] = []
    liquidity06_issues: list[str] = []
    future07_issues: list[str] = []
    currency08_issues: list[str] = []
    preflight_extra_gaps: list[str] = []
    all_issues: list[str] = []

    if not t0_date:
        _issue(coverage01_issues, f"t0_invalid:{t0_text or '<empty>'}")
    if identity_error:
        _issue(resolution_issues, str(identity_error).strip())
    if not ordered:
        _issue(resolution_issues, "universe_empty")
        _issue(coverage01_issues, "universe_empty")

    canonical_ids: set[str] = set()
    lowered_canonical: dict[str, str] = {}
    logical_keys: set[str] = set()
    for instrument in ordered:
        key = str(instrument.key or "").strip().upper()
        iid = str(instrument.instrument_id or "").strip()
        if not key:
            _issue(resolution_issues, f"instrument_key_empty:{iid or '<empty>'}")
        else:
            logical_keys.add(key)
        if not iid:
            _issue(resolution_issues, f"instrument_id_empty:{key or '<empty>'}")
            continue
        if iid != str(instrument.instrument_id):
            _issue(coherence_issues, f"instrument_id_not_canonical_trimmed:{key}:{iid}")
        if iid in canonical_ids:
            _issue(resolution_issues, f"identity_duplicate_canonical:{iid}")
        canonical_ids.add(iid)
        lowered_canonical[iid.lower()] = iid

    # Historial de observaciones de sector (incluye filas futuras).
    history_by_id: dict[str, list[dict[str, str]]] = {
        iid: [] for iid in sorted(canonical_ids)
    }
    for raw_row in observation_history:
        if not isinstance(raw_row, Mapping):
            _issue(conflict05_issues, "observation_row_not_mapping")
            continue
        fields = _observation_fields(raw_row)
        iid = fields["instrumentId"]
        if not iid:
            _issue(coherence_issues, "observation_instrument_id_empty")
            continue
        if iid not in canonical_ids:
            if iid.lower() in lowered_canonical:
                _issue(
                    coherence_issues,
                    f"identity_history_casing:{iid}->{lowered_canonical[iid.lower()]}",
                )
            else:
                _issue(coherence_issues, f"identity_history_unexpected:{iid}")
            continue
        history_by_id.setdefault(iid, []).append(fields)

    observations_by_iid = {
        str(iid).strip(): dict(payload)
        for iid, payload in observations_as_of.items()
        if isinstance(payload, Mapping)
    }

    selected_by_iid: dict[str, dict[str, str]] = {}
    future_rows_total = 0
    for instrument in ordered:
        iid = str(instrument.instrument_id or "").strip()
        key = str(instrument.key or "").strip().upper()
        if not iid:
            continue
        rows = history_by_id.get(iid, [])
        selected = _selected_lookup(observations_as_of, instrument)
        if selected is None:
            _issue(coverage01_issues, f"sector_missing:{key or iid}")
        else:
            selected_by_iid[iid] = selected
            selected_date = _parse_date(selected["asOf"])
            if selected_date is None:
                _issue(sector02_issues, f"sector_as_of_invalid:{key or iid}")
            elif t0_date is not None and selected_date > t0_date:
                _issue(sector02_issues, f"sector_after_t0:{key or iid}:{selected['asOf']}")

        seen_as_of: dict[str, dict[str, str]] = {}
        best_row: dict[str, str] | None = None
        best_date: date | None = None
        for row in rows:
            as_of_text = row["asOf"]
            as_of_date = _parse_date(as_of_text)
            if as_of_date is None:
                _issue(sector02_issues, f"sector_row_as_of_invalid:{key or iid}:{as_of_text}")
                continue
            if not row["sector"]:
                _issue(conflict05_issues, f"sector_row_empty_sector:{key or iid}:{as_of_text}")
            previous = seen_as_of.get(as_of_text)
            if previous is not None:
                differing = (
                    previous["sector"] != row["sector"]
                    or previous["source"] != row["source"]
                    or previous["sourceReference"] != row["sourceReference"]
                    or previous["sourceVersion"] != row["sourceVersion"]
                )
                if differing:
                    _issue(conflict05_issues, f"sector_conflict_same_day:{key or iid}:{as_of_text}")
                else:
                    _issue(conflict05_issues, f"sector_duplicate_same_day:{key or iid}:{as_of_text}")
            else:
                seen_as_of[as_of_text] = row

            # Procedencia y cronología de cada fila histórica.
            source = row["source"]
            if (
                not source
                or source.strip().lower() == "unknown"
                or not row["sourceReference"]
                or not row["sourceVersion"]
                or not row["retrievedAt"]
            ):
                _issue(provenance03_issues, f"sector_provenance_missing:{key or iid}:{as_of_text}")
            retrieved_day = _parse_datetime_day(row["retrievedAt"])
            if row["retrievedAt"] and retrieved_day is None:
                _issue(provenance03_issues, f"sector_retrieved_at_invalid:{key or iid}:{as_of_text}")
            elif (
                retrieved_day is not None
                and t0_date is not None
                and as_of_date <= t0_date
            ):
                if retrieved_day < as_of_date:
                    _issue(
                        provenance03_issues,
                        f"sector_retrieved_before_as_of:{key or iid}:{as_of_text}",
                    )
                if retrieved_day > t0_date:
                    _issue(
                        provenance03_issues,
                        f"sector_retrieved_after_t0:{key or iid}:{as_of_text}",
                    )
            if is_forbidden_sector_source(source):
                _issue(source04_issues, f"sector_source_forbidden:{key or iid}:{as_of_text}:{source}")

            if t0_date is not None and as_of_date > t0_date:
                future_rows_total += 1
                continue
            if best_row is None or best_date is None or as_of_date > best_date:
                best_row = row
                best_date = as_of_date

        if selected is not None:
            # La fuente seleccionada también debe ser válida.
            if is_forbidden_sector_source(selected["source"]):
                _issue(source04_issues, f"sector_source_forbidden_selected:{key or iid}")
            if (
                not selected["source"]
                or selected["source"].strip().lower() == "unknown"
                or not selected["sourceReference"]
                or not selected["sourceVersion"]
                or not selected["retrievedAt"]
            ):
                _issue(provenance03_issues, f"sector_provenance_missing_selected:{key or iid}")
            selected_retrieved = _parse_datetime_day(selected["retrievedAt"])
            if selected["retrievedAt"] and selected_retrieved is None:
                _issue(provenance03_issues, f"sector_retrieved_at_invalid_selected:{key or iid}")
            elif selected_retrieved is not None and t0_date is not None:
                if selected_retrieved > t0_date:
                    _issue(provenance03_issues, f"sector_retrieved_after_t0_selected:{key or iid}")
            if best_row is None:
                _issue(sector02_issues, f"sector_selection_without_history:{key or iid}")
            else:
                if (
                    selected["sector"] != best_row["sector"]
                    or selected["asOf"] != best_row["asOf"]
                    or selected["source"] != best_row["source"]
                    or selected["sourceReference"] != best_row["sourceReference"]
                    or selected["sourceVersion"] != best_row["sourceVersion"]
                ):
                    _issue(
                        sector02_issues,
                        f"sector_selection_mismatch:{key or iid}:"
                        f"selected={selected['asOf']}:latest={best_row['asOf']}",
                    )
        elif rows and any(
            (_parse_date(row["asOf"]) or date.min) > (t0_date or date.max) for row in rows
        ):
            _issue(sector02_issues, f"sector_only_future_observations:{key or iid}")

    # Claves de barras: solo símbolos lógicos del universo o ids canónicos.
    allowed_bar_keys = canonical_ids | logical_keys
    for raw_key in bars_by_symbol:
        candidate = str(raw_key)
        if candidate in allowed_bar_keys or candidate.strip().upper() in logical_keys:
            continue
        _issue(coherence_issues, f"bars_symbol_unexpected:{candidate}")
    for extra_key in future_bars_by_symbol or {}:
        candidate = str(extra_key)
        if candidate in allowed_bar_keys or candidate.strip().upper() in logical_keys:
            continue
        _issue(coherence_issues, f"future_bars_symbol_unexpected:{candidate}")

    for extra_key in observations_by_iid:
        if extra_key in canonical_ids or extra_key.upper() in logical_keys:
            continue
        _issue(coherence_issues, f"observations_key_unexpected:{extra_key}")

    # Gaps del preflight mapeados a checks concretos.
    row_gap_flat: list[str] = []
    for gap in preflight.get("gaps") or []:
        text = str(gap)
        if text == "universe_empty":
            _issue(coverage01_issues, "preflight:universe_empty")
        elif text == "t0_invalid":
            _issue(coverage01_issues, "preflight:t0_invalid")
        elif text.startswith("currency_mixed"):
            _issue(currency08_issues, f"preflight:{text}")
        else:
            preflight_extra_gaps.append(f"global:{text}")
        row_gap_flat.append(text)
    for row in preflight.get("instruments") or []:
        key = str(row.get("key") or "")
        gaps = [str(gap) for gap in (row.get("gaps") or [])]
        for gap in gaps:
            text = f"{key}:{gap}"
            row_gap_flat.append(text)
            all_issues.append(f"preflight_gap:{text}")
            if gap == "sector_missing":
                _issue(coverage01_issues, text)
            elif gap in {"sector_after_t0", "sector_as_of_invalid"}:
                _issue(sector02_issues, text)
            elif gap == "sector_provenance_missing":
                _issue(provenance03_issues, text)
            elif gap == "liquidity_missing":
                _issue(liquidity06_issues, text)
            elif gap == "currency_unknown":
                _issue(currency08_issues, text)
            elif gap == "currency_mixed":
                _issue(currency08_issues, text)
            else:
                preflight_extra_gaps.append(text)

    # ADV20 y metadatos por instrumento.
    rows_by_key = {
        str(row.get("key") or "").strip().upper(): row
        for row in preflight.get("instruments") or []
    }
    liquidity_summary: dict[str, Any] = {}
    for instrument in ordered:
        key = str(instrument.key or "").strip().upper()
        iid = str(instrument.instrument_id or "").strip()
        preflight_row = rows_by_key.get(key)
        if preflight_row is None:
            _issue(liquidity06_issues, f"preflight_row_missing:{key or iid}")
            continue
        valid_sessions = int(preflight_row.get("validSessions") or 0)
        liquidity_sessions = int(preflight_row.get("liquiditySessions") or 0)
        notional = preflight_row.get("liquidityNotional")
        liquidity_as_of = str(preflight_row.get("liquidityAsOf") or "")[:10]
        if valid_sessions < _MIN_LIQUIDITY_SESSIONS:
            _issue(liquidity06_issues, f"valid_sessions_lt_20:{key or iid}:{valid_sessions}")
        if liquidity_sessions < _MIN_LIQUIDITY_SESSIONS or notional is None:
            _issue(liquidity06_issues, f"liquidity_sessions_lt_20:{key or iid}:{liquidity_sessions}")
        if notional is not None:
            try:
                if float(notional) <= 0:
                    _issue(liquidity06_issues, f"liquidity_notional_nonpositive:{key or iid}")
            except (TypeError, ValueError):
                _issue(liquidity06_issues, f"liquidity_notional_invalid:{key or iid}")
        liquidity_day = _parse_date(liquidity_as_of)
        if liquidity_day is None:
            _issue(liquidity06_issues, f"liquidity_as_of_invalid:{key or iid}")
        elif t0_date is not None and liquidity_day > t0_date:
            _issue(liquidity06_issues, f"liquidity_after_t0:{key or iid}:{liquidity_as_of}")
            _issue(future07_issues, f"liquidity_after_t0:{key or iid}:{liquidity_as_of}")
        liquidity_summary[key or iid] = {
            "validSessions": valid_sessions,
            "liquiditySessions": liquidity_sessions,
            "liquidityNotional": notional,
            "liquidityAsOf": liquidity_as_of or None,
            "liquidityCurrency": preflight_row.get("liquidityCurrency"),
            "currency": preflight_row.get("currency"),
        }
        row_currency = preflight_row.get("currency")
        liquidity_currency = preflight_row.get("liquidityCurrency")
        if row_currency and liquidity_currency and row_currency != liquidity_currency:
            _issue(
                currency08_issues,
                f"liquidity_currency_mismatch:{key or iid}:{row_currency},{liquidity_currency}",
            )

    # G0-PIT-07: invariancia de OHLCV futuro (incluye barras futuras reales y sonda sintética).
    future_bars_total = 0
    if not ordered:
        _issue(future07_issues, "universe_empty")
    elif t0_date is None:
        _issue(future07_issues, "t0_invalid")
    else:
        probe = _synthetic_future_bar(t0_date)
        future_map = future_bars_by_symbol or {}
        for instrument in ordered:
            key = str(instrument.key or "").strip().upper()
            iid = str(instrument.instrument_id or "").strip()
            bars = list(bars_by_symbol.get(key) or bars_by_symbol.get(iid) or [])
            future = list(future_map.get(key) or future_map.get(iid) or [])
            future_bars_total += len(future)
            for future_bar in future:
                if _bar_day(future_bar) <= t0_text:
                    _issue(
                        future07_issues,
                        f"future_bar_not_future:{key or iid}:{_bar_day(future_bar)}",
                    )
            base_ctx = compute_ohlcv_liquidity_context(
                bars,
                as_of=t0_text,
                currency=instrument.currency,
            )
            mutated_ctx = compute_ohlcv_liquidity_context(
                [*bars, *future, probe],
                as_of=t0_text,
                currency=instrument.currency,
            )
            if _canonical(base_ctx) != _canonical(mutated_ctx):
                _issue(
                    future07_issues,
                    f"ohlcv_future_changed_liquidity:{key or iid}",
                )
            if base_ctx is not None:
                base_as_of = _parse_date(base_ctx.get("liquidityAsOf"))
                if base_as_of is None or base_as_of > t0_date:
                    _issue(future07_issues, f"liquidity_as_of_after_t0:{key or iid}")

    # G0-PIT-08: divisa única y válida.
    currencies = sorted(
        {
            str(row.get("currency"))
            for row in preflight.get("instruments") or []
            if row.get("currency")
        }
    )
    if not ordered:
        _issue(currency08_issues, "universe_empty")
    elif len(currencies) != 1:
        _issue(currency08_issues, f"currencies_not_single:{','.join(currencies) or 'none'}")
    for row in preflight.get("instruments") or []:
        if not row.get("currency"):
            _issue(currency08_issues, f"currency_missing:{row.get('key')}")

    # G0-PIT-04 evidencia: sector seleccionado vs catálogo actual.
    catalog_match: dict[str, Any] = {}
    if current_sector_by_instrument:
        for iid, selected in sorted(selected_by_iid.items()):
            current = current_sector_by_instrument.get(iid)
            if current is not None:
                catalog_match[iid] = (
                    str(current).strip().lower() == selected["sector"].strip().lower()
                )

    for gap in sorted(set(preflight_extra_gaps)):
        _issue(liquidity06_issues, f"preflight_unmapped_gap:{gap}")

    checks: list[dict[str, Any]] = []
    checks.append(
        make_check(
            "G0-PIT-01",
            _status(coverage01_issues),
            expected="observación de sector histórica disponible con as_of <= t0",
            observed=_observed(coverage01_issues),
            evidence={
                "instruments": len(ordered),
                "issues": sorted(set(coverage01_issues)),
            },
        )
    )
    checks.append(
        make_check(
            "G0-PIT-02",
            _status(sector02_issues),
            expected="selección PIT estricta <= t0; filas futuras ignoradas",
            observed=_observed(sector02_issues),
            evidence={
                "futureObservationRows": future_rows_total,
                "selected": {
                    iid: {
                        "asOf": fields["asOf"],
                        "sector": fields["sector"],
                        "source": fields["source"],
                    }
                    for iid, fields in sorted(selected_by_iid.items())
                },
                "issues": sorted(set(sector02_issues)),
            },
        )
    )
    checks.append(
        make_check(
            "G0-PIT-03",
            _status(provenance03_issues),
            expected="procedencia completa y retrieved_at válido entre as_of y t0",
            observed=_observed(provenance03_issues),
            evidence={
                "historyRows": sum(len(rows) for rows in history_by_id.values()),
                "issues": sorted(set(provenance03_issues)),
            },
        )
    )
    checks.append(
        make_check(
            "G0-PIT-04",
            _status(source04_issues),
            expected="fuente histórica verificable; catálogo actual/backdating prohibido",
            observed=_observed(source04_issues),
            evidence={
                "forbiddenSources": sorted(FORBIDDEN_SECTOR_SOURCES),
                "selectedMatchesCatalogCurrent": catalog_match,
                "issues": sorted(set(source04_issues)),
            },
        )
    )
    checks.append(
        make_check(
            "G0-PIT-05",
            _status(conflict05_issues),
            expected="sin conflictos ni duplicados mismo instrumento/día",
            observed=_observed(conflict05_issues),
            evidence={"issues": sorted(set(conflict05_issues))},
        )
    )
    checks.append(
        make_check(
            "G0-PIT-06",
            _status(liquidity06_issues),
            expected="ADV20 completo: >=20 sesiones válidas y liquidez > 0 <= t0",
            observed=_observed(liquidity06_issues),
            evidence={
                "liquidity": liquidity_summary,
                "issues": sorted(set(liquidity06_issues)),
            },
        )
    )
    checks.append(
        make_check(
            "G0-PIT-07",
            _status(future07_issues),
            expected="barras OHLCV futuras no alteran la liquidez <= t0",
            observed=_observed(future07_issues),
            evidence={
                "futureBarsSeen": future_bars_total,
                "syntheticProbeDay": (
                    (t0_date + timedelta(days=1)).isoformat() if t0_date else None
                ),
                "issues": sorted(set(future07_issues)),
            },
        )
    )
    checks.append(
        make_check(
            "G0-PIT-08",
            _status(currency08_issues),
            expected="universo en una única divisa ISO-4217 conocida",
            observed=_observed(currency08_issues),
            evidence={
                "currencies": currencies,
                "issues": sorted(set(currency08_issues)),
            },
        )
    )
    checks.append(
        make_check(
            "G0-PIT-10",
            _status(resolution_issues),
            expected="resolución canónica única para cada identificador",
            observed=_observed(resolution_issues),
            evidence={
                "resolved": {
                    str(item.key or "").strip().upper(): str(item.instrument_id or "").strip()
                    for item in ordered
                },
                "issues": sorted(set(resolution_issues)),
            },
        )
    )
    checks.append(
        make_check(
            "G0-PIT-11",
            _status(coherence_issues),
            expected="referencias de sector y barras usan la identidad canónica",
            observed=_observed(coherence_issues),
            evidence={
                "canonicalIds": sorted(canonical_ids),
                "issues": sorted(set(coherence_issues)),
            },
        )
    )
    preflight_gaps_flat = sorted(set(row_gap_flat) | set(preflight_extra_gaps))
    preflight_ok = bool(preflight.get("ok")) and not preflight_extra_gaps
    checks.append(
        make_check(
            "G0-PIT-PREFLIGHT",
            "PASS" if preflight_ok else "FAIL",
            expected="preflight sin huecos obligatorios",
            observed="ok" if preflight_ok else _observed(preflight_gaps_flat or ["preflight_not_ok"]),
            evidence={
                "ok": bool(preflight.get("ok")),
                "gaps": preflight_gaps_flat,
            },
        )
    )

    issue_pool: list[str] = []
    for group in (
        resolution_issues,
        coherence_issues,
        coverage01_issues,
        sector02_issues,
        provenance03_issues,
        source04_issues,
        conflict05_issues,
        liquidity06_issues,
        future07_issues,
        currency08_issues,
        preflight_extra_gaps,
    ):
        issue_pool.extend(group)
    all_issues.extend(issue_pool)

    sector_sources = sorted(
        {
            fields["source"]
            for fields in selected_by_iid.values()
            if fields.get("source")
        }
    )
    pit_summary: dict[str, Any] = {
        "barsSource": "postgres:ohlcv_bars:1d",
        "sectorSources": sector_sources,
        "liquidity": liquidity_summary,
        "currency": (
            currencies[0] if len(currencies) == 1 else (currencies if currencies else None)
        ),
        "gaps": preflight_gaps_flat,
        "futureObservationsSeen": future_rows_total,
        "futureBarsSeen": future_bars_total,
        "universeMode": universe_mode,
        "universeSource": universe_source,
        "preflight": preflight,
    }
    return build_audit_report(
        audit="pit-integrity",
        checks=checks,
        code=code,
        inputs={
            "t0": t0_text or None,
            "universe": [str(item.key or "").strip().upper() for item in ordered],
            "universeMode": universe_mode,
            "universeSource": universe_source,
        },
        pit=pit_summary,
        issues=sorted(set(all_issues)),
    )

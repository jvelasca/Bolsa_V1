"""Auditoría de identidad de instrumentos (lógica pura) — Gate 0 Sim Walk.

Verifica resolución canónica (ausencia, ambigüedad, colisión ticker/ID, duplicados
por casing), correspondencia entre capas (OHLCV, sector PIT, research_trials,
estudio_daily_proposals y runs) y coherencia lógica→identidad canónica.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from bolsa_application.dia_d_sim_audit import make_check

__all__ = [
    "audit_identity",
    "collect_run_symbols",
]

_UNIVERSE_REASON = "universe_empty"


def _logical_key(raw: object) -> str:
    return str(raw or "").strip().upper()


def _issue(issues: list[str], text: str) -> None:
    issues.append(text)


def _observed(issues: Sequence[str], ok_text: str = "sin incidencias") -> str:
    if not issues:
        return ok_text
    head = "; ".join(issues[:10])
    if len(issues) > 10:
        head += f" (+{len(issues) - 10})"
    return head[:600]


def _catalog_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        iid = str(row.get("id") or row.get("instrumentId") or "").strip()
        if not iid:
            continue
        symbol = str(row.get("symbol") or "").strip()
        currency_raw = row.get("currency")
        currency = (
            str(currency_raw).strip()
            if isinstance(currency_raw, str) and currency_raw.strip()
            else None
        )
        out.append({"id": iid, "symbol": symbol, "currency": currency})
    return sorted(out, key=lambda item: (item["id"].lower(), item["id"]))


def _symbols_in_sequence(raw: Any) -> list[str]:
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Sequence):
        return []
    out: list[str] = []
    for item in raw:
        text = _logical_key(item)
        if text:
            out.append(text)
    return out


def _identity_symbols_block(identity: Any, *, field: str, out: list[str]) -> None:
    if not isinstance(identity, Mapping):
        return
    symbol = _logical_key(identity.get("symbol"))
    if symbol:
        out.append(symbol)
    seed = identity.get("seed")
    if isinstance(seed, Mapping):
        _identity_symbols_block(seed, field=field, out=out)
    candidates = identity.get("candidates")
    if isinstance(candidates, Sequence) and not isinstance(candidates, (str, bytes)):
        for candidate in candidates:
            if isinstance(candidate, Mapping):
                _identity_symbols_block(candidate, field=field, out=out)


def collect_run_symbols(run: Mapping[str, Any] | None) -> list[str]:
    """Extrae todas las claves lógicas referenciadas por un run (payload + result)."""
    if not isinstance(run, Mapping):
        return []
    payload = run.get("payload") if isinstance(run.get("payload"), Mapping) else {}
    result = run.get("result") if isinstance(run.get("result"), Mapping) else {}
    found: list[str] = []

    def add(value: Any) -> None:
        text = _logical_key(value)
        if text:
            found.append(text)

    for source in (payload, result):
        inputs = source.get("inputs") if isinstance(source.get("inputs"), Mapping) else {}
        for symbol in _symbols_in_sequence(source.get("universe")):
            found.append(symbol)
        for symbol in _symbols_in_sequence(inputs.get("universe")):
            found.append(symbol)
        add(source.get("valueSymbol"))
        binding_context = source.get("bindingContext")
        if isinstance(binding_context, Mapping):
            for key in binding_context:
                add(key)
        executables = source.get("executables")
        if isinstance(executables, Mapping):
            for key in executables:
                add(key)
        _identity_symbols_block(source.get("strategyIdentity"), field="strategyIdentity", out=found)
        curve = source.get("dailyCurve")
        if isinstance(curve, Sequence) and not isinstance(curve, (str, bytes)):
            for row in curve:
                if not isinstance(row, Mapping):
                    continue
                for key in ("positions", "marks"):
                    mapping = row.get(key)
                    if isinstance(mapping, Mapping):
                        for symbol in mapping:
                            add(symbol)
                for key in ("approvedBuys", "approvedSells"):
                    for symbol in _symbols_in_sequence(row.get(key)):
                        found.append(symbol)
                for list_key in ("fills", "queuedFills"):
                    entries = row.get(list_key)
                    if isinstance(entries, Sequence) and not isinstance(
                        entries, (str, bytes)
                    ):
                        for entry in entries:
                            if isinstance(entry, Mapping):
                                add(entry.get("symbol"))
    return sorted(set(found))


def audit_identity(
    *,
    keys: Sequence[str],
    catalog_rows: Sequence[Mapping[str, Any]],
    table_references: Mapping[str, Sequence[str]] | None = None,
    proposal_symbols: Sequence[Mapping[str, Any]] = (),
    run: Mapping[str, Any] | None = None,
    resolution_error: str | None = None,
) -> dict[str, Any]:
    """Audita identidad canónica y referencias cruzadas; devuelve checks e issues."""
    normalized_keys: list[str] = []
    for raw in keys:
        key = _logical_key(raw)
        if key and key not in normalized_keys:
            normalized_keys.append(key)

    catalog = _catalog_rows(catalog_rows)
    by_id: dict[str, list[dict[str, Any]]] = {}
    by_symbol: dict[str, list[dict[str, Any]]] = {}
    for row in catalog:
        by_id.setdefault(row["id"].lower(), []).append(row)
        if row["symbol"]:
            by_symbol.setdefault(row["symbol"].lower(), []).append(row)

    resolution_issues: list[str] = []
    reference_issues: list[str] = []
    run_issues: list[str] = []
    resolved: dict[str, dict[str, Any]] = {}

    if not normalized_keys:
        _issue(resolution_issues, _UNIVERSE_REASON)
    if resolution_error:
        _issue(resolution_issues, str(resolution_error).strip())

    for lower, rows in sorted(by_id.items()):
        distinct_ids = sorted({row["id"] for row in rows})
        if len(distinct_ids) > 1:
            _issue(resolution_issues, f"identity_id_case_duplicate:{lower}:{','.join(distinct_ids)}")

    for key in normalized_keys:
        lookup = key.lower()
        id_matches = by_id.get(lookup, [])
        symbol_matches = by_symbol.get(lookup, [])
        id_ids = {row["id"] for row in id_matches}
        symbol_ids = {row["id"] for row in symbol_matches}
        if id_ids and symbol_ids and id_ids != symbol_ids:
            _issue(
                resolution_issues,
                f"identity_ticker_id_collision:{key}:id={','.join(sorted(id_ids))}:"
                f"symbol={','.join(sorted(symbol_ids))}",
            )
        if len(id_ids) == 1:
            chosen = next(row for row in id_matches if row["id"] in id_ids)
            matched_by = "id"
        elif len(id_ids) > 1:
            _issue(resolution_issues, f"identity_id_ambiguous:{key}")
            continue
        elif len(symbol_ids) == 1:
            chosen = next(row for row in symbol_matches if row["id"] in symbol_ids)
            matched_by = "symbol"
        elif len(symbol_ids) > 1:
            _issue(
                resolution_issues,
                f"identity_symbol_ambiguous:{key}:{','.join(sorted(symbol_ids))}",
            )
            continue
        else:
            _issue(resolution_issues, f"identity_instrument_missing:{key}")
            continue
        resolved[key] = {
            "instrumentId": chosen["id"],
            "symbol": chosen["symbol"],
            "currency": chosen["currency"],
            "matchedBy": matched_by,
        }

    canonical_ids = {entry["instrumentId"] for entry in resolved.values()}
    lowered_canonical = {iid.lower(): iid for iid in canonical_ids}

    # Correspondencia entre capas.
    tables_evidence: dict[str, Any] = {}
    references = table_references or {}
    for table in sorted(references):
        refs = sorted({str(ref or "").strip() for ref in references.get(table) or []})
        accepted = 0
        for ref in refs:
            if not ref:
                _issue(reference_issues, f"identity_reference_empty:{table}")
                continue
            if ref in canonical_ids:
                accepted += 1
            elif ref.lower() in lowered_canonical:
                _issue(
                    reference_issues,
                    f"identity_reference_casing:{table}:{ref}->{lowered_canonical[ref.lower()]}",
                )
            else:
                _issue(reference_issues, f"identity_reference_unexpected:{table}:{ref}")
        tables_evidence[table] = {"references": len(refs), "accepted": accepted}

    proposal_checked = 0
    for row in proposal_symbols:
        if not isinstance(row, Mapping):
            continue
        iid = str(row.get("instrumentId") or row.get("instrument_id") or "").strip()
        symbol = str(row.get("symbol") or "").strip()
        if not iid and not symbol:
            continue
        proposal_checked += 1
        if iid and iid not in canonical_ids:
            if iid.lower() in lowered_canonical:
                _issue(
                    reference_issues,
                    f"identity_proposal_instrument_casing:{iid}->{lowered_canonical[iid.lower()]}",
                )
            else:
                _issue(reference_issues, f"identity_proposal_instrument_unexpected:{iid}")
        if not symbol:
            continue
        matches = by_symbol.get(symbol.lower(), [])
        if len(matches) != 1:
            _issue(reference_issues, f"identity_proposal_symbol_unresolved:{symbol}")
        elif iid and matches[0]["id"] != iid:
            _issue(
                reference_issues,
                f"identity_proposal_symbol_mismatch:{symbol}:{iid}->{matches[0]['id']}",
            )

    resolved_for_run = _audit_run(
        run=run,
        catalog_by_id=by_id,
        catalog_by_symbol=by_symbol,
        canonical_ids=canonical_ids,
        run_issues=run_issues,
    )

    checks: list[dict[str, Any]] = [
        make_check(
            "G0-PIT-10",
            "PASS" if not resolution_issues else "FAIL",
            expected="una única identidad canónica por identificador",
            observed=_observed(resolution_issues),
            evidence={
                "requestedKeys": normalized_keys,
                "resolved": resolved,
                "catalogRows": len(catalog),
                "issues": sorted(set(resolution_issues)),
            },
        ),
        make_check(
            "G0-PIT-11",
            "PASS" if not reference_issues else "FAIL",
            expected="misma identidad canónica en todas las capas y propuestas",
            observed=_observed(reference_issues),
            evidence={
                "tables": tables_evidence,
                "proposalSymbolsChecked": proposal_checked,
                "issues": sorted(set(reference_issues)),
            },
        ),
    ]
    if run is not None:
        checks.append(
            make_check(
                "G0-ID-RUN-01",
                "PASS" if not run_issues else "FAIL",
                expected="run coherente: símbolos resuelven dentro del universo auditado",
                observed=_observed(run_issues),
                evidence={
                    "runId": run.get("runId"),
                    "runSymbols": resolved_for_run,
                    "issues": sorted(set(run_issues)),
                },
            )
        )

    all_issues = sorted(
        set(resolution_issues) | set(reference_issues) | set(run_issues)
    )
    return {
        "checks": checks,
        "issues": all_issues,
        "resolved": resolved,
        "runSymbols": resolved_for_run,
    }


def _resolve_symbol(
    symbol: str,
    *,
    catalog_by_id: Mapping[str, list[dict[str, Any]]],
    catalog_by_symbol: Mapping[str, list[dict[str, Any]]],
) -> tuple[dict[str, Any] | None, str | None]:
    lookup = symbol.lower()
    id_matches = catalog_by_id.get(lookup, [])
    symbol_matches = catalog_by_symbol.get(lookup, [])
    id_ids = {row["id"] for row in id_matches}
    symbol_ids = {row["id"] for row in symbol_matches}
    if id_ids and symbol_ids and id_ids != symbol_ids:
        return None, "collision"
    if len(id_ids) == 1:
        return id_matches[0], None
    if len(id_ids) > 1:
        return None, "ambiguous"
    if len(symbol_ids) == 1:
        return symbol_matches[0], None
    if len(symbol_ids) > 1:
        return None, "ambiguous"
    return None, "missing"


def _audit_run(
    *,
    run: Mapping[str, Any] | None,
    catalog_by_id: Mapping[str, list[dict[str, Any]]],
    catalog_by_symbol: Mapping[str, list[dict[str, Any]]],
    canonical_ids: set[str],
    run_issues: list[str],
) -> list[str]:
    if run is None:
        return []
    run_id = str(run.get("runId") or "").strip() or "<unknown>"
    if run.get("missing"):
        _issue(run_issues, f"identity_run_missing:{run_id}")
        return []
    payload = run.get("payload") if isinstance(run.get("payload"), Mapping) else {}
    result = run.get("result") if isinstance(run.get("result"), Mapping) else {}
    if not result:
        _issue(run_issues, f"identity_run_result_missing:{run_id}")

    run_symbols = collect_run_symbols(run)
    for symbol in run_symbols:
        chosen, error = _resolve_symbol(
            symbol,
            catalog_by_id=catalog_by_id,
            catalog_by_symbol=catalog_by_symbol,
        )
        if error is not None or chosen is None:
            _issue(run_issues, f"identity_run_symbol_{error or 'missing'}:{symbol}")
            continue
        if chosen["id"] not in canonical_ids:
            _issue(run_issues, f"identity_run_symbol_outside_universe:{symbol}:{chosen['id']}")

    inputs = result.get("inputs") if isinstance(result.get("inputs"), Mapping) else {}
    payload_universe = _symbols_in_sequence(payload.get("universe"))
    result_universe = _symbols_in_sequence(inputs.get("universe"))
    if result and not result_universe:
        result_universe = _symbols_in_sequence(result.get("universe"))
    universe = result_universe or payload_universe
    if result and not universe:
        _issue(run_issues, "identity_run_universe_missing")
    if payload_universe and result_universe and sorted(payload_universe) != sorted(result_universe):
        _issue(run_issues, "identity_run_universe_mismatch")
    universe_set = set(universe)

    payload_value_symbol = _logical_key(payload.get("valueSymbol"))
    result_value_symbol = _logical_key(result.get("valueSymbol"))
    if (
        payload_value_symbol
        and result_value_symbol
        and payload_value_symbol != result_value_symbol
    ):
        _issue(
            run_issues,
            f"identity_run_value_symbol_mismatch:{payload_value_symbol}->{result_value_symbol}",
        )
    effective_value_symbol = result_value_symbol or payload_value_symbol
    if effective_value_symbol and universe_set and effective_value_symbol not in universe_set:
        _issue(
            run_issues,
            f"identity_run_value_symbol_outside_universe:{effective_value_symbol}",
        )

    if universe_set:
        for field, source in (("payload", payload), ("result", result)):
            context = source.get("bindingContext")
            if not isinstance(context, Mapping) or not context:
                continue
            context_keys = {_logical_key(key) for key in context}
            extra = sorted(context_keys - universe_set)
            missing = sorted(universe_set - context_keys)
            if extra or missing:
                _issue(
                    run_issues,
                    f"identity_run_binding_context_mismatch:{field}:"
                    f"extra={','.join(extra) or '-'}:missing={','.join(missing) or '-'}",
                )
        identity = result.get("strategyIdentity")
        if isinstance(identity, Mapping):
            identity_symbols: list[str] = []
            _identity_symbols_block(identity, field="strategyIdentity", out=identity_symbols)
            for symbol in sorted(set(identity_symbols)):
                if symbol not in universe_set:
                    _issue(
                        run_issues,
                        f"identity_run_strategy_symbol_outside_universe:{symbol}",
                    )
        curve = result.get("dailyCurve")
        if isinstance(curve, Sequence) and not isinstance(curve, (str, bytes)):
            for row in curve:
                if not isinstance(row, Mapping):
                    continue
                row_symbols: list[str] = []
                for key in ("positions", "marks"):
                    mapping = row.get(key)
                    if isinstance(mapping, Mapping):
                        row_symbols.extend(_logical_key(name) for name in mapping)
                for key in ("approvedBuys", "approvedSells"):
                    row_symbols.extend(_symbols_in_sequence(row.get(key)))
                for list_key in ("fills", "queuedFills"):
                    entries = row.get(list_key)
                    if isinstance(entries, Sequence) and not isinstance(entries, (str, bytes)):
                        for entry in entries:
                            if isinstance(entry, Mapping):
                                row_symbols.append(_logical_key(entry.get("symbol")))
                for symbol in row_symbols:
                    if symbol and symbol not in universe_set:
                        _issue(
                            run_issues,
                            f"identity_run_curve_symbol_outside_universe:{symbol}",
                        )
    return run_symbols

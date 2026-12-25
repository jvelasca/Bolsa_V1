"""A-01 — auditoría pura de identidad canónica transversal AUTO.

La clave es ``instrumentId`` canónico. El ticker nunca se usa como join cuando
hay colisión (p. ej. dos instrumentos ``BBVA`` en mercados distintos se mantienen
separados). Cualquier ID ausente, ambiguo, huérfano o con casing incoherente
produce un issue y el informe queda ``FAIL`` (exit ``2`` en la CLI).

Cobertura de bindings: toda fila de ``evidences`` debe tener al menos un binding
en ``bindings`` con su mismo ``evidenceId``; si falta, se emite
``identity_evidence_unbound:<label>`` en ``AUTO-ID-03``. Una capa ``bindings``
vacía solo es legítima cuando ``evidences`` también está vacía; una capa
``measured`` con cero filas no demuestra cobertura real por sí sola.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from bolsa_application.dia_d_sim_audit import make_check

__all__ = [
    "AUTO_IDENTITY_LAYERS",
    "IDENTITY_LAYER_STATUSES",
    "audit_auto_identity",
]

AUTO_IDENTITY_LAYERS: tuple[str, ...] = (
    "ohlcv",
    "sectorObservations",
    "trials",
    "proposals",
    "candidates",
    "versions",
    "journal",
    "reservations",
    "pendingOrders",
    "exits",
    "transactions",
    "fills",
    "evidences",
    "bindings",
)

#: Estado explícito que el snapshot debe declarar para cada capa en
#: ``layerStatus``. Una capa ausente o no medida nunca se interpreta como PASS
#: silencioso: falla cerrada.
IDENTITY_LAYER_STATUSES: tuple[str, ...] = ("measured", "empty", "unavailable")

# Campo identificador de cada fila y referencias cruzadas relevantes.
_ROW_ID_FIELDS: dict[str, tuple[str, ...]] = {
    "sectorObservations": ("observationId", "id", "asOf"),
    "trials": ("trialId", "trial_id", "id"),
    "proposals": ("proposalId", "proposal_id", "id"),
    "candidates": ("candidateId", "candidate_id", "id"),
    "versions": ("versionId", "version_id", "id"),
    "journal": ("decisionId", "decision_id", "id"),
    "reservations": ("reservationId", "reservation_id", "id"),
    "pendingOrders": ("pendingOrderId", "pending_order_id", "id"),
    "exits": ("exitId", "exit_id", "id"),
    "transactions": ("transactionId", "transaction_id", "id"),
    "fills": ("fillId", "fill_id", "id"),
    "evidences": ("evidenceId", "evidence_id", "id"),
    "bindings": ("bindingId", "binding_id", "id"),
}

# ``layer -> (refField, targetLayer)``. Solo relaciones durables reales del
# modelo (FK o vínculo explícito con trayectoria); no se inventan relaciones
# semánticas como ``trials.hypothesis_id -> proposals``.
_CROSS_REFS: tuple[tuple[str, str, str], ...] = (
    ("exits", "reservationId", "reservations"),
    ("reservations", "exitOrderId", "exits"),
    ("evidences", "trialId", "trials"),
    ("bindings", "evidenceId", "evidences"),
    ("versions", "candidateId", "candidates"),
)


def _field(row: Mapping[str, Any], *names: str) -> Any:
    for name in names:
        if name in row and row[name] is not None:
            return row[name]
    return None


def _rows(snapshot: Mapping[str, Any], key: str) -> list[Mapping[str, Any]]:
    raw = snapshot.get(key)
    if raw is None:
        return []
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return [{"__invalid__": True}]
    return [row if isinstance(row, Mapping) else {"__invalid__": True} for row in raw]


def _label(layer: str, row: Mapping[str, Any], index: int) -> str:
    fields = _ROW_ID_FIELDS.get(layer, ("id",))
    value = _field(row, *fields)
    if value is not None and str(value).strip():
        return str(value).strip()
    return f"row-{index}"


def _issue(issues: list[str], text: str) -> None:
    issues.append(text)


def _observed(issues: Sequence[str]) -> str:
    if not issues:
        return "sin incidencias"
    head = "; ".join(issues[:12])
    if len(issues) > 12:
        head += f" (+{len(issues) - 12})"
    return head[:800]


def _instrument_id(row: Mapping[str, Any]) -> Any:
    return _field(row, "instrumentId", "instrument_id")


def _row_symbol(row: Mapping[str, Any]) -> str:
    raw = _field(row, "symbol", "ticker")
    return str(raw or "").strip()


def audit_auto_identity(snapshot: Mapping[str, Any] | None) -> dict[str, Any]:
    """Audita identidad canónica en todas las superficies AUTO del snapshot."""
    catalog_issues: list[str] = []
    reference_issues: list[str] = []
    cross_issues: list[str] = []
    if not isinstance(snapshot, Mapping):
        _issue(catalog_issues, "identity_snapshot_invalid")
        snapshot = {}

    catalog_rows = _rows(snapshot, "instruments")
    catalog: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_by_lower: dict[str, set[str]] = {}
    by_ticker: dict[str, set[str]] = {}
    for index, row in enumerate(catalog_rows):
        if row.get("__invalid__"):
            _issue(catalog_issues, f"identity_catalog_row_invalid:{index}")
            continue
        raw_id = _field(row, "instrumentId", "instrument_id", "id")
        iid = str(raw_id or "").strip()
        if not iid:
            _issue(catalog_issues, f"identity_catalog_instrument_missing:{index}")
            continue
        if iid in seen_ids:
            _issue(catalog_issues, f"identity_catalog_duplicate_id:{iid}")
            continue
        seen_ids.add(iid)
        seen_by_lower.setdefault(iid.lower(), set()).add(iid)
        ticker = _row_symbol(row)
        if ticker:
            by_ticker.setdefault(ticker.upper(), set()).add(iid)
        catalog.append(
            {
                "instrumentId": iid,
                "symbol": ticker or None,
                "currency": _field(row, "currency", "divisa"),
                "exchange": _field(row, "exchange", "venue"),
                "isin": _field(row, "isin"),
            }
        )

    if not catalog:
        _issue(catalog_issues, "identity_catalog_empty")
    for lower, ids in sorted(seen_by_lower.items()):
        if len(ids) > 1:
            _issue(
                catalog_issues,
                f"identity_id_case_duplicate:{lower}:{','.join(sorted(ids))}",
            )

    ticker_collisions = {
        ticker: sorted(ids) for ticker, ids in sorted(by_ticker.items()) if len(ids) > 1
    }
    canonical_ids = set(seen_ids)
    canonical_by_lower = {iid.lower(): iid for iid in canonical_ids}

    layer_counts: dict[str, int] = {}
    layer_rows: dict[str, list[dict[str, Any]]] = {}
    raw_statuses = snapshot.get("layerStatus")
    if not isinstance(raw_statuses, Mapping):
        _issue(reference_issues, "identity_layer_status_missing:layerStatus")
        layer_statuses: Mapping[str, Any] = {}
    else:
        layer_statuses = raw_statuses
    for layer in AUTO_IDENTITY_LAYERS:
        raw_status = layer_statuses.get(layer)
        if raw_status is None:
            if isinstance(raw_statuses, Mapping):
                _issue(reference_issues, f"identity_layer_status_missing:{layer}")
            layer_counts[layer] = 0
            layer_rows[layer] = []
            continue
        status = str(raw_status).strip().lower()
        if status not in IDENTITY_LAYER_STATUSES:
            _issue(
                reference_issues,
                f"identity_layer_status_invalid:{layer}:{raw_status}",
            )
            layer_counts[layer] = 0
            layer_rows[layer] = []
            continue
        if status == "unavailable":
            # Una capa sin fuente durable no puede aparentar PASS por estar vacía.
            _issue(reference_issues, f"identity_layer_unavailable:{layer}")
            layer_counts[layer] = 0
            layer_rows[layer] = []
            continue
        if layer not in snapshot or not isinstance(snapshot.get(layer), list):
            _issue(reference_issues, f"identity_layer_missing:{layer}")
            layer_counts[layer] = 0
            layer_rows[layer] = []
            continue
        rows = _rows(snapshot, layer)
        layer_counts[layer] = len(rows)
        if status == "empty" and rows:
            _issue(reference_issues, f"identity_layer_empty_inconsistent:{layer}")
        accepted_rows: list[dict[str, Any]] = []
        for index, row in enumerate(rows):
            if row.get("__invalid__"):
                _issue(reference_issues, f"identity_row_invalid:{layer}:{index}")
                continue
            label = _label(layer, row, index)
            raw_id = _instrument_id(row)
            iid = str(raw_id or "").strip()
            if not iid:
                symbol = _row_symbol(row)
                if symbol:
                    matches = sorted(by_ticker.get(symbol.upper(), set()))
                    if len(matches) > 1:
                        _issue(
                            reference_issues,
                            f"identity_resolution_ambiguous:{layer}:{label}:{symbol}:"
                            f"{','.join(matches)}",
                        )
                    elif len(matches) == 1:
                        _issue(
                            reference_issues,
                            f"identity_non_canonical_reference:{layer}:{label}:{symbol}->{matches[0]}",
                        )
                    else:
                        _issue(
                            reference_issues,
                            f"identity_instrument_missing:{layer}:{label}:{symbol}",
                        )
                else:
                    _issue(reference_issues, f"identity_instrument_missing:{layer}:{label}")
                continue
            if iid not in canonical_ids:
                lower = iid.lower()
                if lower in canonical_by_lower:
                    _issue(
                        reference_issues,
                        f"identity_instrument_casing:{layer}:{label}:{iid}->{canonical_by_lower[lower]}",
                    )
                else:
                    _issue(
                        reference_issues,
                        f"identity_instrument_orphan:{layer}:{label}:{iid}",
                    )
                continue
            accepted_rows.append(
                {"__label__": label, **dict(row), "__instrumentId__": iid}
            )
        layer_rows[layer] = accepted_rows

    # Referencias cruzadas entre capas: mismo instrumentId en ambos extremos.
    target_index: dict[str, dict[str, list[str]]] = {}
    for layer, rows_for_layer in layer_rows.items():
        id_fields = _ROW_ID_FIELDS.get(layer, ("id",))
        index_by_key: dict[str, list[str]] = {}
        for row in rows_for_layer:
            row_key = _field(row, *id_fields)
            if row_key is None or not str(row_key).strip():
                continue
            index_by_key.setdefault(str(row_key).strip(), []).append(
                str(row["__instrumentId__"])
            )
        target_index[layer] = index_by_key

    for layer, ref_field, target_layer in _CROSS_REFS:
        target = target_index.get(target_layer, {})
        for row in layer_rows.get(layer, []):
            ref_value = _field(row, ref_field)
            if ref_value is None or not str(ref_value).strip():
                continue
            ref_key = str(ref_value).strip()
            src_inst = str(row["__instrumentId__"])
            target_matches = target.get(ref_key)
            if target_matches is None:
                _issue(
                    cross_issues,
                    f"identity_reference_missing:{layer}.{ref_field}:{ref_key}",
                )
                continue
            for target_inst in target_matches:
                if target_inst != src_inst:
                    _issue(
                        cross_issues,
                        f"identity_cross_layer_instrument_mismatch:{layer}.{ref_field}"
                        f"->{target_layer}:{ref_key}:{src_inst}!={target_inst}",
                    )

    # Cobertura evidencia→binding: toda evidencia debe estar vinculada al menos
    # una vez. Las referencias cruzadas ya verifican que el binding apunta al
    # mismo instrumento que su evidencia; aquí se exige que el binding exista.
    bound_evidence_ids: set[str] = set()
    for binding_row in layer_rows.get("bindings", []):
        evidence_ref = _field(binding_row, "evidenceId", "evidence_id")
        if evidence_ref is not None and str(evidence_ref).strip():
            bound_evidence_ids.add(str(evidence_ref).strip())
    for evidence_row in layer_rows.get("evidences", []):
        evidence_id = _field(evidence_row, "evidenceId", "evidence_id", "id")
        evidence_key = str(evidence_id).strip() if evidence_id is not None else ""
        if not evidence_key or evidence_key not in bound_evidence_ids:
            label = str(evidence_row.get("__label__") or _label("evidences", evidence_row, 0))
            _issue(cross_issues, f"identity_evidence_unbound:{label}")

    checks = [
        make_check(
            "AUTO-ID-01",
            "PASS" if not catalog_issues else "FAIL",
            expected="catálogo con instrumentId único/canónico; colisiones de ticker conservadas",
            observed=_observed(sorted(set(catalog_issues))),
            evidence={
                "instruments": len(catalog),
                "tickerCollisions": ticker_collisions,
                "issues": sorted(set(catalog_issues)),
            },
        ),
        make_check(
            "AUTO-ID-02",
            "PASS" if not reference_issues else "FAIL",
            expected="todas las capas AUTO referencian instrumentId canónico (sin ticker join)",
            observed=_observed(sorted(set(reference_issues))),
            evidence={
                "layerCounts": layer_counts,
                "issues": sorted(set(reference_issues)),
            },
        ),
        make_check(
            "AUTO-ID-03",
            "PASS" if not cross_issues else "FAIL",
            expected=(
                "referencias entre capas consistentes en instrumentId y toda "
                "evidencia con binding"
            ),
            observed=_observed(sorted(set(cross_issues))),
            evidence={"issues": sorted(set(cross_issues))},
        ),
    ]
    issues = sorted(set(catalog_issues) | set(reference_issues) | set(cross_issues))
    return {
        "checks": checks,
        "issues": issues,
        "instrumentCount": len(catalog),
        "tickerCollisions": ticker_collisions,
        "layerCounts": layer_counts,
    }

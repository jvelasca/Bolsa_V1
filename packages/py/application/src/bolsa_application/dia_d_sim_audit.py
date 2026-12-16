"""Contrato común de informes de auditoría del Gate 0 DÍA-D (Sim Walk).

Los scripts de auditoría de solo lectura comparten este esquema de informe y las
reglas de agregación de estado (``FAIL > INCONCLUSIVE > NOT_RUN > PASS``). Un
informe sin checks, o con algún campo declarado en ``notMeasured``, nunca puede
quedar en ``PASS``: el criterio es fail-closed y el código de salida solo es ``0``
cuando ``overall == PASS``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any, Literal, cast

__all__ = [
    "AUDIT_SCHEMA_VERSION",
    "AUDIT_STATUSES",
    "AuditStatus",
    "aggregate_status",
    "build_audit_report",
    "exit_code_for",
    "make_check",
    "normalize_status",
    "serialize_audit_report",
]

AUDIT_SCHEMA_VERSION = "dia-d-sim-audit-v1"
AuditStatus = Literal["PASS", "FAIL", "INCONCLUSIVE", "NOT_RUN"]
AUDIT_STATUSES: tuple[AuditStatus, ...] = ("PASS", "FAIL", "INCONCLUSIVE", "NOT_RUN")

_STATUS_PRIORITY: dict[AuditStatus, int] = {
    "PASS": 0,
    "NOT_RUN": 1,
    "INCONCLUSIVE": 2,
    "FAIL": 3,
}

_DEFAULT_CODE: dict[str, Any] = {
    "sha": None,
    "packageVersion": None,
    "dirty": None,
}

_DEFAULT_INPUTS: dict[str, Any] = {
    "schemaVersion": None,
    "inputHash": None,
    "accountId": None,
    "t0": None,
    "t1": None,
    "universe": [],
}

_DEFAULT_FROZEN: dict[str, Any] = {
    "mode": None,
    "strategyIdentity": None,
    "policyIdentity": None,
    "bindingContextDigest": None,
}

_DEFAULT_PIT: dict[str, Any] = {
    "barsSource": None,
    "sectorSources": [],
    "liquidity": {},
    "currency": None,
    "gaps": [],
}


def normalize_status(raw: object) -> AuditStatus:
    """Normaliza un estado de auditoría; cualquier valor desconocido falla cerrado."""
    text = str(raw or "").strip().upper()
    if text not in _STATUS_PRIORITY:
        raise ValueError(f"audit_status_invalid:{raw!r}")
    return text


def aggregate_status(statuses: Sequence[object]) -> AuditStatus:
    """Agrega estados con prioridad ``FAIL > INCONCLUSIVE > NOT_RUN > PASS``.

    Sin estados devuelve ``NOT_RUN`` (no se presume un ``PASS`` vacío).
    """
    normalized = [normalize_status(status) for status in statuses]
    if not normalized:
        return "NOT_RUN"
    return max(normalized, key=lambda status: _STATUS_PRIORITY[status])


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Mapping):
        return {
            str(key): _jsonable(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _with_defaults(base: Mapping[str, Any], override: Mapping[str, Any] | None) -> dict[str, Any]:
    merged = dict(base)
    if override:
        for key, value in override.items():
            merged[str(key)] = _jsonable(value)
    return cast(dict[str, Any], _jsonable(merged))


def make_check(
    check_id: str,
    status: object,
    *,
    expected: str,
    observed: str,
    evidence: Mapping[str, Any] | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    """Construye un check con el esquema común del informe de auditoría."""
    normalized_id = str(check_id or "").strip()
    if not normalized_id:
        raise ValueError("audit_check_id_required")
    return {
        "id": normalized_id,
        "status": normalize_status(status),
        "expected": str(expected),
        "observed": str(observed),
        "evidence": _jsonable(evidence or {}),
        "reason": str(reason) if reason is not None else None,
    }


def _normalize_check(raw: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise ValueError("audit_check_mapping_required")
    check_id = str(raw.get("id") or "").strip()
    if not check_id:
        raise ValueError("audit_check_id_required")
    evidence = raw.get("evidence")
    if evidence is not None and not isinstance(evidence, Mapping):
        raise ValueError(f"audit_check_evidence_invalid:{check_id}")
    reason = raw.get("reason")
    return make_check(
        check_id,
        raw.get("status"),
        expected=str(raw.get("expected") or ""),
        observed=str(raw.get("observed") or ""),
        evidence=evidence if isinstance(evidence, Mapping) else {},
        reason=str(reason) if reason is not None else None,
    )


def build_audit_report(
    *,
    audit: str,
    checks: Sequence[Mapping[str, Any]],
    run_id: str | None = None,
    code: Mapping[str, Any] | None = None,
    inputs: Mapping[str, Any] | None = None,
    frozen: Mapping[str, Any] | None = None,
    pit: Mapping[str, Any] | None = None,
    issues: Sequence[Any] = (),
    not_measured: Sequence[str] = (),
) -> dict[str, Any]:
    """Construye el informe común y calcula ``overall`` de forma determinista.

    - Los checks deben tener ``id`` único y estado válido.
    - Las incidencias que sean mappings con ``status`` participan en la agregación.
    - Si ``notMeasured`` no está vacío, un ``PASS`` se degrada a ``INCONCLUSIVE``.
    """
    audit_name = str(audit or "").strip()
    if not audit_name:
        raise ValueError("audit_name_required")

    normalized_checks: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for raw_check in checks:
        check = _normalize_check(raw_check)
        if check["id"] in seen_ids:
            raise ValueError(f"audit_check_duplicate:{check['id']}")
        seen_ids.add(check["id"])
        normalized_checks.append(check)
    normalized_checks.sort(key=lambda check: check["id"])

    normalized_issues = [_jsonable(issue) for issue in issues]
    not_measured_list = [str(item) for item in not_measured if str(item).strip()]

    statuses: list[object] = [check["status"] for check in normalized_checks]
    for issue in normalized_issues:
        if isinstance(issue, Mapping) and "status" in issue:
            statuses.append(issue["status"])

    overall = aggregate_status(statuses)
    if not_measured_list and overall == "PASS":
        overall = "INCONCLUSIVE"

    return {
        "schemaVersion": AUDIT_SCHEMA_VERSION,
        "audit": audit_name,
        "runId": str(run_id) if run_id is not None else None,
        "code": _with_defaults(_DEFAULT_CODE, code),
        "inputs": _with_defaults(_DEFAULT_INPUTS, inputs),
        "frozen": _with_defaults(_DEFAULT_FROZEN, frozen),
        "pit": _with_defaults(_DEFAULT_PIT, pit),
        "checks": normalized_checks,
        "issues": normalized_issues,
        "notMeasured": not_measured_list,
        "overall": overall,
    }


def exit_code_for(overall: object) -> int:
    """Código de proceso de auditoría: ``0`` solo para ``PASS``; ``2`` en el resto."""
    return 0 if normalize_status(overall) == "PASS" else 2


def serialize_audit_report(report: Mapping[str, Any]) -> str:
    """Serialización JSON determinista (claves ordenadas y salto de línea final)."""
    if not isinstance(report, Mapping):
        raise ValueError("audit_report_mapping_required")
    return (
        json.dumps(
            _jsonable(report),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )

"""Infraestructura común de las auditorías CLI AUTO (Ola 1 / A-10).

Reutiliza el contrato de informe de ``dia_d_sim_audit`` y el acceso de solo
lectura de ``_dia_d_sim_audit_common``. Reglas invariantes:

* El cuerpo del informe es JSON canónico y determinista (sin fecha UTC ni hash).
* La envoltura externa añade ``evidenceHash`` (SHA-256 del cuerpo canónico) y
  ``generatedAtUtc``.
* ``overall`` solo puede ser ``PASS`` con checks reales; sin checks se agrega a
  ``NOT_RUN`` y cualquier ``skipped`` / ``notMeasured`` degrada a ``INCONCLUSIVE``.
* Código de salida ``0`` solo para ``PASS``; ``2`` en cualquier otro caso.
* Acceso a BD siempre con transacciones ``READ ONLY`` y sin migraciones.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from _dia_d_sim_audit_common import (  # noqa: E402
    collect_code_metadata,
    load_json_file,
    run_async,
)

from bolsa_application.dia_d_sim_audit import (  # noqa: E402
    aggregate_status,
    build_audit_report,
    exit_code_for,
    make_check,
    serialize_audit_report,
)
from bolsa_infrastructure.database.audit_pg import (  # noqa: E402
    with_audit_readonly_session as with_readonly_session,
)

AUTO_AUDIT_SCHEMA_VERSION = "auto-audit-v1"
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "auto-wave1"

__all__ = [
    "AUTO_AUDIT_SCHEMA_VERSION",
    "DEFAULT_FIXTURES_DIR",
    "REPO_ROOT",
    "add_common_audit_arguments",
    "aggregate_status",
    "auto_body_hash",
    "auto_report",
    "collect_code_metadata",
    "emit_auto_report",
    "evidence_envelope",
    "exit_code_for",
    "fixture_manifest",
    "load_fixture_json",
    "load_json_file",
    "make_check",
    "reject_write_mode",
    "require_synthetic_fixture",
    "run_async",
    "serialize_audit_report",
    "with_readonly_session",
]


def add_common_audit_arguments(
    parser: argparse.ArgumentParser,
    *,
    default_fixtures: Path | None = None,
) -> None:
    """Añade opciones comunes: modo fixture hermético, salida y BD aislada."""
    parser.add_argument(
        "--fixtures",
        type=Path,
        default=default_fixtures or DEFAULT_FIXTURES_DIR,
        help="Directorio del paquete de fixtures sintéticos (modo hermético).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Ruta de salida del informe envuelto (JSON determinista).",
    )
    parser.add_argument(
        "--db",
        action="store_true",
        help="Lee BD aislada en modo solo lectura (no ejecuta migraciones).",
    )
    # Se aceptan para fallar cerrado de forma explícita si alguien intenta mutar.
    parser.add_argument("--write", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--migrate", action="store_true", help=argparse.SUPPRESS)


def reject_write_mode(args: argparse.Namespace) -> None:
    """Rechaza cualquier intento de escritura/migración en una auditoría."""
    if getattr(args, "write", False) or getattr(args, "migrate", False):
        raise SystemExit("audit_read_only_violation: write/migrate no permitido")


def fixture_manifest(fixtures_dir: Path) -> dict[str, Any]:
    """Carga y valida el manifiesto de fixtures sintéticos (fail-closed)."""
    manifest_path = Path(fixtures_dir) / "manifest.json"
    raw = load_json_file(manifest_path)
    if not isinstance(raw, Mapping):
        raise ValueError("fixture_manifest_invalid")
    required = {
        "fixtureClass": "SYNTHETIC_TECHNICAL",
        "isHistorical": False,
        "validatesPitHistory": False,
        "validatesEconomicResults": False,
    }
    for key, expected in required.items():
        value = raw.get(key)
        invalid = (
            value is not expected
            if isinstance(expected, bool)
            else value != expected
        )
        if invalid:
            raise ValueError(f"fixture_manifest_flag_invalid:{key}")
    if not str(raw.get("version") or "").strip():
        raise ValueError("fixture_manifest_version_missing")
    if not str(raw.get("seed") or "").strip():
        raise ValueError("fixture_manifest_seed_missing")
    return dict(raw)


def load_fixture_json(
    fixtures_dir: Path,
    relative_path: str,
    *,
    required_class: str | None = "SYNTHETIC_TECHNICAL",
) -> Any:
    """Carga un JSON del paquete de fixtures y exige etiqueta sintética si aplica."""
    path = Path(fixtures_dir) / relative_path
    raw = load_json_file(path)
    if isinstance(raw, Mapping) and required_class is not None:
        if "fixtureClass" in raw and raw.get("fixtureClass") != required_class:
            raise ValueError(f"fixture_class_invalid:{relative_path}")
    return raw


def require_synthetic_fixture(raw: Any, name: str = "fixture") -> dict[str, Any]:
    """Fail-closed: todo fixture debe declarar explícitamente su clase sintética.

    Nunca se acepta un fixture sin etiqueta como si fuera histórico/PIT real.
    """
    if not isinstance(raw, Mapping):
        raise ValueError(f"fixture_invalid:{name}")
    required = {
        "fixtureClass": "SYNTHETIC_TECHNICAL",
        "isHistorical": False,
        "validatesPitHistory": False,
        "validatesEconomicResults": False,
    }
    for key, expected in required.items():
        value = raw.get(key)
        invalid = (
            value is not expected
            if isinstance(expected, bool)
            else value != expected
        )
        if invalid:
            raise ValueError(f"fixture_flag_invalid:{name}:{key}")
    if not str(raw.get("version") or raw.get("fixtureVersion") or "").strip():
        raise ValueError(f"fixture_version_missing:{name}")
    if not str(raw.get("seed") or "").strip():
        raise ValueError(f"fixture_seed_missing:{name}")
    return dict(raw)


def auto_report(
    *,
    audit: str,
    checks: Sequence[Mapping[str, Any]],
    inputs: Mapping[str, Any] | None = None,
    issues: Sequence[Any] = (),
    not_measured: Sequence[str] = (),
    frozen: Mapping[str, Any] | None = None,
    pit: Mapping[str, Any] | None = None,
    code: Mapping[str, Any] | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Construye el cuerpo determinista del informe usando el contrato común."""
    base_inputs = {"inputHash": None}
    if inputs:
        base_inputs.update(dict(inputs))
    report = build_audit_report(
        audit=audit,
        checks=checks,
        run_id=run_id,
        code=code if code is not None else collect_code_metadata(),
        inputs=base_inputs,
        frozen=frozen,
        pit=pit,
        issues=issues,
        not_measured=not_measured,
    )
    # Versión propia del contrato AUTO, conservando el resto del esquema común.
    report["schemaVersion"] = AUTO_AUDIT_SCHEMA_VERSION
    report["auditContract"] = "dia-d-sim-audit-v1"
    return report


def canonical_json(report: Mapping[str, Any]) -> str:
    """Serialización canónica estable para hashing (claves ordenadas, compacta)."""
    return json.dumps(
        report,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )


def auto_body_hash(report: Mapping[str, Any]) -> str:
    """SHA-256 reproducible del cuerpo determinista del informe."""
    return "sha256:" + hashlib.sha256(
        canonical_json(report).encode("utf-8")
    ).hexdigest()


def evidence_envelope(
    report: Mapping[str, Any],
    *,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Envoltura externa con hash de evidencia y fecha UTC (fuera del cuerpo)."""
    stamp = generated_at or datetime.now(UTC)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("generated_at_timezone_required")
    return {
        "schemaVersion": f"{AUTO_AUDIT_SCHEMA_VERSION}-envelope",
        "evidenceHash": auto_body_hash(report),
        "generatedAtUtc": stamp.astimezone(UTC).isoformat(),
        "report": dict(report),
    }


def emit_auto_report(
    report: Mapping[str, Any],
    out: Path | None,
    *,
    generated_at: datetime | None = None,
) -> int:
    """Emite envoltura JSON determinista y devuelve el exit code estricto."""
    envelope = evidence_envelope(report, generated_at=generated_at)
    text = json.dumps(
        envelope,
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        default=str,
    ) + "\n"
    if out is not None:
        out_path = Path(out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return exit_code_for(report.get("overall"))

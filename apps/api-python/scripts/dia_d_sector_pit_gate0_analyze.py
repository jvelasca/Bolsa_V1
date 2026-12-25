#!/usr/bin/env python3
"""Análisis Gate 0 automatizado tras completar el dataset sectorial PIT.

Invoca en subproceso, dos pasadas por auditoría y en solo lectura, los scripts
existentes de Gate 0 DÍA-D sobre el universo indicado (por defecto la LISTA
ESTUDIO):

- ``dia_d_sim_pit_preflight.py``
- ``sim_walk_pit_integrity_audit.py``
- ``sim_walk_identity_audit.py``
- ``sim_walk_causality_audit.py``

Compara las salidas de ambas pasadas (SHA-256 del informe JSON) para acreditar
determinismo y escribe ``<out-dir>/manifest.json`` con el veredicto Gate 0.
No ejecuta migraciones ni escribe en base de datos: los subprocesos son
auditorías de solo lectura y el único efecto es escribir informes en
``--out-dir``.

Código de salida ``0`` solo si las cuatro auditorías quedan en ``PASS``, con
código de proceso ``0`` y salidas deterministas; ``2`` en cualquier otro caso
(incluida la causalidad ``NOT_RUN`` cuando no se aporta un pack real).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _dia_d_sim_audit_common as audit_common  # noqa: E402

logger = logging.getLogger("dia_d_sector_pit_gate0_analyze")

GATE0_ANALYSIS_SCHEMA_VERSION = "dia-d-sector-pit-gate0-analysis-v1"
PASSES_PER_AUDIT = 2


@dataclass(frozen=True, slots=True)
class AuditSpec:
    name: str
    script: str
    report_kind: str


AUDIT_SPECS: tuple[AuditSpec, ...] = (
    AuditSpec("preflight", "dia_d_sim_pit_preflight.py", "preflight"),
    AuditSpec("pit_integrity", "sim_walk_pit_integrity_audit.py", "audit"),
    AuditSpec("identity", "sim_walk_identity_audit.py", "audit"),
    AuditSpec("causality", "sim_walk_causality_audit.py", "audit"),
)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Análisis Gate 0 automatizado (preflight + auditorías, doble pasada y manifest)"
        )
    )
    parser.add_argument("--t0", type=str, required=True, help="Fecha de corte YYYY-MM-DD")
    audit_common.add_universe_arguments(parser, required=False)
    parser.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        help="Directorio donde se escriben informes, logs y manifest.json",
    )
    parser.add_argument(
        "--python",
        type=str,
        default=sys.executable,
        help="Intérprete Python para los subprocesos (por defecto el actual)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=600.0,
        help="Timeout en segundos por subproceso (por defecto 600)",
    )
    args = parser.parse_args(argv)
    if audit_common.universe_mode_from_args(args) is None:
        args.estudio = True
    return args


def _universe_cli_arguments(args: argparse.Namespace) -> list[str]:
    mode = audit_common.universe_mode_from_args(args)
    if mode == "value":
        return ["--value-symbol", str(args.value_symbol)]
    if mode == "estudio":
        return ["--estudio"]
    if mode == "explicit":
        return ["--universe", str(args.universe)]
    raise ValueError("universe_mode_missing")


def _universe_source(args: argparse.Namespace) -> str | None:
    mode = audit_common.universe_mode_from_args(args)
    if mode == "value":
        return "argument:--value-symbol"
    if mode == "estudio":
        return f"lista:{audit_common.ESTUDIO_LIST_ID}"
    if mode == "explicit":
        return "argument:--universe"
    return None


def _serialize(payload: Mapping[str, Any]) -> str:
    return (
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n"
    )


def extract_audit_status(spec: AuditSpec, report: object) -> str:
    """Estado de una auditoría a partir de su informe; desconocido falla cerrado."""
    from bolsa_application.dia_d_sim_audit import normalize_status

    if not isinstance(report, Mapping):
        return "FAIL"
    if spec.report_kind == "preflight":
        return "PASS" if report.get("ok") is True else "FAIL"
    try:
        return normalize_status(report.get("overall"))
    except ValueError:
        return "FAIL"


def _preflight_summary(report: object) -> dict[str, Any]:
    if not isinstance(report, Mapping):
        return {"ok": False, "instrumentCount": 0, "instrumentsWithGaps": 0, "gapCounts": {}}
    instruments = report.get("instruments")
    rows = instruments if isinstance(instruments, list) else []
    gap_counts: Counter[str] = Counter()
    with_gaps = 0
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        gaps = row.get("gaps")
        if isinstance(gaps, list) and gaps:
            with_gaps += 1
            for gap in gaps:
                gap_counts[str(gap)] += 1
    global_gaps = report.get("gaps")
    if isinstance(global_gaps, list):
        for gap in global_gaps:
            gap_counts[str(gap)] += 1
    return {
        "ok": report.get("ok") is True,
        "instrumentCount": len(rows),
        "instrumentsWithGaps": with_gaps,
        "gapCounts": {key: gap_counts[key] for key in sorted(gap_counts)},
    }


def _audit_summary(spec: AuditSpec, report: object, status: str) -> dict[str, Any]:
    if spec.report_kind == "preflight":
        return _preflight_summary(report)
    checks = report.get("checks") if isinstance(report, Mapping) else None
    check_count = len(checks) if isinstance(checks, list) else 0
    return {"overall": status, "checkCount": check_count}


def _report_issues(report: object) -> list[Any]:
    if not isinstance(report, Mapping):
        return []
    issues = report.get("issues")
    return list(issues) if isinstance(issues, list) else []


def _report_not_measured(report: object) -> list[str]:
    if not isinstance(report, Mapping):
        return []
    raw = report.get("notMeasured")
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw if str(item).strip()]


def _report_schema_version(report: object) -> str | None:
    if not isinstance(report, Mapping):
        return None
    raw = report.get("schemaVersion")
    return str(raw) if raw is not None else None


def _run_audit_pass(
    *,
    command: list[str],
    log_path: Path,
    runner: Callable[..., Any],
    timeout: float,
) -> tuple[int, str, str]:
    try:
        proc = runner(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        returncode = int(getattr(proc, "returncode", 2))
        stdout = str(getattr(proc, "stdout", "") or "")
        stderr = str(getattr(proc, "stderr", "") or "")
    except Exception as exc:  # noqa: BLE001 - fallo de ejecución se registra y cierra en rojo
        returncode = 2
        stdout = ""
        stderr = f"runner_error: {exc}"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(
        f"exit_code={returncode}\n--- stdout ---\n{stdout}\n--- stderr ---\n{stderr}\n",
        encoding="utf-8",
    )
    return returncode, stdout, stderr


def _read_report(out_path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not out_path.exists():
        return None, None
    raw = out_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        parsed = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, digest
    if not isinstance(parsed, dict):
        return None, digest
    return parsed, digest


def run_gate0_analysis(
    *,
    t0: str,
    universe_args: Sequence[str],
    universe_mode: str | None,
    universe_source: str | None,
    out_dir: Path,
    python_executable: str = sys.executable,
    runner: Callable[..., Any] = subprocess.run,
    timeout: float = 600.0,
    code_metadata: Mapping[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    """Ejecuta la doble pasada de auditorías Gate 0 y consolida el manifest."""
    from bolsa_application.dia_d_sim_audit import aggregate_status

    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    code = (
        dict(code_metadata)
        if code_metadata is not None
        else audit_common.collect_code_metadata()
    )
    audits: dict[str, Any] = {}
    statuses: list[str] = []
    all_deterministic = True
    top_issues: list[str] = []
    not_measured: set[str] = set()

    for spec in AUDIT_SPECS:
        script_path = _SCRIPT_DIR / spec.script
        hashes: dict[str, str | None] = {}
        exit_codes: list[int] = []
        reports: list[dict[str, Any] | None] = []
        for pass_index in range(1, PASSES_PER_AUDIT + 1):
            out_path = target_dir / f"{spec.name}-pass{pass_index}.json"
            log_path = target_dir / f"{spec.name}-pass{pass_index}.log"
            command = [
                python_executable,
                str(script_path),
                "--t0",
                t0,
                *universe_args,
                "--out",
                str(out_path),
            ]
            returncode, _, _ = _run_audit_pass(
                command=command,
                log_path=log_path,
                runner=runner,
                timeout=timeout,
            )
            exit_codes.append(returncode)
            report, digest = _read_report(out_path)
            reports.append(report)
            hashes[f"pass{pass_index}"] = digest

        first_report = reports[0] if reports else None
        status = extract_audit_status(spec, first_report)
        if any(code_value != 0 for code_value in exit_codes) and status == "PASS":
            status = "FAIL"
        deterministic = (
            hashes.get("pass1") is not None
            and hashes.get("pass2") is not None
            and hashes.get("pass1") == hashes.get("pass2")
            and len(exit_codes) == PASSES_PER_AUDIT
            and exit_codes[0] == exit_codes[1]
            and first_report is not None
        )
        if not deterministic:
            all_deterministic = False

        audit_issues = _report_issues(first_report)
        audit_not_measured = _report_not_measured(first_report)
        not_measured.update(audit_not_measured)
        if status != "PASS":
            top_issues.append(f"{spec.name}:{status}")
        if not deterministic:
            top_issues.append(f"{spec.name}:non_deterministic")
        for issue in audit_issues:
            top_issues.append(f"{spec.name}:{issue}")

        statuses.append(status)
        audits[spec.name] = {
            "script": spec.script,
            "status": status,
            "deterministic": deterministic,
            "exitCodes": exit_codes,
            "hashes": {
                "pass1": hashes.get("pass1"),
                "pass2": hashes.get("pass2"),
            },
            "reportSchemaVersion": _report_schema_version(first_report),
            "summary": _audit_summary(spec, first_report, status),
            "issues": audit_issues,
            "notMeasured": audit_not_measured,
        }

    aggregated = aggregate_status(statuses)
    gate_status = aggregated if all_deterministic else "FAIL"
    manifest: dict[str, Any] = {
        "schemaVersion": GATE0_ANALYSIS_SCHEMA_VERSION,
        "t0": t0,
        "universeMode": universe_mode,
        "universeSource": universe_source,
        "code": code,
        "parameters": {
            "passesPerAudit": PASSES_PER_AUDIT,
            "universeArgs": list(universe_args),
        },
        "audits": audits,
        "deterministic": all_deterministic,
        "overall": gate_status,
        "verdict": "PASS" if gate_status == "PASS" else "NOT_PASSED",
        "issues": sorted(set(top_issues)),
        "notMeasured": sorted(not_measured),
    }
    (target_dir / "manifest.json").write_text(_serialize(manifest), encoding="utf-8")
    return (0 if gate_status == "PASS" else 2), manifest


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _parse_args(argv)
    try:
        t0 = audit_common.parse_t0(args.t0)
        universe_args = _universe_cli_arguments(args)
    except ValueError as exc:
        print(f"usage error: {exc}", file=sys.stderr)
        return 1
    if args.timeout <= 0:
        print("usage error: --timeout debe ser > 0", file=sys.stderr)
        return 1
    code, manifest = run_gate0_analysis(
        t0=t0,
        universe_args=universe_args,
        universe_mode=audit_common.universe_mode_from_args(args),
        universe_source=_universe_source(args),
        out_dir=args.out_dir,
        python_executable=str(args.python),
        timeout=float(args.timeout),
    )
    sys.stdout.write(_serialize(manifest))
    return code


if __name__ == "__main__":
    raise SystemExit(main())

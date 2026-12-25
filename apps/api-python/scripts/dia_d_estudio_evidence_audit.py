#!/usr/bin/env python3
"""Verificador offline de manifiestos SHA-256 SAN y BME-33.

Solo biblioteca estándar. No abre base de datos, API ni red.
Comprueba integridad de ficheros listados; no reejecuta el motor.

Uso:
    python apps/api-python/scripts/dia_d_estudio_evidence_audit.py
    python apps/api-python/scripts/dia_d_estudio_evidence_audit.py --package san
    python apps/api-python/scripts/dia_d_estudio_evidence_audit.py --package bme-33

Salida: 0 si todos los hashes coinciden; 2 si falla alguno.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_EVIDENCE_DIR = (
    REPO_ROOT / "docs" / "engineering" / "evidence" / "dia-d-estudio-2026-12-19"
)
PACKAGES = {
    "san": "san-evidence-manifest.json",
    "bme-33": "bme-33-evidence-manifest.json",
}
BINARY_SUFFIXES = {".png", ".pdf", ".jpg", ".jpeg", ".gif", ".webp"}


def _canonical_bytes(path: Path) -> bytes:
    raw = path.read_bytes()
    if path.suffix.lower() in BINARY_SUFFIXES:
        return raw
    return raw.replace(b"\r\n", b"\n")


def _load_manifest(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path.name}: el manifiesto no es un objeto JSON")
    return payload


def audit_manifest(evidence_dir: Path, manifest_name: str) -> dict[str, Any]:
    manifest_path = evidence_dir / manifest_name
    failures: list[dict[str, Any]] = []
    checks = 0

    def check(check_id: str, ok: bool, observed: Any) -> None:
        nonlocal checks
        checks += 1
        if not ok:
            failures.append({"id": check_id, "observed": observed})

    if not manifest_path.is_file():
        return {
            "ok": False,
            "manifest": manifest_name,
            "summary": {"checks": 1, "passed": 0, "failed": 1},
            "failures": [{"id": "manifest_missing", "observed": str(manifest_path)}],
        }

    manifest = _load_manifest(manifest_path)
    check(
        "schemaVersion",
        manifest.get("schemaVersion") == "dia-d-evidence-manifest-v1",
        manifest.get("schemaVersion"),
    )
    check("algorithm", manifest.get("algorithm") == "SHA-256", manifest.get("algorithm"))
    files = manifest.get("files")
    check("files_is_list", isinstance(files, list) and len(files) > 0, type(files).__name__)
    if not isinstance(files, list):
        files = []
    check("fileCount", manifest.get("fileCount") == len(files), manifest.get("fileCount"))

    seen: set[str] = set()
    for entry in files:
        if not isinstance(entry, dict):
            check("file_entry_object", False, type(entry).__name__)
            continue
        rel = str(entry.get("path") or "")
        check(f"path_safe:{rel}", bool(rel) and ".." not in Path(rel).parts and not Path(rel).is_absolute(), rel)
        check(f"path_unique:{rel}", rel not in seen, rel)
        seen.add(rel)
        target = evidence_dir / rel
        exists = target.is_file()
        check(f"exists:{rel}", exists, exists)
        if not exists:
            continue
        data = _canonical_bytes(target)
        check(f"bytes:{rel}", entry.get("bytes") == len(data), {"expected": entry.get("bytes"), "observed": len(data)})
        digest = hashlib.sha256(data).hexdigest()
        check(
            f"sha256:{rel}",
            entry.get("sha256") == digest,
            {"expected": entry.get("sha256"), "observed": digest},
        )

    verdict = manifest.get("verdict") if isinstance(manifest.get("verdict"), dict) else {}
    check("promotionAllowed_false", verdict.get("promotionAllowed") is False, verdict.get("promotionAllowed"))
    check("activationAllowed_false", verdict.get("activationAllowed") is False, verdict.get("activationAllowed"))

    failed = len(failures)
    return {
        "ok": failed == 0,
        "manifest": manifest_name,
        "packageId": manifest.get("packageId"),
        "summary": {"checks": checks, "passed": checks - failed, "failed": failed, "files": len(files)},
        "failures": failures,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, default=DEFAULT_EVIDENCE_DIR)
    parser.add_argument("--package", choices=["san", "bme-33", "all"], default="all")
    args = parser.parse_args(argv)

    names = list(PACKAGES.values()) if args.package == "all" else [PACKAGES[args.package]]
    reports = [audit_manifest(args.evidence_dir, name) for name in names]
    ok = all(item["ok"] for item in reports)
    print(json.dumps({"ok": ok, "reports": reports}, indent=2, ensure_ascii=False))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())

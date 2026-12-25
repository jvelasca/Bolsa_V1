"""Tests del verificador offline de evidencia DÍA-D de BBVA."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import shutil
import sys
from typing import Any

_ROOT = pathlib.Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "apps" / "api-python" / "scripts" / "dia_d_bbva_evidence_audit.py"
_EVIDENCE = (
    _ROOT / "docs" / "engineering" / "evidence" / "dia-d-estudio-2026-12-19"
)


def _load() -> Any:
    name = "dia_d_bbva_evidence_audit"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _copy_package(module: Any, dst: pathlib.Path) -> pathlib.Path:
    evidence = dst / "bbva-evidence"
    evidence.mkdir(parents=True)
    for name in (*module.REQUIRED_FILES, module.DEFAULT_MANIFEST_NAME):
        shutil.copyfile(_EVIDENCE / name, evidence / name)
    return evidence


def test_real_bbva_evidence_passes() -> None:
    module = _load()
    report = module.audit_evidence(_EVIDENCE)
    assert report["ok"] is True
    assert report["failures"] == []
    assert report["summary"]["matrixCases"] == 4
    assert report["summary"]["checks"] >= 100
    assert report["summary"]["failed"] == 0
    assert [row["runId"] for row in report["matrix"]] == [
        "83213f484666475ab1b3fedd2",
        "9cd553ffdce14ccf8d56a3e53",
        "d4a4e028dd4a4f98970f0f6e2",
        "952f4c76be0343c086f1bb67c",
    ]


def test_crlf_and_lf_text_hash_the_same(tmp_path: pathlib.Path) -> None:
    module = _load()
    lf = tmp_path / "lf.json"
    crlf = tmp_path / "crlf.json"
    lf.write_bytes(b'{"a":1}\n')
    crlf.write_bytes(b'{"a":1}\r\n')
    assert module.file_hash(lf) == module.file_hash(crlf)


def test_windows_and_posix_basename_are_recognized() -> None:
    module = _load()
    assert module._basename_any(r"C:\Users\audit\bbva-sim-A-estudio_20.json") == "bbva-sim-A-estudio_20.json"
    assert module._basename_any("/tmp/audit/bbva-sim-A-estudio_20.json") == "bbva-sim-A-estudio_20.json"


def test_tampered_metric_fails_even_with_rehashed_manifest(
    tmp_path: pathlib.Path,
) -> None:
    module = _load()
    evidence = _copy_package(module, tmp_path)
    target_name = "bbva-sim-B-estudio_concentrado.json"
    target = evidence / target_name
    artifact = json.loads(target.read_text(encoding="utf-8"))
    artifact["summary"]["netReturnPct"] = 99.0
    target.write_text(
        json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    manifest_path = evidence / module.DEFAULT_MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(module.canonical_bytes(target)).hexdigest()
    for entry in manifest["files"]:
        if entry["path"] == target_name:
            entry["sha256"] = digest
            entry["bytes"] = target.stat().st_size
            break
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    report = module.audit_evidence(evidence)
    assert report["ok"] is False
    assert any("matrix.B.estudio_concentrado" in failure for failure in report["failures"])


def test_tampered_raw_file_without_manifest_update_fails(
    tmp_path: pathlib.Path,
) -> None:
    module = _load()
    evidence = _copy_package(module, tmp_path)
    target = evidence / "bbva-ui-sim-B-estudio-concentrado-2026-12-21.png"
    target.write_bytes(target.read_bytes() + b"\x00")
    report = module.audit_evidence(evidence)
    assert report["ok"] is False
    assert any("file.sha256[bbva-ui-sim-B-estudio-concentrado-2026-12-21.png]" in f for f in report["failures"])

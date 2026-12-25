"""A-10 — pruebas de las cuatro CLI de auditoría AUTO (fixtures y adversariales).

Cubre:
* ejecución limpia sobre el paquete sintético etiquetado (exit 0 / overall PASS);
* idempotencia (dos ejecuciones ⇒ mismo ``evidenceHash``);
* contrato de informe: sin checks ⇒ NOT_RUN, skipped inválido ⇒ error, notMeasured ⇒
  INCONCLUSIVE y exit 2;
* adversariales: fixture ausente/malformado, mutaciones futuras, OHLCV corrupto,
  identidad ambigua/huérfana, serie de indicadores manipulada y rechazo de
  ``--write`` / ``--migrate``.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from bolsa_application.dia_d_sim_audit import (
    aggregate_status,
    build_audit_report,
    exit_code_for,
    make_check,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_FIXTURES = _REPO_ROOT / "tests" / "fixtures" / "auto-wave1"
_SCRIPTS = _REPO_ROOT / "apps" / "api-python" / "scripts"
_SCRIPTS_NAMES = (
    "auto_data_integrity_audit.py",
    "auto_identity_audit.py",
    "auto_lookahead_audit.py",
    "auto_indicator_audit.py",
)


def _run(
    script_name: str,
    *args: str,
    timeout: int = 120,
) -> tuple[int, dict[str, Any], str]:
    proc = subprocess.run(
        [sys.executable, str(_SCRIPTS / script_name), *args],
        cwd=str(_REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        check=False,
    )
    payload: dict[str, Any] = {}
    if proc.stdout.strip():
        payload = json.loads(proc.stdout)
    return proc.returncode, payload, proc.stderr


def _mutate(path: Path, mutator: Callable[[dict[str, Any]], None]) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    mutator(data)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


@pytest.mark.parametrize("script_name", _SCRIPTS_NAMES)
def test_clean_fixture_passes_exit_zero_and_is_deterministic(script_name: str) -> None:
    code, payload, stderr = _run(script_name)
    assert code == 0, stderr
    envelope = payload
    assert envelope["schemaVersion"].endswith("-envelope")
    assert str(envelope["evidenceHash"]).startswith("sha256:")
    report = envelope["report"]
    assert report["overall"] == "PASS"
    assert report["schemaVersion"] == "auto-audit-v1"
    assert report["checks"], "un informe PASS no puede tener checks vacíos"
    assert all(check["status"] == "PASS" for check in report["checks"])
    assert report["inputs"]["inputHash"]
    # Idempotencia: dos ejecuciones producen el mismo hash de cuerpo.
    code2, payload2, _ = _run(script_name)
    assert code2 == 0
    assert payload2["evidenceHash"] == envelope["evidenceHash"]
    assert payload2["report"] == report


@pytest.mark.parametrize("script_name", _SCRIPTS_NAMES)
def test_missing_fixture_fails_closed_exit_two(script_name: str, tmp_path: Path) -> None:
    code, payload, _ = _run(script_name, "--fixtures", str(tmp_path / "no-existe"))
    assert code == 2
    assert payload["report"]["overall"] == "FAIL"
    assert payload["report"]["checks"]


@pytest.mark.parametrize("script_name", _SCRIPTS_NAMES)
def test_malformed_fixture_fails_closed_exit_two(script_name: str, tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    shutil.copytree(_FIXTURES, fixtures)
    (fixtures / "manifest.json").write_text("{not-json", encoding="utf-8")
    code, payload, _ = _run(script_name, "--fixtures", str(fixtures))
    assert code == 2
    assert payload["report"]["overall"] == "FAIL"


@pytest.mark.parametrize("script_name", _SCRIPTS_NAMES)
@pytest.mark.parametrize("flag", ["--write", "--migrate"])
def test_write_or_migrate_is_rejected(script_name: str, flag: str) -> None:
    code, payload, _ = _run(script_name, flag)
    assert code == 2
    assert payload["report"]["overall"] == "FAIL"
    assert any(
        "audit_read_only_violation" in str(issue)
        for issue in payload["report"].get("issues", [])
    )


def test_report_contract_rejects_empty_and_skipped_as_pass() -> None:
    empty = build_audit_report(audit="x", checks=[])
    assert empty["overall"] == "NOT_RUN"
    assert exit_code_for(empty["overall"]) == 2
    assert aggregate_status([]) == "NOT_RUN"

    with pytest.raises(ValueError, match="audit_status_invalid"):
        make_check("C", "SKIPPED", expected="ok", observed="ko")

    pass_check = make_check("C", "PASS", expected="ok", observed="ok")
    degraded = build_audit_report(
        audit="x",
        checks=[pass_check],
        not_measured=["missing_real_data"],
    )
    assert degraded["overall"] == "INCONCLUSIVE"
    assert exit_code_for(degraded["overall"]) == 2


def test_data_integrity_detects_corrupt_ohlcv_and_quality_tamper(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    shutil.copytree(_FIXTURES, fixtures)

    def corrupt_ohlcv(data: dict[str, Any]) -> None:
        rows = data["bars"]["inst-bbva-es"]
        dup = dict(rows[0])
        rows.append(dup)
        rows[1]["close"] = -5.0

    _mutate(fixtures / "ohlcv_clean.json", corrupt_ohlcv)
    code, payload, _ = _run(
        "auto_data_integrity_audit.py", "--fixtures", str(fixtures)
    )
    assert code == 2
    report = payload["report"]
    assert report["overall"] == "FAIL"
    checks = {check["id"]: check for check in report["checks"]}
    oh = checks["AUTO-DI-OHLCV-inst-bbva-es"]
    assert oh["status"] == "FAIL"
    codes = {issue["code"] for issue in oh["evidence"]["issues"]}
    assert "duplicate_bar" in codes
    assert "price_non_positive" in codes
    assert all("rowIndex" in issue for issue in oh["evidence"]["issues"])

    # Contrato de calidad manipulado: null presentado como available ⇒ FAIL.
    fixtures2 = tmp_path / "fixtures2"
    shutil.copytree(_FIXTURES, fixtures2)

    def tamper_quality(data: dict[str, Any]) -> None:
        for case in data["cases"]:
            if case["id"] == "null_value":
                # Intento adversarial de convertir null en 0.
                case["rawValue"] = 0

    _mutate(fixtures2 / "quality_cases.json", tamper_quality)
    code, payload, _ = _run(
        "auto_data_integrity_audit.py", "--fixtures", str(fixtures2)
    )
    assert code == 2
    checks = {check["id"]: check for check in payload["report"]["checks"]}
    assert checks["AUTO-DQ-null_value"]["status"] == "FAIL"
    issues = " ".join(str(item) for item in checks["AUTO-DQ-null_value"]["evidence"]["issues"])
    assert "null_must_be_none" in issues or "contract_error" in issues


def test_identity_audit_detects_ambiguous_and_orphan_references(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    shutil.copytree(_FIXTURES, fixtures)

    def mutate(data: dict[str, Any]) -> None:
        data["journal"].append({"decisionId": "dec-x", "symbol": "BBVA", "action": "HOLD"})
        data["fills"][0]["instrumentId"] = "inst-inexistente"
        data["candidates"][0]["instrumentId"] = "INST-SAN-ES"

    _mutate(fixtures / "identity_chain.json", mutate)
    code, payload, _ = _run("auto_identity_audit.py", "--fixtures", str(fixtures))
    assert code == 2
    report = payload["report"]
    assert report["overall"] == "FAIL"
    joined = " ".join(str(item) for item in report["issues"])
    assert "identity_resolution_ambiguous" in joined
    assert "identity_instrument_orphan" in joined
    assert "identity_instrument_casing" in joined


def test_identity_audit_detects_missing_or_unavailable_layer(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    shutil.copytree(_FIXTURES, fixtures)

    def mutate(data: dict[str, Any]) -> None:
        data["layerStatus"]["bindings"] = "unavailable"
        data.pop("fills")

    _mutate(fixtures / "identity_chain.json", mutate)
    code, payload, _ = _run("auto_identity_audit.py", "--fixtures", str(fixtures))
    assert code == 2
    report = payload["report"]
    assert report["overall"] == "FAIL"
    joined = " ".join(str(item) for item in report["issues"])
    assert "identity_layer_unavailable:bindings" in joined
    assert "identity_layer_missing:fills" in joined


def test_lookahead_audit_detects_future_mutations(tmp_path: Path) -> None:
    # Barra futura respecto al corte en OHLCV.
    fixtures = tmp_path / "f-bars"
    shutil.copytree(_FIXTURES, fixtures)

    def future_bar(data: dict[str, Any]) -> None:
        row = dict(data["bars"]["inst-san-es"][-1])
        row["timestamp"] = "2026-03-02T17:30:00+01:00"
        data["bars"]["inst-san-es"].append(row)

    _mutate(fixtures / "ohlcv_clean.json", future_bar)
    code, payload, _ = _run("auto_lookahead_audit.py", "--fixtures", str(fixtures))
    assert code == 2
    checks = {check["id"]: check for check in payload["report"]["checks"]}
    assert checks["AUTO-LA-BARS-inst-san-es-FUTURE"]["status"] == "FAIL"

    # Observación sectorial futura inyectada en el fixture.
    fixtures_sector = tmp_path / "f-sector"
    shutil.copytree(_FIXTURES, fixtures_sector)

    def future_sector(data: dict[str, Any]) -> None:
        data["sectorObservations"].append(
            {
                "instrumentId": "inst-bbva-es",
                "sector": "MUTATED_FUTURE",
                "asOf": "2026-03-01",
            }
        )

    _mutate(fixtures_sector / "identity_chain.json", future_sector)
    code, payload, _ = _run(
        "auto_lookahead_audit.py", "--fixtures", str(fixtures_sector)
    )
    assert code == 2
    checks = {check["id"]: check for check in payload["report"]["checks"]}
    assert checks["AUTO-LA-SECTOR-CAUSALITY"]["status"] == "FAIL"

    # Punto de indicador posterior al corte.
    fixtures_ind = tmp_path / "f-ind"
    shutil.copytree(_FIXTURES, fixtures_ind)

    def future_indicator(data: dict[str, Any]) -> None:
        data["series"].append(
            {"timestamp": "2026-03-02T17:30:00+01:00", "close": 999.0, "volume": 10}
        )

    _mutate(fixtures_ind / "indicators_cases.json", future_indicator)
    code, payload, _ = _run(
        "auto_lookahead_audit.py", "--fixtures", str(fixtures_ind)
    )
    assert code == 2
    checks = {check["id"]: check for check in payload["report"]["checks"]}
    assert checks["AUTO-LA-INDICATORS-MUTATION"]["status"] == "FAIL"


def test_indicator_audit_detects_manipulated_series(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    shutil.copytree(_FIXTURES, fixtures)

    def manipulate(data: dict[str, Any]) -> None:
        data["series"][3]["timestamp"] = data["series"][2]["timestamp"]
        data["series"][1]["close"] = -1.0

    _mutate(fixtures / "indicators_cases.json", manipulate)
    code, payload, _ = _run(
        "auto_indicator_audit.py", "--fixtures", str(fixtures)
    )
    assert code == 2
    report = payload["report"]
    assert report["overall"] == "FAIL"
    checks = {check["id"]: check for check in report["checks"]}
    assert checks["AUTO-IND-SERIES"]["status"] == "FAIL"
    joined = " ".join(str(item) for item in checks["AUTO-IND-SERIES"]["evidence"]["issues"])
    assert "timestamp_duplicate" in joined
    assert "close_non_positive" in joined
    # Sin serie íntegra no se simula un PASS de warmup/truncamiento.
    assert "AUTO-IND-WARMUP" not in checks


def test_indicator_audit_detects_future_boundary_mutation(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    shutil.copytree(_FIXTURES, fixtures)

    def future_point(data: dict[str, Any]) -> None:
        data["series"].append(
            {"timestamp": "2026-03-02T17:30:00+01:00", "close": 500.0, "volume": 10}
        )

    _mutate(fixtures / "indicators_cases.json", future_point)
    code, payload, _ = _run(
        "auto_indicator_audit.py", "--fixtures", str(fixtures)
    )
    assert code == 2
    checks = {check["id"]: check for check in payload["report"]["checks"]}
    assert checks["AUTO-IND-FUTURE-BOUNDARY"]["status"] == "FAIL"


def test_audit_output_file_matches_stdout(tmp_path: Path) -> None:
    out = tmp_path / "out.json"
    code, payload, _ = _run("auto_identity_audit.py", "--out", str(out))
    assert code == 0
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["evidenceHash"] == payload["evidenceHash"]
    assert written["report"] == payload["report"]

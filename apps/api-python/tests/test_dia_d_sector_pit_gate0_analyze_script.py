"""Gate 0 — orquestador de análisis del dataset sectorial PIT (doble pasada)."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
from types import SimpleNamespace
from typing import Any, cast

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[3]
_SCRIPTS = _ROOT / "apps" / "api-python" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

_CODE = {"sha": "deadbeef", "packageVersion": "2.11.247-beta", "dirty": False}


def _load(name: str) -> Any:
    path = _SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def analyze_script() -> Any:
    return _load("dia_d_sector_pit_gate0_analyze")


def _preflight_report(ok: bool = True, gaps: list[str] | None = None) -> dict[str, Any]:
    instruments = [
        {"key": "AI", "gaps": list(gaps or [])},
        {"key": "OR", "gaps": []},
    ]
    return {
        "schemaVersion": "dia-d-sim-pit-preflight-v1",
        "ok": ok,
        "t0": "2026-11-02",
        "gaps": [],
        "instruments": instruments,
    }


def _audit_report(name: str, overall: str = "PASS", **extra: Any) -> dict[str, Any]:
    report: dict[str, Any] = {
        "schemaVersion": "dia-d-sim-audit-v1",
        "audit": name,
        "overall": overall,
        "checks": [{"id": f"G0-{name.upper()}-01", "status": overall}],
        "issues": [] if overall == "PASS" else [f"motivo_{name}"],
        "notMeasured": [] if overall == "PASS" else [f"no_medido_{name}"],
    }
    report.update(extra)
    return report


def _default_reports() -> dict[str, dict[str, Any]]:
    return {
        "dia_d_sim_pit_preflight.py": _preflight_report(),
        "sim_walk_pit_integrity_audit.py": _audit_report("pit_integrity"),
        "sim_walk_identity_audit.py": _audit_report("identity"),
        "sim_walk_causality_audit.py": _audit_report("causality"),
    }


def _make_runner(
    calls: list[list[str]],
    *,
    reports: dict[str, dict[str, Any]] | None = None,
    returncodes: dict[str, int] | None = None,
    pass2_reports: dict[str, dict[str, Any]] | None = None,
    skip_write: set[str] | None = None,
) -> Any:
    base_reports = reports if reports is not None else _default_reports()
    codes = returncodes or {}
    skip = skip_write or set()

    def runner(command: list[str], **kwargs: Any) -> SimpleNamespace:
        calls.append(list(command))
        script = pathlib.Path(command[1]).name
        out_path = pathlib.Path(command[command.index("--out") + 1])
        pass_two = "pass2" in out_path.name
        if script not in skip:
            if pass_two and pass2_reports and script in pass2_reports:
                payload = pass2_reports[script]
            else:
                payload = base_reports[script]
            out_path.write_text(
                json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8"
            )
        return SimpleNamespace(
            returncode=codes.get(script, 0),
            stdout="ok",
            stderr="",
        )

    return runner


def _run(
    analyze_script: Any,
    tmp_path: pathlib.Path,
    runner: Any,
    **overrides: Any,
) -> tuple[int, dict[str, Any]]:
    kwargs: dict[str, Any] = {
        "t0": "2026-11-02",
        "universe_args": ["--estudio"],
        "universe_mode": "estudio",
        "universe_source": "lista:estudio",
        "out_dir": tmp_path,
        "python_executable": "python",
        "runner": runner,
        "timeout": 30.0,
        "code_metadata": _CODE,
    }
    kwargs.update(overrides)
    return cast(tuple[int, dict[str, Any]], analyze_script.run_gate0_analysis(**kwargs))


def test_analyze_script_has_no_db_writes_or_migrations() -> None:
    source = (_SCRIPTS / "dia_d_sector_pit_gate0_analyze.py").read_text(encoding="utf-8")
    for token in (
        "ensure_migrated(",
        "create_engine(",
        "create_readonly_database(",
        "insert_observations(",
        "create_all(",
    ):
        assert token not in source


def test_parse_args_defaults_estudio_and_universe_arguments(analyze_script: Any) -> None:
    default_args = analyze_script._parse_args(["--t0", "2026-11-02", "--out-dir", "out"])
    assert default_args.estudio is True
    assert analyze_script._universe_cli_arguments(default_args) == ["--estudio"]

    value_args = analyze_script._parse_args(
        ["--t0", "2026-11-02", "--value-symbol", "OR", "--out-dir", "out"]
    )
    assert analyze_script._universe_cli_arguments(value_args) == [
        "--value-symbol",
        "OR",
    ]

    explicit_args = analyze_script._parse_args(
        ["--t0", "2026-11-02", "--universe", "OR,SAN.MC", "--out-dir", "out"]
    )
    assert analyze_script._universe_cli_arguments(explicit_args) == [
        "--universe",
        "OR,SAN.MC",
    ]


def test_extract_audit_status_fails_closed(analyze_script: Any) -> None:
    preflight = analyze_script.AuditSpec(
        "preflight", "dia_d_sim_pit_preflight.py", "preflight"
    )
    audit = analyze_script.AuditSpec(
        "identity", "sim_walk_identity_audit.py", "audit"
    )
    assert analyze_script.extract_audit_status(preflight, {"ok": True}) == "PASS"
    assert analyze_script.extract_audit_status(preflight, {"ok": False}) == "FAIL"
    assert analyze_script.extract_audit_status(preflight, None) == "FAIL"
    assert analyze_script.extract_audit_status(audit, {"overall": "PASS"}) == "PASS"
    assert analyze_script.extract_audit_status(audit, {"overall": "NOT_RUN"}) == "NOT_RUN"
    assert analyze_script.extract_audit_status(audit, {}) == "FAIL"
    assert analyze_script.extract_audit_status(audit, {"overall": "raro"}) == "FAIL"


def test_all_pass_deterministic_manifest_and_artifacts(
    analyze_script: Any,
    tmp_path: pathlib.Path,
) -> None:
    calls: list[list[str]] = []
    code, manifest = _run(
        analyze_script, tmp_path, _make_runner(calls)
    )
    assert code == 0
    assert manifest["schemaVersion"] == analyze_script.GATE0_ANALYSIS_SCHEMA_VERSION
    assert manifest["overall"] == "PASS"
    assert manifest["verdict"] == "PASS"
    assert manifest["deterministic"] is True
    assert manifest["issues"] == []
    assert manifest["notMeasured"] == []
    assert manifest["t0"] == "2026-11-02"
    assert manifest["universeMode"] == "estudio"
    assert manifest["universeSource"] == "lista:estudio"
    assert manifest["code"] == _CODE
    assert set(manifest["audits"]) == {
        "preflight",
        "pit_integrity",
        "identity",
        "causality",
    }
    for name, entry in manifest["audits"].items():
        assert entry["status"] == "PASS", name
        assert entry["deterministic"] is True
        assert entry["exitCodes"] == [0, 0]
        assert entry["hashes"]["pass1"] == entry["hashes"]["pass2"]
        assert entry["hashes"]["pass1"] is not None
    assert manifest["audits"]["preflight"]["summary"] == {
        "ok": True,
        "instrumentCount": 2,
        "instrumentsWithGaps": 0,
        "gapCounts": {},
    }
    assert manifest["audits"]["identity"]["summary"]["checkCount"] == 1

    assert len(calls) == 8
    for command in calls:
        assert "--t0" in command
        assert command[command.index("--t0") + 1] == "2026-11-02"
        assert "--estudio" in command
        assert "--out" in command
    assert [pathlib.Path(command[1]).name for command in calls] == [
        "dia_d_sim_pit_preflight.py",
        "dia_d_sim_pit_preflight.py",
        "sim_walk_pit_integrity_audit.py",
        "sim_walk_pit_integrity_audit.py",
        "sim_walk_identity_audit.py",
        "sim_walk_identity_audit.py",
        "sim_walk_causality_audit.py",
        "sim_walk_causality_audit.py",
    ]
    for spec in analyze_script.AUDIT_SPECS:
        for pass_index in (1, 2):
            assert (tmp_path / f"{spec.name}-pass{pass_index}.json").exists()
            assert (tmp_path / f"{spec.name}-pass{pass_index}.log").exists()
    manifest_path = tmp_path / "manifest.json"
    assert json.loads(manifest_path.read_text(encoding="utf-8")) == manifest


def test_non_deterministic_pass_fails_gate(
    analyze_script: Any,
    tmp_path: pathlib.Path,
) -> None:
    calls: list[list[str]] = []
    runner = _make_runner(
        calls,
        pass2_reports={
            "sim_walk_identity_audit.py": _audit_report("identity", observed="distinto")
        },
    )
    code, manifest = _run(analyze_script, tmp_path, runner)
    assert code == 2
    assert manifest["deterministic"] is False
    assert manifest["overall"] == "FAIL"
    assert manifest["verdict"] == "NOT_PASSED"
    identity = manifest["audits"]["identity"]
    assert identity["deterministic"] is False
    assert identity["hashes"]["pass1"] != identity["hashes"]["pass2"]
    assert "identity:non_deterministic" in manifest["issues"]


def test_causality_not_run_keeps_gate_not_run(
    analyze_script: Any,
    tmp_path: pathlib.Path,
) -> None:
    calls: list[list[str]] = []
    reports = _default_reports()
    reports["sim_walk_causality_audit.py"] = _audit_report("causality", "NOT_RUN")
    runner = _make_runner(
        calls,
        reports=reports,
        returncodes={"sim_walk_causality_audit.py": 2},
    )
    code, manifest = _run(analyze_script, tmp_path, runner)
    assert code == 2
    assert manifest["overall"] == "NOT_RUN"
    assert manifest["verdict"] == "NOT_PASSED"
    assert manifest["audits"]["causality"]["status"] == "NOT_RUN"
    assert manifest["audits"]["causality"]["exitCodes"] == [2, 2]
    assert "causality:NOT_RUN" in manifest["issues"]
    assert "no_medido_causality" in manifest["notMeasured"]


def test_preflight_fail_has_priority_over_not_run(
    analyze_script: Any,
    tmp_path: pathlib.Path,
) -> None:
    calls: list[list[str]] = []
    reports = _default_reports()
    reports["dia_d_sim_pit_preflight.py"] = _preflight_report(
        ok=False, gaps=["sector_missing"]
    )
    reports["sim_walk_causality_audit.py"] = _audit_report("causality", "NOT_RUN")
    runner = _make_runner(
        calls,
        reports=reports,
        returncodes={
            "dia_d_sim_pit_preflight.py": 2,
            "sim_walk_causality_audit.py": 2,
        },
    )
    code, manifest = _run(analyze_script, tmp_path, runner)
    assert code == 2
    assert manifest["overall"] == "FAIL"
    assert manifest["audits"]["preflight"]["status"] == "FAIL"
    assert manifest["audits"]["preflight"]["summary"]["gapCounts"] == {
        "sector_missing": 1
    }


def test_missing_output_or_nonzero_exit_fail_closed(
    analyze_script: Any,
    tmp_path: pathlib.Path,
) -> None:
    calls: list[list[str]] = []
    runner = _make_runner(calls, skip_write={"sim_walk_causality_audit.py"})
    code, manifest = _run(analyze_script, tmp_path, runner)
    assert code == 2
    assert manifest["overall"] == "FAIL"
    causality = manifest["audits"]["causality"]
    assert causality["status"] == "FAIL"
    assert causality["deterministic"] is False
    assert causality["hashes"] == {"pass1": None, "pass2": None}
    assert "causality:FAIL" in manifest["issues"]

    calls_two: list[list[str]] = []
    runner_two = _make_runner(
        calls_two,
        returncodes={"sim_walk_identity_audit.py": 2},
    )
    code_two, manifest_two = _run(
        analyze_script, tmp_path / "second", runner_two
    )
    assert code_two == 2
    assert manifest_two["overall"] == "FAIL"
    assert manifest_two["audits"]["identity"]["status"] == "FAIL"


def test_main_invalid_t0_and_usage_error(
    analyze_script: Any,
    tmp_path: pathlib.Path,
) -> None:
    assert analyze_script.main(["--t0", "bad-date", "--out-dir", str(tmp_path)]) == 1


def test_main_defaults_to_estudio_and_emits_manifest(
    analyze_script: Any,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    captured: dict[str, Any] = {}

    def fake_run(**kwargs: Any) -> tuple[int, dict[str, Any]]:
        captured.update(kwargs)
        return 0, {"overall": "PASS", "t0": kwargs["t0"]}

    monkeypatch.setattr(analyze_script, "run_gate0_analysis", fake_run)
    code = analyze_script.main(
        ["--t0", " 2026-11-02 ", "--out-dir", str(tmp_path), "--python", "py"]
    )
    assert code == 0
    assert captured["t0"] == "2026-11-02"
    assert captured["universe_args"] == ["--estudio"]
    assert captured["universe_mode"] == "estudio"
    assert captured["universe_source"] == "lista:estudio"
    assert captured["out_dir"] == tmp_path
    assert captured["python_executable"] == "py"
    assert json.loads(capsys.readouterr().out)["overall"] == "PASS"

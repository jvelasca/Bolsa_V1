"""CLI del importador PIT FA v2: dry-run read-only y aplicación auditable."""

from __future__ import annotations

import copy
import importlib.util
import json
import pathlib
import sys
from types import SimpleNamespace
from typing import Any

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[3]
_SCRIPTS = _ROOT / "apps" / "api-python" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

_IID = "cmvqgdwd80007xn4gqshq1me7"
_CAPTURED = "2026-12-20T14:00:00Z"


def _load(name: str) -> Any:
    path = _SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def import_script() -> Any:
    return _load("dia_d_fa_pit_import")


def _row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "endDate": "2020-12-31",
        "availableAt": "2021-04-05",
        "availableAtSource": "cnmv_ifa_official_publication",
        "totalAssets": 37_333_720_000.0,
        "totalStockholderEquity": 3_528_479_000.0,
        "totalRevenue": 34_937_356_000.0,
        "netIncome": 574_005_000.0,
        "totalCashFromOperatingActivities": 1_141_688_000.0,
        "capitalExpenditures": -876_461_000.0,
    }
    row.update(overrides)
    return row


def _payload() -> dict[str, Any]:
    return {
        "instrumentId": _IID,
        "source": "cnmv_ifa_audited_annual_accounts",
        "sourceReference": "CNMV IFA registro 18826",
        "sourceVersion": "CNMV-IFA-ACS-2020",
        "retrievedAt": _CAPTURED,
        "pack": {
            "schemaVersion": "fa_statement_pack_v2",
            "capturedAt": _CAPTURED,
            "balanceSheetHistory": [_row(totalAssets=37_333_720_000.0)],
            "incomeStatementHistory": [_row(totalRevenue=34_937_356_000.0)],
            "cashflowStatementHistory": [
                _row(totalCashFromOperatingActivities=1_141_688_000.0)
            ],
        },
    }


class _FakeRow:
    def __init__(self, snapshot: dict[str, Any]) -> None:
        self.id = _IID
        self.profile_snapshot = snapshot


class _FakeSession:
    def __init__(self, state: dict[str, Any]) -> None:
        self._state = state
        self._calls = 0

    async def execute(self, statement: Any) -> Any:
        self._calls += 1
        if self._calls == 1:
            return SimpleNamespace(all=lambda: [(_IID,)])
        return SimpleNamespace(scalar_one_or_none=lambda: self._state["row"])

    async def commit(self) -> None:
        self._state["committed"] += 1

    async def rollback(self) -> None:
        self._state["rolled_back"] += 1


class _FakeFactory:
    def __init__(self, state: dict[str, Any]) -> None:
        self._state = state

    def __call__(self) -> Any:
        return self

    async def __aenter__(self) -> _FakeSession:
        return _FakeSession(self._state)

    async def __aexit__(self, *exc: Any) -> bool:
        return False


class _FakeEngine:
    def __init__(self, state: dict[str, Any]) -> None:
        self._state = state

    async def dispose(self) -> None:
        self._state["disposed"] += 1


def _install_fakes(
    import_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    *,
    initial_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from bolsa_infrastructure.database import migrations
    from bolsa_infrastructure.database import session as session_module

    snapshot = copy.deepcopy(
        initial_snapshot
        if initial_snapshot is not None
        else {
            "summaryProfile": {"sector": "Industrials"},
            "statementPack": {
                "schemaVersion": "fa_statement_pack_v1",
                "sector": "Industrials",
                "balanceSheetHistory": [
                    {"endDate": "2022-12-31", "totalAssets": 37_580_300_000.0}
                ],
            },
            "otherKey": {"keep": True},
        }
    )
    state: dict[str, Any] = {
        "row": _FakeRow(snapshot),
        "committed": 0,
        "rolled_back": 0,
        "disposed": 0,
        "migrated": 0,
    }
    engine = _FakeEngine(state)
    factory = _FakeFactory(state)

    monkeypatch.setattr(
        import_script.audit_common,
        "create_readonly_database",
        lambda: (engine, factory),
    )

    def fake_ensure_migrated() -> bool:
        state["migrated"] += 1
        return True

    def fake_get_settings() -> Any:
        return SimpleNamespace()

    fake_get_settings.cache_clear = lambda: None  # type: ignore[attr-defined]
    monkeypatch.setattr(migrations, "ensure_migrated", fake_ensure_migrated)
    monkeypatch.setattr("bolsa_infrastructure.config.get_settings", fake_get_settings)
    monkeypatch.setattr(session_module, "create_engine", lambda settings: engine)
    monkeypatch.setattr(session_module, "create_session_factory", lambda eng: factory)
    return state


def _write_input(tmp_path: pathlib.Path, payload: dict[str, Any] | None = None) -> pathlib.Path:
    input_path = tmp_path / "fa_vintages.json"
    input_path.write_text(
        json.dumps(payload if payload is not None else _payload()), encoding="utf-8"
    )
    return input_path


def test_dry_run_does_not_migrate_nor_write(
    import_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    from bolsa_infrastructure.database import migrations

    state = _install_fakes(import_script, monkeypatch)
    before = copy.deepcopy(state["row"].profile_snapshot)

    def fail_migrate() -> bool:
        raise AssertionError("--dry-run no debe ejecutar migraciones")

    monkeypatch.setattr(migrations, "ensure_migrated", fail_migrate)
    input_path = _write_input(tmp_path)
    out_path = tmp_path / "report.json"
    code = import_script.main(
        ["--input", str(input_path), "--dry-run", "--out", str(out_path)]
    )
    assert code == 0
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["ok"] is True
    assert report["dryRun"] is True
    assert report["applied"] is False
    assert report["appliedRows"] == 0
    assert report["counts"]["rowsAdded"] == 3
    assert len(report["rowsAdded"]) == 3
    assert len(report["inputSha256"]) == 64
    assert report["previousPackSha256"] is not None
    assert report["mergedPackSha256"] is not None
    assert report["mergedPackSha256"] != report["previousPackSha256"]
    assert state["migrated"] == 0
    assert state["committed"] == 0
    assert state["disposed"] == 1
    assert state["row"].profile_snapshot == before
    assert "appliedRows" in report


def test_apply_path_migrates_and_updates_only_statement_pack(
    import_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    state = _install_fakes(import_script, monkeypatch)
    input_path = _write_input(tmp_path)
    out_path = tmp_path / "report.json"
    code = import_script.main(["--input", str(input_path), "--out", str(out_path)])
    assert code == 0
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["ok"] is True
    assert report["dryRun"] is False
    assert report["applied"] is True
    assert report["appliedRows"] == 3
    assert report["counts"]["rowsAdded"] == 3
    assert len(report["rowsAdded"]) == 3
    assert state["migrated"] == 1
    assert state["committed"] == 1
    assert state["disposed"] == 1
    snapshot = state["row"].profile_snapshot
    assert snapshot["otherKey"] == {"keep": True}
    assert snapshot["summaryProfile"] == {"sector": "Industrials"}
    pack = snapshot["statementPack"]
    assert pack["schemaVersion"] == "fa_statement_pack_v2"
    assert pack["sector"] == "Industrials"
    assert pack["capturedAt"] == _CAPTURED
    assert len(pack["balanceSheetHistory"]) == 2  # legacy v1 + nueva v2
    assert pack["balanceSheetHistory"][0] == {
        "endDate": "2022-12-31",
        "totalAssets": 37_580_300_000.0,
    }

    # Segunda aplicación del mismo lote: idempotente, sin commit ni escritura.
    out2 = tmp_path / "report2.json"
    code2 = import_script.main(["--input", str(input_path), "--out", str(out2)])
    assert code2 == 0
    report2 = json.loads(out2.read_text(encoding="utf-8"))
    assert report2["ok"] is True
    assert report2["applied"] is False
    assert report2["appliedRows"] == 0
    assert report2["counts"]["rowsAdded"] == 0
    assert report2["rowsAdded"] == []
    assert report2["counts"]["duplicates"] == 3
    assert len(report2["duplicates"]) == 3
    assert state["committed"] == 1


def test_dry_run_blocked_batch_returns_2(
    import_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    state = _install_fakes(import_script, monkeypatch)
    payload = _payload()
    bad = dict(payload["pack"]["balanceSheetHistory"][0])
    bad.pop("availableAt")
    payload["pack"]["balanceSheetHistory"] = [bad]
    input_path = _write_input(tmp_path, payload)
    out_path = tmp_path / "report.json"
    code = import_script.main(
        ["--input", str(input_path), "--dry-run", "--out", str(out_path)]
    )
    assert code == 2
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["ok"] is False
    assert report["dryRun"] is True
    assert report["rejected"][0]["reasons"] == ["available_at_missing"]
    assert state["row"].profile_snapshot["statementPack"]["schemaVersion"] == "fa_statement_pack_v1"


def test_apply_conflict_returns_2_without_write(
    import_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    initial = {
        "statementPack": {
            "schemaVersion": "fa_statement_pack_v2",
            "capturedAt": "2026-12-20T10:00:00Z",
            "balanceSheetHistory": [
                {
                    "endDate": "2020-12-31",
                    "availableAt": "2021-04-05",
                    "availableAtSource": "cnmv_ifa_official_publication",
                    "totalAssets": 1.0,
                }
            ],
            "incomeStatementHistory": [],
            "cashflowStatementHistory": [],
        }
    }
    state = _install_fakes(import_script, monkeypatch, initial_snapshot=initial)
    before = copy.deepcopy(state["row"].profile_snapshot)
    input_path = _write_input(tmp_path)
    out_path = tmp_path / "report.json"
    code = import_script.main(["--input", str(input_path), "--out", str(out_path)])
    assert code == 2
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["ok"] is False
    assert report["applied"] is False
    assert report["conflicts"][0]["reason"] == "conflict_existing"
    assert state["committed"] == 0
    assert state["row"].profile_snapshot == before


def test_apply_unknown_instrument_returns_2(
    import_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    state = _install_fakes(import_script, monkeypatch)
    before = copy.deepcopy(state["row"].profile_snapshot)
    payload = _payload()
    payload["instrumentId"] = "ffffffffffffffffffffffff"
    input_path = _write_input(tmp_path, payload)
    out_path = tmp_path / "report.json"
    code = import_script.main(["--input", str(input_path), "--out", str(out_path)])
    assert code == 2
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["ok"] is False
    reasons = {item for entry in report["rejected"] for item in entry["reasons"]}
    assert "instrument_unknown:ffffffffffffffffffffffff" in reasons
    assert state["committed"] == 0
    assert state["row"].profile_snapshot == before

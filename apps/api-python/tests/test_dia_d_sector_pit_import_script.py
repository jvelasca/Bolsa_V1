"""Gate 0 — CLI del importador PIT de sector: dry-run sin migraciones ni escrituras."""

from __future__ import annotations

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

_IID = "02f4563312794f9a813d60f1a"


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
    return _load("dia_d_sector_pit_import")


def _input_rows() -> list[dict[str, Any]]:
    return [
        {
            "instrument_id": _IID,
            "as_of": "2025-12-31",
            "sector": "consumer cyclical",
            "source": "external_sector_history",
            "source_reference": "export:row=1",
            "source_version": "2025.1",
            "retrieved_at": "2026-01-02T10:00:00Z",
        }
    ]


def _install_fakes(
    import_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    *,
    concurrent_rows: list[Any] | None = None,
    inserted_override: int | None = None,
) -> dict[str, Any]:
    from bolsa_infrastructure.database import migrations
    from bolsa_infrastructure.database import session as session_module
    from bolsa_infrastructure.database.repositories import (
        instrument_sector_observation_repository as repo_module,
    )

    state: dict[str, Any] = {
        "inserted": [],
        "committed": 0,
        "rolled_back": 0,
        "disposed": 0,
        "migrated": 0,
        "list_calls": 0,
    }

    class FakeEngine:
        async def dispose(self) -> None:
            state["disposed"] += 1

    class FakeSession:
        async def execute(self, statement: Any) -> Any:
            return SimpleNamespace(all=lambda: [( _IID, )])

        async def commit(self) -> None:
            state["committed"] += 1

        async def rollback(self) -> None:
            state["rolled_back"] += 1

    class FakeFactory:
        def __call__(self) -> Any:
            return self

        async def __aenter__(self) -> Any:
            return FakeSession()

        async def __aexit__(self, *exc: Any) -> bool:
            return False

    class FakeRepo:
        def __init__(self, session: Any) -> None:
            self.session = session

        async def list_for_instruments(self, ids: list[str]) -> list[Any]:
            state["list_calls"] += 1
            if state["list_calls"] == 1:
                return []
            return list(concurrent_rows or [])

        async def insert_observations(self, rows: list[Any]) -> int:
            state["inserted"].extend(rows)
            if inserted_override is not None:
                return inserted_override
            return len(rows)

    engine = FakeEngine()
    factory = FakeFactory()

    monkeypatch.setattr(
        import_script.audit_common,
        "create_readonly_database",
        lambda: (engine, factory),
    )
    monkeypatch.setattr(
        repo_module,
        "SqlAlchemyInstrumentSectorObservationRepository",
        FakeRepo,
    )

    def fake_ensure_migrated() -> bool:
        state["migrated"] += 1
        return True

    def fake_get_settings() -> Any:
        return SimpleNamespace()

    fake_get_settings.cache_clear = lambda: None  # type: ignore[attr-defined]

    monkeypatch.setattr(migrations, "ensure_migrated", fake_ensure_migrated)
    monkeypatch.setattr(
        "bolsa_infrastructure.config.get_settings", fake_get_settings
    )
    monkeypatch.setattr(
        session_module, "create_engine", lambda settings: engine
    )
    monkeypatch.setattr(
        session_module, "create_session_factory", lambda eng: factory
    )
    return state


def _write_input(tmp_path: pathlib.Path) -> pathlib.Path:
    input_path = tmp_path / "observaciones_sector.json"
    input_path.write_text(json.dumps(_input_rows()), encoding="utf-8")
    return input_path


def test_dry_run_does_not_migrate_nor_insert(
    import_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    from bolsa_infrastructure.database import migrations

    state = _install_fakes(import_script, monkeypatch)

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
    assert len(report["toInsert"]) == 1
    assert report["toInsert"][0]["instrumentId"] == _IID
    assert "inserted" not in report
    assert state["inserted"] == []
    assert state["committed"] == 0
    assert state["disposed"] == 1


def test_apply_path_migrates_and_inserts(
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
    assert report["dryRun"] is False
    assert report["applied"] is True
    assert report["inserted"] == 1
    assert state["migrated"] == 1
    assert len(state["inserted"]) == 1
    assert state["inserted"][0].instrument_id == _IID
    assert state["committed"] == 1
    assert state["disposed"] == 1


def test_dry_run_blocked_batch_returns_2(
    import_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    _install_fakes(import_script, monkeypatch)
    input_path = tmp_path / "bad.json"
    bad_rows = _input_rows()
    bad_rows[0]["source"] = "instruments.sector"
    input_path.write_text(json.dumps(bad_rows), encoding="utf-8")
    out_path = tmp_path / "report.json"
    code = import_script.main(
        ["--input", str(input_path), "--dry-run", "--out", str(out_path)]
    )
    assert code == 2
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["ok"] is False
    assert report["dryRun"] is True
    assert report["rejected"][0]["reasons"] == [
        "backdating_from_current_catalog_forbidden"
    ]


def test_concurrent_identical_insert_is_idempotent_duplicate(
    import_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    concurrent = SimpleNamespace(
        instrument_id=_IID,
        as_of="2025-12-31",
        sector="consumer cyclical",
        source="external_sector_history",
        source_reference="export:row=1",
        source_version="2025.1",
    )
    state = _install_fakes(
        import_script,
        monkeypatch,
        concurrent_rows=[concurrent],
        inserted_override=0,
    )
    input_path = _write_input(tmp_path)
    out_path = tmp_path / "report.json"
    code = import_script.main(["--input", str(input_path), "--out", str(out_path)])
    assert code == 0
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["ok"] is True
    assert report["applied"] is False
    assert report["inserted"] == 0
    assert report["duplicates"][-1]["reason"] == "duplicate_concurrent"
    assert report["conflicts"] == []
    assert state["committed"] == 1
    assert state["rolled_back"] == 0


def test_concurrent_differing_insert_blocks_with_exit_2_and_rolls_back(
    import_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    concurrent = SimpleNamespace(
        instrument_id=_IID,
        as_of="2025-12-31",
        sector="technology",
        source="other_source",
        source_reference="export:other:row=1",
        source_version="2026.1",
    )
    state = _install_fakes(
        import_script,
        monkeypatch,
        concurrent_rows=[concurrent],
        inserted_override=0,
    )
    input_path = _write_input(tmp_path)
    out_path = tmp_path / "report.json"
    code = import_script.main(["--input", str(input_path), "--out", str(out_path)])
    assert code == 2
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["ok"] is False
    assert report["applied"] is False
    assert report["inserted"] == 0
    assert report["conflicts"][-1]["reason"] == "conflict_concurrent"
    assert report["conflicts"][-1]["existingSector"] == "technology"
    assert report["conflicts"][-1]["incomingSector"] == "consumer cyclical"
    assert state["committed"] == 0
    assert state["rolled_back"] == 1

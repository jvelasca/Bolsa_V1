"""Gate 0 — CLI de vigilancia del dataset sectorial PIT (solo lectura)."""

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

_IID_A = "0ade61bff8ea4005b1dcbbaef"
_IID_B = "02f4563312794f9a813d60f1a"


def _load(name: str) -> Any:
    path = _SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def watch_script() -> Any:
    return _load("dia_d_sector_pit_dataset_watch")


def test_watch_script_is_readonly_and_does_not_migrate() -> None:
    source = (_SCRIPTS / "dia_d_sector_pit_dataset_watch.py").read_text(encoding="utf-8")
    assert "create_readonly_database(" in source
    forbidden = (
        "ensure_migrated(",
        ".commit(",
        ".rollback(",
        "ensure_estudio_list(",
        "insert_observations(",
        ".flush(",
        ".add(",
        ".delete(",
        "create_all(",
    )
    for token in forbidden:
        assert token not in source, f"watch contiene operación no permitida: {token}"


def test_parse_args_defaults_estudio_and_modes(watch_script: Any) -> None:
    default_args = watch_script._parse_args(["--t0", "2026-11-02", "--once"])
    assert default_args.estudio is True
    assert default_args.watch is False
    assert default_args.interval == 30.0

    value_args = watch_script._parse_args(
        ["--t0", "2026-11-02", "--value-symbol", "OR", "--watch"]
    )
    assert value_args.value_symbol == "OR"
    assert value_args.estudio is False

    explicit_args = watch_script._parse_args(
        ["--t0", "2026-11-02", "--universe", "OR,SAN.MC"]
    )
    assert explicit_args.universe == "OR,SAN.MC"

    with pytest.raises(SystemExit):
        watch_script._parse_args(
            ["--t0", "2026-11-02", "--once", "--value-symbol", "OR", "--estudio"]
        )


def _observation(instrument_id: str, **overrides: Any) -> SimpleNamespace:
    values: dict[str, Any] = {
        "instrument_id": instrument_id,
        "as_of": "2026-11-01",
        "sector": "technology",
        "source": "external_sector_history",
        "source_reference": "export:2026:row=1",
        "source_version": "2026.1",
        "retrieved_at": "2026-11-02T10:00:00+00:00",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


async def _install_fakes(
    watch_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    *,
    observations: list[Any],
    identity_error: str | None = None,
    resolution_error: str | None = None,
) -> dict[str, Any]:
    from bolsa_infrastructure.database.repositories import (
        instrument_sector_observation_repository as repo_module,
    )

    captured: dict[str, Any] = {"repo_ids": None, "disposed": 0, "entered": 0}

    class FakeEngine:
        async def dispose(self) -> None:
            captured["disposed"] += 1

    class FakeFactory:
        def __call__(self) -> Any:
            return self

        async def __aenter__(self) -> Any:
            captured["entered"] += 1
            return object()

        async def __aexit__(self, *exc: Any) -> bool:
            return False

    class FakeRepo:
        def __init__(self, session: Any) -> None:
            captured["session"] = session

        async def list_for_instruments(self, ids: list[str]) -> list[Any]:
            captured["repo_ids"] = list(ids)
            return list(observations)

        async def insert_observations(self, *args: Any, **kwargs: Any) -> int:
            raise AssertionError("el watcher no debe escribir observaciones")

    async def fake_resolve_identifiers(session: Any, args: Any) -> dict[str, Any]:
        if resolution_error is not None:
            raise watch_script.audit_common.UniverseResolutionError(resolution_error)
        return {
            "mode": "estudio",
            "source": "lista:estudio",
            "symbols": ["AI", "OR"],
        }

    async def fake_resolve_instruments(
        session: Any, symbols: list[str]
    ) -> tuple[list[Any], str | None]:
        if identity_error is not None:
            return [], identity_error
        return (
            [
                SimpleNamespace(key="AI", instrument_id=_IID_A, symbol="AI", currency="EUR"),
                SimpleNamespace(key="OR", instrument_id=_IID_B, symbol="OR", currency="EUR"),
            ],
            None,
        )

    monkeypatch.setattr(
        watch_script.audit_common,
        "create_readonly_database",
        lambda: (FakeEngine(), FakeFactory()),
    )
    monkeypatch.setattr(
        watch_script.audit_common,
        "resolve_universe_identifiers",
        fake_resolve_identifiers,
    )
    monkeypatch.setattr(
        watch_script.audit_common,
        "resolve_universe_instruments",
        fake_resolve_instruments,
    )
    monkeypatch.setattr(
        repo_module, "SqlAlchemyInstrumentSectorObservationRepository", FakeRepo
    )
    return captured


@pytest.mark.asyncio
async def test_snapshot_not_started_partial_complete(
    watch_script: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args = watch_script._parse_args(["--t0", "2026-11-02", "--estudio", "--once"])

    captured = await _install_fakes(watch_script, monkeypatch, observations=[])
    code, report = await watch_script._snapshot_async(args)
    assert code == 2
    assert report["status"] == "NOT_STARTED"
    assert report["coverage"]["expectedCount"] == 2
    assert report["coverage"]["observedCount"] == 0
    assert report["universeMode"] == "estudio"
    assert report["universeSource"] == "lista:estudio"
    assert captured["repo_ids"] == [_IID_B, _IID_A] or captured["repo_ids"] == sorted(
        [_IID_A, _IID_B]
    )
    assert captured["disposed"] == 1

    await _install_fakes(
        watch_script,
        monkeypatch,
        observations=[_observation(_IID_A)],
    )
    code, report = await watch_script._snapshot_async(args)
    assert code == 2
    assert report["status"] == "IN_PROGRESS"
    assert report["coverage"]["observedCount"] == 1
    assert report["missing"] == [_IID_B]

    await _install_fakes(
        watch_script,
        monkeypatch,
        observations=[_observation(_IID_A), _observation(_IID_B)],
    )
    code, report = await watch_script._snapshot_async(args)
    assert code == 0
    assert report["status"] == "COMPLETE"
    assert report["coverage"]["coveragePct"] == 100.0


@pytest.mark.asyncio
async def test_snapshot_resolution_and_identity_errors_are_blocked(
    watch_script: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args = watch_script._parse_args(["--t0", "2026-11-02", "--estudio", "--once"])

    await _install_fakes(
        watch_script,
        monkeypatch,
        observations=[],
        resolution_error="estudio_list_missing",
    )
    code, report = await watch_script._snapshot_async(args)
    assert code == 2
    assert report["status"] == "BLOCKED"
    assert report["issues"] == ["estudio_list_missing"]
    assert report["universeMode"] == "estudio"
    assert report["universeSource"] == "lista:estudio"

    await _install_fakes(
        watch_script,
        monkeypatch,
        observations=[],
        identity_error="pit_instrument_missing:OR",
    )
    code, report = await watch_script._snapshot_async(args)
    assert code == 2
    assert report["status"] == "BLOCKED"
    assert report["issues"] == ["pit_instrument_missing:OR"]


def _status_report(status: str) -> dict[str, Any]:
    return {"status": status, "coverage": {"observedCount": 0}}


def test_run_cycles_progresses_until_complete(watch_script: Any) -> None:
    snapshots = iter(
        [
            _status_report("NOT_STARTED"),
            _status_report("IN_PROGRESS"),
            _status_report("COMPLETE"),
        ]
    )
    emitted: list[dict[str, Any]] = []
    sleeps: list[float] = []
    code, last = watch_script.run_cycles(
        lambda: (2, next(snapshots)),
        once=False,
        interval=5.0,
        timeout=None,
        emit=emitted.append,
        sleep=sleeps.append,
    )
    assert code == 0
    assert last["status"] == "COMPLETE"
    assert [item["status"] for item in emitted] == [
        "NOT_STARTED",
        "IN_PROGRESS",
        "COMPLETE",
    ]
    assert sleeps == [5.0, 5.0]


def test_run_cycles_once_and_blocked_stop_without_sleep(watch_script: Any) -> None:
    calls = {"n": 0}

    def snapshot_in_progress() -> tuple[int, dict[str, Any]]:
        calls["n"] += 1
        return 2, _status_report("IN_PROGRESS")

    def fail_sleep(_seconds: float) -> None:
        raise AssertionError("no debe dormir")

    code, last = watch_script.run_cycles(
        snapshot_in_progress,
        once=True,
        interval=5.0,
        timeout=None,
        sleep=fail_sleep,
    )
    assert code == 2
    assert last["status"] == "IN_PROGRESS"
    assert calls["n"] == 1

    calls["n"] = 0
    code, last = watch_script.run_cycles(
        lambda: (2, _status_report("BLOCKED")),
        once=False,
        interval=5.0,
        timeout=None,
        sleep=fail_sleep,
    )
    assert code == 2
    assert last["status"] == "BLOCKED"


def test_run_cycles_timeout_with_injected_clock(watch_script: Any) -> None:
    now = {"t": 0.0}
    sleeps: list[float] = []
    calls = {"n": 0}

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now["t"] += seconds

    def snapshot() -> tuple[int, dict[str, Any]]:
        calls["n"] += 1
        return 2, _status_report("IN_PROGRESS")

    code, last = watch_script.run_cycles(
        snapshot,
        once=False,
        interval=10.0,
        timeout=25.0,
        sleep=fake_sleep,
        monotonic=lambda: now["t"],
    )
    assert code == 2
    assert last["status"] == "IN_PROGRESS"
    assert sleeps == [10.0, 10.0, 5.0]
    assert calls["n"] == 4


def test_main_once_defaults_estudio(
    watch_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: list[tuple[Any, Any, Any, Any]] = []

    def fake_snapshot(args: Any) -> tuple[int, dict[str, Any]]:
        calls.append((args.estudio, args.value_symbol, args.universe, args.t0))
        return 2, _status_report("NOT_STARTED")

    monkeypatch.setattr(watch_script, "_snapshot", fake_snapshot)
    code = watch_script.main(["--t0", "2026-11-02", "--once"])
    assert code == 2
    assert calls == [(True, None, None, "2026-11-02")]
    assert json.loads(capsys.readouterr().out)["status"] == "NOT_STARTED"


def test_main_watch_until_complete_writes_out(
    watch_script: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    snapshots = iter([_status_report("IN_PROGRESS"), _status_report("COMPLETE")])
    monkeypatch.setattr(watch_script, "_snapshot", lambda args: (2, next(snapshots)))
    out_path = tmp_path / "dataset-estudio.json"
    code = watch_script.main(
        [
            "--t0",
            "2026-11-02",
            "--estudio",
            "--watch",
            "--interval",
            "0.001",
            "--out",
            str(out_path),
        ]
    )
    assert code == 0
    written = json.loads(out_path.read_text(encoding="utf-8"))
    assert written["status"] == "COMPLETE"
    stdout = capsys.readouterr().out
    assert stdout.count('"status": "IN_PROGRESS"') == 1
    assert stdout.count('"status": "COMPLETE"') == 1


def test_main_usage_errors_return_1(watch_script: Any) -> None:
    assert watch_script.main(["--t0", "bad-date", "--once"]) == 1
    assert watch_script.main(["--t0", "2026-11-02", "--interval", "0", "--once"]) == 1
    assert watch_script.main(["--t0", "2026-11-02", "--timeout", "-1", "--once"]) == 1
    assert watch_script.main(["--t0", "2026-11-02", "--max-age-days", "-1", "--once"]) == 1


def test_parse_args_max_age_days_defaults_to_zero_and_accepts_positive(
    watch_script: Any,
) -> None:
    default_args = watch_script._parse_args(["--t0", "2026-11-02", "--once"])
    assert default_args.max_age_days == 0

    custom_args = watch_script._parse_args(
        ["--t0", "2026-11-02", "--max-age-days", "7", "--once"]
    )
    assert custom_args.max_age_days == 7

    with pytest.raises(SystemExit):
        watch_script._parse_args(
            ["--t0", "2026-11-02", "--max-age-days", "not-an-int", "--once"]
        )


@pytest.mark.asyncio
async def test_snapshot_exposes_informative_freshness_metrics(
    watch_script: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args = watch_script._parse_args(
        [
            "--t0",
            "2026-11-02",
            "--estudio",
            "--once",
            "--max-age-days",
            "7",
        ]
    )
    await _install_fakes(
        watch_script,
        monkeypatch,
        observations=[_observation(_IID_A), _observation(_IID_B)],
    )
    code, report = await watch_script._snapshot_async(args)
    assert code == 0
    assert report["status"] == "COMPLETE"
    assert report["freshness"]["maxAgeDays"] == 7
    for entry in report["perInstrument"]:
        assert isinstance(entry["ageDays"], int)
        assert entry["ageDays"] >= 0
        assert entry["freshness"] in {"fresh", "stale"}
    # Observaciones del 2026-11-01 son antiguas frente a la fecha real de hoy.
    assert report["freshness"]["staleCount"] == 2
    assert report["warnings"] == ["stale_instruments:2"]
    # La frescura es informativa: no altera estado ni issues.
    assert report["issues"] == []


@pytest.mark.asyncio
async def test_snapshot_max_age_days_zero_is_informative_and_exposes_reference_day(
    watch_script: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime

    args = watch_script._parse_args(
        [
            "--t0",
            "2026-11-02",
            "--estudio",
            "--once",
            "--max-age-days",
            "0",
        ]
    )
    await _install_fakes(
        watch_script,
        monkeypatch,
        observations=[_observation(_IID_A), _observation(_IID_B)],
    )
    code, report = await watch_script._snapshot_async(args)
    # Umbral 0 (mismo día UTC) no cambia estado ni código de salida.
    assert code == 0
    assert report["status"] == "COMPLETE"
    assert report["issues"] == []
    today = datetime.now(UTC).date().isoformat()
    assert report["freshness"]["referenceDay"] == today
    assert report["freshness"]["maxAgeDays"] == 0
    assert report["freshness"]["freshCount"] == 0
    assert report["freshness"]["staleCount"] == 2
    assert report["freshness"]["stalePct"] == 100.0
    assert all(
        entry["freshness"] != "fresh" for entry in report["perInstrument"]
    )
    assert report["warnings"] == ["stale_instruments:2"]


def test_blocked_snapshot_preserves_max_age_days(watch_script: Any) -> None:
    from datetime import UTC, datetime

    report = watch_script._blocked_snapshot(
        t0="2026-11-02",
        reason="pit_instrument_missing:OR",
        today=datetime.now(UTC).date(),
        universe_mode="estudio",
        universe_source="lista:estudio",
        max_age_days=3,
    )
    assert report["status"] == "BLOCKED"
    assert report["issues"] == ["pit_instrument_missing:OR"]
    assert report["freshness"]["maxAgeDays"] == 3
    assert report["freshness"]["staleCount"] == 0

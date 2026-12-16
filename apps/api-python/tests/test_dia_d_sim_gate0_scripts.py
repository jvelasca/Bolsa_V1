"""Gate 0 — scripts CLI de solo lectura (PIT, identidad, causalidad, preflight).

Los tests no tocan la base de datos: cargan los scripts con ``importlib`` y usan
fakes/parsers para validar modos de universo, códigos de salida, ausencia de
escrituras/migraciones y mutación de futuro sobre un pack sintético.
"""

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


def _load(name: str) -> Any:
    path = _SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def gate0_common() -> Any:
    return _load("_dia_d_sim_audit_common")


@pytest.fixture(scope="module")
def pit_script(gate0_common: Any) -> Any:
    return _load("sim_walk_pit_integrity_audit")


@pytest.fixture(scope="module")
def identity_script(gate0_common: Any) -> Any:
    return _load("sim_walk_identity_audit")


@pytest.fixture(scope="module")
def causality_script(gate0_common: Any) -> Any:
    return _load("sim_walk_causality_audit")


@pytest.fixture(scope="module")
def preflight_script(gate0_common: Any) -> Any:
    return _load("dia_d_sim_pit_preflight")


def _policy() -> dict[str, Any]:
    return {
        "enabled": True,
        "buyNotionalMin": 10,
        "buyNotionalMax": 100_000,
        "maxRiskPerTradePct": 5.0,
        "maxPositionPct": 50,
        "maxSingleNamePct": 50,
        "maxSectorExposurePct": 100,
        "maxOpenPositions": 10,
        "minNamesTarget": 1,
        "riskBudgetPct": 6.0,
    }


def _synthetic_pack() -> dict[str, Any]:
    days = [f"2026-06-{index:02d}" for index in range(1, 11)]
    bars = [
        {
            "timestamp": f"{day}T00:00:00Z",
            "open": 99.0 + index,
            "high": 100.0 + index,
            "low": 98.0 + index,
            "close": 100.0 + index,
            "volume": 5_000.0,
        }
        for index, day in enumerate(days)
    ]
    return {
        "t0": days[0],
        "t1": days[-1],
        "universe": ["SIM"],
        "policy": _policy(),
        "barsBySymbol": {"SIM": bars},
        "bindingContext": {
            "SIM": {
                "sector": "technology",
                "sectorAsOf": days[0],
                "sectorSource": "instrument_sector_observations",
                "liquidityNotional": 1_000_000.0,
                "liquidityAsOf": days[0],
                "liquidityBasis": "ohlcv_adv20_close_times_volume",
                "liquiditySessions": 20,
                "currency": "USD",
                "liquidityCurrency": "USD",
            }
        },
        "preset": "sma_crossover",
        "maxTradingDays": 20,
    }


def test_scripts_sources_are_readonly_and_do_not_migrate() -> None:
    files = [
        "_dia_d_sim_audit_common.py",
        "sim_walk_pit_integrity_audit.py",
        "sim_walk_identity_audit.py",
        "sim_walk_causality_audit.py",
        "dia_d_sim_pit_preflight.py",
    ]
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
    for filename in files:
        source = (_SCRIPTS / filename).read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in source, f"{filename} contiene operación no permitida: {token}"


def test_readonly_engine_listener_sets_session_read_only(gate0_common: Any) -> None:
    executed: list[str] = []

    class _Cursor:
        def execute(self, statement: str) -> None:
            executed.append(statement)

        def close(self) -> None:
            return None

    class _Connection:
        autocommit = False

        def cursor(self) -> _Cursor:
            return _Cursor()

    connection = _Connection()
    gate0_common.enable_readonly_default(connection, None)
    assert executed == ["SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"]
    assert connection.autocommit is False


def test_universe_arguments_are_mutually_exclusive(gate0_common: Any) -> None:
    import argparse

    parser = argparse.ArgumentParser()
    gate0_common.add_universe_arguments(parser)
    assert gate0_common.universe_mode_from_args(
        parser.parse_args(["--value-symbol", "OR"])
    ) == "value"
    assert gate0_common.universe_mode_from_args(parser.parse_args(["--estudio"])) == "estudio"
    assert gate0_common.universe_mode_from_args(
        parser.parse_args(["--universe", "OR,SAN.MC"])
    ) == "explicit"
    with pytest.raises(SystemExit):
        parser.parse_args([])
    with pytest.raises(SystemExit):
        parser.parse_args(["--value-symbol", "OR", "--estudio"])
    with pytest.raises(SystemExit):
        parser.parse_args(["--estudio", "--universe", "OR"])


def test_parse_t0_validates_format(gate0_common: Any) -> None:
    assert gate0_common.parse_t0(" 2026-01-20T10:00:00Z ") == "2026-01-20"
    with pytest.raises(ValueError, match="t0"):
        gate0_common.parse_t0("")
    with pytest.raises(ValueError, match="inválido"):
        gate0_common.parse_t0("2026-13-40")


@pytest.mark.asyncio
async def test_resolve_universe_modes_with_fake_estudio_repo(
    gate0_common: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_infrastructure.database.repositories import list_repository

    calls: dict[str, Any] = {}

    class FakeListRepository:
        def __init__(self, session: Any) -> None:
            calls["session"] = session

        async def get_by_id(self, list_id: str) -> Any:
            calls["list_id"] = list_id
            return SimpleNamespace(instrument_ids=["02f4563312794f9a813d60f1a", "03a4573312794f9a813d60f1b"])

        async def ensure_estudio_list(self) -> Any:
            raise AssertionError("no debe crear/asegurar la LISTA ESTUDIO")

        async def create(self, **kwargs: Any) -> Any:
            raise AssertionError("no debe crear listas")

        async def update(self, *args: Any, **kwargs: Any) -> Any:
            raise AssertionError("no debe actualizar listas")

    monkeypatch.setattr(list_repository, "SqlAlchemyListRepository", FakeListRepository)

    value = await gate0_common.resolve_universe_identifiers(
        object(),
        SimpleNamespace(value_symbol=" or ", estudio=False, universe=None),
    )
    assert value == {
        "mode": "value",
        "source": "argument:--value-symbol",
        "symbols": ["OR"],
    }

    explicit = await gate0_common.resolve_universe_identifiers(
        object(),
        SimpleNamespace(value_symbol=None, estudio=False, universe="OR, SAN.MC, OR"),
    )
    assert explicit["mode"] == "explicit"
    assert explicit["symbols"] == ["OR", "SAN.MC"]

    estudio = await gate0_common.resolve_universe_identifiers(
        object(),
        SimpleNamespace(value_symbol=None, estudio=True, universe=None),
    )
    assert calls["list_id"] == "estudio"
    assert estudio["mode"] == "estudio"
    assert estudio["source"] == "lista:estudio"
    assert estudio["symbols"] == [
        "02f4563312794f9a813d60f1a",
        "03a4573312794f9a813d60f1b",
    ]

    class MissingListRepository(FakeListRepository):
        async def get_by_id(self, list_id: str) -> Any:
            return None

    monkeypatch.setattr(list_repository, "SqlAlchemyListRepository", MissingListRepository)
    with pytest.raises(gate0_common.UniverseResolutionError, match="estudio_list_missing"):
        await gate0_common.resolve_universe_identifiers(
            object(),
            SimpleNamespace(value_symbol=None, estudio=True, universe=None),
        )

    class EmptyListRepository(FakeListRepository):
        async def get_by_id(self, list_id: str) -> Any:
            return SimpleNamespace(instrument_ids=[])

    monkeypatch.setattr(list_repository, "SqlAlchemyListRepository", EmptyListRepository)
    with pytest.raises(gate0_common.UniverseResolutionError, match="estudio_list_empty"):
        await gate0_common.resolve_universe_identifiers(
            object(),
            SimpleNamespace(value_symbol=None, estudio=True, universe=None),
        )

    with pytest.raises(gate0_common.UniverseResolutionError, match="universe_mode_missing"):
        await gate0_common.resolve_universe_identifiers(
            object(),
            SimpleNamespace(value_symbol=None, estudio=False, universe=None),
        )


@pytest.mark.asyncio
async def test_resolve_universe_instruments_captures_identity_error(
    gate0_common: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_infrastructure.database.repositories import instrument_identity_repository

    class FakeError(instrument_identity_repository.InstrumentResolutionError):
        pass

    async def _raising(session: Any, identifiers: Any) -> Any:
        raise instrument_identity_repository.InstrumentResolutionError(
            "pit_instrument_missing:OR"
        )

    monkeypatch.setattr(
        instrument_identity_repository,
        "resolve_canonical_instruments",
        _raising,
    )
    resolved, error = await gate0_common.resolve_universe_instruments(object(), ["OR"])
    assert resolved == []
    assert error == "pit_instrument_missing:OR"
    assert issubclass(FakeError, RuntimeError)

    async def _ok(session: Any, identifiers: Any) -> Any:
        return {
            "OR": instrument_identity_repository.CanonicalInstrument(
                key="OR",
                instrument_id="02f4563312794f9a813d60f1a",
                symbol="OR",
                currency="EUR",
            )
        }

    monkeypatch.setattr(
        instrument_identity_repository,
        "resolve_canonical_instruments",
        _ok,
    )
    resolved_ok, error_ok = await gate0_common.resolve_universe_instruments(object(), ["OR"])
    assert error_ok is None
    assert [item.instrument_id for item in resolved_ok] == ["02f4563312794f9a813d60f1a"]


def test_emit_report_codes_and_out_file(
    gate0_common: Any,
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from bolsa_application.dia_d_sim_audit import (
        AUDIT_SCHEMA_VERSION,
        build_audit_report,
        make_check,
    )

    out = tmp_path / "nested" / "report.json"
    passing = build_audit_report(
        audit="test",
        checks=[make_check("G0-T-01", "PASS", expected="ok", observed="ok")],
    )
    assert gate0_common.emit_report(passing, out) == 0
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["schemaVersion"] == AUDIT_SCHEMA_VERSION
    assert written["overall"] == "PASS"
    assert json.loads(capsys.readouterr().out)["overall"] == "PASS"

    for status in ("FAIL", "INCONCLUSIVE", "NOT_RUN"):
        report = build_audit_report(
            audit="test",
            checks=[make_check("G0-T-01", status, expected="ok", observed="ko")],
        )
        assert gate0_common.emit_report(report, None) == 2
        capsys.readouterr()


def test_preflight_parses_universe_modes_and_blocked_report(preflight_script: Any) -> None:
    args = preflight_script._parse_args(["--t0", "2026-01-20", "--value-symbol", "OR"])
    assert args.value_symbol == "OR"
    assert args.estudio is False
    args = preflight_script._parse_args(["--t0", "2026-01-20", "--estudio"])
    assert args.estudio is True
    args = preflight_script._parse_args(
        ["--t0", "2026-01-20", "--universe", "OR,SAN.MC"]
    )
    assert args.universe == "OR,SAN.MC"
    with pytest.raises(SystemExit):
        preflight_script._parse_args(["--t0", "2026-01-20"])
    with pytest.raises(SystemExit):
        preflight_script._parse_args(
            ["--t0", "2026-01-20", "--value-symbol", "OR", "--estudio"]
        )

    blocked = preflight_script._blocked_report(
        t0="2026-01-20",
        gaps=["estudio_list_missing"],
        universe_mode="estudio",
        universe_source="lista:estudio",
    )
    assert blocked["schemaVersion"] == "dia-d-sim-pit-preflight-v1"
    assert blocked["ok"] is False
    assert blocked["universeMode"] == "estudio"
    assert blocked["universeSource"] == "lista:estudio"

    assert preflight_script.main(["--t0", "bad-date", "--value-symbol", "OR"]) == 2


def test_pit_and_identity_scripts_argument_modes(
    pit_script: Any,
    identity_script: Any,
) -> None:
    pit_args = pit_script._parse_args(["--t0", "2026-01-20", "--estudio"])
    assert pit_args.estudio is True
    with pytest.raises(SystemExit):
        pit_script._parse_args(["--t0", "2026-01-20"])

    identity_args = identity_script._parse_args(
        ["--value-symbol", "OR", "--run-id", "run-1", "--t0", "2026-01-20"]
    )
    assert identity_args.value_symbol == "OR"
    assert identity_args.run_id == "run-1"
    with pytest.raises(SystemExit):
        identity_script._parse_args([])


def test_identity_blocked_report_is_fail_with_run_check(identity_script: Any) -> None:
    report = identity_script._blocked_report(
        reason="estudio_list_missing",
        t0="2026-01-20",
        mode="estudio",
        source="lista:estudio",
        run_id="run-1",
        code={"sha": "deadbeef", "packageVersion": "1.0", "dirty": False},
    )
    assert report["overall"] == "FAIL"
    checks = {check["id"]: check for check in report["checks"]}
    assert checks["G0-PIT-10"]["status"] == "FAIL"
    assert checks["G0-PIT-11"]["status"] == "NOT_RUN"
    assert checks["G0-ID-RUN-01"]["status"] == "NOT_RUN"
    assert report["runId"] == "run-1"
    assert report["inputs"]["universeMode"] == "estudio"
    assert report["inputs"]["universeSource"] == "lista:estudio"


def _causality_namespace(**overrides: Any) -> SimpleNamespace:
    base: dict[str, Any] = {
        "pack": None,
        "decision_day": None,
        "run_id": None,
        "t0": None,
        "value_symbol": None,
        "estudio": False,
        "universe": None,
        "out": None,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_causality_argument_validation(causality_script: Any) -> None:
    validate = causality_script.validate_causality_args
    assert validate(
        _causality_namespace(pack=pathlib.Path("pack.json"))
    ) == []
    assert validate(_causality_namespace(run_id="run-1")) == []
    assert validate(
        _causality_namespace(t0="2026-01-20", value_symbol="OR")
    ) == []
    assert validate(
        _causality_namespace(t0="2026-01-20", estudio=True)
    ) == []
    assert validate(
        _causality_namespace(t0="2026-01-20", universe="OR,SAN.MC")
    ) == []

    assert validate(
        _causality_namespace(pack=pathlib.Path("pack.json"), run_id="run-1")
    )
    assert validate(
        _causality_namespace(pack=pathlib.Path("pack.json"), value_symbol="OR")
    )
    assert validate(
        _causality_namespace(pack=pathlib.Path("pack.json"), t0="2026-01-20")
    )
    assert validate(
        _causality_namespace(run_id="run-1", value_symbol="OR")
    )
    assert validate(
        _causality_namespace(run_id="run-1", t0="2026-01-20")
    )
    assert validate(_causality_namespace(t0="2026-01-20", decision_day="2026-01-21"))
    assert validate(_causality_namespace(t0="2026-01-20"))
    assert validate(_causality_namespace(value_symbol="OR"))

    with pytest.raises(SystemExit):
        causality_script._parse_args(["--pack", "pack.json", "--run-id", "run-1"])


def test_causality_cli_pack_end_to_end_and_failure(
    causality_script: Any,
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    pack_path = tmp_path / "pack.json"
    pack_path.write_text(json.dumps(_synthetic_pack()), encoding="utf-8")
    out_path = tmp_path / "causality.json"
    code = causality_script.main(["--pack", str(pack_path), "--out", str(out_path)])
    assert code == 0
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["schemaVersion"] == "dia-d-sim-audit-v1"
    assert report["audit"] == "causality"
    assert report["overall"] == "PASS", report
    checks = {check["id"]: check for check in report["checks"]}
    assert checks["G0-PIT-09"]["status"] == "PASS"
    assert checks["G0-CAUS-01"]["status"] == "PASS"
    assert checks["G0-PIT-02"]["status"] == "PASS"
    assert checks["G0-PIT-07"]["status"] == "PASS"
    capsys.readouterr()

    bad_day_out = tmp_path / "bad-day.json"
    code_bad_day = causality_script.main(
        [
            "--pack",
            str(pack_path),
            "--decision-day",
            "2026-05-01",
            "--out",
            str(bad_day_out),
        ]
    )
    assert code_bad_day == 2
    bad_day_report = json.loads(bad_day_out.read_text(encoding="utf-8"))
    assert bad_day_report["overall"] == "FAIL"
    assert {c["id"]: c["status"] for c in bad_day_report["checks"]}["G0-CAUS-01"] == "FAIL"
    capsys.readouterr()

    broken_pack = tmp_path / "broken.json"
    broken_pack.write_text(json.dumps({"t0": "bad", "t1": "bad", "universe": ["SIM"]}), encoding="utf-8")
    broken_out = tmp_path / "broken-out.json"
    assert causality_script.main(["--pack", str(broken_pack), "--out", str(broken_out)]) == 2
    broken_report = json.loads(broken_out.read_text(encoding="utf-8"))
    assert broken_report["overall"] == "FAIL"
    assert {c["id"]: c["status"] for c in broken_report["checks"]}["G0-PIT-09"] == "FAIL"
    capsys.readouterr()


def test_pit_cli_invalid_t0_returns_two(pit_script: Any) -> None:
    assert pit_script.main(["--t0", "not-a-date", "--value-symbol", "OR"]) == 2

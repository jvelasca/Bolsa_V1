"""Worker Sim Walk — fail_exhausted, latido y desenlace por aborted (hermético)."""

from __future__ import annotations

import asyncio
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

import bolsa_api.background.dia_d_sim_run_worker as worker
from bolsa_domain.entities.dia_d_sim_run import (
    SIM_RUN_STATUS_RUNNING,
    DiaDSimRun,
)


class _FakeSavepoint:
    def __init__(self, sessions: _FakeSessions) -> None:
        self._sessions = sessions

    async def __aenter__(self) -> _FakeSavepoint:
        _FakeSessions.savepoint_calls += 1
        return self

    async def __aexit__(self, exc_type: object, *exc: object) -> None:
        if exc_type is not None:
            _FakeSessions.savepoint_rollbacks += 1


class _FakeSessions:
    commit_calls = 0
    rollback_calls = 0
    savepoint_calls = 0
    savepoint_rollbacks = 0

    async def __aenter__(self) -> _FakeSessions:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    def begin_nested(self) -> _FakeSavepoint:
        return _FakeSavepoint(self)

    async def commit(self) -> None:
        type(self).commit_calls += 1
        return None

    async def rollback(self) -> None:
        type(self).rollback_calls += 1
        return None


class _FakeFactory:
    def __call__(self) -> _FakeSessions:
        return _FakeSessions()


class _FakeRunRepo:
    run: DiaDSimRun | None = None
    exhausted_kwargs: dict[str, Any] | None = None
    claim_kwargs: dict[str, Any] | None = None
    completed: tuple[str, dict[str, Any], str | None, int] | None = None
    completed_progress: dict[str, Any] | None = None
    cancelled: tuple[str, dict[str, Any] | None, int] | None = None
    cancelled_progress: dict[str, Any] | None = None
    failed: tuple[str, str, int] | None = None
    fail_attempt_mismatch = False
    lock_attempt_mismatch = False
    complete_attempt_mismatch = False
    lock_calls: list[tuple[str, int]] = []
    progress_fence_false = False
    heartbeat_fence_false = False
    heartbeats: list[tuple[str, int]] = []
    progress_calls: list[tuple[str, dict[str, Any], int]] = []
    cancel_requested = False

    def __init__(self, _session: Any = None) -> None:
        pass

    async def fail_exhausted(
        self, *, max_attempts: int = 5, stale_after_seconds: int = 1800
    ) -> int:
        type(self).exhausted_kwargs = {
            "max_attempts": max_attempts,
            "stale_after_seconds": stale_after_seconds,
        }
        return 0

    async def claim_next(
        self, *, stale_after_seconds: int, max_attempts: int = 5
    ) -> DiaDSimRun | None:
        type(self).claim_kwargs = {
            "stale_after_seconds": stale_after_seconds,
            "max_attempts": max_attempts,
        }
        return type(self).run

    async def lock_attempt(
        self, run_id: str, *, expected_attempt: int
    ) -> bool:
        type(self).lock_calls.append((run_id, expected_attempt))
        return not type(self).lock_attempt_mismatch

    async def complete(
        self,
        run_id: str,
        result: dict[str, Any],
        *,
        expected_attempt: int,
        input_hash: str | None = None,
        progress: dict[str, Any] | None = None,
    ) -> bool:
        type(self).completed = (run_id, result, input_hash, expected_attempt)
        type(self).completed_progress = dict(progress) if progress is not None else None
        return not type(self).complete_attempt_mismatch

    async def mark_cancelled(
        self,
        run_id: str,
        *,
        expected_attempt: int,
        result: dict[str, Any] | None = None,
        progress: dict[str, Any] | None = None,
    ) -> bool:
        type(self).cancelled = (run_id, result, expected_attempt)
        type(self).cancelled_progress = dict(progress) if progress is not None else None
        return True

    async def fail(
        self,
        run_id: str,
        error: str,
        *,
        expected_attempt: int,
    ) -> bool:
        if type(self).fail_attempt_mismatch:
            return False
        type(self).failed = (run_id, error, expected_attempt)
        return True

    async def is_cancel_requested(self, _run_id: str) -> bool:
        return type(self).cancel_requested

    async def set_progress(
        self,
        run_id: str,
        progress: dict[str, Any],
        *,
        expected_attempt: int,
    ) -> bool:
        type(self).progress_calls.append((run_id, dict(progress), expected_attempt))
        return not type(self).progress_fence_false

    async def touch_heartbeat(self, run_id: str, *, expected_attempt: int) -> bool:
        type(self).heartbeats.append((run_id, expected_attempt))
        return not type(self).heartbeat_fence_false


def _run() -> DiaDSimRun:
    return DiaDSimRun(
        id="run-1",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "t0": "2026-01-01",
            "t1": "2026-01-02",
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "barsBySymbol": {
                "AAA": [
                    {
                        "timestamp": "2026-01-01T00:00:00Z",
                        "open": 100,
                        "high": 100,
                        "low": 100,
                        "close": 100,
                        "volume": 1,
                    }
                ]
            },
        },
        attempt=1,
    )


def _settings(**overrides: Any) -> SimpleNamespace:
    base = {
        "dia_d_sim_run_stale_seconds": 900.0,
        "dia_d_sim_run_max_attempts": 5,
        "dia_d_sim_run_interval_seconds": 3.0,
        "dia_d_sim_run_worker_enabled": False,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


@pytest.fixture(autouse=True)
def _reset_fake_repo() -> None:
    _FakeRunRepo.run = None
    _FakeRunRepo.exhausted_kwargs = None
    _FakeRunRepo.claim_kwargs = None
    _FakeRunRepo.completed = None
    _FakeRunRepo.completed_progress = None
    _FakeRunRepo.cancelled = None
    _FakeRunRepo.cancelled_progress = None
    _FakeRunRepo.failed = None
    _FakeRunRepo.heartbeats = []
    _FakeRunRepo.progress_calls = []
    _FakeRunRepo.cancel_requested = False
    _FakeRunRepo.fail_attempt_mismatch = False
    _FakeRunRepo.lock_attempt_mismatch = False
    _FakeRunRepo.complete_attempt_mismatch = False
    _FakeRunRepo.lock_calls = []
    _FakeRunRepo.progress_fence_false = False
    _FakeRunRepo.heartbeat_fence_false = False
    _FakeSessions.commit_calls = 0
    _FakeSessions.rollback_calls = 0
    _FakeSessions.savepoint_calls = 0
    _FakeSessions.savepoint_rollbacks = 0


def test_lease_heartbeat_interval_clamped() -> None:
    assert worker.lease_heartbeat_interval_seconds(stale_after_seconds=900.0) == 30.0
    assert worker.lease_heartbeat_interval_seconds(stale_after_seconds=40.0) == 15.0


@pytest.mark.asyncio
async def test_process_next_calls_fail_exhausted_before_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)

    async def _should_not_run(*_a: Any, **_k: Any) -> dict[str, Any]:
        raise AssertionError("run_dia_d_sim_run no debe llamarse sin claim")

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _should_not_run)
    _FakeRunRepo.run = None
    worked = await worker.process_next_dia_d_sim_run(_FakeFactory())  # type: ignore[arg-type]
    assert worked is False
    assert _FakeRunRepo.exhausted_kwargs == {
        "max_attempts": 5,
        "stale_after_seconds": 900,
    }
    assert _FakeRunRepo.claim_kwargs == {
        "stale_after_seconds": 900,
        "max_attempts": 5,
    }


@pytest.mark.asyncio
async def test_process_next_completes_when_not_aborted_even_if_cancel_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)

    async def _fake_run(_run: DiaDSimRun, _factory: Any) -> dict[str, Any]:
        return {
            "aborted": False,
            "inputHash": "abc",
            "schemaVersion": "dia-d-sim-walk-v5",
        }

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _fake_run)
    _FakeRunRepo.run = _run()
    _FakeRunRepo.cancel_requested = True
    worked = await worker.process_next_dia_d_sim_run(_FakeFactory())  # type: ignore[arg-type]
    assert worked is True
    assert _FakeRunRepo.cancelled is None
    assert _FakeRunRepo.completed is not None
    assert _FakeRunRepo.completed[0] == "run-1"
    assert _FakeRunRepo.completed[2] == "abc"
    assert _FakeRunRepo.completed[3] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("declared", "expected"),
    [("counterfactual", "counterfactual"), (None, "")],
)
async def test_process_next_passes_declared_experiment_without_inference(
    monkeypatch: pytest.MonkeyPatch,
    declared: str | None,
    expected: str,
) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    run = _run()
    run.payload["valueSymbol"] = "AAA"
    run.payload["valueInstrumentId"] = "inst-aaa"
    _FakeRunRepo.run = run

    async def _fake_run(_run: DiaDSimRun, _factory: Any) -> dict[str, Any]:
        result: dict[str, Any] = {
            "aborted": False,
            "inputHash": "exp-1",
            "schemaVersion": "dia-d-sim-walk-v5",
            "valueSymbol": "AAA",
            "usedTradingDays": 1,
            "dailyCurve": [{"day": "2026-01-01"}],
        }
        if declared is not None:
            result["studyExperiment"] = declared
        return result

    captured: dict[str, Any] = {}

    async def _fake_persist(_session: Any, **kwargs: Any) -> list[Any]:
        captured.update(kwargs)
        return []

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _fake_run)
    monkeypatch.setattr(
        "bolsa_application.dia_d_study_feedback.persist_study_feedback_after_run",
        _fake_persist,
    )
    assert await worker.process_next_dia_d_sim_run(_FakeFactory()) is True  # type: ignore[arg-type]
    assert captured["experiment"] == expected
    assert _FakeRunRepo.completed is not None


@pytest.mark.asyncio
async def test_process_next_cancels_when_aborted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)

    async def _fake_run(_run: DiaDSimRun, _factory: Any) -> dict[str, Any]:
        return {"aborted": True, "notes": ["cancelled"]}

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _fake_run)
    _FakeRunRepo.run = _run()
    worked = await worker.process_next_dia_d_sim_run(_FakeFactory())  # type: ignore[arg-type]
    assert worked is True
    assert _FakeRunRepo.completed is None
    assert _FakeRunRepo.cancelled is not None
    assert _FakeRunRepo.cancelled[0] == "run-1"


@pytest.mark.asyncio
async def test_worker_stays_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    task = worker.start_dia_d_sim_run_worker(_FakeFactory())  # type: ignore[arg-type]
    assert task is None


@pytest.mark.asyncio
async def test_process_next_lost_lease_rolls_back_without_feedback_or_complete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    run = _run()
    run.payload["valueSymbol"] = "AAA"
    _FakeRunRepo.run = run
    _FakeRunRepo.lock_attempt_mismatch = True

    async def _fake_run(_run: DiaDSimRun, _factory: Any) -> dict[str, Any]:
        return {"aborted": False, "inputHash": "lease", "valueSymbol": "AAA"}

    async def _must_not_persist(*_a: Any, **_k: Any) -> list[Any]:
        raise AssertionError("no debe persistir feedback sin lease")

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _fake_run)
    monkeypatch.setattr(
        "bolsa_application.dia_d_study_feedback.persist_study_feedback_after_run",
        _must_not_persist,
    )
    assert await worker.process_next_dia_d_sim_run(_FakeFactory()) is True  # type: ignore[arg-type]
    assert _FakeRunRepo.lock_calls == [("run-1", 1)]
    assert _FakeRunRepo.completed is None
    assert _FakeRunRepo.cancelled is None
    assert _FakeSessions.rollback_calls == 1
    # Solo el commit del claim.
    assert _FakeSessions.commit_calls == 1


@pytest.mark.asyncio
async def test_process_next_complete_false_rolls_back_feedback_and_does_not_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    run = _run()
    run.payload["valueSymbol"] = "AAA"
    _FakeRunRepo.run = run
    _FakeRunRepo.complete_attempt_mismatch = True
    persist_calls: list[str] = []

    async def _fake_run(_run: DiaDSimRun, _factory: Any) -> dict[str, Any]:
        return {"aborted": False, "inputHash": "late", "valueSymbol": "AAA"}

    async def _fake_persist(_session: Any, **kwargs: Any) -> list[Any]:
        persist_calls.append(str(kwargs["run_id"]))
        return []

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _fake_run)
    monkeypatch.setattr(
        "bolsa_application.dia_d_study_feedback.persist_study_feedback_after_run",
        _fake_persist,
    )
    assert await worker.process_next_dia_d_sim_run(_FakeFactory()) is True  # type: ignore[arg-type]
    assert persist_calls == ["run-1"]
    assert _FakeRunRepo.completed is not None
    assert _FakeSessions.rollback_calls == 1
    # Rollback completo: no hay commit terminal tras el claim.
    assert _FakeSessions.commit_calls == 1


@pytest.mark.asyncio
async def test_process_next_journal_failure_rolls_back_savepoint_and_completes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    run = _run()
    run.payload["valueSymbol"] = "AAA"
    _FakeRunRepo.run = run

    async def _fake_run(_run: DiaDSimRun, _factory: Any) -> dict[str, Any]:
        return {
            "aborted": False,
            "inputHash": "sp",
            "valueSymbol": "AAA",
            "feedbackApplied": True,
        }

    async def _boom_persist(*_a: Any, **_k: Any) -> list[Any]:
        raise RuntimeError("journal down")

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _fake_run)
    monkeypatch.setattr(
        "bolsa_application.dia_d_study_feedback.persist_study_feedback_after_run",
        _boom_persist,
    )
    assert await worker.process_next_dia_d_sim_run(_FakeFactory()) is True  # type: ignore[arg-type]
    assert _FakeSessions.savepoint_calls == 1
    assert _FakeSessions.savepoint_rollbacks == 1
    assert _FakeSessions.rollback_calls == 0
    assert _FakeSessions.commit_calls == 2
    assert _FakeRunRepo.completed is not None
    persisted_result = _FakeRunRepo.completed[1]
    assert persisted_result["feedbackApplied"] is False
    assert persisted_result["feedbackSkipReason"] == "journal_write_failed"


@pytest.mark.asyncio
async def test_process_next_fail_respects_attempt_fencing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)

    async def _boom(_run: DiaDSimRun, _factory: Any) -> dict[str, Any]:
        raise RuntimeError("sim blew up")

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _boom)
    _FakeRunRepo.run = _run()
    _FakeRunRepo.fail_attempt_mismatch = True
    worked = await worker.process_next_dia_d_sim_run(_FakeFactory())  # type: ignore[arg-type]
    assert worked is True
    assert _FakeRunRepo.failed is None


@pytest.mark.asyncio
async def test_resolve_pack_injects_active_policy_when_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application.portfolio_auto_policy import (
        default_portfolio_auto_policy,
    )

    async def _fake_freeze(
        pack: dict[str, Any],
        _session: Any,
        *,
        universe: list[str],
        t0: str,
        bars_by_symbol: dict[str, list[Any]],
        allow_sector_as_of_fallback: bool = False,
    ) -> None:
        del bars_by_symbol, t0, allow_sector_as_of_fallback
        pack["bindingContext"] = {sym: {"sector": "tech"} for sym in universe}

    monkeypatch.setattr(worker, "_freeze_pit_binding_context", _fake_freeze)

    class _Store:
        def __init__(self, _session: Any) -> None:
            pass

        async def load(self, account_id: str) -> Any:
            return default_portfolio_auto_policy(account_id)

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _Store,
    )

    run = DiaDSimRun(
        id="run-active",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "t0": "2026-01-01",
            "t1": "2026-01-02",
            "universe": ["AAA"],
            "barsBySymbol": {
                "AAA": [
                    {
                        "timestamp": "2026-01-01T00:00:00Z",
                        "open": 1,
                        "high": 1,
                        "low": 1,
                        "close": 1,
                        "volume": 1,
                    }
                ]
            },
        },
        attempt=1,
    )
    pack = await worker._resolve_pack(run, _FakeSessions())  # type: ignore[arg-type]
    assert isinstance(pack.get("policy"), dict)
    assert pack["policy"].get("enabled") is False
    assert "accountId" not in pack["policy"]
    assert "version" not in pack["policy"]
    assert "isDefault" not in pack["policy"]
    assert "armedAt" not in pack["policy"]
    assert "updatedAt" not in pack["policy"]
    assert "actor" not in pack["policy"]
    assert pack["barsSource"] == worker.BARS_SOURCE_CLIENT


@pytest.mark.asyncio
async def test_resolve_pack_skips_active_load_when_policy_frozen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _boom(_session: Any) -> Any:
        raise AssertionError("no debe cargar política activa si ya está congelada")

    async def _fake_freeze(
        pack: dict[str, Any],
        _session: Any,
        *,
        universe: list[str],
        t0: str,
        bars_by_symbol: dict[str, list[Any]],
        allow_sector_as_of_fallback: bool = False,
    ) -> None:
        del bars_by_symbol, t0, allow_sector_as_of_fallback
        pack["bindingContext"] = {sym: {"sector": "tech"} for sym in universe}

    monkeypatch.setattr(worker, "_freeze_pit_binding_context", _fake_freeze)

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _boom,
    )
    run = DiaDSimRun(
        id="run-frozen",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "t0": "2026-01-01",
            "t1": "2026-01-02",
            "universe": ["AAA"],
            "policy": {"enabled": True, "maxRiskPerTradePct": 1.0},
            "barsBySymbol": {
                "AAA": [
                    {
                        "timestamp": "2026-01-01T00:00:00Z",
                        "open": 1,
                        "high": 1,
                        "low": 1,
                        "close": 1,
                        "volume": 1,
                    }
                ]
            },
        },
        attempt=1,
    )
    pack = await worker._resolve_pack(run, _FakeSessions())  # type: ignore[arg-type]
    assert pack["policy"]["enabled"] is True
    assert pack["policy"]["maxRiskPerTradePct"] == 1.0


@pytest.mark.asyncio
async def test_watcher_survives_touch_heartbeat_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hb_calls = {"n": 0}

    async def _flaky_touch(
        self: _FakeRunRepo, run_id: str, *, expected_attempt: int
    ) -> bool:
        hb_calls["n"] += 1
        if hb_calls["n"] == 1:
            raise RuntimeError("db blip")
        type(self).heartbeats.append((run_id, expected_attempt))
        return True

    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    monkeypatch.setattr(_FakeRunRepo, "touch_heartbeat", _flaky_touch)
    monkeypatch.setattr(
        worker,
        "lease_heartbeat_interval_seconds",
        lambda **_: 0.01,
    )

    async def _fake_resolve(_run: DiaDSimRun, _session: Any) -> dict[str, Any]:
        return {
            "t0": "2026-01-01",
            "t1": "2026-01-02",
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "barsBySymbol": {
                "AAA": [
                    {
                        "timestamp": "2026-01-01T00:00:00Z",
                        "open": 1,
                        "high": 1,
                        "low": 1,
                        "close": 1,
                        "volume": 1,
                    }
                ]
            },
            "barsSource": worker.BARS_SOURCE_CLIENT,
        }

    monkeypatch.setattr(worker, "_resolve_pack", _fake_resolve)

    def _slow_execute(*_a: Any, **_k: Any) -> dict[str, Any]:
        time.sleep(2.5)
        return {"aborted": False, "inputHash": "x", "schemaVersion": "dia-d-sim-walk-v5"}

    monkeypatch.setattr(worker, "execute_sim_walk_pack", _slow_execute)

    run = _run()
    result = await worker.run_dia_d_sim_run(run, _FakeFactory())  # type: ignore[arg-type]
    assert result.get("inputHash") == "x"
    assert hb_calls["n"] >= 2
    assert all(attempt == run.attempt for _, attempt in _FakeRunRepo.heartbeats)


@pytest.mark.asyncio
async def test_watcher_passes_attempt_to_progress_and_heartbeat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    monkeypatch.setattr(
        worker,
        "lease_heartbeat_interval_seconds",
        lambda **_: 0.01,
    )

    async def _fake_resolve(_run: DiaDSimRun, _session: Any) -> dict[str, Any]:
        return {
            "t0": "2026-01-01",
            "t1": "2026-01-02",
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "barsBySymbol": {
                "AAA": [
                    {
                        "timestamp": "2026-01-01T00:00:00Z",
                        "open": 1,
                        "high": 1,
                        "low": 1,
                        "close": 1,
                        "volume": 1,
                    }
                ]
            },
            "barsSource": worker.BARS_SOURCE_CLIENT,
        }

    monkeypatch.setattr(worker, "_resolve_pack", _fake_resolve)

    def _execute(
        *_a: Any, on_day_progress: Any = None, **_k: Any
    ) -> dict[str, Any]:
        if on_day_progress is not None:
            on_day_progress({"dayIndex": 0, "tradingDay": "2026-01-01"})
        time.sleep(0.8)
        return {"aborted": False, "inputHash": "y", "schemaVersion": "dia-d-sim-walk-v5"}

    monkeypatch.setattr(worker, "execute_sim_walk_pack", _execute)

    run = _run()
    result = await worker.run_dia_d_sim_run(run, _FakeFactory())  # type: ignore[arg-type]
    assert result.get("inputHash") == "y"
    assert _FakeRunRepo.progress_calls
    assert all(attempt == run.attempt for _, _, attempt in _FakeRunRepo.progress_calls)
    assert _FakeRunRepo.heartbeats
    assert all(attempt == run.attempt for _, attempt in _FakeRunRepo.heartbeats)


@pytest.mark.asyncio
async def test_watcher_cancels_when_progress_fencing_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    monkeypatch.setattr(
        worker,
        "lease_heartbeat_interval_seconds",
        lambda **_: 60.0,
    )
    abort_seen: list[bool] = []

    async def _fake_resolve(_run: DiaDSimRun, _session: Any) -> dict[str, Any]:
        return {
            "t0": "2026-01-01",
            "t1": "2026-01-02",
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "barsBySymbol": {
                "AAA": [
                    {
                        "timestamp": "2026-01-01T00:00:00Z",
                        "open": 1,
                        "high": 1,
                        "low": 1,
                        "close": 1,
                        "volume": 1,
                    }
                ]
            },
            "barsSource": worker.BARS_SOURCE_CLIENT,
        }

    monkeypatch.setattr(worker, "_resolve_pack", _fake_resolve)

    def _execute(
        *_a: Any, should_abort: Any = None, on_day_progress: Any = None, **_k: Any
    ) -> dict[str, Any]:
        if on_day_progress is not None:
            on_day_progress({"dayIndex": 0, "tradingDay": "2026-01-01"})
        # Allow watcher to drain progress and hit fencing false.
        time.sleep(0.8)
        abort_seen.append(bool(should_abort and should_abort()))
        return {
            "aborted": bool(should_abort and should_abort()),
            "inputHash": "fence",
            "schemaVersion": "dia-d-sim-walk-v5",
        }

    monkeypatch.setattr(worker, "execute_sim_walk_pack", _execute)
    _FakeRunRepo.progress_fence_false = True

    run = _run()
    result = await worker.run_dia_d_sim_run(run, _FakeFactory())  # type: ignore[arg-type]
    assert _FakeRunRepo.progress_calls
    assert abort_seen and abort_seen[0] is True
    assert result.get("aborted") is True


@pytest.mark.asyncio
async def test_maybe_attach_mode_b_lab_pool_from_trials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mode B without multi candidates: worker attaches research_trials top-K."""
    from types import SimpleNamespace

    trials = [
        SimpleNamespace(
            id="t-hi",
            instrument_id="AAA",
            params={"fastPeriod": 5, "slowPeriod": 20},
            preset_key="sma_crossover",
            strategy_name=None,
            strategy_definition_id="def-hi",
            is_score=2.0,
            fail_code=None,
        ),
        SimpleNamespace(
            id="t-lo",
            instrument_id="AAA",
            params={"fastPeriod": 8, "slowPeriod": 30},
            preset_key="sma_crossover",
            strategy_name=None,
            strategy_definition_id="def-lo",
            is_score=0.5,
            fail_code=None,
        ),
    ]

    list_kwargs: list[dict[str, Any]] = []

    class _TrialRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def list_trials(self, **kwargs: Any) -> tuple[list[Any], int]:
            list_kwargs.append(dict(kwargs))
            return list(trials), len(trials)

    monkeypatch.setattr(
        "bolsa_infrastructure.database.repositories.research_trial_repository"
        ".SqlAlchemyResearchTrialRepository",
        _TrialRepo,
    )

    pack: dict[str, Any] = {
        "mode": "B",
        "t0": "2026-01-15",
        "t1": "2026-02-15",
        "universe": ["AAA"],
        "labPoolTopK": 2,
        "barsBySymbol": {"AAA": []},
    }
    await worker._maybe_attach_mode_b_lab_pool(pack, session=object())  # type: ignore[arg-type]
    assert pack.get("labPoolSource") == "research_trials_top_k"
    assert pack.get("labPoolTopK") == 2
    cands = pack.get("labCandidates") or []
    assert len(cands) == 2
    assert {c["strategyDefinitionId"] for c in cands} == {"def-hi", "def-lo"}
    assert list_kwargs and list_kwargs[0].get("sort") == "is_score"


@pytest.mark.asyncio
async def test_maybe_attach_skips_when_multi_candidates_present() -> None:
    pack: dict[str, Any] = {
        "mode": "B",
        "t0": "2026-01-15",
        "universe": ["AAA"],
        "labCandidates": [
            {
                "symbol": "AAA",
                "executable": {"id": "a", "presetKey": "sma_crossover"},
                "strategyDefinitionId": "a",
            },
            {
                "symbol": "AAA",
                "executable": {"id": "b", "presetKey": "sma_crossover"},
                "strategyDefinitionId": "b",
            },
        ],
        "labPoolSource": "client_lab_candidates",
    }
    before = list(pack["labCandidates"])
    await worker._maybe_attach_mode_b_lab_pool(pack, session=object())  # type: ignore[arg-type]
    assert pack["labCandidates"] == before
    assert pack["labPoolSource"] == "client_lab_candidates"


@pytest.mark.asyncio
async def test_maybe_attach_skips_overwrites_forged_research_trials_source() -> None:
    pack: dict[str, Any] = {
        "mode": "B",
        "t0": "2026-01-15",
        "universe": ["AAA"],
        "labCandidates": [
            {
                "symbol": "AAA",
                "executable": {"id": "a", "presetKey": "sma_crossover"},
                "strategyDefinitionId": "a",
            },
            {
                "symbol": "AAA",
                "executable": {"id": "b", "presetKey": "sma_crossover"},
                "strategyDefinitionId": "b",
            },
        ],
        "labPoolSource": "research_trials_top_k",
    }
    await worker._maybe_attach_mode_b_lab_pool(pack, session=object())  # type: ignore[arg-type]
    assert pack["labPoolSource"] == "client_lab_candidates"


@pytest.mark.asyncio
async def test_freeze_pit_binding_context_uses_sector_and_ohlcv_le_t0(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import date, timedelta

    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        InstrumentSectorObservation,
    )

    calls: dict[str, Any] = {}

    class _SectorRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def latest_as_of(
            self, instrument_ids: list[str], *, as_of: str
        ) -> dict[str, InstrumentSectorObservation]:
            calls["ids"] = list(instrument_ids)
            calls["as_of"] = as_of
            return {
                "02f4563312794f9a813d60f1a": InstrumentSectorObservation(
                    instrument_id="02f4563312794f9a813d60f1a",
                    as_of="2025-12-31",
                    sector="technology",
                    source="dated_snapshot",
                    source_reference="external-export:2025:OR",
                    source_version="v1",
                    retrieved_at="2026-01-02T00:00:00+00:00",
                )
            }

    monkeypatch.setattr(
        worker, "SqlAlchemyInstrumentSectorObservationRepository", _SectorRepo
    )
    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        CanonicalInstrument,
    )

    instruments = {
        "02F4563312794F9A813D60F1A": CanonicalInstrument(
            key="02F4563312794F9A813D60F1A",
            instrument_id="02f4563312794f9a813d60f1a",
            symbol="OR",
            currency="EUR",
        )
    }
    start = date(2026, 1, 1)
    bars = []
    for i in range(20):
        day = (start + timedelta(days=i)).isoformat()
        bars.append(
            {
                "timestamp": f"{day}T00:00:00Z",
                "open": 10.0,
                "high": 10.0,
                "low": 10.0,
                "close": 10.0,
                "volume": 100.0,
            }
        )
    bars.append(
        {
            "timestamp": "2026-01-25T00:00:00Z",
            "open": 10.0,
            "high": 10.0,
            "low": 10.0,
            "close": 10_000.0,
            "volume": 1_000_000.0,
        }
    )
    pack: dict[str, Any] = {}
    await worker._freeze_pit_binding_context(
        pack,
        object(),  # type: ignore[arg-type]
        universe=["02F4563312794F9A813D60F1A"],
        t0="2026-01-20",
        bars_by_symbol={"02F4563312794F9A813D60F1A": bars},
        instruments=instruments,
    )
    assert calls == {
        "ids": ["02f4563312794f9a813d60f1a"],
        "as_of": "2026-01-20",
    }
    ctx = pack["bindingContext"]["02F4563312794F9A813D60F1A"]
    assert ctx["sector"] == "technology"
    assert ctx["sectorAsOf"] == "2025-12-31"
    assert ctx["sectorSource"] == "dated_snapshot"
    assert ctx["sectorReference"] == "external-export:2025:OR"
    assert ctx["sectorSourceVersion"] == "v1"
    assert ctx["currency"] == "EUR"
    assert ctx["liquidityCurrency"] == "EUR"
    assert ctx["liquidityAsOf"] == "2026-01-20"
    assert ctx["liquiditySessions"] == 20
    assert ctx["liquidityNotional"] == pytest.approx(1_000.0)
    assert pack["sectors"] == {"02F4563312794F9A813D60F1A": "technology"}


def test_latest_sector_observations_ignores_future_observations() -> None:
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        latest_sector_observations,
    )

    selected = latest_sector_observations(
        [
            (
                "02f4563312794f9a813d60f1a",
                "2025-12-31",
                "old-sector",
                "snapshot-a",
                "ref-a",
                "v1",
                "2026-01-02T00:00:00+00:00",
            ),
            (
                "02f4563312794f9a813d60f1a",
                "2026-01-02",
                "future-sector",
                "snapshot-b",
                "ref-b",
                "v1",
                "2026-01-03T00:00:00+00:00",
            ),
        ],
        as_of="2026-01-01",
    )
    # El casing canónico (minúsculas) se conserva: no hay upper() ciego.
    assert "02F4563312794F9A813D60F1A" not in selected
    obs = selected["02f4563312794f9a813d60f1a"]
    assert obs.sector == "old-sector"
    assert obs.as_of == "2025-12-31"
    assert obs.source_reference == "ref-a"
    assert obs.source_version == "v1"


@pytest.mark.asyncio
async def test_freeze_pit_context_fails_closed_on_missing_sector_and_liquidity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import date, timedelta

    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        InstrumentSectorObservation,
    )

    observations: dict[str, Any] = {}

    class _SectorRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def latest_as_of(self, _instrument_ids: Any, *, as_of: str) -> dict[str, Any]:
            del as_of
            return dict(observations)

    monkeypatch.setattr(
        worker, "SqlAlchemyInstrumentSectorObservationRepository", _SectorRepo
    )
    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        CanonicalInstrument,
    )

    instruments = {
        "AAA": CanonicalInstrument(
            key="AAA",
            instrument_id="aaa",
            symbol="AAA",
            currency="USD",
        )
    }
    start = date(2026, 1, 1)
    twenty = [
        {
            "timestamp": f"{(start + timedelta(days=i)).isoformat()}T00:00:00Z",
            "open": 10.0,
            "high": 10.0,
            "low": 10.0,
            "close": 10.0,
            "volume": 100.0,
        }
        for i in range(20)
    ]
    with pytest.raises(RuntimeError, match="pit_sector_missing:AAA"):
        await worker._freeze_pit_binding_context(
            {},
            object(),  # type: ignore[arg-type]
            universe=["AAA"],
            t0="2026-01-20",
            bars_by_symbol={"AAA": twenty},
            instruments=instruments,
        )
    observations["aaa"] = InstrumentSectorObservation(
        instrument_id="aaa",
        as_of="2025-12-31",
        sector="technology",
        source="dated_snapshot",
    )
    # Solo 19 barras <= t0; la barra futura no completa la ventana PIT.
    with pytest.raises(RuntimeError, match="pit_liquidity_missing:AAA"):
        await worker._freeze_pit_binding_context(
            {},
            object(),  # type: ignore[arg-type]
            universe=["AAA"],
            t0="2026-01-19",
            bars_by_symbol={
                "AAA": [
                    *twenty[:19],
                    {
                        "timestamp": "2026-01-25T00:00:00Z",
                        "open": 10.0,
                        "high": 10.0,
                        "low": 10.0,
                        "close": 10.0,
                        "volume": 100.0,
                    },
                ]
            },
            instruments=instruments,
        )

    # Divisa desconocida ⇒ falla cerrado.
    unknown_currency = {
        "AAA": CanonicalInstrument(
            key="AAA", instrument_id="aaa", symbol="AAA", currency=None
        )
    }
    with pytest.raises(RuntimeError, match="pit_currency_unknown:AAA"):
        await worker._freeze_pit_binding_context(
            {},
            object(),  # type: ignore[arg-type]
            universe=["AAA"],
            t0="2026-01-20",
            bars_by_symbol={"AAA": twenty},
            instruments=unknown_currency,
        )

    # Universo con divisas mixtas sin conversión PIT ⇒ falla cerrado.
    mixed_observations = {
        "aaa": InstrumentSectorObservation(
            instrument_id="aaa",
            as_of="2025-12-31",
            sector="technology",
            source="dated_snapshot",
        ),
        "bbb": InstrumentSectorObservation(
            instrument_id="bbb",
            as_of="2025-12-31",
            sector="healthcare",
            source="dated_snapshot",
        ),
    }
    observations.clear()
    observations.update(mixed_observations)
    mixed_instruments = {
        "AAA": CanonicalInstrument(
            key="AAA", instrument_id="aaa", symbol="AAA", currency="USD"
        ),
        "BBB": CanonicalInstrument(
            key="BBB", instrument_id="bbb", symbol="BBB", currency="EUR"
        ),
    }
    with pytest.raises(RuntimeError, match="pit_currency_mixed:EUR,USD"):
        await worker._freeze_pit_binding_context(
            {},
            object(),  # type: ignore[arg-type]
            universe=["AAA", "BBB"],
            t0="2026-01-20",
            bars_by_symbol={"AAA": twenty, "BBB": twenty},
            instruments=mixed_instruments,
        )


@pytest.mark.asyncio
async def test_resolve_pack_postgres_uses_canonical_lowercase_id_for_bars_and_sector(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, date, datetime, timedelta

    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        CanonicalInstrument,
    )
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        InstrumentSectorObservation,
    )

    real_id = "02f4563312794f9a813d60f1a"
    logical = real_id.upper()
    instruments = {
        logical: CanonicalInstrument(
            key=logical,
            instrument_id=real_id,
            symbol="OR",
            currency="EUR",
        )
    }

    async def _fake_resolve(_session: Any, _universe: Any) -> dict[str, CanonicalInstrument]:
        return instruments

    monkeypatch.setattr(worker, "resolve_canonical_instruments", _fake_resolve)

    class _SectorRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def latest_as_of(
            self, instrument_ids: list[str], *, as_of: str
        ) -> dict[str, InstrumentSectorObservation]:
            assert instrument_ids == [real_id]
            assert as_of == "2026-01-20"
            return {
                real_id: InstrumentSectorObservation(
                    instrument_id=real_id,
                    as_of="2025-12-31",
                    sector="consumer cyclical",
                    source="external_sector_history",
                    source_reference="export:2025:OR:row=17",
                    source_version="2025.1",
                    retrieved_at="2026-01-02T10:00:00+00:00",
                )
            }

    monkeypatch.setattr(
        worker, "SqlAlchemyInstrumentSectorObservationRepository", _SectorRepo
    )
    start = date(2026, 1, 1)
    bar_rows = [
        (
            real_id,
            datetime.combine(start + timedelta(days=i), datetime.min.time(), tzinfo=UTC),
            10.0,
            10.0,
            10.0,
            10.0,
            100.0,
        )
        for i in range(20)
    ]

    class _Result:
        def all(self) -> list[tuple[Any, ...]]:
            return bar_rows

    class _Session:
        def __init__(self) -> None:
            self.queries: list[Any] = []

        async def execute(self, stmt: Any) -> _Result:
            self.queries.append(stmt)
            return _Result()

    run = DiaDSimRun(
        id="run-objectid",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "mode": "A",
            "t0": "2026-01-20",
            "t1": "2026-02-01",
            "universe": [real_id],
            "policy": {"enabled": True},
        },
        attempt=1,
    )
    pack = await worker._resolve_pack(run, _Session())  # type: ignore[arg-type]
    assert pack["barsSource"] == worker.BARS_SOURCE_POSTGRES
    assert len(pack["barsBySymbol"][logical]) == 20
    ctx = pack["bindingContext"][logical]
    assert ctx["sector"] == "consumer cyclical"
    assert ctx["sectorReference"] == "export:2025:OR:row=17"
    assert ctx["currency"] == "EUR"
    assert ctx["liquiditySessions"] == 20
    assert pack["sectors"] == {logical: "consumer cyclical"}


@pytest.mark.asyncio
async def test_missing_pit_context_fails_before_execute(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)

    async def _fail_freeze(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("pit_sector_missing:AAA")

    monkeypatch.setattr(worker, "_freeze_pit_binding_context", _fail_freeze)
    execute_calls: list[Any] = []
    monkeypatch.setattr(
        worker,
        "execute_sim_walk_pack",
        lambda *a, **k: execute_calls.append((a, k)) or {},
    )
    run = DiaDSimRun(
        id="run-missing-context",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "t0": "2026-01-01",
            "t1": "2026-01-02",
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "barsBySymbol": {
                "AAA": [
                    {
                        "timestamp": "2026-01-01T00:00:00Z",
                        "open": 1,
                        "high": 1,
                        "low": 1,
                        "close": 1,
                        "volume": 1,
                    }
                ]
            },
        },
        attempt=1,
    )
    with pytest.raises(RuntimeError, match="pit_sector_missing:AAA"):
        await worker.run_dia_d_sim_run(run, _FakeFactory())  # type: ignore[arg-type]
    assert execute_calls == []


@pytest.mark.asyncio
async def test_run_stops_watcher_before_returning_no_late_progress(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    monkeypatch.setattr(worker, "lease_heartbeat_interval_seconds", lambda **_: 60.0)
    entered = threading.Event()
    release = asyncio.Event()

    async def _blocking_set_progress(
        self: _FakeRunRepo,
        run_id: str,
        progress: dict[str, Any],
        *,
        expected_attempt: int,
    ) -> bool:
        type(self).progress_calls.append((run_id, dict(progress), expected_attempt))
        entered.set()
        await release.wait()
        return True

    monkeypatch.setattr(_FakeRunRepo, "set_progress", _blocking_set_progress)

    async def _fake_resolve(_run: DiaDSimRun, _session: Any) -> dict[str, Any]:
        return {
            "t0": "2026-01-01",
            "t1": "2026-01-03",
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "barsBySymbol": {"AAA": []},
            "barsSource": worker.BARS_SOURCE_CLIENT,
        }

    monkeypatch.setattr(worker, "_resolve_pack", _fake_resolve)

    def _execute(*_a: Any, on_day_progress: Any = None, **_k: Any) -> dict[str, Any]:
        if on_day_progress is not None:
            on_day_progress({"usedTradingDays": 1, "index": 0, "day": "2026-01-01"})
        assert entered.wait(timeout=2.0)
        return {
            "aborted": False,
            "inputHash": "race",
            "schemaVersion": "dia-d-sim-walk-v6",
            "dailyCurve": [
                {"day": "2026-01-01"},
                {"day": "2026-01-02"},
                {"day": "2026-01-03"},
            ],
            "usedTradingDays": 3,
            "requestedTradingDays": 10,
        }

    monkeypatch.setattr(worker, "execute_sim_walk_pack", _execute)
    run = _run()
    result = await asyncio.wait_for(
        worker.run_dia_d_sim_run(run, _FakeFactory()),  # type: ignore[arg-type]
        timeout=5.0,
    )
    calls_after_return = len(_FakeRunRepo.progress_calls)
    await asyncio.sleep(0)
    assert result["inputHash"] == "race"
    assert calls_after_return == 1
    assert len(_FakeRunRepo.progress_calls) == calls_after_return
    release.set()


@pytest.mark.asyncio
async def test_process_next_persists_terminal_progress_from_curve(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    curve = [
        {"day": "2026-01-01"},
        {"day": "2026-01-02"},
        {"day": "2026-01-03"},
    ]

    async def _fake_run(_run: DiaDSimRun, _factory: Any) -> dict[str, Any]:
        return {
            "aborted": False,
            "inputHash": "terminal",
            "schemaVersion": "dia-d-sim-walk-v6",
            "dailyCurve": curve,
            "usedTradingDays": len(curve),
            "requestedTradingDays": 10,
        }

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _fake_run)
    _FakeRunRepo.run = _run()
    worked = await worker.process_next_dia_d_sim_run(_FakeFactory())  # type: ignore[arg-type]
    assert worked is True
    assert _FakeRunRepo.completed is not None
    assert _FakeRunRepo.completed_progress == {
        "usedTradingDays": 3,
        "aborted": False,
        "terminal": True,
        "requestedTradingDays": 10,
        "day": "2026-01-03",
        "index": 2,
    }


@pytest.mark.asyncio
async def test_process_next_persists_aborted_progress_and_zero_before_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    curve = [{"day": "2026-01-01"}, {"day": "2026-01-02"}]

    async def _aborted_run(_run: DiaDSimRun, _factory: Any) -> dict[str, Any]:
        return {
            "aborted": True,
            "inputHash": "aborted",
            "schemaVersion": "dia-d-sim-walk-v6",
            "dailyCurve": curve,
            "usedTradingDays": len(curve),
            "requestedTradingDays": 5,
        }

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _aborted_run)
    _FakeRunRepo.run = _run()
    assert await worker.process_next_dia_d_sim_run(_FakeFactory()) is True  # type: ignore[arg-type]
    assert _FakeRunRepo.cancelled_progress == {
        "usedTradingDays": 2,
        "aborted": True,
        "terminal": True,
        "requestedTradingDays": 5,
        "day": "2026-01-02",
        "index": 1,
    }

    async def _cancelled_before_start(_run: DiaDSimRun, _factory: Any) -> dict[str, Any]:
        return {
            "aborted": True,
            "schemaVersion": None,
            "notes": ["cancelled_before_start"],
        }

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _cancelled_before_start)
    assert await worker.process_next_dia_d_sim_run(_FakeFactory()) is True  # type: ignore[arg-type]
    assert _FakeRunRepo.cancelled_progress == {
        "usedTradingDays": 0,
        "aborted": True,
        "terminal": True,
        "index": -1,
    }


@pytest.mark.asyncio
async def test_process_next_fails_when_progress_curve_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: _settings())
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)

    async def _inconsistent(_run: DiaDSimRun, _factory: Any) -> dict[str, Any]:
        return {
            "aborted": False,
            "dailyCurve": [{"day": "2026-01-01"}, {"day": "2026-01-02"}],
            "usedTradingDays": 3,
        }

    monkeypatch.setattr(worker, "run_dia_d_sim_run", _inconsistent)
    _FakeRunRepo.run = _run()
    assert await worker.process_next_dia_d_sim_run(_FakeFactory()) is True  # type: ignore[arg-type]
    assert _FakeRunRepo.completed is None
    assert _FakeRunRepo.failed is not None
    assert "progress_inconsistent" in _FakeRunRepo.failed[1]


def test_universe_calendar_venue_resolves_single_and_rejects_mixed_or_unresolved() -> None:
    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        CanonicalInstrument,
    )

    def _instrument(
        key: str,
        exchange: str | None,
        *,
        symbol: str | None = None,
        country: str | None = "ES",
    ) -> CanonicalInstrument:
        return CanonicalInstrument(
            key=key,
            instrument_id=key.lower(),
            symbol=symbol or key,
            currency="EUR",
            exchange=exchange,
            country=country,
        )

    instruments = {
        "SAN": _instrument("SAN", "BME", symbol="SAN.MC"),
        "CHAOS": _instrument("CHAOS", "BMAD", symbol="CHAOS_ES"),
    }
    venue, error = worker._universe_calendar_venue(instruments, ["SAN", "CHAOS"])
    assert (venue, error) == ("BME", None)

    us_instruments = {
        "AAPL": _instrument("AAPL", "UNKNOWN", symbol="AAPL", country="US"),
    }
    assert worker._universe_calendar_venue(us_instruments, ["AAPL"]) == ("US", None)

    mixed = {
        "SAN": _instrument("SAN", "BME", symbol="SAN.MC"),
        "SAP": _instrument("SAP", "XETRA", symbol="SAP.DE", country="DE"),
    }
    venue, error = worker._universe_calendar_venue(mixed, ["SAN", "SAP"])
    assert venue is None
    assert error is not None and error.startswith("mixed_venues:")

    missing = {"SAN": _instrument("SAN", None)}
    venue, error = worker._universe_calendar_venue(missing, ["SAN"])
    assert venue is None
    assert error == "instrument_exchange_missing:SAN"


@pytest.mark.asyncio
@pytest.mark.parametrize("venue", ["BME", "XETRA", "US"])
async def test_run_dia_d_resolves_calendar_manifest_for_pack_venue(
    monkeypatch: pytest.MonkeyPatch,
    venue: str,
) -> None:
    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    monkeypatch.setattr(worker, "lease_heartbeat_interval_seconds", lambda **_: 60.0)

    async def _fake_resolve(_run: DiaDSimRun, _session: Any) -> dict[str, Any]:
        return {
            "_calendarVenue": venue,
            "t0": "2026-01-01",
            "t1": "2026-01-02",
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "barsBySymbol": {},
            "barsSource": worker.BARS_SOURCE_CLIENT,
        }

    monkeypatch.setattr(worker, "_resolve_pack", _fake_resolve)
    seen: dict[str, Any] = {}

    def _fake_execute(pack: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        assert "_calendarVenue" not in pack
        assert "_calendarVenueError" not in pack
        seen["manifest"] = kwargs["calendar_manifest_resolver"]()
        return {"aborted": False, "inputHash": "x", "schemaVersion": "dia-d-sim-walk-v5"}

    monkeypatch.setattr(worker, "execute_sim_walk_pack", _fake_execute)
    monkeypatch.setattr(
        worker,
        "_resolve_runtime_calendar_manifest",
        lambda resolved_venue: {"venue": resolved_venue},
    )
    result = await worker.run_dia_d_sim_run(_run(), _FakeFactory())  # type: ignore[arg-type]
    assert result["inputHash"] == "x"
    assert seen["manifest"] == {"venue": venue}


@pytest.mark.asyncio
async def test_run_dia_d_fails_closed_without_calendar_venue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_market.market_calendar import CalendarError

    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    monkeypatch.setattr(worker, "lease_heartbeat_interval_seconds", lambda **_: 60.0)

    async def _fake_resolve(_run: DiaDSimRun, _session: Any) -> dict[str, Any]:
        return {
            "t0": "2026-01-01",
            "t1": "2026-01-02",
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "barsBySymbol": {},
            "barsSource": worker.BARS_SOURCE_CLIENT,
        }

    monkeypatch.setattr(worker, "_resolve_pack", _fake_resolve)

    def _fake_execute(_pack: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        kwargs["calendar_manifest_resolver"]()
        return {}

    monkeypatch.setattr(worker, "execute_sim_walk_pack", _fake_execute)
    with pytest.raises(CalendarError, match="dia_d_calendar_venue_required"):
        await worker.run_dia_d_sim_run(_run(), _FakeFactory())  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_run_dia_d_fails_closed_with_unresolved_calendar_venue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_market.market_calendar import CalendarError

    monkeypatch.setattr(worker, "SqlAlchemyDiaDSimRunRepository", _FakeRunRepo)
    monkeypatch.setattr(worker, "lease_heartbeat_interval_seconds", lambda **_: 60.0)

    async def _fake_resolve(_run: DiaDSimRun, _session: Any) -> dict[str, Any]:
        return {
            "_calendarVenueError": "instrument_exchange_missing:AAA",
            "t0": "2026-01-01",
            "t1": "2026-01-02",
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "barsBySymbol": {},
            "barsSource": worker.BARS_SOURCE_CLIENT,
        }

    monkeypatch.setattr(worker, "_resolve_pack", _fake_resolve)

    def _fake_execute(_pack: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        kwargs["calendar_manifest_resolver"]()
        return {}

    monkeypatch.setattr(worker, "execute_sim_walk_pack", _fake_execute)
    with pytest.raises(CalendarError, match="dia_d_calendar_venue_unresolved"):
        await worker.run_dia_d_sim_run(_run(), _FakeFactory())  # type: ignore[arg-type]


def _twenty_bars() -> list[dict[str, Any]]:
    from datetime import date, timedelta

    start = date(2026, 1, 1)
    return [
        {
            "timestamp": f"{(start + timedelta(days=i)).isoformat()}T00:00:00Z",
            "open": 10.0,
            "high": 10.0,
            "low": 10.0,
            "close": 10.0,
            "volume": 100.0,
        }
        for i in range(20)
    ]


@pytest.mark.asyncio
async def test_freeze_pit_context_sector_fallback_opt_in_declares_gap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        CanonicalInstrument,
    )
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        InstrumentSectorObservation,
    )

    calls: dict[str, Any] = {}
    available = {
        "aaa": InstrumentSectorObservation(
            instrument_id="aaa",
            as_of="2026-12-18",
            sector="financial services",
            source="instrument_sector_observations",
            source_reference="ref",
            source_version="v1",
            retrieved_at="2026-12-18T10:00:00+00:00",
        )
    }

    class _SectorRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def latest_as_of(
            self, instrument_ids: list[str], *, as_of: str
        ) -> dict[str, InstrumentSectorObservation]:
            calls["as_of_ids"] = list(instrument_ids)
            calls["as_of"] = as_of
            return {}

        async def latest_available(
            self, instrument_ids: list[str]
        ) -> dict[str, InstrumentSectorObservation]:
            calls["available_ids"] = list(instrument_ids)
            return dict(available)

    monkeypatch.setattr(
        worker, "SqlAlchemyInstrumentSectorObservationRepository", _SectorRepo
    )
    instruments = {
        "AAA": CanonicalInstrument(
            key="AAA",
            instrument_id="aaa",
            symbol="AAA",
            currency="EUR",
            exchange="BME",
        )
    }
    bars = {"AAA": _twenty_bars()}

    with pytest.raises(RuntimeError, match="pit_sector_missing:AAA"):
        await worker._freeze_pit_binding_context(
            {},
            object(),  # type: ignore[arg-type]
            universe=["AAA"],
            t0="2026-01-20",
            bars_by_symbol=bars,
            instruments=instruments,
        )
    assert "available_ids" not in calls

    pack: dict[str, Any] = {"declaredGaps": ["durable_identity_selected_as_of_t0"]}
    await worker._freeze_pit_binding_context(
        pack,
        object(),  # type: ignore[arg-type]
        universe=["AAA"],
        t0="2026-01-20",
        bars_by_symbol=bars,
        instruments=instruments,
        allow_sector_as_of_fallback=True,
    )
    assert calls["as_of"] == "2026-01-20"
    assert calls["available_ids"] == ["aaa"]
    ctx = pack["bindingContext"]["AAA"]
    assert ctx["sector"] == "financial services"
    # Se conserva la fecha real de la observación, nunca se falsea a t0.
    assert ctx["sectorAsOf"] == "2026-12-18"
    assert ctx["liquidityAsOf"] == "2026-01-20"
    assert pack["declaredGaps"] == [
        "durable_identity_selected_as_of_t0",
        "pit_sector_missing_as_of_fallback",
    ]

    # Con opt-in pero sin ninguna observación disponible sigue fallando cerrado.
    available.clear()
    with pytest.raises(RuntimeError, match="pit_sector_missing:AAA"):
        await worker._freeze_pit_binding_context(
            {},
            object(),  # type: ignore[arg-type]
            universe=["AAA"],
            t0="2026-01-20",
            bars_by_symbol=bars,
            instruments=instruments,
            allow_sector_as_of_fallback=True,
        )


class _BarSession:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows

    async def execute(self, _stmt: Any) -> Any:
        rows = self._rows

        class _Result:
            def all(self) -> list[tuple[Any, ...]]:
                return list(rows)

        return _Result()


@pytest.mark.asyncio
async def test_resolve_pack_uses_value_instrument_id_without_symbol_ambiguity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime

    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        CanonicalInstrument,
    )

    canonical = CanonicalInstrument(
        key="SAN",
        instrument_id="santander-id",
        symbol="SAN",
        currency="EUR",
        exchange="BME",
        country="ES",
        yahoo_symbol="SAN.MC",
    )

    async def _by_id(_session: Any, identifier: str) -> CanonicalInstrument:
        assert identifier == "santander-id"
        return canonical

    async def _never_by_symbol(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("no debe resolver por ticker cuando hay valueInstrumentId")

    captured: dict[str, Any] = {}

    async def _fake_freeze(pack: dict[str, Any], *_a: Any, **kwargs: Any) -> None:
        captured["universe"] = list(kwargs["universe"])
        captured["instruments"] = dict(kwargs["instruments"])
        captured["allow"] = kwargs.get("allow_sector_as_of_fallback")
        pack["bindingContext"] = {}

    async def _fake_strategy(
        pack: dict[str, Any], _session: Any, symbol: str, **kwargs: Any
    ) -> None:
        captured["strategy_symbol"] = symbol
        captured["canonical_ids"] = dict(kwargs.get("canonical_ids") or {})

    monkeypatch.setattr(worker, "resolve_canonical_instrument_by_id", _by_id)
    monkeypatch.setattr(worker, "resolve_canonical_instruments", _never_by_symbol)
    monkeypatch.setattr(worker, "_freeze_pit_binding_context", _fake_freeze)
    monkeypatch.setattr(worker, "_resolve_value_strategy", _fake_strategy)
    _stub_value_study_gates(monkeypatch)

    bar_rows = [
        (
            "santander-id",
            datetime(2026, 1, day, tzinfo=UTC),
            10.0,
            10.0,
            10.0,
            10.0,
            100.0,
        )
        for day in range(1, 21)
    ]
    run = DiaDSimRun(
        id="run-by-id",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "mode": "A",
            "t0": "2026-01-20",
            "t1": "2026-02-01",
            "universe": ["SAN"],
            "valueSymbol": "SAN",
            "valueInstrumentId": "santander-id",
            "policy": {"enabled": True},
        },
        attempt=1,
    )
    pack = await worker._resolve_pack(run, _BarSession(bar_rows))  # type: ignore[arg-type]
    assert captured["universe"] == ["SAN"]
    assert captured["instruments"]["SAN"].instrument_id == "santander-id"
    assert captured["strategy_symbol"] == "SAN"
    assert captured["canonical_ids"] == {"SAN": "santander-id"}
    assert "pit_instrument_symbol_mismatch" not in (pack.get("declaredGaps") or [])
    assert len(pack["barsBySymbol"]["SAN"]) == 20


@pytest.mark.asyncio
async def test_resolve_pack_value_instrument_id_mismatch_uses_canonical_symbol_and_declares_gap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime

    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        CanonicalInstrument,
    )

    canonical = CanonicalInstrument(
        key="SANOFI-ID",
        instrument_id="sanofi-id",
        symbol="SAN.PA",
        currency="EUR",
        exchange="UNKNOWN",
        country="FR",
        yahoo_symbol="SAN.PA",
    )

    async def _by_id(_session: Any, _identifier: str) -> CanonicalInstrument:
        return canonical

    async def _never_by_symbol(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("no debe resolver por ticker cuando hay valueInstrumentId")

    captured: dict[str, Any] = {}

    async def _fake_freeze(pack: dict[str, Any], *_a: Any, **kwargs: Any) -> None:
        captured["universe"] = list(kwargs["universe"])
        captured["instruments"] = dict(kwargs["instruments"])
        pack["bindingContext"] = {}

    async def _fake_strategy(
        pack: dict[str, Any], _session: Any, symbol: str, **kwargs: Any
    ) -> None:
        captured["strategy_symbol"] = symbol
        captured["canonical_ids"] = dict(kwargs.get("canonical_ids") or {})

    monkeypatch.setattr(worker, "resolve_canonical_instrument_by_id", _by_id)
    monkeypatch.setattr(worker, "resolve_canonical_instruments", _never_by_symbol)
    monkeypatch.setattr(worker, "_freeze_pit_binding_context", _fake_freeze)
    monkeypatch.setattr(worker, "_resolve_value_strategy", _fake_strategy)
    _stub_value_study_gates(monkeypatch)

    bar_rows = [
        (
            "sanofi-id",
            datetime(2026, 1, day, tzinfo=UTC),
            10.0,
            10.0,
            10.0,
            10.0,
            100.0,
        )
        for day in range(1, 21)
    ]
    run = DiaDSimRun(
        id="run-mismatch",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "mode": "A",
            "t0": "2026-01-20",
            "t1": "2026-02-01",
            "universe": ["SAN"],
            "valueSymbol": "SAN",
            "valueInstrumentId": "sanofi-id",
            "policy": {"enabled": True},
        },
        attempt=1,
    )
    pack = await worker._resolve_pack(run, _BarSession(bar_rows))  # type: ignore[arg-type]
    assert pack["valueSymbol"] == "SAN.PA"
    assert pack["universe"] == ["SAN.PA"]
    assert captured["universe"] == ["SAN.PA"]
    assert captured["strategy_symbol"] == "SAN.PA"
    assert captured["canonical_ids"] == {"SAN.PA": "sanofi-id"}
    assert "pit_instrument_symbol_mismatch" in pack["declaredGaps"]
    assert len(pack["barsBySymbol"]["SAN.PA"]) == 20


@pytest.mark.asyncio
async def test_resolve_pack_unknown_value_instrument_id_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        InstrumentResolutionError,
    )

    async def _missing(_session: Any, identifier: str) -> Any:
        raise InstrumentResolutionError(
            f"pit_instrument_unknown:{identifier.upper()}"
        )

    monkeypatch.setattr(worker, "resolve_canonical_instrument_by_id", _missing)
    run = DiaDSimRun(
        id="run-unknown",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "mode": "A",
            "t0": "2026-01-20",
            "t1": "2026-02-01",
            "universe": ["SAN"],
            "valueSymbol": "SAN",
            "valueInstrumentId": "no-existe",
            "policy": {"enabled": True},
        },
        attempt=1,
    )
    with pytest.raises(
        InstrumentResolutionError, match="pit_instrument_unknown:NO-EXISTE"
    ):
        await worker._resolve_pack(run, _BarSession([]))  # type: ignore[arg-type]


class _WeekdayManifest:
    def __init__(self) -> None:
        from datetime import date

        self.coverage_start = date(2019, 1, 1)
        self.coverage_end = date(2027, 12, 31)

    def trading_days(self, start: Any, end: Any) -> list[Any]:
        from datetime import timedelta

        out = []
        cursor = start
        while cursor <= end:
            if cursor.weekday() < 5:
                out.append(cursor)
            cursor += timedelta(days=1)
        return out


def _weekdays(start: Any, end: Any) -> list[Any]:
    from datetime import timedelta

    out = []
    cursor = start
    while cursor <= end:
        if cursor.weekday() < 5:
            out.append(cursor)
        cursor += timedelta(days=1)
    return out


class _WindowSession:
    """Sesión fake para resolución de ventana: barras + scalar PIT."""

    def __init__(
        self,
        instrument_id: str,
        days: list[Any],
        scalar_returns: list[Any] | None = None,
    ) -> None:
        self.instrument_id = instrument_id
        self.days = sorted(days)
        self._scalar_returns = list(scalar_returns or [])
        self.scalar_calls = 0
        self.execute_calls = 0

    async def scalar(self, _stmt: Any) -> Any:
        idx = self.scalar_calls
        self.scalar_calls += 1
        if idx < len(self._scalar_returns):
            return self._scalar_returns[idx]
        return None

    async def execute(self, _stmt: Any) -> Any:
        from datetime import UTC, datetime

        self.execute_calls += 1
        rows = [
            (
                self.instrument_id,
                datetime(day.year, day.month, day.day, tzinfo=UTC),
                10.0,
                10.0,
                10.0,
                10.0,
                1000.0,
            )
            for day in self.days
        ]

        class _Result:
            def all(self_inner) -> list[tuple[Any, ...]]:
                return list(rows)

        return _Result()


def _window_instrument(symbol: str = "AAA", *, instrument_id: str = "aaa") -> Any:
    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        CanonicalInstrument,
    )

    return CanonicalInstrument(
        key=symbol,
        instrument_id=instrument_id,
        symbol=symbol,
        currency="EUR",
        exchange="BME",
        country="ES",
        yahoo_symbol=f"{symbol}.MC",
    )


def _stub_value_study_gates(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _fake_quality(*_a: Any, **_k: Any) -> dict[str, Any]:
        return {
            "passed": True,
            "reasons": [],
            "gaps": [],
            "venue": "BME",
            "barCount": 100,
            "firstBar": None,
            "lastBar": None,
            "adjCloseRatio": 1.0,
            "details": {},
        }

    async def _fake_fa(
        _session: Any, pack: dict[str, Any], *_a: Any, **_k: Any
    ) -> None:
        pack["studyFaByDay"] = {}

    monkeypatch.setattr(worker, "_evaluate_pack_quality", _fake_quality)
    monkeypatch.setattr(worker, "_attach_study_fa_by_day", _fake_fa)


def _patch_window_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    *,
    instruments: dict[str, Any],
    captured: dict[str, Any] | None = None,
) -> None:
    async def _fake_resolve(_session: Any, _universe: Any) -> dict[str, Any]:
        return dict(instruments)

    async def _fake_freeze(pack: dict[str, Any], *_a: Any, **kwargs: Any) -> None:
        if captured is not None:
            captured["freeze"] = dict(kwargs)
        pack["bindingContext"] = {}

    async def _fake_strategy(
        pack: dict[str, Any], _session: Any, _symbol: str, **kwargs: Any
    ) -> None:
        if captured is not None:
            captured["strategy"] = {"symbol": _symbol, **kwargs}
        pack.setdefault("executables", {})

    monkeypatch.setattr(worker, "resolve_canonical_instruments", _fake_resolve)
    monkeypatch.setattr(worker, "_freeze_pit_binding_context", _fake_freeze)
    monkeypatch.setattr(worker, "_resolve_value_strategy", _fake_strategy)
    monkeypatch.setattr(
        worker, "_resolve_runtime_calendar_manifest", lambda _venue: _WeekdayManifest()
    )
    _stub_value_study_gates(monkeypatch)


@pytest.mark.asyncio
async def test_resolve_pack_long_value_range_uses_certified_market_not_trial_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import date, timedelta

    requested_start = date(2020, 1, 1)
    certified_start = date(2021, 10, 27)
    requested_end = date(2026, 12, 19)
    lookback_start = certified_start - timedelta(days=200)
    days = _weekdays(lookback_start, date(2026, 12, 18))
    session = _WindowSession("santander-id", days)
    instruments = {
        "SAN": _window_instrument("SAN", instrument_id="santander-id"),
    }
    captured: dict[str, Any] = {}
    _patch_window_dependencies(monkeypatch, instruments=instruments, captured=captured)
    run = DiaDSimRun(
        id="run-san-long",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "mode": "A",
            "t0": requested_start.isoformat(),
            "t1": requested_end.isoformat(),
            "universe": ["SAN"],
            "valueSymbol": "SAN",
            "policy": {"enabled": True},
            "maxTradingDays": 10,
        },
        attempt=1,
    )
    pack = await worker._resolve_pack(run, session)  # type: ignore[arg-type]
    resolution = pack["_windowResolution"]
    assert resolution["requestedWindow"] == {
        "t0": requested_start.isoformat(),
        "t1": requested_end.isoformat(),
    }
    assert "strategy_pit_available_from" not in resolution["windowFallback"]["reasons"]
    assert pack["t0"] < "2026-10-30"
    assert pack["t0"].startswith("2021-")
    assert pack["t1"] == "2026-12-18"
    assert resolution["effectiveWindow"]["sessions"] > 200
    assert pack["maxTradingDays"] == resolution["effectiveWindow"]["sessions"]
    assert pack["studyExperiment"] == "counterfactual"
    assert len(pack["barsBySymbol"]["SAN"]) > 200
    assert captured["strategy"]["symbol"] == "SAN"


@pytest.mark.asyncio
async def test_resolve_pack_value_quality_gate_blocks_long_study(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import date, timedelta

    requested_start = date(2021, 10, 27)
    requested_end = date(2026, 12, 18)
    lookback_start = requested_start - timedelta(days=200)
    days = _weekdays(lookback_start, requested_end)
    session = _WindowSession("acs-id", days)
    instruments = {
        "ACS": _window_instrument("ACS", instrument_id="acs-id"),
    }
    _patch_window_dependencies(monkeypatch, instruments=instruments)

    async def _fail_quality(*_a: Any, **_k: Any) -> dict[str, Any]:
        return {
            "passed": False,
            "reasons": ["quality_adj_close_missing", "quality_weekend_bars"],
            "gaps": [],
            "venue": "BME",
            "barCount": 156,
            "firstBar": "2026-07-02",
            "lastBar": "2026-12-18",
            "adjCloseRatio": 0.23,
            "details": {},
        }

    monkeypatch.setattr(worker, "_evaluate_pack_quality", _fail_quality)
    run = DiaDSimRun(
        id="run-acs-quality",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "mode": "A",
            "t0": requested_start.isoformat(),
            "t1": requested_end.isoformat(),
            "universe": ["ACS"],
            "valueSymbol": "ACS",
            "policy": {"enabled": True},
        },
        attempt=1,
    )
    with pytest.raises(RuntimeError, match="quality_gate_failed"):
        await worker._resolve_pack(run, session)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_resolve_pack_covered_range_has_no_window_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import date, timedelta

    requested_start = date(2026, 11, 2)
    requested_end = date(2026, 12, 18)
    lookback_start = requested_start - timedelta(days=200)
    days = _weekdays(lookback_start, requested_end)
    session = _WindowSession("santander-id", days)
    instruments = {
        "SAN": _window_instrument("SAN", instrument_id="santander-id"),
    }
    _patch_window_dependencies(monkeypatch, instruments=instruments)
    run = DiaDSimRun(
        id="run-san-covered",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "mode": "A",
            "t0": requested_start.isoformat(),
            "t1": requested_end.isoformat(),
            "universe": ["SAN"],
            "valueSymbol": "SAN",
            "policy": {"enabled": True},
            "maxTradingDays": 5,
        },
        attempt=1,
    )
    pack = await worker._resolve_pack(run, session)  # type: ignore[arg-type]
    resolution = pack["_windowResolution"]
    assert resolution["windowFallback"]["limited"] is False
    assert resolution["windowFallback"]["reasons"] == []
    assert resolution["effectiveWindow"]["t0"] == requested_start.isoformat()
    assert resolution["effectiveWindow"]["t1"] == requested_end.isoformat()
    assert resolution["effectiveWindow"]["sessions"] > 5
    assert pack["t0"] == requested_start.isoformat()
    assert pack["t1"] == requested_end.isoformat()
    assert pack["maxTradingDays"] == resolution["effectiveWindow"]["sessions"]
    assert pack["studyExperiment"] == "counterfactual"


@pytest.mark.asyncio
async def test_resolve_pack_backfill_success_expands_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import date

    requested_start = date(2026, 11, 2)
    requested_end = date(2026, 12, 18)
    all_days = _weekdays(date(2026, 1, 1), requested_end)
    gap_start, gap_end = date(2026, 11, 3), date(2026, 11, 10)
    initial_days = [day for day in all_days if not (gap_start <= day <= gap_end)]
    session = _WindowSession("aaa", initial_days)
    backfill_calls: list[dict[str, Any]] = []

    async def _fake_backfill(
        _session: Any,
        _instrument: Any,
        *,
        from_date: date,
        to_date: date,
    ) -> dict[str, Any]:
        backfill_calls.append({"from": from_date, "to": to_date})
        session.days = list(all_days)
        return {
            "attempted": True,
            "provider": "yahoo",
            "bars_added": 6,
            "window": {
                "from": from_date.isoformat(),
                "to": to_date.isoformat(),
            },
            "status": "completed",
            "detail": "bars_added=6",
        }

    monkeypatch.setattr(worker, "_backfill_instrument_bars", _fake_backfill)
    _patch_window_dependencies(monkeypatch, instruments={"AAA": _window_instrument()})
    run = DiaDSimRun(
        id="run-backfill-ok",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "mode": "A",
            "t0": requested_start.isoformat(),
            "t1": requested_end.isoformat(),
            "universe": ["AAA"],
            "policy": {"enabled": True},
        },
        attempt=1,
    )
    pack = await worker._resolve_pack(run, session)  # type: ignore[arg-type]
    resolution = pack["_windowResolution"]
    assert backfill_calls
    assert resolution["windowFallback"]["limited"] is False
    assert resolution["windowFallback"]["reasons"] == []
    assert resolution["windowFallback"]["backfill"] == {
        "attempted": True,
        "status": "completed",
        "detail": "AAA:completed:bars_added=6",
        "perSymbol": {
            "AAA": {
                "attempted": True,
                "provider": "yahoo",
                "bars_added": 6,
                "window": {
                    "from": backfill_calls[0]["from"].isoformat(),
                    "to": backfill_calls[0]["to"].isoformat(),
                },
                "status": "completed",
                "detail": "bars_added=6",
            }
        },
    }
    assert resolution["effectiveWindow"]["t0"] == requested_start.isoformat()
    assert resolution["effectiveWindow"]["t1"] == requested_end.isoformat()


@pytest.mark.asyncio
async def test_resolve_pack_backfill_failure_clamps_to_contiguous_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import date

    requested_start = date(2026, 11, 2)
    requested_end = date(2026, 12, 18)
    all_days = _weekdays(date(2026, 1, 1), requested_end)
    gap_start, gap_end = date(2026, 11, 3), date(2026, 11, 10)
    initial_days = [day for day in all_days if not (gap_start <= day <= gap_end)]
    session = _WindowSession("aaa", initial_days)
    backfill_calls: list[dict[str, Any]] = []

    async def _fake_backfill(
        _session: Any,
        _instrument: Any,
        *,
        from_date: date,
        to_date: date,
    ) -> dict[str, Any]:
        backfill_calls.append({"from": from_date, "to": to_date})
        return {"attempted": True, "status": "failed", "detail": "timeout"}

    monkeypatch.setattr(worker, "_backfill_instrument_bars", _fake_backfill)
    _patch_window_dependencies(monkeypatch, instruments={"AAA": _window_instrument()})
    run = DiaDSimRun(
        id="run-backfill-fail",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "mode": "A",
            "t0": requested_start.isoformat(),
            "t1": requested_end.isoformat(),
            "universe": ["AAA"],
            "policy": {"enabled": True},
        },
        attempt=1,
    )
    pack = await worker._resolve_pack(run, session)  # type: ignore[arg-type]
    resolution = pack["_windowResolution"]
    assert backfill_calls
    assert resolution["windowFallback"]["limited"] is True
    reasons = set(resolution["windowFallback"]["reasons"])
    assert reasons == {"bars_gap_skipped", "backfill_failed"}
    assert resolution["windowFallback"]["backfill"]["status"] == "failed"
    # Última sesión del hueco (2026-11-10) + 1 sesión hábil = 2026-11-11.
    assert resolution["effectiveWindow"]["t0"] == "2026-11-11"
    assert resolution["effectiveWindow"]["t1"] == requested_end.isoformat()
    assert pack["t0"] == "2026-11-11"


@pytest.mark.asyncio
async def test_resolve_pack_long_generic_range_allows_over_800_bars_and_expands_days(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import date, timedelta

    requested_start = date(2023, 1, 2)
    requested_end = date(2026, 12, 18)
    lookback_start = requested_start - timedelta(days=200)
    days = _weekdays(lookback_start, requested_end)
    session = _WindowSession("aaa", days)
    captured: dict[str, Any] = {}
    _patch_window_dependencies(
        monkeypatch,
        instruments={"AAA": _window_instrument()},
        captured=captured,
    )
    run = DiaDSimRun(
        id="run-generic-long",
        account_id="acc-1",
        status=SIM_RUN_STATUS_RUNNING,
        payload={
            "mode": "A",
            "t0": requested_start.isoformat(),
            "t1": requested_end.isoformat(),
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "maxTradingDays": 260,
            "allowSectorAsOfFallback": True,
        },
        attempt=1,
    )
    pack = await worker._resolve_pack(run, session)  # type: ignore[arg-type]
    resolution = pack["_windowResolution"]
    assert len(pack["barsBySymbol"]["AAA"]) > 800
    assert resolution["effectiveWindow"]["sessions"] > 800
    assert pack["maxTradingDays"] == resolution["effectiveWindow"]["sessions"]
    assert pack["maxTradingDays"] > 260
    assert resolution["windowFallback"]["limited"] is False
    assert captured["freeze"]["allow_sector_as_of_fallback"] is True


@pytest.mark.asyncio
async def test_backfill_instrument_bars_reports_unavailable_provider_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bolsa_api.api.dependencies as api_dependencies
    from bolsa_domain.entities.market_provider import CAPABILITY_OHLCV

    class _Resolver:
        async def resolve_capability(self, capability: str) -> Any:
            assert capability == CAPABILITY_OHLCV
            return SimpleNamespace(provider=None, reason="provider_disabled")

    monkeypatch.setattr(
        api_dependencies,
        "get_market_provider_config_resolver",
        lambda _session: _Resolver(),
    )
    result = await worker._backfill_instrument_bars(
        object(),  # type: ignore[arg-type]
        SimpleNamespace(instrument_id="inst-1", yahoo_symbol="SAN.MC"),  # type: ignore[arg-type]
        from_date=__import__("datetime").date(2026, 1, 1),
        to_date=__import__("datetime").date(2026, 1, 31),
    )
    assert result == {
        "attempted": True,
        "provider": None,
        "bars_added": 0,
        "window": {"from": "2026-01-01", "to": "2026-01-31"},
        "status": "unavailable",
        "detail": "provider_disabled",
    }

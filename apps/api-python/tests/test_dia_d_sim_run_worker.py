"""Worker Sim Walk — fail_exhausted, latido y desenlace por aborted (hermético)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

import bolsa_api.background.dia_d_sim_run_worker as worker
from bolsa_domain.entities.dia_d_sim_run import (
    SIM_RUN_STATUS_RUNNING,
    DiaDSimRun,
)


class _FakeSessions:
    async def __aenter__(self) -> _FakeSessions:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def commit(self) -> None:
        return None


class _FakeFactory:
    def __call__(self) -> _FakeSessions:
        return _FakeSessions()


class _FakeRunRepo:
    run: DiaDSimRun | None = None
    exhausted_kwargs: dict[str, Any] | None = None
    claim_kwargs: dict[str, Any] | None = None
    completed: tuple[str, dict[str, Any], str | None] | None = None
    cancelled: tuple[str, dict[str, Any] | None] | None = None
    failed: tuple[str, str] | None = None
    heartbeats: list[str] = []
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

    async def complete(
        self,
        run_id: str,
        result: dict[str, Any],
        *,
        input_hash: str | None = None,
    ) -> None:
        type(self).completed = (run_id, result, input_hash)

    async def mark_cancelled(
        self, run_id: str, *, result: dict[str, Any] | None = None
    ) -> None:
        type(self).cancelled = (run_id, result)

    async def fail(self, run_id: str, error: str) -> None:
        type(self).failed = (run_id, error)

    async def is_cancel_requested(self, _run_id: str) -> bool:
        return type(self).cancel_requested

    async def set_progress(self, _run_id: str, _progress: dict[str, Any]) -> None:
        return None

    async def touch_heartbeat(self, run_id: str) -> None:
        type(self).heartbeats.append(run_id)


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
    _FakeRunRepo.cancelled = None
    _FakeRunRepo.failed = None
    _FakeRunRepo.heartbeats = []
    _FakeRunRepo.cancel_requested = False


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

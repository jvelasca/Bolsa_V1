"""Worker Sim Walk — fail_exhausted, latido y desenlace por aborted (hermético)."""

from __future__ import annotations

import time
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
    completed: tuple[str, dict[str, Any], str | None, int] | None = None
    cancelled: tuple[str, dict[str, Any] | None, int] | None = None
    failed: tuple[str, str, int] | None = None
    fail_attempt_mismatch = False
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

    async def complete(
        self,
        run_id: str,
        result: dict[str, Any],
        *,
        expected_attempt: int,
        input_hash: str | None = None,
    ) -> bool:
        type(self).completed = (run_id, result, input_hash, expected_attempt)
        return True

    async def mark_cancelled(
        self,
        run_id: str,
        *,
        expected_attempt: int,
        result: dict[str, Any] | None = None,
    ) -> bool:
        type(self).cancelled = (run_id, result, expected_attempt)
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
    _FakeRunRepo.cancelled = None
    _FakeRunRepo.failed = None
    _FakeRunRepo.heartbeats = []
    _FakeRunRepo.progress_calls = []
    _FakeRunRepo.cancel_requested = False
    _FakeRunRepo.fail_attempt_mismatch = False
    _FakeRunRepo.progress_fence_false = False
    _FakeRunRepo.heartbeat_fence_false = False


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

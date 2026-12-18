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
    completed_progress: dict[str, Any] | None = None
    cancelled: tuple[str, dict[str, Any] | None, int] | None = None
    cancelled_progress: dict[str, Any] | None = None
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
        progress: dict[str, Any] | None = None,
    ) -> bool:
        type(self).completed = (run_id, result, input_hash, expected_attempt)
        type(self).completed_progress = dict(progress) if progress is not None else None
        return True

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

    async def _fake_freeze(
        pack: dict[str, Any],
        _session: Any,
        *,
        universe: list[str],
        t0: str,
        bars_by_symbol: dict[str, list[Any]],
    ) -> None:
        del bars_by_symbol, t0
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
    ) -> None:
        del bars_by_symbol, t0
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

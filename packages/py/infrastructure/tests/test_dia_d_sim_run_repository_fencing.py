"""Fencing de intento en ``set_progress`` / ``touch_heartbeat`` (ADR-056 deuda)."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from bolsa_domain.entities.dia_d_sim_run import (
    SIM_RUN_STATUS_COMPLETED,
    SIM_RUN_STATUS_RUNNING,
)
from bolsa_infrastructure.database.repositories.dia_d_sim_run_repository import (
    SqlAlchemyDiaDSimRunRepository,
)


def _row(
    *,
    attempt: int = 1,
    status: str = SIM_RUN_STATUS_RUNNING,
    progress: dict[str, Any] | None = None,
    heartbeat_at: datetime | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id="run-1",
        status=status,
        attempt=attempt,
        progress=dict(progress or {}),
        heartbeat_at=heartbeat_at,
    )


def _repo_with_row(row: SimpleNamespace | None) -> SqlAlchemyDiaDSimRunRepository:
    session = SimpleNamespace(flush=AsyncMock())
    repo = SqlAlchemyDiaDSimRunRepository(session)  # type: ignore[arg-type]
    repo._row = AsyncMock(return_value=row)  # type: ignore[method-assign]
    return repo


@pytest.mark.asyncio
async def test_set_progress_applies_when_attempt_matches() -> None:
    fixed = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    row = _row(attempt=2, progress={"day": 1})
    repo = _repo_with_row(row)

    ok = await repo.set_progress(
        "run-1", {"day": 2}, expected_attempt=2, now=fixed
    )

    assert ok is True
    assert row.progress["day"] == 2
    assert row.heartbeat_at == fixed
    repo._session.flush.assert_awaited_once()  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_set_progress_rejects_stale_attempt() -> None:
    fixed = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    original_hb = datetime(2026, 12, 14, 11, 0, tzinfo=UTC)
    row = _row(attempt=3, progress={"day": 1}, heartbeat_at=original_hb)
    repo = _repo_with_row(row)

    ok = await repo.set_progress(
        "run-1", {"day": 99}, expected_attempt=2, now=fixed
    )

    assert ok is False
    assert row.progress == {"day": 1}
    assert row.heartbeat_at == original_hb
    repo._session.flush.assert_not_awaited()  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_touch_heartbeat_applies_when_attempt_matches() -> None:
    fixed = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    row = _row(attempt=1)
    repo = _repo_with_row(row)

    ok = await repo.touch_heartbeat("run-1", expected_attempt=1, now=fixed)

    assert ok is True
    assert row.heartbeat_at == fixed
    repo._session.flush.assert_awaited_once()  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_touch_heartbeat_rejects_stale_attempt() -> None:
    fixed = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    original_hb = datetime(2026, 12, 14, 11, 0, tzinfo=UTC)
    row = _row(attempt=4, heartbeat_at=original_hb)
    repo = _repo_with_row(row)

    ok = await repo.touch_heartbeat("run-1", expected_attempt=1, now=fixed)

    assert ok is False
    assert row.heartbeat_at == original_hb
    repo._session.flush.assert_not_awaited()  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_complete_rejects_stale_attempt() -> None:
    fixed = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    row = _row(attempt=2)
    repo = _repo_with_row(row)

    ok = await repo.complete(
        "run-1",
        {"aborted": False},
        expected_attempt=1,
        now=fixed,
    )

    assert ok is False
    assert row.status == SIM_RUN_STATUS_RUNNING
    repo._session.flush.assert_not_awaited()  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_fail_and_mark_cancelled_require_matching_attempt() -> None:
    fixed = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    row = _row(attempt=3)
    repo = _repo_with_row(row)

    assert (
        await repo.fail("run-1", "boom", expected_attempt=1, now=fixed) is False
    )
    assert (
        await repo.mark_cancelled(
            "run-1", expected_attempt=2, result={"aborted": True}, now=fixed
        )
        is False
    )
    assert row.status == SIM_RUN_STATUS_RUNNING

    ok = await repo.complete(
        "run-1",
        {"aborted": False, "inputHash": "x"},
        expected_attempt=3,
        input_hash="x",
        now=fixed,
    )
    assert ok is True
    assert row.status == SIM_RUN_STATUS_COMPLETED


@pytest.mark.asyncio
async def test_set_progress_is_monotonic_and_ignores_late_regression() -> None:
    fixed = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    row = _row(
        attempt=1,
        progress={"usedTradingDays": 10, "index": 9, "day": "2026-01-10"},
    )
    repo = _repo_with_row(row)

    ok = await repo.set_progress(
        "run-1",
        {
            "usedTradingDays": 3,
            "index": 2,
            "day": "2026-01-03",
            "cancelRequested": True,
        },
        expected_attempt=1,
        now=fixed,
    )
    assert ok is True
    assert row.progress["usedTradingDays"] == 10
    assert row.progress["index"] == 9
    assert row.progress["day"] == "2026-01-10"
    assert row.progress["cancelRequested"] is True

    ok = await repo.set_progress(
        "run-1",
        {"usedTradingDays": 11, "index": 10, "day": "2026-01-11"},
        expected_attempt=1,
        now=fixed,
    )
    assert ok is True
    assert row.progress["usedTradingDays"] == 11
    assert row.progress["index"] == 10
    assert row.progress["day"] == "2026-01-11"


@pytest.mark.asyncio
async def test_complete_and_cancel_persist_terminal_progress_atomically() -> None:
    from bolsa_domain.entities.dia_d_sim_run import SIM_RUN_STATUS_CANCELLED

    fixed = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    row = _row(
        attempt=1,
        progress={"usedTradingDays": 1, "index": 0, "cancelRequested": True},
    )
    repo = _repo_with_row(row)

    ok = await repo.complete(
        "run-1",
        {"aborted": False, "usedTradingDays": 5},
        expected_attempt=1,
        progress={
            "usedTradingDays": 5,
            "aborted": False,
            "terminal": True,
            "index": 4,
        },
        now=fixed,
    )
    assert ok is True
    assert row.status == SIM_RUN_STATUS_COMPLETED
    assert row.progress["usedTradingDays"] == 5
    assert row.progress["index"] == 4
    assert row.progress["terminal"] is True
    assert row.progress["aborted"] is False
    assert row.progress["cancelRequested"] is True
    assert row.finished_at == fixed

    row2 = _row(attempt=2, progress={"usedTradingDays": 4, "index": 3})
    repo2 = _repo_with_row(row2)
    ok = await repo2.mark_cancelled(
        "run-1",
        expected_attempt=2,
        result={"aborted": True, "usedTradingDays": 2},
        progress={
            "usedTradingDays": 2,
            "aborted": True,
            "terminal": True,
            "index": 1,
        },
        now=fixed,
    )
    assert ok is True
    assert row2.status == SIM_RUN_STATUS_CANCELLED
    assert row2.progress["usedTradingDays"] == 2
    assert row2.progress["aborted"] is True
    assert row2.progress["terminal"] is True
    assert row2.progress["index"] == 1

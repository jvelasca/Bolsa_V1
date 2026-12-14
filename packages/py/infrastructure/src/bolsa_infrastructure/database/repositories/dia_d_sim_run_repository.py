"""Repositorio SQLAlchemy — runs async del Sim Walk (``dia_d_sim_runs``)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, desc, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_application.dia_d_sim_runs import EnqueueSimRunOutcome
from bolsa_domain.entities.dia_d_sim_run import (
    SIM_RUN_ACTIVE_STATUSES,
    SIM_RUN_STATUS_CANCELLED,
    SIM_RUN_STATUS_COMPLETED,
    SIM_RUN_STATUS_FAILED,
    SIM_RUN_STATUS_QUEUED,
    SIM_RUN_STATUS_RUNNING,
    DiaDSimRun,
)
from bolsa_infrastructure.database.models import DiaDSimRunRow
from bolsa_infrastructure.ids import new_id

__all__ = ["SqlAlchemyDiaDSimRunRepository"]


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


class SqlAlchemyDiaDSimRunRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _map(self, row: DiaDSimRunRow) -> DiaDSimRun:
        return DiaDSimRun(
            id=row.id,
            account_id=row.account_id,
            status=row.status,
            payload=dict(row.payload or {}),
            progress=dict(row.progress or {}),
            result=dict(row.result or {}),
            error=row.error,
            input_hash=row.input_hash,
            attempt=int(row.attempt or 0),
            created_at=_iso(row.created_at),
            started_at=_iso(row.started_at),
            finished_at=_iso(row.finished_at),
            heartbeat_at=_iso(row.heartbeat_at),
        )

    async def _row(self, run_id: str) -> DiaDSimRunRow | None:
        stmt = select(DiaDSimRunRow).where(DiaDSimRunRow.id == run_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get(self, run_id: str) -> DiaDSimRun | None:
        row = await self._row(run_id)
        return None if row is None else self._map(row)

    async def find_active(self, *, account_id: str) -> DiaDSimRun | None:
        stmt = (
            select(DiaDSimRunRow)
            .where(
                DiaDSimRunRow.account_id == account_id,
                DiaDSimRunRow.status.in_(SIM_RUN_ACTIVE_STATUSES),
            )
            .limit(1)
        )
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        return None if row is None else self._map(row)

    async def list_for_account(
        self, *, account_id: str, limit: int = 20
    ) -> list[DiaDSimRun]:
        stmt = (
            select(DiaDSimRunRow)
            .where(DiaDSimRunRow.account_id == account_id)
            .order_by(desc(DiaDSimRunRow.created_at))
            .limit(max(1, min(limit, 200)))
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [self._map(r) for r in rows]

    async def enqueue_with_outcome(
        self, *, account_id: str, payload: dict[str, Any]
    ) -> EnqueueSimRunOutcome:
        now = datetime.now(UTC)
        last_error: IntegrityError | None = None
        for _ in range(2):
            existing = await self.find_active(account_id=account_id)
            if existing is not None:
                return EnqueueSimRunOutcome(run=existing, created=False)
            row = DiaDSimRunRow(
                id=new_id(),
                account_id=account_id,
                status=SIM_RUN_STATUS_QUEUED,
                payload=dict(payload or {}),
                progress={},
                result={},
                error=None,
                input_hash=None,
                attempt=0,
                created_at=now,
            )
            try:
                async with self._session.begin_nested():
                    self._session.add(row)
                    await self._session.flush()
            except IntegrityError as exc:
                last_error = exc
                continue
            return EnqueueSimRunOutcome(run=self._map(row), created=True)
        raced = await self.find_active(account_id=account_id)
        if raced is not None:
            return EnqueueSimRunOutcome(run=raced, created=False)
        assert last_error is not None
        raise last_error

    async def request_cancel(self, run_id: str) -> DiaDSimRun | None:
        row = await self._row(run_id)
        if row is None:
            return None
        now = datetime.now(UTC)
        if row.status == SIM_RUN_STATUS_QUEUED:
            row.status = SIM_RUN_STATUS_CANCELLED
            row.finished_at = now
            row.heartbeat_at = now
            progress = dict(row.progress or {})
            progress["cancelRequested"] = True
            row.progress = progress
            await self._session.flush()
            return self._map(row)
        if row.status == SIM_RUN_STATUS_RUNNING:
            progress = dict(row.progress or {})
            progress["cancelRequested"] = True
            row.progress = progress
            row.heartbeat_at = now
            await self._session.flush()
            return self._map(row)
        return self._map(row)

    async def claim_next(
        self,
        *,
        stale_after_seconds: int = 1800,
        max_attempts: int = 5,
        now: datetime | None = None,
    ) -> DiaDSimRun | None:
        moment = now or datetime.now(UTC)
        stale_before = moment - timedelta(seconds=max(60, int(stale_after_seconds)))
        stmt = (
            select(DiaDSimRunRow)
            .where(
                DiaDSimRunRow.attempt < max(1, int(max_attempts)),
                or_(
                    DiaDSimRunRow.status == SIM_RUN_STATUS_QUEUED,
                    and_(
                        DiaDSimRunRow.status == SIM_RUN_STATUS_RUNNING,
                        or_(
                            DiaDSimRunRow.heartbeat_at.is_(None),
                            DiaDSimRunRow.heartbeat_at < stale_before,
                        ),
                    ),
                ),
            )
            .order_by(DiaDSimRunRow.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        if row is None:
            return None
        row.status = SIM_RUN_STATUS_RUNNING
        row.attempt = int(row.attempt or 0) + 1
        row.started_at = row.started_at or moment
        row.heartbeat_at = moment
        row.finished_at = None
        row.error = None
        await self._session.flush()
        return self._map(row)

    async def fail_exhausted(
        self,
        *,
        max_attempts: int = 5,
        stale_after_seconds: int = 1800,
        now: datetime | None = None,
    ) -> int:
        """Cierra runs abandonados que agotaron ``max_attempts``.

        Solo toca ``queued`` o ``running`` con latido obsoleto: un ``running`` con
        latido vivo sigue trabajando y no se interrumpe. Libera el índice único
        parcial de run activo por cuenta.
        """
        limit = max(1, int(max_attempts))
        moment = now or datetime.now(UTC)
        stale_before = moment - timedelta(seconds=max(60, int(stale_after_seconds)))
        stmt = (
            select(DiaDSimRunRow)
            .where(
                DiaDSimRunRow.attempt >= limit,
                or_(
                    DiaDSimRunRow.status == SIM_RUN_STATUS_QUEUED,
                    and_(
                        DiaDSimRunRow.status == SIM_RUN_STATUS_RUNNING,
                        or_(
                            DiaDSimRunRow.heartbeat_at.is_(None),
                            DiaDSimRunRow.heartbeat_at < stale_before,
                        ),
                    ),
                ),
            )
            .order_by(DiaDSimRunRow.created_at)
            .with_for_update(skip_locked=True)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        for row in rows:
            row.status = SIM_RUN_STATUS_FAILED
            row.error = f"max_attempts_exceeded:{int(row.attempt or 0)}"[:2000]
            row.finished_at = moment
            row.heartbeat_at = moment
        if rows:
            await self._session.flush()
        return len(rows)

    async def set_progress(
        self,
        run_id: str,
        progress: dict[str, Any],
        *,
        expected_attempt: int,
        now: datetime | None = None,
    ) -> bool:
        row = await self._row(run_id)
        if row is None:
            return False
        if not self._attempt_fencing_ok(row, expected_attempt=expected_attempt):
            return False
        merged = dict(row.progress or {})
        merged.update(dict(progress or {}))
        # Preserve cancel flag if already set.
        if row.progress and (
            row.progress.get("cancelRequested") or row.progress.get("cancel_requested")
        ):
            merged["cancelRequested"] = True
        row.progress = merged
        row.heartbeat_at = now or datetime.now(UTC)
        await self._session.flush()
        return True

    async def touch_heartbeat(
        self,
        run_id: str,
        *,
        expected_attempt: int,
        now: datetime | None = None,
    ) -> bool:
        """Renueva el lease sin mutar ``progress`` (días lentos / resolve OHLCV)."""
        row = await self._row(run_id)
        if row is None:
            return False
        if not self._attempt_fencing_ok(row, expected_attempt=expected_attempt):
            return False
        row.heartbeat_at = now or datetime.now(UTC)
        await self._session.flush()
        return True

    async def is_cancel_requested(self, run_id: str) -> bool:
        row = await self._row(run_id)
        if row is None:
            return True
        progress = row.progress or {}
        return bool(progress.get("cancelRequested") or progress.get("cancel_requested"))

    def _attempt_fencing_ok(
        self, row: DiaDSimRunRow, *, expected_attempt: int | None
    ) -> bool:
        if expected_attempt is None:
            return True
        if int(row.attempt or 0) != int(expected_attempt):
            return False
        return row.status == SIM_RUN_STATUS_RUNNING

    async def complete(
        self,
        run_id: str,
        result: dict[str, Any],
        *,
        input_hash: str | None = None,
        expected_attempt: int | None = None,
        now: datetime | None = None,
    ) -> bool:
        row = await self._row(run_id)
        if row is None:
            return False
        if not self._attempt_fencing_ok(row, expected_attempt=expected_attempt):
            return False
        moment = now or datetime.now(UTC)
        # Estado final por aborted (no por cancelRequested suelto).
        if bool((result or {}).get("aborted")):
            row.status = SIM_RUN_STATUS_CANCELLED
        else:
            row.status = SIM_RUN_STATUS_COMPLETED
        row.result = dict(result or {})
        if input_hash:
            row.input_hash = input_hash
        row.finished_at = moment
        row.heartbeat_at = moment
        row.error = None
        await self._session.flush()
        return True

    async def fail(
        self,
        run_id: str,
        error: str,
        *,
        result: dict[str, Any] | None = None,
        expected_attempt: int | None = None,
        now: datetime | None = None,
    ) -> bool:
        row = await self._row(run_id)
        if row is None:
            return False
        if not self._attempt_fencing_ok(row, expected_attempt=expected_attempt):
            return False
        moment = now or datetime.now(UTC)
        row.status = SIM_RUN_STATUS_FAILED
        row.error = str(error or "failed")[:2000]
        if result is not None:
            row.result = dict(result)
        row.finished_at = moment
        row.heartbeat_at = moment
        await self._session.flush()
        return True

    async def mark_cancelled(
        self,
        run_id: str,
        *,
        result: dict[str, Any] | None = None,
        expected_attempt: int | None = None,
        now: datetime | None = None,
    ) -> bool:
        row = await self._row(run_id)
        if row is None:
            return False
        if not self._attempt_fencing_ok(row, expected_attempt=expected_attempt):
            return False
        moment = now or datetime.now(UTC)
        row.status = SIM_RUN_STATUS_CANCELLED
        if result is not None:
            row.result = dict(result)
        row.finished_at = moment
        row.heartbeat_at = moment
        await self._session.flush()
        return True

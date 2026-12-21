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


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _bool_or_none(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
    return None


_PROGRESS_ORDER_KEYS = (
    "usedTradingDays",
    "used_trading_days",
    "index",
    "dayIndex",
    "day_index",
)


def _progress_regresses(existing: dict[str, Any], incoming: dict[str, Any]) -> bool:
    for key in _PROGRESS_ORDER_KEYS:
        if key not in existing or key not in incoming:
            continue
        old_raw = existing.get(key)
        new_raw = incoming.get(key)
        if old_raw is None or new_raw is None:
            continue
        try:
            old = int(old_raw)
            new = int(new_raw)
        except (TypeError, ValueError):
            continue
        if new < old:
            return True
    return False


def _merge_progress(existing: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    merged = dict(existing or {})
    merged.update(dict(incoming or {}))
    if existing and (
        existing.get("cancelRequested") or existing.get("cancel_requested")
    ):
        merged["cancelRequested"] = True
    return merged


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

    async def latest_value_feedback(
        self,
        *,
        account_id: str,
        instrument_id: str | None = None,
        symbol: str | None = None,
    ) -> dict[str, Any] | None:
        """Último run completado por valor para la cuenta, sin cargar ``dailyCurve``.

        Proyecta solo los campos de realimentación desde JSONB. ``instrumentId`` y
        ``symbol`` actúan como filtros fail-closed: un run de otro valor no casa.
        """
        payload = DiaDSimRunRow.payload
        result = DiaDSimRunRow.result
        stmt = (
            select(
                DiaDSimRunRow.id,
                DiaDSimRunRow.created_at,
                DiaDSimRunRow.finished_at,
                payload["valueSymbol"].astext.label("payload_symbol"),
                payload["valueInstrumentId"].astext.label("payload_instrument_id"),
                payload["t0"].astext.label("payload_t0"),
                payload["t1"].astext.label("payload_t1"),
                result["valueSymbol"].astext.label("result_symbol"),
                result["studyExperiment"].astext.label("study_experiment"),
                result["valueVerdict"].label("value_verdict"),
                result["feedbackApplied"].astext.label("feedback_applied"),
                result["feedbackJournalRecorded"].astext.label(
                    "feedback_journal_recorded"
                ),
                result["feedbackSkipReason"].astext.label("feedback_skip_reason"),
                result["feedbackJournal"].label("feedback_journal"),
                result["dictamenReview"].label("dictamen_review"),
                result["requestedWindow"].label("requested_window"),
                result["effectiveWindow"].label("effective_window"),
                result["openPositionRecommendation"].label(
                    "open_position_recommendation"
                ),
            )
            .where(
                DiaDSimRunRow.account_id == account_id,
                DiaDSimRunRow.status == SIM_RUN_STATUS_COMPLETED,
            )
            .order_by(desc(DiaDSimRunRow.created_at))
            .limit(200)
        )
        rows = (await self._session.execute(stmt)).mappings().all()

        target_instrument = str(instrument_id or "").strip()
        target_symbol = str(symbol or "").strip().upper()
        for row in rows:
            row_instrument = str(row.get("payload_instrument_id") or "").strip()
            row_symbol = str(
                row.get("payload_symbol") or row.get("result_symbol") or ""
            ).strip().upper()
            if target_instrument and row_instrument:
                if row_instrument != target_instrument:
                    continue
            elif target_symbol and row_symbol == target_symbol:
                pass
            else:
                continue
            verdict = row.get("value_verdict")
            journal = row.get("feedback_journal")
            dictamen = row.get("dictamen_review")
            requested = row.get("requested_window")
            effective = row.get("effective_window")
            recommendation = row.get("open_position_recommendation")
            return {
                "run_id": row["id"],
                "symbol": row_symbol or None,
                "instrument_id": row_instrument or None,
                "dia_d": _text(row.get("payload_t0")),
                "today": _text(row.get("payload_t1")),
                "created_at": _iso(row.get("created_at")),
                "finished_at": _iso(row.get("finished_at")),
                "study_experiment": _text(row.get("study_experiment")),
                "value_verdict": dict(verdict) if isinstance(verdict, dict) else None,
                "feedback_applied": _bool_or_none(row.get("feedback_applied")),
                "feedback_journal_recorded": _bool_or_none(
                    row.get("feedback_journal_recorded")
                ),
                "feedback_skip_reason": _text(row.get("feedback_skip_reason")),
                "feedback_journal": [
                    dict(entry) for entry in journal if isinstance(entry, dict)
                ]
                if isinstance(journal, list)
                else [],
                "dictamen_review": dict(dictamen)
                if isinstance(dictamen, dict)
                else None,
                "requested_window": dict(requested)
                if isinstance(requested, dict)
                else None,
                "effective_window": dict(effective)
                if isinstance(effective, dict)
                else None,
                "open_position_recommendation": (
                    dict(recommendation)
                    if isinstance(recommendation, dict)
                    else None
                ),
            }
        return None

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
        existing = dict(row.progress or {})
        incoming = dict(progress or {})
        # Monotónico: un item tardío del watcher no puede retroceder el contador.
        if _progress_regresses(existing, incoming):
            if incoming.get("cancelRequested"):
                merged = dict(existing)
                merged["cancelRequested"] = True
                row.progress = merged
            row.heartbeat_at = now or datetime.now(UTC)
            await self._session.flush()
            return True
        row.progress = _merge_progress(existing, incoming)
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
        self, row: DiaDSimRunRow, *, expected_attempt: int
    ) -> bool:
        if int(row.attempt or 0) != int(expected_attempt):
            return False
        return row.status == SIM_RUN_STATUS_RUNNING

    async def lock_attempt(
        self, run_id: str, *, expected_attempt: int
    ) -> bool:
        """Bloquea la fila del run (FOR UPDATE) y valida lease + estado running.

        Debe llamarse al inicio de la transacción terminal, antes de escribir
        feedback o completar: si otro worker reclamó el run, devuelve False y
        el llamador hace rollback sin persistir nada.
        """
        stmt = (
            select(DiaDSimRunRow)
            .where(DiaDSimRunRow.id == run_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        if row is None:
            return False
        return self._attempt_fencing_ok(row, expected_attempt=expected_attempt)

    async def complete(
        self,
        run_id: str,
        result: dict[str, Any],
        *,
        expected_attempt: int,
        input_hash: str | None = None,
        progress: dict[str, Any] | None = None,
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
        if progress is not None:
            # Terminal autoritativo: se escribe en la MISMA transacción que el estado final.
            row.progress = _merge_progress(dict(row.progress or {}), dict(progress))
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
        expected_attempt: int,
        result: dict[str, Any] | None = None,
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
        expected_attempt: int,
        result: dict[str, Any] | None = None,
        progress: dict[str, Any] | None = None,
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
        if progress is not None:
            row.progress = _merge_progress(dict(row.progress or {}), dict(progress))
        row.finished_at = moment
        row.heartbeat_at = moment
        await self._session.flush()
        return True

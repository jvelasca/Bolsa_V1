"""Estado durable, checkpoints e idempotencia de la cartera AUTO (ADR-057 §11).

Persiste la actualización diaria de capital (``R_t``/``D_t`` y estado de
reinversión), las reservas emitidas antes de las órdenes y un checkpoint por
tick. Un reinicio o fallo a mitad de tick reanuda el checkpoint existente sin
duplicar reservas/órdenes; un mismo ``tick_id`` con ``input_hash`` distinto es
un conflicto fail-closed. Una incoherencia de reconciliación (posiciones,
reservas o caja) bloquea nuevas operaciones y queda registrada.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from bolsa_application.portfolio_capital import compute_capital_state

__all__ = [
    "DailyCapitalRecord",
    "TickCheckpoint",
    "AutonomyState",
    "TickBeginDecision",
    "ReconciliationResult",
    "PortfolioAutonomyStore",
    "InMemoryPortfolioAutonomyStore",
    "PostgresPortfolioAutonomyStore",
    "reconcile_portfolio_state",
]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


@dataclass(frozen=True, slots=True)
class DailyCapitalRecord:
    trading_day: str
    c_ref: float
    r_t: float
    equity_t: float
    gross_t: float
    reinvest_enabled: bool
    reinvest_active: bool
    unlocked_profit: float
    d_t: float
    reinvest_deactivated: bool
    new_exposure_frozen: bool
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "tradingDay": self.trading_day,
            "cRef": self.c_ref,
            "rT": self.r_t,
            "equityT": self.equity_t,
            "grossT": self.gross_t,
            "reinvestEnabled": self.reinvest_enabled,
            "reinvestActive": self.reinvest_active,
            "unlockedProfit": self.unlocked_profit,
            "dT": self.d_t,
            "reinvestDeactivated": self.reinvest_deactivated,
            "newExposureFrozen": self.new_exposure_frozen,
            "updatedAt": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DailyCapitalRecord:
        return cls(
            trading_day=str(data.get("tradingDay") or ""),
            c_ref=float(data.get("cRef") or 0.0),
            r_t=float(data.get("rT") or 0.0),
            equity_t=float(data.get("equityT") or 0.0),
            gross_t=float(data.get("grossT") or 0.0),
            reinvest_enabled=bool(data.get("reinvestEnabled")),
            reinvest_active=bool(data.get("reinvestActive")),
            unlocked_profit=float(data.get("unlockedProfit") or 0.0),
            d_t=float(data.get("dT") or 0.0),
            reinvest_deactivated=bool(data.get("reinvestDeactivated")),
            new_exposure_frozen=bool(data.get("newExposureFrozen")),
            updated_at=str(data.get("updatedAt") or ""),
        )


@dataclass(slots=True)
class TickCheckpoint:
    tick_id: str
    input_hash: str
    status: str = "started"  # started | orders_reserved | completed | failed
    reserved_orders: dict[str, dict[str, Any]] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    failure_reason: str | None = None
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "tickId": self.tick_id,
            "inputHash": self.input_hash,
            "status": self.status,
            "reservedOrders": self.reserved_orders,
            "result": self.result,
            "failureReason": self.failure_reason,
            "updatedAt": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TickCheckpoint:
        return cls(
            tick_id=str(data.get("tickId") or ""),
            input_hash=str(data.get("inputHash") or ""),
            status=str(data.get("status") or "started"),
            reserved_orders={
                str(k): dict(v)
                for k, v in (data.get("reservedOrders") or {}).items()
                if isinstance(v, Mapping)
            },
            result=dict(data["result"]) if isinstance(data.get("result"), Mapping) else None,
            failure_reason=(
                str(data["failureReason"])
                if data.get("failureReason") is not None
                else None
            ),
            updated_at=str(data.get("updatedAt") or ""),
        )


@dataclass(slots=True)
class AutonomyState:
    account_id: str
    latest_capital: DailyCapitalRecord | None = None
    capital_history: list[DailyCapitalRecord] = field(default_factory=list)
    checkpoints: dict[str, TickCheckpoint] = field(default_factory=dict)
    blocked_reason: str | None = None
    reconciliation_reason: str | None = None
    version: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "accountId": self.account_id,
            "latestCapital": (
                None if self.latest_capital is None else self.latest_capital.to_dict()
            ),
            "capitalHistory": [r.to_dict() for r in self.capital_history],
            "checkpoints": {k: v.to_dict() for k, v in self.checkpoints.items()},
            "blockedReason": self.blocked_reason,
            "reconciliationReason": self.reconciliation_reason,
            "version": self.version,
        }

    @classmethod
    def from_dict(cls, account_id: str, data: Mapping[str, Any]) -> AutonomyState:
        latest = data.get("latestCapital")
        history = data.get("capitalHistory") or []
        checkpoints = data.get("checkpoints") or {}
        return cls(
            account_id=account_id,
            latest_capital=(
                DailyCapitalRecord.from_dict(latest)
                if isinstance(latest, Mapping)
                else None
            ),
            capital_history=[
                DailyCapitalRecord.from_dict(row)
                for row in history
                if isinstance(row, Mapping)
            ],
            checkpoints={
                str(k): TickCheckpoint.from_dict(v)
                for k, v in checkpoints.items()
                if isinstance(v, Mapping)
            },
            blocked_reason=(
                str(data["blockedReason"])
                if data.get("blockedReason") is not None
                else None
            ),
            reconciliation_reason=(
                str(data["reconciliationReason"])
                if data.get("reconciliationReason") is not None
                else None
            ),
            version=int(data.get("version") or 0),
        )

    def update_daily_capital(
        self,
        *,
        trading_day: str,
        c_ref: float,
        equity_t: float,
        r_t: float,
        gross_t: float,
        reinvest_enabled: bool,
        threshold_pct: float,
        hysteresis_pct: float,
        max_increment_pct: float,
        at: str | None = None,
    ) -> DailyCapitalRecord:
        """Calcula y persiste la actualización diaria de capital (idempotente por día)."""
        prev_active = (
            bool(self.latest_capital.reinvest_active)
            if self.latest_capital is not None
            else False
        )
        state = compute_capital_state(
            c_ref=c_ref,
            equity_t=equity_t,
            r_t=r_t,
            gross_t=gross_t,
            reinvest_enabled=reinvest_enabled,
            threshold_pct=threshold_pct,
            hysteresis_pct=hysteresis_pct,
            max_increment_pct=max_increment_pct,
            prev_reinvest_active=prev_active,
        )
        record = DailyCapitalRecord(
            trading_day=str(trading_day),
            c_ref=state.c_ref,
            r_t=state.r_t,
            equity_t=state.equity_t,
            gross_t=float(gross_t),
            reinvest_enabled=state.reinvest_enabled,
            reinvest_active=state.reinvest_active,
            unlocked_profit=state.unlocked_profit,
            d_t=state.d_t,
            reinvest_deactivated=state.reinvest_deactivated,
            new_exposure_frozen=state.new_exposure_frozen,
            updated_at=at or _utc_now(),
        )
        self.latest_capital = record
        # Conserva la última foto de cada día en orden cronológico determinista.
        self.capital_history = [
            row for row in self.capital_history if row.trading_day != record.trading_day
        ]
        self.capital_history.append(record)
        self.capital_history.sort(key=lambda row: row.trading_day)
        self.capital_history = self.capital_history[-60:]
        self.version += 1
        return record

    def begin_tick(
        self, *, tick_id: str, input_hash: str, at: str | None = None
    ) -> TickBeginDecision:
        """Crea o recupera el checkpoint del tick (idempotente / fail-closed)."""
        if self.blocked_reason is not None:
            return TickBeginDecision(
                allowed=False,
                kind="blocked",
                reason=self.blocked_reason,
                checkpoint=self.checkpoints.get(tick_id),
            )
        existing = self.checkpoints.get(tick_id)
        if existing is not None:
            if existing.input_hash != input_hash:
                self.blocked_reason = "checkpoint_input_hash_mismatch"
                self.version += 1
                return TickBeginDecision(
                    allowed=False,
                    kind="conflict",
                    reason="checkpoint_input_hash_mismatch",
                    checkpoint=existing,
                )
            if existing.status == "completed":
                return TickBeginDecision(
                    allowed=False,
                    kind="replay",
                    reason="tick_already_completed",
                    checkpoint=existing,
                )
            # started / orders_reserved / failed ⇒ reanudación idempotente.
            existing.status = (
                "orders_reserved" if existing.reserved_orders else "started"
            )
            existing.failure_reason = None
            existing.updated_at = at or _utc_now()
            self.version += 1
            return TickBeginDecision(
                allowed=True,
                kind="resume",
                reason="resume_checkpoint",
                checkpoint=existing,
            )
        checkpoint = TickCheckpoint(
            tick_id=str(tick_id),
            input_hash=str(input_hash),
            status="started",
            updated_at=at or _utc_now(),
        )
        self.checkpoints[str(tick_id)] = checkpoint
        # Retención acotada de checkpoints (los más recientes por tick_id).
        if len(self.checkpoints) > 200:
            for key in sorted(self.checkpoints)[: len(self.checkpoints) - 200]:
                self.checkpoints.pop(key, None)
        self.version += 1
        return TickBeginDecision(
            allowed=True,
            kind="new",
            reason="new_checkpoint",
            checkpoint=checkpoint,
        )

    def record_reservation(
        self,
        *,
        tick_id: str,
        order_id: str,
        payload: Mapping[str, Any],
        at: str | None = None,
    ) -> tuple[bool, str]:
        """Registra una reserva de forma idempotente por ``order_id``."""
        checkpoint = self.checkpoints.get(str(tick_id))
        if checkpoint is None:
            return False, "checkpoint_missing"
        key = str(order_id)
        existing = checkpoint.reserved_orders.get(key)
        normalized = dict(payload)
        if existing is not None:
            if existing == normalized:
                return True, "already_reserved"
            self.blocked_reason = "reservation_conflict"
            self.version += 1
            return False, "reservation_conflict"
        checkpoint.reserved_orders[key] = normalized
        checkpoint.status = "orders_reserved"
        checkpoint.updated_at = at or _utc_now()
        self.version += 1
        self.save_marker()
        return True, "reserved"

    def save_marker(self) -> None:
        """Hook para stores que persistan de forma incremental (no-op en memoria)."""
        return None

    def mark_completed(
        self,
        *,
        tick_id: str,
        result: Mapping[str, Any] | None = None,
        at: str | None = None,
    ) -> bool:
        checkpoint = self.checkpoints.get(str(tick_id))
        if checkpoint is None:
            return False
        checkpoint.status = "completed"
        checkpoint.result = dict(result) if result is not None else checkpoint.result
        checkpoint.failure_reason = None
        checkpoint.updated_at = at or _utc_now()
        self.version += 1
        return True

    def mark_failed(
        self, *, tick_id: str, reason: str, at: str | None = None
    ) -> bool:
        checkpoint = self.checkpoints.get(str(tick_id))
        if checkpoint is None:
            return False
        checkpoint.status = "failed"
        checkpoint.failure_reason = str(reason)
        checkpoint.updated_at = at or _utc_now()
        self.version += 1
        return True

    def block(self, reason: str) -> None:
        self.blocked_reason = str(reason)
        self.version += 1

    def unblock(self) -> None:
        self.blocked_reason = None
        self.reconciliation_reason = None
        self.version += 1

    def apply_reconciliation(self, result: ReconciliationResult) -> None:
        """Una reconciliación fallida bloquea nuevas operaciones y queda registrada."""
        if result.ok:
            self.reconciliation_reason = None
            return
        reason = "reconciliation_failed:" + ",".join(result.reason_codes)
        self.reconciliation_reason = reason
        self.block(reason)


@dataclass(frozen=True, slots=True)
class TickBeginDecision:
    allowed: bool
    kind: str  # new | resume | replay | conflict | blocked
    reason: str
    checkpoint: TickCheckpoint | None = None


@dataclass(frozen=True, slots=True)
class ReconciliationResult:
    ok: bool
    reason_codes: tuple[str, ...] = ()
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "reasonCodes": list(self.reason_codes),
            "detail": dict(self.detail),
        }


def reconcile_portfolio_state(
    *,
    positions: Mapping[str, float],
    reservations: Iterable[Mapping[str, Any]] = (),
    cash: float,
    expected_symbols: Iterable[str] | None = None,
    pending_cash_confirmed: bool = True,
) -> ReconciliationResult:
    """Comprueba coherencia básica de posiciones, reservas y caja.

    No sustituye la reconciliación del libro completo: es la guarda fail-closed
    del estado de autonomía antes de emitir nuevas órdenes.
    """
    reasons: list[str] = []
    detail: dict[str, Any] = {}
    cash_f = _finite(cash)
    if cash_f is None or cash_f < -1e-9:
        reasons.append("cash_unmeasured_or_negative")
    for raw_symbol, raw_qty in positions.items():
        qty = _finite(raw_qty)
        if qty is None or qty < 0.0:
            reasons.append("position_quantity_invalid")
            detail.setdefault("invalidPositions", []).append(str(raw_symbol))
    seen_order_ids: set[str] = set()
    reserved_cash = 0.0
    active_sides: list[str] = []
    for row in reservations:
        if not isinstance(row, Mapping):
            reasons.append("reservation_malformed")
            continue
        order_id = str(row.get("orderId") or row.get("id") or "").strip()
        if not order_id:
            reasons.append("reservation_missing_id")
        elif order_id in seen_order_ids:
            reasons.append("reservation_duplicate_id")
        else:
            seen_order_ids.add(order_id)
        side = str(row.get("side") or "").strip().lower()
        if side not in ("buy", "sell", "long", "short", "entry", "exit"):
            reasons.append("reservation_side_invalid")
        else:
            active_sides.append(side)
        reserved = _finite(row.get("reservedCash", row.get("reserved_cash", 0.0)))
        if reserved is None or reserved < 0.0:
            reasons.append("reservation_cash_invalid")
        else:
            reserved_cash += reserved
    if not pending_cash_confirmed:
        reasons.append("cash_pending_sale_unavailable")
    if expected_symbols is not None:
        expected = {str(s) for s in expected_symbols}
        actual = {str(s) for s, qty in positions.items() if (_finite(qty) or 0.0) > 0}
        if expected != actual:
            reasons.append("position_set_mismatch")
            detail["expectedSymbols"] = sorted(expected)
            detail["actualSymbols"] = sorted(actual)
    detail["reservedCash"] = reserved_cash
    detail["reservationCount"] = len(seen_order_ids)
    detail["sides"] = active_sides
    deduped = tuple(dict.fromkeys(reasons))
    return ReconciliationResult(ok=not deduped, reason_codes=deduped, detail=detail)


class PortfolioAutonomyStore(Protocol):
    async def load(self, account_id: str) -> AutonomyState: ...

    async def save(self, state: AutonomyState) -> None: ...


class InMemoryPortfolioAutonomyStore:
    def __init__(self) -> None:
        self._rows: dict[str, dict[str, Any]] = {}

    async def load(self, account_id: str) -> AutonomyState:
        row = self._rows.get(str(account_id))
        if row is None:
            return AutonomyState(account_id=str(account_id))
        return AutonomyState.from_dict(str(account_id), row)

    async def save(self, state: AutonomyState) -> None:
        self._rows[str(state.account_id)] = state.to_dict()


class PostgresPortfolioAutonomyStore:
    """Persistencia JSONB en ``portfolio_auto_autonomy_state`` (migración 076)."""

    def __init__(self, session: Any, *, autocommit: bool = True) -> None:
        self._session = session
        self._autocommit = autocommit

    async def load(self, account_id: str) -> AutonomyState:
        import sqlalchemy as sa

        from bolsa_infrastructure.database.models.tables import (
            PortfolioAutoAutonomyStateRow,
        )

        row = (
            await self._session.execute(
                sa.select(PortfolioAutoAutonomyStateRow).where(
                    PortfolioAutoAutonomyStateRow.account_id == account_id
                )
            )
        ).scalar_one_or_none()
        if row is None:
            return AutonomyState(account_id=str(account_id))
        return AutonomyState.from_dict(str(account_id), dict(row.payload or {}))

    async def save(self, state: AutonomyState) -> None:
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        from bolsa_infrastructure.database.models.tables import (
            PortfolioAutoAutonomyStateRow,
        )

        payload = state.to_dict()
        values = {
            "account_id": state.account_id,
            "payload": payload,
            "updated_at": datetime.now(UTC),
            "version": int(state.version),
        }
        await self._session.execute(
            pg_insert(PortfolioAutoAutonomyStateRow)
            .values(**values)
            .on_conflict_do_update(
                index_elements=["account_id"],
                set_={
                    "payload": payload,
                    "updated_at": values["updated_at"],
                    "version": values["version"],
                },
            )
        )
        if self._autocommit:
            await self._session.commit()

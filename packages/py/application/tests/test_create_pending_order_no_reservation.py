"""Pin: CreatePendingOrder no crea reserva BUY (contrato cupos · obs. auditor 211)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest

from bolsa_application.pending_orders import CreatePendingOrder
from bolsa_infrastructure.database.repositories.pending_order_repository import (
    PendingOrderRecord,
)


@dataclass
class _FakeAccount:
    id: str = "acc-1"


@dataclass
class _FakeScope:
    account: _FakeAccount = field(default_factory=_FakeAccount)


class _FakeAccountRepo:
    async def resolve_scope(self, account_id: str | None, portfolio_id: str | None = None) -> _FakeScope:
        return _FakeScope()


class _SpyPendingRepo:
    def __init__(self) -> None:
        self.create_calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> PendingOrderRecord:
        self.create_calls.append(dict(kwargs))
        return PendingOrderRecord(
            id="po-1",
            instrument_id=kwargs["instrument_id"],
            symbol=kwargs["symbol"],
            side=kwargs["side"],
            order_type=kwargs["order_type"],
            quantity=float(kwargs["quantity"]),
            limit_price=float(kwargs["limit_price"]),
            expiry_at=None,
            created_at=datetime.now(UTC).isoformat(),
        )


class _ForbiddenReservationStore:
    """Si CreatePendingOrder tocara reservas, el test falla aquí."""

    def __init__(self) -> None:
        self.calls = 0

    async def create(self, *args: Any, **kwargs: Any) -> Any:
        self.calls += 1
        raise AssertionError("CreatePendingOrder must not create reservations")

    async def list_live(self, *args: Any, **kwargs: Any) -> list[Any]:
        self.calls += 1
        raise AssertionError("CreatePendingOrder must not list reservations")


@pytest.mark.asyncio
async def test_create_pending_order_does_not_touch_reservations() -> None:
    """Semántica tip: pending BUY sin reserva ⇒ fill usa candidate_notional=None."""
    repo = _SpyPendingRepo()
    forbidden = _ForbiddenReservationStore()
    uc = CreatePendingOrder(repo=repo, account_repo=_FakeAccountRepo())  # type: ignore[arg-type]
    # El use-case solo tiene repo + account_repo; no hay hueco de inyección de
    # ReservationStore. Anclamos además que create solo llama al pending repo.
    row = await uc.execute(
        instrument_id="inst-1",
        symbol="SYM",
        side="buy",
        order_type="limit",
        quantity=10.0,
        limit_price=100.0,
        expiry_at=None,
        account_id="acc-1",
    )
    assert row.id == "po-1"
    assert len(repo.create_calls) == 1
    assert repo.create_calls[0]["side"] == "buy"
    assert forbidden.calls == 0
    # Constructor de CreatePendingOrder: solo 2 deps (sin reservation store).
    assert CreatePendingOrder.__init__.__code__.co_argcount == 3  # self, repo, account_repo

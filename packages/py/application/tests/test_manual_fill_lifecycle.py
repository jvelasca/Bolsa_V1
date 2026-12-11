"""OI-1 / OR-4 — sidecar lifecycle del fill manual (``POST /portfolio/trade``).

Sin el evento de lifecycle, ``ReconcileLifecycleIntegrity`` ve una PositionState
abierta/cerrada sin ``POSITION_OPENED``/``POSITION_CLOSED`` y declara
``lifecycle_drift``: la cuenta queda sin poder abrir posiciones para siempre.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_application.lifecycle_from_fill import map_confirm_fill_action
from bolsa_application.manual_fill_lifecycle import (
    enqueue_manual_fill_lifecycle,
    manual_fill_action,
    position_id_from_row,
)

FILLED_AT = "2026-12-10T10:00:00.000Z"


class _RecordingOutbox:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def enqueue(self, **kwargs: Any) -> None:
        self.calls.append(kwargs)


def _row(**overrides: Any) -> SimpleNamespace:
    # ``PositionStateRecord`` expone el id como ``id`` (no ``position_id``).
    base: dict[str, Any] = {
        "id": "pos-1",
        "status": "OPEN",
        "open_transaction_id": "tx-open",
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _trade() -> SimpleNamespace:
    return SimpleNamespace(transaction=SimpleNamespace(executed_at=FILLED_AT), summary=None)


async def _enqueue(
    outbox: Any,
    *,
    side: str,
    row: Any,
    tx: str = "tx-open",
    filled_at: str | None = FILLED_AT,
):
    return await enqueue_manual_fill_lifecycle(
        outbox,
        account_id="acc-1",
        instrument_id="inst-1",
        symbol="SAN.MC",
        side=side,
        quantity=10,
        price=10.5,
        trade=_trade(),
        transaction_id=tx,
        filled_at=filled_at,
        position_row=row,
    )


def test_position_id_is_read_from_the_record_id() -> None:
    assert position_id_from_row(_row()) == "pos-1"
    assert position_id_from_row({"position_id": "legacy-1"}) == "legacy-1"
    assert position_id_from_row(None) is None


def test_action_buy_that_opens_the_row_is_recommend_long() -> None:
    assert (
        manual_fill_action(side="buy", position_row=_row(), transaction_id="tx-open")
        == "recommend_long"
    )


def test_action_buy_added_to_an_open_row_emits_nothing() -> None:
    """Comprar más sobre una posición YA abierta no es un segundo POSITION_OPENED."""
    assert (
        manual_fill_action(
            side="buy",
            position_row=_row(open_transaction_id="tx-earlier"),
            transaction_id="tx-add",
        )
        is None
    )


def test_action_sell_full_close_uses_the_applier_vocabulary() -> None:
    """``map_confirm_fill_action`` entiende ``exit_hint``; con ``exit`` se saltaba."""
    action = manual_fill_action(
        side="sell", position_row=_row(status="CLOSED"), transaction_id="tx-c"
    )
    assert action == "exit_hint"
    assert map_confirm_fill_action(action or "") == "exit"


def test_action_sell_partial_is_reduce() -> None:
    for status in ("OPEN", "PARTIAL", "PROTECTED"):
        action = manual_fill_action(
            side="sell", position_row=_row(status=status), transaction_id="tx-r"
        )
        assert action == "reduce"
        assert map_confirm_fill_action(action or "") == "reduce"


@pytest.mark.asyncio
async def test_buy_opening_enqueues_position_opened() -> None:
    outbox = _RecordingOutbox()
    result = await _enqueue(outbox, side="buy", row=_row())
    assert result["status"] == "pending"
    assert result["kind"] == "POSITION_OPENED"
    call = outbox.calls[0]
    assert call["position_id"] == "pos-1"
    assert call["account_id"] == "acc-1"
    assert call["transaction_id"] == "tx-open"
    assert call["kind"] == "POSITION_OPENED"
    assert call["payload"]["action"] == "recommend_long"
    assert call["payload"]["filled_at"] == FILLED_AT
    assert call["payload"]["symbol"] == "SAN.MC"


@pytest.mark.asyncio
async def test_sell_full_close_enqueues_position_closed() -> None:
    outbox = _RecordingOutbox()
    result = await _enqueue(outbox, side="sell", row=_row(status="CLOSED"), tx="tx-c")
    assert result["kind"] == "POSITION_CLOSED"
    assert result["positionId"] == "pos-1"
    call = outbox.calls[0]
    assert call["position_id"] == "pos-1"
    # El applier debe poder traducir la acción a POSITION_CLOSED, no saltarla.
    assert map_confirm_fill_action(call["payload"]["action"]) == "exit"


@pytest.mark.asyncio
async def test_sell_partial_enqueues_t1_executed() -> None:
    outbox = _RecordingOutbox()
    result = await _enqueue(outbox, side="sell", row=_row(status="OPEN"), tx="tx-r")
    assert result["kind"] == "T1_EXECUTED"
    assert outbox.calls[0]["payload"]["action"] == "reduce"
    assert outbox.calls[0]["payload"]["quantity"] == 10


@pytest.mark.asyncio
async def test_add_to_open_position_enqueues_nothing() -> None:
    outbox = _RecordingOutbox()
    result = await _enqueue(
        outbox, side="buy", row=_row(open_transaction_id="tx-earlier"), tx="tx-add"
    )
    assert result == {"status": "skipped", "reason": "no_position_transition"}
    assert outbox.calls == []


@pytest.mark.asyncio
async def test_no_position_row_is_a_skip() -> None:
    outbox = _RecordingOutbox()
    result = await _enqueue(outbox, side="buy", row=None)
    assert result["reason"] == "no_position_state"
    assert outbox.calls == []


@pytest.mark.asyncio
async def test_without_outbox_is_a_skip_not_a_crash() -> None:
    result = await _enqueue(None, side="buy", row=_row())
    assert result["reason"] == "lifecycle_outbox_not_wired"


@pytest.mark.asyncio
async def test_missing_execution_timestamp_is_a_skip_not_now() -> None:
    """El sello del evento nunca es ``now()``: sin timestamp no hay evento."""
    outbox = _RecordingOutbox()
    trade = SimpleNamespace(transaction=SimpleNamespace(executed_at=None), summary=None)
    result = await enqueue_manual_fill_lifecycle(
        outbox,
        account_id="acc-1",
        instrument_id="inst-1",
        symbol="SAN.MC",
        side="sell",
        quantity=10,
        price=10.5,
        trade=trade,
        transaction_id="tx-c",
        filled_at=None,
        position_row=_row(status="CLOSED"),
    )
    assert result["reason"] == "missing_execution_timestamp"
    assert outbox.calls == []


@pytest.mark.asyncio
async def test_enqueue_failure_does_not_undo_the_fill() -> None:
    class _Broken:
        async def enqueue(self, **kwargs: Any) -> None:
            raise RuntimeError("outbox down")

    result = await _enqueue(_Broken(), side="buy", row=_row())
    assert result["status"] == "error"
    assert result["kind"] == "POSITION_OPENED"

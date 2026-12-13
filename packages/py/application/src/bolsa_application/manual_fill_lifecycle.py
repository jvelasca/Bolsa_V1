"""OI-1 / OR-4 — sidecar lifecycle de un fill del canal HTTP manual.

``POST /portfolio/trade`` y ``FillPendingOrder`` materializan ``PositionState``
(``sync_position_after_ledger_fill``) pero no emitían el evento de lifecycle
equivalente. El reconcile (OR-4) compara ambos lados y, al ver una
``PositionState`` abierta/cerrada sin ``POSITION_OPENED``/``POSITION_CLOSED``,
declara ``missing_open_event``/``missing_close_event`` ⇒ ``lifecycle_drift`` y
veta **todas** las aperturas siguientes de la cuenta, para siempre.

Este módulo replica el contrato de Confirm: se encola en el outbox de lifecycle
en la misma TX que ``PositionState`` y el ``LifecycleOutboxWorker`` (o el drain
post-COMMIT) aplica el evento de forma idempotente (``event_id = tx_id``).

Reglas (derivadas de la fila persistida, sin inventar transiciones):

* ``buy`` que **abre** la fila (``open_transaction_id == tx``) → ``POSITION_OPENED``.
  Un añadido sobre una fila ya abierta no emite un segundo ``POSITION_OPENED``.
* ``sell`` que deja la fila ``CLOSED`` → ``POSITION_CLOSED`` (``action="exit_hint"``).
* ``sell`` parcial (``OPEN``/``PARTIAL``/``PROTECTED``) → ``T1_EXECUTED``
  (``action="reduce"``), para que ``remaining`` siga cuadrando con
  ``PositionState``.

Ojo con el vocabulario: el applier del outbox (``apply_lifecycle_outbox_row``)
traduce la acción con ``map_confirm_fill_action``, que entiende ``exit_hint``
—no ``exit``— para ``POSITION_CLOSED``. Encolar ``"exit"`` dejaba la fila del
outbox ``applied`` **sin** evento: el drift volvía a aparecer.
"""

from __future__ import annotations

import logging
from typing import Any, Literal, cast

from bolsa_application.lifecycle_from_fill import (
    build_lifecycle_fill_mapping,
    resolve_execution_timestamp,
)
from bolsa_application.lifecycle_outbox import LifecycleOutboxStore
from bolsa_application.persist_position_from_fill import ledger_position_id_from_trade

logger = logging.getLogger(__name__)

LifecycleKind = Literal[
    "POSITION_OPENED",
    "T1_TRIGGERED",
    "T1_EXECUTED",
    "T2_TRIGGERED",
    "T2_EXECUTED",
    "TRAIL_APPLIED",
    "EXIT_REQUIRED",
    "POSITION_CLOSED",
]

_CLOSED_STATUS = "CLOSED"

#: Acción del mapa compartido (``map_confirm_fill_action``) que cierra posición.
_EXIT_ACTION = "exit_hint"
_REDUCE_ACTION = "reduce"
_OPEN_ACTION = "recommend_long"

_KIND_BY_ACTION: dict[str, LifecycleKind] = {
    _OPEN_ACTION: "POSITION_OPENED",
    _EXIT_ACTION: "POSITION_CLOSED",
    _REDUCE_ACTION: "T1_EXECUTED",
}


def _row_field(row: Any, name: str) -> Any:
    if isinstance(row, dict):
        return row.get(name)
    return getattr(row, name, None)


def position_id_from_row(position_row: Any) -> str | None:
    """Id de la ``PositionState`` viva (``id`` en el record, no ``position_id``)."""
    for name in ("id", "position_id", "positionId"):
        raw = _row_field(position_row, name)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    return None


def manual_fill_action(*, side: str, position_row: Any, transaction_id: str) -> str | None:
    """Acción del mapa compartido (``recommend_long``/``exit_hint``/``reduce``)."""
    normalized = side.strip().lower()
    if position_row is None:
        return None
    if normalized == "buy":
        opened_by = _row_field(position_row, "open_transaction_id")
        if isinstance(opened_by, str) and opened_by.strip() == transaction_id.strip():
            return _OPEN_ACTION
        return None
    if normalized == "sell":
        status = str(_row_field(position_row, "status") or "").strip().upper()
        return _EXIT_ACTION if status == _CLOSED_STATUS else _REDUCE_ACTION
    return None


async def enqueue_manual_fill_lifecycle(
    outbox: LifecycleOutboxStore | None,
    *,
    account_id: str,
    instrument_id: str,
    symbol: str | None,
    side: str,
    quantity: float,
    price: float,
    trade: Any,
    transaction_id: str,
    filled_at: str | None,
    position_row: Any,
    trade_plan_dict: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Encola el evento de lifecycle del fill manual (no lanza: fail-soft).

    Fail-soft a propósito: un sidecar caído no debe deshacer un fill ya
    ejecutado, pero sí queda registrado en el log para operación.
    """
    if outbox is None:
        return {"status": "skipped", "reason": "lifecycle_outbox_not_wired"}
    if position_row is None:
        return {"status": "skipped", "reason": "no_position_state"}

    tx_id = (transaction_id or "").strip()
    if not tx_id:
        return {"status": "skipped", "reason": "missing_transaction_id"}

    action = manual_fill_action(side=side, position_row=position_row, transaction_id=tx_id)
    if action is None:
        return {"status": "skipped", "reason": "no_position_transition"}

    position_id = position_id_from_row(position_row) or (
        ledger_position_id_from_trade(trade, instrument_id) or ""
    )
    if not position_id.strip():
        return {"status": "skipped", "reason": "missing_position_id"}

    # Nunca ``now()``: el sello del evento es el de la ejecución (idempotencia).
    at = resolve_execution_timestamp(filled_at=filled_at, trade=trade)
    if not at:
        logger.warning("manual fill lifecycle sin timestamp tx=%s side=%s", tx_id, side)
        return {"status": "skipped", "reason": "missing_execution_timestamp"}

    mapping = build_lifecycle_fill_mapping(
        action=action,
        account_id=account_id,
        instrument_id=instrument_id,
        quantity=float(quantity),
        price=float(price),
        tx_id=tx_id,
        trade=trade,
        trade_plan_dict=trade_plan_dict,
        symbol=symbol,
        open_position_id=position_id.strip(),
        filled_at=at,
    )
    kind: LifecycleKind
    if mapping is not None:
        kind = cast(LifecycleKind, str(mapping.kind))
        at = mapping.at or at
    else:
        # Fallback explícito: la fila del outbox debe seguir siendo aplicable.
        kind = _KIND_BY_ACTION[action]

    payload: dict[str, Any] = {
        "action": action,
        "instrument_id": instrument_id,
        "quantity": float(quantity),
        "price": float(price),
        "filled_at": at,
        "trade_plan_dict": trade_plan_dict,
        "symbol": symbol,
    }
    try:
        await outbox.enqueue(
            position_id=position_id.strip(),
            account_id=account_id,
            transaction_id=tx_id,
            kind=kind,
            payload=payload,
        )
    except Exception as exc:  # noqa: BLE001 — el fill ya está hecho; no se deshace
        logger.warning("manual fill lifecycle enqueue failed tx=%s kind=%s: %s", tx_id, kind, exc)
        return {"status": "error", "reason": str(exc), "kind": kind}
    return {
        "status": "pending",
        "kind": kind,
        "positionId": position_id.strip(),
        "eventId": tx_id,
    }


__all__ = [
    "enqueue_manual_fill_lifecycle",
    "manual_fill_action",
    "position_id_from_row",
]

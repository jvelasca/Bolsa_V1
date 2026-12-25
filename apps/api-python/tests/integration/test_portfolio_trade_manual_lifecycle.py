"""OR-4 — compra/venta simulada por HTTP deja el sidecar de lifecycle cuadrado.

Regresión del bloqueo operativo reportado: una compra y una venta por
``POST /portfolio/trade`` materializaban ``PositionState`` sin emitir
``POSITION_OPENED``/``POSITION_CLOSED``. El reconcile (OR-4) lo leía como
``missing_open_event``/``missing_close_event`` ⇒ ``reconciliation:lifecycle_drift``
y vetaba **todas** las aperturas siguientes de la cuenta para siempre.

El test recorre el ciclo completo (compra → venta → recompra → venta parcial)
drenando el outbox como hace el worker, y exige:

* una fila de outbox por fill con el ``kind`` correcto y sin ``dead``;
* el reconcile de la cuenta en ``clean`` (0 drift) tras cada paso;
* que la recompra siga devolviendo 200.
"""

from __future__ import annotations

from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from tests.conftest import purge_accounts
from tests.opening_gate_seed import seed_http_opening_allow

from bolsa_api.main import create_app, lifespan
from bolsa_application.lifecycle_event_store import (
    AppendLifecycleEvent,
    GetLifecycleSnapshot,
    PostgresLifecycleEventStore,
)
from bolsa_application.lifecycle_outbox import (
    PostgresLifecycleOutboxStore,
    drain_lifecycle_outbox,
)
from bolsa_application.reconcile_lifecycle_integrity import (
    OutboxSnap,
    ReconcileLifecycleIntegrity,
    ReconcileLifecycleIntegrityInput,
)
from bolsa_infrastructure.database.models.tables import LifecycleOutboxRow
from bolsa_infrastructure.database.repositories.position_state_repository import (
    SqlAlchemyPositionStateRepository,
)


async def _drain(factory: Any) -> dict[str, Any]:
    """Aplica el outbox como el worker (claim + AppendLifecycleEvent)."""
    async with factory() as session:
        result = await drain_lifecycle_outbox(
            PostgresLifecycleOutboxStore(session),
            AppendLifecycleEvent(PostgresLifecycleEventStore(session)),
        )
        await session.commit()
        return result


async def _outbox_kinds(factory: Any, account_id: str) -> list[tuple[str, str]]:
    async with factory() as session:
        rows = (
            await session.execute(
                select(
                    LifecycleOutboxRow.kind,
                    LifecycleOutboxRow.status,
                ).where(LifecycleOutboxRow.account_id == account_id)
            )
        ).all()
        return [(str(kind), str(status)) for kind, status in rows]


async def _reconcile(factory: Any, account_id: str) -> dict[str, Any]:
    from bolsa_infrastructure.database.models.tables import LifecycleOutboxRow

    async with factory() as session:

        class _Outbox:
            async def list_for_account(self, acc: str) -> list[OutboxSnap]:
                rows = (
                    (
                        await session.execute(
                            select(LifecycleOutboxRow).where(
                                LifecycleOutboxRow.account_id == acc,
                                LifecycleOutboxRow.status.in_(("pending", "processing", "dead")),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                return [
                    OutboxSnap(
                        position_id=r.position_id,
                        kind=r.kind,
                        status=r.status,
                        created_at=r.created_at,
                        id=r.id,
                    )
                    for r in rows
                ]

        report = await ReconcileLifecycleIntegrity(
            positions=SqlAlchemyPositionStateRepository(session),
            snapshots=GetLifecycleSnapshot(PostgresLifecycleEventStore(session)),
            outbox=_Outbox(),
        ).reconcile(ReconcileLifecycleIntegrityInput(account_id=account_id))
        assert report is not None
        return report.to_dict()


@pytest.mark.asyncio
async def test_manual_buy_and_sell_emit_lifecycle_and_do_not_lock_the_account() -> None:
    app = create_app()
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            create = await client.post(
                "/api/accounts",
                json={"name": "OR-4 lifecycle manual", "initialDeposit": 50_000},
            )
            assert create.status_code == 201
            account_id = create.json()["data"]["id"]
            factory = app.state.session_factory
            try:
                instrument_id = (await client.get("/api/instruments")).json()["data"][0]["id"]
                await seed_http_opening_allow(app, client, account_id, instrument_id)

                async def trade(side: str, quantity: float, ref: str) -> None:
                    resp = await client.post(
                        "/api/portfolio/trade",
                        headers={"X-Account-Id": account_id},
                        json={
                            "instrumentId": instrument_id,
                            "type": side,
                            "quantity": quantity,
                            "price": 10.0,
                            "idempotencyKey": f"or4-{side}-{ref}-cartera",
                        },
                    )
                    assert resp.status_code == 200, resp.text
                    await _drain(factory)
                    report = await _reconcile(factory, account_id)
                    assert report["driftCount"] == 0, report
                    assert report["status"] == "clean", report

                await trade("buy", 10, "aaaaaaaaaa")
                kinds = await _outbox_kinds(factory, account_id)
                assert ("POSITION_OPENED", "applied") in kinds, kinds

                await trade("sell", 10, "bbbbbbbbbb")
                kinds = await _outbox_kinds(factory, account_id)
                assert ("POSITION_CLOSED", "applied") in kinds, kinds

                # La recompra era el síntoma: antes respondía 403 lifecycle_drift.
                # Notional 100 (10 × 10) respeta el mínimo por defecto de la política AUTO.
                await trade("buy", 10, "cccccccccc")

                # Venta parcial: reduce el remanente (T1_EXECUTED) sin cerrar.
                await trade("sell", 2, "dddddddddd")
                kinds = await _outbox_kinds(factory, account_id)
                assert ("T1_EXECUTED", "applied") in kinds, kinds
                assert all(status != "dead" for _, status in kinds), kinds
            finally:
                await purge_accounts(factory, [account_id])


@pytest.mark.asyncio
async def test_pending_fill_veto_returns_the_reasons_to_the_client() -> None:
    """Una orden pendiente vetada declara POR QUÉ: el 200 trae ``reasons`` crudos.

    Sin este contrato el monitor sólo podía decir «veto de riesgo» y el usuario no
    sabía que le faltaba adoptar una estrategia (``account_mandate:no_open_tenure``),
    que es exactamente el «no funciona» del aviso de compra.
    """
    app = create_app()
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            create = await client.post(
                "/api/accounts",
                json={"name": "veto pending reasons", "initialDeposit": 50_000},
            )
            assert create.status_code == 201
            account_id = create.json()["data"]["id"]
            factory = app.state.session_factory
            try:
                instrument = (await client.get("/api/instruments")).json()["data"][0]
                created = await client.post(
                    "/api/pending-orders",
                    headers={"X-Account-Id": account_id},
                    json={
                        "instrumentId": instrument["id"],
                        "symbol": instrument["symbol"],
                        "side": "buy",
                        "orderType": "stop_limit",
                        "quantity": 1,
                        "limitPrice": 10.0,
                    },
                )
                assert created.status_code in (200, 201), created.text
                order_id = created.json()["data"][0]["id"]

                filled = await client.post(
                    f"/api/pending-orders/{order_id}/fill",
                    headers={"X-Account-Id": account_id},
                    json={"idempotencyKey": "or4-veto-reasons-cartera"},
                )
                assert filled.status_code == 200, filled.text
                body = filled.json()
                assert body["status"] == "rejected_by_gate", body
                assert body["reason"] == "risk_veto", body
                assert body["reasons"], body
                assert body["transactionId"] is None, body

                # La orden NO se borra: el rechazo no es una ejecución.
                listed = await client.get(
                    "/api/pending-orders", headers={"X-Account-Id": account_id}
                )
                assert listed.status_code == 200, listed.text
                ids = [row["id"] for row in listed.json()["data"]]
                assert order_id in ids, ids
            finally:
                await purge_accounts(factory, [account_id])

"""Fill de pending_orders a través del Decision Spine (ADR-031) + OI-1 sync.

El monitor FE ya no llama ``ExecuteTrade`` directo. Las aperturas (side=buy)
re-ejecutan ``check_opening`` (mismo SoT SEMI/AUTO). Los sells no abren cesta
y no pasan el gate de apertura. Tras fill: sync PositionState (apertura/cierre).
OI-4 / BrokerAdapter / XL-1: submit vía puerto (default paper); fill OK adjunta
``paperOrder`` FILLED + ``paperBroker`` + ``brokerAdapter``. Mock LIVE →
``not_wired``. XTB rejected/submitted → no borra la pending. Gate/expire → no
receipts.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from bolsa_application.account_mandate_gate import AccountMandateLookup
from bolsa_application.accounts import GetPortfolioSummary
from bolsa_application.broker_adapter import IBrokerAdapter, resolve_broker_adapter
from bolsa_application.broker_venue_runtime import (
    account_broker_venue_from_settings,
    effective_broker_venue_async,
)
from bolsa_application.investor_profiles import InvestorProfileStore
from bolsa_application.manual_fill_lifecycle import enqueue_manual_fill_lifecycle
from bolsa_application.opening_permission import (
    AccountScopeLookup,
    InstrumentSectorLookup,
    LatestBarLookup,
    opening_decision,
)
from bolsa_application.persist_position_from_exit import PersistPositionFromExit
from bolsa_application.persist_position_from_fill import PersistPositionFromFill
from bolsa_application.post_fill_position_sync import sync_position_after_ledger_fill
from bolsa_application.reconciliation_opening_gate import (
    LiveReconLookup,
    PortfolioReconLookup,
)
from bolsa_infrastructure.database.repositories.account_repository import (
    SqlAlchemyAccountRepository,
)
from bolsa_infrastructure.database.repositories.pending_order_repository import (
    PendingOrderRecord,
    SqlAlchemyPendingOrderRepository,
)


def _order_expired(order: PendingOrderRecord, *, now: datetime | None = None) -> bool:
    if not order.expiry_at:
        return False
    try:
        parsed = datetime.fromisoformat(order.expiry_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    moment = now if now is not None else datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    else:
        moment = moment.astimezone(UTC)
    return parsed < moment


class FillPendingOrder:
    """Llena una pending order tras ``check_opening`` (aperturas) y borra la fila."""

    def __init__(
        self,
        repo: SqlAlchemyPendingOrderRepository,
        account_repo: SqlAlchemyAccountRepository,
        *,
        execute_trade: Any,
        portfolio_summary: GetPortfolioSummary | None = None,
        instruments: InstrumentSectorLookup | None = None,
        profile_store: InvestorProfileStore | None = None,
        accounts: AccountScopeLookup | None = None,
        ohlcv: LatestBarLookup | None = None,
        mandates: AccountMandateLookup | None = None,
        portfolio_recon: PortfolioReconLookup | None = None,
        live_recon: LiveReconLookup | None = None,
        lifecycle_recon: Any | None = None,
        incident_store: Any | None = None,
        instrument_data_status: Any | None = None,
        position_from_fill: PersistPositionFromFill | None = None,
        position_from_exit: PersistPositionFromExit | None = None,
        broker_adapter: IBrokerAdapter | None = None,
        lifecycle_outbox: Any | None = None,
        portfolio_auto_policy: Any | None = None,
        reservation_store: Any | None = None,
        liquidity_pit: Any | None = None,
    ) -> None:
        self._repo = repo
        self._account_repo = account_repo
        self._execute_trade = execute_trade
        self._broker_adapter = broker_adapter
        self._portfolio_summary = portfolio_summary
        self._instruments = instruments
        self._profile_store = profile_store
        self._accounts = accounts
        self._ohlcv = ohlcv
        self._mandates = mandates
        self._portfolio_recon = portfolio_recon
        self._live_recon = live_recon
        self._lifecycle_recon = lifecycle_recon
        self._incident_store = incident_store
        self._instrument_data_status = instrument_data_status
        self._position_from_fill = position_from_fill
        self._position_from_exit = position_from_exit
        self._lifecycle_outbox = lifecycle_outbox
        self._portfolio_auto_policy = portfolio_auto_policy
        self._reservation_store = reservation_store
        self._liquidity_pit = liquidity_pit

    async def _resolve_broker_venue_for_account(self, account_id: str) -> str:
        account_venue: str | None = None
        getter = getattr(self._account_repo, "get_settings_json", None)
        if getter is not None:
            try:
                settings = await getter(account_id)
                account_venue = account_broker_venue_from_settings(settings)
            except Exception:  # noqa: BLE001
                account_venue = None
        return await effective_broker_venue_async(account_venue=account_venue)

    async def _resolve_broker_adapter_for_account(self, account_id: str) -> IBrokerAdapter:
        """PA-1: adapter inyectado (tests) o lazy resolve tras account_id."""
        if self._broker_adapter is not None:
            return self._broker_adapter
        account_venue: str | None = None
        getter = getattr(self._account_repo, "get_settings_json", None)
        if getter is not None:
            try:
                settings = await getter(account_id)
                account_venue = account_broker_venue_from_settings(settings)
            except Exception:  # noqa: BLE001 — preferencia opcional; fallback coalesce
                account_venue = None
        venue = await effective_broker_venue_async(account_venue=account_venue)
        return resolve_broker_adapter(self._execute_trade, venue=venue)

    async def execute(
        self,
        order_id: str,
        *,
        account_id: str | None = None,
        idempotency_key: str,
    ) -> dict[str, Any]:
        scope = await self._account_repo.resolve_scope(account_id)
        order = await self._repo.get_by_id(order_id, account_id=scope.account.id)
        if order is None:
            raise ValueError("Order not found")
        if _order_expired(order):
            await self._repo.delete(order.id, account_id=scope.account.id)
            return {"status": "expired", "reason": "expired", "transactionId": None}
        side = str(order.side).lower()
        if side == "buy" and self._portfolio_summary is not None:
            reasons = await self._opening_veto_reasons(
                order=order,
                account_id=scope.account.id,
            )
            if reasons:
                return {
                    "status": "rejected_by_gate",
                    "reason": "risk_veto",
                    "reasons": list(reasons),
                    "transactionId": None,
                }
        order_side: Literal["buy", "sell"] = "sell" if side == "sell" else "buy"
        adapter = await self._resolve_broker_adapter_for_account(scope.account.id)
        pb = await adapter.submit(
            instrument_id=order.instrument_id,
            side=order_side,
            quantity=float(order.quantity),
            price=float(order.limit_price),
            account_id=scope.account.id,
            idempotency_key=idempotency_key,
            order_id=order.id,
        )
        if pb.status == "not_wired":
            return {
                "status": "skipped",
                "reason": pb.reason or "live_not_wired",
                "transactionId": None,
                "brokerAdapter": pb.receipt().to_dict(),
            }
        if pb.status == "rejected":
            return {
                "status": "skipped",
                "reason": pb.reason or "live_rejected",
                "transactionId": None,
                "brokerAdapter": pb.receipt().to_dict(),
            }
        if pb.status == "submitted":
            submitted: dict[str, Any] = {
                "status": "unknown",
                "reason": pb.reason or "live_submitted_no_fill",
                "transactionId": None,
                "brokerAdapter": pb.receipt().to_dict(),
            }
            if pb.venue_order_id:
                submitted["venueOrderId"] = pb.venue_order_id
            return submitted
        if pb.status == "unknown":
            out: dict[str, Any] = {
                "status": "unknown",
                "reason": pb.reason,
                "transactionId": None,
                "brokerAdapter": pb.receipt().to_dict(),
            }
            if pb.paper_order is not None:
                out["paperOrder"] = pb.paper_order.to_dict()
            if pb.paper_receipt is not None:
                out["paperBroker"] = pb.paper_receipt.to_dict()
            return out
        trade = pb.trade
        tx_id = pb.transaction_id
        await self._repo.delete(order.id, account_id=scope.account.id)
        filled_at = getattr(getattr(trade, "transaction", None), "executed_at", None)
        snapshot = (
            order.trade_plan_snapshot
            if isinstance(order.trade_plan_snapshot, dict)
            else None
        )
        if isinstance(tx_id, str) and tx_id.strip():
            position_row = await sync_position_after_ledger_fill(
                account_id=scope.account.id,
                instrument_id=order.instrument_id,
                side=side,
                fill_price=float(order.limit_price),
                fill_quantity=float(order.quantity),
                trade=trade,
                open_transaction_id=tx_id,
                filled_at=str(filled_at) if filled_at else None,
                position_from_fill=self._position_from_fill,
                position_from_exit=self._position_from_exit,
                trade_plan_snapshot=snapshot,
            )
            # OR-4: el fill manual también debe dejar su evento de lifecycle.
            await enqueue_manual_fill_lifecycle(
                self._lifecycle_outbox,
                account_id=scope.account.id,
                instrument_id=order.instrument_id,
                symbol=str(order.symbol or order.instrument_id),
                side=side,
                quantity=float(order.quantity),
                price=float(order.limit_price),
                trade=trade,
                transaction_id=tx_id,
                filled_at=str(filled_at) if filled_at else None,
                position_row=position_row,
                trade_plan_dict=snapshot,
            )
        executed: dict[str, Any] = {
            "status": "executed",
            "reason": None,
            "transactionId": tx_id,
            "brokerAdapter": pb.receipt().to_dict(),
        }
        if pb.paper_order is not None:
            executed["paperOrder"] = pb.paper_order.to_dict()
        if pb.paper_receipt is not None:
            executed["paperBroker"] = pb.paper_receipt.to_dict()
        return executed

    async def _load_buy_period_budget(self, account_id: str) -> Any | None:
        """Snapshot de cupos BUY para ``opening_decision`` (fail-closed si hay cupos)."""
        from bolsa_application.portfolio_buy_period_budget import (  # noqa: PLC0415
            BuyPeriodBudgetSnapshot,
            load_buy_period_budget_snapshot,
        )

        store = self._portfolio_auto_policy
        if store is None or not account_id:
            return None
        try:
            policy = await store.load(account_id)
        except Exception:  # noqa: BLE001 — fail-closed: cupos activos ⇒ unmeasured
            return BuyPeriodBudgetSnapshot(unmeasured=True)
        session = getattr(store, "session", None)
        return await load_buy_period_budget_snapshot(
            policy=policy,
            account_id=account_id,
            session=session,
            reservation_store=self._reservation_store,
        )

    async def _opening_veto_reasons(
        self, *, order: PendingOrderRecord, account_id: str
    ) -> tuple[str, ...]:
        """Motivos del veto de apertura (``()`` = permitido)."""
        venue = await self._resolve_broker_venue_for_account(account_id)
        buy_period_budget = await self._load_buy_period_budget(account_id)
        decision = await opening_decision(
            portfolio_summary=self._portfolio_summary,
            instruments=self._instruments,
            profile_store=self._profile_store,
            accounts=self._accounts,
            ohlcv=self._ohlcv,
            mandates=self._mandates,
            portfolio_recon=self._portfolio_recon,
            live_recon=self._live_recon,
            lifecycle_recon=self._lifecycle_recon,
            incident_store=self._incident_store,
            instrument_data_status=self._instrument_data_status,
            broker_venue=venue,
            account_id=account_id,
            instrument_id=order.instrument_id,
            symbol=str(order.symbol or order.instrument_id),
            trade_type="buy",
            quantity=float(order.quantity),
            price=float(order.limit_price),
            signal_kind="recommend_long",
            portfolio_auto_policy=self._portfolio_auto_policy,
            buy_period_budget=buy_period_budget,
            # Pending BUY no crea reserva: None ⇒ qty×price como candidato.
            period_budget_candidate_notional=None,
            liquidity_pit=self._liquidity_pit,
        )
        return () if decision.allowed else decision.reasons

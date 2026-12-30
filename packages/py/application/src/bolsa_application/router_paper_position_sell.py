"""V1.45/V1.47 — adapter PaperPositionSellPort vía ExecutionRouter (exit/reduce hits)."""

from __future__ import annotations

from typing import Any

from bolsa_application.execute_position_policy_auto import PaperPositionSellResult
from bolsa_application.execution_router import ExecutionRouter
from bolsa_application.paper_auto_http_gate import PaperAutoEnvBlockedError


class RouterPaperPositionSell:
    """Construye hit exit/reduce y delega en ExecutionRouter.execute."""

    def __init__(
        self,
        router: ExecutionRouter,
        *,
        execution_policy_id: str,
        symbol: str | None = None,
    ) -> None:
        self._router = router
        self._policy_id = execution_policy_id
        self._symbol = symbol

    async def sell(
        self,
        *,
        account_id: str,
        instrument_id: str,
        quantity: float,
        price: float,
        full_exit: bool,
        idempotency_key: str | None = None,
        event_kind: str | None = None,
        position_id: str | None = None,
        as_of: str | None = None,
    ) -> PaperPositionSellResult:
        try:
            policy = await self._router._policies.get_policy(self._policy_id)  # noqa: SLF001
        except Exception:  # noqa: BLE001
            policy = None
        from bolsa_application.paper_auto_http_gate import (
            load_account_operating_context,
            read_kill_switch_for_gate,
            require_paper_auto_execute,
            require_paper_auto_protective_exit,
        )
        from bolsa_application.virtual_auto_execute import is_protective_paper_auto_exit

        accounts = getattr(self._router, "_accounts", None)
        acct, settings = await load_account_operating_context(accounts, account_id)
        kill_on, kill_verified = await read_kill_switch_for_gate()
        mode = getattr(policy, "mode", "paper_auto") if policy is not None else "paper_auto"
        protective = is_protective_paper_auto_exit(
            signal_kind="exit" if full_exit else "reduce",
            event_kind=event_kind,
        )
        try:
            if protective:
                require_paper_auto_protective_exit(
                    mode,
                    account=acct,
                    settings=settings,
                    kill_switch_on=kill_on,
                    kill_switch_verified=kill_verified,
                )
            else:
                require_paper_auto_execute(
                    mode,
                    account=acct,
                    settings=settings,
                    kill_switch_on=kill_on,
                    kill_switch_verified=kill_verified,
                )
        except PaperAutoEnvBlockedError:
            return PaperPositionSellResult(
                status="blocked",
                reason="paper_auto_env_blocked",
            )
        # SignalEventV1.kind no admite "reduce"; qty en hit impulsa parcial.
        stable_id = (idempotency_key or "").strip() or (
            f"pos-auto-{(position_id or instrument_id)}"
        )
        ts = (as_of or "").strip()
        hit: dict[str, Any] = {
            "instrumentId": instrument_id,
            "symbol": self._symbol or instrument_id,
            "idempotencyKey": stable_id,
            "eventKind": event_kind,
            "signal": {
                "id": stable_id,
                "instrumentId": instrument_id,
                "timestamp": ts,
                "kind": "exit",
                "strategyDefinitionId": "position-policy-auto",
                "strategyVersion": 1,
                "barIndex": 0,
                "price": float(price),
            },
        }
        if not full_exit:
            hit["quantity"] = float(quantity)
            hit["signal"]["quantity"] = float(quantity)

        try:
            batch = await self._router.execute(self._policy_id, [hit])
        except PaperAutoEnvBlockedError:
            return PaperPositionSellResult(
                status="blocked",
                reason="paper_auto_env_blocked",
            )
        if not batch.actions:
            return PaperPositionSellResult(status="skipped", reason="no_actions")
        action = batch.actions[0]
        if action.status == "trade_executed":
            return PaperPositionSellResult(
                status="trade_executed",
                fill_quantity=float(quantity),
                fill_price=float(price),
                transaction_id=action.transaction_id,
            )
        return PaperPositionSellResult(
            status="skipped",
            reason=action.reason or action.status,
        )

"""Autorización de execute AUTO virtual según el libro de la cuenta.

El libro puede **bloquear** SEMI/MANUAL, cuentas no Activas y no simulated.
Armar AUTO no autoriza fill ``paper_auto``: execute sigue detrás de
``PAPER_D_EXECUTE``. Si la cuenta aún no tiene ``operatingBook``, se conserva
el candado legado ``PAPER_D_EXECUTE`` + ``PAPER_D_ACCOUNT_ID``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from bolsa_domain.operating_book import (
    operating_book_from_settings,
    operating_book_is_virtual_auto,
)

from bolsa_application.paper_d_propose import (
    paper_d_allowed_account_id,
    paper_d_execute_allowed,
)

VIRTUAL_AUTO_BLOCKED = "virtual_auto_blocked"


class _AccountLike(Protocol):
    id: str
    type: str
    status: str
    is_default: bool


@dataclass(frozen=True, slots=True)
class VirtualAutoExecuteDecision:
    allowed: bool
    legacy: bool
    reason: str


def evaluate_virtual_auto_execute(
    account: _AccountLike | None,
    settings: dict[str, Any] | None,
    *,
    kill_switch_on: bool = False,
) -> VirtualAutoExecuteDecision:
    if account is None:
        if paper_d_execute_allowed():
            return VirtualAutoExecuteDecision(True, True, "legacy_env")
        return VirtualAutoExecuteDecision(False, True, "legacy_env_off")

    book = operating_book_from_settings(settings)
    if book is None:
        if str(getattr(account, "type", "")) != "simulated":
            return VirtualAutoExecuteDecision(False, True, "not_simulated")
        if not paper_d_execute_allowed():
            return VirtualAutoExecuteDecision(False, True, "legacy_env_off")
        allowed_acct = paper_d_allowed_account_id()
        if allowed_acct and str(account.id) != allowed_acct:
            return VirtualAutoExecuteDecision(False, True, "legacy_account_mismatch")
        return VirtualAutoExecuteDecision(True, True, "legacy_env")

    if kill_switch_on:
        return VirtualAutoExecuteDecision(False, False, "kill_switch")
    if str(account.type) != "simulated":
        return VirtualAutoExecuteDecision(False, False, "not_simulated")
    if str(account.status) != "active":
        return VirtualAutoExecuteDecision(False, False, "inactive")
    if not bool(account.is_default):
        return VirtualAutoExecuteDecision(False, False, "not_active")
    if not operating_book_is_virtual_auto(book):
        return VirtualAutoExecuteDecision(False, False, "account_not_auto")
    if not paper_d_execute_allowed():
        return VirtualAutoExecuteDecision(False, True, "legacy_env_off")
    return VirtualAutoExecuteDecision(True, False, "virtual_auto")

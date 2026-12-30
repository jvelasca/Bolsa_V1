"""Autorización de execute AUTO virtual según capas G y B (ADR-060).

Capa G (ejecución AUTO): ``activationAllowed``, ``PAPER_D_EXECUTE`` y kill
verificable. Cerrada ⇒ ni entradas ni salidas ``paper_auto``.

Capa B (solo cuando G está abierta): libro persistido AUTO armado, cuenta
simulated activa y Activa. Gobierna aperturas y salidas no protectoras.

Armar AUTO no autoriza fill. Libro ausente, cuenta ausente o lectura fallida
deniegan. No hay ruta legado permisiva.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from bolsa_analytics.cognitive.exit_plan import PROTECTIVE_EXIT_REASONS
from bolsa_application.paper_d_propose import paper_d_execute_allowed
from bolsa_domain.operating_book import (
    operating_book_from_settings,
    operating_book_is_virtual_auto,
)

VIRTUAL_AUTO_BLOCKED = "virtual_auto_blocked"

_PROTECTIVE_EVENT_KINDS = frozenset(
    {
        "STOP",
        "TRAIL",
        "INVALIDATION",
        "PORTFOLIO_RISK",
        "STRUCTURAL_STOP",
        "THESIS_INVALIDATION",
        "RISK_EXIT",
        "REGIME_EXIT",
        "KILL_SWITCH",
    }
)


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


def paper_auto_activation_allowed() -> bool:
    """Constante de producto: ``activationAllowed`` permanece false.

    Los tests pueden parchear esta función. El runtime no lee un flag nuevo.
    """
    return False


def is_protective_paper_auto_exit(
    *,
    signal_kind: str | None = None,
    event_kind: str | None = None,
    exit_reason: str | None = None,
    immediate_risk: bool = False,
) -> bool:
    """True si la salida reduce riesgo según S-2. Motivo desconocido ⇒ False."""
    kind = str(signal_kind or "").strip().lower()
    if kind and kind not in {"exit", "reduce"}:
        return False
    if immediate_risk:
        return True
    reason = str(exit_reason or "").strip().upper()
    if reason in PROTECTIVE_EXIT_REASONS:
        return True
    event = str(event_kind or "").strip().upper()
    if event in PROTECTIVE_EXIT_REASONS or event in _PROTECTIVE_EVENT_KINDS:
        return True
    return False


def evaluate_layer_g(
    *,
    kill_switch_on: bool = False,
    kill_switch_verified: bool = True,
) -> VirtualAutoExecuteDecision:
    """Capa G: ejecución AUTO. Fail-closed."""
    if not paper_d_execute_allowed():
        return VirtualAutoExecuteDecision(False, True, "legacy_env_off")
    if not paper_auto_activation_allowed():
        return VirtualAutoExecuteDecision(False, False, "activation_closed")
    if not kill_switch_verified:
        return VirtualAutoExecuteDecision(False, False, "kill_switch_unverified")
    if kill_switch_on:
        return VirtualAutoExecuteDecision(False, False, "kill_switch")
    return VirtualAutoExecuteDecision(True, False, "layer_g_open")


def evaluate_virtual_auto_execute(
    account: _AccountLike | None,
    settings: dict[str, Any] | None,
    *,
    kill_switch_on: bool = False,
    kill_switch_verified: bool = True,
) -> VirtualAutoExecuteDecision:
    """Capa G + Capa B. Autoriza aperturas ``paper_auto``."""
    layer_g = evaluate_layer_g(
        kill_switch_on=kill_switch_on,
        kill_switch_verified=kill_switch_verified,
    )
    if not layer_g.allowed:
        return layer_g

    if account is None:
        return VirtualAutoExecuteDecision(False, False, "account_missing")

    book = operating_book_from_settings(settings)
    if book is None:
        return VirtualAutoExecuteDecision(False, False, "book_not_persisted")

    if str(getattr(account, "type", "")) != "simulated":
        return VirtualAutoExecuteDecision(False, False, "not_simulated")
    if str(getattr(account, "status", "")) != "active":
        return VirtualAutoExecuteDecision(False, False, "inactive")
    if not bool(getattr(account, "is_default", False)):
        return VirtualAutoExecuteDecision(False, False, "not_active")
    if not operating_book_is_virtual_auto(book):
        return VirtualAutoExecuteDecision(False, False, "account_not_auto")
    return VirtualAutoExecuteDecision(True, False, "virtual_auto")


def evaluate_protective_exit_execute(
    account: _AccountLike | None,
    settings: dict[str, Any] | None,
    *,
    kill_switch_on: bool = False,
    kill_switch_verified: bool = True,
) -> VirtualAutoExecuteDecision:
    """Capa G + cuenta simulated. No exige libro AUTO armado (ADR-060)."""
    _ = settings
    layer_g = evaluate_layer_g(
        kill_switch_on=kill_switch_on,
        kill_switch_verified=kill_switch_verified,
    )
    if not layer_g.allowed:
        return layer_g
    if account is None:
        return VirtualAutoExecuteDecision(False, False, "account_missing")
    if str(getattr(account, "type", "")) != "simulated":
        return VirtualAutoExecuteDecision(False, False, "not_simulated")
    return VirtualAutoExecuteDecision(True, False, "protective_exit")

"""Ciclo I3 — HTTP ``paper_auto`` exige autorización de execute.

Paper D ya bloquea execute sin env. ``POST /execution-policies/{id}/route`` y
``POST /scans/jobs/{id}/execute`` también llaman a este helper.

V1.17.1: el mismo gate vive también en ``ExecutionRouter.execute()`` para que
un cuarto camino que llame al Router directamente no se salte el flag.
``inform_only`` / ``alert`` / ``live_auto`` no pasan por aquí.

ADR-060: Capa G cierra entradas y salidas. Capa B gobierna aperturas cuando G
está abierta. Las salidas protectoras usan ``require_paper_auto_protective_exit``.
"""

from __future__ import annotations

from typing import Any

from bolsa_application.paper_d_propose import paper_d_execute_allowed
from bolsa_application.virtual_auto_execute import (
    evaluate_layer_g,
    evaluate_protective_exit_execute,
    evaluate_virtual_auto_execute,
)

PAPER_AUTO_ENV_BLOCKED = "paper_auto_env_blocked"
LAB_EXIT_EXECUTE_RETIRED = "lab_exit_execute_retired"


class PaperAutoEnvBlockedError(Exception):
    """Fill ``paper_auto`` bloqueado: env off o cuenta no autorizada."""

    def __init__(self) -> None:
        super().__init__(PAPER_AUTO_ENV_BLOCKED)


class LabExitExecuteRetiredError(Exception):
    """V1.52 — Lab evaluate-exits no puede SELL. Autoridad AUTO = PaperDesk."""

    def __init__(self) -> None:
        super().__init__(LAB_EXIT_EXECUTE_RETIRED)


def require_http_paper_auto_env(policy_mode: str | None) -> None:
    """No-op salvo ``paper_auto`` sin autorización legado ``PAPER_D_EXECUTE``."""
    if str(policy_mode or "") != "paper_auto":
        return
    if not paper_d_execute_allowed():
        raise PaperAutoEnvBlockedError()


async def read_kill_switch_for_gate() -> tuple[bool, bool]:
    """Devuelve ``(kill_on, verified)``. ``verified=False`` ⇒ fail-closed."""
    from bolsa_application.risk_runtime import effective_kill_switch

    try:
        return bool(await effective_kill_switch()), True
    except Exception:  # noqa: BLE001 — sin lectura no hay permiso
        return True, False


def require_paper_auto_execute(
    policy_mode: str | None,
    *,
    account: Any | None = None,
    settings: dict[str, Any] | None = None,
    kill_switch_on: bool = False,
    kill_switch_verified: bool = True,
) -> None:
    """Autoriza apertura ``paper_auto``: Capa G + Capa B."""
    if str(policy_mode or "") != "paper_auto":
        return
    decision = evaluate_virtual_auto_execute(
        account,
        settings,
        kill_switch_on=kill_switch_on,
        kill_switch_verified=kill_switch_verified,
    )
    if not decision.allowed:
        raise PaperAutoEnvBlockedError()


def require_paper_auto_layer_g(
    policy_mode: str | None,
    *,
    kill_switch_on: bool = False,
    kill_switch_verified: bool = True,
) -> None:
    """Capa G: si está cerrada, ni entradas ni salidas ``paper_auto``."""
    if str(policy_mode or "") != "paper_auto":
        return
    decision = evaluate_layer_g(
        kill_switch_on=kill_switch_on,
        kill_switch_verified=kill_switch_verified,
    )
    if not decision.allowed:
        raise PaperAutoEnvBlockedError()


def require_paper_auto_protective_exit(
    policy_mode: str | None,
    *,
    account: Any | None = None,
    settings: dict[str, Any] | None = None,
    kill_switch_on: bool = False,
    kill_switch_verified: bool = True,
) -> None:
    """Salida protectora: Capa G + cuenta simulated. Capa B no aplica."""
    if str(policy_mode or "") != "paper_auto":
        return
    decision = evaluate_protective_exit_execute(
        account,
        settings,
        kill_switch_on=kill_switch_on,
        kill_switch_verified=kill_switch_verified,
    )
    if not decision.allowed:
        raise PaperAutoEnvBlockedError()


async def load_account_operating_context(
    accounts: Any | None,
    account_id: str | None,
) -> tuple[Any | None, dict[str, Any] | None]:
    if accounts is None or not account_id:
        return None, None
    account = None
    settings = None
    getter = getattr(accounts, "get_account", None)
    settings_getter = getattr(accounts, "get_settings_json", None)
    try:
        if getter is not None:
            account = await getter(account_id)
        if settings_getter is not None:
            settings = await settings_getter(account_id)
    except Exception:  # noqa: BLE001 — fail-closed: sin cuenta no hay permiso
        return None, None
    return account, settings

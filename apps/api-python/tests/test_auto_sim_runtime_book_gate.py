"""ADR-060 — el worker omite el turno si el retarget o el libro fallan."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_api.background.auto_worker_runtime import AutoSimRuntime
from bolsa_api.background.auto_worker_shared import (
    AUTO_BOOK_BLOCKED,
    AUTO_BOOK_UNREADABLE,
    AUTO_BOOK_UNRESOLVED,
)


class _DummyWorker:
    def __init__(self) -> None:
        self._account_id = "acc-old"
        self._open: dict[str, Any] = {}
        self._readopted = True
        self._v2_consumed_signals: dict[str, Any] = {}
        self._v2_durable_plans: dict[str, Any] = {}
        self._entry_price: dict[str, Any] = {}
        self._high_price: dict[str, Any] = {}
        self.skips: list[str] = []

    def declare_skip(self, reason: str) -> None:
        self.skips.append(reason)


def _runtime() -> tuple[AutoSimRuntime, _DummyWorker]:
    worker = _DummyWorker()
    runtime = AutoSimRuntime(session_factory=object(), worker=worker, account_id="acc-old")
    return runtime, worker


@pytest.mark.asyncio
async def test_retarget_failure_skips_turn_without_keeping_old_account(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, worker = _runtime()

    class _Repo:
        def __init__(self, _session: Any) -> None:
            pass

        async def resolve_default_account_for_owner(self) -> str | None:
            raise RuntimeError("catalog down")

    monkeypatch.setattr(
        "bolsa_infrastructure.database.repositories.account_repository.SqlAlchemyAccountRepository",
        _Repo,
    )
    await runtime._retarget_to_active_account(session=object())
    assert runtime._retarget_failed is True
    assert await runtime._auto_book_blocks_turn(session=object()) is True
    assert worker.skips[-1] == AUTO_BOOK_UNRESOLVED
    assert runtime._account_id == "acc-old"


@pytest.mark.asyncio
async def test_unreadable_book_skips_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, worker = _runtime()
    runtime._retarget_failed = False

    class _Repo:
        def __init__(self, _session: Any) -> None:
            pass

        async def get_account(self, account_id: str) -> Any:
            _ = account_id
            raise RuntimeError("settings unreadable")

        async def get_settings_json(self, account_id: str) -> dict[str, Any]:
            _ = account_id
            return {}

    monkeypatch.setattr(
        "bolsa_infrastructure.database.repositories.account_repository.SqlAlchemyAccountRepository",
        _Repo,
    )
    assert await runtime._auto_book_blocks_turn(session=object()) is True
    assert worker.skips[-1] == AUTO_BOOK_UNREADABLE


@pytest.mark.asyncio
async def test_semi_book_blocks_auto_worker_tick(monkeypatch: pytest.MonkeyPatch) -> None:
    runtime, worker = _runtime()
    runtime._retarget_failed = False
    runtime._account_id = "acc-1"
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    monkeypatch.setattr(
        "bolsa_application.virtual_auto_execute.paper_auto_activation_allowed",
        lambda: True,
    )

    class _Repo:
        def __init__(self, _session: Any) -> None:
            pass

        async def get_account(self, account_id: str) -> Any:
            return SimpleNamespace(
                id=account_id,
                type="simulated",
                status="active",
                is_default=True,
            )

        async def get_settings_json(self, account_id: str) -> dict[str, Any]:
            _ = account_id
            return {
                "operatingBook": {
                    "mode": "semi",
                    "autoArmed": False,
                    "autoArmedAt": None,
                    "maxOpenPositions": 10,
                    "defaultSizePctOfCash": 10,
                    "countryPrefer": "home_first",
                }
            }

    async def _kill() -> tuple[bool, bool]:
        return False, True

    monkeypatch.setattr(
        "bolsa_infrastructure.database.repositories.account_repository.SqlAlchemyAccountRepository",
        _Repo,
    )
    monkeypatch.setattr(
        "bolsa_application.paper_auto_http_gate.read_kill_switch_for_gate",
        _kill,
    )
    assert await runtime._auto_book_blocks_turn(session=object()) is True
    assert worker.skips[-1].startswith(AUTO_BOOK_BLOCKED)

"""Fail-closed del consumidor DÍA-D: flag, latido y POST."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

import bolsa_api.api.v1.routes.dia_d_sim as route
from bolsa_api.process_heartbeat import dia_d_sim_worker_status, write_process_heartbeat


def test_worker_status_off_by_default(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("BOLSA_PROCESS_HEARTBEAT_DIR", str(tmp_path))
    monkeypatch.setenv("DIA_D_SIM_RUN_WORKER_ENABLED", "false")
    from bolsa_infrastructure.config import get_settings

    get_settings.cache_clear()
    status = dia_d_sim_worker_status()
    assert status["workerEnabled"] is False
    assert status["canProcess"] is False
    assert status["reason"] == "dia_d_worker_disabled"
    get_settings.cache_clear()


def test_worker_status_requires_fresh_scheduler_heartbeat(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    monkeypatch.setenv("BOLSA_PROCESS_HEARTBEAT_DIR", str(tmp_path))
    monkeypatch.setenv("DIA_D_SIM_RUN_WORKER_ENABLED", "true")
    from bolsa_infrastructure.config import get_settings

    get_settings.cache_clear()
    status = dia_d_sim_worker_status()
    assert status["workerEnabled"] is True
    assert status["canProcess"] is False
    assert status["reason"] == "scheduler_heartbeat_missing"

    write_process_heartbeat(
        "scheduler",
        {"diaDWorkerEnabled": True, "diaDWorkerRunning": True},
    )
    ready = dia_d_sim_worker_status()
    assert ready["canProcess"] is True
    assert ready["reason"] == "ok"
    get_settings.cache_clear()


def test_stale_heartbeat_is_not_ready(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("BOLSA_PROCESS_HEARTBEAT_DIR", str(tmp_path))
    monkeypatch.setenv("DIA_D_SIM_RUN_WORKER_ENABLED", "true")
    from bolsa_infrastructure.config import get_settings

    get_settings.cache_clear()
    path = write_process_heartbeat(
        "scheduler",
        {"diaDWorkerEnabled": True, "diaDWorkerRunning": True},
    )
    stale = datetime.now(tz=UTC) - timedelta(seconds=120)
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            '"at": "',
            f'"at": "{stale.isoformat()[:-6]}',
        ),
        encoding="utf-8",
    )
    # Reescribe de forma explícita para no depender del replace de ISO.
    path.write_text(
        '{"role":"scheduler","pid":1,"at":"'
        + stale.isoformat()
        + '","diaDWorkerEnabled":true,"diaDWorkerRunning":true}',
        encoding="utf-8",
    )
    status = dia_d_sim_worker_status()
    assert status["canProcess"] is False
    assert status["reason"] == "scheduler_heartbeat_missing"
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_create_run_rejects_when_worker_cannot_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _scope(*_a: Any, **_k: Any) -> str:
        return "acc-1"

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    monkeypatch.setattr(
        route,
        "dia_d_sim_worker_status",
        lambda: {
            "canProcess": False,
            "reason": "dia_d_worker_disabled",
            "message": "worker off",
        },
    )
    body = route.DiaDSimRunCreateDto(t0="2026-01-01", t1="2026-01-10", universe=["AAA"])
    session = MagicMock()
    session.commit = AsyncMock()
    with pytest.raises(HTTPException) as exc:
        await route.create_dia_d_sim_run(
            body,
            request=MagicMock(),
            session=session,
            account_id="acc-1",
        )
    assert exc.value.status_code == 409
    detail = exc.value.detail
    assert isinstance(detail, dict)
    assert detail["code"] == "dia_d_worker_unavailable"
    session.commit.assert_not_called()

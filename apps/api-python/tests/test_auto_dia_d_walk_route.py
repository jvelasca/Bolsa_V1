"""DÍA-D walker — contratos HTTP fail-closed (sin PostgreSQL para casos de scope)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

import bolsa_api.api.v1.routes.auto_dia_d_walk as route
from bolsa_api.main import create_app


@pytest.fixture
def app():
    return create_app()


async def _get(app, path: str):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path)


@pytest.mark.asyncio
async def test_walk_list_no_account_scope(app, monkeypatch):
    async def _none(*_a, **_k):
        return None

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _none)
    res = await _get(app, "/api/auto/dia-d-walk?t0=2026-01-02")
    assert res.status_code == 200
    body = res.json()
    assert body["days"] == []
    assert "no_account_scope" in body["notes"]


@pytest.mark.asyncio
async def test_walk_list_t0_required_lists_artifacts(app, monkeypatch, tmp_path: Path):
    async def _scope(*_a, **_k):
        return "acc"

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    monkeypatch.setenv("DIA_D_AUTO_DIR", str(tmp_path))
    account_dir = tmp_path / "acc"
    account_dir.mkdir(parents=True)
    (account_dir / "dia-d-auto-2026-01-05.json").write_text(
        json.dumps({"meta": {"account": "acc"}, "summary": {"verdict": "MATCH"}}),
        encoding="utf-8",
    )
    res = await _get(app, "/api/auto/dia-d-walk")
    assert res.status_code == 200
    body = res.json()
    assert "2026-01-05" in body["days"]
    assert "t0_required" in body["notes"]


@pytest.mark.asyncio
async def test_walk_step_invalid_day(app, monkeypatch):
    async def _scope(*_a, **_k):
        return "acc"

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    res = await _get(app, "/api/auto/dia-d-walk/step?t0=bad&cursor=2026-01-02")
    assert res.status_code == 200
    body = res.json()
    assert body["available"] is False
    assert "invalid_day" in body["notes"]

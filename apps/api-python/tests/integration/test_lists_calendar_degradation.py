"""Degradación de frescura y opt-in legacy de calendario en listas y trade manual."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from tests._estudio_pg_helpers import add_to_estudio, restore_estudio
from tests.conftest import purge_accounts
from tests.opening_gate_seed import seed_http_opening_allow

from bolsa_api.main import create_app, lifespan
from bolsa_infrastructure.config import get_settings


@pytest.fixture
def empty_calendar_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Path]:
    empty_dir = tmp_path / "empty-market-calendars"
    empty_dir.mkdir()
    monkeypatch.setenv("MARKET_CALENDAR_MANIFESTS_DIR", str(empty_dir))
    get_settings.cache_clear()
    try:
        yield empty_dir
    finally:
        get_settings.cache_clear()


async def _seed_estudio_member(client: AsyncClient, app: object) -> tuple[str, list[str]]:
    instruments = await client.get("/api/instruments")
    assert instruments.status_code == 200, instruments.text
    rows = instruments.json()["data"]
    assert rows, "premisa: catálogo con instrumentos"
    instrument_id = rows[0]["id"]
    factory = app.state.session_factory  # type: ignore[attr-defined]
    originals = await add_to_estudio(factory, [instrument_id])
    return instrument_id, originals


@pytest.mark.asyncio
async def test_estudio_quotes_degrades_to_unknown_without_manifest(
    empty_calendar_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARKET_CALENDAR_ALLOW_LEGACY", "false")
    get_settings.cache_clear()
    app = create_app()
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            instrument_id, originals = await _seed_estudio_member(client, app)
            factory = app.state.session_factory
            try:
                response = await client.get("/api/lists/estudio/quotes")
                assert response.status_code == 200, response.text
                rows = response.json()["data"]
                quote = next(row for row in rows if row["id"] == instrument_id)
                assert quote["meta"]["freshnessStatus"] == "unknown"
                assert quote["meta"]["expectedLastBarDate"] is None

                instruments = await client.get("/api/instruments")
                assert instruments.status_code == 200, instruments.text
                listed = next(
                    row for row in instruments.json()["data"] if row["id"] == instrument_id
                )
                assert listed["meta"]["freshnessStatus"] == "unknown"
                assert listed["meta"]["expectedLastBarDate"] is None
            finally:
                await restore_estudio(factory, originals)


def _is_calendar_resolvable_venue(row: dict) -> bool:
    exchange = str(row.get("exchange") or "").upper()
    symbol = str(row.get("yahooSymbol") or row.get("yahoo_symbol") or row.get("symbol") or "").upper()
    if exchange in {"BME", "BMAD", "MC", "XETRA", "NYQ", "NYSE", "NASDAQ"}:
        return True
    return symbol.endswith((".MC", ".DE", ".PA", ".MI", ".AS", ".BR", ".HE"))


@pytest.mark.asyncio
async def test_estudio_quotes_and_instruments_use_real_manifests_freshness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARKET_CALENDAR_MANIFESTS_DIR", "config/market-calendars")
    monkeypatch.setenv("MARKET_CALENDAR_ALLOW_LEGACY", "false")
    get_settings.cache_clear()
    app = create_app()
    try:
        async with lifespan(app):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                instruments = await client.get("/api/instruments")
                assert instruments.status_code == 200, instruments.text
                rows = instruments.json()["data"]
                row = next(row for row in rows if _is_calendar_resolvable_venue(row))
                instrument_id = row["id"]
                factory = app.state.session_factory  # type: ignore[attr-defined]
                originals = await add_to_estudio(factory, [instrument_id])
                try:
                    response = await client.get("/api/lists/estudio/quotes")
                    assert response.status_code == 200, response.text
                    quote = next(
                        item for item in response.json()["data"] if item["id"] == instrument_id
                    )
                    assert quote["meta"]["freshnessStatus"] != "unknown"
                    assert quote["meta"]["expectedLastBarDate"] is not None

                    refreshed = await client.get("/api/instruments")
                    assert refreshed.status_code == 200, refreshed.text
                    listed = next(
                        item
                        for item in refreshed.json()["data"]
                        if item["id"] == instrument_id
                    )
                    assert listed["meta"]["freshnessStatus"] != "unknown"
                    assert listed["meta"]["expectedLastBarDate"] is not None
                finally:
                    await restore_estudio(factory, originals)
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_estudio_quotes_uses_legacy_calendar_with_opt_in(
    empty_calendar_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARKET_CALENDAR_ALLOW_LEGACY", "true")
    get_settings.cache_clear()
    app = create_app()
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            instrument_id, originals = await _seed_estudio_member(client, app)
            factory = app.state.session_factory
            try:
                response = await client.get("/api/lists/estudio/quotes")
                assert response.status_code == 200, response.text
                rows = response.json()["data"]
                quote = next(row for row in rows if row["id"] == instrument_id)
                assert quote["meta"]["freshnessStatus"] != "unknown"
                assert quote["meta"]["expectedLastBarDate"] is not None
            finally:
                await restore_estudio(factory, originals)


@pytest.mark.asyncio
async def test_manual_buy_and_sell_over_estudio_with_legacy_opt_in(
    empty_calendar_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARKET_CALENDAR_ALLOW_LEGACY", "true")
    get_settings.cache_clear()
    app = create_app()
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            create = await client.post(
                "/api/accounts",
                json={"name": "Estudio manual opt-in", "initialDeposit": 50_000},
            )
            assert create.status_code == 201, create.text
            account_id = create.json()["data"]["id"]
            factory = app.state.session_factory
            instrument_id, originals = await _seed_estudio_member(client, app)
            try:
                await seed_http_opening_allow(
                    app, client, account_id, instrument_id, volume=1_000_000
                )
                buy = await client.post(
                    "/api/portfolio/trade",
                    headers={"X-Account-Id": account_id},
                    json={
                        "instrumentId": instrument_id,
                        "type": "buy",
                        "quantity": 10,
                        "price": 10,
                        "idempotencyKey": "estudio-buy-optin-01",
                    },
                )
                assert buy.status_code == 200, buy.text
                assert buy.json()["data"]["transaction"]["id"]

                sell = await client.post(
                    "/api/portfolio/trade",
                    headers={"X-Account-Id": account_id},
                    json={
                        "instrumentId": instrument_id,
                        "type": "sell",
                        "quantity": 10,
                        "price": 10,
                        "idempotencyKey": "estudio-sell-optin-01",
                    },
                )
                assert sell.status_code == 200, sell.text
                assert sell.json()["data"]["transaction"]["id"]
            finally:
                await restore_estudio(factory, originals)
                await purge_accounts(factory, [account_id])


@pytest.mark.asyncio
async def test_manual_buy_over_estudio_stays_fail_closed_without_opt_in(
    empty_calendar_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARKET_CALENDAR_ALLOW_LEGACY", "false")
    get_settings.cache_clear()
    app = create_app()
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            create = await client.post(
                "/api/accounts",
                json={"name": "Estudio manual fail-closed", "initialDeposit": 50_000},
            )
            assert create.status_code == 201, create.text
            account_id = create.json()["data"]["id"]
            factory = app.state.session_factory
            instrument_id, originals = await _seed_estudio_member(client, app)
            try:
                await seed_http_opening_allow(app, client, account_id, instrument_id)
                buy = await client.post(
                    "/api/portfolio/trade",
                    headers={"X-Account-Id": account_id},
                    json={
                        "instrumentId": instrument_id,
                        "type": "buy",
                        "quantity": 10,
                        "price": 10,
                        "idempotencyKey": "estudio-buy-failclosed-01",
                    },
                )
                assert buy.status_code == 403, buy.text
                detail = buy.json()["detail"]
                assert detail["code"] == "risk_veto"
                assert "sanity:unavailable" in detail["reasons"]
            finally:
                await restore_estudio(factory, originals)
                await purge_accounts(factory, [account_id])

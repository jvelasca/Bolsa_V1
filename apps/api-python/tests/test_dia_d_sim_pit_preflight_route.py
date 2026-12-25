"""Ruta GET de preflight PIT: contrato, bloqueo y variantes de identificador."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

import bolsa_api.api.v1.routes.dia_d_sim as route
import bolsa_api.services.dia_d_sim_pit_preflight as service


def _report(
    *,
    ok: bool,
    gaps: list[str] | None = None,
    row_gaps: list[str] | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    blocking = list(gaps or row_gaps or [])
    row = {
        "key": "SAN",
        "instrumentId": "inst-san",
        "symbol": "SAN",
        "exchange": "BME",
        "currency": "EUR",
        "sector": "financial services",
        "sectorAsOf": "2021-11-11",
        "faPitStatus": "ok",
        "faPitReady": True,
        "faFirstAvailableAt": "2021-02-23",
        "warmupDate": "2021-08-26",
        "liquidityDate": "2021-08-26",
        "earliestCertifiableDate": "2021-11-11",
        "gaps": list(row_gaps or []),
        "blockingGaps": list(row_gaps or []),
        "warnings": list(warnings or []),
        "messages": ["Sin dato todavía: falta FA PIT."] if row_gaps else [],
    }
    return {
        "schemaVersion": "dia-d-sim-pit-preflight-v1",
        "ok": ok,
        "t0": "2021-12-21",
        "gaps": blocking,
        "blockingGaps": blocking,
        "warnings": list(warnings or []),
        "gapMessages": ["Sin dato todavía"] if blocking else [],
        "summary": {
            "total": 1,
            "ready": 1 if ok else 0,
            "blocked": 0 if ok else 1,
            "readySymbols": ["SAN"] if ok else [],
        },
        "instruments": [row],
        "universeMode": "value",
        "universeSource": "argument:symbol",
        "allowSectorAsOfFallback": False,
    }


def _install_collect(
    monkeypatch: pytest.MonkeyPatch,
    report: dict[str, Any],
) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    async def _collect(session: Any, **kwargs: Any) -> dict[str, Any]:
        calls.append({"session": session, **kwargs})
        return report

    monkeypatch.setattr(service, "collect_pit_preflight_report", _collect)
    return calls


@pytest.mark.asyncio
async def test_preflight_route_ready_symbol(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _install_collect(monkeypatch, _report(ok=True))
    session = MagicMock()

    out = await route.get_pit_preflight(
        session=session,
        t0="2021-12-21",
        symbol="san",
        instrument_id=None,
        allow_sector_as_of_fallback=False,
        universe=None,
        estudio=False,
    )
    assert out.ok is True
    assert out.gaps == []
    assert out.summary.ready == 1
    assert out.summary.ready_symbols == ["SAN"]
    assert out.instruments[0]["earliestCertifiableDate"] == "2021-11-11"
    assert calls[0]["identifiers"] == ["san"]
    assert calls[0]["t0"] == "2021-12-21"
    assert calls[0]["allow_sector_as_of_fallback"] is False
    dumped = out.model_dump(by_alias=True)
    assert dumped["schemaVersion"] == "dia-d-sim-pit-preflight-v1"
    assert dumped["blockingGaps"] == []
    assert dumped["gapMessages"] == []
    assert dumped["allowSectorAsOfFallback"] is False
    assert dumped["universeMode"] == "value"
    assert dumped["summary"]["readySymbols"] == ["SAN"]
    session.commit.assert_not_called()


@pytest.mark.asyncio
async def test_preflight_route_symbol_without_sector_explains(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = _report(
        ok=False,
        gaps=[],
        row_gaps=["sector_missing", "fa_pit_missing"],
    )
    report["instruments"][0]["messages"] = [
        "Sin dato todavía: falta observación sectorial PIT con fecha ≤ DÍA-D.",
        "Sin dato todavía: falta FA PIT v2 con availableAt oficial ≤ DÍA-D.",
    ]
    _install_collect(monkeypatch, report)

    out = await route.get_pit_preflight(
        session=MagicMock(),
        t0="2021-12-21",
        symbol="ITX",
        instrument_id=None,
        allow_sector_as_of_fallback=False,
        universe=None,
        estudio=False,
    )
    assert out.ok is False
    assert out.summary.blocked == 1
    assert out.instruments[0]["blockingGaps"] == [
        "sector_missing",
        "fa_pit_missing",
    ]
    assert any("Sin dato todavía" in m for m in out.instruments[0]["messages"])


@pytest.mark.asyncio
async def test_preflight_route_passes_fallback_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = _report(ok=True, warnings=["SAN:pit_sector_missing_as_of_fallback"])
    calls = _install_collect(monkeypatch, report)
    out = await route.get_pit_preflight(
        session=MagicMock(),
        t0="2021-12-21",
        symbol=None,
        instrument_id="inst-san",
        allow_sector_as_of_fallback=True,
        universe=None,
        estudio=False,
    )
    assert out.ok is True
    assert calls[0]["identifiers"] == ["inst-san"]
    assert calls[0]["allow_sector_as_of_fallback"] is True
    assert calls[0]["universe_source"] == "argument:instrumentId"
    assert out.warnings == ["SAN:pit_sector_missing_as_of_fallback"]


@pytest.mark.asyncio
async def test_preflight_route_missing_fa_blocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_collect(
        monkeypatch,
        _report(ok=False, row_gaps=["fa_pit_missing"]),
    )
    out = await route.get_pit_preflight(
        session=MagicMock(),
        t0="2021-12-21",
        symbol="SAN",
        instrument_id=None,
        allow_sector_as_of_fallback=False,
        universe=None,
        estudio=False,
    )
    assert out.ok is False
    assert "fa_pit_missing" in out.instruments[0]["gaps"]


@pytest.mark.asyncio
async def test_preflight_route_nonexistent_symbol_reports_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        service,
        "collect_pit_preflight_report",
        _raise_not_used(),
    )

    async def _collect(session: Any, **kwargs: Any) -> dict[str, Any]:
        return service.blocked_pit_preflight_report(
            t0="2021-12-21",
            gaps=["pit_instrument_missing:NOPE"],
            universe_mode="value",
            universe_source="argument:symbol",
        )

    monkeypatch.setattr(service, "collect_pit_preflight_report", _collect)
    out = await route.get_pit_preflight(
        session=MagicMock(),
        t0="2021-12-21",
        symbol="NOPE",
        instrument_id=None,
        allow_sector_as_of_fallback=False,
        universe=None,
        estudio=False,
    )
    assert out.ok is False
    assert out.gaps == ["pit_instrument_missing:NOPE"]
    assert out.gap_messages == [
        "Sin dato todavía: el instrumento no existe en el catálogo canónico."
    ]


def _raise_not_used() -> Any:
    async def _collect(*_a: Any, **_k: Any) -> dict[str, Any]:
        raise AssertionError("no debe usarse")

    return _collect


@pytest.mark.asyncio
async def test_preflight_route_validates_t0_and_identifier() -> None:
    with pytest.raises(HTTPException) as bad_t0:
        await route.get_pit_preflight(
            session=MagicMock(),
            t0="bad-date",
            symbol="SAN",
            instrument_id=None,
            allow_sector_as_of_fallback=False,
            universe=None,
            estudio=False,
        )
    assert bad_t0.value.status_code == 400

    with pytest.raises(HTTPException) as no_id:
        await route.get_pit_preflight(
            session=MagicMock(),
            t0="2021-12-21",
            symbol=None,
            instrument_id=None,
            allow_sector_as_of_fallback=False,
            universe=None,
            estudio=False,
        )
    assert no_id.value.status_code == 400

    with pytest.raises(HTTPException) as bad_universe:
        await route.get_pit_preflight(
            session=MagicMock(),
            t0="2021-12-21",
            symbol="SAN",
            instrument_id=None,
            allow_sector_as_of_fallback=False,
            universe="otra",
            estudio=False,
        )
    assert bad_universe.value.status_code == 400


@pytest.mark.asyncio
async def test_preflight_route_estudio_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_infrastructure.database.repositories import list_repository

    class _FakeListRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def get_by_id(self, list_id: str) -> Any:
            assert list_id == "estudio"
            return SimpleNamespace(instrument_ids=["inst-a", "inst-b"])

    monkeypatch.setattr(list_repository, "SqlAlchemyListRepository", _FakeListRepo)
    calls = _install_collect(monkeypatch, _report(ok=True))
    out = await route.get_pit_preflight(
        session=MagicMock(),
        t0="2021-12-21",
        symbol=None,
        instrument_id=None,
        allow_sector_as_of_fallback=False,
        universe="estudio",
        estudio=False,
    )
    assert out.ok is True
    assert calls[0]["identifiers"] == ["inst-a", "inst-b"]
    assert calls[0]["universe_mode"] == "estudio"
    assert calls[0]["universe_source"] == "lista:estudio"


@pytest.mark.asyncio
async def test_preflight_route_estudio_missing_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_infrastructure.database.repositories import list_repository

    class _MissingListRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def get_by_id(self, _list_id: str) -> Any:
            return None

    monkeypatch.setattr(list_repository, "SqlAlchemyListRepository", _MissingListRepo)
    out = await route.get_pit_preflight(
        session=MagicMock(),
        t0="2021-12-21",
        symbol=None,
        instrument_id=None,
        allow_sector_as_of_fallback=False,
        universe=None,
        estudio=True,
    )
    assert out.ok is False
    assert out.gaps == ["estudio_list_missing"]
    assert out.universe_mode == "estudio"

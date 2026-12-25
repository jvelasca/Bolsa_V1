"""Resolución canónica de identificadores de instrumento (casing real)."""

from __future__ import annotations

from typing import Any

import pytest

from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
    InstrumentResolutionError,
    resolve_canonical_instrument_by_id,
    resolve_canonical_instruments,
)

_REAL_ID = "02f4563312794f9a813d60f1a"


class _Result:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows

    def all(self) -> list[tuple[Any, ...]]:
        return list(self._rows)


class _FakeSession:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows
        self.statements: list[Any] = []

    async def execute(self, stmt: Any) -> _Result:
        self.statements.append(stmt)
        return _Result(self._rows)


@pytest.mark.asyncio
async def test_resolves_lowercase_object_id_uppercase_key_and_ticker() -> None:
    session = _FakeSession([(_REAL_ID, "OR", "EUR", "BME", "ES", "OR.MC")])
    resolved = await resolve_canonical_instruments(
        session,  # type: ignore[arg-type]
        [_REAL_ID, _REAL_ID.upper(), "or"],
    )
    assert set(resolved) == {_REAL_ID.upper(), "OR"}
    for item in resolved.values():
        assert item.instrument_id == _REAL_ID
        assert item.symbol == "OR"
        assert item.currency == "EUR"
        assert item.exchange == "BME"
        assert item.country == "ES"
        assert item.yahoo_symbol == "OR.MC"


@pytest.mark.asyncio
async def test_missing_and_ambiguous_fail_closed() -> None:
    session = _FakeSession([])
    with pytest.raises(InstrumentResolutionError, match="pit_instrument_missing:OR"):
        await resolve_canonical_instruments(
            session,  # type: ignore[arg-type]
            ["OR"],
        )
    ambiguous = _FakeSession(
        [
            ("02f4563312794f9a813d60f1a", "SAN", "EUR", "BME", "ES", "SAN.MC"),
            ("03f4563312794f9a813d60f1b", "SAN", "USD", "US", "US", "SAN"),
        ]
    )
    with pytest.raises(InstrumentResolutionError, match="pit_instrument_ambiguous:SAN"):
        await resolve_canonical_instruments(
            ambiguous,  # type: ignore[arg-type]
            ["SAN"],
        )

@pytest.mark.asyncio
async def test_same_ticker_instruments_resolved_by_canonical_id_are_not_merged() -> None:
    session = _FakeSession(
        [
            ("inst-bbva-es", "BBVA", "EUR", "BME", "ES", "BBVA.MC"),
            ("inst-bbva-mx", "BBVA", "MXN", "BMV", "MX", "BBVA.MX"),
        ]
    )
    resolved = await resolve_canonical_instruments(
        session,  # type: ignore[arg-type]
        ["inst-bbva-es", "INST-BBVA-MX"],
    )
    assert set(resolved) == {"INST-BBVA-ES", "INST-BBVA-MX"}
    assert resolved["INST-BBVA-ES"].instrument_id == "inst-bbva-es"
    assert resolved["INST-BBVA-MX"].instrument_id == "inst-bbva-mx"
    assert resolved["INST-BBVA-ES"].instrument_id != resolved["INST-BBVA-MX"].instrument_id

    with pytest.raises(InstrumentResolutionError, match="pit_instrument_ambiguous:BBVA"):
        await resolve_canonical_instruments(session, ["BBVA"])  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_resolve_by_id_returns_exact_active_row_and_unknown_fails_closed() -> None:
    session = _FakeSession(
        [("sanofi-id", "SAN.PA", "EUR", "UNKNOWN", "FR", "SAN.PA")]
    )
    resolved = await resolve_canonical_instrument_by_id(
        session,  # type: ignore[arg-type]
        "SANOFI-ID",
    )
    assert resolved.key == "SANOFI-ID"
    assert resolved.instrument_id == "sanofi-id"
    assert resolved.symbol == "SAN.PA"
    # La consulta exige fila activa para que un duplicado inactivo no resuelva.
    assert "is_active" in str(session.statements[0])

    missing = _FakeSession([])
    with pytest.raises(
        InstrumentResolutionError, match="pit_instrument_unknown:NO-EXISTE"
    ):
        await resolve_canonical_instrument_by_id(
            missing,  # type: ignore[arg-type]
            "no-existe",
        )


@pytest.mark.asyncio
async def test_general_resolution_filters_active_instruments() -> None:
    session = _FakeSession([(_REAL_ID, "OR", "EUR", "BME", "ES", "OR.MC")])
    await resolve_canonical_instruments(session, ["OR"])  # type: ignore[arg-type]
    assert "is_active" in str(session.statements[0])

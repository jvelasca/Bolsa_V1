"""Resolución canónica de identificadores de instrumento (casing real)."""

from __future__ import annotations

from typing import Any

import pytest

from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
    InstrumentResolutionError,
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
    session = _FakeSession([(_REAL_ID, "OR", "EUR")])
    resolved = await resolve_canonical_instruments(
        session,  # type: ignore[arg-type]
        [_REAL_ID, _REAL_ID.upper(), "or"],
    )
    assert set(resolved) == {_REAL_ID.upper(), "OR"}
    for item in resolved.values():
        assert item.instrument_id == _REAL_ID
        assert item.symbol == "OR"
        assert item.currency == "EUR"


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
            ("02f4563312794f9a813d60f1a", "SAN", "EUR"),
            ("03f4563312794f9a813d60f1b", "SAN", "USD"),
        ]
    )
    with pytest.raises(InstrumentResolutionError, match="pit_instrument_ambiguous:SAN"):
        await resolve_canonical_instruments(
            ambiguous,  # type: ignore[arg-type]
            ["SAN"],
        )

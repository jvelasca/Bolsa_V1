"""Allowlist ESTUDIO por ID o símbolo (hermético) — paper watch y orquestador."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from bolsa_api.background import auto_orchestrator_worker as orchestrator_worker
from bolsa_api.background.estudio_watch import (
    filter_estudio_ids_by_allowlist,
    resolve_daily_watch,
)


class _Port:
    def __init__(
        self,
        instrument_ids: list[str] | None,
        *,
        symbols: dict[str, str] | None = None,
    ) -> None:
        self._ids = instrument_ids
        self._symbols = symbols or {}

    async def execute(self, list_id: str) -> Any:
        if self._ids is None:
            return None
        return type("_Detail", (), {"instrument_ids": list(self._ids)})()

    async def resolve_symbol_ids(self, tokens: tuple[str, ...]) -> dict[str, str]:
        return {
            token.upper(): self._symbols[token.upper()]
            for token in tokens
            if token.upper() in self._symbols
        }


@dataclass
class _Resolution:
    status: str = "ok"
    instrument_ids: list[str] = field(default_factory=lambda: ["id-aaa", "id-bbb"])


class _Orch:
    def __init__(self, resolution: Any) -> None:
        self.resolution = resolution

    async def resolve_universe(self) -> Any:
        if isinstance(self.resolution, Exception):
            raise self.resolution
        return self.resolution


@pytest.mark.asyncio
async def test_filter_allowlist_accepts_ids_without_lookup() -> None:
    assert await filter_estudio_ids_by_allowlist(
        ("id-aaa", "id-bbb"), ("id-bbb",)
    ) == ("id-bbb",)


@pytest.mark.asyncio
async def test_resolve_daily_watch_resolves_symbols_against_estudio() -> None:
    port = _Port(
        ["id-aaa", "id-bbb"],
        symbols={"SAN": "id-bbb", "NOISE": "id-other"},
    )

    resolution = await resolve_daily_watch(port, allowlist=("SAN", "NOISE", "ZZZ"))

    assert resolution.status == "ok"
    assert resolution.instrument_ids == ("id-bbb",)
    assert resolution.allowlist == ("SAN", "NOISE", "ZZZ")


@pytest.mark.asyncio
async def test_resolve_daily_watch_symbol_lookup_can_be_injected() -> None:
    calls: list[tuple[str, ...]] = []

    async def _lookup(tokens: tuple[str, ...]) -> dict[str, str]:
        calls.append(tokens)
        return {"SAN": "id-aaa"}

    port = _Port(["id-aaa", "id-bbb"])
    resolution = await resolve_daily_watch(port, allowlist=("san",), symbol_lookup=_lookup)

    assert calls == [("san",)]
    assert resolution.instrument_ids == ("id-aaa",)


@pytest.mark.asyncio
async def test_resolve_daily_watch_never_uses_allowlist_as_universe() -> None:
    port = _Port(
        None,
        symbols={"SAN": "id-aaa"},
    )
    resolution = await resolve_daily_watch(port, allowlist=("SAN",))
    assert resolution.status == "unavailable"
    assert resolution.instrument_ids == ()


@pytest.mark.asyncio
async def test_orchestrator_allowlist_resolves_symbols_to_estudio_ids() -> None:
    async def _lookup(tokens: tuple[str, ...]) -> dict[str, str]:
        return {"SAN": "id-bbb", "UNKNOWN": "id-other"}

    watch = await orchestrator_worker._instruments_for_cycle(
        _Orch(_Resolution()),
        allowlist=("SAN", "ZZZ"),
        symbol_lookup=_lookup,
    )

    assert watch == ("id-bbb",)


@pytest.mark.asyncio
async def test_orchestrator_unavailable_estudio_ignores_symbol_allowlist() -> None:
    async def _lookup(tokens: tuple[str, ...]) -> dict[str, str]:
        return {"SAN": "id-bbb"}

    watch = await orchestrator_worker._instruments_for_cycle(
        _Orch(_Resolution(status="unavailable", instrument_ids=[])),
        allowlist=("SAN",),
        symbol_lookup=_lookup,
    )

    assert watch == ()

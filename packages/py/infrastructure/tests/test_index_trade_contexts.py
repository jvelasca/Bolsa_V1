"""``index_trade_contexts`` — tickers duplicados no deben mezclar contexto.

Caso real: en el catálogo ``SAN`` resuelve a ``SAN.PA`` (Sanofi) y a ``SAN.MC``
(Banco Santander). El gate de apertura pedía el contexto por ``instrument_id`` y
recibía el de la última fila leída (sector/ADV de OTRO valor) cuando el mapa se
indexaba por símbolo. ``BBVA`` tiene el mismo problema.
"""

from __future__ import annotations

from bolsa_infrastructure.database.repositories.instrument_repository import (
    index_trade_contexts,
)

_SAN_PA = (
    "inst-san-pa",
    "SAN",
    "Healthcare",
    {"fundamentals": {"advUsd": 1_000_000.0, "fetchedAt": "2026-12-01T00:00:00Z"}},
)
_SAN_MC = (
    "inst-san-mc",
    "SAN",
    "Financial Services",
    {"fundamentals": {"advUsd": 2_000_000.0, "fetchedAt": "2026-12-01T00:00:00Z"}},
)


def test_id_keys_never_collide_and_keep_their_own_sector() -> None:
    contexts = index_trade_contexts([_SAN_PA, _SAN_MC])
    assert contexts["inst-san-pa"].sector == "Healthcare"
    assert contexts["inst-san-pa"].adv_usd == 1_000_000.0
    assert contexts["inst-san-mc"].sector == "Financial Services"
    assert contexts["inst-san-mc"].adv_usd == 2_000_000.0


def test_ambiguous_symbol_is_not_published() -> None:
    """Con dos emisores para el mismo ticker no se adivina: mejor sin clave."""
    contexts = index_trade_contexts([_SAN_PA, _SAN_MC])
    assert "SAN" not in contexts


def test_unique_symbol_still_resolves_for_legacy_callers() -> None:
    contexts = index_trade_contexts([("inst-inditex", "ITX", "Consumer Cyclical", {})])
    assert contexts["ITX"].sector == "Consumer Cyclical"
    assert contexts["inst-inditex"].sector == "Consumer Cyclical"


def test_symbol_does_not_shadow_an_instrument_id() -> None:
    """Un símbolo nunca pisa una clave que ya es un ``instrument_id`` del mapa."""
    contexts = index_trade_contexts(
        [
            ("SAN", "SANX", "Other", {}),
            ("inst-2", "SAN", "Financial Services", {}),
        ]
    )
    assert contexts["SAN"].sector == "Other"
    assert contexts["SANX"].sector == "Other"
    assert contexts["inst-2"].sector == "Financial Services"


def test_missing_fundamentals_are_absent_not_zero() -> None:
    contexts = index_trade_contexts([("inst-3", "ABC", None, None)])
    assert contexts["inst-3"].adv_usd is None
    assert contexts["inst-3"].sector is None
    assert contexts["inst-3"].observed_at is None

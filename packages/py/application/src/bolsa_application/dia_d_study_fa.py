"""FA point-in-time para el viaje DÍA-D: filtro «qué», nunca ranking técnico.

Sin pack de estados ≤ D el hueco se declara y no se compra (UNKNOWN ≠ pasa).
No se reutiliza el snapshot fundamental de hoy como si existiera en D.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from bolsa_analytics.knowledge.fundamental_card import build_fundamental_card
from bolsa_market.fundamentals_as_of import (
    build_fundamentals_as_of_from_pack,
    parse_statement_pack,
)

__all__ = [
    "FaAsOfDecision",
    "evaluate_fa_as_of",
]


class FaAsOfDecision:
    """Decisión FA as-of D para un valor."""

    __slots__ = ("as_of", "distress", "missing", "reason", "card")

    def __init__(
        self,
        *,
        as_of: str,
        distress: bool,
        missing: bool,
        reason: str,
        card: Mapping[str, Any] | None = None,
    ) -> None:
        self.as_of = as_of
        self.distress = distress
        self.missing = missing
        self.reason = reason
        self.card = dict(card) if card else None

    @property
    def blocks_buy(self) -> bool:
        """Sin FA reconstruible o con distress: no hay compra nueva."""
        return self.missing or self.distress

    def as_dict(self) -> dict[str, Any]:
        return {
            "asOf": self.as_of,
            "distress": self.distress,
            "missing": self.missing,
            "reason": self.reason,
            "blocksBuy": self.blocks_buy,
        }


def evaluate_fa_as_of(
    *,
    instrument_id: str,
    ticker: str,
    as_of: str,
    profile_snapshot: Mapping[str, Any] | None,
    close_price: float | None = None,
) -> FaAsOfDecision:
    """Reconstruye FA ≤ ``as_of`` desde el pack de estados. Fail-closed."""
    day = str(as_of or "").strip()[:10]
    pack = parse_statement_pack(dict(profile_snapshot) if profile_snapshot else None)
    rebuilt = build_fundamentals_as_of_from_pack(
        pack,
        day,
        close_price=close_price,
    )
    if rebuilt is None:
        return FaAsOfDecision(
            as_of=day,
            distress=False,
            missing=True,
            reason="fa_pit_missing",
        )
    card = build_fundamental_card(
        instrument_id=instrument_id,
        ticker=ticker,
        fundamentals=rebuilt,
        as_of=day,
    )
    distress = bool(card.get("distress"))
    return FaAsOfDecision(
        as_of=day,
        distress=distress,
        missing=False,
        reason="fa_distress" if distress else "fa_ok",
        card=card,
    )

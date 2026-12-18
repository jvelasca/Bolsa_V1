"""Resolución canónica de identificadores de instrumento (ticker ↔ ObjectId).

El pack/binding del Sim Walk usa claves lógicas en mayúsculas (las que envía el
cliente o el ticker), pero las tablas ``ohlcv_bars`` e
``instrument_sector_observations`` referencian ``instruments.id`` con su casing
canónico (ObjectId en minúsculas). Este módulo resuelve cada identificador a la
fila real del catálogo y falla cerrado si no existe o es ambiguo.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_infrastructure.database.models import InstrumentRow

__all__ = [
    "CanonicalInstrument",
    "InstrumentResolutionError",
    "resolve_canonical_instruments",
]


@dataclass(frozen=True, slots=True)
class CanonicalInstrument:
    """Instrumento resuelto: clave lógica del pack + fila canónica de BD."""

    key: str
    instrument_id: str
    symbol: str
    currency: str | None
    exchange: str | None = None
    country: str | None = None
    yahoo_symbol: str | None = None


class InstrumentResolutionError(RuntimeError):
    """Identificador de universo ausente o ambiguo en el catálogo."""


def _logical_key(raw: object) -> str:
    return str(raw or "").strip().upper()


async def resolve_canonical_instruments(
    session: AsyncSession,
    identifiers: Sequence[str],
) -> dict[str, CanonicalInstrument]:
    """Resuelve cada identificador (id o ticker) a un instrumento canónico.

    - Busca por ``lower(instruments.id)`` o ``lower(instruments.symbol)``.
    - El ``id`` tiene prioridad sobre el ticker.
    - Ticker duplicado o id inexistente ⇒ ``InstrumentResolutionError``.
    - La clave del mapa resultante es el identificador normalizado a mayúsculas.
    """
    keys = [_logical_key(item) for item in identifiers if _logical_key(item)]
    if not keys:
        return {}
    lowered = sorted({key.lower() for key in keys})
    stmt = select(
        InstrumentRow.id,
        InstrumentRow.symbol,
        InstrumentRow.currency,
        InstrumentRow.exchange,
        InstrumentRow.country,
        InstrumentRow.yahoo_symbol,
    ).where(
        or_(
            func.lower(InstrumentRow.id).in_(lowered),
            func.lower(InstrumentRow.symbol).in_(lowered),
        )
    )
    rows = (await session.execute(stmt)).all()
    by_id: dict[str, list[CanonicalInstrument]] = {}
    by_symbol: dict[str, list[CanonicalInstrument]] = {}
    for instrument_id, symbol, currency, exchange, country, yahoo_symbol in rows:
        canonical_id = str(instrument_id or "").strip()
        if not canonical_id:
            continue
        resolved = CanonicalInstrument(
            key="",
            instrument_id=canonical_id,
            symbol=str(symbol or "").strip(),
            currency=(
                str(currency).strip()
                if isinstance(currency, str) and currency.strip()
                else None
            ),
            exchange=(
                str(exchange).strip()
                if isinstance(exchange, str) and exchange.strip()
                else None
            ),
            country=(
                str(country).strip()
                if isinstance(country, str) and country.strip()
                else None
            ),
            yahoo_symbol=(
                str(yahoo_symbol).strip()
                if isinstance(yahoo_symbol, str) and yahoo_symbol.strip()
                else None
            ),
        )
        by_id.setdefault(canonical_id.lower(), []).append(resolved)
        symbol_key = str(symbol or "").strip().lower()
        if symbol_key:
            by_symbol.setdefault(symbol_key, []).append(resolved)

    out: dict[str, CanonicalInstrument] = {}
    for key in keys:
        lookup = key.lower()
        id_matches = by_id.get(lookup) or []
        if len(id_matches) == 1:
            match = id_matches[0]
        elif len(id_matches) > 1:
            raise InstrumentResolutionError(f"pit_instrument_ambiguous:{key}")
        else:
            symbol_matches = by_symbol.get(lookup) or []
            if not symbol_matches:
                raise InstrumentResolutionError(f"pit_instrument_missing:{key}")
            if len(symbol_matches) != 1:
                raise InstrumentResolutionError(f"pit_instrument_ambiguous:{key}")
            match = symbol_matches[0]
        candidate = CanonicalInstrument(
            key=key,
            instrument_id=match.instrument_id,
            symbol=match.symbol,
            currency=match.currency,
            exchange=match.exchange,
            country=match.country,
            yahoo_symbol=match.yahoo_symbol,
        )
        existing = out.get(key)
        if existing is not None and existing.instrument_id != candidate.instrument_id:
            raise InstrumentResolutionError(f"pit_instrument_ambiguous:{key}")
        out[key] = candidate
    return out

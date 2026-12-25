"""Frescura diaria ligera para filas de lista (sin gap scan completo)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from bolsa_market.market_calendar import MarketCalendarManifest, expected_last_daily_bar

ListFreshnessStatus = Literal["current", "stale", "empty", "error", "unknown"]


def resolve_list_freshness(
    *,
    bar_count: int,
    last_bar_date: str | None,
    last_sync_status: str | None,
    exchange: str,
    country: str,
    manifest: MarketCalendarManifest | None = None,
    as_of: datetime | None = None,
    allow_legacy: bool = False,
) -> tuple[ListFreshnessStatus, str | None]:
    """Devuelve (estado, fecha esperada ISO YYYY-MM-DD o ``None`` si no determinable).

    Sin manifiesto ni opt-in explícito sigue lanzando ``CalendarError`` (fail-closed);
    los llamadores de visualización capturan ese error y degradan a ``unknown``.
    """
    expected = expected_last_daily_bar(
        exchange=exchange,
        country=country,
        as_of=as_of if as_of is not None else datetime.now(UTC),
        manifest=manifest,
        allow_legacy=allow_legacy,
    ).isoformat()
    if bar_count <= 0 or not last_bar_date:
        return "empty", expected
    last = last_bar_date[:10]
    if last < expected:
        if last_sync_status == "failed":
            return "error", expected
        return "stale", expected
    if last_sync_status == "failed":
        return "error", expected
    return "current", expected

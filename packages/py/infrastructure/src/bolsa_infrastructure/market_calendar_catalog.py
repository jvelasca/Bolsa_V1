"""Carga de manifiestos de calendario de mercado para rutas de producción (A-07).

La ruta se configura con ``MARKET_CALENDAR_MANIFESTS_DIR`` (fichero o directorio).
Si no está configurada, no existe, está vacía o el venue no está cubierto, la
resolución falla cerrada con ``CalendarError``/``CalendarCoverageError``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from bolsa_market.market_calendar import (
    CalendarError,
    MarketCalendarCatalog,
    MarketCalendarManifest,
)

from bolsa_infrastructure.config import get_settings


def get_market_calendar_catalog() -> MarketCalendarCatalog:
    raw = get_settings().market_calendar_manifests_dir
    configured = str(raw or "").strip()
    if not configured:
        raise CalendarError("calendar_manifests_dir_not_configured")
    path = Path(configured)
    if not path.is_absolute() and not path.exists():
        # Permite ejecución desde subdirectorios del monorepo sin inventar rutas.
        repo_root = Path(__file__).resolve().parents[5]
        candidate = repo_root / path
        if candidate.exists():
            path = candidate
    return MarketCalendarCatalog.from_path(path)


def resolve_runtime_calendar_manifest(venue: str) -> MarketCalendarManifest:
    return get_market_calendar_catalog().require(venue)


def runtime_calendar_resolver() -> Callable[[str], MarketCalendarManifest]:
    return resolve_runtime_calendar_manifest


def resolve_runtime_calendar_manifest_default() -> MarketCalendarManifest:
    """Resuelve el único manifiesto declarado; exige venue explícito si hay varios."""
    catalog = get_market_calendar_catalog()
    venues = catalog.venues
    if len(venues) == 1:
        return catalog.manifests[venues[0]]
    raise CalendarError(
        "calendar_venue_required:" + ",".join(venues)
    )

"""Carga de manifiestos de calendario de mercado para rutas de producción (A-07).

La ruta se configura con ``MARKET_CALENDAR_MANIFESTS_DIR`` (fichero o directorio).
Si no está configurada, no existe, está vacía o el venue no está cubierto, la
resolución falla cerrada con ``CalendarError``/``CalendarCoverageError``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from bolsa_infrastructure.config import get_settings
from bolsa_market.market_calendar import (
    CalendarError,
    MarketCalendarCatalog,
    MarketCalendarManifest,
)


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
    """Resolver estricto (fail-closed): lanza ``CalendarError`` sin manifiesto."""
    return resolve_runtime_calendar_manifest


def runtime_calendar_allow_legacy() -> bool:
    """Opt-in explícito local/dev (``MARKET_CALENDAR_ALLOW_LEGACY``; default OFF)."""
    return bool(get_settings().market_calendar_allow_legacy)


def runtime_calendar_resolver_optional() -> Callable[[str], MarketCalendarManifest | None]:
    """Resolver de runtime para APIs/workers con degradación controlada.

    * Con ``MARKET_CALENDAR_ALLOW_LEGACY=false`` (default) devuelve el resolver
      estricto: sin manifiesto falla cerrado con ``CalendarError``.
    * Con ``MARKET_CALENDAR_ALLOW_LEGACY=true`` devuelve un resolver que resuelve
      el manifiesto si está disponible y devuelve ``None`` si falta catálogo,
      venue o cobertura; los llamadores deben propagar ``allow_legacy=True`` para
      que ``expected_last_daily_bar``/``resolve_session_state`` usen el calendario
      legado. Es un opt-in local/dev, nunca un default de producción.
    """
    if not runtime_calendar_allow_legacy():
        return resolve_runtime_calendar_manifest

    def _resolve_optional(venue: str) -> MarketCalendarManifest | None:
        try:
            return resolve_runtime_calendar_manifest(venue)
        except CalendarError:
            return None

    return _resolve_optional


def resolve_runtime_calendar_manifest_default() -> MarketCalendarManifest:
    """Resuelve el único manifiesto declarado; exige venue explícito si hay varios."""
    catalog = get_market_calendar_catalog()
    venues = catalog.venues
    if len(venues) == 1:
        return catalog.manifests[venues[0]]
    raise CalendarError(
        "calendar_venue_required:" + ",".join(venues)
    )

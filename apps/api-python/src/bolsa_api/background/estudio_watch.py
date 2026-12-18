"""V2.88.123 / S2 — acoplamiento (env-gated) del watch diario AUTO al universo ESTUDIO.

La lane de **operación diaria** (``auto_simulation_worker`` / ``paper_auto_engine_worker``)
nacía desacoplada del universo canónico: su watch salía de un **CSV estático**
(``AUTO_ENGINE_SIMULATED_WATCH`` / ``AUTO_ENGINE_DRY_WATCH``, default ``AAA,IBEX``) y un
valor añadido a ESTUDIO no entraba solo en el día AUTO (hallazgo ``S2`` declarado en
``v2.88.122``).

Este módulo aporta la composición que cierra el hueco **sin duplicar** la lógica de
ESTUDIO: reutiliza ``resolve_estudio_universe`` (el MISMO resolver del Paper Desk y del
orquestador) sobre un puerto session-scoped. El contrato es el del orquestador
(``auto_orchestrator_worker._instruments_for_cycle``):

* ESTUDIO es el universo **canónico**; el CSV pasa a **allowlist que intersecta**
  (vacío ⇒ universo completo; sin intersección ⇒ watch vacío).
* La allowlist acepta **IDs o símbolos/yahoo_symbol** del catálogo (la resolución por
  símbolo se inyecta desde sesión; un token que no resuelve a miembro de ESTUDIO se
  registra con aviso y se descarta).
* **Fail-closed**: ``unavailable``/``empty``/error/lista vacía ⇒ watch vacío (no se
  opera); la allowlist **nunca** sustituye al universo.

Con el flag ``AUTO_ENGINE_SIMULATED_WATCH_FROM_ESTUDIO`` OFF (default) esta composición
no se invoca y la lane diaria se comporta byte-idéntica a hoy (CSV estático).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from bolsa_application.paper_desk_entry import (
    EstudioListPort,
    resolve_estudio_universe,
)

__all__ = [
    "AllowlistSymbolLookup",
    "DailyWatchResolution",
    "SessionScopedEstudioList",
    "filter_estudio_ids_by_allowlist",
    "make_session_symbol_lookup",
    "resolve_daily_watch",
]

logger = logging.getLogger(__name__)

#: Resuelve tokens de allowlist (símbolos/yahoo) → ``{TOKEN_UPPER: instrument_id}``.
AllowlistSymbolLookup = Callable[[tuple[str, ...]], Awaitable[Mapping[str, str]]]

#: Estados del resolver canónico (mismos que ``daily_ops_report``/``paper_desk_entry``).
_STATUS_OK = "ok"
_STATUS_UNAVAILABLE = "unavailable"


class SessionScopedEstudioList:
    """``EstudioListPort`` real: abre una sesión por ``execute`` (lista ``estudio``).

    ``resolve_estudio_universe`` solo necesita un objeto con ``execute(list_id)``;
    este adaptador materializa el puerto con ``GetInstrumentList`` y una sesión
    propia por llamada, sin retener sesiones de larga vida.
    """

    def __init__(self, session_factory: Any) -> None:
        self._session_factory = session_factory

    async def execute(self, list_id: str) -> Any:
        from bolsa_api.api.dependencies import get_list_repository
        from bolsa_application.lists import GetInstrumentList

        async with self._session_factory() as session:
            return await GetInstrumentList(get_list_repository(session)).execute(list_id)

    async def resolve_symbol_ids(self, tokens: tuple[str, ...]) -> dict[str, str]:
        """Resuelve símbolos/yahoo de allowlist contra el catálogo (sesión corta)."""
        from bolsa_infrastructure.database.repositories.instrument_repository import (
            SqlAlchemyInstrumentRepository,
        )

        if not tokens:
            return {}
        async with self._session_factory() as session:
            return await SqlAlchemyInstrumentRepository(
                session
            ).get_ids_by_symbols_or_yahoo(list(tokens))


def make_session_symbol_lookup(session_factory: Any) -> AllowlistSymbolLookup:
    """Crea un resolvedor de símbolos para allowlists respaldado por catálogo (BD)."""

    async def _lookup(tokens: tuple[str, ...]) -> Mapping[str, str]:
        from bolsa_infrastructure.database.repositories.instrument_repository import (
            SqlAlchemyInstrumentRepository,
        )

        if not tokens:
            return {}
        async with session_factory() as session:
            return await SqlAlchemyInstrumentRepository(
                session
            ).get_ids_by_symbols_or_yahoo(list(tokens))

    return _lookup


@dataclass(frozen=True)
class DailyWatchResolution:
    """Resolución del watch diario: universo ESTUDIO ∩ allowlist (fail-closed).

    ``status`` es el del resolver canónico (``ok``/``empty``/``unavailable``).
    ``instrument_ids`` es el watch efectivo (ya intersectado con ``allowlist``);
    queda vacío cuando el universo no está ``ok`` (nunca se cae a la allowlist).
    """

    status: str
    instrument_ids: tuple[str, ...] = ()
    allowlist: tuple[str, ...] = field(default_factory=tuple)


async def filter_estudio_ids_by_allowlist(
    estudio_ids: tuple[str, ...],
    allowlist: tuple[str, ...],
    *,
    symbol_lookup: AllowlistSymbolLookup | None = None,
) -> tuple[str, ...]:
    """Intersecta IDs de ESTUDIO con una allowlist que acepta IDs o símbolos.

    Nunca añade miembros que no estén en ``estudio_ids``. Los tokens que no
    pertenecen al universo ni resuelven a un miembro se registran con aviso y se
    descartan (fail-closed).
    """
    allowed = tuple(str(s).strip() for s in allowlist if str(s or "").strip())
    if not allowed:
        return estudio_ids
    id_set = set(estudio_ids)
    wanted: set[str] = {token for token in allowed if token in id_set}
    unresolved = [token for token in allowed if token not in id_set]
    if unresolved:
        resolved: Mapping[str, str] = {}
        if symbol_lookup is not None:
            try:
                resolved = await symbol_lookup(tuple(unresolved))
            except Exception:  # noqa: BLE001 — sin catálogo no se rescata nada.
                logger.exception(
                    "allowlist ESTUDIO: fallo resolviendo símbolos %s; se aplica solo match por ID",
                    unresolved,
                )
        normalized = {
            str(key).strip().upper(): str(value)
            for key, value in (resolved or {}).items()
            if key and value
        }
        for token in unresolved:
            resolved_id = normalized.get(token.upper())
            if resolved_id and resolved_id in id_set:
                wanted.add(resolved_id)
            else:
                logger.warning(
                    "allowlist ESTUDIO: «%s» no resuelve a un miembro del universo; se ignora.",
                    token,
                )
    return tuple(i for i in estudio_ids if i in wanted)


async def resolve_daily_watch(
    estudio_list: EstudioListPort | None,
    *,
    allowlist: tuple[str, ...] = (),
    symbol_lookup: AllowlistSymbolLookup | None = None,
) -> DailyWatchResolution:
    """Universo ESTUDIO ∩ allowlist. Fail-closed: sin ``ok`` ⇒ watch vacío.

    Reutiliza ``resolve_estudio_universe`` (no reimplementa ESTUDIO). La allowlist
    solo **intersecta**: un CSV sin intersección deja el watch vacío, jamás sustituye
    al universo. Acepta IDs de instrumento o símbolos/yahoo del catálogo (resueltos
    con ``symbol_lookup`` o con el método ``resolve_symbol_ids`` del puerto session-
    scoped). ``estudio_list is None`` no lanza: devuelve ``unavailable`` (watch
    vacío), de modo que el llamante queda fail-closed.
    """
    resolution = await resolve_estudio_universe(estudio_list)
    status = str(getattr(resolution, "status", "") or "") or _STATUS_UNAVAILABLE
    ids = tuple(str(i) for i in (getattr(resolution, "instrument_ids", None) or []) if i)
    allowed = tuple(str(s).strip() for s in allowlist if str(s or "").strip())
    if status != _STATUS_OK or not ids:
        return DailyWatchResolution(status=status, allowlist=allowed)
    if allowed:
        lookup = symbol_lookup
        if lookup is None:
            candidate = getattr(estudio_list, "resolve_symbol_ids", None)
            if callable(candidate):
                lookup = candidate
        ids = await filter_estudio_ids_by_allowlist(
            ids, allowed, symbol_lookup=lookup
        )
    return DailyWatchResolution(status=status, instrument_ids=ids, allowlist=allowed)

"""Conexión PostgreSQL dedicada y read-only para auditorías AUTO.

La auditoría nunca utiliza ``DATABASE_URL``, ``Settings``/``get_settings()`` ni
carga ``.env``: la URL se resuelve exclusivamente desde
``AUTO_AUDIT_PG_DATABASE_URL``. El nombre de la base debe pertenecer a la
familia aislada ``bolsa_v1_audit*``; ``bolsa_v1`` y cualquier otra base se
rechazan antes de crear el engine o abrir conexiones. La URL tampoco admite
query string ni fragmento: cualquier parámetro de URL (``dbname``, ``host``,
``port``, ``user``, ``password``, ``service``, ``options`` u otros) se rechaza
fail-closed antes de crear el engine.

Además de forzar transacciones read-only a nivel de sesión PostgreSQL, antes de
ejecutar la consulta de auditoría se verifica el destino efectivo
(``current_database()``) y que ``transaction_read_only`` esté activo.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Coroutine, Mapping
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

AUDIT_PG_URL_ENV = "AUTO_AUDIT_PG_DATABASE_URL"
AUDIT_PG_REQUIRED_ENV = "AUTO_AUDIT_PG_REQUIRED"
AUDIT_PG_DATABASE_PREFIX = "bolsa_v1_audit"
AUDIT_PG_DATABASE_PATTERN = re.compile(r"bolsa_v1_audit[A-Za-z0-9_]*")
APPLICATION_DATABASE = "bolsa_v1"
READONLY_SESSION_SQL = "SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"
DEFAULT_CONNECT_TIMEOUT_SECONDS = 10


class AuditDatabaseError(RuntimeError):
    """Configuración o destino de BD de auditoría inválido (fail-closed)."""


def normalize_pg_url(raw: str) -> str:
    """Normaliza ``postgresql://``/``postgresql+psycopg://`` a psycopg async.

    No recorta espacios exteriores: la URL validada debe ser idéntica a la que
    se utiliza para crear el engine.
    """
    return re.sub(r"^postgresql(\+psycopg)?://", "postgresql+psycopg://", raw)


def resolve_audit_database_url(environ: Mapping[str, str] | None = None) -> str:
    """Resuelve la URL de auditoría solo desde ``AUTO_AUDIT_PG_DATABASE_URL``.

    Rechaza variable ausente/vacía, URL no PostgreSQL, query string o fragmento,
    base vacía, ``bolsa_v1`` y cualquier base fuera de la familia estricta
    ``bolsa_v1_audit[A-Za-z0-9_]*``.
    """
    env = os.environ if environ is None else environ
    raw = env.get(AUDIT_PG_URL_ENV)
    if raw is None or not str(raw).strip():
        raise AuditDatabaseError("audit_pg_database_url_missing")
    normalized = normalize_pg_url(str(raw))
    if not normalized.startswith("postgresql+psycopg://"):
        raise AuditDatabaseError("audit_pg_url_invalid")
    if "?" in normalized or "#" in normalized:
        raise AuditDatabaseError("audit_pg_url_query_not_allowed")
    try:
        parsed = make_url(normalized)
    except Exception as exc:  # noqa: BLE001 — URL malformada ⇒ config inválida
        raise AuditDatabaseError("audit_pg_url_invalid") from exc
    if parsed.query:
        raise AuditDatabaseError("audit_pg_url_query_not_allowed")
    database = parsed.database or ""
    if not database:
        raise AuditDatabaseError("audit_pg_database_missing")
    if database != database.strip():
        raise AuditDatabaseError(f"audit_pg_database_not_allowed:{database}")
    lowered = database.lower()
    if lowered == APPLICATION_DATABASE:
        raise AuditDatabaseError("audit_pg_not_isolated_database:bolsa_v1")
    if not AUDIT_PG_DATABASE_PATTERN.fullmatch(database):
        raise AuditDatabaseError(f"audit_pg_database_not_allowed:{database}")
    return normalized


def _enable_readonly_default(dbapi_connection: Any, _connection_record: Any = None) -> None:
    """Fuerza transacciones ``READ ONLY`` en cada conexión del engine de auditoría."""
    previous_autocommit = dbapi_connection.autocommit
    try:
        dbapi_connection.autocommit = True
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute(READONLY_SESSION_SQL)
        finally:
            close = getattr(cursor, "close", None)
            if close is not None:
                close()
    finally:
        dbapi_connection.autocommit = previous_autocommit


def _create_audit_engine(url: str) -> AsyncEngine:
    engine = create_async_engine(
        url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": DEFAULT_CONNECT_TIMEOUT_SECONDS},
    )
    event.listen(engine.sync_engine, "connect", _enable_readonly_default)
    return engine


async def _verify_destination_and_readonly(session: AsyncSession, expected_db: str) -> None:
    actual = (await session.execute(text("SELECT current_database()"))).scalar_one()
    actual_db = str(actual or "")
    if actual_db != expected_db:
        raise AuditDatabaseError(
            f"audit_pg_destination_mismatch:expected={expected_db}:actual={actual_db}"
        )
    readonly = (await session.execute(text("SHOW transaction_read_only"))).scalar_one()
    if str(readonly).strip().lower() not in {"on", "true", "1"}:
        raise AuditDatabaseError("audit_pg_readonly_not_enforced")


async def with_audit_readonly_session[T](
    callback: Callable[[AsyncSession], Coroutine[Any, Any, T]],
) -> T:
    """Ejecuta ``callback(session)`` sobre la BD de auditoría explícita y read-only.

    No consulta ``Settings`` ni ``.env``; rechaza configuraciones no aisladas
    antes de crear el engine. Verifica destino efectivo y modo read-only antes
    de invocar el callback y libera el engine siempre.
    """
    url = resolve_audit_database_url()
    expected_db = make_url(url).database or ""
    engine = _create_audit_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            await _verify_destination_and_readonly(session, expected_db)
            return await callback(session)
    finally:
        await engine.dispose()


__all__ = [
    "APPLICATION_DATABASE",
    "AUDIT_PG_DATABASE_PREFIX",
    "AUDIT_PG_REQUIRED_ENV",
    "AUDIT_PG_URL_ENV",
    "AuditDatabaseError",
    "normalize_pg_url",
    "resolve_audit_database_url",
    "with_audit_readonly_session",
]

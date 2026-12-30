"""Guarda de aislamiento PostgreSQL para la batería de tests (F-01).

La suite Python comparte proceso con migraciones destructivas (``downgrade``/``upgrade``)
y una purga global de residuos. Ejecutarla contra la base de desarrollo ``bolsa_v1``
mientras el stack local tiene procesos vivos (API, scheduler, workers) provoca carreras,
deadlocks y escrituras sobre datos operativos.

Esta guarda es **fail-closed**: si ``DATABASE_URL`` apunta a una base no declarada como
de test, la sesión de pytest se detiene antes de conectar, purgar o migrar. Se aceptan:

* bases con prefijo explícito de test/auditoría/aislamiento (``bolsa_v1_test_*``,
  ``bolsa_v1_audit*``, ``bolsa_v1_iso*``);
* ``BOLSA_TEST_DB_ISOLATED=1`` (lo fija el runner de tests aislado);
* entornos CI (``CI=true`` o ``GITHUB_ACTIONS=true``), donde el contenedor de servicio
  PostgreSQL es efímero por job;
* ausencia de ``DATABASE_URL`` (suite offline/hermética sin PostgreSQL).
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from urllib.parse import urlsplit

ISOLATED_FLAG_ENV = "BOLSA_TEST_DB_ISOLATED"
_ALLOWED_DATABASE_PREFIXES: tuple[str, ...] = (
    "bolsa_v1_test_",
    "bolsa_v1_audit",
    "bolsa_v1_iso",
)
_CI_ENV_NAMES: tuple[str, ...] = ("GITHUB_ACTIONS", "CI")


class DatabaseIsolationError(RuntimeError):
    """La sesión de tests intentaría operar sobre una base no aislada."""


def normalize_postgres_url(raw: str) -> str:
    """Normaliza esquemas SQLAlchemy/psycopg a ``postgresql://`` sin query string."""
    value = raw.strip()
    value = re.sub(r"^\s*postgresql(\+[a-z0-9_]+)?://", "postgresql://", value)
    return value.split("?", 1)[0]


def database_name_from_url(raw: str) -> str:
    """Devuelve el nombre de la base de ``DATABASE_URL`` o lanza si no es parseable."""
    normalized = normalize_postgres_url(raw)
    try:
        parts = urlsplit(normalized)
    except ValueError as exc:  # pragma: no cover - defensivo
        raise DatabaseIsolationError(f"DATABASE_URL no parseable: {exc}") from exc
    if parts.scheme != "postgresql" or not parts.netloc:
        raise DatabaseIsolationError(
            f"DATABASE_URL no es una URL PostgreSQL válida: {raw!r}"
        )
    name = parts.path.lstrip("/")
    if not name:
        raise DatabaseIsolationError("DATABASE_URL no declara nombre de base de datos")
    return name


def is_ci_environment(env: Mapping[str, str] | None = None) -> bool:
    source = os.environ if env is None else env
    return any(str(source.get(name, "")).strip().lower() in {"1", "true"} for name in _CI_ENV_NAMES)


def is_isolated_test_database_name(name: str) -> bool:
    return any(name.startswith(prefix) for prefix in _ALLOWED_DATABASE_PREFIXES)


def assert_isolated_test_database(
    *,
    env: Mapping[str, str] | None = None,
    database_url: str | None = None,
) -> str | None:
    """Valida que la sesión de tests no apunte a la base compartida de desarrollo.

    Devuelve el nombre de la base validado (o ``None`` en modo offline). Lanza
    :class:`DatabaseIsolationError` si la base no está declarada como de test.
    """
    source = os.environ if env is None else env
    raw = source.get("DATABASE_URL") if database_url is None else database_url
    raw = (raw or "").strip()
    if not raw:
        return None

    name = database_name_from_url(raw)
    if str(source.get(ISOLATED_FLAG_ENV, "")).strip() == "1":
        return name
    if is_ci_environment(source):
        return name
    if is_isolated_test_database_name(name):
        return name

    raise DatabaseIsolationError(
        "La batería de tests apunta a una base PostgreSQL no aislada "
        f"(base={name!r}). Se rechaza para no purgar, migrar ni competir con la base "
        f"de desarrollo ({'bolsa_v1'!r} u otra no declarada). "
        f"Usa el runner aislado (pnpm test:py) o una base bolsa_v1_test_*/"
        f"bolsa_v1_audit*/bolsa_v1_iso* con {ISOLATED_FLAG_ENV}=1. "
        "Para tests herméticos sin PostgreSQL, deja DATABASE_URL vacío."
    )


__all__ = [
    "DatabaseIsolationError",
    "ISOLATED_FLAG_ENV",
    "assert_isolated_test_database",
    "database_name_from_url",
    "is_ci_environment",
    "is_isolated_test_database_name",
    "normalize_postgres_url",
]

"""Base PostgreSQL efímera para roundtrips destructivos de migraciones (F-01).

Los tests de migraciones hacen ``downgrade``/``upgrade`` y no deben ejecutarse sobre la
base de la sesión de tests (ni, por supuesto, sobre ``bolsa_v1``). Este arnés crea una
base vacía con nombre único, la entrega al test y la borra siempre en ``finally``.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

_CONNECT_TIMEOUT = 10


def _normalize(raw: str) -> str:
    return re.sub(r"^\s*postgresql(\+psycopg)?://", "postgresql://", raw.strip()).split("?", 1)[0]


def _source_url() -> str:
    raw = os.environ.get("DATABASE_URL")
    if not raw:
        from bolsa_infrastructure.config import get_settings

        get_settings.cache_clear()
        raw = get_settings().database_url
    if not raw:
        raise RuntimeError("DATABASE_URL no configurado para crear la base scratch")
    return _normalize(raw)


def _split() -> tuple[str, str, str]:
    parts = urlsplit(_source_url())
    dbname = parts.path.lstrip("/") or "bolsa_v1"
    admin = urlunsplit((parts.scheme, parts.netloc, "/postgres", "", ""))
    return admin, dbname, parts.netloc


def _connect(url: str):
    import psycopg

    return psycopg.connect(url, autocommit=True, connect_timeout=_CONNECT_TIMEOUT)


def _validate(name: str) -> str:
    if not re.match(r"^[a-z0-9_]+$", name):
        raise ValueError(f"nombre de BD inválido: {name!r}")
    return name


def _scratch_name(configured: str) -> str:
    for _ in range(16):
        name = f"bolsa_v1_test_scratch_{uuid4().hex[:10]}"
        if name not in {"postgres", configured}:
            return _validate(name)
    raise RuntimeError("no se pudo sortear un nombre de base scratch único")


@contextmanager
def scratch_database(prefix: str = "scratch") -> Iterator[str]:
    """Crea una base efímera, cede su URL y la elimina al salir."""
    del prefix  # el nombre se genera con prefijo fijo de test
    admin_url, configured, netloc = _split()
    name = _scratch_name(configured)
    ident = f'"{name}"'
    with _connect(admin_url) as conn:
        conn.execute(f"CREATE DATABASE {ident}")  # noqa: S608
    url = urlunsplit(("postgresql", netloc, f"/{name}", "", ""))
    try:
        yield url
    finally:
        pending = sys.exception()
        try:
            with _connect(admin_url) as conn:
                conn.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = %s AND pid <> pg_backend_pid()",
                    (name,),
                )
                conn.execute(f"DROP DATABASE IF EXISTS {ident}")  # noqa: S608
        except Exception as exc:  # noqa: BLE001
            if pending is None:
                raise
            raise exc from pending


__all__ = ["scratch_database"]

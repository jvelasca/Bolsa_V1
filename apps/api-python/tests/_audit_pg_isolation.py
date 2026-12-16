"""Aislamiento PostgreSQL para auditorías AUTO (A-01).

La auditoría ``--db`` debe ejecutarse contra una base dedicada declarada de forma
explícita (``AUTO_AUDIT_PG_DATABASE_URL`` o ``AUDIT_PG_DATABASE_URL``). Nunca se
reutiliza ``.env``/``DATABASE_URL`` local apuntando a la base de aplicación
``bolsa_v1``: sin base aislada declarada la suite queda ``NOT_RUN`` (skip), y con
``AUTO_AUDIT_PG_REQUIRED=1`` el skip es fallo duro.

Si la URL explícita apunta a ``bolsa_v1`` se rechaza siempre (fail-closed), incluso
sin flag de gate.
"""

from __future__ import annotations

import os
import re

import pytest
from sqlalchemy.engine import make_url

AUDIT_PG_ENV_NAMES: tuple[str, ...] = (
    "AUTO_AUDIT_PG_DATABASE_URL",
    "AUDIT_PG_DATABASE_URL",
)
AUDIT_PG_REQUIRED_ENV = "AUTO_AUDIT_PG_REQUIRED"


def normalize_pg_url(raw: str) -> str:
    return re.sub(r"^\s*postgresql(\+psycopg)?://", "postgresql+psycopg://", raw.strip())


def declared_audit_pg_url() -> str | None:
    for name in AUDIT_PG_ENV_NAMES:
        raw = os.environ.get(name)
        if raw and raw.strip():
            return raw.strip()
    return None


def isolated_audit_pg_url() -> str:
    """Devuelve la URL aislada explícita o skip/fallo duro; rechaza ``bolsa_v1``."""
    raw = declared_audit_pg_url()
    if raw is None:
        message = (
            "PostgreSQL de auditoría aislada no declarado "
            f"({AUDIT_PG_ENV_NAMES[0]}): NOT_RUN"
        )
        if os.environ.get(AUDIT_PG_REQUIRED_ENV) == "1":
            raise AssertionError(message)
        pytest.skip(message)
    url = normalize_pg_url(raw)
    database = (make_url(url).database or "").strip()
    if not database:
        raise AssertionError("audit_pg_database_missing")
    if database.lower() == "bolsa_v1":
        raise AssertionError(
            "audit_pg_not_isolated_database:bolsa_v1 no es una base aislada de auditoría"
        )
    return url

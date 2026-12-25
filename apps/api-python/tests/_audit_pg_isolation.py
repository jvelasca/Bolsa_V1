"""Aislamiento PostgreSQL para auditorías AUTO (A-01).

La auditoría ``--db`` debe ejecutarse contra una base dedicada declarada de forma
explícita en ``AUTO_AUDIT_PG_DATABASE_URL`` (nunca ``.env``/``DATABASE_URL``
local ni la variable legacy ``AUDIT_PG_DATABASE_URL``): sin variable la suite
queda ``NOT_RUN`` (skip), y con ``AUTO_AUDIT_PG_REQUIRED=1`` el skip es fallo
duro. Solo se admiten bases de la familia ``bolsa_v1_audit*``; ``bolsa_v1`` y
cualquier otra se rechazan siempre (fail-closed).
"""

from __future__ import annotations

import os

import pytest

from bolsa_infrastructure.database.audit_pg import (
    AUDIT_PG_REQUIRED_ENV,
    AUDIT_PG_URL_ENV,
    AuditDatabaseError,
    normalize_pg_url,
    resolve_audit_database_url,
)

AUDIT_PG_ENV_NAMES: tuple[str, ...] = (AUDIT_PG_URL_ENV,)


def declared_audit_pg_url() -> str | None:
    raw = os.environ.get(AUDIT_PG_URL_ENV)
    if raw and raw.strip():
        return raw.strip()
    return None


def isolated_audit_pg_url() -> str:
    """Devuelve la URL aislada explícita o skip/fallo duro; rechaza no permitidas."""
    raw = declared_audit_pg_url()
    if raw is None:
        message = (
            "PostgreSQL de auditoría aislada no declarado "
            f"({AUDIT_PG_URL_ENV}): NOT_RUN"
        )
        if os.environ.get(AUDIT_PG_REQUIRED_ENV) == "1":
            raise AssertionError(f"audit_pg_database_url_missing: {message}")
        pytest.skip(message)
    try:
        return resolve_audit_database_url()
    except AuditDatabaseError as exc:
        raise AssertionError(str(exc)) from exc


__all__ = [
    "AUDIT_PG_ENV_NAMES",
    "declared_audit_pg_url",
    "isolated_audit_pg_url",
    "normalize_pg_url",
]

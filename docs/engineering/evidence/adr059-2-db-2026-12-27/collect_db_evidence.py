"""Recolecta evidencia real ADR-059.2-DB contra PostgreSQL desechable.

Crea una base scratch, aplica la cadena Alembic hasta head, siembra filas en el
ledger vivo, aprovisiona el rol de solo lectura y ejecuta intentos negativos
reales. Imprime un JSON con permisos efectivos, errores de PostgreSQL y el hash
del snapshot completo antes/después. Requiere ``DATABASE_URL`` apuntando a un
PostgreSQL de pruebas (no usar contra la base viva de desarrollo).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg

ROOT = Path(__file__).resolve().parents[4]
TESTS_DIR = ROOT / "packages/py/infrastructure/tests"
SCRIPTS_DIR = ROOT / "packages/py/infrastructure/scripts"
sys.path.insert(0, str(TESTS_DIR))
sys.path.insert(0, str(SCRIPTS_DIR))

from _profile_pg_helpers import scratch_database  # noqa: E402

from bolsa_infrastructure.database.migrations import migrate_to  # noqa: E402

DB_TEST_PATH = TESTS_DIR / "test_adr059_2_db_isolation_pg.py"
ROLE_SCRIPT_PATH = SCRIPTS_DIR / "adr059_2_research_role.py"
ROLE_SQL_PATH = SCRIPTS_DIR / "adr059_2_research_role.sql"


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


DB_TEST = _load(DB_TEST_PATH, "adr059_2_db_test_evidence")
ROLE_SCRIPT = _load(ROLE_SCRIPT_PATH, "adr059_2_research_role_evidence")


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _snapshot_hash(snapshot: dict[str, Any]) -> str:
    canonical = json.dumps(
        snapshot,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        default=str,
    )
    return _sha256_text(canonical)


def _attempt(
    conn: psycopg.Connection[Any],
    sql: str,
    *,
    expect_denied: bool,
) -> dict[str, Any]:
    try:
        conn.execute(sql)
    except psycopg.errors.InsufficientPrivilege as exc:
        conn.rollback()
        assert expect_denied, f"Denegación inesperada: {sql}"
        return {
            "sql": sql,
            "outcome": "denied",
            "sqlstate": exc.sqlstate,
            "error": str(exc).splitlines()[0],
        }
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        raise AssertionError(f"Error inesperado en {sql!r}: {type(exc).__name__}: {exc}") from exc
    conn.rollback()
    assert not expect_denied, f"PostgreSQL permitió: {sql}"
    return {"sql": sql, "outcome": "allowed"}


def collect() -> dict[str, Any]:
    with scratch_database("bolsa_adr059_db_evidence") as url:
        migrate_to("head", database_url=url)
        DB_TEST._seed_live_ledger(url)
        role = f"bolsa_research_ro_{uuid4().hex[:10]}"
        password = f"pw_{uuid4().hex}"
        ROLE_SCRIPT.provision_research_readonly_role(
            url,
            role,
            password=password,
        )
        try:
            role_url = ROLE_SCRIPT.role_database_url(url, role, password)
            before = DB_TEST._snapshot(url, role)
            attempts: list[dict[str, Any]] = []
            with psycopg.connect(role_url) as conn:
                selects = []
                for table in DB_TEST.RESEARCH_TABLES:
                    quoted = DB_TEST._quote_ident(table)
                    row = conn.execute(
                        f"SELECT count(*) FROM public.{quoted}"
                    ).fetchone()
                    selects.append(
                        {"table": table, "selectCount": int(row[0]) if row else None}
                    )
                conn.rollback()
                update_columns = {
                    "analysis_outcome_feed": "status",
                    "instrument_technical_analyses": "status",
                    "analysis_improvement_proposals": "status",
                    "ledger_entries": "description",
                    "analysis_engine_profile": "updated_at",
                    "analysis_engine_profile_versions": "activation_reason",
                }
                for table in DB_TEST.LIVE_TABLES:
                    quoted = DB_TEST._quote_ident(table)
                    column = update_columns[table]
                    for sql in (
                        f"INSERT INTO public.{quoted} DEFAULT VALUES",
                        f"UPDATE public.{quoted} SET {column} = {column} WHERE false",
                        f"DELETE FROM public.{quoted} WHERE false",
                        f"TRUNCATE TABLE public.{quoted}",
                    ):
                        attempts.append(_attempt(conn, sql, expect_denied=True))
                for table in DB_TEST.RESEARCH_TABLES:
                    quoted = DB_TEST._quote_ident(table)
                    attempts.append(
                        _attempt(
                            conn,
                            f"INSERT INTO public.{quoted} DEFAULT VALUES",
                            expect_denied=True,
                        )
                    )
                for ddl in (
                    "CREATE TABLE public.adr059_rogue (id integer)",
                    "ALTER TABLE public.analysis_outcome_feed ADD COLUMN rogue text",
                    "DROP TABLE public.analysis_outcome_feed",
                    "GRANT SELECT ON public.analysis_outcome_feed TO PUBLIC",
                    "CREATE SCHEMA adr059_rogue",
                ):
                    attempts.append(_attempt(conn, ddl, expect_denied=True))
            after = DB_TEST._snapshot(url, role)
            before_hash = _snapshot_hash(before)
            after_hash = _snapshot_hash(after)
            return {
                "adr": "ADR-059.2-DB",
                "postgresImage": "postgres:16-alpine",
                "database": url.rsplit("/", 1)[-1],
                "role": role,
                "roleAttributes": before["effective"]["attributes"],
                "schemaPrivileges": before["effective"]["schema"],
                "databasePrivileges": before["effective"]["database"],
                "tablePrivileges": before["effective"]["tables"],
                "researchSelects": selects,
                "attempts": attempts,
                "allAttemptsDenied": all(
                    item["outcome"] == "denied" for item in attempts
                ),
                "snapshotBeforeSha256": before_hash,
                "snapshotAfterSha256": after_hash,
                "snapshotUnchanged": before == after and before_hash == after_hash,
                "snapshotTables": {name: {"count": row[0], "md5": row[1]} for name, row in before["rows"].items()},
                "alembicRevision": [row[0] for row in before["revision"]],
                "roleSqlPath": "packages/py/infrastructure/scripts/adr059_2_research_role.sql",
                "roleSqlSha256": hashlib.sha256(ROLE_SQL_PATH.read_bytes()).hexdigest(),
            }
        finally:
            ROLE_SCRIPT.drop_research_role(url, role)


if __name__ == "__main__":
    print(json.dumps(collect(), indent=2, ensure_ascii=False, default=str))

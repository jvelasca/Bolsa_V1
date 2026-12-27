"""ADR-059.2-DB — aislamiento del ledger vivo por permisos efectivos PostgreSQL.

Certifica contra PostgreSQL real (base scratch):

1. El rol de investigación puede leer solo las cinco tablas de investigación y
   no puede leer ni escribir el ledger vivo.
2. Las escrituras reales (INSERT/UPDATE/DELETE/TRUNCATE) sobre el ledger vivo,
   la escritura en tablas de investigación, DDL y GRANT son rechazadas por
   PostgreSQL con ``InsufficientPrivilege``.
3. El estado completo de datos, esquema, permisos y atributos del rol permanece
   idéntico antes y después de los intentos negativos.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from _profile_pg_helpers import admin_url, require_or_skip, scratch_database

from bolsa_infrastructure.database.migrations import migrate_to

_REQUIRED_ENV = "ADR059_2_DB_PG_REQUIRED"
_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts/adr059_2_research_role.py"


def _load_role_script() -> Any:
    spec = importlib.util.spec_from_file_location("adr059_2_research_role", _SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_ROLE_SCRIPT = _load_role_script()
RESEARCH_TABLES: tuple[str, ...] = tuple(_ROLE_SCRIPT.RESEARCH_TABLES)
LIVE_TABLES: tuple[str, ...] = (
    "analysis_outcome_feed",
    "instrument_technical_analyses",
    "analysis_improvement_proposals",
    "ledger_entries",
    "analysis_engine_profile",
    "analysis_engine_profile_versions",
)

@pytest.fixture(scope="module", autouse=True)
def _require_admin_capabilities() -> None:
    try:
        with psycopg.connect(admin_url(), autocommit=True) as conn:
            row = conn.execute(
                "SELECT (rolcreatedb OR rolsuper), (rolcreaterole OR rolsuper) "
                "FROM pg_roles WHERE rolname = current_user"
            ).fetchone()
        if not row or not (row[0] and row[1]):
            raise RuntimeError(
                "el usuario de BD necesita rolcreatedb y rolcreaterole (o superuser)"
            )
    except Exception as exc:  # noqa: BLE001
        require_or_skip(
            exc,
            required_env=_REQUIRED_ENV,
            what="rol PostgreSQL de solo lectura ADR-059.2-DB sobre BD scratch",
        )


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _seed_live_ledger(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO instruments "
            "(id, symbol, yahoo_symbol, name, exchange, country, currency, type, "
            " is_active, created_at, updated_at) "
            "VALUES ('adr059_inst', 'ADR59', 'ADR59.SIM', 'ADR059 Test', 'SIM', 'ES', "
            " 'EUR', 'stock', true, now(), now())"
        )
        conn.execute(
            "INSERT INTO investment_accounts "
            "(id, user_id, name, type, status, currency, base_currency, initial_deposit, "
            " leverage, is_default, created_at, updated_at) "
            "VALUES ('adr059_acc', NULL, 'ADR059 account', 'simulated', 'active', 'EUR', "
            " 'EUR', 0, 1, false, now(), now())"
        )
        conn.execute(
            "INSERT INTO instrument_technical_analyses "
            "(id, instrument_id, timeframe, as_of_bar_date, engine_version, publication, "
            " status, outcome, news, created_at, updated_at) "
            "VALUES ('adr059_card', 'adr059_inst', '1d', DATE '2026-12-01', "
            " 'analysis_engine_v2', '{}'::jsonb, 'in_progress', NULL, NULL, now(), now())"
        )
        conn.execute(
            "INSERT INTO analysis_outcome_feed "
            "(id, card_id, instrument_id, timeframe, as_of_bar_date, engine_version, "
            " status, identity_key, resolved_bar_date, snapshot, fed_at, updated_at) "
            "VALUES ('adr059_feed', 'adr059_card', 'adr059_inst', '1d', DATE '2026-12-01', "
            " 'analysis_engine_v2', 'in_progress', 'adr059-key', NULL, '{}'::jsonb, "
            " now(), now())"
        )
        conn.execute(
            "INSERT INTO analysis_improvement_proposals "
            "(id, instrument_id, status, payload, created_at, decided_at) "
            "VALUES ('adr059_prop', 'adr059_inst', 'awaiting_ack', '{}'::jsonb, "
            " now(), NULL)"
        )
        conn.execute(
            "INSERT INTO ledger_entries "
            "(id, account_id, portfolio_id, type, amount, currency, balance_after, "
            " instrument_id, quantity, price, reference_type, reference_id, "
            " strategy_version_id, description, executed_at, created_at) "
            "VALUES ('adr059_ledger', 'adr059_acc', NULL, 'deposit', 1000, 'EUR', 1000, "
            " NULL, NULL, NULL, NULL, NULL, NULL, 'seed', now(), now())"
        )


def _expect_insufficient(conn: psycopg.Connection[Any], sql: str) -> None:
    try:
        conn.execute(sql)
    except psycopg.errors.InsufficientPrivilege:
        conn.rollback()
        return
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        raise AssertionError(
            f"Se esperaba InsufficientPrivilege para {sql!r}, llegó {type(exc).__name__}: {exc}"
        ) from exc
    conn.rollback()
    raise AssertionError(f"PostgreSQL permitió una operación no autorizada: {sql!r}")


def _effective_privileges(url: str, role: str) -> dict[str, Any]:
    with psycopg.connect(url, autocommit=True) as conn:
        rows = conn.execute(
            "SELECT table_name, "
            " has_table_privilege(%s::name, format('public.%%I', table_name), 'SELECT'), "
            " has_table_privilege(%s::name, format('public.%%I', table_name), 'INSERT'), "
            " has_table_privilege(%s::name, format('public.%%I', table_name), 'UPDATE'), "
            " has_table_privilege(%s::name, format('public.%%I', table_name), 'DELETE'), "
            " has_table_privilege(%s::name, format('public.%%I', table_name), 'TRUNCATE'), "
            " has_table_privilege(%s::name, format('public.%%I', table_name), 'REFERENCES'), "
            " has_table_privilege(%s::name, format('public.%%I', table_name), 'TRIGGER') "
            "FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' "
            "ORDER BY table_name",
            (role, role, role, role, role, role, role),
        ).fetchall()
        schema = conn.execute(
            "SELECT has_schema_privilege(%s::name, 'public', 'USAGE'), "
            " has_schema_privilege(%s::name, 'public', 'CREATE')",
            (role, role),
        ).fetchone()
        database = conn.execute(
            "SELECT has_database_privilege(%s::name, current_database(), 'CONNECT'), "
            " has_database_privilege(%s::name, current_database(), 'CREATE'), "
            " has_database_privilege(%s::name, current_database(), 'TEMPORARY')",
            (role, role, role),
        ).fetchone()
        attrs = conn.execute(
            "SELECT rolsuper, rolcreatedb, rolcreaterole, rolinherit, "
            " rolreplication, rolbypassrls, rolcanlogin "
            "FROM pg_roles WHERE rolname = %s",
            (role,),
        ).fetchone()
    return {
        "tables": {
            str(row[0]): {
                "SELECT": bool(row[1]),
                "INSERT": bool(row[2]),
                "UPDATE": bool(row[3]),
                "DELETE": bool(row[4]),
                "TRUNCATE": bool(row[5]),
                "REFERENCES": bool(row[6]),
                "TRIGGER": bool(row[7]),
            }
            for row in rows
        },
        "schema": {"USAGE": bool(schema[0]), "CREATE": bool(schema[1])},
        "database": {
            "CONNECT": bool(database[0]),
            "CREATE": bool(database[1]),
            "TEMPORARY": bool(database[2]),
        },
        "attributes": {
            "rolsuper": bool(attrs[0]),
            "rolcreatedb": bool(attrs[1]),
            "rolcreaterole": bool(attrs[2]),
            "rolinherit": bool(attrs[3]),
            "rolreplication": bool(attrs[4]),
            "rolbypassrls": bool(attrs[5]),
            "rolcanlogin": bool(attrs[6]),
        },
    }


def _snapshot(url: str, role: str) -> dict[str, Any]:
    with psycopg.connect(url, autocommit=True) as conn:
        revision = conn.execute(
            "SELECT version_num FROM alembic_version ORDER BY version_num"
        ).fetchall()
        tables = [
            str(row[0])
            for row in conn.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' "
                "ORDER BY table_name"
            ).fetchall()
        ]
        columns = conn.execute(
            "SELECT table_name, column_name, data_type, is_nullable, column_default "
            "FROM information_schema.columns WHERE table_schema = 'public' "
            "ORDER BY table_name, ordinal_position"
        ).fetchall()
        owners = conn.execute(
            "SELECT c.relname, pg_get_userbyid(c.relowner) "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind = 'r' ORDER BY c.relname"
        ).fetchall()
        rows: dict[str, tuple[int, str]] = {}
        for table in tables:
            quoted = _quote_ident(table)
            count, digest = conn.execute(
                f"SELECT count(*), md5(coalesce(string_agg(t::text, E'\\n' "
                f"ORDER BY t::text), '')) FROM public.{quoted} t"
            ).fetchone()
            rows[table] = (int(count), str(digest))
        grants = conn.execute(
            "SELECT table_name, privilege_type, is_grantable "
            "FROM information_schema.role_table_grants WHERE grantee = %s "
            "ORDER BY table_name, privilege_type",
            (role,),
        ).fetchall()
    return {
        "revision": revision,
        "tables": tables,
        "columns": columns,
        "owners": owners,
        "rows": rows,
        "grants": grants,
        "effective": _effective_privileges(url, role),
    }


def test_role_has_only_research_select_and_writes_are_rejected_without_state_change() -> None:
    with scratch_database("bolsa_adr059_db") as url:
        migrate_to("head", database_url=url)
        _seed_live_ledger(url)
        role = f"bolsa_research_ro_{uuid4().hex[:10]}"
        password = f"pw_{uuid4().hex}"
        _ROLE_SCRIPT.provision_research_readonly_role(
            url,
            role,
            password=password,
        )
        try:
            role_url = _ROLE_SCRIPT.role_database_url(url, role, password)
            before = _snapshot(url, role)
            privileges = before["effective"]

            assert privileges["attributes"] == {
                "rolsuper": False,
                "rolcreatedb": False,
                "rolcreaterole": False,
                "rolinherit": False,
                "rolreplication": False,
                "rolbypassrls": False,
                "rolcanlogin": True,
            }
            assert privileges["schema"] == {"USAGE": True, "CREATE": False}
            assert privileges["database"]["CONNECT"] is True
            assert privileges["database"]["CREATE"] is False
            assert set(RESEARCH_TABLES) <= set(privileges["tables"])
            assert set(LIVE_TABLES) <= set(privileges["tables"])
            for table in RESEARCH_TABLES:
                assert privileges["tables"][table]["SELECT"] is True
                for denied in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER"):
                    assert privileges["tables"][table][denied] is False, (table, denied)
            for table, table_privs in privileges["tables"].items():
                if table in RESEARCH_TABLES:
                    continue
                for denied, allowed in table_privs.items():
                    assert allowed is False, (table, denied)

            with psycopg.connect(role_url) as conn:
                for table in RESEARCH_TABLES:
                    count = conn.execute(
                        f"SELECT count(*) FROM public.{_quote_ident(table)}"
                    ).fetchone()
                    assert count is not None and int(count[0]) >= 0
                conn.rollback()

                for table in LIVE_TABLES:
                    with pytest.raises(psycopg.errors.InsufficientPrivilege):
                        conn.execute(f"SELECT count(*) FROM public.{_quote_ident(table)}")
                    conn.rollback()

                update_columns = {
                    "analysis_outcome_feed": "status",
                    "instrument_technical_analyses": "status",
                    "analysis_improvement_proposals": "status",
                    "ledger_entries": "description",
                    "analysis_engine_profile": "updated_at",
                    "analysis_engine_profile_versions": "activation_reason",
                }
                for table in LIVE_TABLES:
                    quoted = _quote_ident(table)
                    column = update_columns[table]
                    _expect_insufficient(conn, f"INSERT INTO public.{quoted} DEFAULT VALUES")
                    _expect_insufficient(
                        conn,
                        f"UPDATE public.{quoted} SET {column} = {column} WHERE false",
                    )
                    _expect_insufficient(conn, f"DELETE FROM public.{quoted} WHERE false")
                    _expect_insufficient(conn, f"TRUNCATE TABLE public.{quoted}")

                research_columns = {
                    "analysis_replay_corpora": "corpus_id",
                    "analysis_learning_hypotheses": "family",
                    "analysis_learning_experiments": "status",
                    "analysis_learning_segment_results": "segment_key",
                    "analysis_holdout_accesses": "reason",
                }
                for table in RESEARCH_TABLES:
                    quoted = _quote_ident(table)
                    column = research_columns[table]
                    _expect_insufficient(conn, f"INSERT INTO public.{quoted} DEFAULT VALUES")
                    _expect_insufficient(
                        conn,
                        f"UPDATE public.{quoted} SET {column} = {column} WHERE false",
                    )
                    _expect_insufficient(conn, f"DELETE FROM public.{quoted} WHERE false")
                    _expect_insufficient(conn, f"TRUNCATE TABLE public.{quoted}")

                _expect_insufficient(
                    conn,
                    "CREATE TABLE public.adr059_rogue (id integer)",
                )
                _expect_insufficient(
                    conn,
                    "ALTER TABLE public.analysis_outcome_feed ADD COLUMN rogue text",
                )
                _expect_insufficient(conn, "DROP TABLE public.analysis_outcome_feed")
                _expect_insufficient(
                    conn,
                    "GRANT SELECT ON public.analysis_outcome_feed TO PUBLIC",
                )
                _expect_insufficient(conn, "CREATE SCHEMA adr059_rogue")

            after = _snapshot(url, role)
            assert after == before
        finally:
            _ROLE_SCRIPT.drop_research_role(url, role)

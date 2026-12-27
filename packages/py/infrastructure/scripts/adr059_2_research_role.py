"""Aprovisionador del rol PostgreSQL de solo lectura ADR-059.2-DB.

Aplica ``adr059_2_research_role.sql`` sobre una base migrada: crea un rol LOGIN
sin privilegios elevados, sin DDL y con ``SELECT`` únicamente sobre las cinco
tablas de investigación. No toca configuraciones declarativas del motor: los
permisos efectivos se verifican con conexión real contra PostgreSQL.

Uso manual:
    python adr059_2_research_role.py --database-url postgresql://... \
        --role bolsa_research_ro --password '...'
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

import psycopg
from psycopg import sql as psql

SQL_PATH = Path(__file__).with_name("adr059_2_research_role.sql")
ROLE_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,50}$")
RESEARCH_TABLES: tuple[str, ...] = (
    "analysis_replay_corpora",
    "analysis_learning_hypotheses",
    "analysis_learning_experiments",
    "analysis_learning_segment_results",
    "analysis_holdout_accesses",
)


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _validated_role(role_name: str) -> str:
    if not ROLE_NAME_RE.match(role_name):
        raise ValueError(
            "Nombre de rol inválido: usa minúsculas, empieza por letra y solo [a-z0-9_]."
        )
    return role_name


def _sync_url(url: str) -> str:
    return re.sub(r"^postgresql(\+psycopg)?://", "postgresql://", url.strip())


def _sql_statements(sql: str) -> list[str]:
    lines: list[str] = []
    for line in sql.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        lines.append(line)
    body = "\n".join(lines)
    return [stmt.strip() for stmt in body.split(";") if stmt.strip()]


def render_role_sql(
    *,
    role_name: str,
    database_name: str,
    sql_path: Path | None = None,
) -> str:
    """Renderiza el SQL versionado con identificadores escapados."""
    role = _validated_role(role_name)
    if not database_name or "\x00" in database_name:
        raise ValueError("Nombre de base de datos inválido.")
    template = (sql_path or SQL_PATH).read_text(encoding="utf-8")
    return (
        template.replace("__ROLE_NAME__", _quote_ident(role))
        .replace("__DB_NAME__", _quote_ident(database_name))
    )


def provision_research_readonly_role(
    database_url: str,
    role_name: str,
    *,
    password: str,
    sql_path: Path | None = None,
) -> None:
    """Crea y aprovisiona el rol de solo lectura en la base indicada."""
    role = _validated_role(role_name)
    if not password:
        raise ValueError("El rol de investigación requiere password para LOGIN.")
    url = _sync_url(database_url)
    with psycopg.connect(url, autocommit=True) as conn:
        database_name = str(
            conn.execute("SELECT current_database()").fetchone()[0]
        )
        sql = render_role_sql(
            role_name=role,
            database_name=database_name,
            sql_path=sql_path,
        )
        for statement in _sql_statements(sql):
            conn.execute(statement)
        conn.execute(
            psql.SQL("ALTER ROLE {} PASSWORD {}").format(
                psql.Identifier(role),
                psql.Literal(password),
            )
        )


def drop_research_role(database_url: str, role_name: str) -> None:
    """Revoca privilegios del rol en esta base y lo elimina del clúster."""
    role = _validated_role(role_name)
    url = _sync_url(database_url)
    with psycopg.connect(url, autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = %s",
            (role,),
        ).fetchone()
        if exists is None:
            return
        conn.execute(f"DROP OWNED BY {_quote_ident(role)}")
        conn.execute(f"DROP ROLE {_quote_ident(role)}")


def role_database_url(database_url: str, role_name: str, password: str) -> str:
    """URL de conexión con el rol de solo lectura sobre la misma base."""
    role = _validated_role(role_name)
    parts = urlsplit(_sync_url(database_url))
    netloc = f"{quote(role, safe='')}:{quote(password, safe='')}@{parts.hostname}"
    if parts.port:
        netloc += f":{parts.port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--role", default="bolsa_research_ro")
    parser.add_argument("--password", required=True)
    parser.add_argument("--drop", action="store_true")
    args = parser.parse_args(argv)
    if args.drop:
        drop_research_role(args.database_url, args.role)
    else:
        provision_research_readonly_role(
            args.database_url,
            args.role,
            password=args.password,
        )
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI manual
    sys.exit(main())

"""083 — idempotencia del diario DÍA-D sobre PostgreSQL real (BD scratch).

Certifica:
1. La 083 deduplica asientos previos por ``(run_id, action)`` conservando el más
   antiguo y crea la restricción única que rechaza duplicados.
2. Un rollback transaccional deja cero asientos del diario (no hay persistencia
   parcial si el run no confirma).
3. La 082 falla cerrado si encuentra una tabla preexistente incompleta.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from _profile_pg_helpers import (
    admin_url,
    current_revision,
    require_or_skip,
    scratch_database,
)

from bolsa_infrastructure.database.migrations import (
    alembic_head,
    migrate_to,
)

_REQUIRED_ENV = "DIA_D_FEEDBACK_PG_REQUIRED"
_TABLE = "dia_d_study_feedback_journal"
_UNIQUE = "uq_dia_d_study_feedback_journal_run_action"


@pytest.fixture(scope="module", autouse=True)
def _require_scratch_database() -> None:
    try:
        with psycopg.connect(admin_url(), autocommit=True) as conn:
            row = conn.execute(
                "SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user"
            ).fetchone()
        if not row or not row[0]:
            raise RuntimeError("el usuario de BD no puede crear bases scratch (rolcreatedb)")
    except Exception as exc:  # noqa: BLE001
        require_or_skip(
            exc,
            required_env=_REQUIRED_ENV,
            what="migración 083 del diario DÍA-D sobre BD scratch",
        )


def _seed_account(url: str) -> str:
    account_id = f"acc-083-{uuid4().hex[:10]}"
    now = datetime.now(UTC)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO investment_accounts (id, name, type, status, currency,"
            " base_currency, initial_deposit, leverage, is_default, created_at,"
            " updated_at) VALUES (%s, 'Test 083', 'simulated', 'active', 'EUR',"
            " 'EUR', 100000, 1, false, %s, %s)",
            (account_id, now, now),
        )
    return account_id


def _seed_journal_row(
    url: str,
    *,
    row_id: str,
    account_id: str,
    run_id: str,
    action: str,
    created_at: datetime,
) -> None:
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            f"INSERT INTO {_TABLE} (id, account_id, run_id, instrument_id, symbol,"  # noqa: S608
            " experiment, action, why, payload, created_at) VALUES"
            " (%s, %s, %s, 'inst-1', 'SAN', 'counterfactual', %s, 'test',"
            " '{}'::jsonb, %s)",
            (row_id, account_id, run_id, action, created_at),
        )


def _constraint_exists(url: str) -> bool:
    with psycopg.connect(url, autocommit=True) as conn:
        row = conn.execute(
            "SELECT 1 FROM pg_constraint WHERE conname = %s",
            (_UNIQUE,),
        ).fetchone()
    return row is not None


def test_083_dedupes_and_enforces_unique_run_action() -> None:
    with scratch_database("bolsa_083_uniq") as url:
        migrate_to("082_dd_study_fb_journal", database_url=url)
        account_id = _seed_account(url)
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(
                f"ALTER TABLE {_TABLE} DROP CONSTRAINT IF EXISTS {_UNIQUE}"  # noqa: S608
            )
        now = datetime.now(UTC)
        _seed_journal_row(
            url,
            row_id="j-old",
            account_id=account_id,
            run_id="run-dup",
            action="enqueue_relab",
            created_at=now - timedelta(minutes=5),
        )
        _seed_journal_row(
            url,
            row_id="j-new",
            account_id=account_id,
            run_id="run-dup",
            action="enqueue_relab",
            created_at=now,
        )
        _seed_journal_row(
            url,
            row_id="j-other",
            account_id=account_id,
            run_id="run-dup",
            action="freeze_buys",
            created_at=now,
        )

        migrate_to("head", database_url=url)

        assert current_revision(url) == alembic_head()
        assert _constraint_exists(url)
        with psycopg.connect(url, autocommit=True) as conn:
            rows = conn.execute(
                f"SELECT id, action FROM {_TABLE} WHERE run_id = 'run-dup' "  # noqa: S608
                "ORDER BY id"
            ).fetchall()
        assert rows == [("j-old", "enqueue_relab"), ("j-other", "freeze_buys")]

        with pytest.raises(psycopg.errors.UniqueViolation):
            _seed_journal_row(
                url,
                row_id="j-third",
                account_id=account_id,
                run_id="run-dup",
                action="enqueue_relab",
                created_at=now,
            )


def test_083_transactional_rollback_leaves_no_journal_rows() -> None:
    with scratch_database("bolsa_083_rollback") as url:
        migrate_to("head", database_url=url)
        account_id = _seed_account(url)
        now = datetime.now(UTC)
        with psycopg.connect(url, autocommit=False) as conn:
            conn.execute(
                f"INSERT INTO {_TABLE} (id, account_id, run_id, instrument_id,"  # noqa: S608
                " symbol, experiment, action, why, payload, created_at) VALUES"
                " ('j-rollback', %s, 'run-rollback', 'inst-1', 'SAN',"
                " 'counterfactual', 'enqueue_relab', 'test', '{}'::jsonb, %s)",
                (account_id, now),
            )
            conn.rollback()
        with psycopg.connect(url, autocommit=True) as conn:
            count = conn.execute(
                f"SELECT count(*) FROM {_TABLE} WHERE run_id = 'run-rollback'"  # noqa: S608
            ).fetchone()
        assert count is not None and int(count[0]) == 0


def test_082_existing_incomplete_table_fails_closed() -> None:
    with scratch_database("bolsa_082_partial") as url:
        migrate_to("081_a01_bindings_backfill", database_url=url)
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(f"DROP TABLE IF EXISTS {_TABLE} CASCADE")  # noqa: S608
            conn.execute(f"CREATE TABLE {_TABLE} (id text PRIMARY KEY)")  # noqa: S608
        with pytest.raises(Exception, match="incompleta"):
            migrate_to("082_dd_study_fb_journal", database_url=url)

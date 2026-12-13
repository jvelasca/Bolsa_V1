"""074 — tabla de runs async del Sim Walk (ADR-056 S3).

``dia_d_sim_runs``: cola propia (no reutiliza ``auto_ops_jobs``). Estados
``queued|running|completed|failed|cancelled``. Índice único parcial: una corrida
activa por cuenta. Cero escritura a política activa / libro durable.

Cadena: ``073_pap_policy_saved``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "074_dia_d_sim_runs"
down_revision = "073_pap_policy_saved"
branch_labels = None
depends_on = None

_TABLE = "dia_d_sim_runs"
_ACTIVE_KEY = "dia_d_sim_runs_active_account_key"


def _table_exists(bind: sa.engine.Connection) -> bool:
    sql = (
        "SELECT 1 FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_name = :t"
    )
    return bind.scalar(sa.text(sql), {"t": _TABLE}) is not None


def upgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind):
        return
    op.create_table(
        _TABLE,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("account_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "progress",
            postgresql.JSONB(),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "result",
            postgresql.JSONB(),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("input_hash", sa.String(), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "dia_d_sim_runs_account_created_idx",
        _TABLE,
        ["account_id", "created_at"],
    )
    op.create_index("dia_d_sim_runs_status_idx", _TABLE, ["status"])
    op.execute(
        f"CREATE UNIQUE INDEX {_ACTIVE_KEY} ON {_TABLE} "
        "(account_id) "
        "WHERE status IN ('queued', 'running')"
    )


def downgrade() -> None:
    bind = op.get_bind()
    if not _table_exists(bind):
        return
    op.execute(f"DROP INDEX IF EXISTS {_ACTIVE_KEY}")
    op.drop_index("dia_d_sim_runs_status_idx", table_name=_TABLE)
    op.drop_index("dia_d_sim_runs_account_created_idx", table_name=_TABLE)
    op.drop_table(_TABLE)

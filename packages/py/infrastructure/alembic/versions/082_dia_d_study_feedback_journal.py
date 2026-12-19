"""082 — diario durable de realimentación del viaje DÍA-D por valor.

Cada asiento registra qué cambió, cuándo, por qué, antes/después, ``run_id``
y experimento. Cadena: ``081_a01_bindings_backfill``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "082_dd_study_fb_journal"
down_revision = "081_a01_bindings_backfill"
branch_labels = None
depends_on = None

_TABLE = "dia_d_study_feedback_journal"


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
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("instrument_id", sa.String(), nullable=False),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("experiment", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("why", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["investment_accounts.id"],
            name="dia_d_study_feedback_journal_account_fkey",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_dia_d_study_feedback_journal_account_created",
        _TABLE,
        ["account_id", "created_at"],
    )
    op.create_index("ix_dia_d_study_feedback_journal_run", _TABLE, ["run_id"])


def downgrade() -> None:
    bind = op.get_bind()
    if not _table_exists(bind):
        return
    op.drop_index("ix_dia_d_study_feedback_journal_run", table_name=_TABLE)
    op.drop_index(
        "ix_dia_d_study_feedback_journal_account_created", table_name=_TABLE
    )
    op.drop_table(_TABLE)

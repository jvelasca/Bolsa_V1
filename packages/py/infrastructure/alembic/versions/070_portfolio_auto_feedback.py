"""070 — auditoría append-only del bucle de realimentación cartera AUTO.

``portfolio_auto_feedback_events``: una fila por acción tipada (relab, rotate,
reweight, buy_freeze, noop). Reconstruible; ``downgrade`` elimina la tabla.

Cadena: ``down_revision = "069_portfolio_auto_policy"``.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "070_portfolio_auto_feedback"
down_revision = "069_portfolio_auto_policy"
branch_labels = None
depends_on = None

_TABLE = "portfolio_auto_feedback_events"


def _table_exists(bind: sa.engine.Connection, table_name: str) -> bool:
    sql = (
        "SELECT 1 FROM information_schema.tables"
        " WHERE table_schema = 'public' AND table_name = :t"
    )
    return bind.scalar(sa.text(sql), {"t": table_name}) is not None


def upgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind, _TABLE):
        return
    op.create_table(
        _TABLE,
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("account_id", sa.String(), nullable=False),
        sa.Column("signal", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("applied", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("instrument_id", sa.String(), nullable=True),
        sa.Column("strategy_definition_id", sa.String(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="portfolio_auto_feedback_events_pkey"),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["investment_accounts.id"],
            name="portfolio_auto_feedback_events_account_fkey",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_portfolio_auto_feedback_events_account_created",
        _TABLE,
        ["account_id", "created_at"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind, _TABLE):
        op.drop_index(
            "ix_portfolio_auto_feedback_events_account_created", table_name=_TABLE
        )
        op.drop_table(_TABLE)

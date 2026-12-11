"""071 — snapshot compacto del estado de realimentación cartera AUTO.

Una fila por cuenta con el fold durable de ``buy_frozen`` / ``weights`` /
``pending_relab``. El log append-only ``070`` sigue siendo la auditoría; el
worker y la API leen este snapshot en el hot path (sin reconsultar 5k eventos).

``upgrade`` / ``downgrade`` idempotentes. Cadena: ``070_portfolio_auto_feedback``.

Revision id acortado a ``071_feedback_state`` (18 chars):
``alembic_version.version_num`` es ``varchar(32)`` (lección 050/054).
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "071_feedback_state"
down_revision = "070_portfolio_auto_feedback"
branch_labels = None
depends_on = None

_TABLE = "portfolio_auto_feedback_state"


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
        sa.Column("account_id", sa.String(), nullable=False),
        sa.Column("state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("folded_through_event_id", sa.String(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
        sa.PrimaryKeyConstraint("account_id", name="portfolio_auto_feedback_state_pkey"),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["investment_accounts.id"],
            name="portfolio_auto_feedback_state_account_fkey",
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind, _TABLE):
        op.drop_table(_TABLE)

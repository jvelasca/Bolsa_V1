"""073 — biblioteca de políticas AUTO guardadas (Fase 3 esqueleto).

Tabla ``portfolio_auto_policy_saved``: id + account_id + name + payload JSONB.
La política **activa** sigue en ``portfolio_auto_policy``.

Cadena: ``072_buy_notional_period_caps``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "073_pap_policy_saved"
down_revision = "072_buy_notional_period_caps"
branch_labels = None
depends_on = None

_TABLE = "portfolio_auto_policy_saved"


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
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actor", sa.String(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="portfolio_auto_policy_saved_pkey"),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["investment_accounts.id"],
            name="portfolio_auto_policy_saved_account_fkey",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_portfolio_auto_policy_saved_account_id",
        _TABLE,
        ["account_id"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    if not _table_exists(bind, _TABLE):
        return
    op.drop_index("ix_portfolio_auto_policy_saved_account_id", table_name=_TABLE)
    op.drop_table(_TABLE)

"""076 — estado durable de autonomía de la cartera AUTO (ADR-057 Fase 2).

``portfolio_auto_autonomy_state``: documento JSONB por cuenta con la última
actualización diaria de capital (``R_t``/``D_t``), checkpoints por tick,
reservas registradas de forma idempotente y motivo de bloqueo por
reconciliación. Las reservas vivas siguen viviendo en su libro durable; esta
tabla coordina recuperación e idempotencia sin duplicar órdenes.

Cadena: ``075_portfolio_auto_policy_v2``.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "076_pap_autonomy_state"
down_revision = "075_portfolio_auto_policy_v2"
branch_labels = None
depends_on = None

_TABLE = "portfolio_auto_autonomy_state"


def upgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table(_TABLE):
        return
    op.create_table(
        _TABLE,
        sa.Column(
            "account_id",
            sa.String(),
            sa.ForeignKey(
                "investment_accounts.id",
                ondelete="CASCADE",
                name="portfolio_auto_autonomy_state_account_fkey",
            ),
            primary_key=True,
        ),
        sa.Column(
            "payload",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table(_TABLE):
        op.drop_table(_TABLE)

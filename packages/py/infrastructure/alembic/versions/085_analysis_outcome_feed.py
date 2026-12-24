"""085 — ledger de alimentación de desenlaces ADR-059.1.

Una fila vigente por ficha. Realimentar el mismo snapshot no duplica.
No reescribe la publicación de ADR-058 ni cambia el perfil de umbrales.

Cadena: ``084_tech_analysis_cards``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "085_analysis_outcome_feed"
down_revision = "084_tech_analysis_cards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("analysis_outcome_feed"):
        return
    op.create_table(
        "analysis_outcome_feed",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "card_id",
            sa.String(),
            sa.ForeignKey("instrument_technical_analyses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "instrument_id",
            sa.String(),
            sa.ForeignKey("instruments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("timeframe", sa.String(), nullable=False),
        sa.Column("as_of_bar_date", sa.Date(), nullable=False),
        sa.Column("engine_version", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("identity_key", sa.String(), nullable=False),
        sa.Column("resolved_bar_date", sa.Date(), nullable=True),
        sa.Column("snapshot", postgresql.JSONB(), nullable=False),
        sa.Column(
            "fed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("card_id", name="analysis_outcome_feed_card_id_key"),
    )
    op.create_index(
        "analysis_outcome_feed_instrument_tf_asof_idx",
        "analysis_outcome_feed",
        ["instrument_id", "timeframe", "as_of_bar_date"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("analysis_outcome_feed"):
        return
    op.drop_index(
        "analysis_outcome_feed_instrument_tf_asof_idx",
        table_name="analysis_outcome_feed",
    )
    op.drop_table("analysis_outcome_feed")

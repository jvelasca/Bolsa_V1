"""084 — fichas de análisis técnico, propuestas de mejora y perfil activo.

La publicación de la ficha es inmutable. El seguimiento solo actualiza estado,
desenlace y bloque de noticias. Las propuestas no cambian el perfil activo
hasta un ACK humano.

Cadena: ``083_dd_study_fb_uniq``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "084_tech_analysis_cards"
down_revision = "083_dd_study_fb_uniq"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("instrument_technical_analyses"):
        op.create_table(
            "instrument_technical_analyses",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "instrument_id",
                sa.String(),
                sa.ForeignKey("instruments.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("timeframe", sa.String(), nullable=False),
            sa.Column("as_of_bar_date", sa.Date(), nullable=False),
            sa.Column("engine_version", sa.String(), nullable=False),
            sa.Column("publication", postgresql.JSONB(), nullable=False),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("outcome", postgresql.JSONB(), nullable=True),
            sa.Column("news", postgresql.JSONB(), nullable=True),
            sa.Column(
                "created_at",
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
        )
        op.create_index(
            "instrument_technical_analyses_instrument_tf_created_idx",
            "instrument_technical_analyses",
            ["instrument_id", "timeframe", "created_at"],
        )
    if not inspector.has_table("analysis_improvement_proposals"):
        op.create_table(
            "analysis_improvement_proposals",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column(
                "instrument_id",
                sa.String(),
                sa.ForeignKey("instruments.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("payload", postgresql.JSONB(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        )
    if not inspector.has_table("analysis_engine_profile"):
        op.create_table(
            "analysis_engine_profile",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("bullish_min_pct", sa.Float(), nullable=False),
            sa.Column("bearish_max_pct", sa.Float(), nullable=False),
            sa.Column("previous", postgresql.JSONB(), nullable=True),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("analysis_engine_profile"):
        op.drop_table("analysis_engine_profile")
    if inspector.has_table("analysis_improvement_proposals"):
        op.drop_table("analysis_improvement_proposals")
    if inspector.has_table("instrument_technical_analyses"):
        op.drop_index(
            "instrument_technical_analyses_instrument_tf_created_idx",
            table_name="instrument_technical_analyses",
        )
        op.drop_table("instrument_technical_analyses")

"""077 — observaciones fechadas de sector por instrumento (PIT Sim Walk).

``instrument_sector_observations``: fuente point-in-time del sector usado al
congelar bindings del Sim Walk. El worker resuelve la observación más reciente
con ``as_of <= t0`` y falla cerrado si falta; nunca sustituye por el sector
actual del catálogo.

Cadena: ``076_pap_autonomy_state``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "077_instrument_sector_obs"
down_revision = "076_pap_autonomy_state"
branch_labels = None
depends_on = None

_TABLE = "instrument_sector_observations"
_UNIQUE = "instrument_sector_observations_instrument_as_of_key"
_INDEX = "instrument_sector_observations_instrument_as_of_idx"


def upgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table(_TABLE):
        return
    op.create_table(
        _TABLE,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "instrument_id",
            sa.String(),
            sa.ForeignKey(
                "instruments.id",
                ondelete="CASCADE",
                name="instrument_sector_observations_instrument_fkey",
            ),
            nullable=False,
        ),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("sector", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "instrument_id",
            "as_of",
            name=_UNIQUE,
        ),
    )
    op.create_index(_INDEX, _TABLE, ["instrument_id", "as_of"])


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(_TABLE):
        return
    op.drop_index(_INDEX, table_name=_TABLE)
    op.drop_table(_TABLE)

"""078 — procedencia verificable de observaciones de sector PIT.

Añade ``source_reference``, ``source_version`` y ``retrieved_at`` a
``instrument_sector_observations``. La tabla creada en ``077`` no tiene escritor
en código; si existiera alguna fila sin procedencia demostrable el upgrade debe
fallar cerrado en vez de inventar metadatos.

Cadena: ``077_instrument_sector_obs``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "078_sector_obs_provenance"
down_revision = "077_instrument_sector_obs"
branch_labels = None
depends_on = None

_TABLE = "instrument_sector_observations"
_COLUMNS = ("source_reference", "source_version", "retrieved_at")


def upgrade() -> None:
    bind = op.get_bind()
    existing_columns = {
        column["name"] for column in sa.inspect(bind).get_columns(_TABLE)
    }
    for column in _COLUMNS:
        if column in existing_columns:
            continue
        if column == "retrieved_at":
            op.add_column(
                _TABLE,
                sa.Column(column, sa.DateTime(timezone=True), nullable=False),
            )
        else:
            op.add_column(_TABLE, sa.Column(column, sa.String(), nullable=False))


def downgrade() -> None:
    bind = op.get_bind()
    existing_columns = {
        column["name"] for column in sa.inspect(bind).get_columns(_TABLE)
    }
    for column in reversed(_COLUMNS):
        if column not in existing_columns:
            continue
        op.drop_column(_TABLE, column)

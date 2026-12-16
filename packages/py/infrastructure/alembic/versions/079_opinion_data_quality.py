"""079 — contrato de calidad versionado en dictámenes diarios (A-09 / F3).

Añade ``data_quality`` (JSONB nullable) a ``instrument_daily_opinions``. Las filas
históricas quedan ``NULL``: la ausencia de contrato no se rellena con valores
inventados y el borde HTTP la publica como contrato de ausencia explícito fail-closed.

Cadena: ``078_sector_obs_provenance``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "079_opinion_data_quality"
down_revision = "078_sector_obs_provenance"
branch_labels = None
depends_on = None

_TABLE = "instrument_daily_opinions"
_COLUMN = "data_quality"


def _existing_columns() -> set[str]:
    bind = op.get_bind()
    return {column["name"] for column in sa.inspect(bind).get_columns(_TABLE)}


def upgrade() -> None:
    if _COLUMN in _existing_columns():
        return
    op.add_column(
        _TABLE,
        sa.Column(_COLUMN, postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    if _COLUMN not in _existing_columns():
        return
    op.drop_column(_TABLE, _COLUMN)

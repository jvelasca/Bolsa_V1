"""081 — backfill de bindings evidencia→instrumento para la auditoría A-01.

Tras ``080_auto_evidence_bindings`` la capa ``bindings`` ya es durable, pero una
base existente arranca con la tabla vacía. Esta migración rellena, de forma
idempotente, un binding por cada evidencia histórica de ``research_evidence``
apuntando a su mismo ``instrument_id`` (FK a ``instruments.id``). Las filas ya
presentes no se tocan gracias a la restricción única
``(instrument_id, evidence_id)``.

``downgrade`` elimina únicamente las filas creadas por este backfill
(``source='a01_backfill_081'``).

Cadena: ``080_auto_evidence_bindings``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "081_a01_bindings_backfill"
down_revision = "080_auto_evidence_bindings"
branch_labels = None
depends_on = None

_TABLE = "auto_evidence_bindings"
_EVIDENCE_TABLE = "research_evidence"
_BACKFILL_SOURCE = "a01_backfill_081"
_BACKFILL_PREFIX = "a01-backfill-"


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(_TABLE):
        return
    bind.execute(
        sa.text(
            f"""
            INSERT INTO {_TABLE} (
                binding_id,
                instrument_id,
                evidence_id,
                strategy_definition_id,
                source,
                created_at
            )
            SELECT
                :prefix || id,
                instrument_id,
                id,
                NULL,
                :source,
                created_at
            FROM {_EVIDENCE_TABLE}
            ON CONFLICT (instrument_id, evidence_id) DO NOTHING
            """  # noqa: S608 - nombres de tabla constantes internos
        ),
        {"prefix": _BACKFILL_PREFIX, "source": _BACKFILL_SOURCE},
    )


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(_TABLE):
        return
    bind.execute(
        sa.text(f"DELETE FROM {_TABLE} WHERE source = :source"),  # noqa: S608
        {"source": _BACKFILL_SOURCE},
    )

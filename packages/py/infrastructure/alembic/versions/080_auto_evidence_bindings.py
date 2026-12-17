"""080 — bindings durables evidencia→instrumento para la auditoría A-01.

Crea ``auto_evidence_bindings``: fuente durable de la capa ``bindings`` de
``auto_identity_audit.py``. Cada fila ata un instrumento canónico
(``instrument_id`` → ``instruments.id``) con la evidencia que lo respalda
(``evidence_id`` → ``research_evidence.id``) y conserva trazabilidad mínima
(``strategy_definition_id`` opcional, ``source`` y ``created_at``).

Sin backfill: una base existente arranca con la tabla vacía; la auditoría la
declara ``measured`` solo si la tabla es legible y falla cerrada si falta.

Cadena: ``079_opinion_data_quality``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "080_auto_evidence_bindings"
down_revision = "079_opinion_data_quality"
branch_labels = None
depends_on = None

_TABLE = "auto_evidence_bindings"
_UNIQUE = "auto_evidence_bindings_instrument_evidence_key"
_EVIDENCE_INDEX = "auto_evidence_bindings_evidence_idx"
_INSTRUMENT_FK = "auto_evidence_bindings_instrument_fkey"
_EVIDENCE_FK = "auto_evidence_bindings_evidence_fkey"


def upgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table(_TABLE):
        return
    op.create_table(
        _TABLE,
        sa.Column("binding_id", sa.String(), primary_key=True, nullable=False),
        sa.Column("instrument_id", sa.String(), nullable=False),
        sa.Column("evidence_id", sa.String(), nullable=False),
        sa.Column("strategy_definition_id", sa.String(), nullable=True),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            name=_INSTRUMENT_FK,
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["research_evidence.id"],
            name=_EVIDENCE_FK,
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("instrument_id", "evidence_id", name=_UNIQUE),
    )
    op.create_index(_EVIDENCE_INDEX, _TABLE, ["evidence_id"])


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(_TABLE):
        return
    op.drop_index(_EVIDENCE_INDEX, table_name=_TABLE)
    op.drop_table(_TABLE)

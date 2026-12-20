"""083 — idempotencia del diario DÍA-D por ``(run_id, action)``.

Deduplica asientos existentes (conservando el más antiguo por run/acción) y
crea la restricción única que impide aplicar dos veces la misma señal.
Cadena: ``082_dd_study_fb_journal``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "083_dd_study_fb_uniq"
down_revision = "082_dd_study_fb_journal"
branch_labels = None
depends_on = None

_TABLE = "dia_d_study_feedback_journal"
_UNIQUE = "uq_dia_d_study_feedback_journal_run_action"


def _constraint_exists(bind: sa.engine.Connection) -> bool:
    sql = (
        "SELECT 1 FROM pg_constraint "
        "WHERE conname = :name AND conrelid = 'dia_d_study_feedback_journal'::regclass"
    )
    return bind.scalar(sa.text(sql), {"name": _UNIQUE}) is not None


def upgrade() -> None:
    bind = op.get_bind()
    # Conserva el asiento más antiguo de cada (run_id, action).
    bind.execute(
        sa.text(
            "DELETE FROM dia_d_study_feedback_journal a "
            "USING dia_d_study_feedback_journal b "
            "WHERE a.run_id = b.run_id AND a.action = b.action "
            "AND (a.created_at > b.created_at "
            "OR (a.created_at = b.created_at AND a.id > b.id))"
        )
    )
    if not _constraint_exists(bind):
        op.create_unique_constraint(
            _UNIQUE,
            _TABLE,
            ["run_id", "action"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    if _constraint_exists(bind):
        op.drop_constraint(_UNIQUE, _TABLE, type_="unique")

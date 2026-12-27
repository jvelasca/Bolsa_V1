"""088 — eventos append-only de rollback gobernado del perfil (ADR-059.2-RB).

Registra de forma inmutable qué versión promovida se revirtió, a qué versión
anterior se restauró, la relación de linaje, el hash de integridad de la
versión destino, el actor, el motivo y la fecha. No crea versiones nuevas ni
reescribe el historial de ``analysis_engine_profile_versions``.

Cadena: ``087_learning_experiments``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "088_profile_rollbacks"
down_revision = "087_learning_experiments"
branch_labels = None
depends_on = None

_TABLE = "analysis_profile_rollbacks"
_VERSIONS_TABLE = "analysis_engine_profile_versions"
_FROM_FK = "analysis_profile_rollbacks_from_version_id_fkey"
_TO_FK = "analysis_profile_rollbacks_to_version_id_fkey"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        op.create_table(
            _TABLE,
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("from_version_id", sa.String(), nullable=False),
            sa.Column("to_version_id", sa.String(), nullable=False),
            sa.Column("from_version_number", sa.Integer(), nullable=False),
            sa.Column("to_version_number", sa.Integer(), nullable=False),
            sa.Column(
                "relation",
                sa.String(),
                nullable=False,
                server_default="ancestor_restore",
            ),
            sa.Column("target_parameter_hash", sa.String(), nullable=False),
            sa.Column("actor", sa.String(), nullable=False),
            sa.Column("reason", sa.String(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.ForeignKeyConstraint(
                ["from_version_id"],
                [f"{_VERSIONS_TABLE}.id"],
                name=_FROM_FK,
                ondelete="RESTRICT",
            ),
            sa.ForeignKeyConstraint(
                ["to_version_id"],
                [f"{_VERSIONS_TABLE}.id"],
                name=_TO_FK,
                ondelete="RESTRICT",
            ),
            sa.CheckConstraint(
                "relation IN ('ancestor_restore')",
                name=f"{_TABLE}_relation_valid",
            ),
            sa.CheckConstraint(
                "to_version_number < from_version_number",
                name=f"{_TABLE}_restores_previous_version",
            ),
            sa.CheckConstraint(
                "length(trim(actor)) > 0",
                name=f"{_TABLE}_actor_not_blank",
            ),
            sa.CheckConstraint(
                "length(trim(reason)) > 0",
                name=f"{_TABLE}_reason_not_blank",
            ),
        )
        op.create_index(
            f"{_TABLE}_from_created_idx",
            _TABLE,
            ["from_version_id", "created_at"],
        )
        op.create_index(
            f"{_TABLE}_to_created_idx",
            _TABLE,
            ["to_version_id", "created_at"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table(_TABLE):
        op.drop_table(_TABLE)

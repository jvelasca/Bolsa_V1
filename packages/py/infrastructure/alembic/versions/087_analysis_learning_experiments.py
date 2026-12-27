"""087 — corpus replay, hipótesis, experimentos y accesos a hold-out (ADR-059.2).

Migración aditiva y aislada: las tablas de investigación no tienen claves
foráneas hacia el ledger vivo y nunca escriben publicaciones ni desenlaces
vivos. Añade campos de enlace de evaluación a las versiones inmutables del
perfil sin reescribir filas históricas.

Cadena: ``086_analysis_profile_versions``.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "087_learning_experiments"
down_revision = "086_analysis_profile_versions"
branch_labels = None
depends_on = None

_CORPORA = "analysis_replay_corpora"
_HYPOTHESES = "analysis_learning_hypotheses"
_EXPERIMENTS = "analysis_learning_experiments"
_SEGMENTS = "analysis_learning_segment_results"
_ACCESSES = "analysis_holdout_accesses"
_VERSIONS = "analysis_engine_profile_versions"

_PROFILE_COLUMNS: tuple[tuple[str, sa.types.TypeEngine[object] | None], ...] = (
    ("source_hypothesis_id", sa.String()),
    ("source_experiment_id", sa.String()),
    ("source_corpus_id", sa.String()),
    ("evaluation_snapshot", postgresql.JSONB()),
)


def _column_names(bind: sa.engine.Connection, table: str) -> set[str]:
    return {str(column["name"]) for column in sa.inspect(bind).get_columns(table)}


def _jsonb_default() -> sa.TextClause:
    return sa.text("'{}'::jsonb")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table(_CORPORA):
        op.create_table(
            _CORPORA,
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("corpus_id", sa.String(), nullable=False),
            sa.Column("corpus_version", sa.String(), nullable=False),
            sa.Column("corpus_kind", sa.String(), nullable=False, server_default="replay"),
            sa.Column("code_commit", sa.String(), nullable=False),
            sa.Column("bars_hash", sa.String(), nullable=False),
            sa.Column("calendar_hash", sa.String(), nullable=False),
            sa.Column("artifact_hash", sa.String(), nullable=False),
            sa.Column("baseline_profile", postgresql.JSONB(), nullable=False),
            sa.Column("payload", postgresql.JSONB(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.UniqueConstraint("corpus_id", name="analysis_replay_corpora_corpus_id_key"),
            sa.CheckConstraint(
                "corpus_kind IN ('replay')",
                name="analysis_replay_corpora_kind_replay_only",
            ),
        )
        op.create_index(
            "analysis_replay_corpora_kind_created_idx",
            _CORPORA,
            ["corpus_kind", "created_at"],
        )

    if not inspector.has_table(_HYPOTHESES):
        op.create_table(
            _HYPOTHESES,
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("hypothesis_id", sa.String(), nullable=False),
            sa.Column("corpus_id", sa.String(), nullable=False),
            sa.Column("family", sa.String(), nullable=False),
            sa.Column("preregistration_hash", sa.String(), nullable=False),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("protocol", postgresql.JSONB(), nullable=False),
            sa.Column("payload", postgresql.JSONB(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.UniqueConstraint(
                "hypothesis_id",
                name="analysis_learning_hypotheses_hypothesis_id_key",
            ),
        )
        op.create_index(
            "analysis_learning_hypotheses_corpus_family_idx",
            _HYPOTHESES,
            ["corpus_id", "family"],
        )

    if not inspector.has_table(_EXPERIMENTS):
        op.create_table(
            _EXPERIMENTS,
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("experiment_id", sa.String(), nullable=False),
            sa.Column("hypothesis_id", sa.String(), nullable=False),
            sa.Column("corpus_id", sa.String(), nullable=False),
            sa.Column("status", sa.String(), nullable=False),
            sa.Column("decision", sa.String(), nullable=False),
            sa.Column("protocol_hash", sa.String(), nullable=True),
            sa.Column("candidate_config_hash", sa.String(), nullable=True),
            sa.Column("baseline_config", postgresql.JSONB(), nullable=False),
            sa.Column("candidate_config", postgresql.JSONB(), nullable=False),
            sa.Column("development", postgresql.JSONB(), nullable=True),
            sa.Column("holdout", postgresql.JSONB(), nullable=True),
            sa.Column("result", postgresql.JSONB(), nullable=False),
            sa.Column("reasons", postgresql.JSONB(), nullable=False),
            sa.Column("ack_eligible", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint(
                "experiment_id",
                name="analysis_learning_experiments_experiment_id_key",
            ),
        )
        op.create_index(
            "analysis_learning_experiments_corpus_status_idx",
            _EXPERIMENTS,
            ["corpus_id", "status"],
        )

    if not inspector.has_table(_SEGMENTS):
        op.create_table(
            _SEGMENTS,
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("experiment_id", sa.String(), nullable=False),
            sa.Column("stage", sa.String(), nullable=False),
            sa.Column("segment_kind", sa.String(), nullable=False),
            sa.Column("segment_key", sa.String(), nullable=False),
            sa.Column("arm", sa.String(), nullable=False),
            sa.Column("metrics", postgresql.JSONB(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
        )
        op.create_index(
            "analysis_learning_segment_results_experiment_idx",
            _SEGMENTS,
            ["experiment_id", "stage", "segment_kind"],
        )

    if not inspector.has_table(_ACCESSES):
        op.create_table(
            _ACCESSES,
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("corpus_id", sa.String(), nullable=False),
            sa.Column("holdout_seal_hash", sa.String(), nullable=False),
            sa.Column("hypothesis_id", sa.String(), nullable=False),
            sa.Column("hypothesis_family", sa.String(), nullable=False),
            sa.Column("experiment_id", sa.String(), nullable=True),
            sa.Column("allowed", sa.Boolean(), nullable=False),
            sa.Column("reason", sa.String(), nullable=False),
            sa.Column("explicit_authorization", sa.String(), nullable=True),
            sa.Column(
                "metadata",
                postgresql.JSONB(),
                nullable=False,
                server_default=_jsonb_default(),
            ),
            sa.Column(
                "requested_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
        )
        op.create_index(
            "analysis_holdout_accesses_corpus_family_idx",
            _ACCESSES,
            ["corpus_id", "hypothesis_family", "allowed"],
        )

    if inspector.has_table(_VERSIONS):
        existing = _column_names(bind, _VERSIONS)
        for name, column_type in _PROFILE_COLUMNS:
            if name in existing:
                continue
            op.add_column(_VERSIONS, sa.Column(name, column_type, nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table(_VERSIONS):
        existing = _column_names(bind, _VERSIONS)
        for name, _ in reversed(_PROFILE_COLUMNS):
            if name in existing:
                op.drop_column(_VERSIONS, name)
    for table in (_ACCESSES, _SEGMENTS, _EXPERIMENTS, _HYPOTHESES, _CORPORA):
        if inspector.has_table(table):
            op.drop_table(table)

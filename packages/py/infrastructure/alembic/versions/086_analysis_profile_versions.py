"""086 — versiones inmutables del perfil del motor de análisis (ADR-059).

Crea ``analysis_engine_profile_versions`` y añade el puntero
``analysis_engine_profile.active_version_id``. La versión base se siembra con el
perfil activo actual o 60/40 si no existe. No altera filas históricas ni
reescribe publicaciones.

Cadena: ``085_analysis_outcome_feed``. Id ≤32 chars.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "086_analysis_profile_versions"
down_revision = "085_analysis_outcome_feed"
branch_labels = None
depends_on = None

_VERSIONS_TABLE = "analysis_engine_profile_versions"
_PROFILE_TABLE = "analysis_engine_profile"
_ACTIVE_VERSION_FK = "analysis_engine_profile_active_version_id_fkey"
_PARENT_VERSION_FK = "analysis_engine_profile_versions_parent_version_id_fkey"
_DEFAULT_ENGINE = "analysis_engine_v2"
_DEFAULT_PACK = "analysis_pack_v2"


def _profile_hash(
    *,
    engine_version: str,
    indicator_pack: str,
    bullish_min_pct: float,
    bearish_max_pct: float,
    parameters: dict[str, object],
) -> str:
    payload = {
        "engineVersion": engine_version,
        "indicatorPack": indicator_pack,
        "bullishMinPct": float(bullish_min_pct),
        "bearishMaxPct": float(bearish_max_pct),
        "parameters": parameters,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _column_names(bind: sa.engine.Connection, table: str) -> set[str]:
    inspector = sa.inspect(bind)
    return {str(column["name"]) for column in inspector.get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_VERSIONS_TABLE):
        op.create_table(
            _VERSIONS_TABLE,
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column("parent_version_id", sa.String(), nullable=True),
            sa.Column("engine_version", sa.String(), nullable=False),
            sa.Column("indicator_pack", sa.String(), nullable=False),
            sa.Column("bullish_min_pct", sa.Float(), nullable=False),
            sa.Column("bearish_max_pct", sa.Float(), nullable=False),
            sa.Column(
                "parameters",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("parameter_hash", sa.String(), nullable=False),
            sa.Column("source_proposal_id", sa.String(), nullable=True),
            sa.Column("activation_reason", sa.String(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.UniqueConstraint(
                "version",
                name="analysis_engine_profile_versions_version_key",
            ),
            sa.CheckConstraint(
                "version >= 1",
                name="analysis_engine_profile_versions_version_positive",
            ),
            sa.ForeignKeyConstraint(
                ["parent_version_id"],
                [f"{_VERSIONS_TABLE}.id"],
                name=_PARENT_VERSION_FK,
                ondelete="RESTRICT",
            ),
        )

    if _PROFILE_TABLE in {
        str(table) for table in sa.inspect(bind).get_table_names()
    }:
        profile_columns = _column_names(bind, _PROFILE_TABLE)
        if "active_version_id" not in profile_columns:
            op.add_column(
                _PROFILE_TABLE,
                sa.Column("active_version_id", sa.String(), nullable=True),
            )
        fk_names = {
            str(fk.get("name"))
            for fk in sa.inspect(bind).get_foreign_keys(_PROFILE_TABLE)
        }
        if _ACTIVE_VERSION_FK not in fk_names:
            op.create_foreign_key(
                _ACTIVE_VERSION_FK,
                _PROFILE_TABLE,
                _VERSIONS_TABLE,
                ["active_version_id"],
                ["id"],
                ondelete="RESTRICT",
            )

    now = datetime.now(UTC)
    legacies = bind.execute(
        sa.text(
            "SELECT bullish_min_pct, bearish_max_pct FROM analysis_engine_profile "
            "WHERE id = 'active'"
        )
    ).fetchall()
    version_count = int(
        bind.scalar(sa.text("SELECT count(*) FROM analysis_engine_profile_versions")) or 0
    )
    active_row = bind.execute(
        sa.text(
            "SELECT active_version_id FROM analysis_engine_profile WHERE id = 'active'"
        )
    ).fetchone()

    if version_count == 0:
        bullish = float(legacies[0][0]) if legacies else 60.0
        bearish = float(legacies[0][1]) if legacies else 40.0
        seed_id = f"profile_version_{uuid4().hex}"
        parameters: dict[str, object] = {}
        bind.execute(
            sa.text(
                "INSERT INTO analysis_engine_profile_versions "
                "(id, version, parent_version_id, engine_version, indicator_pack, "
                " bullish_min_pct, bearish_max_pct, parameters, parameter_hash, "
                " source_proposal_id, activation_reason, created_at) "
                "VALUES (:id, 1, NULL, :engine, :pack, :bull, :bear, "
                " CAST(:parameters AS jsonb), :hash, NULL, :reason, :created_at)"
            ),
            {
                "id": seed_id,
                "engine": _DEFAULT_ENGINE,
                "pack": _DEFAULT_PACK,
                "bull": bullish,
                "bear": bearish,
                "parameters": json.dumps(parameters),
                "hash": _profile_hash(
                    engine_version=_DEFAULT_ENGINE,
                    indicator_pack=_DEFAULT_PACK,
                    bullish_min_pct=bullish,
                    bearish_max_pct=bearish,
                    parameters=parameters,
                ),
                "reason": "base_seed",
                "created_at": now,
            },
        )
        if legacies:
            bind.execute(
                sa.text(
                    "UPDATE analysis_engine_profile "
                    "SET active_version_id = :version_id, updated_at = :updated_at "
                    "WHERE id = 'active'"
                ),
                {"version_id": seed_id, "updated_at": now},
            )
        else:
            bind.execute(
                sa.text(
                    "INSERT INTO analysis_engine_profile "
                    "(id, bullish_min_pct, bearish_max_pct, previous, "
                    " active_version_id, updated_at) "
                    "VALUES ('active', :bull, :bear, NULL, :version_id, :updated_at)"
                ),
                {
                    "bull": bullish,
                    "bear": bearish,
                    "version_id": seed_id,
                    "updated_at": now,
                },
            )
        return

    if active_row is None:
        latest = bind.execute(
            sa.text(
                "SELECT id, bullish_min_pct, bearish_max_pct "
                "FROM analysis_engine_profile_versions "
                "ORDER BY version DESC LIMIT 1"
            )
        ).fetchone()
        if latest is not None:
            bind.execute(
                sa.text(
                    "INSERT INTO analysis_engine_profile "
                    "(id, bullish_min_pct, bearish_max_pct, previous, "
                    " active_version_id, updated_at) "
                    "VALUES ('active', :bull, :bear, NULL, :version_id, :updated_at)"
                ),
                {
                    "bull": float(latest[1]),
                    "bear": float(latest[2]),
                    "version_id": str(latest[0]),
                    "updated_at": now,
                },
            )
    elif active_row[0] is None:
        latest = bind.execute(
            sa.text(
                "SELECT id, bullish_min_pct, bearish_max_pct "
                "FROM analysis_engine_profile_versions "
                "ORDER BY version DESC LIMIT 1"
            )
        ).fetchone()
        if latest is not None:
            bind.execute(
                sa.text(
                    "UPDATE analysis_engine_profile "
                    "SET active_version_id = :version_id, bullish_min_pct = :bull, "
                    " bearish_max_pct = :bear, updated_at = :updated_at "
                    "WHERE id = 'active'"
                ),
                {
                    "version_id": str(latest[0]),
                    "bull": float(latest[1]),
                    "bear": float(latest[2]),
                    "updated_at": now,
                },
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table(_PROFILE_TABLE):
        columns = _column_names(bind, _PROFILE_TABLE)
        if "active_version_id" in columns:
            fk_names = {
                str(fk.get("name"))
                for fk in inspector.get_foreign_keys(_PROFILE_TABLE)
            }
            if _ACTIVE_VERSION_FK in fk_names:
                op.drop_constraint(_ACTIVE_VERSION_FK, _PROFILE_TABLE, type_="foreignkey")
            op.drop_column(_PROFILE_TABLE, "active_version_id")
    if inspector.has_table(_VERSIONS_TABLE):
        op.drop_table(_VERSIONS_TABLE)

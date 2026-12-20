"""082 — diario durable de realimentación del viaje DÍA-D por valor.

Cada asiento registra qué cambió, cuándo, por qué, antes/después, ``run_id``
y experimento. Cadena: ``081_a01_bindings_backfill``. Id ≤32 chars.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "082_dd_study_fb_journal"
down_revision = "081_a01_bindings_backfill"
branch_labels = None
depends_on = None

_TABLE = "dia_d_study_feedback_journal"
_ACCOUNT_FK = "dia_d_study_feedback_journal_account_fkey"
_EXPECTED_COLUMNS = {
    "id": False,
    "account_id": False,
    "run_id": False,
    "instrument_id": False,
    "symbol": False,
    "experiment": False,
    "action": False,
    "why": False,
    "payload": False,
    "created_at": False,
}
_EXPECTED_INDEXES = frozenset(
    {
        "ix_dia_d_study_feedback_journal_account_created",
        "ix_dia_d_study_feedback_journal_run",
    }
)


def _table_exists(bind: sa.engine.Connection) -> bool:
    sql = (
        "SELECT 1 FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_name = :t"
    )
    return bind.scalar(sa.text(sql), {"t": _TABLE}) is not None


def _verify_existing_table(bind: sa.engine.Connection) -> None:
    """Falla cerrado si una tabla preexistente está incompleta (p.ej. migración a medias)."""
    inspector = sa.inspect(bind)
    columns = {str(col["name"]): col for col in inspector.get_columns(_TABLE)}
    problems: list[str] = []
    for name, nullable in _EXPECTED_COLUMNS.items():
        col = columns.get(name)
        if col is None:
            problems.append(f"falta columna {name}")
        elif bool(col.get("nullable", True)) is not nullable:
            problems.append(
                f"columna {name} nullable={col.get('nullable')} (esperado {nullable})"
            )
    foreign_keys = inspector.get_foreign_keys(_TABLE)
    expected_fk = next(
        (fk for fk in foreign_keys if fk.get("name") == _ACCOUNT_FK),
        None,
    )
    if expected_fk is None:
        problems.append(f"falta FK {_ACCOUNT_FK}")
    else:
        if list(expected_fk.get("constrained_columns") or []) != ["account_id"]:
            problems.append("FK account_id con columnas inesperadas")
        if str(expected_fk.get("referred_table") or "") != "investment_accounts":
            problems.append("FK account_id no referencia investment_accounts")
        options = expected_fk.get("options") or {}
        if str(options.get("ondelete") or "").upper() != "CASCADE":
            problems.append("FK account_id sin ON DELETE CASCADE")
    indexes = {
        str(ix.get("name")) for ix in inspector.get_indexes(_TABLE) if ix.get("name")
    }
    missing_indexes = sorted(_EXPECTED_INDEXES - indexes)
    if missing_indexes:
        problems.append(f"faltan índices {missing_indexes}")
    if problems:
        raise RuntimeError(
            f"082: tabla {_TABLE} existente incompleta: " + "; ".join(problems)
        )


def upgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind):
        _verify_existing_table(bind)
        return
    op.create_table(
        _TABLE,
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("account_id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("instrument_id", sa.String(), nullable=False),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("experiment", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("why", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["investment_accounts.id"],
            name="dia_d_study_feedback_journal_account_fkey",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_dia_d_study_feedback_journal_account_created",
        _TABLE,
        ["account_id", "created_at"],
    )
    op.create_index("ix_dia_d_study_feedback_journal_run", _TABLE, ["run_id"])


def downgrade() -> None:
    bind = op.get_bind()
    if not _table_exists(bind):
        return
    op.drop_index("ix_dia_d_study_feedback_journal_run", table_name=_TABLE)
    op.drop_index(
        "ix_dia_d_study_feedback_journal_account_created", table_name=_TABLE
    )
    op.drop_table(_TABLE)

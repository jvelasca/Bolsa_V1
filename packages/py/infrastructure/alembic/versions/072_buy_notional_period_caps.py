"""072 — cupos BUY día/semana EUR en ``portfolio_auto_policy``.

Columnas nullable ``buy_notional_day_max`` / ``buy_notional_week_max``
(``NULL`` = desactivado). CHECK: ``IS NULL OR > 0``.

Cadena: ``071_feedback_state``. Id ≤32 (``varchar(32)``).
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "072_buy_notional_period_caps"
down_revision = "071_feedback_state"
branch_labels = None
depends_on = None

_TABLE = "portfolio_auto_policy"
_DAY_COL = "buy_notional_day_max"
_WEEK_COL = "buy_notional_week_max"
_DAY_CK = "portfolio_auto_policy_buy_notional_day_max_ck"
_WEEK_CK = "portfolio_auto_policy_buy_notional_week_max_ck"


def _table_exists(bind: sa.engine.Connection, table_name: str) -> bool:
    sql = (
        "SELECT 1 FROM information_schema.tables"
        " WHERE table_schema = 'public' AND table_name = :t"
    )
    return bind.scalar(sa.text(sql), {"t": table_name}) is not None


def _column_exists(
    bind: sa.engine.Connection, table_name: str, column_name: str
) -> bool:
    sql = (
        "SELECT 1 FROM information_schema.columns"
        " WHERE table_schema = 'public' AND table_name = :t AND column_name = :c"
    )
    return bind.scalar(sa.text(sql), {"t": table_name, "c": column_name}) is not None


def _constraint_exists(
    bind: sa.engine.Connection, table_name: str, constraint_name: str
) -> bool:
    sql = (
        "SELECT 1 FROM information_schema.table_constraints"
        " WHERE table_schema = 'public' AND table_name = :t"
        " AND constraint_name = :c"
    )
    return (
        bind.scalar(sa.text(sql), {"t": table_name, "c": constraint_name}) is not None
    )


def upgrade() -> None:
    bind = op.get_bind()
    if not _table_exists(bind, _TABLE):
        return
    if not _column_exists(bind, _TABLE, _DAY_COL):
        op.add_column(_TABLE, sa.Column(_DAY_COL, sa.Float(), nullable=True))
    if not _column_exists(bind, _TABLE, _WEEK_COL):
        op.add_column(_TABLE, sa.Column(_WEEK_COL, sa.Float(), nullable=True))
    if not _constraint_exists(bind, _TABLE, _DAY_CK):
        op.create_check_constraint(
            _DAY_CK,
            _TABLE,
            f"{_DAY_COL} IS NULL OR {_DAY_COL} > 0",
        )
    if not _constraint_exists(bind, _TABLE, _WEEK_CK):
        op.create_check_constraint(
            _WEEK_CK,
            _TABLE,
            f"{_WEEK_COL} IS NULL OR {_WEEK_COL} > 0",
        )


def downgrade() -> None:
    bind = op.get_bind()
    if not _table_exists(bind, _TABLE):
        return
    if _constraint_exists(bind, _TABLE, _WEEK_CK):
        op.drop_constraint(_WEEK_CK, _TABLE, type_="check")
    if _constraint_exists(bind, _TABLE, _DAY_CK):
        op.drop_constraint(_DAY_CK, _TABLE, type_="check")
    if _column_exists(bind, _TABLE, _WEEK_COL):
        op.drop_column(_TABLE, _WEEK_COL)
    if _column_exists(bind, _TABLE, _DAY_COL):
        op.drop_column(_TABLE, _DAY_COL)

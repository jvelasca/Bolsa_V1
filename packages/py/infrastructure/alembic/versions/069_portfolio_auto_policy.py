"""069 — política de cartera AUTO por cuenta (``portfolio_auto_policy``).

Una fila por cuenta con bandas EUR de compra/venta, caps % de riesgo/posición,
diversificación (max open / sector / single-name) y flags de auto-adopción de
mandatos + modo de realimentación.

Sin backfill: ausencia de fila ⇒ defaults conservadores en aplicación
(``is_default=True``). Los CHECK replican los rangos de
``bolsa_application.portfolio_auto_policy``.

``downgrade`` retira la tabla. Cadena lineal: ``down_revision = "068_strategy_verifications"``.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "069_portfolio_auto_policy"
down_revision = "068_strategy_verifications"
branch_labels = None
depends_on = None

_TABLE = "portfolio_auto_policy"


def _table_exists(bind: sa.engine.Connection, table_name: str) -> bool:
    sql = (
        "SELECT 1 FROM information_schema.tables"
        " WHERE table_schema = 'public' AND table_name = :t"
    )
    return bind.scalar(sa.text(sql), {"t": table_name}) is not None


def upgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind, _TABLE):
        return
    op.create_table(
        _TABLE,
        sa.Column("account_id", sa.String(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("max_risk_per_trade_pct", sa.Float(), nullable=False),
        sa.Column("max_position_pct", sa.Float(), nullable=False),
        sa.Column("risk_budget_pct", sa.Float(), nullable=False),
        sa.Column("buy_notional_min", sa.Float(), nullable=False),
        sa.Column("buy_notional_max", sa.Float(), nullable=False),
        sa.Column("sell_notional_min", sa.Float(), nullable=False),
        sa.Column("portfolio_gross_max", sa.Float(), nullable=True),
        sa.Column("cash_reserve_min", sa.Float(), nullable=False, server_default="0"),
        sa.Column("max_open_positions", sa.Integer(), nullable=False),
        sa.Column("max_sector_exposure_pct", sa.Float(), nullable=False),
        sa.Column("max_single_name_pct", sa.Float(), nullable=False),
        sa.Column("min_names_target", sa.Integer(), nullable=False),
        sa.Column("auto_adopt_top_rank", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "auto_rotate_on_degrade",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "require_lab_validated",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("feedback_mode", sa.String(), nullable=False, server_default="governed"),
        sa.Column("armed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actor", sa.String(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.PrimaryKeyConstraint("account_id", name="portfolio_auto_policy_pkey"),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["investment_accounts.id"],
            name="portfolio_auto_policy_account_fkey",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "max_risk_per_trade_pct BETWEEN 0.05 AND 10",
            name="portfolio_auto_policy_max_risk_per_trade_pct_ck",
        ),
        sa.CheckConstraint(
            "max_position_pct BETWEEN 1 AND 100",
            name="portfolio_auto_policy_max_position_pct_ck",
        ),
        sa.CheckConstraint(
            "risk_budget_pct BETWEEN 0.5 AND 50",
            name="portfolio_auto_policy_risk_budget_pct_ck",
        ),
        sa.CheckConstraint(
            "buy_notional_min >= 1 AND buy_notional_max >= buy_notional_min",
            name="portfolio_auto_policy_buy_notional_ck",
        ),
        sa.CheckConstraint(
            "sell_notional_min >= 1",
            name="portfolio_auto_policy_sell_notional_min_ck",
        ),
        sa.CheckConstraint(
            "cash_reserve_min >= 0",
            name="portfolio_auto_policy_cash_reserve_min_ck",
        ),
        sa.CheckConstraint(
            "max_open_positions BETWEEN 1 AND 40",
            name="portfolio_auto_policy_max_open_positions_ck",
        ),
        sa.CheckConstraint(
            "max_sector_exposure_pct BETWEEN 5 AND 100",
            name="portfolio_auto_policy_max_sector_exposure_pct_ck",
        ),
        sa.CheckConstraint(
            "max_single_name_pct BETWEEN 1 AND 100",
            name="portfolio_auto_policy_max_single_name_pct_ck",
        ),
        sa.CheckConstraint(
            "min_names_target BETWEEN 1 AND 40",
            name="portfolio_auto_policy_min_names_target_ck",
        ),
        sa.CheckConstraint(
            "auto_adopt_top_rank BETWEEN 1 AND 3",
            name="portfolio_auto_policy_auto_adopt_top_rank_ck",
        ),
        sa.CheckConstraint(
            "feedback_mode IN ('off', 'advisory', 'governed')",
            name="portfolio_auto_policy_feedback_mode_ck",
        ),
    )


def downgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind, _TABLE):
        op.drop_table(_TABLE)

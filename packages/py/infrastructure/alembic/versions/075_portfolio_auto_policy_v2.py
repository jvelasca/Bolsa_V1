"""075 — política de cartera AUTO v2 (capital, reinversión, correlación, rebalanceo).

Amplía ``portfolio_auto_policy`` con los campos aprobados en Fase 0 (ADR-057,
2026-12-15). Todos los defaults son conservadores: ``profit_reinvest_enabled=false``
mantiene la política histórica de capital fijo y los límites de correlación /
rebalanceo quedan pre-registrados sin activar operaciones por sí solos.

Cadena: ``074_dia_d_sim_runs``. La migración es idempotente por columna para
facilitar reintentos en entornos locales.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "075_portfolio_auto_policy_v2"
down_revision = "074_dia_d_sim_runs"
branch_labels = None
depends_on = None

_TABLE = "portfolio_auto_policy"

_COLUMNS: tuple[tuple[str, sa.Column], ...] = (
    (
        "reference_capital",
        sa.Column("reference_capital", sa.Float(), nullable=False, server_default="100000"),
    ),
    (
        "profit_reinvest_enabled",
        sa.Column(
            "profit_reinvest_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
    ),
    (
        "profit_reinvest_threshold_pct",
        sa.Column(
            "profit_reinvest_threshold_pct", sa.Float(), nullable=False, server_default="25"
        ),
    ),
    (
        "profit_reinvest_hysteresis_pct",
        sa.Column(
            "profit_reinvest_hysteresis_pct", sa.Float(), nullable=False, server_default="5"
        ),
    ),
    (
        "profit_reinvest_max_increment_pct",
        sa.Column(
            "profit_reinvest_max_increment_pct", sa.Float(), nullable=False, server_default="50"
        ),
    ),
    (
        "sell_notional_max",
        sa.Column("sell_notional_max", sa.Float(), nullable=True),
    ),
    (
        "target_positions",
        sa.Column("target_positions", sa.Integer(), nullable=False, server_default="6"),
    ),
    (
        "max_pairwise_correlation",
        sa.Column(
            "max_pairwise_correlation", sa.Float(), nullable=False, server_default="0.8"
        ),
    ),
    (
        "correlation_lookback_days",
        sa.Column(
            "correlation_lookback_days", sa.Integer(), nullable=False, server_default="60"
        ),
    ),
    (
        "correlation_min_observations",
        sa.Column(
            "correlation_min_observations", sa.Integer(), nullable=False, server_default="40"
        ),
    ),
    (
        "correlation_cluster_threshold",
        sa.Column(
            "correlation_cluster_threshold", sa.Float(), nullable=False, server_default="0.6"
        ),
    ),
    (
        "max_correlation_cluster_exposure_pct",
        sa.Column(
            "max_correlation_cluster_exposure_pct",
            sa.Float(),
            nullable=False,
            server_default="40",
        ),
    ),
    (
        "rebalance_band_pct",
        sa.Column("rebalance_band_pct", sa.Float(), nullable=False, server_default="5"),
    ),
    (
        "min_rebalance_notional",
        sa.Column(
            "min_rebalance_notional", sa.Float(), nullable=False, server_default="50"
        ),
    ),
    (
        "rotation_min_edge_bps",
        sa.Column(
            "rotation_min_edge_bps", sa.Float(), nullable=False, server_default="20"
        ),
    ),
    (
        "max_rotations_per_day",
        sa.Column(
            "max_rotations_per_day", sa.Integer(), nullable=False, server_default="2"
        ),
    ),
)

_CHECKS: tuple[tuple[str, str], ...] = (
    ("portfolio_auto_policy_reference_capital_ck", "reference_capital > 0"),
    (
        "portfolio_auto_policy_profit_reinvest_threshold_pct_ck",
        "profit_reinvest_threshold_pct BETWEEN 0 AND 100",
    ),
    (
        "portfolio_auto_policy_profit_reinvest_hysteresis_pct_ck",
        "profit_reinvest_hysteresis_pct BETWEEN 0 AND 100",
    ),
    (
        "portfolio_auto_policy_profit_reinvest_max_increment_pct_ck",
        "profit_reinvest_max_increment_pct BETWEEN 0 AND 100",
    ),
    (
        "portfolio_auto_policy_sell_notional_max_ck",
        "sell_notional_max IS NULL OR sell_notional_max >= sell_notional_min",
    ),
    ("portfolio_auto_policy_target_positions_ck", "target_positions BETWEEN 1 AND 40"),
    (
        "portfolio_auto_policy_max_pairwise_correlation_ck",
        "max_pairwise_correlation BETWEEN 0 AND 1",
    ),
    (
        "portfolio_auto_policy_correlation_lookback_days_ck",
        "correlation_lookback_days BETWEEN 2 AND 504",
    ),
    (
        "portfolio_auto_policy_correlation_min_observations_ck",
        "correlation_min_observations BETWEEN 2 AND 504",
    ),
    (
        "portfolio_auto_policy_correlation_cluster_threshold_ck",
        "correlation_cluster_threshold BETWEEN 0 AND 1",
    ),
    (
        "portfolio_auto_policy_max_corr_cluster_pct_ck",
        "max_correlation_cluster_exposure_pct BETWEEN 0 AND 100",
    ),
    (
        "portfolio_auto_policy_rebalance_band_pct_ck",
        "rebalance_band_pct BETWEEN 0 AND 100",
    ),
    (
        "portfolio_auto_policy_min_rebalance_notional_ck",
        "min_rebalance_notional >= 1",
    ),
    (
        "portfolio_auto_policy_rotation_min_edge_bps_ck",
        "rotation_min_edge_bps >= 0",
    ),
    (
        "portfolio_auto_policy_max_rotations_per_day_ck",
        "max_rotations_per_day BETWEEN 0 AND 100",
    ),
)


def _existing_columns(bind: sa.engine.Connection) -> set[str]:
    return {c["name"] for c in sa.inspect(bind).get_columns(_TABLE)}


def _existing_checks(bind: sa.engine.Connection) -> set[str]:
    return {
        str(c["name"])
        for c in sa.inspect(bind).get_check_constraints(_TABLE)
        if c.get("name")
    }


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(_TABLE):
        return
    existing = _existing_columns(bind)
    for name, column in _COLUMNS:
        if name not in existing:
            op.add_column(_TABLE, column)
    checks = _existing_checks(bind)
    for name, condition in _CHECKS:
        if name not in checks:
            op.create_check_constraint(name, _TABLE, condition)


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(_TABLE):
        return
    existing = _existing_checks(bind)
    for name, _condition in reversed(_CHECKS):
        if name in existing:
            op.drop_constraint(name, _TABLE, type_="check")
    existing_cols = _existing_columns(bind)
    for name, _column in reversed(_COLUMNS):
        if name in existing_cols:
            op.drop_column(_TABLE, name)

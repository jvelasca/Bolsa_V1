from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

TIMEFRAME_ENUM = ENUM(
    "1m",
    "5m",
    "15m",
    "30m",
    "1h",
    "4h",
    "1d",
    "1wk",
    "1mo",
    name="Timeframe",
    create_type=False,
)
SYNC_STATUS_ENUM = ENUM("success", "partial", "failed", name="SyncStatus", create_type=False)
DATA_PROVIDER_ENUM = ENUM("yahoo", "xtb", name="DataProvider", create_type=False)
TRANSACTION_TYPE_ENUM = ENUM("buy", "sell", name="TransactionType", create_type=False)
BACKTEST_STRATEGY_ENUM = ENUM(
    "sma_crossover",
    "rsi_mean_reversion",
    "ema_crossover",
    "golden_cross",
    "death_cross",
    "macd_signal_cross",
    "macd_zero_line",
    "rsi_momentum",
    "rsi_oversold_bounce",
    "stoch_oversold",
    "bollinger_lower_bounce",
    "bollinger_upper_breakout",
    "price_above_sma200",
    "ma_stack_bullish",
    "pullback_in_uptrend",
    "cci_oversold",
    "donchian_breakout",
    "adx_di_trend",
    "ichimoku_tk_cross",
    "vwap_reclaim",
    "supertrend_follow",
    name="BacktestStrategyType",
    create_type=False,
)
ALERT_CONDITION_ENUM = ENUM("above", "below", name="AlertCondition", create_type=False)
ALERT_PRICE_SOURCE_ENUM = ENUM(
    "daily_close", "xtb_last", name="AlertPriceSource", create_type=False
)
INSTRUMENT_TYPE_ENUM = ENUM("stock", name="InstrumentType", create_type=False)


class Base(DeclarativeBase):
    pass


class InstrumentRow(Base):
    __tablename__ = "instruments"
    __table_args__ = (
        # Clave natural del catálogo. Reconciliado con Prisma en la migración 041
        # (inventario de drift: Prisma la declaraba, el baseline Alembic no la creó).
        UniqueConstraint("symbol", "exchange", name="instruments_symbol_exchange_key"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    symbol: Mapped[str] = mapped_column(String)
    yahoo_symbol: Mapped[str] = mapped_column("yahoo_symbol", String, unique=True)
    isin: Mapped[str | None] = mapped_column(String, nullable=True)
    name: Mapped[str] = mapped_column(String)
    exchange: Mapped[str] = mapped_column(String)
    country: Mapped[str] = mapped_column(String, default="ES")
    currency: Mapped[str] = mapped_column(String, default="EUR")
    sector: Mapped[str | None] = mapped_column(String, nullable=True)
    type: Mapped[str] = mapped_column(INSTRUMENT_TYPE_ENUM, default="stock")
    is_active: Mapped[bool] = mapped_column("is_active", Boolean, default=True)
    profile_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        "profile_snapshot", JSONB, nullable=True
    )
    last_xtb_validation: Mapped[dict[str, Any] | None] = mapped_column(
        "last_xtb_validation", JSONB, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    ohlcv_bars: Mapped[list["OhlcvBarRow"]] = relationship(
        back_populates="instrument",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    sync_logs: Mapped[list["DataSyncLogRow"]] = relationship(
        back_populates="instrument",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    data_snapshots: Mapped[list["DataSnapshotRow"]] = relationship(
        back_populates="instrument",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    position_policies: Mapped[list["PositionPolicyRow"]] = relationship(
        back_populates="instrument",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class OhlcvBarRow(Base):
    __tablename__ = "ohlcv_bars"
    __table_args__ = (
        # Contrato del upsert (ohlcv_repository.upsert_bars ON CONFLICT DO UPDATE
        # con index_elements=["instrument_id","timeframe","timestamp"]). Reconciliado
        # en Alembic 023; debe coincidir 1:1 con la migración para no re-driftear.
        Index(
            "ohlcv_bars_instrument_timeframe_ts_uidx",
            "instrument_id",
            "timeframe",
            "timestamp",
            unique=True,
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", ForeignKey("instruments.id", ondelete="CASCADE")
    )
    timeframe: Mapped[str] = mapped_column(TIMEFRAME_ENUM, default="1d")
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    open: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    high: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    low: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    close: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    volume: Mapped[int] = mapped_column(BigInteger)
    adj_close: Mapped[Decimal | None] = mapped_column("adj_close", Numeric(18, 6), nullable=True)
    source: Mapped[str] = mapped_column(DATA_PROVIDER_ENUM, default="yahoo")
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))

    instrument: Mapped[InstrumentRow] = relationship(back_populates="ohlcv_bars")


class DataSyncLogRow(Base):
    __tablename__ = "data_sync_log"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", ForeignKey("instruments.id", ondelete="CASCADE")
    )
    provider: Mapped[str] = mapped_column(DATA_PROVIDER_ENUM)
    status: Mapped[str] = mapped_column(SYNC_STATUS_ENUM)
    bars_added: Mapped[int] = mapped_column("bars_added", Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    synced_at: Mapped[datetime] = mapped_column("synced_at", DateTime(timezone=True))

    instrument: Mapped[InstrumentRow] = relationship(back_populates="sync_logs")


class PortfolioRow(Base):
    __tablename__ = "portfolios"
    __table_args__ = (
        CheckConstraint("cash >= 0", name="ck_portfolios_cash_nonneg"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, default="Cartera principal")
    currency: Mapped[str] = mapped_column(String, default="EUR")
    cash: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal(100000))
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    positions: Mapped[list["PositionRow"]] = relationship(back_populates="portfolio")
    transactions: Mapped[list["TransactionRow"]] = relationship(back_populates="portfolio")


class PositionRow(Base):
    __tablename__ = "positions"
    __table_args__ = (
        # Una posición por cartera×instrumento. Reconciliado en la migración 041;
        # el trade path ya la protege con lock de cartera + savepoint (R-8A).
        UniqueConstraint(
            "portfolio_id", "instrument_id", name="positions_portfolio_id_instrument_id_key"
        ),
        CheckConstraint("quantity >= 0", name="ck_positions_quantity_nonneg"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    portfolio_id: Mapped[str] = mapped_column("portfolio_id", ForeignKey("portfolios.id"))
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", ForeignKey("instruments.id", ondelete="CASCADE")
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    avg_cost: Mapped[Decimal] = mapped_column("avg_cost", Numeric(18, 6))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    portfolio: Mapped[PortfolioRow] = relationship(back_populates="positions")
    instrument: Mapped[InstrumentRow] = relationship()


class TransactionRow(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint(
            "portfolio_id", "idempotency_key", name="transactions_portfolio_id_idempotency_key_key"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    portfolio_id: Mapped[str] = mapped_column("portfolio_id", ForeignKey("portfolios.id"))
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", ForeignKey("instruments.id", ondelete="CASCADE")
    )
    type: Mapped[str] = mapped_column(TRANSACTION_TYPE_ENUM)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    price: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    total: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    executed_at: Mapped[datetime] = mapped_column("executed_at", DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column("idempotency_key", String, nullable=False)

    portfolio: Mapped[PortfolioRow] = relationship(back_populates="transactions")
    instrument: Mapped[InstrumentRow] = relationship()


class BacktestRunRow(Base):
    __tablename__ = "backtest_runs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", ForeignKey("instruments.id", ondelete="CASCADE")
    )
    strategy_type: Mapped[str] = mapped_column("strategy_type", BACKTEST_STRATEGY_ENUM)
    initial_cash: Mapped[Decimal] = mapped_column("initial_cash", Numeric(18, 6))
    final_equity: Mapped[Decimal] = mapped_column("final_equity", Numeric(18, 6))
    total_return_pct: Mapped[Decimal] = mapped_column("total_return_pct", Numeric(10, 4))
    max_drawdown_pct: Mapped[Decimal] = mapped_column("max_drawdown_pct", Numeric(10, 4))
    trade_count: Mapped[int] = mapped_column("trade_count", Integer)
    win_count: Mapped[int] = mapped_column("win_count", Integer)
    bar_count: Mapped[int] = mapped_column("bar_count", Integer)
    first_date: Mapped[date] = mapped_column("first_date", Date)
    last_date: Mapped[date] = mapped_column("last_date", Date)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    timeframe: Mapped[str] = mapped_column(String, default="1d")
    data_version: Mapped[str | None] = mapped_column("data_version", String, nullable=True)
    commission_bps: Mapped[int] = mapped_column("commission_bps", Integer, default=0)
    slippage_bps: Mapped[int] = mapped_column("slippage_bps", Integer, default=0)
    manifest: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    data_epoch: Mapped[str | None] = mapped_column("data_epoch", String, nullable=True)
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id",
        ForeignKey("strategy_definitions.id"),
        nullable=True,
    )

    instrument: Mapped[InstrumentRow] = relationship()
    strategy_definition: Mapped["StrategyDefinitionRow | None"] = relationship()
    trades: Mapped[list["BacktestTradeRow"]] = relationship(back_populates="backtest_run")
    research_trials: Mapped[list["ResearchTrialRow"]] = relationship(back_populates="backtest_run")


class StrategyDefinitionRow(Base):
    __tablename__ = "strategy_definitions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB)
    preset_key: Mapped[str | None] = mapped_column("preset_key", String, nullable=True)
    origin: Mapped[str] = mapped_column(String, default="manual")
    timeframe: Mapped[str] = mapped_column(String, default="1d")
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    backtest_runs: Mapped[list["BacktestRunRow"]] = relationship(
        back_populates="strategy_definition"
    )
    research_trials: Mapped[list["ResearchTrialRow"]] = relationship(
        back_populates="strategy_definition"
    )
    signal_alert_subscriptions: Mapped[list["SignalAlertSubscriptionRow"]] = relationship(
        back_populates="strategy_definition",
    )
    tracker_definitions: Mapped[list["TrackerDefinitionRow"]] = relationship(
        back_populates="strategy_definition",
    )
    scan_manifests: Mapped[list["ScanManifestRow"]] = relationship(
        back_populates="strategy_definition"
    )
    execution_policies: Mapped[list["ExecutionPolicyRow"]] = relationship(
        back_populates="strategy_definition",
    )
    position_policies_exit_strategy: Mapped[list["PositionPolicyRow"]] = relationship(
        back_populates="exit_strategy_definition",
    )


class BacktestTradeRow(Base):
    __tablename__ = "backtest_trades"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    backtest_run_id: Mapped[str] = mapped_column("backtest_run_id", ForeignKey("backtest_runs.id"))
    type: Mapped[str] = mapped_column(TRANSACTION_TYPE_ENUM)
    timestamp: Mapped[date] = mapped_column(Date)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    equity_after: Mapped[Decimal] = mapped_column("equity_after", Numeric(18, 6))

    backtest_run: Mapped[BacktestRunRow] = relationship(back_populates="trades")


class InstrumentListRow(Base):
    __tablename__ = "instrument_lists"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    source: Mapped[str] = mapped_column(String, default="custom")
    kind: Mapped[str | None] = mapped_column(String, nullable=True)
    universe_code: Mapped[str | None] = mapped_column("universe_code", String, nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(
        "last_synced_at",
        DateTime(timezone=True),
        nullable=True,
    )
    content_hash: Mapped[str | None] = mapped_column("content_hash", String, nullable=True)
    membership_changelog: Mapped[dict[str, Any] | None] = mapped_column(
        "membership_changelog",
        JSONB,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    items: Mapped[list["InstrumentListItemRow"]] = relationship(
        back_populates="list",
        cascade="all, delete-orphan",
        order_by="InstrumentListItemRow.sort_order",
    )


class IndexSubscribeJobRow(Base):
    __tablename__ = "index_subscribe_jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    status: Mapped[str] = mapped_column(String, default="pending")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(
        "completed_at",
        DateTime(timezone=True),
        nullable=True,
    )


class InstrumentListItemRow(Base):
    __tablename__ = "instrument_list_items"
    __table_args__ = (
        # Un instrumento no puede repetirse dentro de la misma lista. Reconciliado
        # en la migración 041; el writer ya deduplica en memoria antes de insertar.
        UniqueConstraint(
            "list_id",
            "instrument_id",
            name="instrument_list_items_list_id_instrument_id_key",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    list_id: Mapped[str] = mapped_column("list_id", ForeignKey("instrument_lists.id"))
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", ForeignKey("instruments.id", ondelete="CASCADE")
    )
    sort_order: Mapped[int] = mapped_column("sort_order", Integer, default=0)

    list: Mapped[InstrumentListRow] = relationship(back_populates="items")
    instrument: Mapped[InstrumentRow] = relationship()


class PriceAlertRow(Base):
    __tablename__ = "price_alerts"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", ForeignKey("instruments.id", ondelete="CASCADE")
    )
    symbol: Mapped[str] = mapped_column(String)
    condition: Mapped[str] = mapped_column(ALERT_CONDITION_ENUM)
    price_source: Mapped[str] = mapped_column(
        "price_source", ALERT_PRICE_SOURCE_ENUM, default="daily_close"
    )
    target_price: Mapped[Decimal] = mapped_column("target_price", Numeric(18, 6))
    is_active: Mapped[bool] = mapped_column("is_active", Boolean, default=True)
    triggered_at: Mapped[datetime | None] = mapped_column(
        "triggered_at", DateTime(timezone=True), nullable=True
    )
    triggered_price: Mapped[Decimal | None] = mapped_column(
        "triggered_price",
        Numeric(18, 6),
        nullable=True,
    )
    note: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))

    instrument: Mapped[InstrumentRow] = relationship()


class SignalAlertSubscriptionRow(Base):
    __tablename__ = "signal_alert_subscriptions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", ForeignKey("instruments.id", ondelete="CASCADE")
    )
    symbol: Mapped[str] = mapped_column(String)
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id",
        ForeignKey("strategy_definitions.id"),
        nullable=True,
    )
    preset_key: Mapped[str | None] = mapped_column("preset_key", String, nullable=True)
    timeframe: Mapped[str] = mapped_column(String, default="1d")
    signal_kinds: Mapped[list[Any]] = mapped_column("signal_kinds", JSONB, default=list)
    channels: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    webhook_url: Mapped[str | None] = mapped_column("webhook_url", String, nullable=True)
    email_to: Mapped[str | None] = mapped_column("email_to", String, nullable=True)
    is_active: Mapped[bool] = mapped_column("is_active", Boolean, default=True)
    last_triggered_at: Mapped[datetime | None] = mapped_column(
        "last_triggered_at",
        DateTime(timezone=True),
        nullable=True,
    )
    last_bar_timestamp: Mapped[str | None] = mapped_column(
        "last_bar_timestamp", String, nullable=True
    )
    last_signal_kind: Mapped[str | None] = mapped_column("last_signal_kind", String, nullable=True)
    last_signal_price: Mapped[Decimal | None] = mapped_column(
        "last_signal_price",
        Numeric(18, 6),
        nullable=True,
    )
    note: Mapped[str | None] = mapped_column(String, nullable=True)
    #: v111 — ownership: la suscripción pertenece a UNA cuenta (fail-closed en las queries).
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    #: v111 — *claim* atómico del bar en curso (evita despacho doble por concurrencia).
    processing_bar_timestamp: Mapped[str | None] = mapped_column(
        "processing_bar_timestamp", String, nullable=True
    )
    processing_token: Mapped[str | None] = mapped_column(
        "processing_token", String, nullable=True
    )
    processing_started_at: Mapped[datetime | None] = mapped_column(
        "processing_started_at", DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))

    instrument: Mapped[InstrumentRow] = relationship()
    strategy_definition: Mapped["StrategyDefinitionRow | None"] = relationship(
        back_populates="signal_alert_subscriptions",
    )


class AlertDeliveryRow(Base):
    """v111 — OUTBOX de entrega de avisos de señal (una fila por bar + canal).

    Un fallo de SMTP/webhook NO se confunde con una entrega: la fila queda en
    ``retryable_failed``/``dead_letter`` y se reintenta, en vez de marcar el bar como
    "notificado" y perder el aviso en silencio.
    """

    __tablename__ = "alert_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "subscription_id",
            "bar_timestamp",
            "channel",
            name="alert_deliveries_subscription_bar_channel_key",
        ),
        Index("alert_deliveries_account_id_idx", "account_id"),
        Index("alert_deliveries_status_retry_idx", "status", "next_retry_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    subscription_id: Mapped[str] = mapped_column(
        "subscription_id",
        ForeignKey("signal_alert_subscriptions.id", ondelete="CASCADE"),
    )
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    bar_timestamp: Mapped[str] = mapped_column("bar_timestamp", String)
    signal_kind: Mapped[str | None] = mapped_column("signal_kind", String, nullable=True)
    channel: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    attempt: Mapped[int] = mapped_column(Integer, server_default="0")
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    last_error: Mapped[str | None] = mapped_column("last_error", String, nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(
        "next_retry_at", DateTime(timezone=True), nullable=True
    )
    claimed_at: Mapped[datetime | None] = mapped_column(
        "claimed_at", DateTime(timezone=True), nullable=True
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        "delivered_at", DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime | None] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=True
    )


class ScanJobRow(Base):
    __tablename__ = "scan_jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    status: Mapped[str] = mapped_column(String, default="pending")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    cache_hits: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cache_misses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tracker_definition_id: Mapped[str | None] = mapped_column(
        "tracker_definition_id",
        String,
        ForeignKey("tracker_definitions.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(
        "completed_at",
        DateTime(timezone=True),
        nullable=True,
    )

    tracker_definition: Mapped["TrackerDefinitionRow | None"] = relationship(
        back_populates="scan_jobs",
    )
    scan_manifest: Mapped["ScanManifestRow | None"] = relationship(
        back_populates="scan_job",
        uselist=False,
    )


class DataSnapshotRow(Base):
    __tablename__ = "data_snapshots"
    __table_args__ = (
        # Un snapshot por instrumento×timeframe×versión de datos. Reconciliado en la
        # migración 041; el upsert actual solo resuelve conflicto por id (backstop).
        UniqueConstraint(
            "instrument_id",
            "timeframe",
            "data_version",
            name="data_snapshots_instrument_timeframe_version_idx",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        String,
        ForeignKey("instruments.id", ondelete="CASCADE"),
    )
    timeframe: Mapped[str] = mapped_column(String)
    data_version: Mapped[str] = mapped_column("data_version", String)
    bar_count: Mapped[int] = mapped_column("bar_count", Integer)
    from_ts: Mapped[str] = mapped_column("from_ts", String)
    to_ts: Mapped[str] = mapped_column("to_ts", String)
    source: Mapped[str] = mapped_column(String, default="postgres")
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))

    instrument: Mapped["InstrumentRow"] = relationship(back_populates="data_snapshots")


class ScanManifestRow(Base):
    __tablename__ = "scan_manifests"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    scan_job_id: Mapped[str | None] = mapped_column(
        "scan_job_id",
        String,
        ForeignKey("scan_jobs.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    tracker_definition_id: Mapped[str | None] = mapped_column(
        "tracker_definition_id",
        String,
        ForeignKey("tracker_definitions.id", ondelete="SET NULL"),
        nullable=True,
    )
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id",
        String,
        ForeignKey("strategy_definitions.id"),
        nullable=True,
    )
    manifest: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))

    scan_job: Mapped["ScanJobRow | None"] = relationship(back_populates="scan_manifest")
    tracker_definition: Mapped["TrackerDefinitionRow | None"] = relationship(
        back_populates="scan_manifests",
    )
    strategy_definition: Mapped["StrategyDefinitionRow"] = relationship(
        back_populates="scan_manifests",
    )


class ExecutionPolicyRow(Base):
    __tablename__ = "execution_policies"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB)
    mode: Mapped[str] = mapped_column(String)
    account_id: Mapped[str | None] = mapped_column(
        "account_id",
        String,
        ForeignKey("investment_accounts.id", ondelete="SET NULL"),
        nullable=True,
    )
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id",
        String,
        ForeignKey("strategy_definitions.id", ondelete="SET NULL"),
        nullable=True,
    )
    origin: Mapped[str] = mapped_column(String, default="manual")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    user_id: Mapped[str | None] = mapped_column("user_id", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    account: Mapped["InvestmentAccountRow | None"] = relationship(
        back_populates="execution_policies"
    )
    strategy_definition: Mapped["StrategyDefinitionRow | None"] = relationship(
        back_populates="execution_policies",
    )
    position_policies: Mapped[list["PositionPolicyRow"]] = relationship(
        back_populates="execution_policy",
    )


class PositionPolicyRow(Base):
    __tablename__ = "position_policies"
    __table_args__ = (
        # Una política por cuenta×instrumento (el caso de uso ya rechaza el duplicado
        # con ValueError). Reconciliado en la migración 041.
        UniqueConstraint(
            "account_id", "instrument_id", name="position_policies_account_instrument_idx"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column(
        "account_id",
        String,
        ForeignKey("investment_accounts.id", ondelete="CASCADE"),
    )
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        String,
        ForeignKey("instruments.id", ondelete="CASCADE"),
    )
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB)
    mode: Mapped[str] = mapped_column(String, default="manual")
    exit_strategy_definition_id: Mapped[str | None] = mapped_column(
        "exit_strategy_definition_id",
        String,
        ForeignKey("strategy_definitions.id", ondelete="SET NULL"),
        nullable=True,
    )
    execution_policy_id: Mapped[str | None] = mapped_column(
        "execution_policy_id",
        String,
        ForeignKey("execution_policies.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    account: Mapped["InvestmentAccountRow"] = relationship(back_populates="position_policies")
    instrument: Mapped["InstrumentRow"] = relationship(back_populates="position_policies")
    exit_strategy_definition: Mapped["StrategyDefinitionRow | None"] = relationship(
        back_populates="position_policies_exit_strategy",
    )
    execution_policy: Mapped["ExecutionPolicyRow | None"] = relationship(
        back_populates="position_policies",
    )


class PlatformEventRow(Base):
    __tablename__ = "platform_events"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    type: Mapped[str] = mapped_column(String)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    correlation_id: Mapped[str | None] = mapped_column("correlation_id", String, nullable=True)
    user_id: Mapped[str | None] = mapped_column("user_id", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class LlmCallRow(Base):
    """ART-LLM-CALL — append-only (RFC-007)."""

    __tablename__ = "llm_calls"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    provider: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    prompt_template_id: Mapped[str] = mapped_column("prompt_template_id", String)
    prompt_rendered: Mapped[str] = mapped_column("prompt_rendered", Text)
    response_raw: Mapped[str | None] = mapped_column("response_raw", Text, nullable=True)
    response_parsed: Mapped[dict[str, Any] | None] = mapped_column(
        "response_parsed", JSONB, nullable=True
    )
    validation_passed: Mapped[bool] = mapped_column("validation_passed", Boolean)
    validation_errors: Mapped[list[Any]] = mapped_column("validation_errors", JSONB, default=list)
    elapsed_ms: Mapped[int] = mapped_column("elapsed_ms", Integer)
    cost_usd: Mapped[Decimal] = mapped_column("cost_usd", Numeric(12, 6), default=Decimal(0))
    status: Mapped[str] = mapped_column(String)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    trace_id: Mapped[str] = mapped_column("trace_id", String)
    causation_id: Mapped[str | None] = mapped_column("causation_id", String, nullable=True)
    producer_version: Mapped[str] = mapped_column("producer_version", String)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class DecisionMemoryRow(Base):
    """ART-DECISION-MEMORY — append-only (RFC-008)."""

    __tablename__ = "decision_memory"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    decision_id: Mapped[str] = mapped_column("decision_id", String)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String)
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    outcome: Mapped[str] = mapped_column(String)
    reasons: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    policy_rule_ids: Mapped[list[Any]] = mapped_column("policy_rule_ids", JSONB, default=list)
    reevaluate_when: Mapped[list[Any]] = mapped_column("reevaluate_when", JSONB, default=list)
    opportunity_intact: Mapped[bool] = mapped_column("opportunity_intact", Boolean)
    policy_id: Mapped[str | None] = mapped_column("policy_id", String, nullable=True)
    policy_version: Mapped[str | None] = mapped_column("policy_version", String, nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class DecisionSessionRow(Base):
    """ART-DECISION-SESSION — fotografía completa del razonamiento."""

    __tablename__ = "decision_sessions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String)
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    symbol: Mapped[str | None] = mapped_column(String, nullable=True)
    recommendation_id: Mapped[str | None] = mapped_column(
        "recommendation_id", String, nullable=True
    )
    decision_id: Mapped[str | None] = mapped_column("decision_id", String, nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class DecisionJournalEntryRow(Base):
    """ART-DECISION-JOURNAL-ENTRY — audit trail append-only del spine."""

    __tablename__ = "decision_journal_entries"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    decision_id: Mapped[str] = mapped_column("decision_id", String, index=True)
    session_id: Mapped[str | None] = mapped_column(
        "session_id",
        String,
        ForeignKey("decision_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    instrument_id: Mapped[str | None] = mapped_column("instrument_id", String, nullable=True)
    event_type: Mapped[str] = mapped_column("event_type", String)
    actor: Mapped[str] = mapped_column(String)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    # v2.88.27 — identidad determinista del hecho para inserción idempotente. ``None`` en
    # los hechos sin identidad natural (histórico y resto de productores): el índice único
    # es PARCIAL (``WHERE dedupe_key IS NOT NULL``), así que los ``NULL`` no colisionan.
    dedupe_key: Mapped[str | None] = mapped_column("dedupe_key", String, nullable=True)


class ModelArtifactRow(Base):
    """ART-MODEL — registro cuantitativo (sin binario; payload JSON)."""

    __tablename__ = "model_artifacts"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    model_id: Mapped[str] = mapped_column("model_id", String, unique=True)
    model_version: Mapped[str] = mapped_column("model_version", String)
    framework: Mapped[str] = mapped_column(String)
    feature_set_id: Mapped[str] = mapped_column("feature_set_id", String)
    composition_hash: Mapped[str | None] = mapped_column("composition_hash", String, nullable=True)
    model_checksum: Mapped[str | None] = mapped_column("model_checksum", String, nullable=True)
    trained_at: Mapped[datetime | None] = mapped_column(
        "trained_at", DateTime(timezone=True), nullable=True
    )
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class PredictionRow(Base):
    """ART-PREDICTION — append-only (no ordena)."""

    __tablename__ = "predictions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String)
    model_id: Mapped[str] = mapped_column("model_id", String)
    model_version: Mapped[str] = mapped_column("model_version", String)
    horizon: Mapped[str | None] = mapped_column(String, nullable=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    as_of: Mapped[datetime | None] = mapped_column("as_of", DateTime(timezone=True), nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class TrialRecordRow(Base):
    """Trial / hipótesis — fila plana para TrialsLog (RFC-008)."""

    __tablename__ = "trial_records"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    log_id: Mapped[str] = mapped_column("log_id", String)
    strategy_family_ref: Mapped[str] = mapped_column("strategy_family_ref", String)
    hypothesis_ref: Mapped[str] = mapped_column("hypothesis_ref", String)
    params_hash: Mapped[str] = mapped_column("params_hash", String)
    sharpe_is: Mapped[Decimal | None] = mapped_column("sharpe_is", Numeric(12, 4), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class ConfidenceStateRow(Base):
    """ART-CONFIDENCE-STATE — mutable (RFC-008 D7)."""

    __tablename__ = "confidence_states"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    decision_id: Mapped[str] = mapped_column("decision_id", String)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String)
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    confidence_0: Mapped[Decimal] = mapped_column("confidence_0", Numeric(8, 4))
    confidence: Mapped[Decimal] = mapped_column(Numeric(8, 4))
    hint: Mapped[str] = mapped_column(String)
    expires_at: Mapped[datetime | None] = mapped_column(
        "expires_at", DateTime(timezone=True), nullable=True
    )
    expired: Mapped[bool] = mapped_column(Boolean, default=False)
    events: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    notes: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))


class EdgeReportRow(Base):
    """ART-EDGE-REPORT — append-only snapshot (RFC-008)."""

    __tablename__ = "edge_reports"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    version: Mapped[str] = mapped_column(String)
    strategy_or_signal_ref: Mapped[str] = mapped_column("strategy_or_signal_ref", String)
    instrument_universe_ref: Mapped[str | None] = mapped_column(
        "instrument_universe_ref", String, nullable=True
    )
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    credibility: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    edge_score: Mapped[Decimal] = mapped_column("edge_score", Numeric(8, 2))
    band: Mapped[str] = mapped_column(String)
    suite: Mapped[dict[str, Any]] = mapped_column(JSONB)
    notes: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class TrackerDefinitionRow(Base):
    __tablename__ = "tracker_definitions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB)
    strategy_definition_id: Mapped[str] = mapped_column(
        "strategy_definition_id",
        String,
        ForeignKey("strategy_definitions.id"),
    )
    strategy_version: Mapped[int | None] = mapped_column("strategy_version", Integer, nullable=True)
    timeframe: Mapped[str] = mapped_column(String, default="1d")
    evaluation_mode: Mapped[str] = mapped_column("evaluation_mode", String, default="bar_close")
    origin: Mapped[str] = mapped_column(String, default="manual")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    user_id: Mapped[str | None] = mapped_column("user_id", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    strategy_definition: Mapped["StrategyDefinitionRow"] = relationship(
        back_populates="tracker_definitions",
    )
    scan_jobs: Mapped[list["ScanJobRow"]] = relationship(back_populates="tracker_definition")
    scan_manifests: Mapped[list["ScanManifestRow"]] = relationship(
        back_populates="tracker_definition"
    )


class OptimizationRunRow(Base):
    __tablename__ = "optimization_runs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", ForeignKey("instruments.id", ondelete="CASCADE")
    )
    symbol: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="pending")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    engine: Mapped[str | None] = mapped_column(String, nullable=True)
    best_score: Mapped[Decimal | None] = mapped_column(
        "best_score",
        Numeric(12, 4),
        nullable=True,
    )
    trial_count: Mapped[int | None] = mapped_column("trial_count", Integer, nullable=True)
    bar_count: Mapped[int | None] = mapped_column("bar_count", Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(
        "completed_at",
        DateTime(timezone=True),
        nullable=True,
    )

    instrument: Mapped[InstrumentRow] = relationship()
    research_trials: Mapped[list["ResearchTrialRow"]] = relationship(
        back_populates="optimization_run"
    )


class HypothesisRow(Base):
    """Hypothesis — ADR-018 P2.A/B."""

    __tablename__ = "hypotheses"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String, default="hypothesis")
    statement: Mapped[str] = mapped_column(Text)
    domain: Mapped[str | None] = mapped_column(String, nullable=True)
    context: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    falsifiers: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String, default="open")
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))


class HypothesisBeliefRow(Base):
    """Mutable Belief state — ADR-011 D13 / P2.C."""

    __tablename__ = "hypothesis_beliefs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    hypothesis_id: Mapped[str] = mapped_column(
        "hypothesis_id",
        ForeignKey("hypotheses.id", ondelete="CASCADE"),
        unique=True,
    )
    belief: Mapped[Decimal] = mapped_column(Numeric(8, 4))
    belief_ci_low: Mapped[Decimal] = mapped_column("belief_ci_low", Numeric(8, 4))
    belief_ci_high: Mapped[Decimal] = mapped_column("belief_ci_high", Numeric(8, 4))
    n_experiments: Mapped[int] = mapped_column("n_experiments", Integer, default=0)
    evidence_weight: Mapped[Decimal] = mapped_column(
        "evidence_weight", Numeric(12, 4), default=Decimal(0)
    )
    contexts_ok: Mapped[list[Any]] = mapped_column("contexts_ok", JSONB, default=list)
    contexts_fail: Mapped[list[Any]] = mapped_column("contexts_fail", JSONB, default=list)
    evidence_ids: Mapped[list[Any]] = mapped_column("evidence_ids", JSONB, default=list)
    trial_ids: Mapped[list[Any]] = mapped_column("trial_ids", JSONB, default=list)
    math_version: Mapped[str] = mapped_column("math_version", String)
    last_reviewed_at: Mapped[datetime] = mapped_column("last_reviewed_at", DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))


class KnowledgeNodeRow(Base):
    """Knowledge node — ADR-013 / P2.D (Consolidation explicit)."""

    __tablename__ = "knowledge_nodes"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    hypothesis_id: Mapped[str] = mapped_column(
        "hypothesis_id",
        ForeignKey("hypotheses.id", ondelete="CASCADE"),
    )
    stage: Mapped[str] = mapped_column(String, default="EMERGING")
    statement: Mapped[str] = mapped_column(Text)
    knowledge_confidence: Mapped[Decimal] = mapped_column("knowledge_confidence", Numeric(8, 4))
    validity_context: Mapped[dict[str, Any]] = mapped_column(
        "validity_context", JSONB, default=dict
    )
    evidence_ids: Mapped[list[Any]] = mapped_column("evidence_ids", JSONB, default=list)
    belief_snapshot: Mapped[dict[str, Any]] = mapped_column("belief_snapshot", JSONB)
    consolidation_report: Mapped[dict[str, Any]] = mapped_column("consolidation_report", JSONB)
    math_version: Mapped[str] = mapped_column("math_version", String)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    consolidated_at: Mapped[datetime] = mapped_column("consolidated_at", DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))


class ResearchTreeEdgeRow(Base):
    """Research Tree edge — ADR-011 D20 / P2.E."""

    __tablename__ = "research_tree_edges"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    from_ref_type: Mapped[str] = mapped_column("from_ref_type", String)
    from_ref_id: Mapped[str] = mapped_column("from_ref_id", String)
    to_ref_type: Mapped[str] = mapped_column("to_ref_type", String)
    to_ref_id: Mapped[str] = mapped_column("to_ref_id", String)
    edge_type: Mapped[str] = mapped_column("edge_type", String)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(
        "deleted_at", DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class MklSyncEventRow(Base):
    """MKL sync stub log — RFC-008 / P2.F."""

    __tablename__ = "mkl_sync_events"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    knowledge_node_id: Mapped[str] = mapped_column(
        "knowledge_node_id",
        ForeignKey("knowledge_nodes.id", ondelete="CASCADE"),
    )
    status: Mapped[str] = mapped_column(String)
    fact_payload: Mapped[dict[str, Any]] = mapped_column("fact_payload", JSONB)
    math_version: Mapped[str] = mapped_column("math_version", String)
    notes: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class BeliefHistoryRow(Base):
    """Append-only Belief snapshots — P2.C / L-T."""

    __tablename__ = "belief_history"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    hypothesis_id: Mapped[str] = mapped_column(
        "hypothesis_id",
        ForeignKey("hypotheses.id", ondelete="CASCADE"),
    )
    belief_id: Mapped[str] = mapped_column(
        "belief_id",
        ForeignKey("hypothesis_beliefs.id", ondelete="CASCADE"),
    )
    belief: Mapped[Decimal] = mapped_column(Numeric(8, 4))
    belief_ci_low: Mapped[Decimal] = mapped_column("belief_ci_low", Numeric(8, 4))
    belief_ci_high: Mapped[Decimal] = mapped_column("belief_ci_high", Numeric(8, 4))
    n_experiments: Mapped[int] = mapped_column("n_experiments", Integer)
    evidence_weight: Mapped[Decimal] = mapped_column("evidence_weight", Numeric(12, 4))
    trigger_evidence_id: Mapped[str | None] = mapped_column(
        "trigger_evidence_id", String, nullable=True
    )
    delta: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    math_version: Mapped[str] = mapped_column("math_version", String)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class ResearchEvidenceRow(Base):
    """Evidence snapshot append-only — ADR-018 P2.A / ADR-012 levels."""

    __tablename__ = "research_evidence"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
    )
    trial_id: Mapped[str | None] = mapped_column(
        "trial_id",
        ForeignKey("research_trials.id", ondelete="SET NULL"),
        nullable=True,
    )
    hypothesis_id: Mapped[str | None] = mapped_column(
        "hypothesis_id",
        ForeignKey("hypotheses.id", ondelete="SET NULL"),
        nullable=True,
    )
    edge_report_id: Mapped[str | None] = mapped_column("edge_report_id", String, nullable=True)
    level: Mapped[str] = mapped_column(String)
    source: Mapped[str] = mapped_column(String)
    evidence_weight: Mapped[Decimal] = mapped_column(
        "evidence_weight", Numeric(8, 4), default=Decimal(0)
    )
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB)
    math_version: Mapped[str | None] = mapped_column("math_version", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class AutoEvidenceBindingRow(Base):
    """Vínculo durable evidencia→instrumento auditado por A-01 (migración 080).

    ``auto_evidence_bindings`` es la fuente durable de la capa ``bindings`` de la
    auditoría de identidad AUTO. Cada fila ata un instrumento canónico
    (``instrument_id`` → ``instruments.id``) a la evidencia que lo respalda
    (``evidence_id`` → ``research_evidence.id``) y conserva trazabilidad mínima
    (``strategy_definition_id`` opcional, ``source`` y ``created_at``). Si la tabla
    falta o no se puede leer, la auditoría falla cerrada.
    """

    __tablename__ = "auto_evidence_bindings"
    __table_args__ = (
        UniqueConstraint(
            "instrument_id",
            "evidence_id",
            name="auto_evidence_bindings_instrument_evidence_key",
        ),
        Index("auto_evidence_bindings_evidence_idx", "evidence_id"),
    )

    binding_id: Mapped[str] = mapped_column("binding_id", String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey(
            "instruments.id",
            ondelete="CASCADE",
            name="auto_evidence_bindings_instrument_fkey",
        ),
        nullable=False,
    )
    evidence_id: Mapped[str] = mapped_column(
        "evidence_id",
        ForeignKey(
            "research_evidence.id",
            ondelete="CASCADE",
            name="auto_evidence_bindings_evidence_fkey",
        ),
        nullable=False,
    )
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id", String, nullable=True
    )
    source: Mapped[str] = mapped_column(String, nullable=False, default="auto")
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class DiaDCycleVerificationRow(Base):
    """P2 — verificación DÍA-D ENLAZADA a un ciclo AUTO (durable, aditiva).

    Una fila por ``(cycle_id, dia_d, end_date, mode)``: registra que la verificación
    D→hoy se lanzó DESDE un ciclo y con qué identidad EXACTA de estrategia. Las claves
    de estrategia son ``nullable`` a propósito (un ciclo histórico no las declara ⇒
    «Sin dato todavía»; jamás se fabrica). La identidad del instrumento
    (``instrument_id``/``symbol``) también puede ser un hueco declarado (``NULL`` desde
    la migración ``055``): un ciclo que aún no sella esa identidad viaja como ``None``,
    nunca como ``""``.
    """

    __tablename__ = "dia_d_cycle_verifications"
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "cycle_id",
            "dia_d",
            "end_date",
            "mode",
            name="dia_d_cycle_verifications_cycle_key",
        ),
        Index("dia_d_cycle_verifications_cycle_id_idx", "cycle_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    cycle_id: Mapped[str] = mapped_column("cycle_id", String)
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    instrument_id: Mapped[str | None] = mapped_column("instrument_id", String, nullable=True)
    symbol: Mapped[str | None] = mapped_column("symbol", String, nullable=True)
    strategy_preset_key: Mapped[str | None] = mapped_column(
        "strategy_preset_key", String, nullable=True
    )
    strategy_version: Mapped[str | None] = mapped_column(
        "strategy_version", String, nullable=True
    )
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id", String, nullable=True
    )
    dia_d: Mapped[str] = mapped_column("dia_d", String)
    end_date: Mapped[str] = mapped_column("end_date", String)
    mode: Mapped[str] = mapped_column("mode", String)
    band: Mapped[str | None] = mapped_column("band", String, nullable=True)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    research_evidence_id: Mapped[str | None] = mapped_column(
        "research_evidence_id", String, nullable=True
    )
    #: v111 — hash determinista de los hechos durables que respaldan la verificación.
    facts_hash: Mapped[str | None] = mapped_column("facts_hash", String, nullable=True)
    #: v111 — actor humano que lanzó/confirmó la verificación (si lo declara).
    verified_by: Mapped[str | None] = mapped_column("verified_by", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class ResearchTrialRow(Base):
    """QROS scientific ledger (K) — ADR-016. Distinct from trial_records (RFC-008)."""

    __tablename__ = "research_trials"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
    )
    hypothesis_id: Mapped[str | None] = mapped_column(
        "hypothesis_id",
        ForeignKey("hypotheses.id", ondelete="SET NULL"),
        nullable=True,
    )
    research_question_id: Mapped[str | None] = mapped_column(
        "research_question_id", String, nullable=True
    )
    backtest_run_id: Mapped[str | None] = mapped_column(
        "backtest_run_id",
        ForeignKey("backtest_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    optimization_run_id: Mapped[str | None] = mapped_column(
        "optimization_run_id",
        ForeignKey("optimization_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id",
        ForeignKey("strategy_definitions.id", ondelete="SET NULL"),
        nullable=True,
    )
    preset_key: Mapped[str | None] = mapped_column("preset_key", String, nullable=True)
    strategy_name: Mapped[str | None] = mapped_column("strategy_name", String, nullable=True)
    # V2.38 (incremento 3): region de parametros determinista (bucket v0) del trial.
    # ``NULL`` = sin region (trials historicos o flag OFF): agrega por familia, como antes.
    param_region: Mapped[str | None] = mapped_column("param_region", String, nullable=True)
    # V2.39 (incremento 4): regimen de mercado determinista (clasificador v0) del trial,
    # derivado de las barras del propio trial (as-of). ``NULL`` = sin regimen (trials
    # historicos o flag OFF): la agregacion no cambia. Ver
    # ``bolsa_application.discovery_market_regime``.
    regime: Mapped[str | None] = mapped_column("regime", String, nullable=True)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    blocks: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    is_metrics: Mapped[dict[str, Any]] = mapped_column("is_metrics", JSONB)
    is_score: Mapped[Decimal | None] = mapped_column("is_score", Numeric(18, 6), nullable=True)
    k_contribution: Mapped[int] = mapped_column("k_contribution", Integer, default=1)
    proposed_by: Mapped[str] = mapped_column("proposed_by", String)
    parent_trial_id: Mapped[str | None] = mapped_column(
        "parent_trial_id",
        ForeignKey("research_trials.id", ondelete="SET NULL"),
        nullable=True,
    )
    fail_code: Mapped[str | None] = mapped_column("fail_code", String, nullable=True)
    manifest_ref: Mapped[dict[str, Any] | None] = mapped_column(
        "manifest_ref", JSONB, nullable=True
    )
    data_epoch: Mapped[str | None] = mapped_column("data_epoch", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))

    instrument: Mapped[InstrumentRow] = relationship()
    backtest_run: Mapped[BacktestRunRow | None] = relationship(back_populates="research_trials")
    optimization_run: Mapped[OptimizationRunRow | None] = relationship(
        back_populates="research_trials",
    )
    strategy_definition: Mapped[StrategyDefinitionRow | None] = relationship(
        back_populates="research_trials",
    )


class WorkspaceRow(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str | None] = mapped_column("user_id", String, nullable=True)
    name: Mapped[str] = mapped_column(String)
    document: Mapped[dict[str, Any]] = mapped_column(JSONB)
    dock_layout: Mapped[dict[str, Any] | None] = mapped_column("dock_layout", JSONB, nullable=True)
    is_default: Mapped[bool] = mapped_column("is_default", Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))


class SyncSettingsRow(Base):
    __tablename__ = "sync_settings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="default")
    auto_sync_enabled: Mapped[bool] = mapped_column("auto_sync_enabled", Boolean, default=True)
    scan_interval_minutes: Mapped[int] = mapped_column("scan_interval_minutes", Integer, default=30)
    min_delay_seconds: Mapped[int] = mapped_column("min_delay_seconds", Integer, default=3)
    post_market_only: Mapped[bool] = mapped_column("post_market_only", Boolean, default=False)
    max_retries: Mapped[int] = mapped_column("max_retries", Integer, default=5)
    retry_backoff_minutes: Mapped[int] = mapped_column("retry_backoff_minutes", Integer, default=45)
    scope: Mapped[str] = mapped_column(String, default="lists")
    # Política de la comprobación periódica de proveedores (060). Es una automatización
    # distinta de ``auto_sync_enabled`` (velas): aquí solo se mide conectividad.
    provider_check_enabled: Mapped[bool] = mapped_column(
        "provider_check_enabled", Boolean, default=True
    )
    provider_check_interval_seconds: Mapped[int] = mapped_column(
        "provider_check_interval_seconds", Integer, default=60
    )
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    #: Declaración explícita del CHECK que creó la migración 060. Es solo metadatos: la
    #: BD ya lo tiene. Sin esta línea ``alembic check`` lo veía como diferencia y un
    #: ``--autogenerate`` habría emitido un DROP, dejando el intervalo sin guardrail.
    __table_args__ = (
        CheckConstraint(
            "provider_check_interval_seconds >= 15 AND provider_check_interval_seconds <= 3600",
            name="sync_settings_provider_check_interval_check",
        ),
    )


class SyncQueueItemRow(Base):
    __tablename__ = "sync_queue"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", ForeignKey("instruments.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(String, default="pending")
    priority: Mapped[int] = mapped_column(Integer, default=0)
    scheduled_at: Mapped[datetime] = mapped_column("scheduled_at", DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column("last_error", Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    instrument: Mapped[InstrumentRow] = relationship()


class MarketProviderSettingsRow(Base):
    """059 — configuración durable de proveedores de datos (una fila por proveedor).

    Los ``CHECK`` replican la validación del caso de uso: la base de datos es la última
    defensa si algún camino escribe sin pasar por ``UpdateMarketProviderConfig``.
    """

    __tablename__ = "market_provider_settings"
    __table_args__ = (
        CheckConstraint(
            "priority >= 0 AND priority <= 100",
            name="market_provider_settings_priority_check",
        ),
        CheckConstraint(
            "min_interval_seconds >= 0 AND min_interval_seconds <= 120",
            name="market_provider_settings_interval_check",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=10)
    min_interval_seconds: Mapped[int] = mapped_column(
        "min_interval_seconds", Integer, default=0
    )
    base_url: Mapped[str | None] = mapped_column("base_url", String, nullable=True)
    options: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    last_check_at: Mapped[datetime | None] = mapped_column(
        "last_check_at", DateTime(timezone=True), nullable=True
    )
    last_check_ok: Mapped[bool | None] = mapped_column(
        "last_check_ok", Boolean, nullable=True
    )
    last_check_message: Mapped[str | None] = mapped_column(
        "last_check_message", String, nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at", DateTime(timezone=True)
    )


class PendingOrderRow(Base):
    __tablename__ = "pending_orders"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str | None] = mapped_column(
        "account_id",
        ForeignKey("investment_accounts.id"),
        nullable=True,
    )
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", ForeignKey("instruments.id", ondelete="CASCADE")
    )
    symbol: Mapped[str] = mapped_column(String)
    side: Mapped[str] = mapped_column(String)
    order_type: Mapped[str] = mapped_column("order_type", String, default="stop_limit")
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    limit_price: Mapped[Decimal] = mapped_column("limit_price", Numeric(18, 6))
    expiry_at: Mapped[datetime | None] = mapped_column(
        "expiry_at", DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    trade_plan_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        "trade_plan_snapshot",
        JSONB,
        nullable=True,
    )

    instrument: Mapped[InstrumentRow] = relationship()


class PositionStateRow(Base):
    """P1 — PositionState durable (ADR-033). Ledger ``positions`` sigue qty/avg_cost."""

    __tablename__ = "position_states"
    __table_args__ = (
        UniqueConstraint(
            "open_transaction_id",
            name="position_states_open_transaction_id_key",
        ),
        Index(
            "position_states_account_instrument_open_uidx",
            "account_id",
            "instrument_id",
            unique=True,
            postgresql_where=text("status <> 'CLOSED'"),
        ),
        Index(
            "position_states_account_created_idx",
            "account_id",
            text("created_at DESC"),
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column(
        "account_id",
        ForeignKey("investment_accounts.id"),
        nullable=False,
    )
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
        nullable=False,
    )
    ledger_position_id: Mapped[str | None] = mapped_column(
        "ledger_position_id",
        ForeignKey("positions.id", ondelete="SET NULL"),
        nullable=True,
    )
    open_transaction_id: Mapped[str] = mapped_column(
        "open_transaction_id",
        ForeignKey("transactions.id"),
        nullable=False,
    )
    trade_plan_id: Mapped[str] = mapped_column("trade_plan_id", String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    trade_plan_snapshot: Mapped[dict[str, Any]] = mapped_column(
        "trade_plan_snapshot",
        JSONB,
        nullable=False,
    )
    position_state: Mapped[dict[str, Any]] = mapped_column(
        "position_state",
        JSONB,
        nullable=False,
    )
    # JP-1 — hot scalars dual-written from position_state JSONB (nullable).
    direction: Mapped[str | None] = mapped_column(String, nullable=True)
    current_stop: Mapped[Decimal | None] = mapped_column(
        "current_stop",
        Numeric(18, 6),
        nullable=True,
    )
    remaining_quantity: Mapped[Decimal | None] = mapped_column(
        "remaining_quantity",
        Numeric(18, 6),
        nullable=True,
    )
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    initial_stop: Mapped[Decimal | None] = mapped_column(
        "initial_stop",
        Numeric(18, 6),
        nullable=True,
    )
    actual_entry: Mapped[Decimal | None] = mapped_column(
        "actual_entry",
        Numeric(18, 6),
        nullable=True,
    )
    birth_override_reason: Mapped[str | None] = mapped_column(
        "birth_override_reason",
        Text,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=False
    )


class SubmitIntentRow(Base):
    """DEX-1 — DurableSubmitIntent en PostgreSQL (ADR-035 OR-2 físico)."""

    __tablename__ = "submit_intents"
    __table_args__ = (
        UniqueConstraint("decision_id", name="submit_intents_decision_id_key"),
        UniqueConstraint("intent_id", name="submit_intents_intent_id_key"),
        UniqueConstraint("order_id", name="submit_intents_order_id_key"),
        Index("submit_intents_account_id_idx", "account_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    decision_id: Mapped[str] = mapped_column("decision_id", String, nullable=False)
    intent_id: Mapped[str] = mapped_column("intent_id", String, nullable=False)
    order_id: Mapped[str] = mapped_column("order_id", String, nullable=False)
    account_id: Mapped[str] = mapped_column("account_id", String, nullable=False)
    venue: Mapped[str] = mapped_column(String, nullable=False)
    phase: Mapped[str] = mapped_column(String, nullable=False)
    venue_order_id: Mapped[str | None] = mapped_column(
        "venue_order_id",
        String,
        nullable=True,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    send_attempted_at: Mapped[datetime | None] = mapped_column(
        "send_attempted_at",
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
    )


class LiveOrderRow(Base):
    """XL-3 — máquina LiveOrder durable en PostgreSQL (UNKNOWN recovery cross-PID).

    Rastro LIVE real que sobrevive al worker/request que lo creó. Keyed por
    ``order_id`` (estable desde la decisión). NNUNKNOWN se resuelve vía
    query_broker (NO re-POST) por el LiveOrderRecoveryWorker.
    """

    __tablename__ = "live_orders"
    __table_args__ = (
        Index("live_orders_account_id_status_idx", "account_id", "status"),
        Index("live_orders_updated_at_idx", "updated_at"),
    )

    order_id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column("account_id", String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    venue: Mapped[str] = mapped_column(String, nullable=False)
    instrument_id: Mapped[str] = mapped_column(String, nullable=False)
    side: Mapped[str] = mapped_column(String, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    filled_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    remaining_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    venue_order_id: Mapped[str | None] = mapped_column(
        "venue_order_id",
        String,
        nullable=True,
    )
    intent_id: Mapped[str | None] = mapped_column("intent_id", String, nullable=True)
    financial_apply_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
    )
    # Claim/lease del LiveOrderRecoveryWorker cross-PID (V2.13): cuando un worker
    # reclama una fila UNKNOWN marca quién/cuándo; otro worker no la re-procesa
    # hasta que pase la ventana stale (reclaim tras crash). NO es un estado de
    # negocio: es un mecanismo técnico de lease (nunca cambia status).
    recovery_worker_id: Mapped[str | None] = mapped_column(
        "recovery_worker_id",
        String,
        nullable=True,
    )
    recovery_claimed_at: Mapped[datetime | None] = mapped_column(
        "recovery_claimed_at",
        DateTime(timezone=True),
        nullable=True,
    )
    # Documentación de cancelación (V2.13 honest-cancel). ``cancel_order`` guarda
    # quién/cuándo/por qué solicitó cancelar como DECISIÓN LOCAL; ``broker_...``
    # SÓLO se puebla cuando llega confirmación real del broker (hoy PARKED, será
    # None). Así una capa superior puede distinguir CANCELLED-autorizado de
    # CANCELLED-confirmado-por-el-broker, sin poner CANCELLED = veracidad broker.
    cancel_requested_by: Mapped[str | None] = mapped_column(
        "cancel_requested_by",
        String,
        nullable=True,
    )
    cancel_reason: Mapped[str | None] = mapped_column(
        "cancel_reason",
        String,
        nullable=True,
    )
    cancel_requested_at: Mapped[datetime | None] = mapped_column(
        "cancel_requested_at",
        DateTime(timezone=True),
        nullable=True,
    )
    broker_cancel_confirmed_at: Mapped[datetime | None] = mapped_column(
        "broker_cancel_confirmed_at",
        DateTime(timezone=True),
        nullable=True,
    )
    # Observabilidad operacional del recovery worker (V2.14, B2→E1): contadores e
    # intento/error/expiración de claim del lease. NO son estado de negocio; se
    # pueblan en el claim/reintento para diagnóstico multi-worker.
    attempt_count: Mapped[int | None] = mapped_column(
        "attempt_count",
        Integer,
        nullable=True,
    )
    last_error: Mapped[str | None] = mapped_column(
        "last_error",
        Text,
        nullable=True,
    )
    claim_expires_at: Mapped[datetime | None] = mapped_column(
        "claim_expires_at",
        DateTime(timezone=True),
        nullable=True,
    )


class ExecutionEventRow(Base):
    """V2.14 E1 — ExecutionEvent durable (fill financiero con idempotencia real).

    Cada fill confirmado del venue produce UN ``execution_events`` fila con
    identity ``execution_id`` (= venue_order_id + secuencia de fill). El unique
    (``execution_id``) es la clave de idempotencia financiera: dos insert del
    MISMO fill → solo uno materializa. ``qty`` es NUMERIC(18,6) (paridad 021).
    La materialización a PositionState/Ledger se decide en otra capa (GATED por
    consentimiento); esta fila es la traza idempotente previa a dicha decisión.
    """

    __tablename__ = "execution_events"
    __table_args__ = (
        Index("execution_events_order_id_idx", "order_id"),
        Index("execution_events_venue_order_id_idx", "venue_order_id"),
        # AUTO-1 — índice por ``(account_id, status)``: cierra la deuda declarada en
        # V2.40.4/AUTO-1A. Las dos lecturas del libro (``list_applied`` y
        # ``list_unapplied``) filtran por cuenta y estado; sin él, ambas caían a un scan
        # acotado solo por ``LIMIT``. El baseline 003 no copia los ``Index`` de
        # ``__table_args__``, así que la migración 042 lo crea explícitamente.
        Index("execution_events_account_status_idx", "account_id", "status"),
    )

    execution_id: Mapped[str] = mapped_column("execution_id", String, primary_key=True)
    order_id: Mapped[str] = mapped_column("order_id", String, nullable=False)
    venue: Mapped[str] = mapped_column("venue", String, nullable=False)
    account_id: Mapped[str | None] = mapped_column(
        "account_id",
        String,
        nullable=True,
    )
    venue_order_id: Mapped[str | None] = mapped_column(
        "venue_order_id",
        String,
        nullable=True,
    )
    fill_seq: Mapped[int | None] = mapped_column("fill_seq", Integer, nullable=True)
    qty: Mapped[Decimal] = mapped_column("qty", Numeric(18, 6), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        "captured_at",
        DateTime(timezone=True),
        nullable=False,
    )
    # V2.19 (P2-01) — workflow durable del apply financiero (por fases, GATED).
    status: Mapped[str] = mapped_column(
        "status",
        String(16),
        default="CAPTURED",
        server_default="CAPTURED",
        nullable=False,
    )
    applied_at: Mapped[datetime | None] = mapped_column(
        "applied_at",
        DateTime(timezone=True),
        nullable=True,
    )
    attempt_count: Mapped[int] = mapped_column(
        "attempt_count",
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )
    last_error: Mapped[str | None] = mapped_column("last_error", Text, nullable=True)
    # V2.20 (P2-01) — lease de ownership del apply (single-owner over APPLYING).
    lease_owner: Mapped[str | None] = mapped_column(
        "lease_owner",
        String,
        nullable=True,
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        "updated_at",
        DateTime(timezone=True),
        nullable=True,
    )
    # V2.21 / A8 (M1 · fencing P1-01b) — token monótono de lease. Se incrementa en
    # cada ``start_apply`` y en cada ROBO (``reclaim_stale_apply``). Un terminal
    # con fencing exige ``lease_owner`` + ``lease_generation`` coincidentes: un
    # dueño antiguo (lease robada) ya no puede finalizar una fila ajena.
    lease_generation: Mapped[int] = mapped_column(
        "lease_generation",
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )


class OperationalIncidentRow(Base):
    """DEX-3 — OperationalIncident en PostgreSQL (ADR-035 resolución recon)."""

    __tablename__ = "operational_incidents"
    __table_args__ = (
        Index("operational_incidents_account_id_idx", "account_id"),
        Index(
            "operational_incidents_active_account_kind_idx",
            "account_id",
            "kind",
            unique=True,
            postgresql_where=text("status IN ('open', 'in_review', 'resolved')"),
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column("account_id", String, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    opened_at: Mapped[datetime] = mapped_column(
        "opened_at",
        DateTime(timezone=True),
        nullable=False,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        "reviewed_at",
        DateTime(timezone=True),
        nullable=True,
    )
    reviewed_by: Mapped[str | None] = mapped_column(String, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(
        "resolved_at",
        DateTime(timezone=True),
        nullable=True,
    )
    resolved_by: Mapped[str | None] = mapped_column(String, nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    cleared_at: Mapped[datetime | None] = mapped_column(
        "cleared_at",
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
    )


class LifecycleEventRow(Base):
    """V1.86 — append-only lifecycle event store (domain FSM + accounting)."""

    __tablename__ = "lifecycle_events"
    __table_args__ = (
        UniqueConstraint("event_id", name="lifecycle_events_event_id_key"),
        UniqueConstraint(
            "position_id",
            "sequence_no",
            name="lifecycle_events_position_seq_uidx",
        ),
        Index(
            "lifecycle_events_fill_id_uidx",
            "fill_id",
            unique=True,
            postgresql_where=text("fill_id IS NOT NULL"),
        ),
        Index(
            "lifecycle_events_position_at_idx",
            "position_id",
            "at",
        ),
        Index("lifecycle_events_account_id_idx", "account_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    event_id: Mapped[str] = mapped_column("event_id", String, nullable=False)
    account_id: Mapped[str] = mapped_column("account_id", String, nullable=False)
    position_id: Mapped[str] = mapped_column("position_id", String, nullable=False)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String, nullable=False)
    decision_id: Mapped[str] = mapped_column("decision_id", String, nullable=False)
    trade_plan_id: Mapped[str] = mapped_column("trade_plan_id", String, nullable=False)
    symbol: Mapped[str] = mapped_column(String, nullable=False)
    side: Mapped[str] = mapped_column(String, nullable=False, default="LONG")
    currency: Mapped[str] = mapped_column(String, nullable=False, default="USD")
    kind: Mapped[str] = mapped_column(String, nullable=False)
    at: Mapped[datetime] = mapped_column("at", DateTime(timezone=True), nullable=False)
    sequence_no: Mapped[int] = mapped_column("sequence_no", Integer, nullable=False)
    fill_id: Mapped[str | None] = mapped_column("fill_id", String, nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    fees: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    venue: Mapped[str | None] = mapped_column(String, nullable=True)
    venue_order_id: Mapped[str | None] = mapped_column("venue_order_id", String, nullable=True)
    previous_stop: Mapped[Decimal | None] = mapped_column(
        "previous_stop", Numeric(18, 6), nullable=True
    )
    new_stop: Mapped[Decimal | None] = mapped_column("new_stop", Numeric(18, 6), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    revision_id: Mapped[str | None] = mapped_column("revision_id", String, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    payload_hash: Mapped[str] = mapped_column("payload_hash", String, nullable=False)
    schema_version: Mapped[int] = mapped_column(
        "schema_version", Integer, nullable=False, default=1
    )
    causation_id: Mapped[str | None] = mapped_column("causation_id", String, nullable=True)
    correlation_id: Mapped[str | None] = mapped_column("correlation_id", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False
    )


class LifecycleAggregateRow(Base):
    """V1.87 — per-position lock target + last sequence_no."""

    __tablename__ = "lifecycle_aggregates"

    position_id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column("account_id", String, nullable=False)
    last_sequence_no: Mapped[int] = mapped_column(
        "last_sequence_no", Integer, nullable=False, default=0
    )
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False
    )


class LifecycleOutboxRow(Base):
    """V1.90/V1.91 — durable lifecycle append intent (pending→processing→applied|dead)."""

    __tablename__ = "lifecycle_outbox"
    __table_args__ = (
        UniqueConstraint("transaction_id", name="lifecycle_outbox_transaction_id_uidx"),
        Index("lifecycle_outbox_status_idx", "status"),
        Index(
            "lifecycle_outbox_status_next_attempt_idx",
            "status",
            "next_attempt_at",
        ),
        Index(
            "lifecycle_outbox_position_created_idx",
            "position_id",
            "created_at",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    position_id: Mapped[str] = mapped_column("position_id", String, nullable=False)
    account_id: Mapped[str] = mapped_column("account_id", String, nullable=False)
    transaction_id: Mapped[str] = mapped_column("transaction_id", String, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        "next_attempt_at", DateTime(timezone=True), nullable=True
    )
    claimed_at: Mapped[datetime | None] = mapped_column(
        "claimed_at", DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=False
    )


class InvestorProfileRow(Base):
    """ART-PROFILE — catálogo (RFC-008)."""

    __tablename__ = "investor_profiles"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    version: Mapped[str] = mapped_column(String, default="1.0.0")
    user_id: Mapped[str | None] = mapped_column("user_id", String, nullable=True)
    horizon: Mapped[str] = mapped_column(String)
    objectives: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    risk_tolerance: Mapped[str] = mapped_column("risk_tolerance", String)
    experience: Mapped[str] = mapped_column(String)
    max_acceptable_loss_pct: Mapped[Decimal | None] = mapped_column(
        "max_acceptable_loss_pct", Numeric(8, 4), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_policy_template_id: Mapped[str] = mapped_column(
        "suggested_policy_template_id", String
    )
    selected_policy_template_id: Mapped[str] = mapped_column("selected_policy_template_id", String)
    observed_json: Mapped[dict[str, Any] | None] = mapped_column(
        "observed_json", JSONB, nullable=True
    )
    updated_by: Mapped[str] = mapped_column("updated_by", String, default="user")
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    accounts: Mapped[list["InvestmentAccountRow"]] = relationship(back_populates="active_profile")


class InvestmentAccountRow(Base):
    __tablename__ = "investment_accounts"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str | None] = mapped_column("user_id", String, nullable=True)
    name: Mapped[str] = mapped_column(String)
    type: Mapped[str] = mapped_column(String, default="simulated")
    status: Mapped[str] = mapped_column(String, default="active")
    currency: Mapped[str] = mapped_column(String, default="EUR")
    base_currency: Mapped[str] = mapped_column("base_currency", String, default="EUR")
    initial_deposit: Mapped[Decimal] = mapped_column(
        "initial_deposit", Numeric(18, 6), default=Decimal(100000)
    )
    leverage: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=Decimal(1))
    margin_call_level_pct: Mapped[Decimal | None] = mapped_column(
        "margin_call_level_pct",
        Numeric(10, 4),
        nullable=True,
    )
    is_default: Mapped[bool] = mapped_column("is_default", Boolean, default=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    settings_json: Mapped[dict[str, Any] | None] = mapped_column(
        "settings_json", JSONB, nullable=True
    )
    active_profile_id: Mapped[str | None] = mapped_column(
        "active_profile_id",
        String,
        # AUD-03: RESTRICT (no SET NULL). Borrar un perfil asignado es imposible incluso
        # por SQL crudo; la desasignación solo ocurre con un PUT explícito de la cuenta.
        # ``onupdate="CASCADE"`` declara lo que la BD YA tiene (la FK nació así en el
        # catálogo ART-PROFILE y la 061 la recrea conservándolo). No hay DDL nuevo: los
        # identificadores son inmutables, así que la acción es inerte en la práctica, y
        # el test PG de acciones de FK exige que metadata y ``pg_constraint`` coincidan.
        ForeignKey("investor_profiles.id", ondelete="RESTRICT", onupdate="CASCADE"),
        nullable=True,
    )
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id",
        ForeignKey("strategy_definitions.id"),
        nullable=True,
    )
    source_backtest_run_id: Mapped[str | None] = mapped_column(
        "source_backtest_run_id",
        String,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))
    last_activity_at: Mapped[datetime | None] = mapped_column(
        "last_activity_at",
        DateTime(timezone=True),
        nullable=True,
    )

    active_profile: Mapped["InvestorProfileRow | None"] = relationship(
        back_populates="accounts",
    )
    portfolios: Mapped[list["InvestmentPortfolioRow"]] = relationship(back_populates="account")
    ledger_entries: Mapped[list["LedgerEntryRow"]] = relationship(back_populates="account")
    execution_policies: Mapped[list["ExecutionPolicyRow"]] = relationship(back_populates="account")
    position_policies: Mapped[list["PositionPolicyRow"]] = relationship(back_populates="account")


class InvestmentPortfolioRow(Base):
    __tablename__ = "investment_portfolios"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column("account_id", ForeignKey("investment_accounts.id"))
    legacy_portfolio_id: Mapped[str | None] = mapped_column(
        "legacy_portfolio_id",
        ForeignKey("portfolios.id"),
        nullable=True,
        unique=True,
    )
    name: Mapped[str] = mapped_column(String)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    strategy_tag: Mapped[str | None] = mapped_column("strategy_tag", String, nullable=True)
    sort_order: Mapped[int] = mapped_column("sort_order", Integer, default=0)
    is_default: Mapped[bool] = mapped_column("is_default", Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))

    account: Mapped[InvestmentAccountRow] = relationship(back_populates="portfolios")
    legacy_portfolio: Mapped[PortfolioRow | None] = relationship()
    ledger_entries: Mapped[list["LedgerEntryRow"]] = relationship(back_populates="portfolio")


class LedgerEntryRow(Base):
    __tablename__ = "ledger_entries"
    # Fase 3 (L-M3/M-5): cierra la ventana de concurrency de la idempotencia A-2
    # (external) y A-1/M-7 (custody). Por-cuenta + type para no romper trade+fee
    # (misma cuenta/tx, type distinto) ni custodia/migration multi-cuenta. Parcial
    # para excluir filas con references NULL (seeds). Espejo de la migración
    # 004_ledger_reference_unique.
    __table_args__ = (
        Index(
            "uq_ledger_entries_account_reference",
            "account_id",
            "reference_type",
            "reference_id",
            "type",
            unique=True,
            postgresql_where=text("reference_type IS NOT NULL AND reference_id IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column("account_id", ForeignKey("investment_accounts.id"))
    portfolio_id: Mapped[str | None] = mapped_column(
        "portfolio_id",
        ForeignKey("investment_portfolios.id"),
        nullable=True,
    )
    type: Mapped[str] = mapped_column(String)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    currency: Mapped[str] = mapped_column(String, default="EUR")
    balance_after: Mapped[Decimal] = mapped_column("balance_after", Numeric(18, 6))
    instrument_id: Mapped[str | None] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="SET NULL"),
        nullable=True,
    )
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    reference_type: Mapped[str | None] = mapped_column("reference_type", String, nullable=True)
    reference_id: Mapped[str | None] = mapped_column("reference_id", String, nullable=True)
    # V2.32 / A12: atribución del asiento a la versión de estrategia (promoción de la
    # serie de vigilancia al ledger, no solo a sim_fill_finance_context). Nullable.
    strategy_version_id: Mapped[str | None] = mapped_column(
        "strategy_version_id", String, nullable=True
    )
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    executed_at: Mapped[datetime] = mapped_column("executed_at", DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))

    account: Mapped[InvestmentAccountRow] = relationship(back_populates="ledger_entries")
    portfolio: Mapped[InvestmentPortfolioRow | None] = relationship(back_populates="ledger_entries")
    instrument: Mapped[InstrumentRow | None] = relationship()


class InstrumentStrategyTopRow(Base):
    """TOP-3 estrategias AT por instrumento (semifinal del embudo coach)."""

    __tablename__ = "instrument_strategy_tops"
    __table_args__ = (
        # Contrato del upsert (instrument_strategy_top_repository.upsert con
        # ON CONFLICT (instrument_id, timeframe)). Reconciliado en la migración 041:
        # su ausencia en el baseline Alembic permitió el duplicado del 2026-09-14 que
        # dejó el endpoint de opiniones diarias en MultipleResultsFound permanente.
        UniqueConstraint(
            "instrument_id", "timeframe", name="instrument_strategy_tops_instrument_timeframe_uq"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
    )
    symbol: Mapped[str | None] = mapped_column(String, nullable=True)
    timeframe: Mapped[str] = mapped_column(String, default="1d")
    period_label: Mapped[str | None] = mapped_column("period_label", String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="semifinal")
    version: Mapped[int] = mapped_column(Integer, default=1)
    evidence_level: Mapped[str] = mapped_column("evidence_level", String, default="in_sample_only")
    slots: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    coach_headline: Mapped[str | None] = mapped_column("coach_headline", Text, nullable=True)
    coach_facts: Mapped[dict[str, Any] | None] = mapped_column("coach_facts", JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))


class InstrumentDailyOpinionRow(Base):
    """Dictamen diario Estudio (O3-C / ADR-022)."""

    __tablename__ = "instrument_daily_opinions"
    __table_args__ = (
        # Contrato del upsert (instrument_daily_opinion_repository.upsert con
        # ON CONFLICT (instrument_id, as_of_bar_date, source, account_id)). La cuenta
        # entra en la clave (067): la postura depende de la posición de ESA cuenta.
        # NOTA: el nombre que declaró Prisma para esta clave tenía 65 caracteres y
        # PostgreSQL lo habría truncado en silencio (límite 63), así que aquí se usa un
        # nombre explícito que cabe entero.
        # Se declara como ÍNDICE único, no como constraint: la 067 la crea con
        # ``op.create_index(..., unique=True)`` y ``ON CONFLICT`` funciona igual con
        # índice que con constraint. Declararla como constraint hacía que el gate de
        # drift (``compare_metadata``) viera un constraint ausente y un índice sobrante.
        Index(
            "instrument_daily_opinions_instrument_asof_source_account_key",
            "instrument_id",
            "as_of_bar_date",
            "source",
            "account_id",
            unique=True,
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
    )
    #: Scope de cuenta (``__global__`` en filas heredadas). NOT NULL desde la 067.
    account_id: Mapped[str] = mapped_column("account_id", String, nullable=False)
    as_of_bar_date: Mapped[date] = mapped_column("as_of_bar_date", Date)
    stance: Mapped[str] = mapped_column(String)
    dictamen_stars: Mapped[int] = mapped_column("dictamen_stars", Integer)
    strategy_stars: Mapped[int | None] = mapped_column("strategy_stars", Integer, nullable=True)
    io_score: Mapped[float | None] = mapped_column("io_score", Float, nullable=True)
    fa_score: Mapped[float | None] = mapped_column("fa_score", Float, nullable=True)
    ta_score: Mapped[float | None] = mapped_column("ta_score", Float, nullable=True)
    distress: Mapped[bool] = mapped_column(Boolean, default=False)
    reasons: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    gate_status: Mapped[str | None] = mapped_column("gate_status", String, nullable=True)
    top_id: Mapped[str | None] = mapped_column("top_id", String, nullable=True)
    top_version: Mapped[int | None] = mapped_column("top_version", Integer, nullable=True)
    source: Mapped[str] = mapped_column(String, default="on_demand")
    engine_version: Mapped[str] = mapped_column("engine_version", String, default="opinion_v1")
    #: TRI-ESTADO medido al calcular (``None`` = cartera no medida).
    position_open: Mapped[bool | None] = mapped_column(
        "position_open", Boolean, nullable=True
    )
    #: A-09 — contrato de calidad versionado del dictamen (``NULL`` en filas históricas).
    data_quality: Mapped[dict[str, Any] | None] = mapped_column(
        "data_quality", JSONB, nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column("idempotency_key", String, unique=True)
    computed_at: Mapped[datetime] = mapped_column("computed_at", DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))


class InstrumentTechnicalAnalysisRow(Base):
    """Ficha de análisis técnico publicada. La publicación no se reescribe (ADR-058)."""

    __tablename__ = "instrument_technical_analyses"
    __table_args__ = (
        Index(
            "instrument_technical_analyses_instrument_tf_created_idx",
            "instrument_id",
            "timeframe",
            "created_at",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
        nullable=False,
    )
    timeframe: Mapped[str] = mapped_column(String, nullable=False)
    as_of_bar_date: Mapped[date] = mapped_column("as_of_bar_date", Date, nullable=False)
    engine_version: Mapped[str] = mapped_column("engine_version", String, nullable=False)
    publication: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    outcome: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    news: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AnalysisOutcomeFeedRow(Base):
    """Ledger ADR-059.1: un snapshot vigente por ficha. No reescribe la publicación."""

    __tablename__ = "analysis_outcome_feed"
    __table_args__ = (
        UniqueConstraint("card_id", name="analysis_outcome_feed_card_id_key"),
        Index(
            "analysis_outcome_feed_instrument_tf_asof_idx",
            "instrument_id",
            "timeframe",
            "as_of_bar_date",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    card_id: Mapped[str] = mapped_column(
        "card_id",
        ForeignKey("instrument_technical_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
        nullable=False,
    )
    timeframe: Mapped[str] = mapped_column(String, nullable=False)
    as_of_bar_date: Mapped[date] = mapped_column("as_of_bar_date", Date, nullable=False)
    engine_version: Mapped[str] = mapped_column("engine_version", String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    identity_key: Mapped[str] = mapped_column("identity_key", String, nullable=False)
    resolved_bar_date: Mapped[date | None] = mapped_column("resolved_bar_date", Date, nullable=True)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    fed_at: Mapped[datetime] = mapped_column(
        "fed_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AnalysisImprovementProposalRow(Base):
    """Propuesta de mejora del motor de análisis. No se integra sin ACK."""

    __tablename__ = "analysis_improvement_proposals"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        "decided_at", DateTime(timezone=True), nullable=True
    )


class AnalysisReplayCorpusRow(Base):
    """Corpus replay versionado ADR-059.2, aislado del ledger vivo."""

    __tablename__ = "analysis_replay_corpora"
    __table_args__ = (
        UniqueConstraint("corpus_id", name="analysis_replay_corpora_corpus_id_key"),
        CheckConstraint(
            "corpus_kind IN ('replay')",
            name="analysis_replay_corpora_kind_replay_only",
        ),
        Index(
            "analysis_replay_corpora_kind_created_idx",
            "corpus_kind",
            "created_at",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    corpus_id: Mapped[str] = mapped_column("corpus_id", String, nullable=False)
    corpus_version: Mapped[str] = mapped_column("corpus_version", String, nullable=False)
    corpus_kind: Mapped[str] = mapped_column("corpus_kind", String, nullable=False)
    code_commit: Mapped[str] = mapped_column("code_commit", String, nullable=False)
    bars_hash: Mapped[str] = mapped_column("bars_hash", String, nullable=False)
    calendar_hash: Mapped[str] = mapped_column("calendar_hash", String, nullable=False)
    artifact_hash: Mapped[str] = mapped_column("artifact_hash", String, nullable=False)
    baseline_profile: Mapped[dict[str, Any]] = mapped_column(
        "baseline_profile", JSONB, nullable=False
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AnalysisLearningHypothesisRow(Base):
    """Hipótesis pre-registrada ADR-059.2. Guarda todo intento, incluso rechazado."""

    __tablename__ = "analysis_learning_hypotheses"
    __table_args__ = (
        UniqueConstraint(
            "hypothesis_id",
            name="analysis_learning_hypotheses_hypothesis_id_key",
        ),
        Index(
            "analysis_learning_hypotheses_corpus_family_idx",
            "corpus_id",
            "family",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    hypothesis_id: Mapped[str] = mapped_column("hypothesis_id", String, nullable=False)
    corpus_id: Mapped[str] = mapped_column("corpus_id", String, nullable=False)
    family: Mapped[str] = mapped_column(String, nullable=False)
    preregistration_hash: Mapped[str] = mapped_column(
        "preregistration_hash", String, nullable=False
    )
    status: Mapped[str] = mapped_column(String, nullable=False)
    protocol: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AnalysisLearningExperimentRow(Base):
    """Intento experimental ADR-059.2 con resultado de desarrollo y hold-out."""

    __tablename__ = "analysis_learning_experiments"
    __table_args__ = (
        UniqueConstraint(
            "experiment_id",
            name="analysis_learning_experiments_experiment_id_key",
        ),
        Index(
            "analysis_learning_experiments_corpus_status_idx",
            "corpus_id",
            "status",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    experiment_id: Mapped[str] = mapped_column("experiment_id", String, nullable=False)
    hypothesis_id: Mapped[str] = mapped_column("hypothesis_id", String, nullable=False)
    corpus_id: Mapped[str] = mapped_column("corpus_id", String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    decision: Mapped[str] = mapped_column(String, nullable=False)
    protocol_hash: Mapped[str | None] = mapped_column("protocol_hash", String, nullable=True)
    candidate_config_hash: Mapped[str | None] = mapped_column(
        "candidate_config_hash", String, nullable=True
    )
    baseline_config: Mapped[dict[str, Any]] = mapped_column(
        "baseline_config", JSONB, nullable=False
    )
    candidate_config: Mapped[dict[str, Any]] = mapped_column(
        "candidate_config", JSONB, nullable=False
    )
    development: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    holdout: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    reasons: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    ack_eligible: Mapped[bool] = mapped_column(
        "ack_eligible", Boolean, nullable=False, default=False
    )
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        "completed_at", DateTime(timezone=True), nullable=True
    )


class AnalysisLearningSegmentResultRow(Base):
    """Resultados por tramo, activo, régimen, dirección o pliegue."""

    __tablename__ = "analysis_learning_segment_results"
    __table_args__ = (
        Index(
            "analysis_learning_segment_results_experiment_idx",
            "experiment_id",
            "stage",
            "segment_kind",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    experiment_id: Mapped[str] = mapped_column("experiment_id", String, nullable=False)
    stage: Mapped[str] = mapped_column(String, nullable=False)
    segment_kind: Mapped[str] = mapped_column("segment_kind", String, nullable=False)
    segment_key: Mapped[str] = mapped_column("segment_key", String, nullable=False)
    arm: Mapped[str] = mapped_column(String, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AnalysisHoldoutAccessRow(Base):
    """Auditoría de cada intento de apertura del hold-out sellado."""

    __tablename__ = "analysis_holdout_accesses"
    __table_args__ = (
        Index(
            "analysis_holdout_accesses_corpus_family_idx",
            "corpus_id",
            "hypothesis_family",
            "allowed",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    corpus_id: Mapped[str] = mapped_column("corpus_id", String, nullable=False)
    holdout_seal_hash: Mapped[str] = mapped_column(
        "holdout_seal_hash", String, nullable=False
    )
    hypothesis_id: Mapped[str] = mapped_column("hypothesis_id", String, nullable=False)
    hypothesis_family: Mapped[str] = mapped_column(
        "hypothesis_family", String, nullable=False
    )
    experiment_id: Mapped[str | None] = mapped_column(
        "experiment_id", String, nullable=True
    )
    allowed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str] = mapped_column(String, nullable=False)
    explicit_authorization: Mapped[str | None] = mapped_column(
        "explicit_authorization", String, nullable=True
    )
    metadata_payload: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )
    requested_at: Mapped[datetime] = mapped_column(
        "requested_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AnalysisEngineProfileVersionRow(Base):
    """Versión inmutable del perfil del motor de análisis (ADR-059 §8)."""

    __tablename__ = "analysis_engine_profile_versions"
    __table_args__ = (
        UniqueConstraint(
            "version",
            name="analysis_engine_profile_versions_version_key",
        ),
        CheckConstraint(
            "version >= 1",
            name="analysis_engine_profile_versions_version_positive",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_version_id: Mapped[str | None] = mapped_column(
        "parent_version_id",
        String,
        ForeignKey(
            "analysis_engine_profile_versions.id",
            name="analysis_engine_profile_versions_parent_version_id_fkey",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )
    engine_version: Mapped[str] = mapped_column("engine_version", String, nullable=False)
    indicator_pack: Mapped[str] = mapped_column("indicator_pack", String, nullable=False)
    bullish_min_pct: Mapped[float] = mapped_column("bullish_min_pct", Float, nullable=False)
    bearish_max_pct: Mapped[float] = mapped_column("bearish_max_pct", Float, nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    parameter_hash: Mapped[str] = mapped_column("parameter_hash", String, nullable=False)
    source_proposal_id: Mapped[str | None] = mapped_column(
        "source_proposal_id", String, nullable=True
    )
    source_hypothesis_id: Mapped[str | None] = mapped_column(
        "source_hypothesis_id", String, nullable=True
    )
    source_experiment_id: Mapped[str | None] = mapped_column(
        "source_experiment_id", String, nullable=True
    )
    source_corpus_id: Mapped[str | None] = mapped_column(
        "source_corpus_id", String, nullable=True
    )
    evaluation_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        "evaluation_snapshot", JSONB, nullable=True
    )
    activation_reason: Mapped[str] = mapped_column(
        "activation_reason", String, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AnalysisProfileRollbackRow(Base):
    """Evento append-only de rollback gobernado del perfil (ADR-059.2-RB)."""

    __tablename__ = "analysis_profile_rollbacks"
    __table_args__ = (
        Index(
            "analysis_profile_rollbacks_from_created_idx",
            "from_version_id",
            "created_at",
        ),
        Index(
            "analysis_profile_rollbacks_to_created_idx",
            "to_version_id",
            "created_at",
        ),
        CheckConstraint(
            "relation IN ('ancestor_restore')",
            name="analysis_profile_rollbacks_relation_valid",
        ),
        CheckConstraint(
            "to_version_number < from_version_number",
            name="analysis_profile_rollbacks_restores_previous_version",
        ),
        CheckConstraint(
            "length(trim(actor)) > 0",
            name="analysis_profile_rollbacks_actor_not_blank",
        ),
        CheckConstraint(
            "length(trim(reason)) > 0",
            name="analysis_profile_rollbacks_reason_not_blank",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    from_version_id: Mapped[str] = mapped_column(
        "from_version_id",
        String,
        ForeignKey(
            "analysis_engine_profile_versions.id",
            name="analysis_profile_rollbacks_from_version_id_fkey",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    to_version_id: Mapped[str] = mapped_column(
        "to_version_id",
        String,
        ForeignKey(
            "analysis_engine_profile_versions.id",
            name="analysis_profile_rollbacks_to_version_id_fkey",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    from_version_number: Mapped[int] = mapped_column(
        "from_version_number", Integer, nullable=False
    )
    to_version_number: Mapped[int] = mapped_column(
        "to_version_number", Integer, nullable=False
    )
    relation: Mapped[str] = mapped_column(
        "relation", String, nullable=False, server_default="ancestor_restore"
    )
    target_parameter_hash: Mapped[str] = mapped_column(
        "target_parameter_hash", String, nullable=False
    )
    actor: Mapped[str] = mapped_column("actor", String, nullable=False)
    reason: Mapped[str] = mapped_column("reason", String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AnalysisEngineProfileRow(Base):
    """Puntero al perfil activo del motor de análisis y espejo de sus umbrales."""

    __tablename__ = "analysis_engine_profile"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    bullish_min_pct: Mapped[float] = mapped_column("bullish_min_pct", Float, nullable=False)
    bearish_max_pct: Mapped[float] = mapped_column("bearish_max_pct", Float, nullable=False)
    previous: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    active_version_id: Mapped[str | None] = mapped_column(
        "active_version_id",
        String,
        ForeignKey(
            "analysis_engine_profile_versions.id",
            name="analysis_engine_profile_active_version_id_fkey",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class InstrumentNarrativeRow(Base):
    """Resumen corto de evolución por instrumento (scope estudio/global/trading)."""

    __tablename__ = "instrument_narratives"
    __table_args__ = (
        # Contrato del upsert (instrument_narrative_repository.upsert con
        # ON CONFLICT (instrument_id, scope)). Reconciliado en la migración 041.
        UniqueConstraint(
            "instrument_id", "scope", name="instrument_narratives_instrument_id_scope_key"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
    )
    scope: Mapped[str] = mapped_column(String, default="estudio")
    body: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String, default="user")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))


class MandateTenureRow(Base):
    """ADR-020 — tenure de mandato operativo por cuenta×instrumento."""

    __tablename__ = "mandate_tenures"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column(
        "account_id",
        ForeignKey("investment_accounts.id", ondelete="CASCADE"),
    )
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
    )
    timeframe: Mapped[str | None] = mapped_column(String, nullable=True)
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id", String, nullable=True
    )
    strategy_label_snapshot: Mapped[str | None] = mapped_column(
        "strategy_label_snapshot", String, nullable=True
    )
    effective_from: Mapped[datetime] = mapped_column("effective_from", DateTime(timezone=True))
    effective_to: Mapped[datetime | None] = mapped_column(
        "effective_to", DateTime(timezone=True), nullable=True
    )
    actor: Mapped[str] = mapped_column(String)
    reason: Mapped[str] = mapped_column(String)
    source_top_id: Mapped[str | None] = mapped_column("source_top_id", String, nullable=True)
    source_top_version: Mapped[int | None] = mapped_column(
        "source_top_version", Integer, nullable=True
    )
    evidence_level: Mapped[str | None] = mapped_column("evidence_level", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))


class MandateTradeLinkRow(Base):
    """ADR-020 — enlace fill DEMO → tenure de mandato."""

    __tablename__ = "mandate_trade_links"

    transaction_id: Mapped[str] = mapped_column("transaction_id", String, primary_key=True)
    mandate_tenure_id: Mapped[str] = mapped_column(
        "mandate_tenure_id",
        ForeignKey("mandate_tenures.id", ondelete="CASCADE"),
    )
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
    )
    account_id: Mapped[str] = mapped_column(
        "account_id",
        ForeignKey("investment_accounts.id", ondelete="CASCADE"),
    )
    linked_at: Mapped[datetime] = mapped_column("linked_at", DateTime(timezone=True))
    engine: Mapped[str] = mapped_column(String, default="mandate-trade-links-v1")


class CoreRAccountStateRow(Base):
    """Q3.4 — blob CORE-R (queue/reports/scheduler) por cuenta."""

    __tablename__ = "core_r_account_state"

    account_id: Mapped[str] = mapped_column(
        "account_id",
        ForeignKey("investment_accounts.id", ondelete="CASCADE"),
        primary_key=True,
    )
    queue_json: Mapped[list[Any]] = mapped_column("queue_json", JSONB, default=list)
    reports_json: Mapped[dict[str, Any]] = mapped_column("reports_json", JSONB, default=dict)
    scheduler_json: Mapped[dict[str, Any]] = mapped_column("scheduler_json", JSONB, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at", DateTime(timezone=True), default=lambda: datetime.now(tz=UTC)
    )


class SupervisedF3AccountStateRow(Base):
    """SEMI Confirm F3 — blob cola supervisada por cuenta."""

    __tablename__ = "supervised_f3_account_state"

    account_id: Mapped[str] = mapped_column(
        "account_id",
        ForeignKey("investment_accounts.id", ondelete="CASCADE"),
        primary_key=True,
    )
    queue_json: Mapped[list[Any]] = mapped_column("queue_json", JSONB, default=list)
    active_id: Mapped[str | None] = mapped_column("active_id", String, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at", DateTime(timezone=True), default=lambda: datetime.now(tz=UTC)
    )


class CustodyObligationRow(Base):
    """MULTI-periodo (R-11 C1 / R-10.6) — obligaciones de custodia por (cuenta, año).

    Fuente de verdad de la deuda de custodia. PK ``id`` autoincremental +
    ``UNIQUE(account_id, period)``: UNA fila por (cuenta, año). Un PENDING de 2026
    permanece representado aunque llegue 2027 (no se sobrescribe). ``status`` solo
    ``PENDING`` | ``APPLIED``; ``outstanding`` = importe pendiente; ``total_fee`` =
    importe total original.

    La tabla obsoleta ``custody_obligation`` (005, PK ``account_id``, una fila por
    cuenta) ya NO se usa.
    """

    __tablename__ = "custody_obligations"

    id: Mapped[int] = mapped_column("id", Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[str] = mapped_column(
        "account_id",
        ForeignKey("investment_accounts.id", ondelete="CASCADE"),
    )
    period: Mapped[str] = mapped_column("period", String)
    status: Mapped[str] = mapped_column("status", String)
    outstanding: Mapped[Decimal] = mapped_column("outstanding", Numeric(18, 6))
    total_fee: Mapped[Decimal] = mapped_column("total_fee", Numeric(18, 6))
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), default=lambda: datetime.now(tz=UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at", DateTime(timezone=True), default=lambda: datetime.now(tz=UTC)
    )

    __table_args__ = (
        UniqueConstraint("account_id", "period", name="uq_custody_obligations_account_period"),
    )


class UserRow(Base):
    """Usuario autenticado (R12-AUTH F5 / ADR-027)."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    login: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column("password_hash", String, nullable=False)
    role: Mapped[str | None] = mapped_column(String, nullable=True)
    session_version: Mapped[int] = mapped_column(
        "session_version", Integer, nullable=False, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    disabled_at: Mapped[datetime | None] = mapped_column(
        "disabled_at", DateTime(timezone=True), nullable=True
    )


class AutoEngineRunRow(Base):
    """V2.22 / A9 (M4) — estado durable del AUTO Engine (una fila por motor).

    Sustituye la telemetría AUTO en-memoria de ``PaperAutoEngine``
    (``_state|_last_tick|_proposals|_vetoes|_pending_plans|_last_reason``). UNA
    fila por ``engine_id`` (motor+venue) que un proceso/worker reiniciado puede
    readoptar (``state=RUNNING`` + contadores) sin un tick doble tras crash.

    ``state`` guarda el AutoEngineState (RUNNING/PAUSED/BLOCKED/DEGRADED/
    REQUIRES_ATTENTION) como String (convención enum-igual del repo, sin ENUM DDL).
    Contadores acumulados (proposals/vetoes/pending_plans) son monótonos desde el
    primer arranque; cada ``run_tick`` vuelve a matricular una fila de tick en
    ``auto_engine_ticks`` (append-only) y refresca aquí el acumulado + estado.
    """

    __tablename__ = "auto_engine_runs"
    __table_args__ = (
        Index("auto_engine_runs_updated_at_idx", "updated_at"),
        Index("auto_engine_runs_lease_expires_idx", "lease_expires_at"),
    )

    engine_id: Mapped[str] = mapped_column("engine_id", String, primary_key=True)
    venue: Mapped[str] = mapped_column(String, nullable=False)
    state: Mapped[str] = mapped_column(String, nullable=False)
    last_tick_at: Mapped[datetime | None] = mapped_column(
        "last_tick_at",
        DateTime(timezone=True),
        nullable=True,
    )
    proposals: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    vetoes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    pending_plans: Mapped[int] = mapped_column(
        "pending_plans",
        BigInteger,
        nullable=False,
        default=0,
    )
    last_reason: Mapped[str | None] = mapped_column("last_reason", Text, nullable=True)
    # v2.88.79 — fase operacional REAL del último tick (telemetría, no inferencia de
    # ``RUNNING``). ``NULL`` = fila anterior al sello o tick sin actividad medida; la UI
    # lo declara «Sin dato todavía», nunca una fase inventada.
    activity: Mapped[str | None] = mapped_column("activity", String(32), nullable=True)
    # P7 (auditoría .183, migración 063) — lease de ownership del ciclo entre PROCESOS.
    # ``lease_owner`` identifica al proceso que conduce el motor (``NULL`` = sin dueño);
    # ``lease_generation`` es la valla monótona que se incrementa en cada adquisición y
    # que un tick debe presentar para poder escribir; ``lease_expires_at`` es el TTL tras
    # el cual otro proceso puede adquirirlo (el dueño renueva antes de cada ciclo).
    lease_owner: Mapped[str | None] = mapped_column("lease_owner", String(), nullable=True)
    lease_generation: Mapped[int] = mapped_column(
        "lease_generation",
        BigInteger,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        "lease_expires_at",
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
    )


class AutoEngineTickRow(Base):
    """V2.22 / A9 (M4) — ledger append-only de ticks del AUTO Engine.

    Cada ``run_tick`` que toca el store crea UNA fila aquí con ``seq`` monótono
    por ``engine_id`` (UNIQUE). Un crash/relaunch NO re-ejecuta el tick ya
    matricularizado: se demuestra readoptando la fila de estado y comprobando que
    la cuenta de ticks no se dobla (invariante exact-una-vez del bucle AUTO).
    """

    __tablename__ = "auto_engine_ticks"
    __table_args__ = (
        UniqueConstraint(
            "engine_id",
            "seq",
            name="auto_engine_ticks_engine_seq_uidx",
        ),
        Index("auto_engine_ticks_engine_created_idx", "engine_id", "created_at"),
    )

    tick_id: Mapped[str] = mapped_column("tick_id", String, primary_key=True)
    engine_id: Mapped[str] = mapped_column("engine_id", String, nullable=False)
    seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    state: Mapped[str] = mapped_column(String, nullable=False)
    proposals: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    vetoes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    pending_plans: Mapped[int] = mapped_column(
        "pending_plans",
        BigInteger,
        nullable=False,
        default=0,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # v2.88.79 — fase operacional REAL del tick matriculado (traza append-only).
    activity: Mapped[str | None] = mapped_column("activity", String(32), nullable=True)
    tick_at: Mapped[datetime] = mapped_column(
        "tick_at",
        DateTime(timezone=True),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
    )


class SimFillFinanceContextRow(Base):
    """V2.23 / A9 (Bloque 5 · P1-05) — contexto financiero durable por fill SIM.

    Espejo 1:1 de ``sim_fill_finance_context`` (migración 028). El
    ``ExecutionEvent`` durable no lleva ``instrument_id``/``side``/``price``; aquí
    se persiste por ``execution_id`` lo justo para que un resolver reconstruya la
    finance de ESE fill sin depender de la memoria del ``SimulatedOrderResult``
    (crash-recuperable). ``side`` en minúsculas (``buy``/``sell``; enum-igual).
    """

    __tablename__ = "sim_fill_finance_context"
    __table_args__ = (
        Index("sim_fill_finance_context_account_idx", "account_id"),
        # V2.24 / A9.1 (P1-03, defensa redundante): scope de cuenta junto a la
        # identidad global del fill.
        Index("sim_fill_finance_context_account_exec_idx", "account_id", "execution_id"),
        # V2.28 / A10 (P1-02 real): serie temporal de fills por versión de estrategia
        # para la vigilancia real (métricas observadas de la ACTIVE).
        Index(
            "sim_fill_finance_context_strategy_created_idx",
            "strategy_version_id",
            "created_at",
        ),
        # V2.47 — trazado inverso posición→fill→reserva→decisión por ciclo financiero
        # (migración 044). Nullable: filas previas a 2.47 sin ciclo conocido.
        Index("sim_fill_finance_context_cycle_id_idx", "cycle_id"),
    )

    execution_id: Mapped[str] = mapped_column("execution_id", String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String, nullable=False)
    side: Mapped[str] = mapped_column("side", String(8), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    # V2.57 / AUTO-16 — mid de REFERENCIA con el que el simulador construyó ``price``
    # (migración 046). Nullable y sin default: ``NULL`` = fila anterior a 2.57, la
    # referencia no se midió (nunca un ``0``, que diría "fricción gratis"). Es el único
    # hecho que la fricción APLICADA necesita y que el precio no lleva dentro.
    reference_mid: Mapped[Decimal | None] = mapped_column(
        "reference_mid", Numeric(18, 6), nullable=True
    )
    # AUTO v2.88.25 — la FUENTE de precio realmente usada para construir ``price`` (migración
    # 047). Nullable y sin default: ``NULL`` = fila anterior al sello o fuente no medible
    # (nunca un literal inventado). Deja de confundir ``realPriceEnabled`` (configuración) con
    # el precio que de verdad se usó en ESTA operación.
    price_source: Mapped[str | None] = mapped_column("price_source", String(32), nullable=True)
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    venue: Mapped[str] = mapped_column("venue", String, nullable=False)
    # V2.28 / A10 (P1-02 real): procedencia del fill. ``NULL`` = sin atribución
    # (spine determinista / filas anteriores a la migración 031). Nunca se inventa.
    strategy_version_id: Mapped[str | None] = mapped_column(
        "strategy_version_id", String, nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column("idempotency_key", String, nullable=True)
    # V2.47 — ciclo financiero del fill (migración 044): la costura que ata el efecto
    # financiero a su señal/decisión. Nullable: filas previas a 2.47 sin ciclo conocido.
    cycle_id: Mapped[str | None] = mapped_column("cycle_id", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
    )


class SimAutoPositionRow(Base):
    """V2.23 / A9 (Bloque 5 · P1-06) — posición SIM durable del AUTO Engine.

    Espejo 1:1 de ``sim_auto_positions`` (migración 028): cantidad abierta por
    ``(engine_id, symbol)`` para que un worker reiniciado readopte la posición
    (G7: BUY 100 → crash → restart → position=100 → NO segundo BUY). Sin FK a
    ``instruments`` (mismo criterio que ``auto_engine_runs``): el motor AUTO opera
    por símbolo de watch.
    """

    __tablename__ = "sim_auto_positions"
    __table_args__ = (
        PrimaryKeyConstraint("account_id", "engine_id", "symbol", name="sim_auto_positions_pk"),
        Index(
            "sim_auto_positions_account_engine_updated_idx",
            "account_id",
            "engine_id",
            "updated_at",
        ),
    )

    # V2.24 / A9.1 (P1-02): la cuenta forma parte de la IDENTIDAD de la posición.
    # Antes solo ``(engine_id, symbol)``: dos cuentas con el mismo engine_id y símbolo
    # colisionaban en la misma fila (una leía la posición de otra).
    account_id: Mapped[str] = mapped_column("account_id", String, nullable=False)
    engine_id: Mapped[str] = mapped_column("engine_id", String, nullable=False)
    symbol: Mapped[str] = mapped_column("symbol", String, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    avg_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    # V2.24 / A9.1 (P2-01): estado de protección durable (crash/restart readopta SL/
    # T1/trailing sin olvidar el máximo alcanzado).
    entry_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    high_watermark: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    stop_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    t1_state: Mapped[str | None] = mapped_column("t1_state", String, nullable=True)
    trailing_state: Mapped[str | None] = mapped_column("trailing_state", String, nullable=True)
    # V2.32 / A12: atribución de la posición a la versión de estrategia que la abrió.
    # Sin esto, tras crash/readopt los fills de cierre quedaban con atribución NULL y
    # la vigilancia observada perdía la serie completa. Nullable: ausencia = información.
    strategy_version_id: Mapped[str | None] = mapped_column(
        "strategy_version_id", String, nullable=True
    )
    # AUTO 2.0 · P4 (migración 040): plan operativo V2 completo (``PositionState.to_dict``)
    # para que el reinicio REHIDRATE la posición en vez de reconstruir su geometría por
    # ATR. Las columnas planas de arriba (``stop_price``/``t1_state``/``trailing_state``)
    # siguen siendo la vista consultable; esta es la fuente fiel del plan.
    position_state: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    opened_at: Mapped[datetime] = mapped_column(
        "opened_at",
        DateTime(timezone=True),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
    )


class SimConsumedSignalRow(Base):
    """AUTO 2.0 · P4 (migración 040) — señal consumida por barra (anti-repetición durable).

    Espejo 1:1 de ``sim_consumed_signals``. La identidad canónica de señal
    (``SignalIdentity.signal_id`` = instrumento|versión|timeframe|barra|hash) se marca
    al EJECUTAR la entrada, de modo que un crash/restart no autoriza a re-emitir la
    MISMA señal sobre la MISMA barra (el ``churn`` de re-entrada inmediata tras un
    stop-out). Solo interesa la barra corriente: ``prune_before`` elimina las
    anteriores y la tabla queda acotada.
    """

    __tablename__ = "sim_consumed_signals"
    __table_args__ = (
        PrimaryKeyConstraint(
            "account_id", "engine_id", "signal_id", name="sim_consumed_signals_pk"
        ),
        Index(
            "sim_consumed_signals_bar_idx",
            "account_id",
            "engine_id",
            "bar_timestamp",
        ),
    )

    account_id: Mapped[str] = mapped_column("account_id", String, nullable=False)
    engine_id: Mapped[str] = mapped_column("engine_id", String, nullable=False)
    signal_id: Mapped[str] = mapped_column("signal_id", String, nullable=False)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String, nullable=False)
    bar_timestamp: Mapped[str] = mapped_column("bar_timestamp", String, nullable=False)
    consumed_at: Mapped[datetime] = mapped_column(
        "consumed_at",
        DateTime(timezone=True),
        nullable=False,
    )


# ── V2.25 / A10 — Strategy Lifecycle (candidate → version → promotion → health) ──
# Migración 030_strategy_lifecycle. La evidencia (research_trials/research_evidence/
# edge_reports) se REFERENCIA por id, no se duplica. ``strategy_definitions`` sigue
# siendo la definición ejecutable; ``strategy_versions`` la fija inmutable.


class StrategyCandidateRow(Base):
    """Candidata de estrategia (semilla ESTUDIO→LAB), reproducible por snapshot."""

    __tablename__ = "strategy_candidates"
    __table_args__ = (
        Index("strategy_candidates_instrument_family_idx", "instrument_id", "strategy_family"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String, nullable=False)
    strategy_family: Mapped[str] = mapped_column("strategy_family", String, nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    origin: Mapped[str] = mapped_column(String, default="estudio")
    data_snapshot_id: Mapped[str | None] = mapped_column("data_snapshot_id", String, nullable=True)
    preset_key: Mapped[str | None] = mapped_column("preset_key", String, nullable=True)
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id", String, nullable=True
    )
    state: Mapped[str] = mapped_column(String, default="estudio")
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))


class StrategyVersionRow(Base):
    """Versión INMUTABLE de una estrategia (finalista/promocionada)."""

    __tablename__ = "strategy_versions"
    __table_args__ = (
        UniqueConstraint(
            "candidate_id", "definition_hash", name="strategy_versions_candidate_hash_uq"
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    candidate_id: Mapped[str] = mapped_column("candidate_id", String, nullable=False)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    definition_hash: Mapped[str] = mapped_column("definition_hash", String, nullable=False)
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    is_finalist: Mapped[bool] = mapped_column("is_finalist", Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class StrategyEvaluationRow(Base):
    """Evaluación de LABORATORIO de una candidata (gates + score + evidencia)."""

    __tablename__ = "strategy_evaluations"
    __table_args__ = (Index("strategy_evaluations_candidate_idx", "candidate_id"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    candidate_id: Mapped[str] = mapped_column("candidate_id", String, nullable=False)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    gates: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    trial_ids: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    optimization_run_id: Mapped[str | None] = mapped_column(
        "optimization_run_id", String, nullable=True
    )
    edge_report_id: Mapped[str | None] = mapped_column("edge_report_id", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class StrategyPromotionRow(Base):
    """Promoción (o rechazo) de un finalista a ACTIVE, con motivos auditables."""

    __tablename__ = "strategy_promotions"
    __table_args__ = (
        Index("strategy_promotions_finalist_idx", "finalist_id"),
        # M16: predicado de ``get_active_for_account`` (migración 064).
        Index("strategy_promotions_account_idx", "account_id", "promoted"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    finalist_id: Mapped[str] = mapped_column("finalist_id", String, nullable=False)
    candidate_id: Mapped[str] = mapped_column("candidate_id", String, nullable=False)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String, nullable=False)
    # M16 (auditoría .183 / migración 064): la CUENTA que conduce la ACTIVE se declara
    # aquí, nunca copiando el ``instrument_id``. ``NULL`` = ACTIVE de instrumento.
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    promoted: Mapped[bool] = mapped_column(Boolean, default=False)
    reasons: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    shadow_validated: Mapped[bool] = mapped_column("shadow_validated", Boolean, default=False)
    shadow_validation_id: Mapped[str | None] = mapped_column(
        "shadow_validation_id", String, nullable=True
    )
    promoted_at: Mapped[datetime | None] = mapped_column(
        "promoted_at", DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class StrategyShadowValidationRow(Base):
    """Evidencia shadow ejecutada de un finalista (V2.32/A12, autoridad del gate)."""

    __tablename__ = "strategy_shadow_validations"
    __table_args__ = (Index("strategy_shadow_validations_version_idx", "version_id", "created_at"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    version_id: Mapped[str] = mapped_column("version_id", String, nullable=False)
    instrument_id: Mapped[str | None] = mapped_column("instrument_id", String, nullable=True)
    trades: Mapped[int] = mapped_column(Integer, default=0)
    return_pct: Mapped[float | None] = mapped_column("return_pct", Float, nullable=True)
    max_drawdown_pct: Mapped[float | None] = mapped_column("max_drawdown_pct", Float, nullable=True)
    win_rate: Mapped[float | None] = mapped_column("win_rate", Float, nullable=True)
    bars_used: Mapped[int] = mapped_column("bars_used", Integer, default=0)
    passed: Mapped[bool] = mapped_column(Boolean, default=False)
    reasons: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    as_of: Mapped[str | None] = mapped_column("as_of", String, nullable=True)
    # V2.32.1 (auditoría P2-03): identidad reproducible del dataset shadow. Permite
    # demostrar dentro de meses EXACTAMENTE con qué barras se autorizó la promoción.
    round_trips: Mapped[int] = mapped_column("round_trips", Integer, default=0)
    data_snapshot_id: Mapped[str | None] = mapped_column("data_snapshot_id", String, nullable=True)
    shadow_start: Mapped[str | None] = mapped_column("shadow_start", String, nullable=True)
    shadow_end: Mapped[str | None] = mapped_column("shadow_end", String, nullable=True)
    bars_hash: Mapped[str | None] = mapped_column("bars_hash", String, nullable=True)
    strategy_definition_hash: Mapped[str | None] = mapped_column(
        "strategy_definition_hash", String, nullable=True
    )
    engine_version: Mapped[str | None] = mapped_column("engine_version", String, nullable=True)
    config_hash: Mapped[str | None] = mapped_column("config_hash", String, nullable=True)
    lab_end: Mapped[str | None] = mapped_column("lab_end", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class PaperForwardResultRow(Base):
    """Evidencia *forward* de una estrategia ACTIVE (V2.33/A13).

    A diferencia de ``StrategyShadowValidationRow`` (validación histórica), esta tabla
    mide el comportamiento de la ACTIVE con **mercado nuevo posterior a la promoción**
    (señales → fills paper/SIM → P&L forward). La barrera temporal es ``promoted_at``:
    solo cuentan barras con timestamp posterior.
    """

    __tablename__ = "paper_forward_results"
    __table_args__ = (Index("paper_forward_results_version_idx", "version_id", "created_at"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    version_id: Mapped[str] = mapped_column("version_id", String, nullable=False)
    instrument_id: Mapped[str | None] = mapped_column("instrument_id", String, nullable=True)
    trades: Mapped[int] = mapped_column(Integer, default=0)
    round_trips: Mapped[int] = mapped_column("round_trips", Integer, default=0)
    fills: Mapped[int] = mapped_column(Integer, default=0)
    return_pct: Mapped[float | None] = mapped_column("return_pct", Float, nullable=True)
    max_drawdown_pct: Mapped[float | None] = mapped_column("max_drawdown_pct", Float, nullable=True)
    win_rate: Mapped[float | None] = mapped_column("win_rate", Float, nullable=True)
    bars_used: Mapped[int] = mapped_column("bars_used", Integer, default=0)
    passed: Mapped[bool] = mapped_column(Boolean, default=False)
    reasons: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    vetoes: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    as_of: Mapped[str | None] = mapped_column("as_of", String, nullable=True)
    # Identidad reproducible del dataset forward (mismo patrón que el shadow).
    data_snapshot_id: Mapped[str | None] = mapped_column("data_snapshot_id", String, nullable=True)
    forward_start: Mapped[str | None] = mapped_column("forward_start", String, nullable=True)
    forward_end: Mapped[str | None] = mapped_column("forward_end", String, nullable=True)
    bars_hash: Mapped[str | None] = mapped_column("bars_hash", String, nullable=True)
    strategy_definition_hash: Mapped[str | None] = mapped_column(
        "strategy_definition_hash", String, nullable=True
    )
    engine_version: Mapped[str | None] = mapped_column("engine_version", String, nullable=True)
    config_hash: Mapped[str | None] = mapped_column("config_hash", String, nullable=True)
    promoted_at: Mapped[str | None] = mapped_column("promoted_at", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class DiscoveryEvidenceSnapshotRow(Base):
    """Snapshot versionado de evidencia para el carril ``adaptive`` (V2.36).

    Persiste el prior determinista de reparto de presupuesto calculado FUERA del hot
    path por el job batch/CLI (``compute_discovery_evidence_snapshot``). Inmutable por
    ``snapshot_hash`` (índice único): el job es idempotente por hash. El worker solo
    lee la fila más reciente (``get_latest``) y la inyecta en el allocator.
    """

    __tablename__ = "discovery_evidence_snapshots"
    __table_args__ = (
        Index("discovery_evidence_snapshots_hash_idx", "snapshot_hash", unique=True),
        Index("discovery_evidence_snapshots_created_idx", "created_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    snapshot_hash: Mapped[str] = mapped_column("snapshot_hash", String, nullable=False)
    math_version: Mapped[str] = mapped_column("math_version", String, nullable=False)
    window_from: Mapped[str | None] = mapped_column("window_from", String, nullable=True)
    window_to: Mapped[str | None] = mapped_column("window_to", String, nullable=True)
    # V2.37/P2-03: huella del dataset de evidencia agregada (nullable: snapshots v0).
    evidence_fingerprint: Mapped[str | None] = mapped_column(
        "evidence_fingerprint", String, nullable=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class StrategyHealthRow(Base):
    """Snapshot de salud de una estrategia ACTIVA (serie temporal de vigilancia)."""

    __tablename__ = "strategy_health_snapshots"
    __table_args__ = (Index("strategy_health_version_asof_idx", "version_id", "as_of"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    version_id: Mapped[str] = mapped_column("version_id", String, nullable=False)
    as_of: Mapped[datetime] = mapped_column("as_of", DateTime(timezone=True), nullable=False)
    edge: Mapped[float | None] = mapped_column(Float, nullable=True)
    walk_forward_efficiency: Mapped[float | None] = mapped_column(
        "walk_forward_efficiency", Float, nullable=True
    )
    dsr: Mapped[float | None] = mapped_column(Float, nullable=True)
    credibility: Mapped[float | None] = mapped_column(Float, nullable=True)
    thresholds: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    degraded: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class PortfolioReservationRow(Base):
    """AUTO-1 — reserva explícita de cartera (el compromiso trazable de una aprobación).

    Espejo 1:1 de ``bolsa_analytics.cognitive.portfolio_reservation.PortfolioReservation``
    (misma forma que su ``to_dict()``, en snake_case). Invariante que sostiene: **no existe
    aprobación sin reserva, y no existe reserva sin liberación**; ``reserved_cash`` de la
    cuenta es la suma de las reservas con ``status='OPEN'``.

    Las siete dimensiones reservadas del roadmap §3 viven aquí (``reserved_cash``,
    ``reserved_risk``, ``asset_exposure``, ``sector_exposure``, ``correlation``,
    ``strategy_capacity``, ``liquidity_capacity``); el coste estimado
    (``TradingCost.to_dict()``) va en ``cost`` para que la pérdida esperada real
    (stop + fricciones) sea auditable sin recalcularla.

    Dos decisiones de forma, explícitas:

    * ``quantity``/``entry``/``stop`` y las dimensiones monetarias son ``Numeric(18,6)``
      (paridad con el resto de importes del repo); ``correlation``/``*_capacity`` son
      ``Float`` porque son coeficientes, no dinero.
    * ``released_qty``/``remaining_qty`` se persisten explícitamente en vez de derivarse:
      una liberación **parcial** (fill parcial) escala las dimensiones a lo que sigue vivo
      y la cola sigue siendo capital comprometido; el histórico original queda en el evento
      de alta, no en esta fila.

    Sin backfill: una fila ``OPEN`` sin ``released_at`` es válida y significa exactamente
    "comprometida ahora".
    """

    __tablename__ = "portfolio_reservations"
    __table_args__ = (
        Index("portfolio_reservations_account_status_idx", "account_id", "status"),
        Index("portfolio_reservations_account_sector_idx", "account_id", "sector"),
        Index(
            "portfolio_reservations_account_created_idx",
            "account_id",
            text("created_at DESC"),
        ),
        # V2.43.3: resolver "¿qué reserva es de este exit intent?" sin recorrer el libro.
        Index("portfolio_reservations_exit_order_id_idx", "exit_order_id"),
        # V2.47: resolver "¿qué reservas pertenecen a este ciclo?" sin recorrer el libro.
        Index("portfolio_reservations_cycle_id_idx", "cycle_id"),
    )

    reservation_id: Mapped[str] = mapped_column("reservation_id", String, primary_key=True)
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    # V2.43.3 — enlace con el INTENT de salida (``auto_exit_orders``). Nullable: las
    # reservas históricas (compras y filas previas a esta migración) no tienen intent y
    # siguen siendo válidas; una reserva de salida nueva SÍ lo declara.
    exit_order_id: Mapped[str | None] = mapped_column("exit_order_id", String, nullable=True)
    # V2.47 — ciclo financiero de la reserva (migración 044). Nullable: reservas previas a
    # 2.47 no tienen ciclo conocido.
    cycle_id: Mapped[str | None] = mapped_column("cycle_id", String, nullable=True)
    tick_id: Mapped[str | None] = mapped_column("tick_id", String, nullable=True)
    instrument_id: Mapped[str | None] = mapped_column("instrument_id", String, nullable=True)
    sector: Mapped[str | None] = mapped_column("sector", String, nullable=True)
    strategy_version_id: Mapped[str | None] = mapped_column(
        "strategy_version_id", String, nullable=True
    )
    side: Mapped[str | None] = mapped_column("side", String(16), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column("quantity", Numeric(18, 6), nullable=True)
    entry: Mapped[Decimal | None] = mapped_column("entry", Numeric(18, 6), nullable=True)
    stop: Mapped[Decimal | None] = mapped_column("stop", Numeric(18, 6), nullable=True)
    reserved_cash: Mapped[Decimal | None] = mapped_column(
        "reserved_cash", Numeric(18, 6), nullable=True
    )
    reserved_risk: Mapped[Decimal | None] = mapped_column(
        "reserved_risk", Numeric(18, 6), nullable=True
    )
    asset_exposure: Mapped[Decimal | None] = mapped_column(
        "asset_exposure", Numeric(18, 6), nullable=True
    )
    sector_exposure: Mapped[Decimal | None] = mapped_column(
        "sector_exposure", Numeric(18, 6), nullable=True
    )
    correlation: Mapped[float | None] = mapped_column("correlation", Float, nullable=True)
    strategy_capacity: Mapped[float | None] = mapped_column(
        "strategy_capacity", Float, nullable=True
    )
    liquidity_capacity: Mapped[float | None] = mapped_column(
        "liquidity_capacity", Float, nullable=True
    )
    # ``TradingCost.to_dict()`` (comisión/spread/slippage/gap + pérdidas derivadas) o NULL
    # cuando no se pudo cuantificar: ausencia de coste NO es coste 0.
    cost: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(
        "status",
        # 32 y no 16 (migración 042): ``RELEASED_BY_RESTART``/``RELEASED_BY_CANCEL``/
        # ``RELEASED_BY_ROLLBACK`` no caben en 16 y PostgreSQL abortaba la liberación
        # con ``StringDataRightTruncation``.
        String(32),
        default="OPEN",
        server_default="OPEN",
        nullable=False,
    )
    created_at: Mapped[datetime | None] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=True
    )
    released_at: Mapped[datetime | None] = mapped_column(
        "released_at", DateTime(timezone=True), nullable=True
    )
    release_reason: Mapped[str | None] = mapped_column("release_reason", String, nullable=True)
    released_qty: Mapped[Decimal] = mapped_column(
        "released_qty",
        Numeric(18, 6),
        default=0,
        server_default="0",
        nullable=False,
    )
    remaining_qty: Mapped[Decimal] = mapped_column(
        "remaining_qty",
        Numeric(18, 6),
        default=0,
        server_default="0",
        nullable=False,
    )
    lease_generation: Mapped[int] = mapped_column(
        "lease_generation",
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )


class AutoKillStateRow(Base):
    """V2.43.3 — estado durable del ``HardKillSwitch`` (una fila por cuenta + motor).

    El latcheo de la parada dura era propiedad del PROCESO (``HardKillSwitch()`` en cada
    worker): un crash olvidaba el HALT y el sistema volvía a operar como si nunca hubiera
    visto el problema. Esta tabla convierte la parada en propiedad del SISTEMA.

    ``engaged`` es el latch; ``reason`` el motivo tipificado (32 chars: los canónicos más
    largos no caben en 16); ``engagement_id`` identifica la activación (no solo el motivo,
    para poder auditar "qué activación concreta"); ``reengagements`` cuenta reavisos sin
    reiniciar el latch; la liberación deja ``released_at``/``release_actor``/
    ``release_reconciliation_id``. Sin fila ⇒ la parada nunca se activó (la ausencia es
    información, nunca un ``engaged=False`` inventado).
    """

    __tablename__ = "auto_kill_state"
    __table_args__ = (Index("auto_kill_state_account_engaged_idx", "account_id", "engaged"),)

    account_id: Mapped[str] = mapped_column("account_id", String, primary_key=True)
    engine_id: Mapped[str] = mapped_column("engine_id", String, primary_key=True)
    engaged: Mapped[bool] = mapped_column(
        "engaged", Boolean, nullable=False, default=False, server_default=text("false")
    )
    reason: Mapped[str | None] = mapped_column("reason", String(32), nullable=True)
    engaged_at: Mapped[datetime | None] = mapped_column(
        "engaged_at", DateTime(timezone=True), nullable=True
    )
    engagement_id: Mapped[str | None] = mapped_column("engagement_id", String, nullable=True)
    reengagements: Mapped[int] = mapped_column(
        "reengagements", Integer, nullable=False, default=0, server_default="0"
    )
    released_at: Mapped[datetime | None] = mapped_column(
        "released_at", DateTime(timezone=True), nullable=True
    )
    release_actor: Mapped[str | None] = mapped_column("release_actor", String, nullable=True)
    release_reconciliation_id: Mapped[str | None] = mapped_column(
        "release_reconciliation_id", String, nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=True
    )


class AutoEngineIntentRow(Base):
    """M10 (auditoría .183) — la INTENCIÓN del operador sobre AUTO, durable.

    AUTO se habilitaba sólo por variable de entorno: tras un reinicio con la variable puesta
    el worker arrancaba aunque el operador lo hubiera apagado. Esta tabla es el latch durable
    del apagado —un ``OFF`` explícito sobrevive a reinicios y a que el env siga en ``ON``—.

    Una fila por ``(account_id, engine_id)``. ``desired_state`` sólo admite ``ON``/``OFF``
    (un valor desconocido NO es una decisión: el store lo trata como ausente). ``reason`` y
    ``actor`` hacen auditable quién apagó el motor y por qué; ``version`` cuenta escrituras
    para que la última intención gane sin perder el rastro.
    """

    __tablename__ = "auto_engine_intent"
    # La restricción es parte del contrato, no un detalle de la migración: un
    # ``desired_state`` fuera de ``ON``/``OFF`` no es una decisión y no debe poder
    # escribirse. Declararla en el modelo mantiene ``Base.metadata`` y la base en sincronía
    # (``test_schema_drift_gate_pg``).
    __table_args__ = (
        CheckConstraint(
            "desired_state IN ('ON', 'OFF')",
            name="auto_engine_intent_desired_state_ck",
        ),
    )

    account_id: Mapped[str] = mapped_column("account_id", String, primary_key=True)
    engine_id: Mapped[str] = mapped_column("engine_id", String, primary_key=True)
    desired_state: Mapped[str] = mapped_column("desired_state", String(8), nullable=False)
    reason: Mapped[str | None] = mapped_column("reason", String, nullable=True)
    actor: Mapped[str | None] = mapped_column("actor", String, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=True
    )
    version: Mapped[int] = mapped_column(
        "version", Integer, nullable=False, default=1, server_default="1"
    )


class AccountEvidencePolicyRow(Base):
    """Umbrales de evidencia de rentabilidad por cuenta, fijados ANTES de medir (migración 066).

    Una fila por cuenta; sin fila rigen los defaults estrictos de
    ``bolsa_application.account_evidence_policy``. Los CHECK replican sus rangos.
    """

    __tablename__ = "account_evidence_policy"
    __table_args__ = (
        CheckConstraint("min_windows BETWEEN 5 AND 1000", name="account_evidence_policy_min_windows_ck"),
        CheckConstraint(
            "min_trades_total BETWEEN 30 AND 100000",
            name="account_evidence_policy_min_trades_total_ck",
        ),
        CheckConstraint(
            "min_positive_window_pct BETWEEN 50 AND 100",
            name="account_evidence_policy_min_positive_window_pct_ck",
        ),
        CheckConstraint(
            "min_net_return_pct BETWEEN 0 AND 1000",
            name="account_evidence_policy_min_net_return_pct_ck",
        ),
        CheckConstraint(
            "max_drawdown_pct BETWEEN 1 AND 50",
            name="account_evidence_policy_max_drawdown_pct_ck",
        ),
        CheckConstraint(
            "min_excess_vs_buy_hold_pct BETWEEN 0 AND 1000",
            name="account_evidence_policy_min_excess_vs_buy_hold_pct_ck",
        ),
        CheckConstraint("holdout_pct BETWEEN 20 AND 60", name="account_evidence_policy_holdout_pct_ck"),
        CheckConstraint(
            "min_commission_bps BETWEEN 1 AND 200",
            name="account_evidence_policy_min_commission_bps_ck",
        ),
        CheckConstraint(
            "min_slippage_bps BETWEEN 1 AND 200",
            name="account_evidence_policy_min_slippage_bps_ck",
        ),
        CheckConstraint(
            "min_spread_bps BETWEEN 0 AND 200",
            name="account_evidence_policy_min_spread_bps_ck",
        ),
    )

    account_id: Mapped[str] = mapped_column(
        "account_id",
        String,
        ForeignKey("investment_accounts.id", ondelete="CASCADE", name="account_evidence_policy_account_fkey"),
        primary_key=True,
    )
    min_windows: Mapped[int] = mapped_column("min_windows", Integer, nullable=False)
    min_trades_total: Mapped[int] = mapped_column("min_trades_total", Integer, nullable=False)
    min_positive_window_pct: Mapped[float] = mapped_column(
        "min_positive_window_pct", Float, nullable=False
    )
    min_net_return_pct: Mapped[float] = mapped_column("min_net_return_pct", Float, nullable=False)
    max_drawdown_pct: Mapped[float] = mapped_column("max_drawdown_pct", Float, nullable=False)
    min_excess_vs_buy_hold_pct: Mapped[float] = mapped_column(
        "min_excess_vs_buy_hold_pct", Float, nullable=False
    )
    holdout_pct: Mapped[float] = mapped_column("holdout_pct", Float, nullable=False)
    min_commission_bps: Mapped[float] = mapped_column("min_commission_bps", Float, nullable=False)
    min_slippage_bps: Mapped[float] = mapped_column("min_slippage_bps", Float, nullable=False)
    min_spread_bps: Mapped[float] = mapped_column("min_spread_bps", Float, nullable=False)
    actor: Mapped[str | None] = mapped_column("actor", String, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=True
    )
    version: Mapped[int] = mapped_column(
        "version", Integer, nullable=False, default=1, server_default="1"
    )


class PortfolioAutoPolicyRow(Base):
    """Política de cartera AUTO por cuenta (migración 069): bandas € + % + diversificación.

    Una fila por cuenta; sin fila rigen los defaults de
    ``bolsa_application.portfolio_auto_policy``.
    """

    __tablename__ = "portfolio_auto_policy"
    __table_args__ = (
        CheckConstraint(
            "max_risk_per_trade_pct BETWEEN 0.05 AND 10",
            name="portfolio_auto_policy_max_risk_per_trade_pct_ck",
        ),
        CheckConstraint(
            "max_position_pct BETWEEN 1 AND 100",
            name="portfolio_auto_policy_max_position_pct_ck",
        ),
        CheckConstraint(
            "risk_budget_pct BETWEEN 0.5 AND 50",
            name="portfolio_auto_policy_risk_budget_pct_ck",
        ),
        CheckConstraint(
            "buy_notional_min >= 1 AND buy_notional_max >= buy_notional_min",
            name="portfolio_auto_policy_buy_notional_ck",
        ),
        CheckConstraint(
            "sell_notional_min >= 1",
            name="portfolio_auto_policy_sell_notional_min_ck",
        ),
        CheckConstraint(
            "cash_reserve_min >= 0",
            name="portfolio_auto_policy_cash_reserve_min_ck",
        ),
        CheckConstraint(
            "max_open_positions BETWEEN 1 AND 40",
            name="portfolio_auto_policy_max_open_positions_ck",
        ),
        CheckConstraint(
            "max_sector_exposure_pct BETWEEN 5 AND 100",
            name="portfolio_auto_policy_max_sector_exposure_pct_ck",
        ),
        CheckConstraint(
            "max_single_name_pct BETWEEN 1 AND 100",
            name="portfolio_auto_policy_max_single_name_pct_ck",
        ),
        CheckConstraint(
            "min_names_target BETWEEN 1 AND 40",
            name="portfolio_auto_policy_min_names_target_ck",
        ),
        CheckConstraint(
            "auto_adopt_top_rank BETWEEN 1 AND 3",
            name="portfolio_auto_policy_auto_adopt_top_rank_ck",
        ),
        CheckConstraint(
            "feedback_mode IN ('off', 'advisory', 'governed')",
            name="portfolio_auto_policy_feedback_mode_ck",
        ),
        # 072 — cupos BUY día/semana (NULL = desactivado).
        CheckConstraint(
            "buy_notional_day_max IS NULL OR buy_notional_day_max > 0",
            name="portfolio_auto_policy_buy_notional_day_max_ck",
        ),
        CheckConstraint(
            "buy_notional_week_max IS NULL OR buy_notional_week_max > 0",
            name="portfolio_auto_policy_buy_notional_week_max_ck",
        ),
        # 075 — política v2 (capital, reinversión, distribución, correlación, rebalanceo).
        CheckConstraint(
            "reference_capital > 0",
            name="portfolio_auto_policy_reference_capital_ck",
        ),
        CheckConstraint(
            "profit_reinvest_threshold_pct BETWEEN 0 AND 100",
            name="portfolio_auto_policy_profit_reinvest_threshold_pct_ck",
        ),
        CheckConstraint(
            "profit_reinvest_hysteresis_pct BETWEEN 0 AND 100",
            name="portfolio_auto_policy_profit_reinvest_hysteresis_pct_ck",
        ),
        CheckConstraint(
            "profit_reinvest_max_increment_pct BETWEEN 0 AND 100",
            name="portfolio_auto_policy_profit_reinvest_max_increment_pct_ck",
        ),
        CheckConstraint(
            "sell_notional_max IS NULL OR sell_notional_max >= sell_notional_min",
            name="portfolio_auto_policy_sell_notional_max_ck",
        ),
        CheckConstraint(
            "target_positions BETWEEN 1 AND 40",
            name="portfolio_auto_policy_target_positions_ck",
        ),
        CheckConstraint(
            "max_pairwise_correlation BETWEEN 0 AND 1",
            name="portfolio_auto_policy_max_pairwise_correlation_ck",
        ),
        CheckConstraint(
            "correlation_lookback_days BETWEEN 2 AND 504",
            name="portfolio_auto_policy_correlation_lookback_days_ck",
        ),
        CheckConstraint(
            "correlation_min_observations BETWEEN 2 AND 504",
            name="portfolio_auto_policy_correlation_min_observations_ck",
        ),
        CheckConstraint(
            "correlation_cluster_threshold BETWEEN 0 AND 1",
            name="portfolio_auto_policy_correlation_cluster_threshold_ck",
        ),
        CheckConstraint(
            "max_correlation_cluster_exposure_pct BETWEEN 0 AND 100",
            name="portfolio_auto_policy_max_corr_cluster_pct_ck",
        ),
        CheckConstraint(
            "rebalance_band_pct BETWEEN 0 AND 100",
            name="portfolio_auto_policy_rebalance_band_pct_ck",
        ),
        CheckConstraint(
            "min_rebalance_notional >= 1",
            name="portfolio_auto_policy_min_rebalance_notional_ck",
        ),
        CheckConstraint(
            "rotation_min_edge_bps >= 0",
            name="portfolio_auto_policy_rotation_min_edge_bps_ck",
        ),
        CheckConstraint(
            "max_rotations_per_day BETWEEN 0 AND 100",
            name="portfolio_auto_policy_max_rotations_per_day_ck",
        ),
    )

    account_id: Mapped[str] = mapped_column(
        "account_id",
        String,
        ForeignKey(
            "investment_accounts.id",
            ondelete="CASCADE",
            name="portfolio_auto_policy_account_fkey",
        ),
        primary_key=True,
    )
    enabled: Mapped[bool] = mapped_column(
        "enabled", Boolean, nullable=False, default=False, server_default="false"
    )
    reference_capital: Mapped[float] = mapped_column(
        "reference_capital", Float, nullable=False, default=100_000.0,
        server_default="100000",
    )
    profit_reinvest_enabled: Mapped[bool] = mapped_column(
        "profit_reinvest_enabled", Boolean, nullable=False, default=False,
        server_default="false",
    )
    profit_reinvest_threshold_pct: Mapped[float] = mapped_column(
        "profit_reinvest_threshold_pct", Float, nullable=False, default=25.0,
        server_default="25",
    )
    profit_reinvest_hysteresis_pct: Mapped[float] = mapped_column(
        "profit_reinvest_hysteresis_pct", Float, nullable=False, default=5.0,
        server_default="5",
    )
    profit_reinvest_max_increment_pct: Mapped[float] = mapped_column(
        "profit_reinvest_max_increment_pct", Float, nullable=False, default=50.0,
        server_default="50",
    )
    max_risk_per_trade_pct: Mapped[float] = mapped_column(
        "max_risk_per_trade_pct", Float, nullable=False
    )
    max_position_pct: Mapped[float] = mapped_column("max_position_pct", Float, nullable=False)
    risk_budget_pct: Mapped[float] = mapped_column("risk_budget_pct", Float, nullable=False)
    buy_notional_min: Mapped[float] = mapped_column("buy_notional_min", Float, nullable=False)
    buy_notional_max: Mapped[float] = mapped_column("buy_notional_max", Float, nullable=False)
    sell_notional_min: Mapped[float] = mapped_column("sell_notional_min", Float, nullable=False)
    sell_notional_max: Mapped[float | None] = mapped_column(
        "sell_notional_max", Float, nullable=True
    )
    portfolio_gross_max: Mapped[float | None] = mapped_column(
        "portfolio_gross_max", Float, nullable=True
    )
    cash_reserve_min: Mapped[float] = mapped_column(
        "cash_reserve_min", Float, nullable=False, default=0.0, server_default="0"
    )
    # 072 — cupos BUY día/semana (None = desactivado).
    buy_notional_day_max: Mapped[float | None] = mapped_column(
        "buy_notional_day_max", Float, nullable=True
    )
    buy_notional_week_max: Mapped[float | None] = mapped_column(
        "buy_notional_week_max", Float, nullable=True
    )
    max_open_positions: Mapped[int] = mapped_column("max_open_positions", Integer, nullable=False)
    target_positions: Mapped[int] = mapped_column(
        "target_positions", Integer, nullable=False, default=6, server_default="6"
    )
    max_sector_exposure_pct: Mapped[float] = mapped_column(
        "max_sector_exposure_pct", Float, nullable=False
    )
    max_single_name_pct: Mapped[float] = mapped_column(
        "max_single_name_pct", Float, nullable=False
    )
    min_names_target: Mapped[int] = mapped_column("min_names_target", Integer, nullable=False)
    max_pairwise_correlation: Mapped[float] = mapped_column(
        "max_pairwise_correlation", Float, nullable=False, default=0.80,
        server_default="0.8",
    )
    correlation_lookback_days: Mapped[int] = mapped_column(
        "correlation_lookback_days", Integer, nullable=False, default=60,
        server_default="60",
    )
    correlation_min_observations: Mapped[int] = mapped_column(
        "correlation_min_observations", Integer, nullable=False, default=40,
        server_default="40",
    )
    correlation_cluster_threshold: Mapped[float] = mapped_column(
        "correlation_cluster_threshold", Float, nullable=False, default=0.60,
        server_default="0.6",
    )
    max_correlation_cluster_exposure_pct: Mapped[float] = mapped_column(
        "max_correlation_cluster_exposure_pct", Float, nullable=False, default=40.0,
        server_default="40",
    )
    rebalance_band_pct: Mapped[float] = mapped_column(
        "rebalance_band_pct", Float, nullable=False, default=5.0,
        server_default="5",
    )
    min_rebalance_notional: Mapped[float] = mapped_column(
        "min_rebalance_notional", Float, nullable=False, default=50.0,
        server_default="50",
    )
    rotation_min_edge_bps: Mapped[float] = mapped_column(
        "rotation_min_edge_bps", Float, nullable=False, default=20.0,
        server_default="20",
    )
    max_rotations_per_day: Mapped[int] = mapped_column(
        "max_rotations_per_day", Integer, nullable=False, default=2,
        server_default="2",
    )
    auto_adopt_top_rank: Mapped[int] = mapped_column(
        "auto_adopt_top_rank", Integer, nullable=False, default=1, server_default="1"
    )
    auto_rotate_on_degrade: Mapped[bool] = mapped_column(
        "auto_rotate_on_degrade",
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
    require_lab_validated: Mapped[bool] = mapped_column(
        "require_lab_validated",
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
    feedback_mode: Mapped[str] = mapped_column(
        "feedback_mode", String, nullable=False, default="governed", server_default="governed"
    )
    armed_at: Mapped[datetime | None] = mapped_column(
        "armed_at", DateTime(timezone=True), nullable=True
    )
    actor: Mapped[str | None] = mapped_column("actor", String, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=True
    )
    version: Mapped[int] = mapped_column(
        "version", Integer, nullable=False, default=1, server_default="1"
    )


class PortfolioAutoPolicySavedRow(Base):
    """Biblioteca de políticas AUTO guardadas (migración 073 · Fase 3 esqueleto).

    Distinta de la política activa (``portfolio_auto_policy``).
    """

    __tablename__ = "portfolio_auto_policy_saved"
    __table_args__ = (
        Index("ix_portfolio_auto_policy_saved_account_id", "account_id"),
    )

    id: Mapped[str] = mapped_column("id", String, primary_key=True)
    account_id: Mapped[str] = mapped_column(
        "account_id",
        String,
        ForeignKey(
            "investment_accounts.id",
            ondelete="CASCADE",
            name="portfolio_auto_policy_saved_account_fkey",
        ),
        nullable=False,
    )
    name: Mapped[str] = mapped_column("name", String, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column("payload", JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=True
    )
    actor: Mapped[str | None] = mapped_column("actor", String, nullable=True)
    notes: Mapped[str | None] = mapped_column("notes", Text, nullable=True)


class PortfolioAutoAutonomyStateRow(Base):
    """Estado durable de autonomía, checkpoints e idempotencia (migración 076)."""

    __tablename__ = "portfolio_auto_autonomy_state"

    account_id: Mapped[str] = mapped_column(
        "account_id",
        String,
        ForeignKey(
            "investment_accounts.id",
            ondelete="CASCADE",
            name="portfolio_auto_autonomy_state_account_fkey",
        ),
        primary_key=True,
    )
    payload: Mapped[dict[str, Any]] = mapped_column(
        "payload", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    updated_at: Mapped[datetime] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    version: Mapped[int] = mapped_column(
        "version", Integer, nullable=False, default=0, server_default="0"
    )


class PortfolioAutoFeedbackEventRow(Base):
    """Auditoría append-only del bucle de realimentación cartera AUTO (migración 070)."""

    __tablename__ = "portfolio_auto_feedback_events"
    __table_args__ = (
        # Coincide con 070: índice compuesto (account_id, created_at), no solo account_id.
        Index(
            "ix_portfolio_auto_feedback_events_account_created",
            "account_id",
            "created_at",
        ),
    )

    id: Mapped[str] = mapped_column("id", String, primary_key=True)
    account_id: Mapped[str] = mapped_column(
        "account_id",
        String,
        ForeignKey(
            "investment_accounts.id",
            ondelete="CASCADE",
            name="portfolio_auto_feedback_events_account_fkey",
        ),
        nullable=False,
    )
    signal: Mapped[str] = mapped_column("signal", String, nullable=False)
    action: Mapped[str] = mapped_column("action", String, nullable=False)
    applied: Mapped[bool] = mapped_column("applied", Boolean, nullable=False)
    reason: Mapped[str] = mapped_column("reason", String, nullable=False)
    instrument_id: Mapped[str | None] = mapped_column("instrument_id", String, nullable=True)
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id", String, nullable=True
    )
    payload: Mapped[dict[str, Any] | None] = mapped_column("payload", JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class PortfolioAutoFeedbackStateRow(Base):
    """Snapshot compacto del fold de realimentación (migración 071)."""

    __tablename__ = "portfolio_auto_feedback_state"

    account_id: Mapped[str] = mapped_column(
        "account_id",
        String,
        ForeignKey(
            "investment_accounts.id",
            ondelete="CASCADE",
            name="portfolio_auto_feedback_state_account_fkey",
        ),
        primary_key=True,
    )
    state: Mapped[dict[str, Any]] = mapped_column("state", JSONB, nullable=False)
    folded_through_event_id: Mapped[str | None] = mapped_column(
        "folded_through_event_id", String, nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=True
    )
    version: Mapped[int] = mapped_column(
        "version", Integer, nullable=False, default=1, server_default="1"
    )


class AdaptiveGateStateRow(Base):
    """AUTO-15 (V2.56) — la racha de fallos del sink del gate Adaptive, durable.

    El gate de evidencia de ``AUTO-13`` juzga su propia salud con un contador de fallos
    consecutivos del sink y un ancla de antigüedad del journal. El ancla era durable; el
    contador vivía en la MEMORIA del proceso, así que un reinicio devolvía la racha a ``0`` y
    el sistema volvía a creerse sano (o al revés: olvidaba que iba a ``STALE``).

    Una fila por ``(account_id, engine_id)`` con ``sink_failures`` (CONSECUTIVOS: un éxito lo
    resetea), ``last_failure_at``, ``last_success_at`` y ``updated_at``. Sin fila ⇒ no hay
    constancia durable de fallos (racha 0): la ausencia es información, nunca un cero
    fabricado. El reset del éxito solo escribe ``WHERE sink_failures > 0``, de modo que un
    despliegue sano no paga una escritura por tick.
    """

    __tablename__ = "adaptive_gate_state"
    __table_args__ = (
        Index("adaptive_gate_state_account_failures_idx", "account_id", "sink_failures"),
    )

    account_id: Mapped[str] = mapped_column("account_id", String, primary_key=True)
    engine_id: Mapped[str] = mapped_column("engine_id", String, primary_key=True)
    sink_failures: Mapped[int] = mapped_column(
        "sink_failures", Integer, nullable=False, default=0, server_default="0"
    )
    last_failure_at: Mapped[datetime | None] = mapped_column(
        "last_failure_at", DateTime(timezone=True), nullable=True
    )
    last_success_at: Mapped[datetime | None] = mapped_column(
        "last_success_at", DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=True
    )


class AutoExitOrderRow(Base):
    """V2.43.3 — INTENT de salida con identidad duradera (``exit_order_id``).

    El intermedio que faltaba entre el ``ExitPlan`` y el ``execution_id`` (que es por
    FILL): sobrevive a decisión → reserva → orden → fills parciales → reintento →
    reinicio. Antes la identidad de una salida era ``exit:{engine}:{symbol}:{seq}`` con
    ``seq`` de un contador de proceso que volvía a 0 en cada arranque, así que un reinicio
    podía REUTILIZAR (y por tanto actualizar) una reserva histórica.

    ``state`` recorre ``INTENT``/``RESERVED``/``EMITTED``/``PARTIAL``/``FILLED``/
    ``EMERGENCY``/``ABANDONED`` como String (convención enum-igual del repo, sin ENUM DDL).
    ``emergency`` marca el intent que se persiste cuando la reserva NO llega a ser durable:
    una salida protectora nunca se queda sin identidad (política B de la auditoría).
    """

    __tablename__ = "auto_exit_orders"
    __table_args__ = (
        Index("auto_exit_orders_account_state_idx", "account_id", "state"),
        Index("auto_exit_orders_account_instrument_idx", "account_id", "instrument_id"),
    )

    exit_order_id: Mapped[str] = mapped_column("exit_order_id", String, primary_key=True)
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    engine_id: Mapped[str | None] = mapped_column("engine_id", String, nullable=True)
    instrument_id: Mapped[str | None] = mapped_column("instrument_id", String, nullable=True)
    side: Mapped[str | None] = mapped_column("side", String(16), nullable=True)
    requested_qty: Mapped[Decimal | None] = mapped_column(
        "requested_qty", Numeric(18, 6), nullable=True
    )
    filled_qty: Mapped[Decimal] = mapped_column(
        "filled_qty", Numeric(18, 6), nullable=False, default=0, server_default="0"
    )
    remaining_qty: Mapped[Decimal] = mapped_column(
        "remaining_qty", Numeric(18, 6), nullable=False, default=0, server_default="0"
    )
    reservation_id: Mapped[str | None] = mapped_column("reservation_id", String, nullable=True)
    venue_order_id: Mapped[str | None] = mapped_column("venue_order_id", String, nullable=True)
    state: Mapped[str] = mapped_column(
        "state", String(32), nullable=False, default="INTENT", server_default="INTENT"
    )
    emergency: Mapped[bool] = mapped_column(
        "emergency", Boolean, nullable=False, default=False, server_default=text("false")
    )
    reason: Mapped[str | None] = mapped_column("reason", String, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        "updated_at", DateTime(timezone=True), nullable=True
    )
    # V2.47 — ciclo financiero del intent (migración 044). Nullable: filas previas a 2.47
    # no tienen ciclo conocido (``NULL`` ≠ fabricado).
    cycle_id: Mapped[str | None] = mapped_column("cycle_id", String, nullable=True)


# ── V2.88 / TOP3 cross-asset — oportunidades (activos) decididas por AUTO ──
# Migración 052_top3_opportunities. A DIFERENCIA de ``instrument_strategy_tops``
# (per-instrumento, FK instruments.id, clave natural (instrument_id, timeframe)), ésta
# es UNA instantánea cross-asset por ``run_id``: "qué 3 activos decidió AUTO y por qué".
# ``asset_id`` NO es FK a instruments: el TOP3 cruza activos y no está subordinado a un
# instrumento (la migración 041 mantuvo la clave natural de instrument_strategy_tops).


class AutoOpsJobRow(Base):
    """Cola durable de trabajos operativos (``estudio_daily`` / ``dia_d_replay``).

    ``status`` recorre ``queued → running → completed|failed``. El índice único
    **parcial** ``auto_ops_jobs_active_job_key`` sobre
    ``(kind, coalesce(account_id,''), day)`` impide dos jobs ACTIVOS del mismo trabajo:
    un terminado libera el hueco para una reejecución manual declarada.
    ``progress``/``result`` son JSONB; un hueco se declara vacío, nunca se rellena.
    """

    __tablename__ = "auto_ops_jobs"
    __table_args__ = (
        Index("auto_ops_jobs_kind_day_idx", "kind", "day"),
        Index("auto_ops_jobs_account_created_idx", "account_id", "created_at"),
        Index(
            "auto_ops_jobs_active_job_key",
            "kind",
            text("coalesce(account_id, '')"),
            "day",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column("kind", String, nullable=False)
    status: Mapped[str] = mapped_column("status", String, nullable=False)
    day: Mapped[str] = mapped_column("day", String, nullable=False)
    account_id: Mapped[str | None] = mapped_column("account_id", String, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    progress: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column("error", String, nullable=True)
    attempt: Mapped[int] = mapped_column("attempt", Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(
        "started_at", DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        "finished_at", DateTime(timezone=True), nullable=True
    )
    heartbeat_at: Mapped[datetime | None] = mapped_column(
        "heartbeat_at", DateTime(timezone=True), nullable=True
    )


class DiaDSimRunRow(Base):
    """Cola de runs async del Sim Walk (ADR-056 S3 · migración 074).

    Una corrida activa por ``account_id`` (índice único parcial). Dinero VIRTUAL;
    no escribe política activa ni libro durable.
    """

    __tablename__ = "dia_d_sim_runs"
    __table_args__ = (
        Index("dia_d_sim_runs_account_created_idx", "account_id", "created_at"),
        Index("dia_d_sim_runs_status_idx", "status"),
        Index(
            "dia_d_sim_runs_active_account_key",
            "account_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column("account_id", String, nullable=False)
    status: Mapped[str] = mapped_column("status", String, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    progress: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column("error", String, nullable=True)
    input_hash: Mapped[str | None] = mapped_column("input_hash", String, nullable=True)
    attempt: Mapped[int] = mapped_column("attempt", Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(
        "started_at", DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        "finished_at", DateTime(timezone=True), nullable=True
    )
    heartbeat_at: Mapped[datetime | None] = mapped_column(
        "heartbeat_at", DateTime(timezone=True), nullable=True
    )


class InstrumentSectorObservationRow(Base):
    """Observación fechada de sector por instrumento (PIT fail-closed).

    ``as_of`` es la fecha a la que la observación era conocida; el Sim Walk
    resuelve la más reciente con ``as_of <= t0``. Nunca se usa como sustituto
    el ``instruments.sector`` actual.
    """

    __tablename__ = "instrument_sector_observations"
    __table_args__ = (
        UniqueConstraint(
            "instrument_id",
            "as_of",
            name="instrument_sector_observations_instrument_as_of_key",
        ),
        Index(
            "instrument_sector_observations_instrument_as_of_idx",
            "instrument_id",
            "as_of",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id",
        ForeignKey("instruments.id", ondelete="CASCADE"),
        nullable=False,
    )
    as_of: Mapped[date] = mapped_column("as_of", Date, nullable=False)
    sector: Mapped[str] = mapped_column("sector", String, nullable=False)
    source: Mapped[str] = mapped_column("source", String, nullable=False)
    source_reference: Mapped[str] = mapped_column(
        "source_reference", String, nullable=False
    )
    source_version: Mapped[str] = mapped_column(
        "source_version", String, nullable=False
    )
    retrieved_at: Mapped[datetime] = mapped_column(
        "retrieved_at", DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class Top3OpportunityRow(Base):
    """Un slot del TOP3 cross-asset (activo) con sus componentes explicables."""

    __tablename__ = "top3_opportunities"
    __table_args__ = (
        Index("top3_opportunities_run_id_idx", "run_id"),
        Index("top3_opportunities_run_rank_idx", "run_id", "rank"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column("run_id", String, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    asset_id: Mapped[str] = mapped_column("asset_id", String, nullable=False)
    combined: Mapped[float] = mapped_column(Float, nullable=False)
    components: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # V2.88.153 — identidad ADITIVA y nullable de la estrategia que ganó el slot. Sin
    # backfill: las fotos anteriores a la migración 057 quedan ``NULL`` y se leen como
    # desconocidas (la UI lo declara). Nunca se deduce del ticker ni del rank.
    strategy_preset_key: Mapped[str | None] = mapped_column(
        "strategy_preset_key", String, nullable=True
    )
    strategy_version: Mapped[str | None] = mapped_column(
        "strategy_version", String, nullable=True
    )
    regime: Mapped[str | None] = mapped_column("regime", String, nullable=True)
    reasons: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class EstudioDailyProposalRow(Base):
    """Propuesta diaria ESTUDIO con identidad durable (handoff propuesta → ciclo).

    Migración 058. Una fila por ``(cuenta, día, instrumento)`` en estado
    ``proposed``; al consumirse conserva el ``cycle_id`` que la adoptó. Es el puente
    que permite demostrar ``señal → plan → reserva → orden → fill → posición →
    salida → cierre`` con los MISMOS identificadores, sin inferir por símbolo.
    """

    __tablename__ = "estudio_daily_proposals"
    __table_args__ = (
        Index(
            "estudio_daily_proposals_pending_key",
            "account_id",
            "day",
            "instrument_id",
            unique=True,
            postgresql_where=text("status = 'proposed'"),
        ),
        Index(
            "estudio_daily_proposals_decision_key",
            "decision_id",
            unique=True,
            postgresql_where=text("decision_id IS NOT NULL"),
        ),
        Index("estudio_daily_proposals_account_bar_idx", "account_id", "bar_date"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    account_id: Mapped[str] = mapped_column("account_id", String, nullable=False)
    day: Mapped[str] = mapped_column("day", String, nullable=False)
    instrument_id: Mapped[str] = mapped_column(
        "instrument_id", String, nullable=False
    )
    symbol: Mapped[str | None] = mapped_column("symbol", String, nullable=True)
    #: Identidad DURABLE del plan (``TradePlan.decisionId``); ``NULL`` si no la declara.
    decision_id: Mapped[str | None] = mapped_column(
        "decision_id", String, nullable=True
    )
    signal_id: Mapped[str | None] = mapped_column(
        "signal_id", String, nullable=True
    )
    strategy_definition_id: Mapped[str | None] = mapped_column(
        "strategy_definition_id", String, nullable=True
    )
    strategy_version: Mapped[int | None] = mapped_column(
        "strategy_version", Integer, nullable=True
    )
    preset_key: Mapped[str | None] = mapped_column("preset_key", String, nullable=True)
    #: Día de la VELA de la propuesta (``asOfBarDate``): la frescura REAL del plan.
    bar_date: Mapped[str | None] = mapped_column("bar_date", String, nullable=True)
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column("status", String, nullable=False)
    consumed_cycle_id: Mapped[str | None] = mapped_column(
        "consumed_cycle_id", String, nullable=True
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        "consumed_at", DateTime(timezone=True), nullable=True
    )
    reason: Mapped[str | None] = mapped_column("reason", String, nullable=True)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column("updated_at", DateTime(timezone=True))


class StrategyVerificationRunRow(Base):
    """ADR-050 — índice durable de runs de verificación periódica de estrategia.

    El artefacto as-run (JSON) sigue siendo la fuente de verdad de la medición; esta tabla es
    el **índice consultable**: qué se midió, con qué perfil, qué veredicto salió y con qué
    identidad de medición (``measurement_hash``), que es estable entre rejuegos porque NO
    incluye ``meta.generatedAt``.

    ``kind`` separa los dos relojes: ``epoch`` (no solapada, la que decide) y ``rolling``
    (ventana móvil, solo historial). La unicidad por ``(account_id, profile_id, kind, day,
    to_day)`` impide contar dos veces la misma época; un run sellado nunca se reescribe.
    """

    __tablename__ = "strategy_verification_runs"
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "profile_id",
            "kind",
            "day",
            "to_day",
            name="strategy_verification_runs_natural_key",
        ),
        Index(
            "strategy_verification_runs_account_day_idx",
            "account_id",
            "profile_id",
            "day",
        ),
    )

    id: Mapped[str] = mapped_column("id", String, primary_key=True)
    account_id: Mapped[str] = mapped_column(
        "account_id",
        String,
        ForeignKey(
            "investment_accounts.id",
            ondelete="CASCADE",
            name="strategy_verification_runs_account_fkey",
        ),
        nullable=False,
    )
    profile_id: Mapped[str] = mapped_column("profile_id", String, nullable=False)
    profile_hash: Mapped[str] = mapped_column("profile_hash", String, nullable=False)
    kind: Mapped[str] = mapped_column("kind", String, nullable=False)
    day: Mapped[date] = mapped_column("day", Date, nullable=False)
    to_day: Mapped[date] = mapped_column("to_day", Date, nullable=False)
    measurement_hash: Mapped[str] = mapped_column(
        "measurement_hash", String, nullable=False
    )
    verdict: Mapped[str] = mapped_column("verdict", String, nullable=False)
    strategy_version: Mapped[str | None] = mapped_column(
        "strategy_version", String, nullable=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column("created_at", DateTime(timezone=True))


class DiaDStudyFeedbackJournalRow(Base):
    """Diario durable de realimentación automática del viaje DÍA-D (migración 082)."""

    __tablename__ = "dia_d_study_feedback_journal"
    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "action",
            name="uq_dia_d_study_feedback_journal_run_action",
        ),
        Index(
            "ix_dia_d_study_feedback_journal_account_created",
            "account_id",
            "created_at",
        ),
        Index("ix_dia_d_study_feedback_journal_run", "run_id"),
    )

    id: Mapped[str] = mapped_column("id", String, primary_key=True)
    account_id: Mapped[str] = mapped_column(
        "account_id",
        String,
        ForeignKey(
            "investment_accounts.id",
            ondelete="CASCADE",
            name="dia_d_study_feedback_journal_account_fkey",
        ),
        nullable=False,
    )
    run_id: Mapped[str] = mapped_column("run_id", String, nullable=False)
    instrument_id: Mapped[str] = mapped_column("instrument_id", String, nullable=False)
    symbol: Mapped[str] = mapped_column("symbol", String, nullable=False)
    experiment: Mapped[str] = mapped_column("experiment", String, nullable=False)
    action: Mapped[str] = mapped_column("action", String, nullable=False)
    why: Mapped[str] = mapped_column("why", Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
    )

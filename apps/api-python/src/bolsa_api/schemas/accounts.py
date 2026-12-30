"""DTOs HTTP de cuentas de trading/DEMO."""

from decimal import Decimal
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    WithJsonSchema,
    model_validator,
)

# Fase 2.3b (auditoría externa): el DTO guarda ``Decimal`` internamente y **serializa
# como número JSON**, no como string. ``PlainSerializer(float)`` mantiene el contrato HTTP
# actual (``schema.d.ts`` espera ``number``) y los dos ``WithJsonSchema`` fijan el tipo en
# validación y serialización para que OpenAPI no lo degrade a string.
Money = Annotated[
    Decimal,
    PlainSerializer(float, return_type=float, when_used="json"),
    WithJsonSchema({"type": "number"}, mode="validation"),
    WithJsonSchema({"type": "number"}, mode="serialization"),
]



class CommissionProfileDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    preset_id: str = Field(alias="presetId")
    label: str
    stock_commission_pct: float = Field(alias="stockCommissionPct", ge=0, allow_inf_nan=False)
    stock_commission_min: Money = Field(
        alias="stockCommissionMin", ge=0, allow_inf_nan=False
    )
    stock_commission_max: Money | None = Field(
        alias="stockCommissionMax", ge=0, allow_inf_nan=False
    )
    vat_on_commission_pct: float = Field(
        alias="vatOnCommissionPct", ge=0, allow_inf_nan=False
    )
    fx_conversion_pct: float = Field(alias="fxConversionPct", ge=0, allow_inf_nan=False)
    custody_annual_pct: float | None = Field(
        alias="custodyAnnualPct", ge=0, allow_inf_nan=False
    )

    @model_validator(mode="after")
    def max_commission_cannot_be_below_min(self) -> Self:
        """Inviolable: un tope máximo menor que el mínimo sería un contrato absurdo."""
        if (
            self.stock_commission_max is not None
            and self.stock_commission_max < self.stock_commission_min
        ):
            raise ValueError(
                "stockCommissionMax must be >= stockCommissionMin "
                f"({self.stock_commission_max} < {self.stock_commission_min})"
            )
        return self


class TaxProfileDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    jurisdiction: str
    cost_basis_method: str = Field(alias="costBasisMethod")
    stamp_duty_buy_pct: float = Field(alias="stampDutyBuyPct", ge=0, allow_inf_nan=False)
    dividend_withholding_pct: float = Field(
        alias="dividendWithholdingPct", ge=0, allow_inf_nan=False
    )
    capital_gains_tax_pct: float | None = Field(
        alias="capitalGainsTaxPct", ge=0, allow_inf_nan=False
    )
    fiscal_year_start_month: int = Field(alias="fiscalYearStartMonth")

    @model_validator(mode="after")
    def fiscal_year_start_month_in_range(self) -> Self:
        """Inviolable: el mes de inicio del año fiscal debe ser un mes válido [1,12]."""
        if not 1 <= self.fiscal_year_start_month <= 12:
            raise ValueError(
                "fiscalYearStartMonth must be in [1,12] "
                f"(got {self.fiscal_year_start_month})"
            )
        return self


class AccountSettingsDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    commission: CommissionProfileDto
    tax: TaxProfileDto
    notes: str | None = None


class InvestmentAccountDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    id: str
    user_id: str | None = Field(alias="userId")
    name: str
    description: str | None = None
    type: str
    status: str
    currency: str
    base_currency: str = Field(alias="baseCurrency")
    initial_deposit: Money = Field(alias="initialDeposit")
    leverage: float
    margin_call_level_pct: float | None = Field(alias="marginCallLevelPct")
    is_default: bool = Field(alias="isDefault")
    settings: AccountSettingsDto | None = None
    active_profile_id: str | None = Field(default=None, alias="activeProfileId")
    created_at: str = Field(alias="createdAt")
    updated_at: str = Field(alias="updatedAt")
    last_activity_at: str | None = Field(alias="lastActivityAt")
    strategy_definition_id: str | None = Field(default=None, alias="strategyDefinitionId")
    source_backtest_run_id: str | None = Field(default=None, alias="sourceBacktestRunId")
    lab_evidence: dict[str, Any] | None = Field(default=None, alias="labEvidence")
    operating_book: dict[str, Any] | None = Field(default=None, alias="operatingBook")


class InvestmentPortfolioDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    id: str
    account_id: str = Field(alias="accountId")
    legacy_portfolio_id: str | None = Field(alias="legacyPortfolioId")
    name: str
    description: str | None
    strategy_tag: str | None = Field(alias="strategyTag")
    sort_order: int = Field(alias="sortOrder")
    is_default: bool = Field(alias="isDefault")


class AccountSummaryDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    account: InvestmentAccountDto
    default_portfolio: InvestmentPortfolioDto = Field(alias="defaultPortfolio")
    cash: Money
    total_market_value: Money = Field(alias="totalMarketValue")
    total_cost: Money = Field(alias="totalCost")
    total_unrealized_pnl: Money = Field(alias="totalUnrealizedPnl")
    total_equity: Money = Field(alias="totalEquity")
    margin_used: Money = Field(alias="marginUsed")
    free_margin: Money = Field(alias="freeMargin")
    margin_level_pct: float | None = Field(alias="marginLevelPct")
    positions_count: int = Field(alias="positionsCount")
    # F4: P&L realizado AGREGADO de todo el historial (base canónica tax report).
    # Opcional/nullable: ``None`` = fuente no disponible → «Sin dato todavía», NUNCA 0.
    # Política (H3, v2.88.106): SOLO la vista de detalle (``GetAccountSummary``) lo
    # rellena; la LISTA (``ListAccountSummaries``) lo deja en ``None`` a propósito.
    total_realized_pnl: Money | None = Field(default=None, alias="totalRealizedPnl")


class LedgerEntryDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    id: str
    account_id: str = Field(alias="accountId")
    portfolio_id: str | None = Field(alias="portfolioId")
    type: str
    amount: Money
    currency: str
    balance_after: Money = Field(alias="balanceAfter")
    instrument_id: str | None = Field(alias="instrumentId")
    symbol: str | None
    quantity: float | None
    price: Money | None
    reference_type: str | None = Field(alias="referenceType")
    reference_id: str | None = Field(alias="referenceId")
    description: str | None
    executed_at: str = Field(alias="executedAt")


class CreateAccountInvestorProfileDto(BaseModel):
    """Payload opcional del wizard: crea perfil ART-PROFILE y lo asigna a la cuenta."""

    model_config = ConfigDict(populate_by_name=True)

    name: str | None = None
    horizon: str = "swing"
    objectives: list[str] = Field(default_factory=lambda: ["growth"])
    risk_tolerance: str = Field(default="moderate", alias="riskTolerance")
    experience: str = "intermediate"
    max_acceptable_loss_pct: float | None = Field(
        default=None,
        alias="maxAcceptableLossPct",
        ge=0,
        le=100,
        allow_inf_nan=False,
    )
    acknowledge_risk_mismatch: bool = Field(
        default=False, alias="acknowledgeRiskMismatch"
    )
    notes: str | None = None
    suggested_policy_template_id: str | None = Field(
        default=None, alias="suggestedPolicyTemplateId"
    )
    selected_policy_template_id: str | None = Field(
        default=None, alias="selectedPolicyTemplateId"
    )


class CreateInvestmentAccountDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    description: str | None = None
    currency: str = "EUR"
    base_currency: str = Field(default="EUR", alias="baseCurrency")
    initial_deposit: Money = Field(
        alias="initialDeposit",
        default=Decimal("100000.0"),
        # El default de un ``Decimal`` se emitiría como cadena en el JSON Schema
        # mientras el campo declara ``type: number``; se fija el literal numérico
        # para que el contrato publicado queda coherente.
        json_schema_extra={"default": 100000.0},
        ge=0,
        allow_inf_nan=False,
    )
    leverage: float = Field(1.0, gt=0, allow_inf_nan=False)
    margin_call_level_pct: float | None = Field(
        alias="marginCallLevelPct", default=100.0, ge=0, allow_inf_nan=False
    )
    portfolio_name: str | None = Field(alias="portfolioName", default=None)
    portfolio_description: str | None = Field(alias="portfolioDescription", default=None)
    strategy_tag: str | None = Field(alias="strategyTag", default="core")
    settings: AccountSettingsDto | None = None
    commission_preset_id: str | None = Field(alias="commissionPresetId", default=None)
    active_profile_id: str | None = Field(default=None, alias="activeProfileId")
    investor_profile: CreateAccountInvestorProfileDto | None = Field(
        default=None, alias="investorProfile"
    )
    acknowledge_risk_mismatch: bool = Field(
        default=False, alias="acknowledgeRiskMismatch"
    )


class UpdateAccountSettingsDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    settings: AccountSettingsDto


class UpdateInvestmentAccountDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str | None = None
    description: str | None = None


class AccountsResponseDto(BaseModel):
    data: list[InvestmentAccountDto]


class AccountResponseDto(BaseModel):
    data: InvestmentAccountDto


class AccountSummaryResponseDto(BaseModel):
    data: AccountSummaryDto


class AccountSummariesResponseDto(BaseModel):
    data: list[AccountSummaryDto]


class LedgerResponseDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    data: list[LedgerEntryDto]
    # P1-03 — Σ de comisiones de OPERACIONES de todo el histórico de la cuenta
    # (excluye custodia, igual que `total_fees_for_account`). Aditivo: la página
    # de `data` no permite sumar el total, así que el agregado lo da el servidor.
    trade_fees_total: Money = Field(alias="tradeFeesTotal")


class RealizedGainLineDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    id: str
    instrument_id: str = Field(alias="instrumentId")
    symbol: str
    sell_transaction_id: str = Field(alias="sellTransactionId")
    executed_at: str = Field(alias="executedAt")
    quantity: float
    sell_price: Money = Field(alias="sellPrice")
    proceeds: Money
    cost_basis: Money = Field(alias="costBasis")
    realized_gain: Money = Field(alias="realizedGain")
    method: str
    acquisition_dates: list[str] = Field(alias="acquisitionDates")


class UnrealizedGainLineDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    instrument_id: str = Field(alias="instrumentId")
    symbol: str
    quantity: float
    avg_cost: Money = Field(alias="avgCost")
    market_price: Money | None = Field(alias="marketPrice")
    cost_basis: Money = Field(alias="costBasis")
    market_value: Money | None = Field(alias="marketValue")
    unrealized_gain: Money | None = Field(alias="unrealizedGain")


class TaxReportSummaryDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    account_id: str = Field(alias="accountId")
    currency: str
    method: str
    jurisdiction: str
    year: int
    period_label: str = Field(alias="periodLabel")
    realized_lines: list[RealizedGainLineDto] = Field(alias="realizedLines")
    total_gains: Money = Field(alias="totalGains")
    total_losses: Money = Field(alias="totalLosses")
    net_realized_gain: Money = Field(alias="netRealizedGain")
    estimated_tax_liability: Money | None = Field(alias="estimatedTaxLiability")
    unrealized_lines: list[UnrealizedGainLineDto] = Field(alias="unrealizedLines")
    total_unrealized_gain: Money | None = Field(alias="totalUnrealizedGain")
    fees_paid_total: Money = Field(alias="feesPaidTotal")
    dividend_withholding_pct: float = Field(alias="dividendWithholdingPct")
    open_position_count: int = Field(alias="openPositionCount")


class TaxReportResponseDto(BaseModel):
    data: TaxReportSummaryDto


class DepositCashDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)

    # P2.7: dinero en movimiento (alimenta deposit → ledger). Estricto: >0 y sin
    # NaN/Inf (mismo contrato que TradeRequestDto desde F1/M4).
    amount: Money = Field(gt=0, allow_inf_nan=False)
    note: str | None = None
    # A-2 (R-7): idempotencia de movimientos. Obligatoria (R-10 F1): sin clave no
    # se permite el depósito, para que un retry HTTP no cree una 2ª operación.
    # R-11 C2: validación estricta end-to-end — longitud 16–128 y sin whitespace
    # exterior (str_strip_whitespace convierte `""`/`"   "` en vacío → min_length→422).
    idempotency_key: str = Field(
        alias="idempotencyKey", min_length=16, max_length=128
    )


class WithdrawCashDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)

    amount: Money = Field(gt=0, allow_inf_nan=False)
    note: str | None = None
    # R-11 C2: idempotency_key obligatoria, 16–128 chars, sin whitespace (ver DepositCashDto).
    idempotency_key: str = Field(
        alias="idempotencyKey", min_length=16, max_length=128
    )


class CashMovementResultDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    id: str
    account_id: str = Field(alias="accountId")
    portfolio_id: str = Field(alias="portfolioId")
    kind: str
    amount: Money
    currency: str
    balance_after: Money = Field(alias="balanceAfter")
    executed_at: str = Field(alias="executedAt")
    description: str | None = None


class CashMovementResponseDto(BaseModel):
    data: CashMovementResultDto


class SendDailyOpsDigestDto(BaseModel):
    """R3/R4 — envío manual del digest HTML (+ PDF opcional)."""

    model_config = ConfigDict(populate_by_name=True)

    as_of: str | None = Field(default=None, alias="asOf")
    instrument_ids: list[str] | None = Field(default=None, alias="instrumentIds")
    notify_email: str | None = Field(default=None, alias="notifyEmail")
    notify_digest_enabled: bool = Field(default=True, alias="notifyDigestEnabled")
    attach_pdf: bool | None = Field(default=None, alias="attachPdf")


class DailyOpsDigestNotifyDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    digest_enabled: bool = Field(alias="digestEnabled")
    sent: bool
    skipped_reason: str | None = Field(default=None, alias="skippedReason")
    as_of: str | None = Field(default=None, alias="asOf")
    pdf_attached: bool = Field(default=False, alias="pdfAttached")


class DailyOpsDigestNotifyResponseDto(BaseModel):
    data: DailyOpsDigestNotifyDto


class DecisionBoardBucketCountsDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    pending_confirm: int = Field(alias="pendingConfirm")
    vetoed: int
    deferred: int
    auto_waiting: int = Field(alias="autoWaiting")
    total: int


class DecisionSessionViewDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    session_id: str = Field(alias="sessionId")
    kind: str
    status: str
    instrument_id: str = Field(alias="instrumentId")
    symbol: str | None = None
    decision_id: str | None = Field(default=None, alias="decisionId")
    created_at: str = Field(alias="createdAt")
    gate: str
    # Ciclo 4.9 — echo thin; dict libre (sin contract:gen). Ausente → Hoy heurística.
    trade_plan: dict[str, Any] | None = Field(default=None, alias="tradePlan")
    wyckoff_spring_anchor: dict[str, Any] | None = Field(
        default=None, alias="wyckoffSpringAnchor"
    )
    # Ciclo 5.0 — Thesis Health advisory thin (sin contract:gen).
    thesis_health: dict[str, Any] | None = Field(default=None, alias="thesisHealth")
    # Ciclo 5.1 — Protect/T1 advisory thin.
    protect_plan: dict[str, Any] | None = Field(default=None, alias="protectPlan")
    # Ciclo 5.2 — Exit Radar advisory thin.
    exit_radar: dict[str, Any] | None = Field(default=None, alias="exitRadar")
    # Ciclo 5.3 — MFE/MAE metrics advisory thin.
    mfe_mae: dict[str, Any] | None = Field(default=None, alias="mfeMae")
    # Ciclo 8.0 — Expectancy thin advisory (≠ permiso).
    expectancy: dict[str, Any] | None = Field(default=None, alias="expectancy")
    # Ciclo 8.1 — Trail thin advisory ratchet (hint only).
    trail_plan: dict[str, Any] | None = Field(default=None, alias="trailPlan")
    # Ciclo 8.2 — Bracket thin advisory picture (display only).
    bracket_plan: dict[str, Any] | None = Field(default=None, alias="bracketPlan")


class SemiF3ViewDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    instrument_id: str | None = Field(default=None, alias="instrumentId")
    symbol: str | None = None
    status: str = "pending_confirm"
    extra: dict[str, Any] = Field(default_factory=dict)


class DecisionBoardDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    account_id: str = Field(alias="accountId")
    generated_at: str = Field(alias="generatedAt")
    buckets: DecisionBoardBucketCountsDto
    semi_f3_queue: list[SemiF3ViewDto] = Field(alias="semiF3Queue", default_factory=list)
    decision_sessions: list[DecisionSessionViewDto] = Field(
        alias="decisionSessions", default_factory=list
    )
    equity: Money | None = None
    free_margin: Money | None = Field(default=None, alias="freeMargin")


class DecisionBoardResponseDto(BaseModel):
    data: DecisionBoardDto


class DecisionJournalEntryDto(BaseModel):
    """Wire alineado con ``DecisionJournalEntryV1`` (@bolsa/shared)."""

    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    artifact_type: str = Field(default="ART-DECISION-JOURNAL-ENTRY", alias="artifactType")
    schema_version: str = Field(default="1.0.0", alias="schemaVersion")
    entry_id: str = Field(alias="entryId")
    decision_id: str = Field(alias="decisionId")
    session_id: str | None = Field(default=None, alias="sessionId")
    account_id: str | None = Field(default=None, alias="accountId")
    instrument_id: str | None = Field(default=None, alias="instrumentId")
    event_type: str = Field(alias="eventType")
    actor: str
    payload: dict[str, Any] | None = None
    created_at: str = Field(alias="createdAt")


class DecisionJournalListDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    account_id: str = Field(alias="accountId")
    entries: list[DecisionJournalEntryDto]
    total: int
    limit: int
    offset: int


class DecisionJournalListResponseDto(BaseModel):
    data: DecisionJournalListDto


class DecisionJournalStudyDto(BaseModel):
    """Wire alineado con ``DecisionJournalStudyViewV1`` (@bolsa/shared)."""

    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    artifact_type: str = Field(default="ART-DECISION-JOURNAL-STUDY", alias="artifactType")
    schema_version: str = Field(default="1.0.0", alias="schemaVersion")
    session_id: str = Field(alias="sessionId")
    decision_id: str | None = Field(default=None, alias="decisionId")
    instrument_id: str = Field(alias="instrumentId")
    symbol: str | None = None
    name: str | None = None
    studied_at: str = Field(alias="studiedAt")
    age_ms: int | None = Field(default=None, alias="ageMs")
    period: str | None = None
    timeframe: str | None = None
    opinion: str | None = None
    status: str
    strength: float | None = None
    strength_band: str | None = Field(default=None, alias="strengthBand")
    vigencia: str | None = None
    entry: float | None = None
    stop: float | None = None
    target1: float | None = None
    target2: float | None = None
    expected_rr: float | None = Field(default=None, alias="expectedRR")
    risk_amount: float | None = Field(default=None, alias="riskAmount")
    quantity: float | None = None
    initial_risk_r: float | None = Field(default=None, alias="initialRiskR")
    position_value: float | None = Field(default=None, alias="positionValue")
    # V2.47 — economía MEDIDA de la oportunidad (aditiva). `None` = no medida (jamás 0):
    # la superficie omite la fila en vez de afirmar una economía que nadie calculó.
    expected_r: float | None = Field(default=None, alias="expectedR")
    net_expected_currency: float | None = Field(
        default=None, alias="netExpectedCurrency"
    )
    direction: str | None = None
    has_operational_plan: bool = Field(alias="hasOperationalPlan")
    user_thesis: Any | None = Field(default=None, alias="userThesis")
    decision_summary: str | None = Field(default=None, alias="decisionSummary")
    analysis_notes: list[str] = Field(default_factory=list, alias="analysisNotes")
    trends: list[dict[str, Any]] = Field(default_factory=list)
    consensus: dict[str, Any] = Field(default_factory=dict)
    indicators: dict[str, Any] = Field(default_factory=dict)
    invalidation: list[str] = Field(default_factory=list)
    next_review_at: str | None = Field(default=None, alias="nextReviewAt")
    trade_plan_status: str | None = Field(default=None, alias="tradePlanStatus")
    action: str | None = None
    # V2.27 — eco session runtime.mfeMae (optional).
    mfe_mae: dict[str, Any] | None = Field(default=None, alias="mfeMae")
    # V2.27 — SessionOutcome.verdict only (≠ Final R).
    learning_verdict: str | None = Field(default=None, alias="learningVerdict")


class DecisionJournalStudyListDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    account_id: str = Field(alias="accountId")
    studies: list[DecisionJournalStudyDto]
    total: int
    limit: int
    offset: int


class DecisionJournalStudyListResponseDto(BaseModel):
    data: DecisionJournalStudyListDto


class DecisionJournalStudyHistoryDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    account_id: str = Field(alias="accountId")
    instrument_id: str = Field(alias="instrumentId")
    symbol: str | None = None
    name: str | None = None
    studies: list[DecisionJournalStudyDto]
    total: int
    limit: int
    offset: int


class DecisionJournalStudyHistoryResponseDto(BaseModel):
    data: DecisionJournalStudyHistoryDto


class SessionVerdictBodyDto(BaseModel):
    """P4 — veredicto explícito de sesión (sin fill)."""

    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    verdict: str = Field(description="no_trade")
    note: str | None = None


class SessionVerdictResultDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    decision_id: str = Field(alias="decisionId")
    session_verdict: str = Field(alias="sessionVerdict")
    recorded_at: str = Field(alias="recordedAt")


class SessionVerdictResponseDto(BaseModel):
    data: SessionVerdictResultDto


class OperationalIncidentDto(BaseModel):
    """DEX-3 — OperationalIncident wire (ADR-035)."""

    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    incident_id: str = Field(alias="incidentId")
    account_id: str = Field(alias="accountId")
    kind: Literal["portfolio_drift", "live_drift", "live_unavailable"]
    status: Literal["open", "in_review", "resolved", "cleared"]
    snapshot: str | None = None
    opened_at: str = Field(alias="openedAt")
    reviewed_at: str | None = Field(default=None, alias="reviewedAt")
    reviewed_by: str | None = Field(default=None, alias="reviewedBy")
    resolved_at: str | None = Field(default=None, alias="resolvedAt")
    resolved_by: str | None = Field(default=None, alias="resolvedBy")
    resolution_note: str | None = Field(default=None, alias="resolutionNote")
    cleared_at: str | None = Field(default=None, alias="clearedAt")


class OperationalIncidentsListDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    account_id: str = Field(alias="accountId")
    incidents: list[OperationalIncidentDto]
    total: int


class OperationalIncidentsListResponseDto(BaseModel):
    data: OperationalIncidentsListDto


class OperationalIncidentResponseDto(BaseModel):
    data: OperationalIncidentDto


class ResolveOperationalIncidentBodyDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    resolution_note: str = Field(alias="resolutionNote", min_length=1)
    resolved_by: str | None = Field(default=None, alias="resolvedBy")


class ReviewOperationalIncidentBodyDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    reviewed_by: str | None = Field(default=None, alias="reviewedBy")


class SubmitIntentListItemDto(BaseModel):
    """F2b — DurableSubmitIntent wire + soft-join instrumentId (fail-closed null)."""

    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    decision_id: str = Field(alias="decisionId")
    intent_id: str = Field(alias="intentId")
    order_id: str = Field(alias="orderId")
    account_id: str = Field(alias="accountId")
    phase: Literal["recorded", "send_attempted", "venue_bound", "filled"]
    venue_order_id: str | None = Field(default=None, alias="venueOrderId")
    reason: str | None = None
    venue: str = "paper"
    send_attempted_at: str | None = Field(default=None, alias="sendAttemptedAt")
    instrument_id: str | None = Field(default=None, alias="instrumentId")


class SubmitIntentsListDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True, ser_json_by_alias=True)  # type: ignore[typeddict-unknown-key]

    account_id: str = Field(alias="accountId")
    intents: list[SubmitIntentListItemDto]
    total: int


class SubmitIntentsListResponseDto(BaseModel):
    data: SubmitIntentsListDto

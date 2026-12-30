from __future__ import annotations

from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import TYPE_CHECKING, Annotated, Any, cast

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

if TYPE_CHECKING:
    from bolsa_application.daily_ops_report import GetDailyOpsReport
    from bolsa_application.fa_weekly_pipeline import RunFaWeeklyPipeline
    from bolsa_application.get_instrument_composite import GetInstrumentComposite
    from bolsa_application.paper_d_propose import ProposePaperDPlan
    from bolsa_application.run_fundamental_screener import RunFundamentalScreener
    from bolsa_infrastructure.database.repositories.prediction_repository import (
        SqlAlchemyPredictionRepository,
    )

from bolsa_analytics.features.online_adapter import OnlineFeatureAdapter
from bolsa_api.auth.request_principal import get_request_principal
from bolsa_application.account_blob_state import (
    GetAccountCoreRState,
    GetAccountMandates,
    GetAccountSupervisedF3State,
    SyncAccountCoreRState,
    SyncAccountMandates,
    SyncAccountSupervisedF3State,
)
from bolsa_application.account_lifecycle import (
    ListClosedSimulatedAccounts,
    PurgeClosedSimulatedAccounts,
)
from bolsa_application.accounts import (
    CloseAccount,
    CreateSimulatedAccount,
    DeleteAccount,
    DepositCashToAccount,
    ExecuteTrade,
    GetAccount,
    GetAccountSummary,
    GetPortfolioSummary,
    GetTaxReport,
    ListAccounts,
    ListAccountSummaries,
    ListLedgerEntries,
    ListTransactions,
    SetDefaultAccount,
    UpdateAccount,
    UpdateAccountSettings,
    WithdrawCashFromAccount,
)
from bolsa_application.alerts import EvaluatePriceAlerts
from bolsa_application.backtests import (
    GetBacktestRun,
    ListBacktestRuns,
    PruneBacktestRuns,
    RunAndSaveBacktest,
)
from bolsa_application.daily_opinion_service import DailyOpinionService
from bolsa_application.daily_opinion_telemetry import DailyOpinionTelemetryService
from bolsa_application.database_backup import CreateDatabaseBackup
from bolsa_application.database_maintenance import GetDatabaseMaintenance
from bolsa_application.events.platform_event_bus import PlatformEventBus
from bolsa_application.execution_policies import (
    CreateExecutionPolicy,
    DeleteExecutionPolicy,
    GetExecutionPolicy,
    ListExecutionPolicies,
    UpdateExecutionPolicy,
)
from bolsa_application.execution_router import ExecuteScanJobHits, ExecutionRouter
from bolsa_application.fill_pending_order import FillPendingOrder
from bolsa_application.fx import GetFxRate
from bolsa_application.get_database_summary import GetDatabaseSummary
from bolsa_application.get_instrument_data_status import GetInstrumentDataStatus
from bolsa_application.get_instrument_db_inventory import GetInstrumentDbInventory
from bolsa_application.get_instrument_detail import GetInstrumentDetail
from bolsa_application.get_instrument_fundamentals import GetInstrumentFundamentals
from bolsa_application.get_instrument_indicators import GetInstrumentIndicators
from bolsa_application.get_instrument_profile import GetInstrumentProfile
from bolsa_application.get_instrument_quotes import GetInstrumentQuotes
from bolsa_application.get_ohlcv_bars import GetOhlcvBars
from bolsa_application.import_instrument import ImportInstrument
from bolsa_application.indicator_draft import DraftIndicatorFromPrompt
from bolsa_application.instrument_lifecycle import GetInstrumentRemovalPreview
from bolsa_application.instruments import ListInstrumentsWithMeta
from bolsa_application.market import (
    GetInstrumentLiveQuote,
    GetInstrumentLiveQuotes,
    GetMarketStatus,
)
from bolsa_application.market_providers import (
    ListMarketProviderConfigs,
    MarketProviderConfigResolver,
    TestProviderConnection,
    UpdateMarketProviderConfig,
)
from bolsa_application.optimization_runs import (
    EnqueueOptimizationRun,
    GetOptimizationRun,
    ListOptimizationRuns,
    ProcessOptimizationRun,
    RunSmaGridOptimizeAndSave,
)
from bolsa_application.optimize import RunSmaGridOptimize
from bolsa_application.paper_bridge import DeployStrategyToPaperAccount
from bolsa_application.pending_orders import (
    CreatePendingOrder,
    DeletePendingOrder,
    ListPendingOrders,
)
from bolsa_application.platform_events import ListPlatformEvents
from bolsa_application.position_exit_evaluator import EvaluatePositionExits
from bolsa_application.position_policies import (
    CreatePositionPolicy,
    DeletePositionPolicy,
    GetPositionPolicy,
    GetPositionPolicyForHolding,
    ListPositionPolicies,
    UpdatePositionPolicy,
)
from bolsa_application.refresh_instrument_fundamentals import RefreshFundamentalsBatch
from bolsa_application.remove_list_instrument import (
    DeleteInstrument,
    ListOrphanInstruments,
    PurgeOrphanInstruments,
    RemoveInstrumentFromList,
)
from bolsa_application.scan_jobs import (
    EnqueueScanJob,
    GetScanJob,
    ListScanJobs,
    ProcessScanJob,
)
from bolsa_application.scan_manifests import GetScanManifest, PersistScanManifest
from bolsa_application.scans import RunScan
from bolsa_application.search_instruments import SearchInstruments
from bolsa_application.signal_alerts import (
    CreateSignalAlertSubscription,
    DeleteSignalAlertSubscription,
    EvaluateSignalAlertSubscriptions,
    ListSignalAlertSubscriptions,
    ProcessAlertDeliveries,
    ResetSignalAlertDedupe,
)
from bolsa_application.strategies import (
    CreateStrategyDefinition,
    CreateStrategyFromPreset,
    DeleteStrategyDefinition,
    GetStrategyDefinition,
    ListStrategyDefinitions,
    UpdateStrategyDefinition,
)
from bolsa_application.strategy_draft import DraftStrategyFromPrompt
from bolsa_application.sync_instrument import SyncInstrumentDailyBars
from bolsa_application.sync_scheduler import (
    EnqueueStaleInstruments,
    GetProviderCheckPolicy,
    GetSyncSettings,
    ListSyncQueue,
    ProcessNextSyncQueueItem,
    UpdateSyncSettings,
)
from bolsa_application.tracker_schedule import ProcessTrackerSchedules
from bolsa_application.trackers import (
    CreateTrackerDefinition,
    DeleteTrackerDefinition,
    EnqueueTrackerScanJob,
    GetTrackerDefinition,
    ListTrackerDefinitions,
    ListTrackerDefinitionsForList,
    RunTrackerScan,
    UpdateTrackerDefinition,
)
from bolsa_application.validate_instrument_xtb import ValidateInstrumentWithXtb
from bolsa_infrastructure.cache.feature_cache_factory import get_feature_cache
from bolsa_infrastructure.config import get_settings, is_production_environment
from bolsa_infrastructure.database.backup_inventory import (
    BackupInventoryAdapter,
    backup_directory,
    backup_stale_hours,
)
from bolsa_infrastructure.database.backup_runner import (
    JsonlMaintenanceAudit,
    NodeBackupRunner,
    PostgresMaintenanceLock,
)
from bolsa_infrastructure.database.repositories.account_repository import (
    SqlAlchemyAccountRepository,
)
from bolsa_infrastructure.database.repositories.alert_repository import SqlAlchemyAlertRepository
from bolsa_infrastructure.database.repositories.backtest_repository import (
    SqlAlchemyBacktestRepository,
)
from bolsa_infrastructure.database.repositories.cognitive_repository import (
    SqlAlchemyCognitiveRepository,
)
from bolsa_infrastructure.database.repositories.core_r_repository import SqlAlchemyCoreRRepository
from bolsa_infrastructure.database.repositories.custody_obligation_repository import (
    CustodyObligationRepository,
)
from bolsa_infrastructure.database.repositories.dia_d_cycle_verification_repository import (
    SqlAlchemyDiaDCycleVerificationRepository,
)
from bolsa_infrastructure.database.repositories.execution_policy_repository import (
    SqlAlchemyExecutionPolicyRepository,
)
from bolsa_infrastructure.database.repositories.hypothesis_belief_repository import (
    SqlAlchemyHypothesisBeliefRepository,
)
from bolsa_infrastructure.database.repositories.hypothesis_repository import (
    SqlAlchemyHypothesisRepository,
)
from bolsa_infrastructure.database.repositories.instrument_daily_opinion_repository import (
    SqlAlchemyInstrumentDailyOpinionRepository,
)
from bolsa_infrastructure.database.repositories.instrument_repository import (
    SqlAlchemyInstrumentRepository,
)
from bolsa_infrastructure.database.repositories.instrument_strategy_top_repository import (
    SqlAlchemyInstrumentStrategyTopRepository,
)
from bolsa_infrastructure.database.repositories.investor_profile_repository import (
    SqlAlchemyInvestorProfileRepository,
)
from bolsa_infrastructure.database.repositories.knowledge_node_repository import (
    SqlAlchemyKnowledgeNodeRepository,
)
from bolsa_infrastructure.database.repositories.ledger_repository import SqlAlchemyLedgerRepository
from bolsa_infrastructure.database.repositories.list_repository import SqlAlchemyListRepository
from bolsa_infrastructure.database.repositories.mandate_repository import (
    SqlAlchemyMandateRepository,
)
from bolsa_infrastructure.database.repositories.market_provider_settings_repository import (
    SqlAlchemyMarketProviderSettingsRepository,
)
from bolsa_infrastructure.database.repositories.mkl_sync_repository import (
    SqlAlchemyMklSyncRepository,
)
from bolsa_infrastructure.database.repositories.ohlcv_repository import SqlAlchemyOhlcvRepository
from bolsa_infrastructure.database.repositories.optimization_run_repository import (
    SqlAlchemyOptimizationRunRepository,
)
from bolsa_infrastructure.database.repositories.pending_order_repository import (
    SqlAlchemyPendingOrderRepository,
)
from bolsa_infrastructure.database.repositories.platform_event_repository import (
    SqlAlchemyPlatformEventRepository,
)
from bolsa_infrastructure.database.repositories.portfolio_repository import (
    SqlAlchemyPortfolioRepository,
)
from bolsa_infrastructure.database.repositories.position_policy_repository import (
    SqlAlchemyPositionPolicyRepository,
)
from bolsa_infrastructure.database.repositories.position_state_repository import (
    SqlAlchemyPositionStateRepository,
)
from bolsa_infrastructure.database.repositories.research_evidence_repository import (
    SqlAlchemyResearchEvidenceRepository,
)
from bolsa_infrastructure.database.repositories.research_tree_repository import (
    SqlAlchemyResearchTreeRepository,
)
from bolsa_infrastructure.database.repositories.research_trial_repository import (
    SqlAlchemyResearchTrialRepository,
)
from bolsa_infrastructure.database.repositories.scan_job_repository import (
    SqlAlchemyScanJobRepository,
)
from bolsa_infrastructure.database.repositories.scan_manifest_repository import (
    SqlAlchemyDataSnapshotRepository,
    SqlAlchemyScanManifestRepository,
)
from bolsa_infrastructure.database.repositories.signal_alert_repository import (
    SqlAlchemySignalAlertRepository,
)
from bolsa_infrastructure.database.repositories.strategy_definition_repository import (
    SqlAlchemyStrategyDefinitionRepository,
)
from bolsa_infrastructure.database.repositories.supervised_f3_repository import (
    SqlAlchemySupervisedF3Repository,
)
from bolsa_infrastructure.database.repositories.sync_log_repository import (
    SqlAlchemySyncLogRepository,
)
from bolsa_infrastructure.database.repositories.sync_scheduler_repository import (
    SqlAlchemySyncSchedulerRepository,
)
from bolsa_infrastructure.database.repositories.tracker_definition_repository import (
    SqlAlchemyTrackerDefinitionRepository,
)
from bolsa_infrastructure.database.repositories.workspace_repository import (
    SqlAlchemyWorkspaceRepository,
)
from bolsa_infrastructure.database.schema_contract import SchemaContractAdapter
from bolsa_infrastructure.queue.scan_job_arq import ScanJobArqQueue
from bolsa_infrastructure.queue.scan_job_redis import ScanJobRedisQueue


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    return cast(async_sessionmaker[AsyncSession], request.app.state.session_factory)


async def get_db_session(
    request: Request,
) -> AsyncGenerator[AsyncSession, None]:
    factory = get_session_factory(request)
    async with factory() as session:
        try:
            yield session
            needs_outbox_drain = bool(
                session.info.get("lifecycle_outbox_enqueued")
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        else:
            # V1.91 — drain post-COMMIT in a fresh session (best-effort kick).
            # Continuous repair lives in LifecycleOutboxWorker.
            if needs_outbox_drain:
                try:
                    from bolsa_application.lifecycle_event_store import (
                        AppendLifecycleEvent,
                        PostgresLifecycleEventStore,
                    )
                    from bolsa_application.lifecycle_outbox import (
                        PostgresLifecycleOutboxStore,
                        drain_lifecycle_outbox,
                    )

                    async with factory() as drain_session:
                        await drain_lifecycle_outbox(
                            PostgresLifecycleOutboxStore(drain_session),
                            AppendLifecycleEvent(
                                PostgresLifecycleEventStore(drain_session)
                            ),
                        )
                        await drain_session.commit()
                except Exception:  # noqa: BLE001
                    import logging

                    logging.getLogger(__name__).warning(
                        "lifecycle_outbox post-commit drain kick failed",
                        exc_info=True,
                    )


def get_account_repository(session: AsyncSession) -> SqlAlchemyAccountRepository:
    return SqlAlchemyAccountRepository(session)


def get_ledger_repository(session: AsyncSession) -> SqlAlchemyLedgerRepository:
    return SqlAlchemyLedgerRepository(session)


def get_core_r_repository(session: AsyncSession) -> SqlAlchemyCoreRRepository:
    return SqlAlchemyCoreRRepository(session)


def get_supervised_f3_repository(session: AsyncSession) -> SqlAlchemySupervisedF3Repository:
    return SqlAlchemySupervisedF3Repository(session)


def get_custody_obligation_repository(session: AsyncSession) -> CustodyObligationRepository:
    return CustodyObligationRepository(session)


def get_custody_job_use_case(session: AsyncSession) -> Any:
    """R-10 F4b — job periódico de custodia sobre cuentas activas (RunCustodyJob).

    El worker del scheduler construye el use-case con repos bajo la misma sesión;
    este provider queda disponible por si un endpoint/script de administración quiere
    forzar una pasada.
    """
    from bolsa_application.custody_job import RunCustodyJob

    return RunCustodyJob(
        get_account_repository(session),
        get_portfolio_repository(session),
        get_ledger_repository(session),
        get_custody_obligation_repository(session),
    )


def get_mandate_repository(session: AsyncSession) -> SqlAlchemyMandateRepository:
    return SqlAlchemyMandateRepository(session)


def get_account_id_header(
    x_account_id: str | None = Header(default=None, alias="X-Account-Id"),
) -> str | None:
    return x_account_id


async def require_account_access(request: Request, account_id: str) -> str:
    """404 si el ``account_id`` de path no es visible para el principal del request.

    Filas legacy ``user_id is None`` nunca visibles (F7c match estricto).
    """
    factory = get_session_factory(request)
    async with factory() as session:
        try:
            await get_account_repository(session).get_account(
                account_id,
                owner_user_id=get_request_principal(request),
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return account_id


async def require_account_header_access(
    request: Request,
    account_id: Annotated[str | None, Depends(get_account_id_header)],
) -> str | None:
    """Si ``X-Account-Id`` viene, misma visibilidad que ``require_account_access``.

    Header ausente → ``None`` (no 400).
    """
    if account_id is None:
        return None
    return await require_account_access(request, account_id)


async def require_owned_account_if_present(
    request: Request,
    account_id: str | None,
) -> str | None:
    """A1 residual (lectura/estudio): aislamiento por cuenta visible del principal.

    Rechaza (404) solo cuando la ruta declara un ``account_id`` concreto que NO
    pertenece al principal. ``account_id`` ausente (consulta acount-less: demo,
    instrumento/global) se permite pasar, preservando los flujos FE que no fijan
    cuenta. Con 2º owner real esto bloquea la lectura cross-account en estudio.
    """
    if account_id is None:
        return None
    return await require_account_access(request, account_id)


async def resolve_account_scope_or_default(
    request: Request,
    account_id: str | None,
) -> str | None:
    """V2.15.4 A1 — cierra la puerta acount-less->global para recursos ACCOUNT_SCOPED.

    Política aprobada: un ``account_id`` ausente NO degrada a lectura global; se
    acota a la cuenta por defecto ACTIVA del principal (owner F7c). Devuelve:
      - el ``account_id`` si venía informado y es del principal (404 si ajeno),
      - el id de la cuenta por defecto del principal si venía ausente y existe,
      - ``None`` si el principal no tiene cuenta activa propia (fail-closed: el
        llamante debe devolver vacío, nunca volver a invocar el repo con None).
    """
    if account_id is not None:
        return await require_account_access(request, account_id)
    factory = get_session_factory(request)
    async with factory() as session:
        try:
            return await get_account_repository(session).resolve_default_account_for_owner(
                owner_user_id=get_request_principal(request),
            )
        except ValueError:
            return None


def get_list_accounts_use_case(session: AsyncSession) -> ListAccounts:
    return ListAccounts(get_account_repository(session))


def get_create_account_use_case(session: AsyncSession) -> CreateSimulatedAccount:
    return CreateSimulatedAccount(get_account_repository(session))


def get_ensure_account_investor_profile_use_case(
    session: AsyncSession,
) -> Any:
    """Wizard ART-PROFILE al crear cuenta (crea/asigna/default) sobre el profile store."""
    from bolsa_application.investor_profiles import EnsureAccountInvestorProfile

    return EnsureAccountInvestorProfile(get_investor_profile_repository(session))  # type: ignore[arg-type]


def get_update_account_settings_use_case(session: AsyncSession) -> UpdateAccountSettings:
    return UpdateAccountSettings(get_account_repository(session))


def get_get_account_use_case(session: AsyncSession) -> GetAccount:
    return GetAccount(get_account_repository(session))


def get_get_account_summary_use_case(session: AsyncSession) -> GetAccountSummary:
    return GetAccountSummary(
        get_account_repository(session),
        get_portfolio_repository(session),
        get_ledger_repository(session),
    )


def get_list_account_summaries_use_case(session: AsyncSession) -> ListAccountSummaries:
    return ListAccountSummaries(
        get_account_repository(session),
        get_portfolio_repository(session),
    )


def get_list_ledger_use_case(session: AsyncSession) -> ListLedgerEntries:
    return ListLedgerEntries(get_ledger_repository(session))


def get_daily_ops_report_use_case(session: AsyncSession) -> GetDailyOpsReport:
    """R1 — resumen operativo diario. Universo = Estudio (V1.22 H1)."""
    from bolsa_application.daily_ops_report import GetDailyOpsReport
    from bolsa_application.lists import GetInstrumentList

    return GetDailyOpsReport(
        get_get_account_summary_use_case(session),
        get_list_ledger_use_case(session),
        SqlAlchemySupervisedF3Repository(session),
        SqlAlchemyInstrumentDailyOpinionRepository(session),
        GetInstrumentList(get_list_repository(session)),
    )


def get_decision_board_use_case(session: AsyncSession) -> Any:
    """F0.6a — Decision Board (vista SOLO LECTURA del spine de decisiones).

    Inyecta los repos de lectura y, opcionalmente, GetAccountSummary para
    acompañar la vista con equity/exposición. No escribe estado.
    """
    from bolsa_application.decision_board import GetDecisionBoard

    return GetDecisionBoard(
        get_cognitive_repository(session),
        get_supervised_f3_repository(session),
        get_get_account_summary_use_case(session),
    )


def get_journal_repository(session: AsyncSession) -> Any:
    """ADR-029 — repositorio append-only + lectura paginada del journal."""
    from bolsa_infrastructure.database.repositories.journal_repository import (
        SqlAlchemyJournalRepository,
    )

    return SqlAlchemyJournalRepository(session)


def get_decision_journal_use_case(session: AsyncSession) -> Any:
    """ADR-029 F2 — Decision Journal (vista SOLO LECTURA del audit trail)."""
    from bolsa_application.decision_journal import GetDecisionJournal

    return GetDecisionJournal(get_journal_repository(session))


def get_decision_journal_studies_use_case(session: AsyncSession) -> Any:
    """ADR-036 — Tesis (vista SOLO LECTURA sobre decision_sessions)."""
    from bolsa_application.decision_journal_studies import GetDecisionJournalStudies

    return GetDecisionJournalStudies(
        get_cognitive_repository(session),
        instruments=get_instrument_repository(session),
        lists=get_list_repository(session),
        positions=get_position_state_repository(session),
    )


def get_decision_journal_study_history_use_case(session: AsyncSession) -> Any:
    """ADR-036 Evolución — historial propose por instrumento (solo lectura)."""
    from bolsa_application.decision_journal_studies import GetDecisionJournalStudyHistory

    return GetDecisionJournalStudyHistory(
        get_cognitive_repository(session),
        instruments=get_instrument_repository(session),
        positions=get_position_state_repository(session),
    )


def get_record_session_verdict_use_case(session: AsyncSession) -> Any:
    """P4 — veredicto de sesión append-only."""
    from bolsa_application.record_session_verdict import RecordSessionVerdict

    return RecordSessionVerdict(journal_writer=get_journal_repository(session))


def get_portfolio_summary_use_case(session: AsyncSession) -> GetPortfolioSummary:
    return GetPortfolioSummary(get_account_repository(session), get_portfolio_repository(session))


def get_reconcile_portfolio_integrity_use_case(session: AsyncSession) -> Any:
    """OI-6 — detect/report paper layers (OR-4 opening veto + OE-1)."""
    from bolsa_application.reconcile_portfolio_integrity import ReconcilePortfolioIntegrity
    from bolsa_application.reconciliation_opening_gate import (
        HoldingsFromSummary,
        LedgerCashPort,
        OpenPositionsFromRepo,
        PortfolioCashFromSummary,
    )
    from bolsa_infrastructure.database.repositories.position_state_repository import (
        SqlAlchemyPositionStateRepository,
    )

    summary = get_portfolio_summary_use_case(session)
    return ReconcilePortfolioIntegrity(
        cash=PortfolioCashFromSummary(summary),
        ledger=LedgerCashPort(get_ledger_repository(session)),
        holdings=HoldingsFromSummary(summary),
        open_positions=OpenPositionsFromRepo(SqlAlchemyPositionStateRepository(session)),
        transactions=None,
    )


def get_portfolio_recon_lookup(session: AsyncSession) -> Any:
    """OR-4 — status OI-6 para check_opening."""
    from bolsa_application.reconciliation_opening_gate import (
        ReconcilePortfolioIntegrityLookup,
    )

    return ReconcilePortfolioIntegrityLookup(
        get_reconcile_portfolio_integrity_use_case(session)
    )


def get_lifecycle_recon_lookup(session: AsyncSession) -> Any:
    """OR-4 V1.95 — composed financial integrity status for check_opening."""
    from sqlalchemy import func, select

    from bolsa_application.lifecycle_event_store import (
        GetLifecycleSnapshot,
        PostgresLifecycleEventStore,
    )
    from bolsa_application.reconcile_financial_integrity import (
        ReconcileFinancialIntegrity,
        ReconcileFinancialIntegrityInput,
    )
    from bolsa_application.reconcile_lifecycle_integrity import (
        OutboxSnap,
        ReconcileLifecycleIntegrity,
    )
    from bolsa_infrastructure.database.models.tables import LifecycleOutboxRow
    from bolsa_infrastructure.database.repositories.ledger_repository import (
        SqlAlchemyLedgerRepository,
    )
    from bolsa_infrastructure.database.repositories.position_state_repository import (
        SqlAlchemyPositionStateRepository,
    )

    class _OutboxAdapter:
        async def list_for_account(self, acc: str) -> list[OutboxSnap]:
            rows = (
                await session.execute(
                    select(LifecycleOutboxRow).where(
                        LifecycleOutboxRow.account_id == acc,
                        LifecycleOutboxRow.status.in_(
                            ("pending", "processing", "dead")
                        ),
                    )
                )
            ).scalars().all()
            return [
                OutboxSnap(
                    position_id=r.position_id,
                    kind=r.kind,
                    status=r.status,
                    created_at=r.created_at,
                    id=r.id,
                )
                for r in rows
            ]

    class _LedgerRefs:
        async def list_reference_ids(self, acc: str) -> list[str]:
            return await SqlAlchemyLedgerRepository(session).list_reference_ids(acc)

    positions = SqlAlchemyPositionStateRepository(session)
    snapshots = GetLifecycleSnapshot(PostgresLifecycleEventStore(session))
    lifecycle_uc = ReconcileLifecycleIntegrity(
        positions=positions,
        snapshots=snapshots,
        outbox=_OutboxAdapter(),
    )
    portfolio = get_portfolio_recon_lookup(session)

    class _ComposeLookup:
        async def lifecycle_recon_status(self, account_id: str) -> Any:
            dead = int(
                (
                    await session.execute(
                        select(func.count())
                        .select_from(LifecycleOutboxRow)
                        .where(
                            LifecycleOutboxRow.account_id == account_id,
                            LifecycleOutboxRow.status == "dead",
                        )
                    )
                ).scalar_one()
                or 0
            )
            report = await ReconcileFinancialIntegrity(
                lifecycle=lifecycle_uc,
                positions=positions,
                snapshots_by_account=snapshots,
                ledger_refs=_LedgerRefs(),
                portfolio=portfolio,
            ).reconcile(
                ReconcileFinancialIntegrityInput(
                    account_id=account_id,
                    outbox_dead=dead,
                )
            )
            # V1.95: named unavailable (gate → lifecycle_unavailable), never raise.
            if report is None:
                return "unavailable"
            status = getattr(report, "status", None)
            if status in ("clean", "lag", "drift", "blocked"):
                return status
            return "unavailable"

    return _ComposeLookup()


def get_live_recon_lookup(session: AsyncSession) -> Any:
    """OR-4 — status LR-1 (bridge opcional; sin client → unavailable)."""
    from bolsa_application.reconcile_live_ledger import ReconcileLiveLedger
    from bolsa_application.reconciliation_opening_gate import (
        HoldingsFromSummary,
        PortfolioCashFromSummary,
        ReconcileLiveLedgerLookup,
        XtbBridgeLiveVenueAdapter,
    )
    from bolsa_infrastructure.config import get_settings

    summary = get_portfolio_summary_use_case(session)
    live = None
    url = get_settings().xtb_bridge_url
    if url:
        from bolsa_market.providers import XtbBridgeClient

        live = XtbBridgeLiveVenueAdapter(XtbBridgeClient(url))
    uc = ReconcileLiveLedger(
        cash=PortfolioCashFromSummary(summary),
        holdings=HoldingsFromSummary(summary),
        live=live,
    )
    return ReconcileLiveLedgerLookup(uc)


def get_operational_incident_store(session: AsyncSession) -> Any:
    """DEX-3 — store PG de OperationalIncident."""
    from bolsa_application.operational_incident_store import (
        PostgresOperationalIncidentStore,
    )

    return PostgresOperationalIncidentStore(session)


def get_submit_intent_store(session: AsyncSession) -> Any:
    """F2b — store PG de DurableSubmitIntent (lectura list in-flight)."""
    from bolsa_application.submit_intent_store import PostgresSubmitIntentStore

    return PostgresSubmitIntentStore(session)


def get_list_transactions_use_case(session: AsyncSession) -> ListTransactions:
    return ListTransactions(get_account_repository(session), get_portfolio_repository(session))


def get_update_account_use_case(session: AsyncSession) -> UpdateAccount:
    return UpdateAccount(get_account_repository(session))


def get_set_default_account_use_case(session: AsyncSession) -> SetDefaultAccount:
    return SetDefaultAccount(get_account_repository(session))


def get_close_account_use_case(session: AsyncSession) -> CloseAccount:
    return CloseAccount(get_account_repository(session))


def get_delete_account_use_case(session: AsyncSession) -> DeleteAccount:
    return DeleteAccount(get_account_repository(session))


def get_deposit_cash_use_case(session: AsyncSession) -> DepositCashToAccount:
    return DepositCashToAccount(
        get_account_repository(session),
        get_portfolio_repository(session),
        get_ledger_repository(session),
    )


def get_withdraw_cash_use_case(session: AsyncSession) -> WithdrawCashFromAccount:
    return WithdrawCashFromAccount(
        get_account_repository(session),
        get_portfolio_repository(session),
        get_ledger_repository(session),
    )


def get_tax_report_use_case(session: AsyncSession) -> GetTaxReport:
    return GetTaxReport(
        get_account_repository(session),
        get_portfolio_repository(session),
        get_ledger_repository(session),
    )


def get_execute_trade_use_case(session: AsyncSession) -> ExecuteTrade:
    return ExecuteTrade(
        get_account_repository(session),
        get_portfolio_repository(session),
        get_ledger_repository(session),
    )


def get_execute_gated_portfolio_trade_use_case(session: AsyncSession) -> Any:
    """I1 — POST /portfolio/trade: check_opening en buys (mismo SoT Confirm/Fill)."""
    from bolsa_application.account_mandate_gate import SqlAlchemyAccountMandateLookup
    from bolsa_application.execute_gated_portfolio_trade import ExecuteGatedPortfolioTrade
    from bolsa_application.lifecycle_outbox import PostgresLifecycleOutboxStore
    from bolsa_application.persist_position_from_exit import (
        PersistPositionFromExit,
        PositionStateExitStore,
    )
    from bolsa_application.persist_position_from_fill import (
        PersistPositionFromFill,
        PositionStateStore,
    )
    from bolsa_application.portfolio_auto_policy import PostgresPortfolioAutoPolicyStore
    from bolsa_application.reservation_store import PostgresReservationStore
    from bolsa_infrastructure.database.repositories.position_state_repository import (
        SqlAlchemyPositionStateRepository,
    )

    repo = SqlAlchemyPositionStateRepository(session)
    return ExecuteGatedPortfolioTrade(
        get_execute_trade_use_case(session),
        portfolio_summary=get_portfolio_summary_use_case(session),
        instruments=get_instrument_repository(session),
        accounts=get_account_repository(session),
        profile_store=get_investor_profile_repository(session),  # type: ignore[arg-type]
        ohlcv=get_ohlcv_repository(session),
        mandates=SqlAlchemyAccountMandateLookup(get_mandate_repository(session)),
        portfolio_recon=get_portfolio_recon_lookup(session),
        live_recon=get_live_recon_lookup(session),
        lifecycle_recon=get_lifecycle_recon_lookup(session),
        incident_store=get_operational_incident_store(session),
        instrument_data_status=get_instrument_data_status_use_case(session),
        position_from_fill=PersistPositionFromFill(
            cast(PositionStateStore, repo),
            sessions=get_cognitive_repository(session),
        ),
        position_from_exit=PersistPositionFromExit(cast(PositionStateExitStore, repo)),
        lifecycle_outbox=PostgresLifecycleOutboxStore(session),
        portfolio_auto_policy=PostgresPortfolioAutoPolicyStore(session),
        reservation_store=PostgresReservationStore(session),
        liquidity_pit=_build_pit_liquidity_source(session),
    )


def _build_pit_liquidity_source(session: AsyncSession) -> Any:
    """A-05 en runtime: ADV20 PIT sobre OHLCV diarias y manifiesto A-07.

    Mantiene el fail-closed A-05 por defecto; solo con
    ``MARKET_CALENDAR_ALLOW_LEGACY=true`` (opt-in local/dev) acepta series sin
    manifiesto para que el gate manual siga siendo operable en local.
    """
    from bolsa_application.liquidity_pit import PitLiquidityError, compute_pit_adv20
    from bolsa_domain.ohlcv_time import parse_bar_timestamp
    from bolsa_domain.value_objects.timeframe import TimeFrame
    from bolsa_market.market_calendar import CalendarError, canonical_calendar_venue

    ohlcv_repo = get_ohlcv_repository(session)
    instrument_repo = get_instrument_repository(session)
    resolver = _runtime_calendar_resolver()
    allow_legacy = _calendar_allow_legacy()

    class _RuntimePitLiquiditySource:
        async def get_adv20_pit(self, instrument_id: str, *, as_of: str) -> Any:
            instrument = await instrument_repo.get_by_id(instrument_id)
            if instrument is None:
                raise PitLiquidityError("liquidity_pit:instrument_missing")
            bars = await ohlcv_repo.get_bars(
                instrument_id,
                timeframe=TimeFrame.D1,
                limit=400,
            )
            rows = [
                {
                    "instrumentId": instrument_id,
                    "timeframe": "1d",
                    "timestamp": parse_bar_timestamp(bar.timestamp).isoformat(),
                    "open": bar.open,
                    "high": bar.high,
                    "low": bar.low,
                    "close": bar.close,
                    "volume": bar.volume,
                    "currency": instrument.currency,
                }
                for bar in bars
            ]
            manifest = None
            try:
                calendar_venue = canonical_calendar_venue(
                    instrument.exchange,
                    yahoo_symbol=instrument.yahoo_symbol,
                    symbol=instrument.symbol,
                    country=instrument.country,
                )
                manifest = resolver(calendar_venue)
            except CalendarError:
                manifest = None
            return compute_pit_adv20(
                rows,
                instrument_id=instrument_id,
                as_of=as_of,
                currency=instrument.currency,
                calendar_manifest=manifest,
                allow_legacy_calendar=allow_legacy,
            )

    return _RuntimePitLiquiditySource()


def _runtime_calendar_resolver() -> Any:
    from bolsa_infrastructure.market_calendar_catalog import (
        runtime_calendar_resolver_optional,
    )

    return runtime_calendar_resolver_optional()


def _calendar_allow_legacy() -> bool:
    return bool(get_settings().market_calendar_allow_legacy)


def get_instrument_repository(session: AsyncSession) -> SqlAlchemyInstrumentRepository:
    return SqlAlchemyInstrumentRepository(
        session,
        calendar_manifest_resolver=_runtime_calendar_resolver(),
        allow_legacy_calendar=_calendar_allow_legacy(),
    )


def get_ohlcv_repository(session: AsyncSession) -> SqlAlchemyOhlcvRepository:
    return SqlAlchemyOhlcvRepository(session)


_FEATURE_PORT: OnlineFeatureAdapter | None = None


def get_feature_port() -> OnlineFeatureAdapter:
    """Singleton process-local IFeaturePort (online adapter)."""
    global _FEATURE_PORT
    if _FEATURE_PORT is None:
        _FEATURE_PORT = OnlineFeatureAdapter(cache=get_feature_cache())
    return _FEATURE_PORT


def get_workspace_repository(session: AsyncSession) -> SqlAlchemyWorkspaceRepository:
    return SqlAlchemyWorkspaceRepository(session)


def get_sync_log_repository(session: AsyncSession) -> SqlAlchemySyncLogRepository:
    return SqlAlchemySyncLogRepository(session)


def get_portfolio_repository(session: AsyncSession) -> SqlAlchemyPortfolioRepository:
    return SqlAlchemyPortfolioRepository(session)


def get_deploy_paper_account_use_case(session: AsyncSession) -> DeployStrategyToPaperAccount:
    return DeployStrategyToPaperAccount(
        get_account_repository(session),
        SqlAlchemyStrategyDefinitionRepository(session),
        get_backtest_repository(session),
        get_research_trial_repository(session),
    )


def get_backtest_repository(session: AsyncSession) -> SqlAlchemyBacktestRepository:
    return SqlAlchemyBacktestRepository(session)


def get_research_trial_repository(session: AsyncSession) -> SqlAlchemyResearchTrialRepository:
    return SqlAlchemyResearchTrialRepository(session)


def get_research_evidence_repository(
    session: AsyncSession,
) -> SqlAlchemyResearchEvidenceRepository:
    return SqlAlchemyResearchEvidenceRepository(session)


def get_dia_d_cycle_verification_repository(
    session: AsyncSession,
) -> SqlAlchemyDiaDCycleVerificationRepository:
    return SqlAlchemyDiaDCycleVerificationRepository(session)


def get_hypothesis_repository(session: AsyncSession) -> SqlAlchemyHypothesisRepository:
    return SqlAlchemyHypothesisRepository(session)


def get_hypothesis_belief_repository(
    session: AsyncSession,
) -> SqlAlchemyHypothesisBeliefRepository:
    return SqlAlchemyHypothesisBeliefRepository(session)


def get_knowledge_node_repository(
    session: AsyncSession,
) -> SqlAlchemyKnowledgeNodeRepository:
    return SqlAlchemyKnowledgeNodeRepository(session)


def get_research_tree_repository(
    session: AsyncSession,
) -> SqlAlchemyResearchTreeRepository:
    return SqlAlchemyResearchTreeRepository(session)


def get_mkl_sync_repository(session: AsyncSession) -> SqlAlchemyMklSyncRepository:
    return SqlAlchemyMklSyncRepository(session)


def get_list_repository(session: AsyncSession) -> SqlAlchemyListRepository:
    return SqlAlchemyListRepository(
        session,
        calendar_manifest_resolver=_runtime_calendar_resolver(),
        allow_legacy_calendar=_calendar_allow_legacy(),
    )


def get_alert_repository(session: AsyncSession) -> SqlAlchemyAlertRepository:
    return SqlAlchemyAlertRepository(session)


def get_evaluate_alerts_use_case(session: AsyncSession) -> EvaluatePriceAlerts:
    return EvaluatePriceAlerts(
        get_alert_repository(session),
        get_instrument_repository(session),
        get_live_quote_use_case(session),
    )


def get_signal_alert_repository(session: AsyncSession) -> SqlAlchemySignalAlertRepository:
    return SqlAlchemySignalAlertRepository(session)


def get_list_signal_alerts_use_case(session: AsyncSession) -> ListSignalAlertSubscriptions:
    return ListSignalAlertSubscriptions(get_signal_alert_repository(session))


def get_create_signal_alert_use_case(session: AsyncSession) -> CreateSignalAlertSubscription:
    return CreateSignalAlertSubscription(
        get_signal_alert_repository(session),
        get_strategy_definition_repository(session),
    )


def get_delete_signal_alert_use_case(session: AsyncSession) -> DeleteSignalAlertSubscription:
    return DeleteSignalAlertSubscription(get_signal_alert_repository(session))


def get_reset_signal_alert_use_case(session: AsyncSession) -> ResetSignalAlertDedupe:
    return ResetSignalAlertDedupe(get_signal_alert_repository(session))


def get_evaluate_signal_alerts_use_case(session: AsyncSession) -> EvaluateSignalAlertSubscriptions:
    repo = get_signal_alert_repository(session)
    return EvaluateSignalAlertSubscriptions(
        repo,
        get_strategy_definition_repository(session),
        get_ohlcv_repository(session),
        outbox=ProcessAlertDeliveries(repo),
    )


def get_process_alert_deliveries_use_case(session: AsyncSession) -> ProcessAlertDeliveries:
    return ProcessAlertDeliveries(get_signal_alert_repository(session))


def get_list_instruments_use_case(session: AsyncSession) -> ListInstrumentsWithMeta:
    return ListInstrumentsWithMeta(get_instrument_repository(session))


def get_instrument_quotes_use_case(session: AsyncSession) -> GetInstrumentQuotes:
    return GetInstrumentQuotes(get_instrument_repository(session))


def get_instrument_profile_use_case(session: AsyncSession) -> GetInstrumentProfile:
    return GetInstrumentProfile(get_instrument_repository(session))


def get_instrument_fundamentals_use_case(session: AsyncSession) -> GetInstrumentFundamentals:
    return GetInstrumentFundamentals(
        get_instrument_repository(session),
        get_ohlcv_bars_use_case(session),  # type: ignore[arg-type]
    )


def get_instrument_composite_use_case(session: AsyncSession) -> GetInstrumentComposite:
    from bolsa_application.get_instrument_composite import GetInstrumentComposite

    return GetInstrumentComposite(
        get_instrument_repository(session),
        get_ohlcv_bars_use_case(session),  # type: ignore[arg-type]
    )


def get_run_fundamental_screener_use_case(session: AsyncSession) -> RunFundamentalScreener:
    from bolsa_application.refresh_instrument_fundamentals import RefreshFundamentalsBatch
    from bolsa_application.run_fundamental_screener import RunFundamentalScreener

    instruments = get_instrument_repository(session)
    return RunFundamentalScreener(
        instruments,
        get_list_repository(session),
        refresher=RefreshFundamentalsBatch(instruments),
    )


def get_propose_paper_d_use_case(session: AsyncSession) -> ProposePaperDPlan:
    from bolsa_application.paper_d_propose import ProposePaperDPlan

    return ProposePaperDPlan(
        get_instrument_repository(session),
        get_list_repository(session),
        router=get_execution_router_use_case(session),
        policies=get_execution_policy_repository(session),
        accounts=get_account_repository(session),
    )


def get_run_fa_weekly_pipeline_use_case(session: AsyncSession) -> RunFaWeeklyPipeline:
    from bolsa_application.fa_weekly_pipeline import RunFaWeeklyPipeline

    return RunFaWeeklyPipeline(
        get_run_fundamental_screener_use_case(session),
        get_propose_paper_d_use_case(session),
    )


def get_instrument_db_inventory_use_case(session: AsyncSession) -> GetInstrumentDbInventory:
    return GetInstrumentDbInventory(session)


def get_validate_instrument_xtb_use_case(session: AsyncSession) -> ValidateInstrumentWithXtb:
    settings = get_settings()
    return ValidateInstrumentWithXtb(
        get_instrument_repository(session),
        get_instrument_detail_use_case(session),
        get_sync_log_repository(session),
        settings.xtb_bridge_url,
    )


def get_search_instruments_use_case(session: AsyncSession) -> SearchInstruments:
    return SearchInstruments(get_instrument_repository(session))


def get_import_instrument_use_case(session: AsyncSession) -> ImportInstrument:
    return ImportInstrument(
        get_instrument_repository(session),
        get_sync_instrument_use_case(session),
    )


def get_instrument_detail_use_case(session: AsyncSession) -> GetInstrumentDetail:
    return GetInstrumentDetail(get_instrument_repository(session), get_ohlcv_repository(session))


def get_ohlcv_bars_use_case(session: AsyncSession) -> GetOhlcvBars:
    return GetOhlcvBars(get_instrument_repository(session), get_ohlcv_repository(session))


def get_instrument_indicators_use_case(session: AsyncSession) -> GetInstrumentIndicators:
    return GetInstrumentIndicators(get_ohlcv_bars_use_case(session))


def get_sync_instrument_use_case(session: AsyncSession) -> SyncInstrumentDailyBars:
    return SyncInstrumentDailyBars(
        get_instrument_repository(session),
        get_ohlcv_repository(session),
        get_sync_log_repository(session),
    )


def get_database_summary_use_case(session: AsyncSession) -> GetDatabaseSummary:
    return GetDatabaseSummary(session)


def get_database_maintenance_use_case(session: AsyncSession) -> GetDatabaseMaintenance:
    """Diagnóstico read-only de la BD: esquema, capacidad, mantenimiento y copias.

    El head esperado sale del propio árbol de migraciones (``build_provenance``), la misma
    autoridad que usa ``/health/ready``: una sola fuente de verdad, sin constantes a mano.
    """
    from bolsa_api.provenance import build_provenance

    return GetDatabaseMaintenance(
        session,
        schema_contract=SchemaContractAdapter(),
        backup_inventory=BackupInventoryAdapter(),
        expected_head=build_provenance().schema_revision,
        backup_stale_hours=backup_stale_hours(),
    )


def get_create_database_backup_use_case(request: Request) -> CreateDatabaseBackup:
    """Copia de BD bajo demanda: mismo script, mismo directorio y misma regla de frescura
    que ``pnpm db:dump`` y que el diagnóstico.

    El cerrojo usa una conexión dedicada del engine de la app (no la sesión del request):
    un advisory lock de sesión devuelto al pool quedaría tomado en una conexión reutilizable.
    """
    from bolsa_api.provenance import build_provenance

    settings = get_settings()
    engine = cast(AsyncEngine, request.app.state.engine)
    return CreateDatabaseBackup(
        runner=NodeBackupRunner(),
        lock=PostgresMaintenanceLock(engine),
        audit=JsonlMaintenanceAudit(),
        backup_inventory=BackupInventoryAdapter(),
        backup_directory=backup_directory(),
        expected_head=build_provenance().schema_revision,
        backup_stale_hours=backup_stale_hours(),
        production=is_production_environment(settings.environment),
    )


def get_instrument_removal_preview_use_case(session: AsyncSession) -> GetInstrumentRemovalPreview:
    return GetInstrumentRemovalPreview(session)


def get_remove_instrument_from_list_use_case(session: AsyncSession) -> RemoveInstrumentFromList:
    return RemoveInstrumentFromList(session)


def get_delete_instrument_use_case(session: AsyncSession) -> DeleteInstrument:
    return DeleteInstrument(session)


def get_list_orphan_instruments_use_case(session: AsyncSession) -> ListOrphanInstruments:
    return ListOrphanInstruments(session)


def get_purge_orphan_instruments_use_case(session: AsyncSession) -> PurgeOrphanInstruments:
    return PurgeOrphanInstruments(session)


def get_list_closed_simulated_accounts_use_case(
    session: AsyncSession,
) -> ListClosedSimulatedAccounts:
    return ListClosedSimulatedAccounts(session)


def get_purge_closed_simulated_accounts_use_case(
    session: AsyncSession,
) -> PurgeClosedSimulatedAccounts:
    return PurgeClosedSimulatedAccounts(session)


def get_instrument_data_status_use_case(session: AsyncSession) -> GetInstrumentDataStatus:
    settings = get_settings()
    return GetInstrumentDataStatus(
        get_instrument_repository(session),
        get_ohlcv_repository(session),
        get_instrument_detail_use_case(session),
        settings.xtb_bridge_url,
        calendar_manifest_resolver=_runtime_calendar_resolver(),
        allow_legacy_calendar=_calendar_allow_legacy(),
    )


def _xtb_bridge_url_resolver(session: AsyncSession) -> Callable[[], Awaitable[str | None]]:
    """Resuelve la URL del bridge desde la configuración efectiva (BD + entorno).

    Se evalúa en cada petición: un cambio en Configuración no exige reiniciar el proceso.
    Un proveedor deshabilitado devuelve ``None`` (no se consulta el bridge).
    """

    async def _resolve() -> str | None:
        config = await get_market_provider_config_resolver(session).get("xtb")
        if config is None or not config.usable:
            return None
        return config.base_url

    return _resolve


def get_live_quote_use_case(session: AsyncSession) -> GetInstrumentLiveQuote:
    settings = get_settings()
    return GetInstrumentLiveQuote(
        get_instrument_repository(session),
        settings.xtb_bridge_url,
        xtb_bridge_url_resolver=_xtb_bridge_url_resolver(session),
    )


def get_live_quotes_use_case(session: AsyncSession) -> GetInstrumentLiveQuotes:
    settings = get_settings()
    return GetInstrumentLiveQuotes(
        get_instrument_repository(session),
        settings.xtb_bridge_url,
        xtb_bridge_url_resolver=_xtb_bridge_url_resolver(session),
    )


def get_market_provider_settings_repository(
    session: AsyncSession,
) -> SqlAlchemyMarketProviderSettingsRepository:
    return SqlAlchemyMarketProviderSettingsRepository(session)


def get_market_provider_config_resolver(
    session: AsyncSession,
    *,
    refresh: bool = False,
) -> MarketProviderConfigResolver:
    return MarketProviderConfigResolver(
        get_market_provider_settings_repository(session),
        xtb_bridge_url=get_settings().xtb_bridge_url,
    )


def get_list_market_providers_use_case(session: AsyncSession) -> ListMarketProviderConfigs:
    return ListMarketProviderConfigs(get_market_provider_config_resolver(session))


def get_update_market_provider_use_case(
    session: AsyncSession,
) -> UpdateMarketProviderConfig:
    return UpdateMarketProviderConfig(
        get_market_provider_settings_repository(session),
        xtb_bridge_url=get_settings().xtb_bridge_url,
    )


def get_test_provider_connection_use_case(
    session: AsyncSession,
) -> TestProviderConnection:
    return TestProviderConnection(
        get_market_provider_settings_repository(session),
        xtb_bridge_url=get_settings().xtb_bridge_url,
    )


async def get_market_status_use_case(
    session: AsyncSession,
    *,
    refresh: bool = False,
    live: bool = True,
) -> GetMarketStatus:
    """Estado de proveedores a partir de la configuración efectiva persistida.

    ``live=False`` devuelve solo lo persistido: es la lectura del icono de la barra
    (060), para que un GET no genere tráfico a los proveedores.
    """
    resolver = get_market_provider_config_resolver(session)
    return GetMarketStatus(await resolver.list_configs(refresh=refresh), live=live)


def get_provider_check_policy_use_case(session: AsyncSession) -> GetProviderCheckPolicy:
    """Política ON/OFF + intervalo de la comprobación periódica de proveedores."""
    return GetProviderCheckPolicy(get_sync_scheduler_repository(session))


def get_fx_rate_use_case() -> GetFxRate:
    return GetFxRate()


def get_list_backtests_use_case(session: AsyncSession) -> ListBacktestRuns:
    return ListBacktestRuns(get_backtest_repository(session))


def get_prune_backtests_use_case(session: AsyncSession) -> PruneBacktestRuns:
    return PruneBacktestRuns(get_backtest_repository(session))


def get_backtest_run_use_case(session: AsyncSession) -> GetBacktestRun:
    return GetBacktestRun(get_backtest_repository(session))


def get_run_backtest_use_case(session: AsyncSession) -> RunAndSaveBacktest:
    return RunAndSaveBacktest(
        get_instrument_repository(session),
        get_ohlcv_repository(session),
        get_backtest_repository(session),
        get_strategy_definition_repository(session),
        get_research_trial_repository(session),
        get_research_evidence_repository(session),
        get_hypothesis_repository(session),
        get_hypothesis_belief_repository(session),
    )


def get_run_scan_use_case(session: AsyncSession) -> RunScan:
    instruments = get_instrument_repository(session)
    return RunScan(
        instruments,
        get_ohlcv_repository(session),
        get_strategy_definition_repository(session),
        get_list_repository(session),
        feature_cache=get_feature_cache(),
        feature_port=get_feature_port(),
        event_bus=get_platform_event_bus(session),
        fundamentals_batch_refresher=RefreshFundamentalsBatch(instruments),
        calendar_manifest_resolver=_runtime_calendar_resolver(),
        allow_legacy_calendar=_calendar_allow_legacy(),
    )


def get_scan_job_repository(session: AsyncSession) -> SqlAlchemyScanJobRepository:
    return SqlAlchemyScanJobRepository(session)


def get_data_snapshot_repository(session: AsyncSession) -> SqlAlchemyDataSnapshotRepository:
    return SqlAlchemyDataSnapshotRepository(session)


def get_scan_manifest_repository(session: AsyncSession) -> SqlAlchemyScanManifestRepository:
    return SqlAlchemyScanManifestRepository(session)


def get_persist_scan_manifest_use_case(session: AsyncSession) -> PersistScanManifest:
    return PersistScanManifest(
        get_data_snapshot_repository(session),
        get_scan_manifest_repository(session),
    )


def get_scan_manifest_use_case(session: AsyncSession) -> GetScanManifest:
    return GetScanManifest(get_scan_manifest_repository(session))


def get_enqueue_scan_job_use_case(session: AsyncSession) -> EnqueueScanJob:
    settings = get_settings()
    backend = settings.scan_queue_backend.lower()
    redis_queue = None
    arq_queue = None
    if backend == "redis":
        redis_queue = ScanJobRedisQueue(settings.redis_url)
    elif backend == "arq":
        arq_queue = ScanJobArqQueue(settings.redis_url)
    return EnqueueScanJob(
        get_scan_job_repository(session),
        get_list_repository(session),
        redis_queue=redis_queue,
        arq_queue=arq_queue,
    )


def get_scan_job_use_case(session: AsyncSession) -> GetScanJob:
    return GetScanJob(get_scan_job_repository(session))


def get_list_scan_jobs_use_case(session: AsyncSession) -> ListScanJobs:
    return ListScanJobs(get_scan_job_repository(session))


def get_process_scan_job_use_case(session: AsyncSession) -> ProcessScanJob:
    return ProcessScanJob(
        get_scan_job_repository(session),
        get_run_scan_use_case(session),
        get_feature_cache(),
        get_persist_scan_manifest_use_case(session),
        tracker_repository=get_tracker_definition_repository(session),
        policy_repository=get_execution_policy_repository(session),
        execution_router=get_execution_router_use_case(session),
        opportunity_propose=get_propose_recommendation_use_case(session),
    )


def get_run_sma_grid_optimize_use_case(session: AsyncSession) -> RunSmaGridOptimize:
    return RunSmaGridOptimize(
        get_instrument_repository(session),
        get_ohlcv_repository(session),
    )


def get_optimization_run_repository(session: AsyncSession) -> SqlAlchemyOptimizationRunRepository:
    return SqlAlchemyOptimizationRunRepository(session)


def get_run_sma_grid_optimize_and_save_use_case(session: AsyncSession) -> RunSmaGridOptimizeAndSave:
    return RunSmaGridOptimizeAndSave(
        get_run_sma_grid_optimize_use_case(session),
        get_optimization_run_repository(session),
        get_research_trial_repository(session),
        get_cognitive_repository(session),
        get_research_evidence_repository(session),
        get_hypothesis_belief_repository(session),
    )


def get_enqueue_optimization_run_use_case(session: AsyncSession) -> EnqueueOptimizationRun:
    settings = get_settings()
    arq_queue = None
    if settings.scan_queue_backend.lower() == "arq":
        arq_queue = ScanJobArqQueue(settings.redis_url)
    return EnqueueOptimizationRun(get_optimization_run_repository(session), arq_queue=arq_queue)


def get_optimization_run_use_case(session: AsyncSession) -> GetOptimizationRun:
    return GetOptimizationRun(get_optimization_run_repository(session))


def get_list_optimization_runs_use_case(session: AsyncSession) -> ListOptimizationRuns:
    return ListOptimizationRuns(get_optimization_run_repository(session))


def get_process_optimization_run_use_case(session: AsyncSession) -> ProcessOptimizationRun:
    return ProcessOptimizationRun(
        get_optimization_run_repository(session),
        get_run_sma_grid_optimize_use_case(session),
        get_research_trial_repository(session),
        get_cognitive_repository(session),
        get_research_evidence_repository(session),
        get_hypothesis_belief_repository(session),
    )


def get_strategy_definition_repository(
    session: AsyncSession,
) -> SqlAlchemyStrategyDefinitionRepository:
    return SqlAlchemyStrategyDefinitionRepository(session)


def get_list_strategies_use_case(session: AsyncSession) -> ListStrategyDefinitions:
    return ListStrategyDefinitions(get_strategy_definition_repository(session))


def get_strategy_definition_use_case(session: AsyncSession) -> GetStrategyDefinition:
    return GetStrategyDefinition(get_strategy_definition_repository(session))


def get_create_strategy_from_preset_use_case(session: AsyncSession) -> CreateStrategyFromPreset:
    return CreateStrategyFromPreset(get_strategy_definition_repository(session))


def get_create_strategy_use_case(session: AsyncSession) -> CreateStrategyDefinition:
    return CreateStrategyDefinition(get_strategy_definition_repository(session))


def get_update_strategy_use_case(session: AsyncSession) -> UpdateStrategyDefinition:
    return UpdateStrategyDefinition(get_strategy_definition_repository(session))


def get_delete_strategy_use_case(session: AsyncSession) -> DeleteStrategyDefinition:
    return DeleteStrategyDefinition(get_strategy_definition_repository(session))


def get_tracker_definition_repository(
    session: AsyncSession,
) -> SqlAlchemyTrackerDefinitionRepository:
    return SqlAlchemyTrackerDefinitionRepository(session)


def get_list_trackers_use_case(session: AsyncSession) -> ListTrackerDefinitions:
    return ListTrackerDefinitions(get_tracker_definition_repository(session))


def get_list_trackers_for_list_use_case(session: AsyncSession) -> ListTrackerDefinitionsForList:
    return ListTrackerDefinitionsForList(get_tracker_definition_repository(session))


def get_tracker_definition_use_case(session: AsyncSession) -> GetTrackerDefinition:
    return GetTrackerDefinition(get_tracker_definition_repository(session))


def get_create_tracker_use_case(session: AsyncSession) -> CreateTrackerDefinition:
    return CreateTrackerDefinition(
        get_tracker_definition_repository(session),
        get_strategy_definition_repository(session),
    )


def get_update_tracker_use_case(session: AsyncSession) -> UpdateTrackerDefinition:
    return UpdateTrackerDefinition(
        get_tracker_definition_repository(session),
        get_strategy_definition_repository(session),
    )


def get_delete_tracker_use_case(session: AsyncSession) -> DeleteTrackerDefinition:
    return DeleteTrackerDefinition(get_tracker_definition_repository(session))


def get_run_tracker_scan_use_case(session: AsyncSession) -> RunTrackerScan:
    return RunTrackerScan(
        get_tracker_definition_repository(session),
        get_run_scan_use_case(session),
        policy_repository=get_execution_policy_repository(session),
        execution_router=get_execution_router_use_case(session),
    )


def get_enqueue_tracker_scan_job_use_case(session: AsyncSession) -> EnqueueTrackerScanJob:
    return EnqueueTrackerScanJob(
        get_tracker_definition_repository(session),
        get_enqueue_scan_job_use_case(session),
    )


def get_process_tracker_schedules_use_case(session: AsyncSession) -> ProcessTrackerSchedules:
    return ProcessTrackerSchedules(
        get_tracker_definition_repository(session),
        get_list_repository(session),
        get_ohlcv_repository(session),
        get_enqueue_tracker_scan_job_use_case(session),
    )


def get_execution_policy_repository(session: AsyncSession) -> SqlAlchemyExecutionPolicyRepository:
    return SqlAlchemyExecutionPolicyRepository(session)


def get_list_execution_policies_use_case(session: AsyncSession) -> ListExecutionPolicies:
    return ListExecutionPolicies(get_execution_policy_repository(session))


def get_execution_policy_use_case(session: AsyncSession) -> GetExecutionPolicy:
    return GetExecutionPolicy(get_execution_policy_repository(session))


def get_create_execution_policy_use_case(session: AsyncSession) -> CreateExecutionPolicy:
    return CreateExecutionPolicy(
        get_execution_policy_repository(session),
        get_strategy_definition_repository(session),
        get_account_repository(session),
    )


def get_update_execution_policy_use_case(session: AsyncSession) -> UpdateExecutionPolicy:
    return UpdateExecutionPolicy(
        get_execution_policy_repository(session),
        get_strategy_definition_repository(session),
        get_account_repository(session),
    )


def get_delete_execution_policy_use_case(session: AsyncSession) -> DeleteExecutionPolicy:
    return DeleteExecutionPolicy(get_execution_policy_repository(session))


def get_cognitive_repository(session: AsyncSession) -> SqlAlchemyCognitiveRepository:
    return SqlAlchemyCognitiveRepository(session)


def get_journal_writer(session: AsyncSession) -> Any:
    return get_journal_repository(session)


class _EdgeReportAdapter:
    """Un EDGE report lookup port que envuelve el CognitiveStore (record→domain)."""

    def __init__(self, store: Any) -> None:
        self._store = store

    async def latest_edge_report(
        self,
        *,
        strategy_or_signal_ref: str | None = None,
        account_id: str | None = None,
    ) -> Any:
        from bolsa_application.cognitive_persistence import record_to_edge_report

        rec = await self._store.latest_edge_report(
            strategy_or_signal_ref=strategy_or_signal_ref,
            account_id=account_id,
        )
        if rec is None and strategy_or_signal_ref and account_id:
            # Fallback: último del account si no hay match por estrategia
            rec = await self._store.latest_edge_report(account_id=account_id)
        if rec is None:
            return None
        return record_to_edge_report(rec)


def get_propose_recommendation_use_case(session: AsyncSession) -> Any:
    """F3 propose — wiring completo del pipeline (ports flag-safe, sin cambio de wire)."""
    from bolsa_application.propose_recommendation import ProposeRecommendationFromTa
    from bolsa_application.shared_event_calendar import get_shared_market_event_calendar
    from bolsa_market.macro_snapshot import YahooMacroSnapshotPort
    from bolsa_market.news_snapshot import YahooNewsEventPort

    instruments = get_instrument_repository(session)
    calendar = get_shared_market_event_calendar()
    cognitive = get_cognitive_repository(session)
    return ProposeRecommendationFromTa(
        get_ohlcv_repository(session),
        get_feature_port(),
        instruments,
        fundamentals=instruments,
        macro_port=YahooMacroSnapshotPort(),
        edge_reports=_EdgeReportAdapter(cognitive),
        event_calendar=calendar,
        news_port=YahooNewsEventPort(calendar),
        cognitive_store=cognitive,
        prediction_store=get_prediction_repository(session),
        journal_writer=get_journal_writer(session),
        portfolio_summary=get_portfolio_summary_use_case(session),
    )


async def get_confirm_intent_use_case(session: AsyncSession) -> Any:
    """F3 confirm — wiring del ConfirmRecommendationIntent (execute_trade flag-safe).

    Escalón 3/D1: inyecta `portfolio_summary` (read-only) para la re-evaluación VETO
    de cesta en el confirm SEMI (solo aperturas). H1: inyecta el repo de instrumentos
    para resolver `proposal_sector` (mismo SoT que AUTO). H5: inyecta accounts +
    profile_store para pasar el InvestorProfile activo a `check_opening` (mismo SoT
    que AUTO).     DS-05: inyecta OHLCV para última barra → freshness gate fail-closed.
    DS-03: inyecta mandate repo → account mandate gate fail-closed (tenure BD).
    PA-1: broker_adapter=None → Confirm lazy-resolve venue tras account_id
    (memory ?? redis ?? settings_json.brokerVenue ?? env ?? paper).
    No cambia el contrato HTTP.
    """
    from bolsa_application.account_mandate_gate import SqlAlchemyAccountMandateLookup
    from bolsa_application.confirm_recommendation import ConfirmRecommendationIntent
    from bolsa_application.lifecycle_event_store import (
        AppendLifecycleEvent,
        PostgresLifecycleEventStore,
    )
    from bolsa_application.lifecycle_outbox import PostgresLifecycleOutboxStore
    from bolsa_application.live_order_store import PostgresLiveOrderStore
    from bolsa_application.persist_position_from_exit import (
        PersistPositionFromExit,
        PositionStateExitStore,
    )
    from bolsa_application.persist_position_from_fill import (
        PersistPositionFromFill,
        PositionStateStore,
    )
    from bolsa_application.persist_position_from_protect import (
        PersistPositionFromProtect,
        PositionStateProtectStore,
    )
    from bolsa_application.submit_intent_store import PostgresSubmitIntentStore
    from bolsa_infrastructure.database.repositories.position_state_repository import (
        SqlAlchemyPositionStateRepository,
    )

    repo = SqlAlchemyPositionStateRepository(session)
    execute_trade = get_execute_trade_use_case(session)
    return ConfirmRecommendationIntent(
        cognitive_store=get_cognitive_repository(session),
        execute_trade=execute_trade,
        broker_adapter=None,
        portfolio_summary=get_portfolio_summary_use_case(session),
        instruments=get_instrument_repository(session),
        accounts=get_account_repository(session),
        profile_store=get_investor_profile_repository(session),  # type: ignore[arg-type]
        ohlcv=get_ohlcv_repository(session),
        mandates=SqlAlchemyAccountMandateLookup(get_mandate_repository(session)),
        portfolio_recon=get_portfolio_recon_lookup(session),
        live_recon=get_live_recon_lookup(session),
        lifecycle_recon=get_lifecycle_recon_lookup(session),
        journal_writer=get_journal_writer(session),
        position_from_fill=PersistPositionFromFill(
            cast(PositionStateStore, repo),
            sessions=get_cognitive_repository(session),
        ),
        position_from_exit=PersistPositionFromExit(cast(PositionStateExitStore, repo)),
        position_from_protect=PersistPositionFromProtect(cast(PositionStateProtectStore, repo)),
        lifecycle_append=AppendLifecycleEvent(PostgresLifecycleEventStore(session)),
        lifecycle_outbox=PostgresLifecycleOutboxStore(session),
        submit_intent_store=PostgresSubmitIntentStore(session),
        incident_store=get_operational_incident_store(session),
        live_order_store=PostgresLiveOrderStore(session),
        instrument_data_status=get_instrument_data_status_use_case(session),
        liquidity_pit=_build_pit_liquidity_source(session),
    )


def get_prediction_repository(session: AsyncSession) -> SqlAlchemyPredictionRepository:
    from bolsa_infrastructure.database.repositories.prediction_repository import (
        SqlAlchemyPredictionRepository,
    )

    return SqlAlchemyPredictionRepository(session)


def get_investor_profile_repository(
    session: AsyncSession,
) -> SqlAlchemyInvestorProfileRepository:
    return SqlAlchemyInvestorProfileRepository(session)


def get_execution_router_use_case(session: AsyncSession) -> ExecutionRouter:
    from bolsa_application.account_mandate_gate import SqlAlchemyAccountMandateLookup
    from bolsa_application.persist_position_from_fill import (
        PersistPositionFromFill,
        PositionStateStore,
    )
    from bolsa_application.shared_event_calendar import get_shared_market_event_calendar
    from bolsa_infrastructure.database.repositories.position_state_repository import (
        SqlAlchemyPositionStateRepository,
    )

    position_store = SqlAlchemyPositionStateRepository(session)
    journal = get_journal_writer(session)
    from bolsa_application.opening_fill_handle import JournalOpeningFillHandleStore

    return ExecutionRouter(
        get_execution_policy_repository(session),
        get_account_repository(session),
        get_strategy_definition_repository(session),
        get_backtest_repository(session),
        get_execute_trade_use_case(session),
        get_portfolio_summary_use_case(session),
        event_bus=get_platform_event_bus(session),
        event_calendar=get_shared_market_event_calendar(),
        cognitive_store=get_cognitive_repository(session),
        profile_store=get_investor_profile_repository(session),  # type: ignore[arg-type]
        mandates=SqlAlchemyAccountMandateLookup(get_mandate_repository(session)),
        portfolio_recon=get_portfolio_recon_lookup(session),
        live_recon=get_live_recon_lookup(session),
        lifecycle_recon=get_lifecycle_recon_lookup(session),
        incident_store=get_operational_incident_store(session),
        journal_writer=journal,
        instrument_data_status=get_instrument_data_status_use_case(session),
        position_from_fill=PersistPositionFromFill(
            cast(PositionStateStore, position_store),
            sessions=get_cognitive_repository(session),
        ),
        opening_fill_handles=JournalOpeningFillHandleStore(journal, journal),
        # P2 (auditoría .183): el Policy Gate necesita market cap, ADV y sector para no
        # saltarse MinMarketCap/MinADV por falta de dato. El catálogo es la fuente.
        instrument_repo=get_instrument_repository(session),
    )


def get_platform_event_repository(session: AsyncSession) -> SqlAlchemyPlatformEventRepository:
    return SqlAlchemyPlatformEventRepository(session)


def get_platform_event_bus(session: AsyncSession) -> PlatformEventBus:
    return PlatformEventBus(get_platform_event_repository(session))


def get_list_platform_events_use_case(session: AsyncSession) -> ListPlatformEvents:
    return ListPlatformEvents(get_platform_event_repository(session))


def get_execute_scan_job_hits_use_case(session: AsyncSession) -> ExecuteScanJobHits:
    return ExecuteScanJobHits(
        get_scan_job_repository(session),
        get_execution_router_use_case(session),
    )


def get_position_policy_repository(session: AsyncSession) -> SqlAlchemyPositionPolicyRepository:
    return SqlAlchemyPositionPolicyRepository(session)


def get_list_position_policies_use_case(session: AsyncSession) -> ListPositionPolicies:
    return ListPositionPolicies(get_position_policy_repository(session))


def get_position_policy_use_case(session: AsyncSession) -> GetPositionPolicy:
    return GetPositionPolicy(get_position_policy_repository(session))


def get_position_policy_for_holding_use_case(session: AsyncSession) -> GetPositionPolicyForHolding:
    return GetPositionPolicyForHolding(get_position_policy_repository(session))


def get_create_position_policy_use_case(session: AsyncSession) -> CreatePositionPolicy:
    return CreatePositionPolicy(
        get_position_policy_repository(session),
        get_account_repository(session),
        get_instrument_repository(session),
        get_strategy_definition_repository(session),
        get_execution_policy_repository(session),
    )


def get_update_position_policy_use_case(session: AsyncSession) -> UpdatePositionPolicy:
    return UpdatePositionPolicy(
        get_position_policy_repository(session),
        get_strategy_definition_repository(session),
        get_execution_policy_repository(session),
    )


def get_delete_position_policy_use_case(session: AsyncSession) -> DeletePositionPolicy:
    return DeletePositionPolicy(get_position_policy_repository(session))


def get_evaluate_position_exits_use_case(session: AsyncSession) -> EvaluatePositionExits:
    from bolsa_application.persist_position_from_exit import (
        PersistPositionFromExit,
        PositionStateExitStore,
    )
    from bolsa_infrastructure.database.repositories.position_state_repository import (
        SqlAlchemyPositionStateRepository,
    )

    repo = SqlAlchemyPositionStateRepository(session)
    return EvaluatePositionExits(
        get_portfolio_summary_use_case(session),
        get_position_policy_for_holding_use_case(session),
        get_strategy_definition_repository(session),
        get_execution_policy_repository(session),
        get_ohlcv_bars_use_case(session),
        get_execution_router_use_case(session),
        position_from_exit=PersistPositionFromExit(cast(PositionStateExitStore, repo)),
    )


def get_operational_context_builder(session: AsyncSession) -> Any:
    """V1.47/V1.48 — MarketSnapshot + recon + ExecutionSnapshot (submit_intents)."""
    from bolsa_application.operational_context import (
        OhlcvMarketDataPort,
        OperationalContextBuilder,
        SubmitIntentExecutionTruth,
    )
    from bolsa_application.submit_intent_store import PostgresSubmitIntentStore

    resolver = _runtime_calendar_resolver()
    allow_legacy = _calendar_allow_legacy()
    return OperationalContextBuilder(
        OhlcvMarketDataPort(
            get_ohlcv_repository(session),
            calendar_manifest_resolver=resolver,
            allow_legacy_calendar=allow_legacy,
        ),
        portfolio_recon=get_portfolio_recon_lookup(session),
        execution_truth=SubmitIntentExecutionTruth(PostgresSubmitIntentStore(session)),
        calendar_manifest_resolver=resolver,
        allow_legacy_calendar=allow_legacy,
    )


def get_execute_position_policy_auto_use_case(
    session: AsyncSession,
    *,
    execution_policy_id: str | None = None,
) -> tuple[Any, Any]:
    """V1.45 — UC + PersistPositionFromProtect (para lookup OPEN)."""
    from bolsa_application.execute_position_policy_auto import (
        ExecutePositionPolicyAuto,
        PaperPositionSellResult,
    )
    from bolsa_application.lifecycle_event_store import (
        AppendLifecycleEvent,
        PostgresLifecycleEventStore,
    )
    from bolsa_application.lifecycle_outbox import PostgresLifecycleOutboxStore
    from bolsa_application.persist_position_from_exit import (
        PersistPositionFromExit,
        PositionStateExitStore,
    )
    from bolsa_application.persist_position_from_protect import (
        PersistPositionFromProtect,
        PositionStateProtectStore,
    )
    from bolsa_application.router_paper_position_sell import RouterPaperPositionSell
    from bolsa_infrastructure.database.repositories.position_state_repository import (
        SqlAlchemyPositionStateRepository,
    )

    repo = SqlAlchemyPositionStateRepository(session)
    protect = PersistPositionFromProtect(cast(PositionStateProtectStore, repo))
    exit_persist = PersistPositionFromExit(cast(PositionStateExitStore, repo))

    class _BlockedSell:
        async def sell(self, **kwargs: Any) -> PaperPositionSellResult:
            _ = kwargs
            return PaperPositionSellResult(
                status="blocked",
                reason="executionPolicyId_required",
            )

    if execution_policy_id and str(execution_policy_id).strip():
        sell: Any = RouterPaperPositionSell(
            get_execution_router_use_case(session),
            execution_policy_id=str(execution_policy_id).strip(),
        )
    else:
        sell = _BlockedSell()

    uc = ExecutePositionPolicyAuto(
        protect=protect,
        exit_persist=exit_persist,
        sell=sell,
        lifecycle_append=AppendLifecycleEvent(PostgresLifecycleEventStore(session)),
        lifecycle_outbox=PostgresLifecycleOutboxStore(session),
    )
    return uc, protect


def get_paper_desk_cycle_use_case(
    session: AsyncSession,
    *,
    execution_policy_id: str | None = None,
    dry_run: bool = True,
) -> Any:
    """V1.49 — PaperDeskCycle (EntryTick Estudio + PositionTick + OperationalContext)."""
    from bolsa_application.lists import GetInstrumentList
    from bolsa_application.paper_desk_cycle import PaperDeskCycle
    from bolsa_application.paper_desk_entry import EstudioPaperDeskEntry
    from bolsa_infrastructure.database.repositories.position_state_repository import (
        SqlAlchemyPositionStateRepository,
    )

    repo = SqlAlchemyPositionStateRepository(session)

    class _OpenAdapter:
        async def list_open(self, account_id: str) -> list[Any]:
            return list(await repo.list_open_for_account(account_id))

    execute_auto = None
    if not dry_run:
        execute_auto, _protect = get_execute_position_policy_auto_use_case(
            session, execution_policy_id=execution_policy_id
        )

    from bolsa_application.opening_fill_handle import (
        JournalOpeningFillHandleStore,
        RecoverOrphanOpeningFills,
    )
    from bolsa_application.persist_position_from_fill import (
        PersistPositionFromFill,
        PositionStateStore,
    )

    journal = get_journal_writer(session)
    recover = RecoverOrphanOpeningFills(
        handles=JournalOpeningFillHandleStore(journal, journal),
        persist=PersistPositionFromFill(
            cast(PositionStateStore, repo),
            sessions=get_cognitive_repository(session),
        ),
    )

    return PaperDeskCycle(
        entry=EstudioPaperDeskEntry(
            propose=get_propose_estudio_auto_use_case(session),
            estudio_list=GetInstrumentList(get_list_repository(session)),
        ),
        open_positions=_OpenAdapter(),
        execute_auto=execute_auto,
        context_builder=get_operational_context_builder(session),
        recover_orphans=recover,
        accounts=get_account_repository(session),
    )


def get_draft_strategy_from_prompt_use_case() -> DraftStrategyFromPrompt:
    return DraftStrategyFromPrompt()


def get_draft_indicator_from_prompt_use_case() -> DraftIndicatorFromPrompt:
    return DraftIndicatorFromPrompt()


def get_sync_scheduler_repository(session: AsyncSession) -> SqlAlchemySyncSchedulerRepository:
    return SqlAlchemySyncSchedulerRepository(session)


def get_sync_settings_use_case(session: AsyncSession) -> GetSyncSettings:
    return GetSyncSettings(get_sync_scheduler_repository(session))


def get_update_sync_settings_use_case(session: AsyncSession) -> UpdateSyncSettings:
    return UpdateSyncSettings(get_sync_scheduler_repository(session))


def get_list_sync_queue_use_case(session: AsyncSession) -> ListSyncQueue:
    return ListSyncQueue(get_sync_scheduler_repository(session))


def get_enqueue_stale_use_case(session: AsyncSession) -> EnqueueStaleInstruments:
    return EnqueueStaleInstruments(
        get_instrument_repository(session),
        get_sync_scheduler_repository(session),
        get_instrument_data_status_use_case(session),
        provider_resolver=get_market_provider_config_resolver(session),
    )


def get_process_sync_queue_use_case(session: AsyncSession) -> ProcessNextSyncQueueItem:
    return ProcessNextSyncQueueItem(
        get_sync_scheduler_repository(session),
        get_sync_instrument_use_case(session),
        provider_resolver=get_market_provider_config_resolver(session),
    )


def get_pending_order_repository(session: AsyncSession) -> SqlAlchemyPendingOrderRepository:
    return SqlAlchemyPendingOrderRepository(session)


def get_position_state_repository(session: AsyncSession) -> SqlAlchemyPositionStateRepository:
    return SqlAlchemyPositionStateRepository(session)


def get_list_pending_orders_use_case(session: AsyncSession) -> ListPendingOrders:
    return ListPendingOrders(get_pending_order_repository(session), get_account_repository(session))


def get_create_pending_order_use_case(session: AsyncSession) -> CreatePendingOrder:
    return CreatePendingOrder(
        get_pending_order_repository(session),
        get_account_repository(session),
    )


def get_delete_pending_order_use_case(session: AsyncSession) -> DeletePendingOrder:
    return DeletePendingOrder(
        get_pending_order_repository(session),
        get_account_repository(session),
    )


async def get_fill_pending_order_use_case(session: AsyncSession) -> FillPendingOrder:
    """ADR-031 — fill de pending_orders con check_opening (aperturas).

    PA-1: broker_adapter=None → Fill lazy-resolve venue tras account_id.
    """
    from bolsa_application.account_mandate_gate import SqlAlchemyAccountMandateLookup
    from bolsa_application.lifecycle_outbox import PostgresLifecycleOutboxStore
    from bolsa_application.persist_position_from_exit import (
        PersistPositionFromExit,
        PositionStateExitStore,
    )
    from bolsa_application.persist_position_from_fill import (
        PersistPositionFromFill,
        PositionStateStore,
    )
    from bolsa_application.portfolio_auto_policy import PostgresPortfolioAutoPolicyStore
    from bolsa_application.reservation_store import PostgresReservationStore
    from bolsa_infrastructure.database.repositories.position_state_repository import (
        SqlAlchemyPositionStateRepository,
    )

    repo = SqlAlchemyPositionStateRepository(session)
    execute_trade = get_execute_trade_use_case(session)
    return FillPendingOrder(
        get_pending_order_repository(session),
        get_account_repository(session),
        execute_trade=execute_trade,
        broker_adapter=None,
        portfolio_summary=get_portfolio_summary_use_case(session),
        instruments=get_instrument_repository(session),
        accounts=get_account_repository(session),
        profile_store=get_investor_profile_repository(session),  # type: ignore[arg-type]
        ohlcv=get_ohlcv_repository(session),
        mandates=SqlAlchemyAccountMandateLookup(get_mandate_repository(session)),
        portfolio_recon=get_portfolio_recon_lookup(session),
        live_recon=get_live_recon_lookup(session),
        lifecycle_recon=get_lifecycle_recon_lookup(session),
        incident_store=get_operational_incident_store(session),
        instrument_data_status=get_instrument_data_status_use_case(session),
        position_from_fill=PersistPositionFromFill(
            cast(PositionStateStore, repo),
            sessions=get_cognitive_repository(session),
        ),
        position_from_exit=PersistPositionFromExit(cast(PositionStateExitStore, repo)),
        lifecycle_outbox=PostgresLifecycleOutboxStore(session),
        portfolio_auto_policy=PostgresPortfolioAutoPolicyStore(session),
        reservation_store=PostgresReservationStore(session),
        liquidity_pit=_build_pit_liquidity_source(session),
    )


def get_account_core_r_state_use_case(session: AsyncSession) -> GetAccountCoreRState:
    return GetAccountCoreRState(get_core_r_repository(session))


def get_sync_core_r_state_use_case(session: AsyncSession) -> SyncAccountCoreRState:
    return SyncAccountCoreRState(get_core_r_repository(session))


def get_account_supervised_f3_state_use_case(
    session: AsyncSession,
) -> GetAccountSupervisedF3State:
    return GetAccountSupervisedF3State(get_supervised_f3_repository(session))


def get_sync_supervised_f3_state_use_case(session: AsyncSession) -> SyncAccountSupervisedF3State:
    return SyncAccountSupervisedF3State(get_supervised_f3_repository(session))


def get_account_mandates_use_case(session: AsyncSession) -> GetAccountMandates:
    return GetAccountMandates(get_mandate_repository(session))


def get_sync_account_mandates_use_case(session: AsyncSession) -> SyncAccountMandates:
    return SyncAccountMandates(get_mandate_repository(session))


def get_daily_opinion_service(session: AsyncSession) -> DailyOpinionService:
    # El dictamen on-demand MIDE en servidor: cartera de la cuenta + chips composite/FA.
    # Los hints del navegador ya no alimentan la postura (ver daily_opinion_hints).
    return DailyOpinionService(
        SqlAlchemyInstrumentDailyOpinionRepository(session),
        SqlAlchemyInstrumentStrategyTopRepository(session),
        get_ohlcv_repository(session),
        get_instrument_repository(session),
        composite=get_instrument_composite_use_case(session),
        fundamentals=get_instrument_fundamentals_use_case(session),
        positions=get_position_state_repository(session),
    )


def get_propose_estudio_auto_use_case(session: AsyncSession) -> Any:
    """V1.33+ — Estudio dictamen/alarma → hit AUTO (TradePlan TRIGGERED)."""
    from bolsa_application.estudio_auto_hits import ProposeEstudioAutoOpenings

    return ProposeEstudioAutoOpenings(
        get_daily_opinion_service(session),
        get_propose_recommendation_use_case(session),
        instruments=get_instrument_repository(session),
        router=get_execution_router_use_case(session),
        policies=get_execution_policy_repository(session),
        accounts=get_account_repository(session),
    )


def get_daily_opinion_telemetry_service(session: AsyncSession) -> DailyOpinionTelemetryService:
    return DailyOpinionTelemetryService(
        SqlAlchemyInstrumentDailyOpinionRepository(session),
        get_ohlcv_repository(session),
    )


def get_estudio_auto_telemetry_service(session: AsyncSession) -> Any:
    """V1.33.2 — A6 embudo Estudio AUTO (sin propose)."""
    from bolsa_application.estudio_auto_telemetry import EstudioAutoTelemetryService

    return EstudioAutoTelemetryService(
        SqlAlchemyInstrumentDailyOpinionRepository(session),
    )

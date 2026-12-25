from fastapi import APIRouter

from bolsa_api.api.v1.routes import (
    account_evidence_policy,
    accounts,
    ai_governance,
    alerts,
    auth,
    auto_dia_d,
    auto_dia_d_feedback,
    auto_dia_d_verification,
    auto_dia_d_walk,
    auto_engine_intent,
    auto_estudio_audit,
    auto_estudio_chain,
    auto_estudio_daily,
    auto_operational_monitor,
    auto_ops_jobs,
    auto_orchestrator,
    auto_paper_evidence,
    auto_self_evaluation,
    auto_strategy_verification,
    backtests,
    core_r,
    database,
    dia_d_sim,
    drawing_replay,
    execution_policies,
    features,
    health,
    indicators_compute,
    indicators_draft,
    instrument_daily_opinions,
    instrument_narratives,
    instrument_strategy_tops,
    instrument_technical_analysis,
    instruments,
    investor_profiles,
    lifecycle,
    lists,
    mandates,
    market,
    market_indices,
    paper_d,
    paper_desk,
    pending_orders,
    platform_events,
    portfolio,
    portfolio_auto_feedback,
    portfolio_auto_policy,
    position_automation,
    position_policies,
    predictions,
    research,
    risk,
    scans,
    signal_alerts,
    signals_evaluate,
    strategies,
    supervised_f3,
    sync,
    top3_opportunities,
    trackers,
    workspaces,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router, tags=["health"])
api_v1_router.include_router(ai_governance.router, tags=["ai"])
api_v1_router.include_router(features.router, tags=["features"])
api_v1_router.include_router(predictions.router, tags=["predictions"])
api_v1_router.include_router(database.router, tags=["database"])
api_v1_router.include_router(auth.router, tags=["auth"])
api_v1_router.include_router(instruments.router, tags=["instruments"])
api_v1_router.include_router(instrument_strategy_tops.router, tags=["instrument-strategy-tops"])
api_v1_router.include_router(instrument_narratives.router, tags=["instrument-narratives"])
api_v1_router.include_router(instrument_daily_opinions.router, tags=["instrument-daily-opinions"])
api_v1_router.include_router(
    instrument_technical_analysis.router,
    tags=["instrument-technical-analysis"],
)
api_v1_router.include_router(indicators_compute.router, tags=["indicators"])
api_v1_router.include_router(indicators_draft.router, tags=["indicators"])
api_v1_router.include_router(signals_evaluate.router, tags=["signals"])
api_v1_router.include_router(scans.router, tags=["scans"])
api_v1_router.include_router(paper_d.router, tags=["paper-d"])
api_v1_router.include_router(risk.router, tags=["risk"])
api_v1_router.include_router(signal_alerts.router, tags=["signal-alerts"])
api_v1_router.include_router(drawing_replay.router, tags=["drawings"])
api_v1_router.include_router(lists.router, tags=["lists"])
api_v1_router.include_router(market_indices.router, tags=["market-indices"])
api_v1_router.include_router(alerts.router, tags=["alerts"])
api_v1_router.include_router(accounts.router, tags=["accounts"])
api_v1_router.include_router(auto_self_evaluation.router, tags=["auto"])
api_v1_router.include_router(auto_operational_monitor.router, tags=["auto"])
api_v1_router.include_router(auto_engine_intent.router, tags=["auto"])
api_v1_router.include_router(account_evidence_policy.router, tags=["accounts"])
api_v1_router.include_router(portfolio_auto_policy.router, tags=["accounts"])
api_v1_router.include_router(portfolio_auto_feedback.router, tags=["accounts"])
api_v1_router.include_router(auto_paper_evidence.router, tags=["auto"])
api_v1_router.include_router(auto_dia_d.router, tags=["auto"])
api_v1_router.include_router(auto_dia_d_feedback.router, tags=["auto"])
api_v1_router.include_router(auto_dia_d_verification.router, tags=["auto"])
api_v1_router.include_router(auto_dia_d_walk.router, tags=["auto"])
api_v1_router.include_router(auto_strategy_verification.router, tags=["auto"])
api_v1_router.include_router(auto_estudio_audit.router, tags=["auto"])
api_v1_router.include_router(auto_estudio_chain.router, tags=["auto"])
api_v1_router.include_router(auto_ops_jobs.router, tags=["auto"])
api_v1_router.include_router(dia_d_sim.router, tags=["dia-d-sim"])
# R2 (auditoría LAB 2026-11-16): disparador gobernado del embudo (techo FINALISTA).
api_v1_router.include_router(auto_orchestrator.router, tags=["auto"])
api_v1_router.include_router(auto_estudio_daily.router, tags=["auto"])
api_v1_router.include_router(top3_opportunities.router, tags=["auto"])
api_v1_router.include_router(mandates.router, tags=["mandates"])
api_v1_router.include_router(core_r.router, tags=["core-r"])
api_v1_router.include_router(supervised_f3.router, tags=["supervised-f3"])
api_v1_router.include_router(investor_profiles.router, tags=["investor-profiles"])
api_v1_router.include_router(portfolio.router, tags=["portfolio"])
api_v1_router.include_router(lifecycle.router)
api_v1_router.include_router(backtests.router, tags=["backtests"])
api_v1_router.include_router(research.router, tags=["research"])
api_v1_router.include_router(strategies.router, tags=["strategies"])
api_v1_router.include_router(trackers.router, tags=["trackers"])
api_v1_router.include_router(execution_policies.router, tags=["execution-policies"])
api_v1_router.include_router(position_policies.router, tags=["position-policies"])
api_v1_router.include_router(position_automation.router, tags=["position-automation"])
api_v1_router.include_router(paper_desk.router, tags=["paper-desk"])
api_v1_router.include_router(platform_events.router, tags=["platform-events"])
api_v1_router.include_router(market.router, tags=["market"])
api_v1_router.include_router(workspaces.router, tags=["workspaces"])
api_v1_router.include_router(sync.router, tags=["sync"])
api_v1_router.include_router(pending_orders.router, tags=["pending-orders"])

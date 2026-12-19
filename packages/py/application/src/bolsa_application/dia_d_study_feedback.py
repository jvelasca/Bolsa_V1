"""Realimentación automática del viaje DÍA-D con diario durable.

Solo un run certificable escribe operativa virtual. Cada cambio registra
qué, cuándo, por qué, antes/después, runId y experimento. Dinero virtual.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

__all__ = [
    "CERTIFIABLE_MIN_SESSIONS",
    "build_feedback_journal_entries",
    "journal_payload_rows",
    "persist_study_feedback_after_run",
    "study_run_is_certifiable",
]

CERTIFIABLE_MIN_SESSIONS = 60
_VALID_STUDY_EXPERIMENTS = frozenset({"walk_forward", "counterfactual"})
_PARTIAL_MARKERS = frozenset(
    {
        "quality_history_short",
        "fa_pit_missing",
        "funnel_insufficient_bars",
        "funnel_no_scored_presets",
        "walk_forward_partial",
        "pit_sector_missing",
        "strategy_not_resolved",
    }
)


def study_run_is_certifiable(result: Mapping[str, Any] | None) -> bool:
    """True si el run puede realimentar: sesiones suficientes, experimento declarado y sin hueco grave."""
    if not isinstance(result, Mapping):
        return False
    experiment = str(result.get("studyExperiment") or "").strip()
    if experiment not in _VALID_STUDY_EXPERIMENTS:
        return False
    if result.get("aborted"):
        return False
    used = result.get("usedTradingDays")
    try:
        sessions = int(used) if used is not None else len(result.get("dailyCurve") or [])
    except (TypeError, ValueError):
        sessions = 0
    if sessions < CERTIFIABLE_MIN_SESSIONS:
        return False
    gaps = {
        str(gap).strip()
        for gap in (result.get("declaredGaps") or [])
        if str(gap).strip()
    }
    quality = result.get("qualityGate")
    if isinstance(quality, Mapping) and quality.get("passed") is False:
        return False
    if gaps & _PARTIAL_MARKERS:
        # histórico corto declarado: el tramo real puede informar, no reescribir
        # la operativa de 5 años.
        if "quality_history_short" in gaps and sessions >= CERTIFIABLE_MIN_SESSIONS:
            return False
        if gaps & (_PARTIAL_MARKERS - {"quality_history_short"}):
            return False
    return True


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_feedback_journal_entries(
    *,
    run_id: str,
    account_id: str,
    instrument_id: str,
    symbol: str,
    experiment: str,
    result: Mapping[str, Any],
    before: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Propone asientos de diario a partir del veredicto y del TOP walk-forward."""
    verdict = result.get("valueVerdict")
    verdict_map = verdict if isinstance(verdict, Mapping) else {}
    kind = str(verdict_map.get("verdict") or "INCONCLUSIVE")
    funnel = result.get("studyFunnel")
    funnel_map = funnel if isinstance(funnel, Mapping) else {}
    operating = funnel_map.get("operating")
    operating_map = operating if isinstance(operating, Mapping) else {}
    identity = result.get("strategyIdentity")
    identity_map = identity if isinstance(identity, Mapping) else {}
    when = _now_iso()
    base_before = dict(before or {})
    entries: list[dict[str, Any]] = []

    def _entry(
        *,
        action: str,
        why: str,
        after: Mapping[str, Any],
    ) -> dict[str, Any]:
        return {
            "id": f"ddj_{uuid4().hex}",
            "runId": run_id,
            "accountId": account_id,
            "instrumentId": instrument_id,
            "symbol": symbol,
            "experiment": experiment,
            "action": action,
            "when": when,
            "why": why,
            "before": dict(base_before),
            "after": dict(after),
            "evidence": {
                "verdict": kind,
                "netReturnPct": verdict_map.get("netReturnPct"),
                "excessVsBuyHoldPct": verdict_map.get("excessVsBuyHoldPct"),
                "closedRoundTrips": verdict_map.get("closedRoundTrips"),
                "usedTradingDays": result.get("usedTradingDays"),
            },
        }

    if kind == "REFUTED":
        entries.append(
            _entry(
                action="enqueue_relab",
                why=(
                    "El viaje DÍA-D refutó la operativa (neto o exceso vs B&H "
                    "negativo con muestra suficiente). Se pide re-Lab del valor."
                ),
                after={"pendingRelab": True, "symbol": symbol},
            )
        )
        entries.append(
            _entry(
                action="freeze_buys",
                why="Refutación DÍA-D: se congelan compras virtuales del valor hasta re-Lab.",
                after={"buysFrozen": True, "symbol": symbol},
            )
        )
    elif kind == "CONFIRMED":
        entries.append(
            _entry(
                action="reweight_up",
                why=(
                    "El viaje DÍA-D confirmó neto y exceso vs B&H positivos "
                    "con al menos dos round-trips cerrados."
                ),
                after={"weightDelta": 0.15, "symbol": symbol},
            )
        )
    else:
        entries.append(
            _entry(
                action="enqueue_relab",
                why="Veredicto inconcluso: se encola re-Lab para no dejar la operativa sin reevaluación.",
                after={"pendingRelab": True, "symbol": symbol},
            )
        )

    new_preset = str(
        operating_map.get("presetKey")
        or identity_map.get("presetKey")
        or ""
    ).strip()
    prev_preset = str(base_before.get("presetKey") or "").strip()
    if new_preset and new_preset != prev_preset:
        entries.append(
            _entry(
                action="replace_finalist_1",
                why=(
                    f"El estudio walk-forward deja como Finalista #1 `{new_preset}` "
                    f"(antes `{prev_preset or 'sin dato'}`)."
                ),
                after={
                    "presetKey": new_preset,
                    "strategyDefinitionId": operating_map.get("strategyDefinitionId")
                    or identity_map.get("strategyDefinitionId"),
                    "top3": funnel_map.get("top3"),
                },
            )
        )

    fa_gaps = [
        str(gap)
        for gap in (result.get("declaredGaps") or [])
        if str(gap).startswith("fa_")
    ]
    if fa_gaps:
        entries.append(
            _entry(
                action="fa_veto_note",
                why="El estudio declaró veto o hueco FA; el dictamen en tiempo real debe respetar el mismo gate.",
                after={"faGaps": fa_gaps},
            )
        )
    return entries


def journal_payload_rows(entries: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Normaliza asientos para persistencia JSON."""
    return [dict(row) for row in entries]


async def persist_study_feedback_after_run(
    session: Any,
    *,
    run_id: str,
    account_id: str,
    instrument_id: str,
    symbol: str,
    experiment: str,
    result: dict[str, Any],
) -> list[dict[str, Any]]:
    """Si el run es certificable, aplica cambios virtuales y persiste el diario."""
    from datetime import UTC, datetime

    from dataclasses import replace

    from bolsa_application.portfolio_auto_feedback import (
        FeedbackAuditLog,
        FeedbackSignalEvent,
        apply_feedback_signal,
        load_feedback_state,
        persist_feedback_actions,
    )
    from bolsa_application.portfolio_auto_policy import PostgresPortfolioAutoPolicyStore
    from bolsa_infrastructure.database.models.tables import DiaDStudyFeedbackJournalRow
    from bolsa_infrastructure.database.repositories.instrument_strategy_top_repository import (
        SqlAlchemyInstrumentStrategyTopRepository,
    )

    declared_experiment = str(result.get("studyExperiment") or "").strip()
    if declared_experiment not in _VALID_STUDY_EXPERIMENTS:
        gap = (
            "study_experiment_missing"
            if not declared_experiment
            else "study_experiment_invalid"
        )
        gaps = {
            str(item).strip()
            for item in (result.get("declaredGaps") or [])
            if str(item).strip()
        }
        gaps.add(gap)
        result["declaredGaps"] = sorted(gaps)
        result["feedbackJournal"] = []
        result["feedbackApplied"] = False
        result["feedbackSkipReason"] = gap
        return []
    requested_experiment = str(experiment or "").strip()
    if requested_experiment and requested_experiment != declared_experiment:
        gap = "study_experiment_mismatch"
        gaps = {
            str(item).strip()
            for item in (result.get("declaredGaps") or [])
            if str(item).strip()
        }
        gaps.add(gap)
        result["declaredGaps"] = sorted(gaps)
        result["feedbackJournal"] = []
        result["feedbackApplied"] = False
        result["feedbackSkipReason"] = gap
        return []
    # El resultado es la fuente de verdad del experimento en toda la cadena.
    experiment = declared_experiment

    if not study_run_is_certifiable(result):
        result["feedbackJournal"] = []
        result["feedbackApplied"] = False
        result["feedbackSkipReason"] = "run_not_certifiable"
        return []

    top_repo = SqlAlchemyInstrumentStrategyTopRepository(session)
    current = await top_repo.get(instrument_id, "1d")
    before: dict[str, Any] = {}
    if current is not None and current.slots:
        slot0 = current.slots[0] if isinstance(current.slots[0], dict) else {}
        before = {
            "presetKey": slot0.get("presetKey") or slot0.get("strategyType"),
            "strategyDefinitionId": slot0.get("strategyDefinitionId"),
            "status": current.status,
        }
    entries = build_feedback_journal_entries(
        run_id=run_id,
        account_id=account_id,
        instrument_id=instrument_id,
        symbol=symbol,
        experiment=experiment,
        result=result,
        before=before,
    )
    now = datetime.now(UTC)
    for entry in entries:
        session.add(
            DiaDStudyFeedbackJournalRow(
                id=str(entry["id"]),
                account_id=account_id,
                run_id=run_id,
                instrument_id=instrument_id,
                symbol=symbol,
                experiment=experiment,
                action=str(entry["action"]),
                why=str(entry["why"]),
                payload=dict(entry),
                created_at=now,
            )
        )

    policy = await PostgresPortfolioAutoPolicyStore(session, autocommit=False).load(
        account_id
    )
    # El viaje aplica cambios virtuales aunque la cuenta esté en advisory: el
    # contrato del estudio es automático y auditado. ``off`` se respeta.
    policy_apply = (
        policy
        if policy.feedback_mode == "off"
        else replace(policy, feedback_mode="governed")
    )
    verdict = result.get("valueVerdict") if isinstance(result.get("valueVerdict"), dict) else {}
    kind = str((verdict or {}).get("verdict") or "")
    signal_kind = None
    if kind == "CONFIRMED":
        signal_kind = "dia_d_confirmed"
    elif kind == "REFUTED":
        signal_kind = "dia_d_refuted"
    elif kind == "INCONCLUSIVE":
        signal_kind = "vigilance_degraded"
    if signal_kind:
        identity = (
            result.get("strategyIdentity")
            if isinstance(result.get("strategyIdentity"), dict)
            else {}
        )
        signal = FeedbackSignalEvent(
            kind=signal_kind,  # type: ignore[arg-type]
            instrument_id=instrument_id,
            strategy_definition_id=str((identity or {}).get("strategyDefinitionId") or "")
            or None,
            evidence_count=max(3, int((verdict or {}).get("closedRoundTrips") or 0)),
            detail=f"dia_d_study:{run_id}:{experiment}",
        )
        state = await load_feedback_state(session, account_id=account_id, for_update=True)
        audit = FeedbackAuditLog()
        actions = await apply_feedback_signal(
            policy=policy_apply,
            signal=signal,
            state=state,
            audit=audit,
        )
        await persist_feedback_actions(
            session,
            account_id=account_id,
            signal=signal,
            actions=actions,
            state=state,
        )

    for entry in entries:
        if entry.get("action") != "replace_finalist_1":
            continue
        after = entry.get("after") if isinstance(entry.get("after"), dict) else {}
        top3 = after.get("top3") if isinstance(after.get("top3"), list) else []
        slots = []
        for index, row in enumerate(top3[:3], start=1):
            if not isinstance(row, dict):
                continue
            slots.append(
                {
                    "rank": index,
                    "presetKey": row.get("presetKey"),
                    "strategyDefinitionId": row.get("strategyDefinitionId")
                    or f"preset:{row.get('presetKey')}",
                    "runId": f"dia_d_study:{run_id}",
                    "score": row.get("score"),
                    "label": f"#{index}",
                }
            )
        if slots:
            await top_repo.upsert(
                instrument_id=instrument_id,
                timeframe="1d",
                slots=slots,
                symbol=symbol,
                status="active",
                evidence_level="in_sample_only",
                coach_headline=f"Realimentado por viaje DÍA-D {run_id}",
            )

    try:
        from datetime import date as date_cls

        from sqlalchemy import delete

        from bolsa_infrastructure.database.models.tables import InstrumentDailyOpinionRow

        today = date_cls.today()
        await session.execute(
            delete(InstrumentDailyOpinionRow).where(
                InstrumentDailyOpinionRow.instrument_id == instrument_id,
                InstrumentDailyOpinionRow.as_of_bar_date == today,
            )
        )
        result["dictamenReview"] = {
            "invalidatedAsOf": today.isoformat(),
            "reason": "dia_d_study_feedback",
        }
    except Exception:  # noqa: BLE001 — el diario no se pierde si el dictamen no se invalida
        result["dictamenReview"] = {"skipped": True, "reason": "opinion_invalidate_failed"}

    result["feedbackJournal"] = entries
    result["feedbackApplied"] = True
    return entries

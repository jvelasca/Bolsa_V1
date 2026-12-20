"""Realimentación automática del viaje DÍA-D con diario durable.

Solo un run certificable escribe operativa virtual. Cada cambio registra
qué, cuándo, por qué, antes/después, runId y experimento. Dinero virtual.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

__all__ = [
    "CERTIFIABLE_MIN_SESSIONS",
    "build_feedback_journal_entries",
    "journal_payload_rows",
    "persist_study_feedback_after_run",
    "study_run_is_certifiable",
]

CERTIFIABLE_MIN_SESSIONS = 60
_VALID_STUDY_EXPERIMENTS = frozenset({"walk_forward", "counterfactual"})
#: Únicos huecos admitidos en un run certificable: una corrección declarada de
#: identidad canónica que no altera la validez del estudio. Cualquier otro hueco
#: —conocido o nuevo— bloquea la realimentación (fail-closed).
_NON_INVALIDATING_GAPS = frozenset({"pit_instrument_symbol_mismatch"})


def _strict_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def study_run_is_certifiable(result: Mapping[str, Any] | None) -> bool:
    """Contrato positivo de certificabilidad DÍA-D (fail-closed).

    Exige: experimento válido, run no abortado, ``qualityGate.passed is True``,
    ``truncated is False``, ventana solicitada == efectiva (ambas presentes y
    ≥ 60 sesiones reales), curva coherente con las sesiones usadas, sin
    ``windowFallback.limited``, sin fallback sectorial futuro y sin huecos
    fuera de la allowlist no invalidante.
    """
    if not isinstance(result, Mapping):
        return False
    experiment = str(result.get("studyExperiment") or "").strip()
    if experiment not in _VALID_STUDY_EXPERIMENTS:
        return False
    if result.get("aborted"):
        return False
    quality = result.get("qualityGate")
    if not isinstance(quality, Mapping) or quality.get("passed") is not True:
        return False
    if result.get("truncated") is not False:
        return False
    used = _strict_int(result.get("usedTradingDays"))
    requested = _strict_int(result.get("requestedTradingDays"))
    if used is None or requested is None:
        return False
    if used < CERTIFIABLE_MIN_SESSIONS:
        return False
    if used != requested:
        return False
    curve = result.get("dailyCurve")
    if not isinstance(curve, list) or len(curve) != used:
        return False
    fallback = result.get("windowFallback")
    if isinstance(fallback, Mapping) and fallback.get("limited") is True:
        return False
    if isinstance(fallback, Mapping) and str(fallback.get("limited")).lower() == "true":
        return False
    gaps = {
        str(gap).strip()
        for gap in (result.get("declaredGaps") or [])
        if str(gap).strip()
    }
    if gaps - _NON_INVALIDATING_GAPS:
        return False
    # Defensa extra: si el contexto declara sector posterior a D, no certifica.
    binding = result.get("bindingContext")
    effective = result.get("effectiveWindow")
    if isinstance(binding, Mapping) and isinstance(effective, Mapping):
        cut = str(effective.get("t0") or "")[:10]
        if cut:
            for row in binding.values():
                if not isinstance(row, Mapping):
                    continue
                sector_as_of = str(row.get("sectorAsOf") or "")[:10]
                if sector_as_of and sector_as_of > cut:
                    return False
    return True


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


_ENGINE_TO_JOURNAL_ACTION: dict[str, str] = {
    "reweight_down": "reweight_down",
    "reweight_up": "reweight_up",
    "buy_freeze": "freeze_buys",
    "relab": "enqueue_relab",
    "rotate_mandate": "rotate_mandate",
}

_MUTATING_JOURNAL_ACTIONS = frozenset(
    {
        "reweight_down",
        "reweight_up",
        "freeze_buys",
        "enqueue_relab",
        "replace_finalist_1",
        "rotate_mandate",
    }
)


def _journal_entries_have_applied_change(entries: Sequence[Mapping[str, Any]]) -> bool:
    for entry in entries:
        if str(entry.get("action") or "") not in _MUTATING_JOURNAL_ACTIONS:
            continue
        status = str(entry.get("status") or "applied")
        if status == "applied":
            return True
    return False


def build_feedback_journal_entries(
    *,
    run_id: str,
    account_id: str,
    instrument_id: str,
    symbol: str,
    experiment: str,
    result: Mapping[str, Any],
    before: Mapping[str, Any] | None = None,
    feedback_actions: Sequence[Any] | None = None,
    feedback_mode: str = "governed",
) -> list[dict[str, Any]]:
    """Construye asientos del diario desde acciones reales y/o propuestas.

    Con ``feedback_actions`` (las ``FeedbackAction`` devueltas por el motor) cada
    asiento refleja el resultado efectivo: ``applied``, ``suppressed`` (con su
    motivo) o ``proposed``. Sin acciones mantiene la vista de propuestas para
    usos informativos/tests aislados.
    """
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
        status: str = "proposed",
        reason: str = "proposed",
    ) -> dict[str, Any]:
        digest = sha256(f"{run_id}:{action}".encode()).hexdigest()[:24]
        return {
            "id": f"ddj_{digest}",
            "runId": run_id,
            "accountId": account_id,
            "instrumentId": instrument_id,
            "symbol": symbol,
            "experiment": experiment,
            "action": action,
            "status": status,
            "reason": reason,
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

    proposals: list[dict[str, Any]] = []
    if kind == "REFUTED":
        proposals.append(
            _entry(
                action="enqueue_relab",
                why=(
                    "El viaje DÍA-D refutó la operativa (neto o exceso vs B&H "
                    "negativo con muestra suficiente). Se pide re-Lab del valor."
                ),
                after={"pendingRelab": True, "symbol": symbol},
            )
        )
        proposals.append(
            _entry(
                action="freeze_buys",
                why="Refutación DÍA-D: se congelan compras virtuales del valor hasta re-Lab.",
                after={"buysFrozen": True, "symbol": symbol},
            )
        )
    elif kind == "CONFIRMED":
        proposals.append(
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
        proposals.append(
            _entry(
                action="enqueue_relab",
                why="Veredicto inconcluso: se encola re-Lab para no dejar la operativa sin reevaluación.",
                after={"pendingRelab": True, "symbol": symbol},
            )
        )

    if feedback_actions is None:
        entries.extend(proposals)
    else:
        actions = list(feedback_actions)
        actual = [a for a in actions if str(getattr(a, "kind", "")) != "noop"]
        if actual:
            proposal_by_action = {row["action"]: row for row in proposals}
            for action in actual:
                engine_kind = str(getattr(action, "kind", "") or "")
                journal_action = _ENGINE_TO_JOURNAL_ACTION.get(engine_kind, engine_kind)
                template = proposal_by_action.get(journal_action)
                why = (
                    str(template.get("why"))
                    if template is not None
                    else (
                        "Replicación de la realimentación DÍA-D sobre la estrategia "
                        "del valor (reducción de peso)."
                        if engine_kind == "reweight_down"
                        else f"Acción `{engine_kind}` devuelta por el motor de feedback."
                    )
                )
                if template is not None:
                    after = dict(template.get("after") or {})
                elif engine_kind == "reweight_down":
                    after = {
                        "weightDelta": -0.15,
                        "weightMultiplier": getattr(action, "weight_multiplier", None),
                        "symbol": symbol,
                    }
                elif engine_kind == "rotate_mandate":
                    after = {"rotated": True, "symbol": symbol}
                else:
                    after = {"symbol": symbol}
                applied = bool(getattr(action, "applied", False))
                entries.append(
                    _entry(
                        action=journal_action,
                        why=why,
                        after=after,
                        status="applied" if applied else "suppressed",
                        reason=str(getattr(action, "reason", "") or ""),
                    )
                )
        else:
            reason = ""
            if actions:
                reason = str(getattr(actions[0], "reason", "") or "")
            if not reason:
                reason = "no_engine_action"
            for proposal in proposals:
                entries.append(
                    _entry(
                        action=str(proposal["action"]),
                        why=str(proposal["why"]),
                        after=dict(proposal.get("after") or {}),
                        status="suppressed",
                        reason=reason,
                    )
                )

    new_preset = str(
        operating_map.get("presetKey")
        or identity_map.get("presetKey")
        or ""
    ).strip()
    prev_preset = str(base_before.get("presetKey") or "").strip()
    if new_preset and new_preset != prev_preset:
        top3_raw = funnel_map.get("top3")
        top3_rows = (
            [row for row in top3_raw[:3] if isinstance(row, Mapping)]
            if isinstance(top3_raw, list)
            else []
        )
        if feedback_mode == "off":
            replace_status = "suppressed"
            replace_reason = "feedback_off"
        elif not top3_rows:
            replace_status = "suppressed"
            replace_reason = "top3_missing"
        else:
            replace_status = "applied"
            replace_reason = "replace_finalist_1"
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
                status=replace_status,
                reason=replace_reason,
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
                status="proposed",
                reason="fa_gaps_declared",
            )
        )
    return entries


def journal_payload_rows(entries: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Normaliza asientos para persistencia JSON."""
    return [dict(row) for row in entries]


async def _load_existing_journal_entries(
    session: Any,
    *,
    run_id: str,
) -> list[dict[str, Any]]:
    """Asientos durables ya existentes para ``run_id`` (orden cronológico)."""
    import json

    from sqlalchemy import text

    result = await session.execute(
        text(
            "SELECT payload FROM dia_d_study_feedback_journal "
            "WHERE run_id = :run_id ORDER BY created_at ASC, id ASC"
        ),
        {"run_id": run_id},
    )
    if result is None:
        return []
    mappings = getattr(result, "mappings", None)
    if not callable(mappings):
        return []
    entries: list[dict[str, Any]] = []
    for row in mappings().all():
        raw = row["payload"] if isinstance(row, Mapping) else getattr(row, "payload", None)
        if isinstance(raw, Mapping):
            entries.append(dict(raw))
        elif isinstance(raw, str):
            try:
                parsed = json.loads(raw)
            except ValueError:
                continue
            if isinstance(parsed, Mapping):
                entries.append(dict(parsed))
    return entries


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
    from dataclasses import replace
    from datetime import UTC, datetime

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
        result["feedbackJournalRecorded"] = False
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
        result["feedbackJournalRecorded"] = False
        result["feedbackSkipReason"] = gap
        return []
    # El resultado es la fuente de verdad del experimento en toda la cadena.
    experiment = declared_experiment

    if not study_run_is_certifiable(result):
        result["feedbackJournal"] = []
        result["feedbackApplied"] = False
        result["feedbackJournalRecorded"] = False
        result["feedbackSkipReason"] = "run_not_certifiable"
        return []

    # Idempotencia durable: un run ya realimentado no vuelve a aplicar señales.
    existing = await _load_existing_journal_entries(session, run_id=run_id)
    if existing:
        result["feedbackJournal"] = existing
        result["feedbackApplied"] = _journal_entries_have_applied_change(existing)
        result["feedbackJournalRecorded"] = True
        result["feedbackIdempotentReplay"] = True
        result.pop("feedbackSkipReason", None)
        return existing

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

    policy = await PostgresPortfolioAutoPolicyStore(session, autocommit=False).load(
        account_id
    )
    # El viaje aplica cambios virtuales aunque la cuenta esté en advisory: el
    # contrato del estudio es automático y auditado. ``off`` se respeta en todas
    # las mutaciones (motor de feedback y TOP durable).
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

    actions: list[Any] = []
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
            # Unidad de evidencia = round-trips cerrados reales del veredicto.
            # Sin inflado mínimo: si son < umbral el motor responde
            # ``evidence_below_threshold`` y no aplica reweight.
            evidence_count=int((verdict or {}).get("closedRoundTrips") or 0),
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

    # El diario se construye a partir de las acciones reales del motor (y del
    # estado real del TOP), no de propuestas previas.
    entries = build_feedback_journal_entries(
        run_id=run_id,
        account_id=account_id,
        instrument_id=instrument_id,
        symbol=symbol,
        experiment=experiment,
        result=result,
        before=before,
        feedback_actions=actions,
        feedback_mode=str(policy.feedback_mode or "governed"),
    )

    if policy.feedback_mode != "off":
        for entry in entries:
            if entry.get("action") != "replace_finalist_1":
                continue
            if entry.get("status") != "applied":
                continue
            after_raw = entry.get("after")
            after: dict[str, Any] = (
                after_raw if isinstance(after_raw, dict) else {}
            )
            top3_raw = after.get("top3")
            top3: list[Any] = top3_raw if isinstance(top3_raw, list) else []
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
                    commit=False,
                )
            else:
                entry["status"] = "suppressed"
                entry["reason"] = "top3_missing"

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

    applied_change = _journal_entries_have_applied_change(entries)
    if policy.feedback_mode == "off":
        result["dictamenReview"] = {"skipped": True, "reason": "feedback_off"}
    elif applied_change:
        try:
            from datetime import date as date_cls

            from sqlalchemy import delete

            from bolsa_infrastructure.database.models.tables import (
                InstrumentDailyOpinionRow,
            )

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
    result["feedbackJournalRecorded"] = True
    result["feedbackApplied"] = applied_change
    return entries

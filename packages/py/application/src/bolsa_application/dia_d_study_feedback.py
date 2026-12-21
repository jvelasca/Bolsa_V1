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
    "build_open_position_recommendation",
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


def _finite_positive(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 and parsed == parsed else None


def _round4(value: float) -> float:
    return round(float(value), 4)


def _last_sim_mark(
    result: Mapping[str, Any], symbol: str
) -> tuple[float | None, str | None]:
    curve = result.get("dailyCurve")
    if not isinstance(curve, Sequence) or isinstance(curve, (str, bytes)):
        return None, None
    sym = str(symbol or "").strip().upper()
    for row in reversed(list(curve)):
        if not isinstance(row, Mapping):
            continue
        marks = row.get("marks")
        if not isinstance(marks, Mapping):
            continue
        mark = _finite_positive(marks.get(sym))
        if mark is None:
            mark = _finite_positive(marks.get(str(sym).lower()))
        if mark is not None:
            day = str(row.get("day") or "").strip()[:10] or None
            return mark, day
    return None, None


def _fa_state_from_result(result: Mapping[str, Any]) -> dict[str, Any]:
    gaps = [
        str(gap).strip()
        for gap in (result.get("declaredGaps") or [])
        if str(gap).strip()
    ]
    fa_gaps = [gap for gap in gaps if gap.startswith("fa_")]
    last_vetoes: list[str] = []
    curve = result.get("dailyCurve")
    if isinstance(curve, Sequence) and not isinstance(curve, (str, bytes)):
        for row in reversed(list(curve)):
            if not isinstance(row, Mapping):
                continue
            raw_vetoes = row.get("faVetoes")
            if isinstance(raw_vetoes, Sequence) and not isinstance(
                raw_vetoes, (str, bytes)
            ):
                last_vetoes = [str(v) for v in raw_vetoes if str(v).strip()]
            break
    raw_days = result.get("faVetoDays")
    veto_days: int | None = None
    if isinstance(raw_days, (int, float)) and not isinstance(raw_days, bool):
        veto_days = int(raw_days)
    if "fa_distress" in last_vetoes:
        status = "DISTRESS"
    elif "fa_pit_missing" in last_vetoes or "fa_pit_missing" in gaps:
        status = "MISSING"
    elif veto_days is not None:
        status = "OK" if veto_days == 0 else "VETO_DAYS"
    elif fa_gaps:
        status = "GAP"
    else:
        status = "UNKNOWN"
    return {
        "status": status,
        "lastDayVetoes": last_vetoes,
        "vetoDays": veto_days,
        "gaps": fa_gaps,
    }


def _strategy_info_from_result(result: Mapping[str, Any]) -> dict[str, Any]:
    identity = result.get("strategyIdentity")
    identity_map = identity if isinstance(identity, Mapping) else {}
    funnel = result.get("studyFunnel")
    funnel_map = funnel if isinstance(funnel, Mapping) else {}
    operating = funnel_map.get("operating")
    operating_map = operating if isinstance(operating, Mapping) else {}
    return {
        "strategyDefinitionId": identity_map.get("strategyDefinitionId")
        or operating_map.get("strategyDefinitionId"),
        "strategyVersion": identity_map.get("strategyVersion")
        or operating_map.get("strategyVersion"),
        "presetKey": identity_map.get("presetKey") or operating_map.get("presetKey"),
        "source": identity_map.get("source"),
    }


def build_open_position_recommendation(
    *,
    symbol: str,
    result: Mapping[str, Any],
    position_state: Mapping[str, Any] | None = None,
    plan_snapshot: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Recomendación virtual HOLD/REDUCE/EXIT para la posición abierta del valor.

    No muta posiciones ni crea órdenes: es una propuesta journalizada que usa la
    posición real (``PositionState``), la estrategia #1 del estudio y el estado FA.
    Si la posición no tiene plan (``currentStop``/``target1``/``target2`` ausentes)
    se declara ``OPEN_UNPROTECTED`` y se propone una escalera de emergencia
    (stop −5 % y T1/T2 a 1R/2R sobre ese riesgo) explícitamente marcada como
    propuesta virtual.
    """
    sym = str(symbol or "").strip().upper()
    verdict_raw = result.get("valueVerdict")
    verdict_map = verdict_raw if isinstance(verdict_raw, Mapping) else {}
    verdict = str(verdict_map.get("verdict") or "").strip() or None
    mark, mark_as_of = _last_sim_mark(result, sym)
    pos_blob = position_state if isinstance(position_state, Mapping) else None
    plan_blob = plan_snapshot if isinstance(plan_snapshot, Mapping) else {}
    status_raw = (
        pos_blob.get("status") if pos_blob is not None else plan_blob.get("status")
    )
    status = str(status_raw or "").strip().upper() or None
    remaining = None
    if pos_blob is not None:
        remaining = _finite_positive(pos_blob.get("remainingQuantity"))
        if remaining is None:
            remaining = _finite_positive(pos_blob.get("quantity"))
    has_open = bool(pos_blob is not None and status != "CLOSED" and (remaining or 0) > 0)
    if not has_open:
        remaining = None

    direction = str(
        (pos_blob or {}).get("direction")
        or plan_blob.get("direction")
        or "long"
    ).strip().lower()
    if direction not in ("long", "short"):
        direction = "long"

    entry = None
    if has_open:
        entry = _finite_positive((pos_blob or {}).get("actualEntry"))
        if entry is None:
            entry = _finite_positive(plan_blob.get("entry"))
        if entry is None:
            entry = _finite_positive((pos_blob or {}).get("plannedEntry"))

    current_stop = (
        _finite_positive((pos_blob or {}).get("currentStop")) if has_open else None
    )
    existing_t1 = (
        _finite_positive((pos_blob or {}).get("target1")) if has_open else None
    )
    existing_t2 = (
        _finite_positive((pos_blob or {}).get("target2")) if has_open else None
    )
    existing_invalidation = (
        _finite_positive((pos_blob or {}).get("invalidationPrice"))
        if has_open
        else None
    )
    t1_achieved = bool((pos_blob or {}).get("target1AchievedAt")) if has_open else False
    t2_achieved = bool((pos_blob or {}).get("target2AchievedAt")) if has_open else False
    trade_plan_id = (pos_blob or {}).get("tradePlanId") or plan_blob.get("tradePlanId")

    try:
        from bolsa_analytics.cognitive.exit_policy import (  # noqa: PLC0415
            resolve_exit_policy,
            trail_distance_r_from_width,
        )

        policy = resolve_exit_policy("moderate")
        t1_fraction = float(policy.t1_reduce_fraction)
        t2_fraction = float(policy.t2_reduce_fraction)
        trail_width = str(policy.trail_width)
        trail_distance_r = float(trail_distance_r_from_width(trail_width))
    except Exception:  # noqa: BLE001 — fallback explícito si analytics no importa
        t1_fraction = 0.3
        t2_fraction = 0.3
        trail_width = "medium"
        trail_distance_r = 1.0

    stop_basis: str | None = None
    proposed_stop: float | None = current_stop
    if proposed_stop is not None:
        stop_basis = "current_stop"
    elif has_open and entry is not None:
        proposed_stop = _round4(
            entry * (1.05 if direction == "short" else 0.95)
        )
        stop_basis = "emergency_-5pct_no_structural_stop"

    initial_risk = None
    if entry is not None and proposed_stop is not None:
        initial_risk = abs(entry - proposed_stop)

    target1 = existing_t1
    target1_basis = "plan" if existing_t1 is not None else None
    if target1 is None and entry is not None and initial_risk:
        target1 = _round4(
            entry + initial_risk
            if direction == "long"
            else entry - initial_risk
        )
        target1_basis = "proposed_1R_over_emergency_risk"

    target2 = existing_t2
    target2_basis = "plan" if existing_t2 is not None else None
    if target2 is None and entry is not None and initial_risk:
        target2 = _round4(
            entry + 2 * initial_risk
            if direction == "long"
            else entry - 2 * initial_risk
        )
        target2_basis = "proposed_2R_over_emergency_risk"

    invalidation_price = existing_invalidation or proposed_stop
    strategy_info = _strategy_info_from_result(result)
    strategy_label = (
        str(strategy_info.get("presetKey") or "").strip()
        or str(strategy_info.get("strategyDefinitionId") or "").strip()
        or "estrategia #1"
    )
    strategy_exit_rule = (
        f"Salida de la {strategy_label}: venta total cuando su regla de salida "
        "(exits) emita señal; el stop/T1/T2/trailing actúan como suelo garantista."
    )

    missing_fields: list[str] = []
    if has_open:
        if current_stop is None:
            missing_fields.append("structuralStop")
        if existing_t1 is None:
            missing_fields.append("target1")
        if existing_t2 is None:
            missing_fields.append("target2")
    has_plan = has_open and not missing_fields
    if not has_open:
        protection_state = "NO_OPEN_POSITION"
    elif current_stop is None:
        protection_state = "OPEN_UNPROTECTED"
    else:
        protection_state = "PROTECTED"
    warning: str | None = None
    if has_open and not has_plan:
        warning = (
            "Protección ausente (OPEN_UNPROTECTED): la posición no tiene stop "
            "estructural ni T1/T2 vigentes. La escalera mostrada es una propuesta "
            "virtual; no modifica la posición ni crea órdenes."
        )

    def _reached(level: float | None, *, above: bool) -> bool:
        if level is None or mark is None:
            return False
        return mark >= level if above else mark <= level

    long_side = direction == "long"
    if not has_open:
        action = "NO_OPEN_POSITION"
        reason = (
            f"No hay posición abierta de {sym} en la cuenta; la realimentación "
            "solo deja niveles de referencia para nuevas entradas."
        )
    elif _reached(proposed_stop, above=not long_side):
        action = "EXIT"
        reason = (
            f"El precio de referencia {mark} ha alcanzado el stop "
            f"{proposed_stop}: salir para proteger el capital."
        )
    elif verdict == "REFUTED":
        action = "EXIT"
        reason = (
            "El viaje DÍA-D refutó la operativa del valor (neto o exceso vs B&H "
            "negativo con muestra suficiente): salir de la posición abierta."
        )
    elif verdict == "INCONCLUSIVE":
        action = "HOLD"
        reason = (
            "El viaje DÍA-D quedó inconcluso: mantener sin ampliar y exigir "
            "protección explícita con la escalera propuesta."
        )
    elif verdict == "CONFIRMED":
        if (
            target2 is not None
            and not t2_achieved
            and _reached(target2, above=long_side)
        ):
            action = "REDUCE"
            reason = (
                f"T2 ({target2}) alcanzado: reducir/tomar beneficio y dejar el "
                "resto con trailing; la estrategia #1 confirmada sigue vigente."
            )
        elif (
            target1 is not None
            and not t1_achieved
            and _reached(target1, above=long_side)
        ):
            action = "REDUCE"
            reason = (
                f"T1 ({target1}) alcanzado: reducir una parte y proteger el resto "
                "con stop/trailing."
            )
        elif not has_plan:
            action = "HOLD"
            reason = (
                "La estrategia #1 está confirmada, pero la posición no tiene plan "
                "(OPEN_UNPROTECTED): mantener solo si se activa la escalera "
                "propuesta (stop de emergencia, T1/T2 y trailing)."
            )
        else:
            action = "HOLD"
            reason = (
                "La estrategia #1 está confirmada y el plan sigue vigente: "
                "mantener con stop actual, T1/T2 y trailing."
            )
    else:
        action = "HOLD"
        reason = (
            "Sin veredicto DÍA-D declarado: mantener con protección y sin ampliar."
        )

    ladder: list[dict[str, Any]] = []
    if proposed_stop is not None:
        ladder.append(
            {
                "stage": "STOP",
                "label": (
                    "Stop vigente"
                    if stop_basis == "current_stop"
                    else "Stop de emergencia propuesto (−5 %)"
                ),
                "price": proposed_stop,
                "action": "EXIT",
                "quantity": remaining,
                "rationale": (
                    "Stop estructural vigente."
                    if stop_basis == "current_stop"
                    else "No hay stop estructural: propuesta virtual de protección "
                    "equivalente al bootstrap −5 % existente en DECISIÓN."
                ),
            }
        )
    if target1 is not None:
        ladder.append(
            {
                "stage": "T1",
                "label": "Objetivo 1",
                "price": target1,
                "action": "REDUCE",
                "quantity": _round4(remaining * t1_fraction)
                if remaining is not None
                else None,
                "rationale": (
                    f"Reducir {int(round(t1_fraction * 100))} % y subir el stop del "
                    "resto a break-even. "
                    + (
                        "Nivel del plan vigente."
                        if target1_basis == "plan"
                        else "Nivel propuesto a 1R sobre el riesgo de emergencia."
                    )
                ),
            }
        )
    if target2 is not None:
        ladder.append(
            {
                "stage": "T2",
                "label": "Objetivo 2",
                "price": target2,
                "action": "REDUCE",
                "quantity": None,
                "rationale": (
                    f"Reducir {int(round(t2_fraction * 100))} % del resto y dejar "
                    "correr lo demás con trailing. "
                    + (
                        "Nivel del plan vigente."
                        if target2_basis == "plan"
                        else "Nivel propuesto a 2R sobre el riesgo de emergencia."
                    )
                ),
            }
        )
    if has_open:
        ladder.append(
            {
                "stage": "TRAILING",
                "label": "Trailing tras T1",
                "price": None,
                "action": "TRAIL",
                "quantity": None,
                "rationale": (
                    f"Con T1 alcanzado, arrastrar el stop a {trail_distance_r}×R inicial "
                    f"del máximo favorable (ancho {trail_width}); nunca empeora el stop."
                ),
            }
        )
        ladder.append(
            {
                "stage": "INVALIDATION",
                "label": "Invalidación de tesis",
                "price": invalidation_price,
                "action": "EXIT",
                "quantity": remaining,
                "rationale": strategy_exit_rule,
            }
        )

    return {
        "symbol": sym,
        "asOf": mark_as_of,
        "action": action,
        "reason": reason,
        "verdict": verdict,
        "virtualOnly": True,
        "mutatesPosition": False,
        "createsOrders": False,
        "strategy": strategy_info,
        "faState": _fa_state_from_result(result),
        "openPosition": {
            "status": status,
            "direction": direction,
            "quantity": remaining,
            "entryPrice": entry,
            "markPrice": mark,
            "tradePlanId": str(trade_plan_id) if trade_plan_id else None,
            "currentStop": current_stop,
            "target1": existing_t1,
            "target2": existing_t2,
            "hasPlan": bool(has_plan),
            "protectionState": protection_state,
            "missing": missing_fields,
            "warning": warning,
        },
        "levels": {
            "entry": entry,
            "currentStop": current_stop,
            "proposedStop": proposed_stop,
            "stopBasis": stop_basis,
            "target1": target1,
            "target1Basis": target1_basis,
            "target2": target2,
            "target2Basis": target2_basis,
            "trailWidth": trail_width,
            "trailDistanceR": trail_distance_r,
            "invalidationPrice": invalidation_price,
            "invalidationRule": strategy_exit_rule,
        },
        "ladder": ladder,
        "disclaimer": (
            "Recomendación virtual journalizada: no modifica posiciones ni emite "
            "órdenes reales; no enciende AUTO/PAPER."
        ),
    }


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
    recommendation = result.get("openPositionRecommendation")
    if isinstance(recommendation, Mapping):
        open_pos = recommendation.get("openPosition")
        open_pos_map = open_pos if isinstance(open_pos, Mapping) else {}
        reason_code = (
            "open_position_unprotected"
            if open_pos_map.get("protectionState") == "OPEN_UNPROTECTED"
            else f"open_position_{str(recommendation.get('action') or 'unknown').lower()}"
        )
        entries.append(
            _entry(
                action="open_position_advice",
                why=str(recommendation.get("reason") or ""),
                after={
                    "action": recommendation.get("action"),
                    "protectionState": open_pos_map.get("protectionState"),
                    "openPosition": dict(open_pos_map),
                    "levels": recommendation.get("levels"),
                    "ladder": recommendation.get("ladder"),
                    "faState": recommendation.get("faState"),
                    "strategy": recommendation.get("strategy"),
                    "virtualOnly": True,
                    "mutatesPosition": False,
                    "createsOrders": False,
                    "disclaimer": recommendation.get("disclaimer"),
                },
                status="proposed",
                reason=reason_code,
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


async def _load_open_position_context(
    session: Any,
    *,
    account_id: str,
    instrument_id: str,
    symbol: str,
) -> tuple[Mapping[str, Any] | None, Mapping[str, Any] | None]:
    """Lee la posición abierta real (sin mutarla) para la recomendación DÍA-D."""
    if not account_id or not (instrument_id or symbol):
        return None, None
    try:
        from sqlalchemy import select

        from bolsa_infrastructure.database.models.tables import InstrumentRow
        from bolsa_infrastructure.database.repositories.position_state_repository import (
            SqlAlchemyPositionStateRepository,
        )

        repo = SqlAlchemyPositionStateRepository(session)
        record = None
        if instrument_id:
            record = await repo.get_open_for_instrument(account_id, instrument_id)
        if record is None and symbol:
            resolved = (
                await session.execute(
                    select(InstrumentRow.id)
                    .where(InstrumentRow.symbol == symbol.strip().upper())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if resolved and resolved != instrument_id:
                record = await repo.get_open_for_instrument(account_id, str(resolved))
        if record is None:
            return None, None
        position_state = getattr(record, "position_state", None)
        plan_snapshot = getattr(record, "trade_plan_snapshot", None)
        trade_plan_id = getattr(record, "trade_plan_id", None)
        if isinstance(position_state, Mapping):
            position_state = dict(position_state)
            if trade_plan_id and "tradePlanId" not in position_state:
                position_state["tradePlanId"] = trade_plan_id
        else:
            position_state = None
        return (
            position_state,
            plan_snapshot if isinstance(plan_snapshot, Mapping) else None,
        )
    except Exception:  # noqa: BLE001 — la recomendación es best-effort, no rompe el run
        return None, None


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

    # Recomendación operativa explícita para la posición abierta del valor.
    position_state, plan_snapshot = await _load_open_position_context(
        session,
        account_id=account_id,
        instrument_id=instrument_id,
        symbol=symbol,
    )
    result["openPositionRecommendation"] = build_open_position_recommendation(
        symbol=symbol,
        result=result,
        position_state=position_state,
        plan_snapshot=plan_snapshot,
    )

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

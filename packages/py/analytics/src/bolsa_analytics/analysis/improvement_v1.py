"""Simulación de variantes del motor de análisis. No integra nada por sí sola."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from bolsa_analytics.analysis.card_v1 import MIN_BARS, build_technical_analysis_card
from bolsa_analytics.analysis.outcome_v1 import (
    ENGINE_V2,
    WINDOW_BARS,
    resolve_analysis_outcome,
)
from bolsa_analytics.indicators.compute import OhlcvBar

MIN_CLOSED_CARDS = 20
OOS_FRACTION = 0.3
CANDIDATE_THRESHOLDS = ((65.0, 35.0), (70.0, 30.0), (55.0, 45.0))
SessionProvider = Callable[[date, date], Any]


def _bar_date(bar: OhlcvBar) -> date:
    return date.fromisoformat(bar.timestamp[:10])


def _as_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    return date.fromisoformat(text[:10])


def _truncate_bars(
    bars: list[OhlcvBar],
    as_of: date | None,
) -> list[OhlcvBar]:
    if as_of is None:
        return list(bars)
    return [bar for bar in bars if _bar_date(bar) <= as_of]


def _empty_replay() -> dict[str, Any]:
    return {
        "closedCards": 0,
        "targetHit": 0,
        "thresholdHeld": 0,
        "invalidated": 0,
        "hitRate": None,
        "referenceExpectancyR": None,
        "closedCardIds": [],
        "closedCardsTrace": [],
    }


def _calendar_inputs(
    provider: SessionProvider | None,
    *,
    as_of_date: date,
    last_date: date,
    calendar_venue: str | None,
    calendar_fallback_reason: str | None,
) -> tuple[set[date] | None, str | None, str | None]:
    if provider is None:
        return None, calendar_venue, calendar_fallback_reason
    provided = provider(as_of_date, last_date)
    if provided is None:
        return None, calendar_venue, calendar_fallback_reason
    if isinstance(provided, tuple) and len(provided) == 3:
        sessions, venue, fallback = provided
        return (
            None if sessions is None else set(sessions),
            venue if venue is not None else calendar_venue,
            fallback if fallback is not None else calendar_fallback_reason,
        )
    return set(provided), calendar_venue, calendar_fallback_reason


def _replay(
    bars: list[OhlcvBar],
    *,
    bullish_min_pct: float,
    bearish_max_pct: float,
    publish_from: int = MIN_BARS,
    publish_to: int | None = None,
    as_of: date | str | None = None,
    timeframe: str = "1d",
    hourly_bars: list[OhlcvBar] | None = None,
    session_provider: SessionProvider | None = None,
    calendar_venue: str | None = None,
    calendar_fallback_reason: str | None = None,
    instrument_id: str | None = None,
) -> dict[str, Any]:
    cutoff = _as_date(as_of)
    series = _truncate_bars(bars, cutoff)
    hourly = _truncate_bars(hourly_bars or [], cutoff) if hourly_bars else []
    closed = 0
    hits = 0
    held = 0
    invalidated = 0
    r_values: list[float] = []
    trace: list[dict[str, Any]] = []
    last_publish = len(series) - WINDOW_BARS - 1
    # ``publish_from``/``publish_to`` cuentan barras cerradas de la ventana:
    # bars[:end+1] necesita MIN_BARS barras ⇒ primer end = MIN_BARS - 1.
    start_end = max(MIN_BARS - 1, int(publish_from) - 1)
    end_limit = last_publish
    if publish_to is not None:
        end_limit = min(end_limit, int(publish_to) - 1)
    if start_end > end_limit:
        return _empty_replay()
    for end in range(start_end, end_limit + 1):
        window = series[: end + 1]
        card = build_technical_analysis_card(
            window,
            bullish_min_pct=bullish_min_pct,
            bearish_max_pct=bearish_max_pct,
        )
        if card.get("status") != "in_progress":
            continue
        future = series[end + 1 : end + 1 + WINDOW_BARS]
        as_of_date = _bar_date(window[-1])
        session_dates: set[date] | None = None
        venue = calendar_venue
        fallback = calendar_fallback_reason
        if future:
            last_date = _bar_date(future[-1])
            session_dates, venue, fallback = _calendar_inputs(
                session_provider,
                as_of_date=as_of_date,
                last_date=last_date,
                calendar_venue=calendar_venue,
                calendar_fallback_reason=calendar_fallback_reason,
            )
        invalidation = card["invalidation"]["price"]
        target1 = card["target1"]["price"]
        target2 = None if card.get("target2") is None else card["target2"]["price"]
        outcome = resolve_analysis_outcome(
            direction=card["direction"],
            invalidation=invalidation,
            target1=target1,
            subsequent_bars=future,
            target2=target2,
            entry=card.get("referenceClose"),
            engine_version=str(card.get("engineVersion") or ENGINE_V2),
            as_of_bar_date=as_of_date,
            session_dates=session_dates,
            intrabar_bars=hourly or None,
            timeframe=timeframe,
            calendar_venue=venue,
            calendar_fallback_reason=fallback,
        )
        status = outcome["status"]
        if status not in {"target_hit", "threshold_held", "invalidated"}:
            continue
        closed += 1
        if status == "target_hit":
            hits += 1
        elif status == "threshold_held":
            held += 1
        else:
            invalidated += 1
        r_value = outcome.get("referenceExpectancyR")
        if r_value is not None:
            r_values.append(float(r_value))
        trace.append(
            {
                "cardId": (
                    f"{instrument_id or 'series'}:{timeframe}:"
                    f"{as_of_date.isoformat()}"
                ),
                "publishIndex": end,
                "asOfBarDate": as_of_date.isoformat(),
                "status": status,
                "direction": card.get("direction"),
                "referenceExpectancyR": r_value,
            }
        )
    hit_rate = None if closed == 0 else round(hits / closed, 4)
    expectancy = None if not r_values else round(sum(r_values) / len(r_values), 4)
    return {
        "closedCards": closed,
        "targetHit": hits,
        "thresholdHeld": held,
        "invalidated": invalidated,
        "hitRate": hit_rate,
        "referenceExpectancyR": expectancy,
        "closedCardIds": sorted(item["cardId"] for item in trace),
        "closedCardsTrace": trace,
    }


def _worsens(baseline: dict[str, Any], candidate: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if baseline["closedCards"] < MIN_CLOSED_CARDS or candidate["closedCards"] < MIN_CLOSED_CARDS:
        reasons.append("Muestra insuficiente de fichas cerradas.")
    if (
        baseline["hitRate"] is None
        or candidate["hitRate"] is None
        or candidate["hitRate"] < baseline["hitRate"]
    ):
        reasons.append("La veracidad empeora o no se puede medir.")
    if (
        baseline["referenceExpectancyR"] is None
        or candidate["referenceExpectancyR"] is None
        or candidate["referenceExpectancyR"] < baseline["referenceExpectancyR"]
    ):
        reasons.append("La expectancy de referencia empeora o no se puede medir.")
    if (
        not reasons
        and candidate["hitRate"] == baseline["hitRate"]
        and candidate["referenceExpectancyR"] == baseline["referenceExpectancyR"]
    ):
        reasons.append("El candidato no mejora la veracidad ni la expectancy de referencia.")
    return reasons


def _walk_forward_ok(
    bars: list[OhlcvBar],
    *,
    baseline_bullish_min_pct: float,
    baseline_bearish_max_pct: float,
    candidate_bullish_min_pct: float,
    candidate_bearish_max_pct: float,
    as_of: date | None,
    timeframe: str,
    hourly_bars: list[OhlcvBar] | None,
    session_provider: SessionProvider | None,
    calendar_venue: str | None,
    calendar_fallback_reason: str | None,
    instrument_id: str | None,
) -> bool:
    midpoint = max(80, len(bars) // 2)
    slices = ((MIN_BARS, midpoint), (midpoint + 1, None))
    measured = 0
    for publish_from, publish_to in slices:
        baseline = _replay(
            bars,
            bullish_min_pct=baseline_bullish_min_pct,
            bearish_max_pct=baseline_bearish_max_pct,
            publish_from=publish_from,
            publish_to=publish_to,
            as_of=as_of,
            timeframe=timeframe,
            hourly_bars=hourly_bars,
            session_provider=session_provider,
            calendar_venue=calendar_venue,
            calendar_fallback_reason=calendar_fallback_reason,
            instrument_id=instrument_id,
        )
        candidate = _replay(
            bars,
            bullish_min_pct=candidate_bullish_min_pct,
            bearish_max_pct=candidate_bearish_max_pct,
            publish_from=publish_from,
            publish_to=publish_to,
            as_of=as_of,
            timeframe=timeframe,
            hourly_bars=hourly_bars,
            session_provider=session_provider,
            calendar_venue=calendar_venue,
            calendar_fallback_reason=calendar_fallback_reason,
            instrument_id=instrument_id,
        )
        if baseline["closedCards"] == 0 or candidate["closedCards"] == 0:
            continue
        measured += 1
        if _worsens(baseline, candidate):
            return False
    return measured >= 2


def evaluate_improvement_candidate(
    bars: list[OhlcvBar],
    *,
    baseline_bullish_min_pct: float = 60.0,
    baseline_bearish_max_pct: float = 40.0,
    candidate_bullish_min_pct: float | None = None,
    candidate_bearish_max_pct: float | None = None,
    peer_bars: list[list[OhlcvBar]] | None = None,
    as_of: date | str | None = None,
    diagnosis_input: dict[str, Any] | None = None,
    timeframe: str = "1d",
    hourly_bars: list[OhlcvBar] | None = None,
    session_provider: SessionProvider | None = None,
    calendar_venue: str | None = None,
    calendar_fallback_reason: str | None = None,
    instrument_id: str | None = None,
) -> dict[str, Any]:
    """Compara baseline y candidatos. ``awaiting_ack`` solo si pasan todas las puertas."""
    cutoff = _as_date(as_of)
    diagnosis_cutoff = (
        None
        if not diagnosis_input
        else _as_date(diagnosis_input.get("diagnosisAsOf"))
    )
    if cutoff is None:
        cutoff = diagnosis_cutoff
    elif diagnosis_cutoff is not None and diagnosis_cutoff < cutoff:
        cutoff = diagnosis_cutoff

    main_bars = _truncate_bars(bars, cutoff)
    raw_universes = list(peer_bars) if peer_bars else [bars]
    universes = [_truncate_bars(item, cutoff) for item in raw_universes]
    main_is_first_peer = bool(raw_universes) and raw_universes[0] is bars
    candidates = (
        [(candidate_bullish_min_pct, candidate_bearish_max_pct)]
        if candidate_bullish_min_pct is not None and candidate_bearish_max_pct is not None
        else list(CANDIDATE_THRESHOLDS)
    )
    split = max(MIN_BARS, int(len(main_bars) * (1.0 - OOS_FRACTION)))
    replay_kwargs: dict[str, Any] = {
        "as_of": cutoff,
        "timeframe": timeframe,
        "session_provider": session_provider,
        "calendar_venue": calendar_venue,
        "calendar_fallback_reason": calendar_fallback_reason,
        "instrument_id": instrument_id,
    }
    baseline = _replay(
        main_bars,
        bullish_min_pct=baseline_bullish_min_pct,
        bearish_max_pct=baseline_bearish_max_pct,
        publish_from=split,
        hourly_bars=hourly_bars,
        **replay_kwargs,
    )
    chosen: dict[str, Any] | None = None
    chosen_thresholds = candidates[0]
    reasons: list[str] = []
    robustness_reasons: list[str] = []
    if len(universes) < 2:
        robustness_reasons.append("Un solo valor no puede promover el perfil global.")

    for bullish, bearish in candidates:
        candidate = _replay(
            main_bars,
            bullish_min_pct=bullish,
            bearish_max_pct=bearish,
            publish_from=split,
            hourly_bars=hourly_bars,
            **replay_kwargs,
        )
        local_reasons = [*robustness_reasons, *_worsens(baseline, candidate)]
        if not _walk_forward_ok(
            main_bars,
            baseline_bullish_min_pct=baseline_bullish_min_pct,
            baseline_bearish_max_pct=baseline_bearish_max_pct,
            candidate_bullish_min_pct=bullish,
            candidate_bearish_max_pct=bearish,
            as_of=cutoff,
            timeframe=timeframe,
            hourly_bars=hourly_bars,
            session_provider=session_provider,
            calendar_venue=calendar_venue,
            calendar_fallback_reason=calendar_fallback_reason,
            instrument_id=instrument_id,
        ):
            local_reasons.append("El walk-forward no sostiene la mejora en dos tramos.")
        peer_fail = False
        measured_peers = 0
        for index, peer in enumerate(universes):
            peer_split = max(MIN_BARS, int(len(peer) * (1.0 - OOS_FRACTION)))
            peer_hourly = hourly_bars if main_is_first_peer and index == 0 else None
            peer_base = _replay(
                peer,
                bullish_min_pct=baseline_bullish_min_pct,
                bearish_max_pct=baseline_bearish_max_pct,
                publish_from=peer_split,
                hourly_bars=peer_hourly,
                **replay_kwargs,
            )
            peer_cand = _replay(
                peer,
                bullish_min_pct=bullish,
                bearish_max_pct=bearish,
                publish_from=peer_split,
                hourly_bars=peer_hourly,
                **replay_kwargs,
            )
            if peer_base["closedCards"] < MIN_CLOSED_CARDS or peer_cand["closedCards"] < MIN_CLOSED_CARDS:
                continue
            measured_peers += 1
            if _worsens(peer_base, peer_cand):
                peer_fail = True
                break
        if measured_peers < 2:
            local_reasons.append("La robustez exige al menos dos valores con muestra suficiente.")
        if peer_fail:
            local_reasons.append("La mejora no se sostiene en otro valor.")
        local_reasons = list(dict.fromkeys(local_reasons))
        chosen = candidate
        chosen_thresholds = (bullish, bearish)
        reasons = local_reasons
        if not local_reasons:
            break

    passed = chosen is not None and not reasons
    return {
        "status": "awaiting_ack" if passed else "rejected_by_gate",
        "sample": "out_of_sample",
        "oosPublishFrom": split,
        "baseline": baseline,
        "candidate": chosen,
        "candidateThresholds": {
            "bullishMinPct": chosen_thresholds[0],
            "bearishMaxPct": chosen_thresholds[1],
        },
        "reasons": reasons,
        "integratesAutomatically": False,
        "promotableToGlobal": passed,
        "instrumentCount": len(universes),
        "walkForward": True,
        "asOf": None if cutoff is None else cutoff.isoformat(),
        "usedOnlyDataThrough": None if cutoff is None else cutoff.isoformat(),
        "measurementContract": {
            "engineVersion": ENGINE_V2,
            "timeframe": timeframe,
            "intrabar": bool(hourly_bars),
            "calendar": (
                "manifest_or_provider"
                if session_provider is not None
                else "weekday_fallback_declared"
            ),
            "publishFromCountsClosedBars": True,
            "resolveUsesAsOfBarDate": True,
        },
        "diagnosisInput": diagnosis_input,
        "diagnosisAlignment": (
            None
            if not diagnosis_input
            else {
                "diagnosisAsOf": diagnosis_input.get("diagnosisAsOf"),
                "closedCardIds": list(diagnosis_input.get("closedCardIds") or []),
                "episodeCardIds": list(diagnosis_input.get("episodeCardIds") or []),
                "assets": list(diagnosis_input.get("assets") or []),
                "timeframes": list(diagnosis_input.get("timeframes") or []),
                "regimes": list(diagnosis_input.get("regimes") or []),
                "families": list((diagnosis_input.get("families") or {}).keys()),
                "readOnly": True,
                "fedReplay": True,
                "usedOnlyDataThrough": None if cutoff is None else cutoff.isoformat(),
            }
        ),
    }

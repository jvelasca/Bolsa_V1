"""Cierre del ciclo de una ficha con velas posteriores. Sin look-ahead.

v1 se conserva para fichas ya publicadas. v2 añade INCONCLUSIVE, umbral
perforado y la exigencia de respetar el umbral en toda la ventana.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from bolsa_analytics.analysis.sessions_v1 import (
    SessionWindow,
    expected_session_window,
)
from bolsa_analytics.analysis.sessions_v1 import (
    weekday_session_dates as weekday_session_dates,
)
from bolsa_analytics.indicators.compute import OhlcvBar

WINDOW_BARS = 20
ENGINE_V1 = "analysis_engine_v1"
ENGINE_V2 = "analysis_engine_v2"

TERMINAL_STATUSES = frozenset(
    {
        "target_hit",
        "threshold_held",
        "threshold_pierced",
        "invalidated",
        "inconclusive",
        "neutral",
        "no_target",
        "no_invalidation",
    }
)

OPERABLE_CLOSED_STATUSES = frozenset({"target_hit", "threshold_held", "invalidated"})
NON_CONCLUSIVE_STATUSES = frozenset(
    {
        "neutral",
        "no_target",
        "no_invalidation",
        "inconclusive",
        "threshold_pierced",
    }
)


def resolve_analysis_outcome(
    *,
    direction: str | None,
    invalidation: float | None,
    target1: float | None,
    subsequent_bars: list[OhlcvBar],
    window_bars: int = WINDOW_BARS,
    target2: float | None = None,
    entry: float | None = None,
    engine_version: str = ENGINE_V2,
    as_of_bar_date: date | None = None,
    session_dates: set[date] | None = None,
    intrabar_bars: list[OhlcvBar] | None = None,
    timeframe: str = "1d",
    calendar_venue: str | None = None,
    calendar_fallback_reason: str | None = None,
) -> dict[str, Any]:
    """Devuelve estado, velas usadas y evidencia. Solo mira velas posteriores cerradas.

    ``timeframe`` distingue la ventana diaria (sesiones del manifiesto de mercado)
    de la semanal (semanas ISO con al menos una sesión del manifiesto).
    ``session_dates`` son las sesiones del manifiesto entre ``as_of_bar_date`` y
    la última barra observada; si es ``None`` se declara fallback laborable en
    ``calendarSource``/``calendarGap``.
    """
    if engine_version == ENGINE_V1:
        return _resolve_v1(
            direction=direction,
            invalidation=invalidation,
            target1=target1,
            subsequent_bars=subsequent_bars,
            window_bars=window_bars,
            target2=target2,
            entry=entry,
        )
    return _resolve_v2(
        direction=direction,
        invalidation=invalidation,
        target1=target1,
        subsequent_bars=subsequent_bars,
        window_bars=window_bars,
        target2=target2,
        entry=entry,
        as_of_bar_date=as_of_bar_date,
        session_dates=session_dates,
        intrabar_bars=intrabar_bars,
        timeframe=timeframe,
        calendar_venue=calendar_venue,
        calendar_fallback_reason=calendar_fallback_reason,
    )


def _resolve_v1(
    *,
    direction: str | None,
    invalidation: float | None,
    target1: float | None,
    subsequent_bars: list[OhlcvBar],
    window_bars: int,
    target2: float | None,
    entry: float | None,
) -> dict[str, Any]:
    if direction not in {"bullish", "bearish"} or invalidation is None or target1 is None:
        return _open_or_inoperable()

    observed = subsequent_bars[:window_bars]
    beyond_streak = 0
    target2_hit = False
    for index, bar in enumerate(observed, start=1):
        if target2 is not None:
            target2_hit = target2_hit or _touched_target(direction, bar, target2)
        touched = _touched_target(direction, bar, target1)
        beyond = _close_beyond(direction, bar, invalidation)
        beyond_streak = beyond_streak + 1 if beyond else 0
        if touched and beyond:
            return _closed_outcome(
                status="invalidated",
                bars_observed=index,
                evidence="En la misma vela se tocó el objetivo y el cierre quedó más allá del umbral.",
                ambiguity="same_bar_target_and_threshold_close",
                target2=target2,
                target2_hit=target2_hit,
                exit_price=bar.close,
                direction=direction,
                entry=entry,
                invalidation=invalidation,
                target1=target1,
            )
        if beyond_streak >= 2:
            return _closed_outcome(
                status="invalidated",
                bars_observed=index,
                evidence="Dos cierres consecutivos más allá del umbral de invalidación.",
                ambiguity=None,
                target2=target2,
                target2_hit=target2_hit,
                exit_price=bar.close,
                direction=direction,
                entry=entry,
                invalidation=invalidation,
                target1=target1,
            )
        if touched:
            return _closed_outcome(
                status="target_hit",
                bars_observed=index,
                evidence="El precio tocó el objetivo 1 antes de dos cierres de invalidación.",
                ambiguity=None,
                target2=target2,
                target2_hit=target2_hit,
                exit_price=bar.close,
                direction=direction,
                entry=entry,
                invalidation=invalidation,
                target1=target1,
            )

    if len(observed) < window_bars:
        return _still_open(len(observed), target2, target2_hit)
    last_close = observed[-1].close if observed else None
    return _closed_outcome(
        status="threshold_held",
        bars_observed=window_bars,
        evidence="Al cierre de la ventana el umbral se conservó y el objetivo 1 no se alcanzó.",
        ambiguity=None,
        target2=target2,
        target2_hit=target2_hit,
        exit_price=last_close,
        direction=direction,
        entry=entry,
        invalidation=invalidation,
        target1=target1,
    )


def _resolve_v2(
    *,
    direction: str | None,
    invalidation: float | None,
    target1: float | None,
    subsequent_bars: list[OhlcvBar],
    window_bars: int,
    target2: float | None,
    entry: float | None,
    as_of_bar_date: date | None,
    session_dates: set[date] | None,
    intrabar_bars: list[OhlcvBar] | None,
    timeframe: str = "1d",
    calendar_venue: str | None = None,
    calendar_fallback_reason: str | None = None,
) -> dict[str, Any]:
    observed = subsequent_bars[:window_bars]
    session_window = expected_session_window(
        timeframe=timeframe,
        as_of_bar_date=as_of_bar_date,
        observed_dates=[_bar_date(bar.timestamp) for bar in observed],
        manifest_sessions=session_dates,
        venue=calendar_venue,
        fallback_reason=calendar_fallback_reason,
    )
    result = _resolve_v2_sequence(
        direction=direction,
        invalidation=invalidation,
        target1=target1,
        observed=observed,
        window_bars=window_bars,
        target2=target2,
        entry=entry,
        intrabar_bars=intrabar_bars,
        session_window=session_window,
    )
    result.update(session_window.outcome_fields())
    return result


def _resolve_v2_sequence(
    *,
    direction: str | None,
    invalidation: float | None,
    target1: float | None,
    observed: list[OhlcvBar],
    window_bars: int,
    target2: float | None,
    entry: float | None,
    intrabar_bars: list[OhlcvBar] | None,
    session_window: SessionWindow,
) -> dict[str, Any]:
    if direction not in {"bullish", "bearish"} or invalidation is None or target1 is None:
        return _open_or_inoperable()

    beyond_streak = 0
    pierced = False
    target2_hit = False
    for index, bar in enumerate(observed, start=1):
        target2_hit_before = target2_hit
        if target2 is not None:
            target2_hit = target2_hit or _touched_target(direction, bar, target2)
        touched = _touched_target(direction, bar, target1)
        beyond_close = _close_beyond(direction, bar, invalidation)
        breached = _range_breaches(direction, bar, invalidation)
        if beyond_close:
            pierced = True

        if touched and breached:
            ordered = _order_from_intrabar(
                direction=direction,
                daily_bar=bar,
                target1=target1,
                invalidation=invalidation,
                intrabar_bars=intrabar_bars,
            )
            if ordered == "inconclusive":
                return _closed_outcome(
                    status="inconclusive",
                    bars_observed=index,
                    evidence=(
                        "En la misma vela el rango tocó el objetivo y el umbral, "
                        "sin orden demostrable."
                    ),
                    ambiguity="same_bar_target_and_threshold",
                    target2=target2,
                    target2_hit=target2_hit,
                    exit_price=bar.close,
                    direction=direction,
                    entry=entry,
                    invalidation=invalidation,
                    target1=target1,
                    conservative_r=True,
                )
            if ordered == "target_first":
                return _closed_outcome(
                    status="target_hit",
                    bars_observed=index,
                    evidence="Las barras de menor timeframe muestran el objetivo antes que el umbral.",
                    ambiguity=None,
                    target2=target2,
                    target2_hit=target2_hit,
                    exit_price=bar.close,
                    direction=direction,
                    entry=entry,
                    invalidation=invalidation,
                    target1=target1,
                )
            # ``threshold_first``: las barras 1h demuestran que el umbral se
            # perforó antes que T1. Cuenta como cierre adverso aunque el cierre
            # diario haya recuperado (ADR-058 §10), y T2 no se da por tocado en
            # esa vela porque el orden válido es umbral primero.
            target2_hit = target2_hit_before
            pierced = True
            beyond_streak += 1
            if beyond_streak >= 2:
                return _closed_outcome(
                    status="invalidated",
                    bars_observed=index,
                    evidence=(
                        "Dos cierres adversos consecutivos: la secuencia intradía "
                        "confirmó el umbral antes del objetivo."
                    ),
                    ambiguity=None,
                    target2=target2,
                    target2_hit=target2_hit,
                    exit_price=bar.close,
                    direction=direction,
                    entry=entry,
                    invalidation=invalidation,
                    target1=target1,
                )
            continue

        beyond_streak = beyond_streak + 1 if beyond_close else 0
        if beyond_streak >= 2:
            return _closed_outcome(
                status="invalidated",
                bars_observed=index,
                evidence="Dos cierres consecutivos más allá del umbral de invalidación.",
                ambiguity=None,
                target2=target2,
                target2_hit=target2_hit,
                exit_price=bar.close,
                direction=direction,
                entry=entry,
                invalidation=invalidation,
                target1=target1,
            )
        if touched:
            return _closed_outcome(
                status="target_hit",
                bars_observed=index,
                evidence="El precio tocó el objetivo 1 antes de dos cierres de invalidación.",
                ambiguity=None,
                target2=target2,
                target2_hit=target2_hit,
                exit_price=bar.close,
                direction=direction,
                entry=entry,
                invalidation=invalidation,
                target1=target1,
            )

    if session_window.has_gap:
        return {
            "status": "in_progress",
            "barsObserved": len(observed),
            "evidence": "Faltan sesiones de mercado en la ventana. El hueco no cierra el análisis.",
            "ambiguity": "session_gap",
            "target2Hit": None if target2 is None else target2_hit,
            "exitPrice": None,
            "referenceExpectancyR": None,
            "dataGap": True,
        }

    if len(observed) < window_bars:
        return _still_open(len(observed), target2, target2_hit)

    last_close = observed[-1].close if observed else None
    if pierced:
        return _closed_outcome(
            status="threshold_pierced",
            bars_observed=window_bars,
            evidence=(
                "La ventana cerró sin objetivo 1 y sin dos cierres de invalidación, "
                "pero algún cierre quedó más allá del umbral."
            ),
            ambiguity=None,
            target2=target2,
            target2_hit=target2_hit,
            exit_price=last_close,
            direction=direction,
            entry=entry,
            invalidation=invalidation,
            target1=target1,
        )
    return _closed_outcome(
        status="threshold_held",
        bars_observed=window_bars,
        evidence="Al cierre de la ventana ningún cierre quedó más allá del umbral y el objetivo 1 no se alcanzó.",
        ambiguity=None,
        target2=target2,
        target2_hit=target2_hit,
        exit_price=last_close,
        direction=direction,
        entry=entry,
        invalidation=invalidation,
        target1=target1,
    )


def _has_session_gap(
    as_of_bar_date: date | None,
    observed: list[OhlcvBar],
    window_bars: int,
    session_dates: set[date] | None,
    *,
    timeframe: str = "1d",
    calendar_venue: str | None = None,
    calendar_fallback_reason: str | None = None,
) -> bool:
    """Compatibilidad: evalúa el hueco con el helper puro de sesiones."""
    del window_bars
    return expected_session_window(
        timeframe=timeframe,
        as_of_bar_date=as_of_bar_date,
        observed_dates=[_bar_date(bar.timestamp) for bar in observed],
        manifest_sessions=session_dates,
        venue=calendar_venue,
        fallback_reason=calendar_fallback_reason,
    ).has_gap


def _order_from_intrabar(
    *,
    direction: str,
    daily_bar: OhlcvBar,
    target1: float,
    invalidation: float,
    intrabar_bars: list[OhlcvBar] | None,
) -> str:
    if not intrabar_bars:
        return "inconclusive"
    day = _bar_date(daily_bar.timestamp)
    hours = [bar for bar in intrabar_bars if _bar_date(bar.timestamp) == day]
    if len(hours) < 2:
        return "inconclusive"
    for hour in hours:
        target = _touched_target(direction, hour, target1)
        breach = _range_breaches(direction, hour, invalidation)
        if target and breach:
            return "inconclusive"
        if target:
            return "target_first"
        if breach:
            return "threshold_first"
    return "inconclusive"


def _touched_target(direction: str, bar: OhlcvBar, target: float) -> bool:
    return bar.high >= target if direction == "bullish" else bar.low <= target


def _close_beyond(direction: str, bar: OhlcvBar, invalidation: float) -> bool:
    return bar.close < invalidation if direction == "bullish" else bar.close > invalidation


def _range_breaches(direction: str, bar: OhlcvBar, invalidation: float) -> bool:
    return bar.low < invalidation if direction == "bullish" else bar.high > invalidation


def _bar_date(timestamp: str) -> date:
    return date.fromisoformat(timestamp[:10])


def _open_or_inoperable() -> dict[str, Any]:
    return {
        "status": "in_progress",
        "barsObserved": 0,
        "evidence": "La ficha no tiene tesis operable.",
        "ambiguity": None,
        "target2Hit": None,
        "exitPrice": None,
        "referenceExpectancyR": None,
    }


def _still_open(bars_observed: int, target2: float | None, target2_hit: bool) -> dict[str, Any]:
    return {
        "status": "in_progress",
        "barsObserved": bars_observed,
        "evidence": "Aún no han cerrado las velas de la ventana.",
        "ambiguity": None,
        "target2Hit": None if target2 is None else target2_hit,
        "exitPrice": None,
        "referenceExpectancyR": None,
    }


def _closed_outcome(
    *,
    status: str,
    bars_observed: int,
    evidence: str,
    ambiguity: str | None,
    target2: float | None,
    target2_hit: bool,
    exit_price: float | None,
    direction: str,
    entry: float | None,
    invalidation: float,
    target1: float,
    conservative_r: bool = False,
) -> dict[str, Any]:
    expectancy = None
    if entry is not None:
        expectancy = reference_expectancy_r(
            direction=direction,
            entry=entry,
            invalidation=invalidation,
            target1=target1,
            outcome_status="invalidated" if conservative_r else status,
            exit_price=exit_price,
        )
    return {
        "status": status,
        "barsObserved": bars_observed,
        "evidence": evidence,
        "ambiguity": ambiguity,
        "target2Hit": None if target2 is None else target2_hit,
        "exitPrice": exit_price,
        "referenceExpectancyR": expectancy,
    }


def reference_expectancy_r(
    *,
    direction: str,
    entry: float,
    invalidation: float,
    target1: float,
    outcome_status: str,
    exit_price: float | None,
) -> float | None:
    """R de referencia con 1R hasta el umbral. No es rentabilidad de cartera."""
    risk = abs(entry - invalidation)
    if risk <= 0:
        return None
    if outcome_status == "target_hit":
        reward = abs(target1 - entry)
        return round(reward / risk, 4)
    if outcome_status in {"invalidated", "inconclusive"}:
        return -1.0
    if outcome_status in {"threshold_held", "threshold_pierced"} and exit_price is not None:
        signed = (exit_price - entry) if direction == "bullish" else (entry - exit_price)
        return round(signed / risk, 4)
    return None


def summarize_analysis_scorecard(cards: list[dict[str, Any]]) -> dict[str, Any]:
    """Tasa técnica y expectancy de referencia. Neutro y huecos no entran en el acierto."""
    target_hit = 0
    threshold_held = 0
    threshold_pierced = 0
    invalidated = 0
    inconclusive = 0
    in_progress = 0
    non_conclusive = {status: 0 for status in sorted(NON_CONCLUSIVE_STATUSES)}
    r_values: list[float] = []
    inconclusive_ids: list[str] = []
    for index, card in enumerate(cards):
        status = str(card.get("status") or "")
        publication = card.get("publication") or {}
        if status == "in_progress":
            in_progress += 1
            continue
        if status in NON_CONCLUSIVE_STATUSES:
            non_conclusive[status] = non_conclusive.get(status, 0) + 1
            if status == "threshold_pierced":
                threshold_pierced += 1
            if status == "inconclusive":
                inconclusive += 1
                card_id = card.get("cardId") or card.get("id") or f"card_{index}"
                inconclusive_ids.append(str(card_id))
            continue
        if status not in OPERABLE_CLOSED_STATUSES:
            continue
        if publication.get("status") != "in_progress":
            continue
        if status == "target_hit":
            target_hit += 1
        elif status == "threshold_held":
            threshold_held += 1
        else:
            invalidated += 1
        outcome = card.get("outcome") or {}
        r_value = outcome.get("referenceExpectancyR")
        if r_value is None:
            r_value = reference_expectancy_r(
                direction=str(publication.get("direction") or ""),
                entry=float(publication.get("referenceClose") or 0),
                invalidation=float((publication.get("invalidation") or {}).get("price") or 0),
                target1=float((publication.get("target1") or {}).get("price") or 0),
                outcome_status=status,
                exit_price=outcome.get("exitPrice"),
            )
        if r_value is not None:
            r_values.append(float(r_value))
    closed = target_hit + threshold_held + invalidated
    return {
        "closedOperable": closed,
        "inProgress": in_progress,
        "targetHit": target_hit,
        "thresholdHeld": threshold_held,
        "thresholdPierced": threshold_pierced,
        "invalidated": invalidated,
        "inconclusive": inconclusive,
        "hitRate": None if closed == 0 else round(target_hit / closed, 4),
        "nonConclusive": non_conclusive,
        "referenceExpectancyR": None if not r_values else round(sum(r_values) / len(r_values), 4),
        "inconclusiveAdverse": {
            "n": len(inconclusive_ids),
            "assumedR": -1.0,
            "meanR": None if not inconclusive_ids else -1.0,
            "aggregateR": (
                None if not inconclusive_ids else round(-1.0 * len(inconclusive_ids), 4)
            ),
            "cardIds": sorted(inconclusive_ids),
            "label": "Supuesto adverso ADR-058 §10 (-1R); fuera de la expectancy principal.",
            "rule": (
                "ADR-058 §10: INCONCLUSIVE no altera hitRate ni referenceExpectancyR. "
                "El supuesto adverso -1R se informa aparte."
            ),
            "includedInHitRate": False,
            "includedInReferenceExpectancy": False,
        },
        "note": "OBJETIVO ALCANZADO mide veracidad técnica, no rentabilidad.",
    }


def summarize_analysis_scorecard_segmented(
    cards: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compatibilidad de importación: implementación en ``scorecard_v1``."""
    from bolsa_analytics.analysis.scorecard_v1 import (
        summarize_analysis_scorecard_segmented as _segmented,
    )

    return _segmented(cards)

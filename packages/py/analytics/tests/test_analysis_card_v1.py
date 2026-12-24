"""Ficha de análisis: votos, niveles, estados e indicadores nuevos."""

from __future__ import annotations

from datetime import date, timedelta

from bolsa_analytics.analysis.card_v1 import build_technical_analysis_card
from bolsa_analytics.analysis.improvement_v1 import evaluate_improvement_candidate
from bolsa_analytics.analysis.outcome_v1 import (
    resolve_analysis_outcome,
    summarize_analysis_scorecard,
)
from bolsa_analytics.indicators.compute import (
    OhlcvBar,
    compute_cmo,
    compute_coppock,
    compute_dema,
    compute_repulse,
    compute_roc_n_roll,
    compute_stochastic,
    compute_tema,
    compute_trix,
    compute_vortex,
    compute_zigzag,
)


def _bars(count: int, start: float = 100.0, step: float = 0.4) -> list[OhlcvBar]:
    bars: list[OhlcvBar] = []
    price = start
    for index in range(count):
        close = price + step
        bars.append(
            OhlcvBar(
                timestamp=f"2024-01-{(index % 28) + 1:02d}T00:00:00Z",
                open=price,
                high=close + 0.3,
                low=price - 0.2,
                close=close,
                volume=1000,
            )
        )
        price = close
    return bars


def test_new_indicators_produce_last_value() -> None:
    bars = _bars(180)
    closes = [bar.close for bar in bars]
    assert compute_dema(closes, 21)[-1] is not None
    assert compute_tema(closes, 21)[-1] is not None
    k_line, d_line = compute_stochastic(bars, 14, 3, 5)
    assert k_line[-1] is not None and d_line[-1] is not None
    plus, minus = compute_vortex(bars, 21)
    assert plus[-1] is not None and minus[-1] is not None
    assert compute_cmo(closes, 20)[-1] is not None
    trix, signal = compute_trix(closes, 15, 9)
    assert trix[-1] is not None and signal[-1] is not None
    assert compute_coppock(closes)[-1] is not None
    fast, slow = compute_repulse(bars)
    assert fast[-1] is not None and slow[-1] is not None
    roc, roc_signal = compute_roc_n_roll(closes)
    assert roc[-1] is not None and roc_signal[-1] is not None


def test_zigzag_does_not_publish_unconfirmed_tip() -> None:
    bars = _bars(40, step=1.0)
    zigzag = compute_zigzag(bars, 10.0)
    assert zigzag[-1] is None


def test_short_history_declares_gap() -> None:
    card = build_technical_analysis_card(_bars(20))
    assert card["measured"] is False
    assert card["gaps"]


def test_uptrend_card_has_two_percents() -> None:
    card = build_technical_analysis_card(_bars(160, step=0.6))
    assert card["engineVersion"] == "analysis_engine_v2"
    assert card["indicatorPack"] == "analysis_pack_v2"
    assert card["barsFingerprint"]
    assert card["measured"] is True
    assert card["mediasMovilesPct"] is not None
    assert card["indicadoresTecnicosPct"] is not None
    assert card["status"] in {
        "in_progress",
        "neutral",
        "no_target",
        "no_invalidation",
    }
    missing = [vote for vote in card["indicatorVotes"] if vote["vote"] is None]
    for vote in missing:
        assert vote["gap"] == "Sin dato todavía"


def test_bullish_invalidation_needs_two_closes_below() -> None:
    bars = [
        OhlcvBar("2024-02-01T00:00:00Z", 10, 10.2, 9.9, 9.5, 1),
        OhlcvBar("2024-02-02T00:00:00Z", 9.5, 9.6, 9.4, 9.4, 1),
    ]
    one = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=12,
        subsequent_bars=bars[:1],
    )
    assert one["status"] == "in_progress"
    two = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=12,
        subsequent_bars=bars,
    )
    assert two["status"] == "invalidated"


def test_single_adverse_close_that_recovers_does_not_invalidate() -> None:
    bars = [
        OhlcvBar("2024-02-01T00:00:00Z", 10, 10.2, 9.4, 9.5, 1),
        OhlcvBar("2024-02-02T00:00:00Z", 9.5, 10.1, 9.5, 10.0, 1),
    ]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=12,
        subsequent_bars=bars,
    )
    assert outcome["status"] == "in_progress"


def test_bearish_invalidation_is_close_above_threshold() -> None:
    bars = [
        OhlcvBar("2024-02-01T00:00:00Z", 10, 10.4, 9.9, 10.3, 1),
        OhlcvBar("2024-02-02T00:00:00Z", 10.3, 10.5, 10.2, 10.4, 1),
    ]
    outcome = resolve_analysis_outcome(
        direction="bearish",
        invalidation=10.2,
        target1=9,
        subsequent_bars=bars,
    )
    assert outcome["status"] == "invalidated"


def test_target_touch_before_invalidation() -> None:
    bars = [OhlcvBar("2024-02-01T00:00:00Z", 10, 11.5, 9.9, 11.2, 1)]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.5,
        target1=11.4,
        subsequent_bars=bars,
    )
    assert outcome["status"] == "target_hit"


def test_threshold_held_after_window() -> None:
    bars = [OhlcvBar(f"2024-03-{i + 1:02d}T00:00:00Z", 10, 10.2, 9.8, 10.0, 1) for i in range(20)]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.0,
        target1=12.0,
        subsequent_bars=bars,
    )
    assert outcome["status"] == "threshold_held"


def test_isolated_pierce_closes_as_threshold_pierced() -> None:
    bars = [OhlcvBar(f"2024-03-{i + 1:02d}T00:00:00Z", 10, 10.2, 9.8, 10.0, 1) for i in range(20)]
    bars[4] = OhlcvBar("2024-03-05T00:00:00Z", 10, 10.1, 8.8, 8.9, 1)
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.0,
        target1=12.0,
        subsequent_bars=bars,
    )
    assert outcome["status"] == "threshold_pierced"


def test_same_bar_target_and_threshold_is_inconclusive_without_intrabar() -> None:
    bars = [OhlcvBar("2024-02-01T00:00:00Z", 10, 11.5, 9.4, 9.5, 1)]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=11.4,
        subsequent_bars=bars,
        entry=10.0,
    )
    assert outcome["status"] == "inconclusive"
    assert outcome["ambiguity"] == "same_bar_target_and_threshold"
    assert outcome["referenceExpectancyR"] == -1.0


def test_same_bar_resolves_target_first_with_hourly_bars() -> None:
    bars = [OhlcvBar("2024-02-01T00:00:00Z", 10, 11.5, 9.4, 9.5, 1)]
    hours = [
        OhlcvBar("2024-02-01T10:00:00Z", 10, 11.5, 9.9, 11.3, 1),
        OhlcvBar("2024-02-01T11:00:00Z", 11.3, 11.3, 9.4, 9.5, 1),
    ]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=11.4,
        subsequent_bars=bars,
        entry=10.0,
        intrabar_bars=hours,
    )
    assert outcome["status"] == "target_hit"


def _threshold_first_hourly(day: str) -> list[OhlcvBar]:
    return [
        OhlcvBar(f"{day}T10:00:00Z", 10.0, 10.1, 9.4, 9.8, 1),
        OhlcvBar(f"{day}T11:00:00Z", 9.8, 11.5, 9.7, 10.2, 1),
    ]


def test_threshold_first_then_adverse_close_invalidates() -> None:
    bars = [
        OhlcvBar("2024-02-01T00:00:00Z", 10.0, 11.5, 9.4, 10.2, 1),
        OhlcvBar("2024-02-02T00:00:00Z", 10.2, 10.3, 9.4, 9.5, 1),
    ]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=11.4,
        subsequent_bars=bars,
        entry=10.0,
        intrabar_bars=_threshold_first_hourly("2024-02-01"),
    )
    assert outcome["status"] == "invalidated"
    assert outcome["barsObserved"] == 2


def test_threshold_first_single_adverse_bar_closes_pierced_not_held() -> None:
    as_of = date(2024, 1, 31)
    days = [as_of + timedelta(days=i) for i in range(1, 21)]
    first = OhlcvBar(f"{days[0].isoformat()}T00:00:00Z", 10.0, 11.5, 9.4, 10.2, 1)
    rest = [
        OhlcvBar(f"{day.isoformat()}T00:00:00Z", 10.0, 10.2, 9.8, 10.0, 1)
        for day in days[1:]
    ]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=11.4,
        subsequent_bars=[first, *rest],
        entry=10.0,
        as_of_bar_date=as_of,
        session_dates=set(days),
        intrabar_bars=_threshold_first_hourly(days[0].isoformat()),
    )
    assert outcome["status"] == "threshold_pierced"
    assert outcome["barsObserved"] == 20


def test_two_consecutive_threshold_first_bars_invalidate_without_t2_touch() -> None:
    bars = [
        OhlcvBar("2024-02-01T00:00:00Z", 10.0, 11.5, 9.4, 10.2, 1),
        OhlcvBar("2024-02-02T00:00:00Z", 10.2, 11.5, 9.4, 10.3, 1),
    ]
    hours = _threshold_first_hourly("2024-02-01") + _threshold_first_hourly("2024-02-02")
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=11.4,
        target2=11.45,
        subsequent_bars=bars,
        entry=10.0,
        intrabar_bars=hours,
    )
    assert outcome["status"] == "invalidated"
    assert outcome["barsObserved"] == 2
    assert outcome["target2Hit"] is False


def test_same_hour_touching_target_and_threshold_is_inconclusive() -> None:
    bars = [OhlcvBar("2024-02-01T00:00:00Z", 10.0, 11.5, 9.4, 10.2, 1)]
    hours = [
        OhlcvBar("2024-02-01T10:00:00Z", 10.0, 11.5, 9.4, 10.2, 1),
        OhlcvBar("2024-02-01T11:00:00Z", 10.2, 11.5, 9.8, 11.3, 1),
    ]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=11.4,
        subsequent_bars=bars,
        entry=10.0,
        intrabar_bars=hours,
    )
    assert outcome["status"] == "inconclusive"
    assert outcome["ambiguity"] == "same_bar_target_and_threshold"
    assert outcome["referenceExpectancyR"] == -1.0


def test_one_hour_bar_is_not_enough_order_evidence() -> None:
    bars = [OhlcvBar("2024-02-01T00:00:00Z", 10.0, 11.5, 9.4, 10.2, 1)]
    hours = [OhlcvBar("2024-02-01T10:00:00Z", 10.0, 11.5, 9.4, 10.2, 1)]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=11.4,
        subsequent_bars=bars,
        entry=10.0,
        intrabar_bars=hours,
    )
    assert outcome["status"] == "inconclusive"


def test_v1_same_bar_still_invalidates() -> None:
    bars = [OhlcvBar("2024-02-01T00:00:00Z", 10, 11.5, 9.4, 9.5, 1)]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.6,
        target1=11.4,
        subsequent_bars=bars,
        engine_version="analysis_engine_v1",
    )
    assert outcome["status"] == "invalidated"


def test_session_gap_does_not_close_window() -> None:
    bars = [OhlcvBar(f"2024-03-{i + 1:02d}T00:00:00Z", 10, 10.2, 9.8, 10.0, 1) for i in range(20)]
    bars[10] = OhlcvBar("2024-03-20T00:00:00Z", 10, 10.2, 9.8, 10.0, 1)
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.0,
        target1=12.0,
        subsequent_bars=bars,
        as_of_bar_date=date(2024, 2, 29),
    )
    assert outcome["status"] == "in_progress"
    assert outcome["ambiguity"] == "session_gap"
    assert outcome["calendarSource"] == "weekday_fallback"
    assert outcome["calendarFallbackReason"] == "calendar_manifest_unavailable"
    assert "2024-03-11" in outcome["calendarGap"]


def test_weekly_window_closes_with_20_closed_bars_not_daily_sessions() -> None:
    as_of = date(2024, 1, 1)
    weekly_dates = [date(2024, 1, 5) + timedelta(days=7 * i) for i in range(20)]
    bars = [
        OhlcvBar(f"{day.isoformat()}T00:00:00Z", 10, 10.2, 9.8, 10.0, 1)
        for day in weekly_dates
    ]
    weekly = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.0,
        target1=12.0,
        subsequent_bars=bars,
        as_of_bar_date=as_of,
        timeframe="1wk",
    )
    assert weekly["status"] == "threshold_held"
    assert weekly["barsObserved"] == 20
    # Sin manifiesto inyectado, el fallback queda declarado (nunca silencioso).
    assert weekly["calendarSource"] == "weekday_fallback"
    assert weekly["calendarGap"] == []


def test_weekly_missing_entire_week_keeps_session_gap() -> None:
    as_of = date(2024, 1, 1)
    # 20 barras semanales repartidas en 21 semanas: falta la semana del 2024-03-08.
    weekly_dates = [date(2024, 1, 5) + timedelta(days=7 * i) for i in range(20)]
    skipped_week_bar = date(2024, 3, 8)
    weekly_dates = [
        date(2024, 1, 5) + timedelta(days=7 * i)
        for i in range(21)
        if date(2024, 1, 5) + timedelta(days=7 * i) != skipped_week_bar
    ]
    last = weekly_dates[-1]
    bars = [
        OhlcvBar(f"{day.isoformat()}T00:00:00Z", 10, 10.2, 9.8, 10.0, 1)
        for day in weekly_dates
    ]
    sessions = {
        day
        for day in (as_of + timedelta(days=i) for i in range(1, (last - as_of).days + 1))
        if day.weekday() < 5
    }
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.0,
        target1=12.0,
        subsequent_bars=bars,
        as_of_bar_date=as_of,
        session_dates=sessions,
        timeframe="1wk",
    )
    assert outcome["status"] == "in_progress"
    assert outcome["ambiguity"] == "session_gap"
    assert outcome["calendarSource"] == "manifest"
    assert "2024-W10" in outcome["calendarGap"]


def test_daily_window_uses_manifest_sessions_and_ignores_holiday_gap() -> None:
    as_of = date(2024, 2, 29)
    all_weekdays: list[date] = []
    cursor = date(2024, 3, 1)
    while len(all_weekdays) < 21:
        if cursor.weekday() < 5:
            all_weekdays.append(cursor)
        cursor += timedelta(days=1)
    holiday = all_weekdays[10]
    sessions = [day for day in all_weekdays if day != holiday][:20]
    bars = [
        OhlcvBar(f"{day.isoformat()}T00:00:00Z", 10, 10.2, 9.8, 10.0, 1)
        for day in sessions
    ]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.0,
        target1=12.0,
        subsequent_bars=bars,
        as_of_bar_date=as_of,
        session_dates=set(sessions),
        timeframe="1d",
        calendar_venue="BME",
    )
    assert outcome["status"] == "threshold_held"
    assert outcome["barsObserved"] == 20
    assert outcome["calendarVenue"] == "BME"
    assert outcome["calendarSource"] == "manifest"
    assert outcome["calendarGap"] == []


def test_incomplete_window_stays_in_progress() -> None:
    bars = [OhlcvBar(f"2024-03-{i + 1:02d}T00:00:00Z", 10, 10.2, 9.8, 10.0, 1) for i in range(5)]
    outcome = resolve_analysis_outcome(
        direction="bullish",
        invalidation=9.0,
        target1=12.0,
        subsequent_bars=bars,
    )
    assert outcome["status"] == "in_progress"


def test_scorecard_excludes_non_conclusive_cards() -> None:
    scorecard = summarize_analysis_scorecard(
        [
            {
                "status": "target_hit",
                "publication": {"status": "in_progress"},
                "outcome": {"referenceExpectancyR": 1.2},
            },
            {
                "status": "invalidated",
                "publication": {"status": "in_progress"},
                "outcome": {"referenceExpectancyR": -1.0},
            },
            {"status": "neutral", "publication": {"status": "neutral"}, "outcome": None},
            {"status": "no_target", "publication": {"status": "no_target"}, "outcome": None},
            {
                "status": "inconclusive",
                "publication": {"status": "in_progress"},
                "outcome": {"referenceExpectancyR": -1.0},
            },
            {
                "status": "threshold_pierced",
                "publication": {"status": "in_progress"},
                "outcome": {"referenceExpectancyR": -0.2},
            },
        ]
    )
    assert scorecard["closedOperable"] == 2
    assert scorecard["hitRate"] == 0.5
    assert scorecard["inconclusive"] == 1
    assert scorecard["thresholdPierced"] == 1
    assert scorecard["nonConclusive"]["neutral"] == 1
    assert scorecard["referenceExpectancyR"] == 0.1
    assert "no rentabilidad" in scorecard["note"]


def test_missing_indicator_does_not_vote_zero() -> None:
    card = build_technical_analysis_card(_bars(160, step=0.6))
    measured = [vote for vote in card["indicatorVotes"] if vote["vote"] is not None]
    missing = [vote for vote in card["indicatorVotes"] if vote["vote"] is None]
    assert measured
    for vote in missing:
        assert vote["value"] is None
        assert vote["gap"] == "Sin dato todavía"


def test_family_percent_does_not_count_correlated_votes_twice() -> None:
    from bolsa_analytics.analysis.votes_v1 import IndicatorVote, family_percent

    votes = [
        IndicatorVote("sma_7", "ma", "MM7", 10, "bullish", None, "ma_7"),
        IndicatorVote("ema_7", "ma", "MMexp7", 10, "bullish", None, "ma_7"),
        IndicatorVote("sma_20", "ma", "MM20", 10, "bearish", None, "ma_20"),
        IndicatorVote("ema_20", "ma", "MMexp20", 10, "bearish", None, "ma_20"),
    ]
    assert family_percent(votes) == 50.0


def test_improvement_never_integrates_itself() -> None:
    result = evaluate_improvement_candidate(_bars(90))
    assert result["integratesAutomatically"] is False
    assert result["sample"] == "out_of_sample"
    assert result["status"] == "rejected_by_gate"
    assert result["promotableToGlobal"] is False
    assert any("Un solo valor" in reason for reason in result["reasons"])


def test_improvement_two_series_still_needs_sample_and_walk_forward() -> None:
    series = _bars(220, step=0.35)
    result = evaluate_improvement_candidate(series, peer_bars=[series, _bars(220, start=80.0, step=0.3)])
    assert result["integratesAutomatically"] is False
    assert result["instrumentCount"] == 2
    assert result["walkForward"] is True
    assert result["status"] in {"awaiting_ack", "rejected_by_gate"}

"""Goldens numéricos independientes del pack de la ficha ADR-058."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from analysis_pack_v2_reference import (
    adx,
    aroon,
    bears_power,
    bulls_power,
    cmo,
    coppock,
    dema,
    ema,
    macd_full,
    pack_series,
    pivot_sets,
    psar,
    repulse,
    roc_n_roll,
    rsi,
    sma,
    stochastic,
    supertrend,
    tema,
    trix,
    vortex,
    williams_r,
    zigzag_pivots,
    zigzag_series,
)

from bolsa_analytics.analysis.card_v1 import build_technical_analysis_card
from bolsa_analytics.analysis.levels_v1 import _pivot_sets, resolve_targets
from bolsa_analytics.analysis.votes_v1 import compute_analysis_votes, family_percent
from bolsa_analytics.indicators.compute import (
    OhlcvBar,
    compute_adx,
    compute_aroon,
    compute_bears_power,
    compute_bulls_power,
    compute_cmo,
    compute_coppock,
    compute_dema,
    compute_ema,
    compute_macd_full,
    compute_psar,
    compute_repulse,
    compute_roc_n_roll,
    compute_rsi,
    compute_sma,
    compute_stochastic,
    compute_supertrend,
    compute_tema,
    compute_trix,
    compute_vortex,
    compute_williams_r,
    compute_zigzag,
)

HERE = Path(__file__).resolve().parent
FIXTURE_PATH = HERE / "fixtures" / "analysis_pack_v2_golden.json"
TOL = {"rel": 1e-9, "abs": 1e-9}


def _load() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _bars(rows: list[dict]) -> list[OhlcvBar]:
    return [
        OhlcvBar(
            timestamp=str(row["timestamp"]),
            open=float(row["open"]),
            high=float(row["high"]),
            low=float(row["low"]),
            close=float(row["close"]),
            volume=float(row["volume"]),
        )
        for row in rows
    ]


def _assert_series(actual: list[float | None], expected: list[float | None]) -> None:
    assert len(actual) == len(expected)
    for got, want in zip(actual, expected, strict=True):
        if want is None:
            assert got is None
        else:
            assert got == pytest.approx(want, **TOL)


def _engine_series(bars: list[OhlcvBar]) -> dict[str, list[float | None]]:
    closes = [bar.close for bar in bars]
    macd, signal, hist = compute_macd_full(closes, 12, 26, 9)
    stoch_k, stoch_d = compute_stochastic(bars, 14, 3, 5)
    adx_line, plus_di, minus_di = compute_adx(bars, 14)
    vortex_plus, vortex_minus = compute_vortex(bars, 21)
    aroon_up, aroon_down = compute_aroon(bars, 14)
    trix_line, trix_signal = compute_trix(closes, 15, 9)
    roc_line, roc_signal = compute_roc_n_roll(closes, 10, 10)
    repulse_fast, repulse_slow = compute_repulse(bars, 5, 40, 3)
    bulls = compute_bulls_power(bars, 13)
    bears = compute_bears_power(bars, 13)
    elder = [
        None if left is None or right is None else left + right
        for left, right in zip(bulls, bears, strict=True)
    ]
    return {
        "sma_7": compute_sma(closes, 7),
        "sma_20": compute_sma(closes, 20),
        "sma_50": compute_sma(closes, 50),
        "sma_100": compute_sma(closes, 100),
        "ema_7": compute_ema(closes, 7),
        "ema_20": compute_ema(closes, 20),
        "ema_50": compute_ema(closes, 50),
        "ema_100": compute_ema(closes, 100),
        "dema_21": compute_dema(closes, 21),
        "tema_21": compute_tema(closes, 21),
        "rsi_14": compute_rsi(closes, 14),
        "stoch_k": stoch_k,
        "stoch_d": stoch_d,
        "willr_14": compute_williams_r(bars, 14),
        "cmo_20": compute_cmo(closes, 20),
        "macd": macd,
        "macd_signal": signal,
        "macd_hist": hist,
        "trix": trix_line,
        "trix_signal": trix_signal,
        "adx": adx_line,
        "plus_di": plus_di,
        "minus_di": minus_di,
        "vortex_plus": vortex_plus,
        "vortex_minus": vortex_minus,
        "aroon_up": aroon_up,
        "aroon_down": aroon_down,
        "supertrend": compute_supertrend(bars, 10, 3.0),
        "psar": compute_psar(bars, 0.02, 0.2),
        "elder_bulls": bulls,
        "elder_bears": bears,
        "elder_13": elder,
        "repulse_fast": repulse_fast,
        "repulse_slow": repulse_slow,
        "coppock": compute_coppock(closes),
        "roc_n_roll": roc_line,
        "roc_n_roll_signal": roc_signal,
        "zigzag": compute_zigzag(bars, 10.0),
    }


def test_hand_sma_and_ema_seeds_are_independent() -> None:
    closes = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
    sma7 = compute_sma(closes, 7)
    ema7 = compute_ema(closes, 7)
    assert sma7[:6] == [None] * 6
    assert sma7[6] == pytest.approx(4.0)
    assert ema7[:6] == [None] * 6
    assert ema7[6] == pytest.approx(4.0)
    assert sma(closes, 7)[6] == pytest.approx(4.0)
    assert ema(closes, 7)[6] == pytest.approx(4.0)


def test_pack_series_match_independent_reference() -> None:
    data = _load()
    rows = data["bars"]
    bars = _bars(rows)
    engine = _engine_series(bars)
    reference = pack_series(rows)
    assert set(engine) == set(reference)
    for key in engine:
        _assert_series(engine[key], reference[key])


def test_fixture_digests_match_engine() -> None:
    data = _load()
    bars = _bars(data["bars"])
    engine = _engine_series(bars)
    for key, digest in data["series"].items():
        series = engine[key]
        first = next((index for index, value in enumerate(series) if value is not None), None)
        last_index = None
        last_value = None
        for index, value in enumerate(series):
            if value is not None:
                last_index = index
                last_value = value
        assert first == digest["firstDefinedIndex"]
        assert last_index == digest["lastDefinedIndex"]
        assert series[first] == pytest.approx(digest["firstDefinedValue"], **TOL)
        assert last_value == pytest.approx(digest["lastDefinedValue"], **TOL)
        assert sum(1 for value in series if value is None) == digest["nullCount"]


@pytest.mark.parametrize(
    ("name", "first_index"),
    [
        ("sma_7", 6),
        ("sma_100", 99),
        ("ema_7", 6),
        ("dema_21", 40),
        ("tema_21", 60),
        ("rsi_14", 14),
        ("stoch_k", 15),
        ("stoch_d", 19),
        ("macd", 25),
        ("macd_signal", 33),
        ("adx", 26),
        ("vortex_plus", 21),
        ("aroon_up", 13),
        ("supertrend", 9),
        ("psar", 0),
        ("trix", 43),
        ("coppock", 23),
        ("roc_n_roll", 10),
        ("repulse_slow", 45),
        ("zigzag", 27),
    ],
)
def test_warmup_nulls_precede_first_defined_value(name: str, first_index: int) -> None:
    data = _load()
    series = _engine_series(_bars(data["bars"]))[name]
    assert series[:first_index] == [None] * first_index
    assert series[first_index] is not None


def test_insufficient_and_invalid_period_stay_null() -> None:
    short = _bars(_load()["bars"][:5])
    closes = [bar.close for bar in short]
    assert compute_sma(closes, 7) == [None] * 5
    assert compute_ema(closes, 7) == [None] * 5
    assert compute_rsi(closes, 14) == [None] * 5
    assert all(value is None for value in compute_sma(closes, 0))
    assert all(value is None for value in compute_ema(closes, -1))
    long_closes = [bar.close for bar in _bars(_load()["bars"])]
    assert all(value is None for value in compute_dema(long_closes[:20], 21))
    assert compute_zigzag([], 10.0) == []
    assert compute_zigzag(short, 0.0) == [None] * 5


def test_zero_denominator_and_flat_range() -> None:
    flat = [
        OhlcvBar(f"2024-01-{index + 1:02d}T00:00:00Z", 10, 10, 10, 10, 1) for index in range(20)
    ]
    willr = compute_williams_r(flat, 14)
    assert willr[13] is None
    stoch_k, _stoch_d = compute_stochastic(flat, 14, 3, 5)
    assert stoch_k[15] == pytest.approx(50.0)
    cmo_line = compute_cmo([10.0] * 25, 20)
    assert cmo_line[20] == pytest.approx(0.0)
    vortex_plus, vortex_minus = compute_vortex(flat, 14)
    assert vortex_plus[14] is None
    assert vortex_minus[14] is None
    roc_line, _signal = compute_roc_n_roll([0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0], 10, 10)
    assert roc_line[10] is None


def test_reference_helpers_cover_edge_series() -> None:
    assert sma([1.0, 2.0], 0) == [None, None]
    assert rsi([10.0] * 16, 14)[14] == pytest.approx(100.0)
    assert cmo([10.0] * 21, 20)[20] == pytest.approx(0.0)
    bars = [
        {
            "timestamp": f"2024-01-{index + 1:02d}T00:00:00Z",
            "open": 10.0,
            "high": 10.0,
            "low": 10.0,
            "close": 10.0,
            "volume": 1.0,
        }
        for index in range(20)
    ]
    assert williams_r(bars, 14)[13] is None
    plus, minus = vortex(bars, 14)
    assert plus[14] is None and minus[14] is None
    assert stochastic(bars, 14, 3, 5)[0][15] == pytest.approx(50.0)


def test_price_ma_ratios_publish_and_do_not_vote() -> None:
    data = _load()
    bars = _bars(data["bars"])
    ma_votes, _indicator_votes, ratios = compute_analysis_votes(bars)
    vote_keys = {vote.key for vote in ma_votes}
    ratio_keys = {str(item["key"]) for item in ratios}
    assert ratio_keys.isdisjoint(vote_keys)
    closes = [bar.close for bar in bars]
    for period in (7, 20, 50, 100):
        sma_value = sma(closes, period)[-1]
        ema_value = ema(closes, period)[-1]
        assert sma_value is not None and ema_value is not None
        by_key = {str(item["key"]): item["value"] for item in ratios}
        assert by_key[f"price_sma_{period}"] == pytest.approx(round(closes[-1] / sma_value, 4))
        assert by_key[f"price_ema_{period}"] == pytest.approx(round(closes[-1] / ema_value, 4))
        assert data["ratiosLast"][f"price_sma_{period}"] == pytest.approx(closes[-1] / sma_value, **TOL)
    before = family_percent(ma_votes)
    assert before is not None
    card = build_technical_analysis_card(bars)
    assert {item["key"] for item in card["priceMaRatios"]}.isdisjoint(
        {item["key"] for item in card["maVotes"]}
    )


def test_four_pivot_methods_match_independent_formulas() -> None:
    data = _load()
    bars = _bars(data["bars"])
    prev = bars[-2]
    expected = pivot_sets(prev.high, prev.low, prev.close)
    actual = _pivot_sets(prev)
    for family in ("standard", "woodie", "camarilla", "fibonacci"):
        for level in ("r1", "r2", "s1", "s2"):
            assert actual[family][level] == pytest.approx(expected[family][level], **TOL)
            assert actual[family][level] == pytest.approx(
                data["pivotsPreviousBar"]["sets"][family][level],
                **TOL,
            )
    first, second = resolve_targets(bars, "bullish")
    close = bars[-1].close
    candidates = [
        (price, name, family)
        for family, levels in expected.items()
        for name, price in levels.items()
        if name in {"r1", "r2"} and price > close
    ]
    candidates.sort(key=lambda item: item[0])
    assert first is not None
    assert first.price == pytest.approx(candidates[0][0], **TOL)
    assert first.method == candidates[0][1]
    assert first.family == candidates[0][2]
    if second is not None:
        assert second.price == pytest.approx(candidates[1][0], **TOL)


def test_published_pivots_omit_reference_session_and_availability() -> None:
    data = _load()
    bars = _bars(data["bars"])
    card = build_technical_analysis_card(bars)
    target = card.get("target1")
    if target is None:
        first, _second = resolve_targets(bars, card["direction"] or "bullish")
        payload = None if first is None else first.to_dict()
    else:
        payload = target
    if payload is not None:
        assert set(payload) == {"price", "method", "family"}
        assert "referenceTimestamp" not in payload
        assert "availableAt" not in payload
        assert "high" not in payload
    assert data["pivotsPreviousBar"]["referenceTimestamp"] == bars[-2].timestamp
    assert data["pivotsPreviousBar"]["availableAt"] == bars[-1].timestamp


def test_zigzag_matches_independent_pivots_and_hides_open_tip() -> None:
    data = _load()
    rows = data["bars"]
    bars = _bars(rows)
    engine = compute_zigzag(bars, 10.0)
    _assert_series(engine, zigzag_series(rows, 10.0))
    pivots = zigzag_pivots(rows, 10.0)
    assert pivots
    assert data["zigzag"]["pivots"] == pivots
    assert engine[-1] is None
    for pivot in pivots:
        extreme = int(pivot["extremeIndex"])
        confirmed_at = int(pivot["confirmationIndex"])
        assert confirmed_at > extreme
        before = compute_zigzag(bars[:confirmed_at], 10.0)
        after = compute_zigzag(bars[: confirmed_at + 1], 10.0)
        assert before[extreme] is None
        assert after[extreme] == pytest.approx(float(pivot["price"]), **TOL)


def test_published_zigzag_uses_extreme_timestamp_not_confirmation() -> None:
    data = _load()
    bars = _bars(data["bars"])
    card = build_technical_analysis_card(bars)
    published = card["zigzagConfirmed"]
    pivots = data["zigzag"]["pivots"]
    assert published
    last_pivots = pivots[-6:]
    assert len(published) == len(last_pivots)
    delayed = False
    for item, pivot in zip(published, last_pivots, strict=True):
        assert set(item) == {"timestamp", "price"}
        assert item["timestamp"] == pivot["extremeTimestamp"]
        assert item["price"] == pytest.approx(pivot["price"], **TOL)
        if pivot["confirmationTimestamp"] != pivot["extremeTimestamp"]:
            delayed = True
            assert item["timestamp"] != pivot["confirmationTimestamp"]
        assert "confirmationTimestamp" not in item
    assert delayed


def test_card_last_values_match_independent_reference() -> None:
    data = _load()
    bars = _bars(data["bars"])
    card = build_technical_analysis_card(bars)
    closes = [bar.close for bar in bars]
    by_key = {vote["key"]: vote for vote in card["maVotes"]}
    assert by_key["sma_7"]["value"] == pytest.approx(round(float(sma(closes, 7)[-1]), 4))
    assert by_key["ema_100"]["value"] == pytest.approx(round(float(ema(closes, 100)[-1]), 4))
    assert by_key["dema_21"]["value"] == pytest.approx(round(float(dema(closes, 21)[-1]), 4))
    assert by_key["tema_21"]["value"] == pytest.approx(round(float(tema(closes, 21)[-1]), 4))
    indicators = {vote["key"]: vote for vote in card["indicatorVotes"]}
    assert indicators["rsi_14"]["value"] == pytest.approx(round(float(rsi(closes, 14)[-1]), 4))
    macd, _signal, _hist = macd_full(closes, 12, 26, 9)
    assert indicators["macd"]["value"] == pytest.approx(round(float(macd[-1]), 4))
    adx_line, _plus, _minus = adx(data["bars"], 14)
    assert indicators["dm"]["value"] == pytest.approx(round(float(adx_line[-1]), 4))
    stoch_k, _stoch_d = stochastic(data["bars"], 14, 3, 5)
    assert indicators["stoch"]["value"] == pytest.approx(round(float(stoch_k[-1]), 4))
    plus, _minus_v = vortex(data["bars"], 21)
    assert indicators["vortex_21"]["value"] == pytest.approx(round(float(plus[-1]), 4))
    up, _down = aroon(data["bars"], 14)
    assert indicators["aroon_14"]["value"] == pytest.approx(round(float(up[-1]), 4))
    assert indicators["willr_14"]["value"] == pytest.approx(
        round(float(williams_r(data["bars"], 14)[-1]), 4)
    )
    assert indicators["cmo_20"]["value"] == pytest.approx(round(float(cmo(closes, 20)[-1]), 4))
    trix_line, _trix_signal = trix(closes, 15, 9)
    assert indicators["trix"]["value"] == pytest.approx(round(float(trix_line[-1]), 4))
    assert indicators["supertrend"]["value"] == pytest.approx(
        round(float(supertrend(data["bars"], 10, 3.0)[-1]), 4)
    )
    assert indicators["psar"]["value"] == pytest.approx(round(float(psar(data["bars"])[-1]), 4))
    bulls = bulls_power(data["bars"], 13)
    bears = bears_power(data["bars"], 13)
    assert indicators["elder_13"]["value"] == pytest.approx(
        round(float(bulls[-1]) + float(bears[-1]), 4)
    )
    fast, _slow = repulse(data["bars"], 5, 40, 3)
    assert indicators["repulse"]["value"] == pytest.approx(round(float(fast[-1]), 4))
    assert indicators["coppock"]["value"] == pytest.approx(round(float(coppock(closes)[-1]), 4))
    roc_line, _roc_signal = roc_n_roll(closes, 10, 10)
    assert indicators["roc_n_roll"]["value"] == pytest.approx(round(float(roc_line[-1]), 4))

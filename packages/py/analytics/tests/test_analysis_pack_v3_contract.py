"""Contrato versionado analysis_pack_v3 (BK-PACK-01/02/03).

Verifica la versión nueva sin tocar v2: RSI plano neutro, confirmación de
ZigZag y trazabilidad temporal de pivots con corte as-of.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from analysis_pack_v3_reference import (
    expected_targets_v3,
    rsi_v3,
    zigzag_pivots_v3,
)

from bolsa_analytics.analysis.levels_v1 import resolve_targets
from bolsa_analytics.analysis.levels_v3 import resolve_targets_v3
from bolsa_analytics.analysis.pack_v3 import (
    ANALYSIS_PACK_VERSION_V3,
    FROZEN_V2_RSI_FLAT_SERIES_VALUE,
    RSI_FLAT_SERIES_CONVENTION_V3,
    build_pack_v3_contract,
    compute_rsi_v3,
    compute_zigzag_v3,
)
from bolsa_analytics.indicators.compute import (
    OhlcvBar,
    compute_rsi,
    compute_zigzag,
)

HERE = Path(__file__).resolve().parent
FIXTURE_PATH = HERE / "fixtures" / "analysis_pack_v3_golden.json"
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


@pytest.mark.parametrize("case_name", ["flatSeries", "pureUp", "pureDown", "mixed"])
def test_rsi_v3_matches_independent_reference_and_golden(case_name: str) -> None:
    data = _load()
    rsi = data["rsi"]
    case = rsi["cases"][case_name]
    closes = [float(value) for value in case["closes"]]
    actual = compute_rsi_v3(closes, int(rsi["period"]))
    _assert_series(actual, rsi_v3(closes, int(rsi["period"])))
    first = next(index for index, value in enumerate(actual) if value is not None)
    assert first == case["firstDefinedIndex"]
    assert actual[first] == pytest.approx(case["firstDefinedValue"], **TOL)
    assert actual[-1] == pytest.approx(case["lastDefinedValue"], **TOL)
    assert sum(1 for value in actual if value is None) == case["nullCount"]


def test_rsi_v3_flat_is_neutral_and_v2_stays_frozen() -> None:
    flat = [100.0] * 20
    assert compute_rsi_v3(flat, 14)[-1] == pytest.approx(RSI_FLAT_SERIES_CONVENTION_V3)
    assert compute_rsi(flat, 14)[-1] == pytest.approx(FROZEN_V2_RSI_FLAT_SERIES_VALUE)
    assert compute_rsi_v3([100.0, 101.0], 14) == [None, None]
    assert compute_rsi_v3([], 14) == []
    assert compute_rsi_v3([1.0] * 20, 0) == [None] * 20


def test_zigzag_v3_publishes_confirmation_and_matches_reference() -> None:
    data = _load()
    zigzag = data["zigzag"]
    bars = _bars(zigzag["bars"])
    pivots = compute_zigzag_v3(bars, float(zigzag["reversalPct"]))
    payload = [pivot.to_dict() for pivot in pivots]
    assert payload == zigzag["pivots"]
    expected = [
        {"contract": "zigzag_pivot_v3", **pivot}
        for pivot in zigzag_pivots_v3(zigzag["bars"], float(zigzag["reversalPct"]))
    ]
    assert payload == expected
    for pivot in pivots:
        assert pivot.confirmation_index > pivot.extreme_index
        assert pivot.available_at == pivot.confirmation_timestamp
        assert pivot.confirmation_date == pivot.confirmation_timestamp[:10]
        assert pivot.extreme_date == pivot.extreme_timestamp[:10]
        assert pivot.price > 0


def test_zigzag_v3_as_of_excludes_unconfirmed_pivots() -> None:
    data = _load()
    zigzag = data["zigzag"]
    bars = _bars(zigzag["bars"])
    for as_of, expected_count in zigzag["asOfExpectations"].items():
        pivots = compute_zigzag_v3(bars, float(zigzag["reversalPct"]), as_of=as_of)
        assert len(pivots) == int(expected_count)
    before = compute_zigzag_v3(bars, float(zigzag["reversalPct"]), as_of="2024-01-09")
    assert all(pivot.extreme_index != 6 for pivot in before)
    at_confirmation = compute_zigzag_v3(
        bars,
        float(zigzag["reversalPct"]),
        as_of="2024-01-10",
    )
    assert any(pivot.extreme_index == 6 for pivot in at_confirmation)
    assert len(compute_zigzag_v3(bars[:9], float(zigzag["reversalPct"]))) == 2


def test_zigzag_v3_matches_v2_prices_and_v2_keeps_old_contract() -> None:
    data = _load()
    zigzag = data["zigzag"]
    bars = _bars(zigzag["bars"])
    v2_series = compute_zigzag(bars, float(zigzag["reversalPct"]))
    v3_pivots = compute_zigzag_v3(bars, float(zigzag["reversalPct"]))
    for pivot in v3_pivots:
        assert v2_series[pivot.extreme_index] == pytest.approx(pivot.price, **TOL)
    assert compute_zigzag([], 10.0) == []
    assert compute_zigzag_v3([], 10.0) == []
    assert compute_zigzag_v3(bars, 0.0) == []


def test_pivots_v3_publish_reference_traceability_and_match_v2_numbers() -> None:
    data = _load()
    pivots = data["pivots"]
    bars = _bars(pivots["bars"])
    direction = str(pivots["direction"])
    first, second = resolve_targets_v3(bars, direction)
    assert first is not None and second is not None
    first_payload = first.to_dict()
    second_payload = second.to_dict()
    expected = expected_targets_v3(pivots["bars"], direction)
    assert [first_payload, second_payload] == [
        {"contract": "pivot_level_v3", **item} for item in expected
    ]
    assert [first_payload, second_payload] == [
        {"contract": "pivot_level_v3", **item} for item in pivots["expectedTargets"]
    ]
    v2_first, v2_second = resolve_targets(bars, direction)
    assert v2_first is not None and v2_second is not None
    assert v2_first.to_dict() == {
        "price": first_payload["price"],
        "method": first_payload["method"],
        "family": first_payload["family"],
    }
    assert v2_second.to_dict() == {
        "price": second_payload["price"],
        "method": second_payload["method"],
        "family": second_payload["family"],
    }
    assert set(v2_first.to_dict()) == {"price", "method", "family"}
    assert first_payload["referenceOpen"] == 100.0
    assert first_payload["referenceHigh"] == 110.0
    assert first_payload["referenceLow"] == 90.0
    assert first_payload["referenceClose"] == 105.0
    assert first_payload["session"] == "2024-01-04"
    assert first_payload["availableAt"] == "2024-01-04T00:00:00Z"
    assert first_payload["referenceTimestamp"] == bars[0].timestamp


def test_pivots_v3_as_of_does_not_create_level_without_available_bar() -> None:
    data = _load()
    pivots = data["pivots"]
    bars = _bars(pivots["bars"])
    assert resolve_targets_v3(bars, "bullish", as_of="2024-01-03") == (None, None)
    assert resolve_targets_v3(bars, "bullish", as_of="2024-01-04") == (None, None)
    first, second = resolve_targets_v3(bars, "bullish", as_of="2024-01-05")
    assert first is not None and second is not None
    assert first.reference_bar.available_at <= "2024-01-05T00:00:00Z"
    assert resolve_targets_v3(bars[:1], "bullish") == (None, None)
    assert resolve_targets_v3(bars, "neutral") == (None, None)
    assert resolve_targets_v3(
        bars,
        "bearish",
        as_of="2024-01-05",
    ) != (None, None)


def test_build_pack_v3_contract_is_separate_and_deterministic() -> None:
    data = _load()
    zigzag = data["zigzag"]
    bars = _bars(zigzag["bars"])
    contract = build_pack_v3_contract(bars, as_of="2024-01-09")
    assert contract["pack"] == ANALYSIS_PACK_VERSION_V3
    assert contract["frozenV2"]["pack"] == "analysis_pack_v2"
    assert contract["frozenV2"]["rsiFlatSeriesValue"] == 100.0
    assert contract["frozenV2"]["modified"] is False
    assert contract["rsi"]["flatSeriesConvention"] == RSI_FLAT_SERIES_CONVENTION_V3
    assert len(contract["zigzag"]["pivots"]) == 2
    again = build_pack_v3_contract(bars, as_of="2024-01-09")
    assert again == contract
    empty = build_pack_v3_contract([], as_of="2024-01-09")
    assert empty["rsi"]["value"] is None
    assert empty["zigzag"]["pivots"] == []
    assert len(empty["gaps"]) == 3

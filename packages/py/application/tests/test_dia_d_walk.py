"""DÍA-D walker calendario — contratos puros (sin I/O)."""

from __future__ import annotations

import pytest

from bolsa_application.dia_d_walk import (
    SCHEMA_VERSION,
    book_column,
    build_walk_step,
    calendar_days,
    market_column,
    neighbor_days,
    planned_from_dia_d_artifact,
    walk_index,
)


def test_calendar_days_civil_and_trading_filter() -> None:
    assert calendar_days("2026-01-02", "2026-01-04") == [
        "2026-01-02",
        "2026-01-03",
        "2026-01-04",
    ]
    trading = ["2026-01-02", "2026-01-05", "2026-01-03", "2025-12-31"]
    assert calendar_days("2026-01-02", "2026-01-05", trading_days=trading) == [
        "2026-01-02",
        "2026-01-03",
        "2026-01-05",
    ]
    assert calendar_days("2026-01-05", "2026-01-02") == []


def test_walk_index_and_neighbors() -> None:
    days = ["2026-01-02", "2026-01-03", "2026-01-06"]
    assert walk_index(days, "2026-01-03") == 1
    assert neighbor_days(days, "2026-01-03") == ("2026-01-02", "2026-01-06")
    assert neighbor_days(days, "2026-01-02") == (None, "2026-01-03")
    assert neighbor_days(days, "2026-01-06") == ("2026-01-03", None)
    assert walk_index(days, "2026-01-04") is None


def test_planned_from_artifact_absent_and_present() -> None:
    absent = planned_from_dia_d_artifact(None)
    assert absent["available"] is False
    assert absent["reason"] == "artifact_not_found"

    present = planned_from_dia_d_artifact(
        {
            "summary": {"verdict": "MATCH", "match": 2, "divergent": 0, "notMeasured": 1},
            "comparison": [
                {
                    "step": "SIGNAL",
                    "verdict": "MATCH",
                    "measurement": "COMPLETE",
                    "declared": {"n": 1},
                    "executed": {"n": 1},
                }
            ],
        }
    )
    assert present["available"] is True
    assert present["verdict"] == "MATCH"
    assert present["steps"][0]["step"] == "SIGNAL"


def test_market_column_buy_hold_and_day_return() -> None:
    bars = {
        "AAA": [
            {"timestamp": "2026-01-02", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 1},
            {"timestamp": "2026-01-03", "open": 10, "high": 12, "low": 10, "close": 11, "volume": 1},
        ]
    }
    market = market_column(
        bars_by_symbol=bars,
        watch=["AAA"],
        t0="2026-01-02",
        cursor="2026-01-03",
        prev_day="2026-01-02",
    )
    assert market["available"] is True
    assert market["dayReturnPct"] == pytest.approx(10.0)
    assert market["cumulativeBuyHoldPct"] == pytest.approx(10.0)
    assert market["symbols"][0]["close"] == 11


def test_book_column_historical_and_counterfactual() -> None:
    fills = [
        {"day": "2026-01-02", "side": "buy", "quantity": 1, "price": 10, "instrumentId": "AAA"},
        {"day": "2026-01-03", "side": "sell", "quantity": 1, "price": 12, "instrumentId": "AAA"},
    ]
    bars = {
        "AAA": [
            {"timestamp": "2026-01-02", "close": 10},
            {"timestamp": "2026-01-03", "close": 11},
        ]
    }
    book = book_column(
        fills=fills,
        t0="2026-01-02",
        cursor="2026-01-03",
        bars_by_symbol=bars,
        watch=["AAA"],
    )
    hist = book["historical"]
    assert hist["available"] is True
    assert hist["fillsCount"] == 1
    assert hist["dayPnl"] == 12.0
    assert hist["cumulativePnl"] == 2.0  # -10 + 12
    cf = book["counterfactual"]
    assert cf["available"] is True
    assert cf["cumulativeReturnPct"] == pytest.approx(10.0)


def test_build_walk_step_schema() -> None:
    bars = {
        "AAA": [
            {"timestamp": "2026-01-02", "open": 1, "high": 1, "low": 1, "close": 10, "volume": 0},
            {"timestamp": "2026-01-03", "open": 1, "high": 1, "low": 1, "close": 11, "volume": 0},
        ]
    }
    step = build_walk_step(
        t0="2026-01-02",
        cursor="2026-01-03",
        trading_days=["2026-01-02", "2026-01-03"],
        watch=["AAA"],
        bars_by_symbol=bars,
        fills=[
            {"day": "2026-01-03", "side": "buy", "quantity": 2, "price": 11, "instrumentId": "AAA"}
        ],
    )
    assert step["schemaVersion"] == SCHEMA_VERSION
    assert step["available"] is True
    assert step["index"] == 1
    assert step["label"] == "D1"
    assert step["prevDay"] == "2026-01-02"
    assert step["market"]["available"] is True
    assert step["book"]["historical"]["available"] is True
    assert step["book"]["counterfactual"]["dayReturnPct"] == step["market"]["dayReturnPct"]

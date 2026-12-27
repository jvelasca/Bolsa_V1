"""Congelación del contrato de medición ADR-058 desde ADR-059.2.

Si cualquiera de estas invariantes cambia, el ciclo de aprendizaje debe
detenerse y exigir un plan propio.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from bolsa_analytics.analysis import card_v1, outcome_v1
from bolsa_analytics.analysis.card_v1 import (
    ANALYSIS_ENGINE_VERSION,
    BEARISH_MAX_PCT,
    BULLISH_MIN_PCT,
    CLOSE_TARGET_RR,
    INDICATOR_PACK_ID,
    MIN_BARS,
    STATUS_LABELS,
)

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_V2_GOLDEN_SHA256 = (
    "11d125e6a7c3b9bc41b384b423db9866a8d7751c626ade24c1a82f52d7ba5acc"
)
_V3_GOLDEN_SHA256 = (
    "ac5feae0a5aec1d1c81135f3490f3f4ea951987e46300ac83e904ebea8d1d284"
)
_EXPECTED_STATUSES = frozenset(
    {
        "in_progress",
        "target_hit",
        "threshold_held",
        "threshold_pierced",
        "inconclusive",
        "neutral",
        "no_target",
        "no_invalidation",
        "invalidated",
    }
)


def test_measurement_constants_are_frozen() -> None:
    assert ANALYSIS_ENGINE_VERSION == "analysis_engine_v2"
    assert INDICATOR_PACK_ID == "analysis_pack_v2"
    assert BULLISH_MIN_PCT == 60.0
    assert BEARISH_MAX_PCT == 40.0
    assert MIN_BARS == 60
    assert CLOSE_TARGET_RR == 0.5
    assert outcome_v1.WINDOW_BARS == 20
    assert outcome_v1.ENGINE_V2 == "analysis_engine_v2"
    assert set(STATUS_LABELS) == _EXPECTED_STATUSES
    assert outcome_v1.OPERABLE_CLOSED_STATUSES == frozenset(
        {"target_hit", "threshold_held", "invalidated"}
    )
    assert card_v1.INDICATOR_PACK_ID == "analysis_pack_v2"


def test_v2_and_v3_golden_fixtures_are_frozen() -> None:
    v2 = _FIXTURES / "analysis_pack_v2_golden.json"
    v3 = _FIXTURES / "analysis_pack_v3_golden.json"
    assert hashlib.sha256(v2.read_bytes()).hexdigest() == _V2_GOLDEN_SHA256
    assert hashlib.sha256(v3.read_bytes()).hexdigest() == _V3_GOLDEN_SHA256

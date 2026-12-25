"""Embudo headless as-of D: barras insuficientes fallan cerrado."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from bolsa_application import dia_d_study_funnel as funnel_module
from bolsa_application.dia_d_study_funnel import (
    FUNNEL_ID,
    PIT_CATALOG_BASIS,
    funnel_catalog_identity,
    run_study_funnel_as_of,
    study_selection_score,
)


def _bars(n: int) -> list[dict]:
    out: list[dict] = []
    cursor = date(2024, 1, 2)
    price = 10.0
    while len(out) < n:
        if cursor.weekday() < 5:
            price += 0.05
            out.append(
                {
                    "timestamp": f"{cursor.isoformat()}T00:00:00Z",
                    "open": price,
                    "high": price + 0.1,
                    "low": price - 0.1,
                    "close": price,
                    "volume": 1000,
                    "adj_close": price,
                }
            )
        cursor += timedelta(days=1)
    return out


def test_funnel_needs_sixty_pit_bars() -> None:
    result = run_study_funnel_as_of(
        symbol="SAN",
        bars=_bars(20),
        as_of="2024-02-01",
    )
    assert result.top3 == ()
    assert "funnel_insufficient_bars" in result.gaps
    assert FUNNEL_ID in result.notes[0]


def test_funnel_as_of_returns_top3_without_future_bars() -> None:
    bars = _bars(80)
    as_of = str(bars[69]["timestamp"])[:10]
    future = bars[70:]
    result = run_study_funnel_as_of(
        symbol="SAN",
        bars=bars[:70] + future,
        as_of=as_of,
    )
    assert result.as_of == as_of
    assert result.operating is not None
    assert len(result.top3) >= 1
    assert result.top3[0]["rank"] == 1
    assert result.top3[0]["strategyVersion"] == "1"
    payload = result.as_dict()
    assert payload["funnelId"] == FUNNEL_ID
    assert payload["catalogVersion"]
    assert len(payload["catalogHash"]) == 64
    assert payload["pitCatalogBasis"] == PIT_CATALOG_BASIS
    assert any(note.startswith("pitCatalogBasis=") for note in payload["notes"])
    assert any("catálogo actual evaluado históricamente" in note for note in payload["notes"])


def test_funnel_catalog_identity_is_stable_and_sensitive_to_grid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = funnel_catalog_identity()
    second = funnel_catalog_identity()
    assert first["catalogHash"] == second["catalogHash"]
    assert first["catalogVersion"] == second["catalogVersion"]
    assert first["pitCatalogBasis"] == PIT_CATALOG_BASIS
    assert FUNNEL_ID in first["catalogVersion"]

    monkeypatch.setattr(
        funnel_module,
        "_SMA_GRID",
        ((10, 50), (20, 50), (20, 100), (30, 150), (15, 75)),
    )
    changed = funnel_catalog_identity()
    assert changed["catalogHash"] != first["catalogHash"]
    assert changed["catalogVersion"] == first["catalogVersion"]


def test_study_selection_prefers_excess_then_permanence() -> None:
    bounce = study_selection_score(
        cpcv_score=9.0,
        excess_return_pct=-80.0,
        time_in_market_pct=5.0,
    )
    trend = study_selection_score(
        cpcv_score=1.0,
        excess_return_pct=-10.0,
        time_in_market_pct=40.0,
    )
    same_excess_more_time = study_selection_score(
        cpcv_score=0.5,
        excess_return_pct=-10.0,
        time_in_market_pct=70.0,
    )
    unmeasured = study_selection_score(
        cpcv_score=99.0,
        excess_return_pct=None,
        time_in_market_pct=None,
    )
    assert trend > bounce
    assert same_excess_more_time > trend
    assert bounce > unmeasured

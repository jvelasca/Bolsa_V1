"""Embudo headless as-of D: barras insuficientes fallan cerrado."""

from __future__ import annotations

from datetime import date, timedelta

from bolsa_application.dia_d_study_funnel import FUNNEL_ID, run_study_funnel_as_of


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
    assert result.as_dict()["funnelId"] == FUNNEL_ID

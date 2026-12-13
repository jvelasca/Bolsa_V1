"""S0 Sim Walk — no-lookahead, determinismo de input_hash, etiquetas."""

from __future__ import annotations

from bolsa_application.dia_d_sim_walk import (
    SCHEMA_VERSION,
    SimClock,
    SimRunInputs,
    bars_as_of,
    empty_artifact,
    honesty_label_for,
    input_hash,
)


def _bar(day: str, close: float = 100.0) -> dict[str, float | str]:
    return {"timestamp": f"{day}T00:00:00Z", "close": close}


def test_honesty_labels() -> None:
    assert honesty_label_for("A") == "hindsight"
    assert honesty_label_for("B") == "walk-forward"


def test_sim_clock_allows_only_leq_d() -> None:
    clock = SimClock.from_day("2026-06-01")
    assert clock.allows("2026-06-01")
    assert clock.allows("2026-05-31")
    assert not clock.allows("2026-06-02")
    assert not clock.allows("")


def test_no_lookahead_future_bar_does_not_change_window() -> None:
    """Inyectar una barra D+k no altera el conjunto visible en D."""
    as_of = "2026-06-01"
    past = [_bar("2026-05-30", 90.0), _bar("2026-06-01", 100.0)]
    with_future = [*past, _bar("2026-06-02", 999.0), _bar("2026-12-01", 1.0)]

    baseline = bars_as_of(past, as_of)
    polluted = bars_as_of(with_future, as_of)

    assert [b["timestamp"][:10] for b in baseline] == ["2026-05-30", "2026-06-01"]
    assert [b["timestamp"][:10] for b in polluted] == ["2026-05-30", "2026-06-01"]
    assert [b["close"] for b in baseline] == [b["close"] for b in polluted]

    # Fingerprint de decisión trivial: último cierre ≤ D.
    assert baseline[-1]["close"] == polluted[-1]["close"] == 100.0


def test_bars_as_of_accepts_sim_clock() -> None:
    bars = [_bar("2026-01-01"), _bar("2026-01-03")]
    clock = SimClock.from_day("2026-01-02")
    kept = bars_as_of(bars, clock)
    assert len(kept) == 1
    assert kept[0]["timestamp"][:10] == "2026-01-01"


def test_input_hash_deterministic_and_order_insensitive_policy_keys() -> None:
    a = SimRunInputs(
        policy={"enabled": True, "buyNotionalMax": 1000, "maxOpenPositions": 5},
        mode="A",
        t0="2025-06-01",
        t1="2026-06-01",
        universe=("AAA", "BBB"),
        seed=7,
    )
    b = SimRunInputs(
        policy={"maxOpenPositions": 5, "buyNotionalMax": 1000, "enabled": True},
        mode="A",
        t0="2025-06-01",
        t1="2026-06-01",
        universe=("AAA", "BBB"),
        seed=7,
    )
    assert input_hash(a) == input_hash(b)
    assert len(input_hash(a)) == 64


def test_input_hash_changes_when_seed_or_mode_changes() -> None:
    base = SimRunInputs(
        policy={"enabled": False},
        mode="A",
        t0="2025-01-01",
        t1="2025-12-31",
        universe=("X",),
        seed=1,
    )
    other_seed = SimRunInputs(
        policy={"enabled": False},
        mode="A",
        t0="2025-01-01",
        t1="2025-12-31",
        universe=("X",),
        seed=2,
    )
    mode_b = SimRunInputs(
        policy={"enabled": False},
        mode="B",
        t0="2025-01-01",
        t1="2025-12-31",
        universe=("X",),
        seed=1,
    )
    assert input_hash(base) != input_hash(other_seed)
    assert input_hash(base) != input_hash(mode_b)


def test_empty_artifact_carries_hash_and_hindsight_label() -> None:
    inputs = SimRunInputs(
        policy={"enabled": True, "buyNotionalMax": 500},
        mode="A",
        t0="2025-06-13",
        t1="2026-06-13",
        universe=("SIM",),
    )
    art = empty_artifact(inputs)
    assert art.schema_version == SCHEMA_VERSION
    assert art.input_hash == input_hash(inputs)
    assert art.honesty_label == "hindsight"
    assert art.daily_curve == ()

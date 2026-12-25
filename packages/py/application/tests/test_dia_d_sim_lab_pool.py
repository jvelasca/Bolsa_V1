"""Mode B LAB pool — research_trials top-K builder (Workstream A)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_application.dia_d_sim_lab_pool import (
    DEFAULT_LAB_POOL_TOP_K,
    HARD_MAX_LAB_POOL_TOP_K,
    LAB_POOL_SOURCE_CLIENT,
    LAB_POOL_SOURCE_EXECUTABLES_FALLBACK,
    LAB_POOL_SOURCE_RESEARCH_TRIALS,
    build_sim_lab_pool_from_research_trials,
    clamp_lab_pool_top_k,
    lab_candidates_to_payload,
    max_lab_pool_cardinality_per_symbol,
    parse_lab_candidates_payload,
    trial_to_sim_lab_candidate,
)
from bolsa_application.dia_d_sim_runs import (
    execute_sim_walk_pack,
    normalize_sim_run_payload,
    resolve_mode_b_lab_pool,
)


def _trial(
    *,
    trial_id: str,
    instrument_id: str = "AAA",
    fast: int = 5,
    slow: int = 20,
    is_score: float | None = 1.0,
    fail_code: str | None = None,
    preset_key: str = "sma_crossover",
    bad_params: bool = False,
) -> SimpleNamespace:
    if bad_params:
        params: dict[str, Any] = {"fastPeriod": fast}  # missing slow → fail-closed
    else:
        params = {"fastPeriod": fast, "slowPeriod": slow}
    return SimpleNamespace(
        id=trial_id,
        instrument_id=instrument_id,
        params=params,
        preset_key=preset_key,
        strategy_name=None,
        strategy_definition_id=f"def-{trial_id}",
        is_score=is_score,
        fail_code=fail_code,
    )


def test_clamp_lab_pool_top_k() -> None:
    assert clamp_lab_pool_top_k(None) == DEFAULT_LAB_POOL_TOP_K
    assert clamp_lab_pool_top_k(3) == 3
    assert clamp_lab_pool_top_k(0) == 1
    assert clamp_lab_pool_top_k(99) == HARD_MAX_LAB_POOL_TOP_K
    assert clamp_lab_pool_top_k("nope") == DEFAULT_LAB_POOL_TOP_K


def test_build_pool_n_gt_1_and_top_k_cap() -> None:
    trials = [
        _trial(trial_id="t1", fast=3, slow=10, is_score=0.5),
        _trial(trial_id="t2", fast=4, slow=12, is_score=2.0),
        _trial(trial_id="t3", fast=5, slow=15, is_score=1.5),
        _trial(trial_id="t4", fast=6, slow=18, is_score=0.1),
    ]

    seen_sort: list[str] = []

    def list_trials(
        instrument_id: str, *, date_to: str, limit: int, sort: str = "is_score"
    ) -> list[Any]:
        del instrument_id, date_to
        seen_sort.append(sort)
        return list(trials)[:limit]

    built = build_sim_lab_pool_from_research_trials(
        ["AAA"],
        list_trials_for_symbol=list_trials,
        date_to="2026-01-15",
        top_k=2,
    )
    assert seen_sort == ["is_score"]
    assert built.source == LAB_POOL_SOURCE_RESEARCH_TRIALS
    assert built.top_k == 2
    assert built.max_per_symbol == 2
    assert len(built.candidates) == 2
    # Ranked by is_score desc → t2 then t3.
    ids = [c.binding.strategy_definition_id for c in built.candidates]
    assert ids == ["def-t2", "def-t3"]
    assert all(c.score is None for c in built.candidates)


def test_build_pool_skips_bad_and_failed_trials() -> None:
    trials = [
        _trial(trial_id="ok", is_score=1.0),
        _trial(trial_id="bad", bad_params=True, is_score=9.0),
        _trial(trial_id="fail", fail_code="gate", is_score=8.0),
        _trial(trial_id="ok2", fast=7, slow=21, is_score=0.5),
    ]

    def list_trials(
        instrument_id: str, *, date_to: str, limit: int, sort: str = "is_score"
    ) -> list[Any]:
        del instrument_id, date_to, limit, sort
        return trials

    built = build_sim_lab_pool_from_research_trials(
        ["AAA"],
        list_trials_for_symbol=list_trials,
        date_to="2026-01-15",
        top_k=5,
    )
    assert built.skipped >= 2
    ids = {c.binding.strategy_definition_id for c in built.candidates}
    assert ids == {"def-ok", "def-ok2"}
    assert built.max_per_symbol == 2


def test_trial_with_nested_definition_fallback() -> None:
    trial = SimpleNamespace(
        id="nested",
        instrument_id="BBB",
        params={
            "definition": {
                "presetKey": "sma_crossover",
                "indicatorSpecs": [],
                "entries": {"operator": "all", "rules": []},
                "exits": {"operator": "all", "rules": []},
            }
        },
        preset_key="unknown_family_xyz",
        strategy_name=None,
        strategy_definition_id="def-nested",
        is_score=1.0,
        fail_code=None,
    )
    cand = trial_to_sim_lab_candidate(trial)
    assert cand is not None
    assert cand.symbol == "BBB"
    assert cand.binding.strategy_definition_id == "def-nested"


def test_parse_and_roundtrip_payload() -> None:
    payload = [
        {
            "symbol": "aaa",
            "executable": {"id": "e1", "presetKey": "sma_crossover"},
            "strategyDefinitionId": "e1",
            "edge": 0.4,
        },
        {
            "symbol": "AAA",
            "executable": {"id": "e2", "presetKey": "rsi_mean_reversion"},
            "strategyDefinitionId": "e2",
        },
        {"symbol": "ZZZ", "executable": {"id": "out"}},  # outside universe
        {"symbol": "AAA"},  # missing executable → skip
    ]
    parsed = parse_lab_candidates_payload(payload, universe=["AAA"])
    assert len(parsed) == 2
    assert max_lab_pool_cardinality_per_symbol(parsed) == 2
    rows = lab_candidates_to_payload(parsed)
    again = parse_lab_candidates_payload(rows, universe=["AAA"])
    assert len(again) == 2


def test_normalize_lab_pool_top_k_and_candidates() -> None:
    out = normalize_sim_run_payload(
        {
            "mode": "B",
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "labPoolTopK": 7,
            "labCandidates": [
                {
                    "symbol": "AAA",
                    "executable": {"id": "a", "presetKey": "sma_crossover"},
                    "strategyDefinitionId": "a",
                },
                {
                    "symbol": "AAA",
                    "executable": {"id": "b", "presetKey": "sma_crossover"},
                    "strategyDefinitionId": "b",
                },
            ],
        }
    )
    assert out["labPoolTopK"] == 7
    assert out["labPoolSource"] == LAB_POOL_SOURCE_CLIENT
    assert len(out["labCandidates"]) == 2

    capped = normalize_sim_run_payload(
        {
            "mode": "B",
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "universe": ["AAA"],
            "labPoolTopK": 99,
        }
    )
    assert capped["labPoolTopK"] == HARD_MAX_LAB_POOL_TOP_K


def test_normalize_rejects_forged_research_trials_lab_pool_source() -> None:
    with pytest.raises(ValueError, match="labPoolSource"):
        normalize_sim_run_payload(
            {
                "mode": "B",
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "universe": ["AAA"],
                "policy": {"enabled": True},
                "labCandidates": [
                    {
                        "symbol": "AAA",
                        "executable": {"id": "a", "presetKey": "sma_crossover"},
                    }
                ],
                "labPoolSource": LAB_POOL_SOURCE_RESEARCH_TRIALS,
            }
        )


def test_normalize_rejects_bare_forged_lab_pool_source() -> None:
    with pytest.raises(ValueError, match="labPoolSource"):
        normalize_sim_run_payload(
            {
                "mode": "B",
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "universe": ["AAA"],
                "labPoolSource": LAB_POOL_SOURCE_RESEARCH_TRIALS,
            }
        )


def test_normalize_execution_research_trials_preserves_source() -> None:
    out = normalize_sim_run_payload(
        {
            "mode": "B",
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "universe": ["AAA"],
            "policy": {"enabled": True},
            "labCandidates": [
                {
                    "symbol": "AAA",
                    "executable": {"id": "a", "presetKey": "sma_crossover"},
                }
            ],
            "labPoolSource": LAB_POOL_SOURCE_RESEARCH_TRIALS,
        },
        execution_lab_pool_source=LAB_POOL_SOURCE_RESEARCH_TRIALS,
    )
    assert out["labPoolSource"] == LAB_POOL_SOURCE_RESEARCH_TRIALS


def _binding_context(symbol: str, as_of: str) -> dict[str, dict[str, Any]]:
    return {
        symbol: {
            "sector": "technology",
            "sectorAsOf": as_of,
            "sectorSource": "instrument_sector_observations",
            "liquidityNotional": 1_000_000.0,
            "liquidityAsOf": as_of,
            "liquidityBasis": "ohlcv_adv20_close_times_volume",
            "liquiditySessions": 20,
            "currency": "USD",
            "liquidityCurrency": "USD",
        }
    }


def test_resolve_mode_b_lab_pool_fallback_singleton() -> None:
    pool, source, top_k = resolve_mode_b_lab_pool(
        {"labPoolTopK": 5},
        executables={"AAA": {"id": "only", "presetKey": "sma_crossover"}},
        universe=["AAA"],
        binding_context=_binding_context("AAA", "2026-01-01"),
        as_of="2026-01-01",
    )
    assert source == LAB_POOL_SOURCE_EXECUTABLES_FALLBACK
    assert top_k == 5
    assert len(pool) == 1
    assert max_lab_pool_cardinality_per_symbol(pool) == 1


def _bar(day: str, *, close: float = 100.0) -> dict[str, Any]:
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 1.0,
    }


def _policy() -> dict[str, Any]:
    return {
        "enabled": True,
        "buyNotionalMin": 10,
        "buyNotionalMax": 100_000,
        "maxRiskPerTradePct": 5.0,
        "maxPositionPct": 50,
        "maxSingleNamePct": 50,
        "maxSectorExposurePct": 100,
        "maxOpenPositions": 10,
        "minNamesTarget": 1,
        "riskBudgetPct": 6.0,
    }


def _sma_executable(fast: int, slow: int, *, def_id: str) -> dict[str, Any]:
    fast_spec = {"definitionId": "sma", "parameters": {"period": fast}}
    slow_spec = {"definitionId": "sma", "parameters": {"period": slow}}
    return {
        "id": def_id,
        "version": 1,
        "presetKey": "sma_crossover",
        "indicatorSpecs": [fast_spec, slow_spec],
        "entries": {
            "operator": "all",
            "rules": [
                {
                    "type": "indicator_cross",
                    "leftSpec": fast_spec,
                    "rightSpec": slow_spec,
                    "direction": "bullish",
                    "signalKind": "entry_long",
                }
            ],
        },
        "exits": {
            "operator": "all",
            "rules": [
                {
                    "type": "indicator_cross",
                    "leftSpec": fast_spec,
                    "rightSpec": slow_spec,
                    "direction": "bearish",
                    "signalKind": "exit",
                }
            ],
        },
    }


def test_execute_pack_multi_candidates_honesty_and_selection() -> None:
    """Pack with N>1 labCandidates stamps multi-pool honesty (≠ singleton)."""
    import math
    from datetime import date, timedelta

    day0 = date.fromisoformat("2026-01-01")
    bars: list[dict[str, Any]] = []
    for i in range(40):
        price = 100.0 + 15.0 * math.sin(i / 8.0) + i * 0.15
        day = (day0 + timedelta(days=i)).isoformat()
        bars.append(_bar(day, close=price))

    candidates = [
        {
            "symbol": "SIM",
            "executable": _sma_executable(2, 5, def_id="w-high"),
            "strategyDefinitionId": "w-high",
            "edge": 0.1,
        },
        {
            "symbol": "SIM",
            "executable": _sma_executable(3, 8, def_id="w-low"),
            "strategyDefinitionId": "w-low",
            "edge": 0.99,
        },
    ]
    result = execute_sim_walk_pack(
        {
            "mode": "B",
            "t0": bars[10]["timestamp"][:10],
            "t1": bars[25]["timestamp"][:10],
            "universe": ["SIM"],
            "policy": _policy(),
            "barsBySymbol": {"SIM": bars},
            "bindingContext": _binding_context("SIM", bars[10]["timestamp"][:10]),
            "executables": {"SIM": _sma_executable(2, 5, def_id="seed")},
            "labCandidates": candidates,
            "labPoolTopK": 5,
            "maxTradingDays": 20,
        },
        account_id="acc-multi",
        allow_legacy_calendar=True,
    )
    notes = " ".join(str(n) for n in result["notes"])
    assert result["honestyLabel"] == "walk-forward"
    assert result["labPoolSource"] == LAB_POOL_SOURCE_CLIENT
    assert "multi-candidate LAB PIT pool" in notes
    assert LAB_POOL_SOURCE_CLIENT in notes
    assert LAB_POOL_SOURCE_RESEARCH_TRIALS not in notes
    assert "≠ CPCV" in notes
    assert "fixed at t0" in notes
    assert "selection bias" in notes
    assert "singleton" not in notes


def test_execute_pack_multi_candidates_cannot_forge_research_trials_source() -> None:
    """Hermetic execute without trusted kwarg cannot claim research_trials_top_k."""
    import math
    from datetime import date, timedelta

    day0 = date.fromisoformat("2026-01-01")
    bars: list[dict[str, Any]] = []
    for i in range(40):
        price = 100.0 + 15.0 * math.sin(i / 8.0) + i * 0.15
        day = (day0 + timedelta(days=i)).isoformat()
        bars.append(_bar(day, close=price))

    candidates = [
        {
            "symbol": "SIM",
            "executable": _sma_executable(2, 5, def_id="w-high"),
            "strategyDefinitionId": "w-high",
            "edge": 0.1,
        },
        {
            "symbol": "SIM",
            "executable": _sma_executable(3, 8, def_id="w-low"),
            "strategyDefinitionId": "w-low",
            "edge": 0.99,
        },
    ]
    # Forged claim must be rejected at normalize inside execute (no trusted kwarg).
    with pytest.raises(ValueError, match="labPoolSource"):
        execute_sim_walk_pack(
            {
                "mode": "B",
                "t0": bars[10]["timestamp"][:10],
                "t1": bars[25]["timestamp"][:10],
                "universe": ["SIM"],
                "policy": _policy(),
                "barsBySymbol": {"SIM": bars},
                "bindingContext": _binding_context("SIM", bars[10]["timestamp"][:10]),
                "executables": {"SIM": _sma_executable(2, 5, def_id="seed")},
                "labCandidates": candidates,
                "labPoolSource": LAB_POOL_SOURCE_RESEARCH_TRIALS,
                "labPoolTopK": 5,
                "maxTradingDays": 20,
            },
            account_id="acc-forge",
        )


def test_execute_pack_fallback_singleton_honesty() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 16)]
    bars = {"SIM": [_bar(day, close=100.0 + i) for i, day in enumerate(days)]}
    result = execute_sim_walk_pack(
        {
            "mode": "B",
            "t0": days[0],
            "t1": days[-1],
            "universe": ["SIM"],
            "policy": _policy(),
            "barsBySymbol": bars,
            "bindingContext": _binding_context("SIM", days[0]),
            "preset": "sma_crossover",
            "maxTradingDays": 20,
        },
        account_id="acc-single",
        allow_legacy_calendar=True,
    )
    notes = " ".join(str(n) for n in result["notes"])
    assert "singleton" in notes or "eligibility filter" in notes
    assert LAB_POOL_SOURCE_EXECUTABLES_FALLBACK in notes or "executables_fallback" in notes
    assert result["labPoolSource"] == LAB_POOL_SOURCE_EXECUTABLES_FALLBACK
    assert result.get("labPoolMaxPerSymbol") == 1


def test_mode_b_candidates_and_weekly_rebind_keep_frozen_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import math
    from datetime import date, timedelta

    from bolsa_application.dia_d_sim_signal_provider import (
        RebindingExecutableSimSignalProvider,
    )

    day0 = date.fromisoformat("2026-01-01")
    bars: list[dict[str, Any]] = []
    for i in range(80):
        price = 100.0 + 15.0 * math.sin(i / 8.0) + i * 0.15
        day = (day0 + timedelta(days=i)).isoformat()
        bars.append(
            {
                "timestamp": f"{day}T00:00:00Z",
                "open": price,
                "high": price * 1.01,
                "low": price * 0.99,
                "close": price,
                "volume": 1_000.0,
            }
        )
    t0 = bars[10]["timestamp"][:10]
    candidates = [
        {
            "symbol": "SIM",
            "executable": _sma_executable(2, 5, def_id="ctx-high"),
            "strategyDefinitionId": "ctx-high",
            "edge": 0.1,
        },
        {
            "symbol": "SIM",
            "executable": _sma_executable(3, 8, def_id="ctx-low"),
            "strategyDefinitionId": "ctx-low",
            "edge": 0.99,
        },
    ]
    rebound: list[dict[str, Any]] = []
    original_rebind = RebindingExecutableSimSignalProvider.rebind

    def _record_rebind(
        self: RebindingExecutableSimSignalProvider,
        bindings: Any,
    ) -> None:
        rebound.append(dict(bindings))
        original_rebind(self, bindings)

    monkeypatch.setattr(RebindingExecutableSimSignalProvider, "rebind", _record_rebind)
    result = execute_sim_walk_pack(
        {
            "mode": "B",
            "t0": t0,
            "t1": bars[70]["timestamp"][:10],
            "universe": ["SIM"],
            "policy": _policy(),
            "barsBySymbol": {"SIM": bars},
            "bindingContext": _binding_context("SIM", t0),
            "executables": {"SIM": _sma_executable(2, 5, def_id="seed")},
            "labCandidates": candidates,
            "labPoolTopK": 5,
            "maxTradingDays": 200,
        },
        account_id="acc-ctx-b",
        allow_legacy_calendar=True,
    )
    assert rebound
    for snapshot in rebound:
        binding = snapshot["SIM"]
        assert binding.sector == "technology"
        assert binding.liquidity_notional == pytest.approx(1_000_000.0)
        assert binding.sector_as_of == t0
        assert binding.sector_source == "instrument_sector_observations"
        assert binding.liquidity_as_of == t0
        assert binding.liquidity_basis == "ohlcv_adv20_close_times_volume"
        assert binding.liquidity_sessions == 20
    assert result["bindingContext"]["SIM"]["sector"] == "technology"
    assert result["bindingContext"]["SIM"]["liquidityNotional"] == 1_000_000.0

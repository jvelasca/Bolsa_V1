"""S5.1 — productor headless de scores SimLabCandidate sobre barras PIT."""

from __future__ import annotations

import math
from typing import Any

import pytest

from bolsa_application.auto_v2_entry import V2Signal, build_worker_snapshot
from bolsa_application.dia_d_sim_lab_reselect import (
    RESELECTOR_ID_SCORE_ON_PIT,
    ScoreOnPitBarsReselector,
    SimLabCandidate,
)
from bolsa_application.dia_d_sim_lab_score import (
    LAB_SCORE_CPCV_GROUPS,
    LAB_SCORE_METHOD,
    SELECTION_K_PENALTY_ALPHA,
    apply_selection_k_penalty,
    build_sim_lab_candidates_scored_on_pit_bars,
    clear_lab_score_cache,
    lab_score_digest_fields,
    score_sim_lab_candidates_on_pit_bars,
    trial_score_cpcv_v1,
)
from bolsa_application.dia_d_sim_signal_provider import FrozenExecutableBinding
from bolsa_application.dia_d_sim_walk import make_sim_run_inputs, run_mode_b

# Helpers alineados con test_dia_d_sim_mode_b_s51 (copiados mínimos para no acoplar ediciones).


@pytest.fixture(autouse=True)
def _clear_lab_score_cache() -> None:
    clear_lab_score_cache()
    yield
    clear_lab_score_cache()


def _bar(
    day: str,
    *,
    close: float = 100.0,
    open_: float | None = None,
    low: float | None = None,
    high: float | None = None,
) -> dict[str, float | str]:
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": open_ if open_ is not None else close,
        "high": high if high is not None else close,
        "low": low if low is not None else close,
        "close": close,
        "volume": 1_000.0,
    }


def _policy(**extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "enabled": True,
        "buyNotionalMin": 10,
        "buyNotionalMax": 100_000,
        "maxRiskPerTradePct": 1.0,
        "maxPositionPct": 50,
        "maxSingleNamePct": 50,
        "maxSectorExposurePct": 100,
        "maxOpenPositions": 10,
        "minNamesTarget": 1,
        "riskBudgetPct": 6.0,
        "feedbackMode": "governed",
    }
    payload.update(extra)
    return payload


def _sma_executable(
    fast: int,
    slow: int,
    *,
    def_id: str = "st-sma",
) -> dict[str, Any]:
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


def _binding(
    *,
    executable: dict[str, Any] | None = None,
    edge: float = 0.5,
    def_id: str = "st-sma",
) -> FrozenExecutableBinding:
    exe = executable if executable is not None else _sma_executable(2, 5, def_id=def_id)
    return FrozenExecutableBinding(
        executable=exe,
        strategy_definition_id=def_id,
        strategy_version="1",
        strategy_preset_key=str(exe.get("presetKey") or "fixture"),
        sector="tech",
        liquidity_notional=1_000_000.0,
        edge=edge,
    )


def _cycle_bars(*, n: int = 80, start: str = "2026-01-01") -> list[dict[str, float | str]]:
    """Serie con ciclo + drift (dispara cruces SMA cortos)."""
    from datetime import date, timedelta

    day0 = date.fromisoformat(start)
    bars: list[dict[str, float | str]] = []
    for i in range(n):
        price = 100.0 + 15.0 * math.sin(i / 8.0) + i * 0.15
        day = (day0 + timedelta(days=i)).isoformat()
        bars.append(
            _bar(
                day,
                close=price,
                open_=price,
                high=price * 1.01,
                low=price * 0.99,
            )
        )
    return bars


def _snap(**kwargs: Any) -> Any:
    open_pos = kwargs.get("open_positions") or {}
    kwargs.setdefault("sectors", {str(sym): "tech" for sym in open_pos})
    return build_worker_snapshot(**kwargs)


class _QuietProvider:
    """Provider Mode B con rebind pero sin señales (solo honesty / digest)."""

    def __init__(self) -> None:
        self.bindings: dict[str, FrozenExecutableBinding] = {
            "SIM": _binding(def_id="seed", edge=0.1)
        }

    def rebind(self, bindings: Any) -> None:
        self.bindings = {
            str(k).strip().upper(): v for k, v in dict(bindings or {}).items()
        }

    def signals_for_day(
        self,
        day: str,
        *,
        bars_by_symbol: dict[str, list[Any]],
        universe: tuple[str, ...],
        next_day: str | None,
    ) -> list[V2Signal]:
        del day, bars_by_symbol, universe, next_day
        return []


def test_apply_selection_k_penalty_math() -> None:
    """score - alpha * log(max(k, 1)); finite-safe; k<=1 is no-op vs log(1)=0."""
    assert apply_selection_k_penalty(1.0, 1) == 1.0
    assert apply_selection_k_penalty(1.0, 0) == 1.0
    expected = 2.5 - SELECTION_K_PENALTY_ALPHA * math.log(5)
    assert apply_selection_k_penalty(2.5, 5) == expected
    assert apply_selection_k_penalty(2.5, 5, alpha=0.5) == 2.5 - 0.5 * math.log(5)
    assert math.isnan(apply_selection_k_penalty(float("nan"), 3))
    assert math.isinf(apply_selection_k_penalty(float("inf"), 3))


def test_pool_k_penalty_reduces_successful_scores() -> None:
    """pool_k>1 aplica K penalty a scores finitos; pool_k None/1 deja raw score."""
    clear_lab_score_cache()
    bars = _cycle_bars(n=70, start="2026-01-01")
    as_of = str(bars[-1]["timestamp"])[:10]
    pool = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(executable=_sma_executable(2, 5, def_id="w1"), def_id="w1"),
            score=None,
        ),
    )
    raw = score_sim_lab_candidates_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": bars},
        as_of=as_of,
    )
    clear_lab_score_cache()
    penalized = score_sim_lab_candidates_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": bars},
        as_of=as_of,
        pool_k=5,
    )
    clear_lab_score_cache()
    singleton = score_sim_lab_candidates_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": bars},
        as_of=as_of,
        pool_k=1,
    )
    assert raw.candidates[0].score is not None
    assert penalized.candidates[0].score is not None
    assert singleton.candidates[0].score is not None
    assert float(penalized.candidates[0].score) < float(raw.candidates[0].score)
    assert float(penalized.candidates[0].score) == apply_selection_k_penalty(
        float(raw.candidates[0].score), 5
    )
    assert float(singleton.candidates[0].score) == float(raw.candidates[0].score)

    digest = lab_score_digest_fields(initial_cash=10_000.0)
    assert digest["labScoreMethod"] == LAB_SCORE_METHOD
    assert digest["labScoreMethod"] == "trial_score_cpcv_v1"
    assert digest["labScoreCpcvGroups"] == LAB_SCORE_CPCV_GROUPS
    assert digest["selectionKPenaltyAlpha"] == SELECTION_K_PENALTY_ALPHA


def test_lab_score_digest_method_lock() -> None:
    """Digest locks CPCV method id + groups (reproducibility / hash_extra)."""
    digest = lab_score_digest_fields(initial_cash=10_000.0)
    assert digest["labScoreMethod"] == "trial_score_cpcv_v1"
    assert digest["labScoreCpcvGroups"] == 4
    assert digest["labScoreHoldoutOosPct"] == 0.25
    assert LAB_SCORE_METHOD == "trial_score_cpcv_v1"


def _prepared_bars(
    bars: list[dict[str, float | str]],
) -> list[Any]:
    from bolsa_analytics.backtest import BacktestBarInput

    return [
        BacktestBarInput(
            timestamp=str(b["timestamp"]),
            close=float(b["close"]),
            open=float(b["open"]),
            high=float(b["high"]),
            low=float(b["low"]),
            volume=float(b["volume"]),
        )
        for b in bars
    ]


def test_cpcv_score_when_enough_bars() -> None:
    """Con barras suficientes, el productor usa mean OOS CPCV (no solo holdout)."""
    from bolsa_analytics.backtest import REFERENCE_COSTS
    from bolsa_analytics.optimize.cpcv import (
        aggregate_cpcv_metrics,
        split_cpcv_paths,
    )
    from bolsa_analytics.optimize.rules_grid import _simulate_rules_strategy

    bars = _cycle_bars(n=160, start="2026-01-01")
    as_of = str(bars[-1]["timestamp"])[:10]
    exe = _sma_executable(2, 5, def_id="cpcv-ok")
    prepared = _prepared_bars(bars)
    paths = split_cpcv_paths(prepared, LAB_SCORE_CPCV_GROUPS)
    assert len(paths) >= 1
    oos_scores: list[float] = []
    for path in paths:
        metrics = _simulate_rules_strategy(
            list(path.test_bars),
            exe,
            initial_cash=10_000.0,
            costs=REFERENCE_COSTS,
        )
        oos_scores.append(float(metrics["score"]))
    expected = float(
        aggregate_cpcv_metrics(is_scores=[], oos_scores=oos_scores)["meanOosScore"]
    )
    direct = trial_score_cpcv_v1(prepared, exe, initial_cash=10_000.0)
    assert direct is not None
    assert direct == expected

    pool = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(executable=exe, def_id="cpcv-ok"),
            score=None,
        ),
    )
    batch = score_sim_lab_candidates_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": bars},
        as_of=as_of,
    )
    assert batch.candidates[0].score is not None
    assert float(batch.candidates[0].score) == expected


def test_cpcv_fallback_holdout_when_bars_insufficient() -> None:
    """Barras insuficientes para CPCV → holdout OOS; CPCV directo retorna None.

    ~100 bars: holdout 25% ok (≥50 IS / ≥30 OOS); CPCV groups=4 still fail-closed.
    """
    from bolsa_analytics.backtest import REFERENCE_COSTS
    from bolsa_analytics.optimize.holdout import split_holdout_bars
    from bolsa_analytics.optimize.rules_grid import _simulate_rules_strategy
    from bolsa_application.dia_d_sim_lab_score import LAB_SCORE_HOLDOUT_OOS_PCT

    bars = _cycle_bars(n=100, start="2026-01-01")
    as_of = str(bars[-1]["timestamp"])[:10]
    exe = _sma_executable(2, 5, def_id="fb-holdout")
    prepared = _prepared_bars(bars)
    assert trial_score_cpcv_v1(prepared, exe) is None

    split = split_holdout_bars(prepared, LAB_SCORE_HOLDOUT_OOS_PCT)
    assert split is not None and split.oos_bars
    expected = float(
        _simulate_rules_strategy(
            list(split.oos_bars),
            exe,
            initial_cash=10_000.0,
            costs=REFERENCE_COSTS,
        )["score"]
    )
    pool = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(executable=exe, def_id="fb-holdout"),
            score=None,
        ),
    )
    batch = score_sim_lab_candidates_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": bars},
        as_of=as_of,
    )
    assert batch.candidates[0].score is not None
    assert float(batch.candidates[0].score) == expected


def test_cpcv_pool_k_penalty_still_applies() -> None:
    """K penalty se aplica AFTER el score CPCV cuando pool_k>1."""
    bars = _cycle_bars(n=160, start="2026-01-01")
    as_of = str(bars[-1]["timestamp"])[:10]
    pool = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(
                executable=_sma_executable(2, 5, def_id="k-cpcv"), def_id="k-cpcv"
            ),
            score=None,
        ),
    )
    clear_lab_score_cache()
    raw = score_sim_lab_candidates_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": bars},
        as_of=as_of,
    )
    clear_lab_score_cache()
    penalized = score_sim_lab_candidates_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": bars},
        as_of=as_of,
        pool_k=5,
    )
    assert raw.candidates[0].score is not None
    assert penalized.candidates[0].score is not None
    assert float(penalized.candidates[0].score) == apply_selection_k_penalty(
        float(raw.candidates[0].score), 5
    )


def test_pit_clamp_future_bars_do_not_affect_score() -> None:
    """Mismo pasado → mismo score; futuro que cambiaría el outcome no debe filtrarse."""
    past = _cycle_bars(n=60, start="2026-01-01")
    as_of = past[-1]["timestamp"][:10]
    # Futuro: dump fuerte; si se filtrara, el score del SMA corto cambiaría.
    future = [
        _bar("2026-06-01", close=1.0),
        _bar("2026-06-02", close=1.0),
        _bar("2026-06-03", close=1.0),
        _bar("2026-06-04", close=1.0),
        _bar("2026-06-05", close=1.0),
    ]
    pool = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(executable=_sma_executable(2, 5, def_id="w1"), def_id="w1"),
            score=None,
        ),
    )
    scored_past = build_sim_lab_candidates_scored_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": past},
        as_of=as_of,
    )
    scored_leaky = build_sim_lab_candidates_scored_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": past + future},
        as_of=as_of,
    )
    assert scored_past[0].score is not None
    assert scored_leaky[0].score is not None
    assert scored_past[0].score == scored_leaky[0].score

    # Control: sin clamp (as_of futuro) el score diverge → el futuro sí importa.
    scored_with_future = build_sim_lab_candidates_scored_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": past + future},
        as_of="2026-06-05",
    )
    assert scored_with_future[0].score is not None
    assert scored_with_future[0].score != scored_past[0].score


def test_higher_trial_score_wins_in_reselector() -> None:
    """Candidato con mayor score de simulación gana en ScoreOnPitBarsReselector."""
    bars = _cycle_bars(n=80, start="2026-01-01")
    as_of = str(bars[-1]["timestamp"])[:10]
    # SMA 2/5 suele operar más / mejor en ciclo corto que 20/40 (lento, pocas ops).
    pool = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(
                executable=_sma_executable(20, 40, def_id="slow"),
                edge=0.99,
                def_id="slow",
            ),
            score=None,
        ),
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(
                executable=_sma_executable(2, 5, def_id="fast"),
                edge=0.01,
                def_id="fast",
            ),
            score=None,
        ),
    )
    scored = build_sim_lab_candidates_scored_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": bars},
        as_of=as_of,
    )
    by_id = {c.binding.strategy_definition_id: c for c in scored}
    assert by_id["fast"].score is not None
    # slow puede fallar (pocas ops) o scorear peor; ranking solo por score (no edge).
    if by_id["slow"].score is not None:
        assert float(by_id["fast"].score) != float(by_id["slow"].score)

    selected = ScoreOnPitBarsReselector().reselect(
        day=as_of,
        bars_by_symbol={"SIM": bars},
        universe=("SIM",),
        candidates=scored,
    )
    assert "SIM" in selected
    winner = selected["SIM"]
    eligible = [c for c in scored if c.score is not None]
    best = max(eligible, key=lambda c: float(c.score or 0.0))
    assert winner.strategy_definition_id == best.binding.strategy_definition_id
    # Edge alto del slow no debe ganar si su score es peor/None.
    if by_id["slow"].score is None or float(by_id["fast"].score) > float(
        by_id["slow"].score
    ):
        assert winner.strategy_definition_id == "fast"
        assert float(winner.edge) < float(by_id["slow"].binding.edge)


def test_simulation_failure_yields_none_score() -> None:
    """Barras insuficientes / definición rota → score=None (fail-closed)."""
    few = [_bar("2026-01-01", close=100.0), _bar("2026-01-02", close=101.0)]
    pool = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(executable=_sma_executable(2, 5, def_id="ok"), def_id="ok"),
            score=99.0,  # se sobrescribe
            min_close=50.0,
        ),
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(
                executable={"id": "broken", "presetKey": "x", "indicatorSpecs": []},
                def_id="broken",
                edge=0.9,
            ),
            score=1.0,
        ),
        SimLabCandidate(
            symbol="MISSING",
            binding=_binding(def_id="no-bars"),
            score=1.0,
        ),
    )
    scored = build_sim_lab_candidates_scored_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": few},
        as_of="2026-01-02",
    )
    assert all(c.score is None for c in scored)
    assert scored[0].min_close == 50.0
    assert scored[0].binding.strategy_definition_id == "ok"


def test_binding_edge_does_not_determine_score() -> None:
    """Mismo executable → mismo score pese a edges opuestos; edge ≠ score."""
    bars = _cycle_bars(n=70, start="2026-01-01")
    as_of = str(bars[-1]["timestamp"])[:10]
    exe = _sma_executable(2, 5, def_id="same")
    pool = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(executable=exe, edge=0.99, def_id="high-edge"),
            score=None,
        ),
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(executable=dict(exe), edge=0.01, def_id="low-edge"),
            score=None,
        ),
    )
    scored = build_sim_lab_candidates_scored_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": bars},
        as_of=as_of,
    )
    assert scored[0].score is not None
    assert scored[0].score == scored[1].score
    assert scored[0].binding.edge != scored[1].binding.edge

    # Estrategia distinta: edge alto / score bajo vs edge bajo / score alto.
    mixed = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(
                executable=_sma_executable(25, 50, def_id="bad-high-edge"),
                edge=0.99,
                def_id="bad-high-edge",
            ),
            score=None,
        ),
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(
                executable=_sma_executable(2, 5, def_id="good-low-edge"),
                edge=0.05,
                def_id="good-low-edge",
            ),
            score=None,
        ),
    )
    mixed_scored = build_sim_lab_candidates_scored_on_pit_bars(
        mixed,
        bars_by_symbol={"SIM": bars},
        as_of=as_of,
    )
    by_id = {c.binding.strategy_definition_id: c for c in mixed_scored}
    good = by_id["good-low-edge"]
    bad = by_id["bad-high-edge"]
    assert good.score is not None
    assert bad.score is None or float(good.score) > float(bad.score)
    assert float(good.binding.edge) < float(bad.binding.edge)


def test_integration_unscored_pool_into_run_mode_b() -> None:
    """Pool sin score → builder → run_mode_b; honesty menciona method CPCV / reselector id."""
    bars = _cycle_bars(n=80, start="2026-01-01")
    as_of = str(bars[-1]["timestamp"])[:10]
    pool = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(
                executable=_sma_executable(2, 5, def_id="w1"),
                edge=0.2,
                def_id="w1",
            ),
            score=None,
            min_close=50.0,
        ),
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(
                executable=_sma_executable(3, 8, def_id="w2"),
                edge=0.9,
                def_id="w2",
            ),
            score=None,
            min_close=50.0,
        ),
    )
    scored = build_sim_lab_candidates_scored_on_pit_bars(
        pool,
        bars_by_symbol={"SIM": bars},
        as_of=as_of,
    )
    assert any(c.score is not None for c in scored)

    # Walk corto mid-series (Mode B); scores ya materializados sobre PIT completo.
    walk_days = [str(b["timestamp"])[:10] for b in bars[20:35]]
    walk_bars = {"SIM": [b for b in bars if str(b["timestamp"])[:10] <= walk_days[-1]]}
    inputs = make_sim_run_inputs(
        policy=_policy(),
        mode="B",
        t0=walk_days[0],
        t1=walk_days[-1],
        universe=["SIM"],
        seed=3,
    )
    artifact = run_mode_b(
        inputs,
        bars_by_symbol=walk_bars,
        signal_provider=_QuietProvider(),
        lab_candidates=scored,
        build_snapshot=_snap,
        regime="BULL_TREND",
        closed_loop_feedback=False,
            allow_legacy_calendar=True,
)
    notes = " ".join(artifact.notes)
    assert artifact.honesty_label == "walk-forward"
    assert LAB_SCORE_METHOD in notes
    assert "≠ full LAB CPCV" in notes or "≠ CPCV" in notes
    assert RESELECTOR_ID_SCORE_ON_PIT in notes or "score-on-pit-bars-v2" in notes

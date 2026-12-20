"""S5.1 — Modo B LAB PIT + feedback cerrado mid-walk."""

from __future__ import annotations

from typing import Any

from bolsa_application.auto_v2_entry import V2Signal, build_worker_snapshot
from bolsa_application.dia_d_sim_lab_reselect import (
    RESELECTOR_ID_SCORE_ON_PIT,
    ScoreOnPitBarsReselector,
    SimLabCandidate,
    apply_weekly_lab_rebind,
    lab_candidates_digest,
)
from bolsa_application.dia_d_sim_runs import normalize_sim_run_payload
from bolsa_application.dia_d_sim_signal_provider import (
    FrozenExecutableBinding,
    RebindingExecutableSimSignalProvider,
    iso_week_key,
)
from bolsa_application.dia_d_sim_walk import (
    _apply_closed_loop_on_sell,
    make_sim_run_inputs,
    run_mode_a,
    run_mode_b,
)
from bolsa_application.portfolio_auto_feedback import (
    FeedbackAuditLog,
    PortfolioFeedbackState,
    apply_feedback_signal_sync,
    dia_d_verdict_to_signal,
)
from bolsa_application.portfolio_auto_policy import policy_from_dict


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


def _binding(*, edge: float = 0.9, def_id: str = "st-sim") -> FrozenExecutableBinding:
    return FrozenExecutableBinding(
        executable={
            "id": def_id,
            "version": 1,
            "presetKey": "fixture",
        },
        strategy_definition_id=def_id,
        strategy_version="1",
        strategy_preset_key="fixture",
        sector="tech",
        liquidity_notional=1_000_000.0,
        edge=edge,
    )


def _snap(**kwargs: Any) -> Any:
    open_pos = kwargs.get("open_positions") or {}
    kwargs.setdefault("sectors", {str(sym): "tech" for sym in open_pos})
    return build_worker_snapshot(**kwargs)


class _RebindAwareBuyProvider:
    def __init__(self) -> None:
        self.bindings: dict[str, FrozenExecutableBinding] = {
            "SIM": _binding(def_id="w1", edge=0.5)
        }
        self.seen_def_ids: list[str] = []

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
        del next_day
        binding = self.bindings.get("SIM")
        if binding is None or "SIM" not in universe:
            return []
        bars_list = bars_by_symbol.get("SIM") or []
        if not bars_list:
            return []
        def_id = str(binding.strategy_definition_id or "")
        self.seen_def_ids.append(f"{day}:{def_id}")
        close = float(bars_list[-1]["close"])
        return [
            V2Signal(
                "SIM",
                "BUY",
                price=close,
                atr=2.0,
                edge=float(binding.edge),
                sector="tech",
                liquidity_notional=1_000_000.0,
                strategy_definition_id=def_id,
                strategy_version="1",
                strategy_preset_key="fixture",
                signal_id=f"fx-{day}",
                bar_timestamp=str(bars_list[-1]["timestamp"]),
                valid_until="2099-01-01T00:00:00Z",
                execution_price=None,
            )
        ]


class _BuyOnceProvider:
    def __init__(self, *, buy_day: str = "2026-06-01") -> None:
        self.buy_day = buy_day
        self.rebind_calls = 0

    def rebind(self, _bindings: Any) -> None:
        self.rebind_calls += 1

    def signals_for_day(
        self,
        day: str,
        *,
        bars_by_symbol: dict[str, list[Any]],
        universe: tuple[str, ...],
        next_day: str | None,
    ) -> list[V2Signal]:
        del next_day
        if day != self.buy_day or "SIM" not in universe:
            return []
        bars = bars_by_symbol.get("SIM") or []
        if not bars:
            return []
        close = float(bars[-1]["close"])
        return [
            V2Signal(
                "SIM",
                "BUY",
                price=close,
                atr=2.0,
                edge=0.9,
                sector="tech",
                liquidity_notional=1_000_000.0,
                strategy_definition_id="st-sim",
                strategy_version="1",
                strategy_preset_key="fixture",
                signal_id=f"once-{day}",
                bar_timestamp=str(bars[-1]["timestamp"]),
                valid_until="2099-01-01T00:00:00Z",
                execution_price=None,
            )
        ]


def test_score_on_pit_min_close_fail_closed_and_week_flip() -> None:
    """min_close PIT: W1 solo A; W2 close alto → B gana por score (no por edge)."""
    reselector = ScoreOnPitBarsReselector()
    # W1: edge alto pero score bajo; W2: edge bajo pero score alto.
    cand_a = SimLabCandidate(
        symbol="SIM",
        binding=_binding(def_id="w1", edge=0.99),
        score=0.4,
        min_close=50.0,
    )
    cand_b = SimLabCandidate(
        symbol="SIM",
        binding=_binding(def_id="w2", edge=0.1),
        score=0.9,
        min_close=150.0,
    )
    candidates = (cand_a, cand_b)
    provider = RebindingExecutableSimSignalProvider(
        bindings={"SIM": _binding(def_id="seed", edge=0.1)}
    )

    week1, rebound1 = apply_weekly_lab_rebind(
        provider,
        reselector,
        candidates,
        day="2026-01-05",
        last_week_key=None,
        bars_by_symbol={"SIM": [_bar("2026-01-05", close=100.0)]},
        universe=("SIM",),
    )
    assert week1 == "2026-W02"
    assert rebound1 is True
    assert provider.bindings["SIM"].strategy_definition_id == "w1"

    # Misma semana: no rebind.
    week1b, rebound1b = apply_weekly_lab_rebind(
        provider,
        reselector,
        candidates,
        day="2026-01-06",
        last_week_key=week1,
        bars_by_symbol={
            "SIM": [
                _bar("2026-01-05", close=100.0),
                _bar("2026-01-06", close=200.0),
            ]
        },
        universe=("SIM",),
    )
    assert week1b == "2026-W02"
    assert rebound1b is False
    assert provider.bindings["SIM"].strategy_definition_id == "w1"

    week2, rebound2 = apply_weekly_lab_rebind(
        provider,
        reselector,
        candidates,
        day="2026-01-12",
        last_week_key=week1b,
        bars_by_symbol={
            "SIM": [
                _bar("2026-01-05", close=100.0),
                _bar("2026-01-12", close=200.0),
            ]
        },
        universe=("SIM",),
    )
    assert week2 == "2026-W03"
    assert rebound2 is True
    assert provider.bindings["SIM"].strategy_definition_id == "w2"


def test_score_missing_fail_closed_like_min_close() -> None:
    """Sin score explícito → no elegible (fail-closed); edge no rankea."""
    reselector = ScoreOnPitBarsReselector()
    candidates = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(def_id="edge-only", edge=0.99),
            score=None,
            min_close=50.0,
        ),
    )
    provider = RebindingExecutableSimSignalProvider(
        bindings={"SIM": _binding(def_id="seed", edge=0.1)}
    )
    week, rebound = apply_weekly_lab_rebind(
        provider,
        reselector,
        candidates,
        day="2026-01-05",
        last_week_key=None,
        bars_by_symbol={"SIM": [_bar("2026-01-05", close=100.0)]},
        universe=("SIM",),
    )
    assert week == iso_week_key("2026-01-05")
    assert rebound is False
    assert provider.bindings["SIM"].strategy_definition_id == "seed"


def test_lab_lookahead_bars_ignored_by_clamp() -> None:
    """Barras con asOf > D no hacen elegible un min_close futuro."""
    reselector = ScoreOnPitBarsReselector()
    candidates = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(def_id="future-only", edge=0.99),
            score=0.99,
            min_close=500.0,
        ),
    )
    provider = RebindingExecutableSimSignalProvider(
        bindings={"SIM": _binding(def_id="seed", edge=0.1)}
    )
    week, rebound = apply_weekly_lab_rebind(
        provider,
        reselector,
        candidates,
        day="2026-01-05",
        last_week_key=None,
        bars_by_symbol={
            "SIM": [
                _bar("2026-01-05", close=100.0),
                _bar("2026-01-20", close=900.0),  # lookahead
            ]
        },
        universe=("SIM",),
    )
    assert week == iso_week_key("2026-01-05")
    assert rebound is False
    assert provider.bindings["SIM"].strategy_definition_id == "seed"


def test_run_mode_b_lab_rebind_across_weeks() -> None:
    days = [f"2026-01-{d:02d}" for d in range(5, 16)]
    bars = {
        "SIM": [
            _bar(d, close=100.0 if d < "2026-01-12" else 200.0) for d in days
        ]
    }
    candidates = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(def_id="w1", edge=0.99),
            score=0.4,
            min_close=50.0,
        ),
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(def_id="w2", edge=0.1),
            score=0.9,
            min_close=150.0,
        ),
    )
    inputs = make_sim_run_inputs(
        policy=_policy(),
        mode="B",
        t0="2026-01-05",
        t1="2026-01-15",
        universe=["SIM"],
        seed=3,
    )
    provider = _RebindAwareBuyProvider()
    artifact = run_mode_b(
        inputs,
        bars_by_symbol=bars,
        signal_provider=provider,
        lab_candidates=candidates,
        build_snapshot=_snap,
        regime="BULL_TREND",
        closed_loop_feedback=False,
            allow_legacy_calendar=True,
)
    assert artifact.honesty_label == "walk-forward"
    assert any(
        "LAB PIT scores" in n and ("trial_score_cpcv_v1" in n or "≠ full LAB CPCV" in n)
        for n in artifact.notes
    )
    assert not any("STUB" in n for n in artifact.notes)
    assert RESELECTOR_ID_SCORE_ON_PIT == "score-on-pit-bars-v2"
    assert RESELECTOR_ID_SCORE_ON_PIT in "".join(artifact.notes)
    digest = lab_candidates_digest(candidates)
    assert digest in "".join(artifact.notes)
    assert any(item.endswith(":w1") for item in provider.seen_def_ids)
    assert any(item.endswith(":w2") for item in provider.seen_def_ids)


def test_apply_weekly_lab_rebind_preserves_pit_context_metadata() -> None:
    reselector = ScoreOnPitBarsReselector()
    binding = FrozenExecutableBinding(
        executable={
            "id": "funnel-sma",
            "version": 1,
            "presetKey": "fixture",
        },
        strategy_definition_id="funnel-sma",
        strategy_version="1",
        strategy_preset_key="fixture",
        sector="technology",
        liquidity_notional=1_000_000.0,
        sector_as_of="2025-12-31",
        sector_source="instrument_sector_observations",
        liquidity_as_of="2025-12-31",
        liquidity_basis="ohlcv_adv20_close_times_volume",
        liquidity_sessions=20,
        currency="USD",
        liquidity_currency="USD",
    )
    candidates = (
        SimLabCandidate(symbol="SIM", binding=binding, score=0.8),
    )
    provider = RebindingExecutableSimSignalProvider(
        bindings={"SIM": _binding(def_id="seed")}
    )
    week, rebound = apply_weekly_lab_rebind(
        provider,
        reselector,
        candidates,
        day="2026-01-05",
        last_week_key=None,
        bars_by_symbol={"SIM": [_bar("2026-01-05", close=100.0)]},
        universe=("SIM",),
    )
    assert week == "2026-W02"
    assert rebound is True
    selected = provider.bindings["SIM"]
    assert selected.strategy_definition_id == "funnel-sma"
    assert selected.sector == "technology"
    assert selected.liquidity_notional == 1_000_000.0
    assert selected.sector_as_of == "2025-12-31"
    assert selected.sector_source == "instrument_sector_observations"
    assert selected.liquidity_as_of == "2025-12-31"
    assert selected.liquidity_basis == "ohlcv_adv20_close_times_volume"
    assert selected.liquidity_sessions == 20
    assert selected.currency == "USD"
    assert selected.liquidity_currency == "USD"


def test_run_mode_b_lab_determinism() -> None:
    days = [f"2026-01-{d:02d}" for d in range(5, 12)]
    bars = {"SIM": [_bar(d, close=100.0 + i) for i, d in enumerate(days)]}
    candidates = (
        SimLabCandidate(
            symbol="SIM", binding=_binding(def_id="w1", edge=0.2), score=0.8
        ),
        SimLabCandidate(
            symbol="sim", binding=_binding(def_id="w2", edge=0.9), score=0.2
        ),
    )
    inputs = make_sim_run_inputs(
        policy=_policy(),
        mode="B",
        t0="2026-01-05",
        t1="2026-01-11",
        universe=["SIM"],
        seed=9,
    )

    def _run() -> Any:
        return run_mode_b(
            inputs,
            bars_by_symbol=bars,
            signal_provider=_RebindAwareBuyProvider(),
            lab_candidates=candidates,
            build_snapshot=_snap,
            regime="BULL_TREND",
            closed_loop_feedback=False,
                    allow_legacy_calendar=True,
)

    a1 = _run()
    a2 = _run()
    assert a1.input_hash == a2.input_hash
    assert a1.daily_curve == a2.daily_curve


def test_run_mode_b_closed_loop_feedback_after_losing_round_trip() -> None:
    """1 SELL perdedor → noop (evidence < 3); peso permanece 1.0."""
    stop_bars = {
        "SIM": [
            _bar("2026-06-01", close=100.0, open_=99.0),
            _bar("2026-06-02", close=100.0, open_=100.0),
            _bar("2026-06-03", close=90.0, open_=100.0, low=89.0, high=101.0),
            _bar("2026-06-04", close=91.0, open_=90.0),
        ]
    }
    inputs = make_sim_run_inputs(
        policy=_policy(),
        mode="B",
        t0="2026-06-01",
        t1="2026-06-04",
        universe=["SIM"],
        seed=1,
        slippage_bps=0.0,
    )
    on = run_mode_b(
        inputs,
        bars_by_symbol=stop_bars,
        signal_provider=_BuyOnceProvider(),
        lab_candidates=(),
        rebind_schedule=(),
        build_snapshot=_snap,
        regime="BULL_TREND",
        closed_loop_feedback=True,
            allow_legacy_calendar=True,
)
    off = run_mode_b(
        inputs,
        bars_by_symbol=stop_bars,
        signal_provider=_BuyOnceProvider(),
        lab_candidates=(),
        rebind_schedule=(),
        build_snapshot=_snap,
        regime="BULL_TREND",
        closed_loop_feedback=False,
            allow_legacy_calendar=True,
)
    assert any(
        row.get("approvedSells") == ["SIM"] for row in on.daily_curve
    ), "necesita SELL por stop para cerrar el round-trip"
    assert on.feedback_actions is not None
    assert any(a.get("kind") == "noop" for a in on.feedback_actions)
    assert not any(a.get("kind") == "reweight_down" for a in on.feedback_actions)
    assert on.portfolio_feedback is not None
    weights = on.portfolio_feedback.get("weights") or {}
    assert weights.get("st-sim", 1.0) == 1.0
    assert off.feedback_actions is None
    assert (off.portfolio_feedback or {}).get("weights") in ({}, None) or (
        (off.portfolio_feedback or {}).get("weights") or {}
    ).get("st-sim", 1.0) == 1.0


def test_closed_loop_accumulates_evidence_reweights_after_three_trips() -> None:
    """≥3 round-trips REFUTED mismo sid → reweight_down; el 1.º no basta."""
    policy = policy_from_dict("sim-walk", _policy())
    state = PortfolioFeedbackState()
    audit = FeedbackAuditLog()
    action_rows: list[dict[str, Any]] = []
    evidence_counts: dict[str, dict[str, int]] = {}
    sid = "st-sim"

    def _losing_sell(*, qty: float = 1.0) -> None:
        lots: dict[str, list[dict[str, Any]]] = {
            "SIM": [
                {
                    "quantity": qty,
                    "entryPrice": 100.0,
                    "strategyDefinitionId": sid,
                }
            ]
        }
        _apply_closed_loop_on_sell(
            symbol="SIM",
            quantity=qty,
            exit_price=90.0,
            lots=lots,
            policy=policy,
            state=state,
            audit=audit,
            action_rows=action_rows,
            apply_sync=apply_feedback_signal_sync,
            verdict_to_signal=dia_d_verdict_to_signal,
            evidence_counts=evidence_counts,
        )

    _losing_sell()
    assert evidence_counts.get(sid, {}).get("REFUTED") == 1
    assert state.weight_for(sid) == 1.0
    assert action_rows[-1].get("kind") == "noop"

    _losing_sell()
    assert evidence_counts.get(sid, {}).get("REFUTED") == 2
    assert state.weight_for(sid) == 1.0
    assert action_rows[-1].get("kind") == "noop"

    _losing_sell()
    assert evidence_counts.get(sid, {}).get("REFUTED") == 0
    assert state.weight_for(sid) < 1.0
    assert any(a.get("kind") == "reweight_down" for a in action_rows)


def test_closed_loop_refuted_counter_resets_after_reweight() -> None:
    """Tras reweight_down el contador REFUTED vuelve a 0; hace falta otra racha de 3."""
    policy = policy_from_dict("sim-walk", _policy())
    state = PortfolioFeedbackState()
    audit = FeedbackAuditLog()
    action_rows: list[dict[str, Any]] = []
    evidence_counts: dict[str, dict[str, int]] = {}
    sid = "st-sim"

    def _losing_sell(*, qty: float = 1.0) -> None:
        lots: dict[str, list[dict[str, Any]]] = {
            "SIM": [
                {
                    "quantity": qty,
                    "entryPrice": 100.0,
                    "strategyDefinitionId": sid,
                }
            ]
        }
        _apply_closed_loop_on_sell(
            symbol="SIM",
            quantity=qty,
            exit_price=90.0,
            lots=lots,
            policy=policy,
            state=state,
            audit=audit,
            action_rows=action_rows,
            apply_sync=apply_feedback_signal_sync,
            verdict_to_signal=dia_d_verdict_to_signal,
            evidence_counts=evidence_counts,
        )

    for _ in range(3):
        _losing_sell()
    first_reweights = [a for a in action_rows if a.get("kind") == "reweight_down"]
    assert len(first_reweights) == 1
    assert evidence_counts.get(sid, {}).get("REFUTED") == 0
    weight_after_first = state.weight_for(sid)
    assert weight_after_first < 1.0

    action_rows.clear()
    _losing_sell()
    assert evidence_counts.get(sid, {}).get("REFUTED") == 1
    assert action_rows[-1].get("kind") == "noop"
    assert not any(a.get("kind") == "reweight_down" for a in action_rows)

    _losing_sell()
    assert evidence_counts.get(sid, {}).get("REFUTED") == 2
    assert action_rows[-1].get("kind") == "noop"
    assert not any(a.get("kind") == "reweight_down" for a in action_rows)

    _losing_sell()
    assert evidence_counts.get(sid, {}).get("REFUTED") == 0
    assert any(a.get("kind") == "reweight_down" for a in action_rows)
    assert state.weight_for(sid) < weight_after_first


def test_closed_loop_evidence_is_per_verdict_not_mixed() -> None:
    """2 wins + 1 loss no dispara REFUTED: el umbral es por signo."""
    policy = policy_from_dict("sim-walk", _policy())
    state = PortfolioFeedbackState()
    audit = FeedbackAuditLog()
    action_rows: list[dict[str, Any]] = []
    evidence_counts: dict[str, dict[str, int]] = {}
    sid = "st-sim"

    def _sell(*, exit_price: float) -> None:
        lots: dict[str, list[dict[str, Any]]] = {
            "SIM": [
                {
                    "quantity": 1.0,
                    "entryPrice": 100.0,
                    "strategyDefinitionId": sid,
                }
            ]
        }
        _apply_closed_loop_on_sell(
            symbol="SIM",
            quantity=1.0,
            exit_price=exit_price,
            lots=lots,
            policy=policy,
            state=state,
            audit=audit,
            action_rows=action_rows,
            apply_sync=apply_feedback_signal_sync,
            verdict_to_signal=dia_d_verdict_to_signal,
            evidence_counts=evidence_counts,
        )

    _sell(exit_price=110.0)
    _sell(exit_price=120.0)
    _sell(exit_price=90.0)
    assert evidence_counts[sid]["OOS_SUPPORTED"] == 2
    assert evidence_counts[sid]["REFUTED"] == 1
    assert state.weight_for(sid) == 1.0
    assert not any(a.get("kind") == "reweight_down" for a in action_rows)
    assert action_rows[-1].get("kind") == "noop"


def test_closed_loop_skips_evidence_without_strategy_id() -> None:
    """sid vacío/ausente: no comparte clave '' ni acumula evidencia."""
    policy = policy_from_dict("sim-walk", _policy())
    state = PortfolioFeedbackState()
    audit = FeedbackAuditLog()
    action_rows: list[dict[str, Any]] = []
    evidence_counts: dict[str, dict[str, int]] = {}

    for _ in range(3):
        lots: dict[str, list[dict[str, Any]]] = {
            "SIM": [
                {
                    "quantity": 1.0,
                    "entryPrice": 100.0,
                    "strategyDefinitionId": "",
                }
            ]
        }
        _apply_closed_loop_on_sell(
            symbol="SIM",
            quantity=1.0,
            exit_price=90.0,
            lots=lots,
            policy=policy,
            state=state,
            audit=audit,
            action_rows=action_rows,
            apply_sync=apply_feedback_signal_sync,
            verdict_to_signal=dia_d_verdict_to_signal,
            evidence_counts=evidence_counts,
        )

    assert evidence_counts == {}
    assert len(action_rows) == 3
    assert all(a.get("kind") == "skipped" for a in action_rows)
    assert all(a.get("reason") == "no_strategy_id" for a in action_rows)
    assert state.weight_for("st-sim") == 1.0
    assert state.weight_for("SIM") == 1.0


def test_reselector_id_and_lab_candidates_digest_locked() -> None:
    """Fija reselector id + digest canónico frente a cambios accidentales de ranking."""
    assert RESELECTOR_ID_SCORE_ON_PIT == "score-on-pit-bars-v2"
    candidates = (
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(def_id="w1", edge=0.99),
            score=0.4,
            min_close=50.0,
        ),
        SimLabCandidate(
            symbol="SIM",
            binding=_binding(def_id="w2", edge=0.1),
            score=0.9,
            min_close=150.0,
        ),
    )
    digest = lab_candidates_digest(candidates)
    # Golden: score + edge/version + paramsHash (presetKey/specs/entries/exits).
    # No regenerar a la ligera.
    assert digest == (
        "450c6217835f6553e3dc7d1c11653d91da80c342d42631381d8d46dbb438b676"
    )
    honesty = (
        "S5.2 Modo B: walk-forward honesty; rebind semanal LAB PIT scores "
        f"(method=trial_score_cpcv_v1; ≠ full LAB CPCV/PBO) "
        f"(reselector={RESELECTOR_ID_SCORE_ON_PIT}; no stub)."
    )
    assert "score-on-pit-bars-v2" in honesty
    assert "trial_score_cpcv_v1" in honesty
    assert "≠ full LAB CPCV" in honesty


def test_run_mode_a_unchanged_null_feedback() -> None:
    days = [f"2026-01-{d:02d}" for d in range(5, 9)]
    bars = {"SIM": [_bar(d) for d in days]}
    inputs = make_sim_run_inputs(
        policy=_policy(),
        mode="A",
        t0="2026-01-05",
        t1="2026-01-08",
        universe=["SIM"],
    )
    provider = _BuyOnceProvider(buy_day="2026-01-05")
    # Mode A provider sin rebind — usar signals-only adapter
    class _AProvider:
        def signals_for_day(self, *args: Any, **kwargs: Any) -> list[V2Signal]:
            return provider.signals_for_day(*args, **kwargs)

    artifact = run_mode_a(
        inputs,
        bars_by_symbol=bars,
        signal_provider=_AProvider(),
        build_snapshot=_snap,
        regime="BULL_TREND",
            allow_legacy_calendar=True,
)
    assert artifact.honesty_label == "hindsight"
    assert artifact.portfolio_feedback is None
    assert artifact.feedback_actions is None


def test_normalize_accepts_mode_b_s52() -> None:
    out = normalize_sim_run_payload(
        {
            "mode": "B",
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "universe": ["AAA"],
            "policy": _policy(),
        }
    )
    assert out["mode"] == "B"
    assert out["labPoolTopK"] == 5


def test_normalize_lab_pool_top_k_bounds() -> None:
    out = normalize_sim_run_payload(
        {
            "mode": "B",
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "universe": ["AAA"],
            "labPoolTopK": 3,
        }
    )
    assert out["labPoolTopK"] == 3
    hi = normalize_sim_run_payload(
        {
            "mode": "B",
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "universe": ["AAA"],
            "labPoolTopK": 50,
        }
    )
    assert hi["labPoolTopK"] == 10

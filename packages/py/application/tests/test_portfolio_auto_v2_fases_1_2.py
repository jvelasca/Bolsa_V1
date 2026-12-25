"""Aceptación Fases 1–2 — cartera AUTO virtual (ADR-057).

Cubre los ejemplos numéricos de §7.3, el Asignador v1 determinista, el gate
común de ventas, rebalanceo/rotación y la persistencia/recuperación fail-closed.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from bolsa_application.portfolio_allocator import (
    AllocatorCandidate,
    AllocatorPolicyParams,
    AllocatorSnapshot,
    run_allocator_v1,
)
from bolsa_application.portfolio_auto_policy import (
    default_portfolio_auto_policy,
    policy_from_dict,
    to_risk_allocator_config,
    validate_portfolio_auto_policy,
)
from bolsa_application.portfolio_autonomy_state import (
    AutonomyState,
    InMemoryPortfolioAutonomyStore,
    reconcile_portfolio_state,
)
from bolsa_application.portfolio_capital import (
    compute_capital_state,
    compute_effective_limits,
)
from bolsa_application.portfolio_correlation import (
    build_correlation_clusters,
    evaluate_entry_correlation,
    pit_pair_correlation,
)
from bolsa_application.portfolio_rebalance import (
    RebalanceConfig,
    RebalancePosition,
    RotationCandidate,
    plan_rebalance,
)
from bolsa_application.portfolio_sell_gate import (
    SellGatePolicy,
    SellIntent,
    evaluate_sell_intent,
)


def _candidate(
    symbol: str,
    *,
    strategy_key: str = "trend",
    strategy_version: str = "v1",
    signal_id: str | None = None,
    price: float = 100.0,
    stop_pct: float = 0.05,
    sector: str = "tech",
    priority: float | None = None,
    normalization_id: str | None = None,
    normalization_version: str | None = None,
    normalization_spec_hash: str | None = None,
) -> AllocatorCandidate:
    return AllocatorCandidate(
        instrument_id=symbol,
        strategy_key=strategy_key,
        strategy_version=strategy_version,
        signal_id=signal_id or f"{symbol}-sig",
        price=price,
        stop_distance_pct=stop_pct,
        sector=sector,
        priority=priority,
        normalization_id=normalization_id,
        normalization_version=normalization_version,
        normalization_spec_hash=normalization_spec_hash,
    )


def _snapshot(**overrides: float) -> AllocatorSnapshot:
    base = dict(
        c_ref=100_000.0,
        d_t=100_000.0,
        cash_available_buy=100_000.0,
        gross_t=0.0,
        gross_cap=100_000.0,
        risk_remaining=6_000.0,
        exposures={},
        sector_exposures={},
        open_positions_count=0,
        pending_sale_cash=0.0,
        data_version="d1",
    )
    base.update(overrides)
    return AllocatorSnapshot(**base)


def _default_policy(**overrides: float) -> AllocatorPolicyParams:
    base = dict(
        version=2,
        target_positions=4,
        max_open_positions=10,
        buy_notional_min=100.0,
        buy_notional_max=20_000.0,
        max_single_name_pct=20.0,
        max_sector_exposure_pct=40.0,
        max_risk_per_trade=1_000.0,
        max_pairwise_correlation=0.80,
        correlation_lookback_days=60,
        correlation_min_observations=40,
        correlation_cluster_threshold=0.60,
        max_correlation_cluster_exposure_pct=40.0,
    )
    base.update(overrides)
    return AllocatorPolicyParams(**base)


def _series(symbol: str, base: date, values: list[float]) -> dict[date, float]:
    del symbol
    return {base + timedelta(days=i): value for i, value in enumerate(values)}


# ── Ejemplo 1 y 2 (§7.3) ─────────────────────────────────────────────────────


def test_ejemplo_1_una_oportunidad_no_rellena_huecos() -> None:
    plan = run_allocator_v1(
        snapshot=_snapshot(),
        policy=_default_policy(),
        candidates=[_candidate("AAA")],
        enforce_correlation=False,
    )
    assert len(plan.buy_orders) == 1
    order = plan.buy_orders[0]
    assert order.instrument_id == "AAA"
    assert order.notional == pytest.approx(20_000.0)
    assert order.quantity == pytest.approx(200.0)
    assert plan.cash_after == pytest.approx(80_000.0)
    # Los tres huecos libres no se inventan como compras.
    assert len(plan.target_portfolio) == 1


def test_ejemplo_2_bajo_minimo_se_elimina_sin_subir() -> None:
    plan = run_allocator_v1(
        snapshot=_snapshot(cash_available_buy=80.0),
        policy=_default_policy(),
        candidates=[_candidate("AAA")],
        enforce_correlation=False,
    )
    assert plan.buy_orders == ()
    assert plan.veto_reason_for("AAA") == "buy_below_min_notional"
    assert plan.cash_after == pytest.approx(80.0)


# ── Permutación, normalización, duplicados y restricciones ────────────────────


def test_permutacion_produce_plan_identico() -> None:
    cands = [
        _candidate(
            "AAA",
            priority=0.9,
            normalization_id="zscore",
            normalization_version="1",
            normalization_spec_hash="abc",
        ),
        _candidate(
            "BBB",
            priority=0.8,
            normalization_id="zscore",
            normalization_version="1",
            normalization_spec_hash="abc",
        ),
        _candidate(
            "CCC",
            priority=0.7,
            normalization_id="zscore",
            normalization_version="1",
            normalization_spec_hash="abc",
        ),
    ]
    snap = _snapshot(cash_available_buy=30_000.0, gross_cap=30_000.0)
    forward = run_allocator_v1(
        snapshot=snap, policy=_default_policy(), candidates=cands, enforce_correlation=False
    )
    reverse = run_allocator_v1(
        snapshot=snap,
        policy=_default_policy(),
        candidates=list(reversed(cands)),
        enforce_correlation=False,
    )
    assert forward.to_dict() == reverse.to_dict()
    assert forward.order_mode == "normalized"
    assert {o.instrument_id: o.notional for o in forward.buy_orders} == {
        "AAA": 10_000.0,
        "BBB": 10_000.0,
        "CCC": 10_000.0,
    }


def test_mismo_rango_distinto_spec_hash_deshabilita_prioridad_global() -> None:
    a = _candidate(
        "AAA",
        priority=0.1,
        normalization_id="zscore",
        normalization_version="1",
        normalization_spec_hash="hash-1",
    )
    b = _candidate(
        "BBB",
        priority=0.9,
        normalization_id="zscore",
        normalization_version="1",
        normalization_spec_hash="hash-2",
    )
    plan_a = run_allocator_v1(
        snapshot=_snapshot(cash_available_buy=20_000.0, gross_cap=20_000.0),
        policy=_default_policy(),
        candidates=[a, b],
        enforce_correlation=False,
    )
    assert plan_a.order_mode == "priority_not_normalized"
    assert any(t.step == "priority_not_normalized" for t in plan_a.allocation_trace)
    # La prioridad numérica no altera orden/selección: gana la menor clave estable.
    assert plan_a.buy_orders[0].instrument_id == "AAA"

    b_high = _candidate(
        "BBB",
        priority=99.0,
        normalization_id="zscore",
        normalization_version="1",
        normalization_spec_hash="hash-2",
    )
    plan_b = run_allocator_v1(
        snapshot=_snapshot(cash_available_buy=20_000.0, gross_cap=20_000.0),
        policy=_default_policy(),
        candidates=[a, b_high],
        enforce_correlation=False,
    )
    assert plan_b.order_mode == "priority_not_normalized"
    assert [o.instrument_id for o in plan_b.buy_orders] == [
        o.instrument_id for o in plan_a.buy_orders
    ]


@pytest.mark.parametrize(
    ("norm", "expected_first_signal"),
    [
        # Con contrato común: mayor prioridad gana el duplicado.
        (("zscore", "1", "h1"), "sig-priority"),
        # Sin contrato: manda la clave estable (menor signal_id).
        (None, "sig-a"),
    ],
)
def test_duplicados_eligen_menor_clave_canonica(
    norm: tuple[str, str, str] | None, expected_first_signal: str
) -> None:
    if norm is None:
        low = _candidate("AAA", signal_id="sig-a", priority=0.1)
        high = _candidate("AAA", signal_id="sig-z", priority=0.9)
    else:
        nid, nver, nhash = norm
        low = _candidate(
            "AAA",
            signal_id="sig-a",
            priority=0.2,
            normalization_id=nid,
            normalization_version=nver,
            normalization_spec_hash=nhash,
        )
        high = _candidate(
            "AAA",
            signal_id="sig-priority",
            priority=0.9,
            normalization_id=nid,
            normalization_version=nver,
            normalization_spec_hash=nhash,
        )
    plan = run_allocator_v1(
        snapshot=_snapshot(),
        policy=_default_policy(),
        candidates=[low, high],
        enforce_correlation=False,
    )
    assert len(plan.buy_orders) == 1
    assert plan.buy_orders[0].signal_id == expected_first_signal
    assert any(v.reason == "duplicate_instrument" for v in plan.vetoes)


def test_sector_excedido_recorta_peor_situada() -> None:
    plan = run_allocator_v1(
        snapshot=_snapshot(),
        policy=_default_policy(target_positions=2, max_sector_exposure_pct=35.0),
        candidates=[
            _candidate("AAA", sector="tech"),
            _candidate("BBB", sector="tech"),
        ],
        enforce_correlation=False,
    )
    alloc = {o.instrument_id: o.notional for o in plan.buy_orders}
    assert alloc == {"AAA": 20_000.0, "BBB": 15_000.0}


def test_caja_pendiente_de_venta_no_financia_compras() -> None:
    plan = run_allocator_v1(
        snapshot=_snapshot(
            cash_available_buy=0.0, pending_sale_cash=15_000.0
        ),
        policy=_default_policy(),
        candidates=[_candidate("AAA")],
        enforce_correlation=False,
    )
    assert plan.buy_orders == ()
    assert plan.veto_reason_for("AAA") == "cash_pending_sale_unavailable"


# ── Correlación fail-closed y grupos transitivos ──────────────────────────────


def test_correlacion_grupos_transitivos_y_fail_closed() -> None:
    pairs = {
        ("A", "B"): 0.70,
        ("B", "C"): 0.65,
        ("A", "C"): 0.10,
    }

    def pair(left: str, right: str) -> float:
        return pairs.get((left, right), pairs.get((right, left), 0.0))

    clusters = build_correlation_clusters(["C", "B", "A"], pair, cluster_threshold=0.60)
    assert clusters == (("A", "B", "C"),)

    base = date(2026, 1, 1)
    values = [0.01 * ((i % 5) - 2) for i in range(45)]
    complete = {
        "AAA": _series("AAA", base, values),
        "BBB": _series("BBB", base, values),
    }
    corr = pit_pair_correlation(
        complete["AAA"], complete["BBB"], lookback_days=60, min_observations=40
    )
    assert corr == pytest.approx(1.0)
    gate = evaluate_entry_correlation(
        candidate_symbol="AAA",
        candidate_notional=10_000.0,
        exposures={"BBB": 10_000.0},
        series_by_symbol=complete,
        max_pairwise=0.80,
        cluster_cap_notional=40_000.0,
    )
    assert not gate.allowed
    assert "correlation_pair_exceeded" in gate.reason_codes

    insufficient = {
        "AAA": _series("AAA", base, values[:10]),
        "BBB": _series("BBB", base, values[:10]),
    }
    gate_missing = evaluate_entry_correlation(
        candidate_symbol="AAA",
        candidate_notional=10_000.0,
        exposures={"BBB": 10_000.0},
        series_by_symbol=insufficient,
        max_pairwise=0.80,
        cluster_cap_notional=40_000.0,
    )
    assert not gate_missing.allowed
    assert "correlation_unmeasured" in gate_missing.reason_codes

    # Dos candidatas con datos insuficientes se vetan fail-closed (no se disfraza
    # de exceso de correlación).
    plan = run_allocator_v1(
        snapshot=_snapshot(),
        policy=_default_policy(),
        candidates=[_candidate("AAA"), _candidate("BBB")],
        correlation_series=insufficient,
        enforce_correlation=True,
    )
    assert plan.buy_orders == ()
    assert {v.reason for v in plan.vetoes} == {"correlation_unmeasured"}


# ── Capital / reinversión / histéresis (§7.3 ejemplo 5) ───────────────────────


def test_ejemplo_5_capital_reinversion_e_histeresis() -> None:
    low = compute_capital_state(
        c_ref=100_000.0,
        equity_t=120_000.0,
        r_t=20_000.0,
        gross_t=0.0,
        reinvest_enabled=True,
        threshold_pct=25.0,
        hysteresis_pct=5.0,
        max_increment_pct=50.0,
    )
    assert low.reinvest_active is False
    assert low.unlocked_profit == 0.0
    assert low.d_t == pytest.approx(100_000.0)

    active = compute_capital_state(
        c_ref=100_000.0,
        equity_t=126_000.0,
        r_t=26_000.0,
        gross_t=0.0,
        reinvest_enabled=True,
        threshold_pct=25.0,
        hysteresis_pct=5.0,
        max_increment_pct=50.0,
    )
    assert active.reinvest_active is True
    assert active.unlocked_profit == pytest.approx(26_000.0)
    assert active.d_t == pytest.approx(126_000.0)

    capped = compute_capital_state(
        c_ref=100_000.0,
        equity_t=180_000.0,
        r_t=80_000.0,
        gross_t=0.0,
        reinvest_enabled=True,
        threshold_pct=25.0,
        hysteresis_pct=5.0,
        max_increment_pct=50.0,
    )
    assert capped.unlocked_profit == pytest.approx(50_000.0)
    assert capped.d_t == pytest.approx(150_000.0)

    deactivated = compute_capital_state(
        c_ref=100_000.0,
        equity_t=120_000.0,
        r_t=18_000.0,
        gross_t=120_000.0,
        reinvest_enabled=True,
        threshold_pct=25.0,
        hysteresis_pct=5.0,
        max_increment_pct=50.0,
        prev_reinvest_active=True,
    )
    assert deactivated.reinvest_active is False
    assert deactivated.d_t == pytest.approx(100_000.0)
    assert deactivated.reinvest_deactivated is True
    assert deactivated.new_exposure_frozen is True


def test_limites_efectivos_usan_c_ref_y_d_t() -> None:
    class _Policy:
        reference_capital = 100_000.0
        profit_reinvest_enabled = True
        profit_reinvest_threshold_pct = 25.0
        profit_reinvest_hysteresis_pct = 5.0
        profit_reinvest_max_increment_pct = 50.0
        max_risk_per_trade_pct = 1.0
        risk_budget_pct = 6.0
        max_single_name_pct = 20.0
        max_sector_exposure_pct = 40.0
        max_correlation_cluster_exposure_pct = 40.0
        target_positions = 6
        portfolio_gross_max = None

    limits = compute_effective_limits(
        _Policy(),
        equity_t=126_000.0,
        realized_net_profit=26_000.0,
        gross_t=0.0,
    )
    assert limits.max_risk_per_trade == pytest.approx(1_000.0)
    assert limits.risk_budget == pytest.approx(6_000.0)
    assert limits.d_t == pytest.approx(126_000.0)
    assert limits.single_name_cap == pytest.approx(25_200.0)
    assert limits.sector_cap == pytest.approx(50_400.0)
    assert limits.target_weight_pct == pytest.approx(100.0 / 6.0)


# ── Gate común de ventas (§8, ejemplo 3) ──────────────────────────────────────


def test_gate_ventas_proteccion_exenta_y_discrecional_limitada() -> None:
    policy = SellGatePolicy(
        sell_notional_min=50.0,
        min_rebalance_notional=50.0,
        rebalance_band_pct=5.0,
        rotation_min_edge_bps=20.0,
        max_rotations_per_day=2,
    )
    stop = evaluate_sell_intent(
        SellIntent(
            reason_code="stop_loss",
            signal_kind="stop_loss",
            instrument_id="AAA",
            quantity=0.4,
            price=100.0,
            position_quantity=0.4,
            is_full_exit=True,
        ),
        policy,
    )
    assert stop.allowed
    assert stop.category == "mandatory_protection"
    assert stop.exempt_from_limits is True
    assert stop.effective_notional == pytest.approx(40.0)

    discretionary = evaluate_sell_intent(
        SellIntent(
            reason_code="rebalance_reduce",
            signal_kind="rebalance_reduce",
            instrument_id="AAA",
            quantity=0.4,
            price=100.0,
            position_quantity=0.4,
        ),
        policy,
    )
    assert not discretionary.allowed
    assert discretionary.category == "discretionary_rebalance"
    assert "sell_below_min_notional" in discretionary.reason_codes

    unknown = evaluate_sell_intent(
        SellIntent(
            reason_code="misterio",
            signal_kind="misterio",
            instrument_id="AAA",
            quantity=2.0,
            price=100.0,
            position_quantity=2.0,
            category="mandatory_protection",
        ),
        policy,
    )
    # Motivo desconocido NO se exime: cae a discrecional (fail-closed).
    assert unknown.category == "discretionary_rebalance"
    assert unknown.downgraded_to_discretionary is True
    assert unknown.exempt_from_limits is False
    assert "unknown_reason_treated_as_discretionary" in unknown.reason_codes

    blocked = evaluate_sell_intent(
        SellIntent(
            reason_code="stop_loss",
            signal_kind="stop_loss",
            instrument_id="AAA",
            quantity=1.0,
            price=100.0,
            position_quantity=1.0,
            barrier_reason="venue_unavailable",
        ),
        policy,
    )
    assert not blocked.allowed
    assert blocked.category == "mandatory_protection"
    assert "mandatory_exit_blocked" in blocked.reason_codes


# ── Rebalanceo / rotación (§9, ejemplo 4) ─────────────────────────────────────


def test_ejemplo_4_rotacion_no_compensa_costes() -> None:
    config = RebalanceConfig(
        target_positions=5,
        max_single_name_pct=20.0,
        rebalance_band_pct=5.0,
        min_rebalance_notional=50.0,
        rotation_min_edge_bps=20.0,
        max_rotations_per_day=2,
    )
    positions = (RebalancePosition(instrument_id="A", market_value=20_000.0),)
    bad = plan_rebalance(
        d_t=100_000.0,
        positions=positions,
        config=config,
        rotations=(
            RotationCandidate(
                from_instrument_id="A",
                to_instrument_id="B",
                expected_edge_bps=30.0,
                round_trip_cost_bps=25.0,
            ),
        ),
    )
    decision = next(d for d in bad if d.instrument_id == "A")
    assert decision.action == "keep"
    assert "rotation_not_worth_cost" in decision.reason_codes

    good = plan_rebalance(
        d_t=100_000.0,
        positions=positions,
        config=config,
        rotations=(
            RotationCandidate(
                from_instrument_id="A",
                to_instrument_id="B",
                expected_edge_bps=50.0,
                round_trip_cost_bps=25.0,
            ),
        ),
    )
    by_id = {d.instrument_id: d for d in good}
    assert by_id["A"].action == "rotate"
    assert by_id["B"].action == "add"
    assert "rotation_worth_cost" in by_id["A"].reason_codes


def test_hististesis_winners_banda_y_limite_rotaciones() -> None:
    config = RebalanceConfig(
        target_positions=5,
        max_single_name_pct=20.0,
        rebalance_band_pct=5.0,
        min_rebalance_notional=50.0,
        rotation_min_edge_bps=20.0,
        max_rotations_per_day=2,
    )
    # 22 % vs objetivo 20 % => desviación 2 pp < banda 5 pp ⇒ keep.
    in_band = plan_rebalance(
        d_t=100_000.0,
        positions=(RebalancePosition(instrument_id="A", market_value=22_000.0),),
        config=config,
    )
    assert in_band[0].action == "keep"
    assert "rebalance_band_not_reached" in in_band[0].reason_codes

    # 28 % vs 20 % => reduce 8.000 (>= mínimo).
    overweight = plan_rebalance(
        d_t=100_000.0,
        positions=(RebalancePosition(instrument_id="A", market_value=28_000.0),),
        config=config,
    )
    assert overweight[0].action == "reduce"
    assert overweight[0].notional == pytest.approx(8_000.0)

    # Máximo de rotaciones por jornada alcanzado ⇒ no rotar.
    maxed = plan_rebalance(
        d_t=100_000.0,
        positions=(RebalancePosition(instrument_id="A", market_value=20_000.0),),
        config=config,
        rotations=(
            RotationCandidate(
                from_instrument_id="A",
                to_instrument_id="B",
                expected_edge_bps=90.0,
                round_trip_cost_bps=10.0,
            ),
        ),
        rotations_today=2,
    )
    decision = next(d for d in maxed if d.instrument_id == "A")
    assert decision.action == "keep"
    assert "max_rotations_per_day_reached" in decision.reason_codes


# ── Política v2: defaults seguros, roundtrip y validación ─────────────────────


def test_politica_v2_defaults_aprobados_y_roundtrip() -> None:
    default = default_portfolio_auto_policy("acc-policy")
    assert default.enabled is False
    assert default.reference_capital == 100_000.0
    assert default.profit_reinvest_enabled is False
    assert default.profit_reinvest_threshold_pct == 25.0
    assert default.profit_reinvest_hysteresis_pct == 5.0
    assert default.profit_reinvest_max_increment_pct == 50.0
    assert default.max_open_positions == 10
    assert default.target_positions == 6
    assert default.max_pairwise_correlation == 0.80
    assert default.correlation_lookback_days == 60
    assert default.correlation_min_observations == 40
    assert default.correlation_cluster_threshold == 0.60
    assert default.max_correlation_cluster_exposure_pct == 40.0
    assert default.sell_notional_max is None
    assert default.rebalance_band_pct == 5.0
    assert default.min_rebalance_notional == 50.0
    assert default.rotation_min_edge_bps == 20.0
    assert default.max_rotations_per_day == 2

    payload = {
        "enabled": True,
        "referenceCapital": 50_000.0,
        "profitReinvestEnabled": True,
        "profitReinvestThresholdPct": 30.0,
        "profitReinvestHysteresisPct": 7.0,
        "profitReinvestMaxIncrementPct": 40.0,
        "portfolioGrossMax": 45_000.0,
        "maxSingleNamePct": 15.0,
        "requireLabValidated": False,
        "sellNotionalMax": 2_500.0,
        "targetPositions": 5,
        "maxOpenPositions": 8,
        "correlationLookbackDays": 90,
        "correlationMinObservations": 50,
        "maxPairwiseCorrelation": 0.75,
        "correlationClusterThreshold": 0.55,
        "maxCorrelationClusterExposurePct": 35.0,
        "rebalanceBandPct": 4.0,
        "minRebalanceNotional": 75.0,
        "rotationMinEdgeBps": 35.0,
        "maxRotationsPerDay": 1,
    }
    policy = policy_from_dict("acc-policy", payload)
    assert validate_portfolio_auto_policy(policy) == []
    assert policy.to_dict() == {**default.to_dict(), **payload, "accountId": "acc-policy", "isDefault": False}
    risk_cfg = to_risk_allocator_config(policy)
    assert risk_cfg.max_position_pct == 15.0  # min(maxPositionPct, maxSingleNamePct)
    assert risk_cfg.portfolio_gross_max == 45_000.0


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        (
            {
                "profitReinvestThresholdPct": 10.0,
                "profitReinvestHysteresisPct": 12.0,
            },
            "profitReinvestHysteresisPct:gt_profitReinvestThresholdPct",
        ),
        (
            {"correlationLookbackDays": 20, "correlationMinObservations": 40},
            "correlationMinObservations:gt_correlationLookbackDays",
        ),
        (
            {"maxOpenPositions": 4, "targetPositions": 6},
            "targetPositions:gt_maxOpenPositions",
        ),
        (
            {"sellNotionalMin": 100.0, "sellNotionalMax": 50.0},
            "sellNotionalMax:lt_sellNotionalMin",
        ),
        (
            {"maxPairwiseCorrelation": 1.5},
            "maxPairwiseCorrelation:out_of_range",
        ),
    ],
)
def test_politica_v2_validaciones_fail_closed(payload: dict[str, object], needle: str) -> None:
    with pytest.raises(ValueError) as exc:
        policy_from_dict("acc-policy", payload)
    assert needle in str(exc.value)


# ── Persistencia, checkpoints, idempotencia y reconciliación ──────────────────


@pytest.mark.asyncio
async def test_persistencia_capital_checkpoint_idempotencia_y_replay() -> None:
    store = InMemoryPortfolioAutonomyStore()
    state = AutonomyState(account_id="acc-persist")
    record = state.update_daily_capital(
        trading_day="2026-12-15",
        c_ref=100_000.0,
        equity_t=126_000.0,
        r_t=26_000.0,
        gross_t=0.0,
        reinvest_enabled=True,
        threshold_pct=25.0,
        hysteresis_pct=5.0,
        max_increment_pct=50.0,
        at="2026-12-15T09:00:00Z",
    )
    assert record.reinvest_active is True
    assert record.d_t == pytest.approx(126_000.0)
    begin = state.begin_tick(tick_id="t-1", input_hash="hash-1")
    assert begin.allowed and begin.kind == "new"
    ok, status = state.record_reservation(
        tick_id="t-1", order_id="ord-1", payload={"symbol": "AAA", "qty": 10}
    )
    assert ok and status == "reserved"
    ok2, status2 = state.record_reservation(
        tick_id="t-1", order_id="ord-1", payload={"symbol": "AAA", "qty": 10}
    )
    assert ok2 and status2 == "already_reserved"
    assert state.mark_completed(tick_id="t-1", result={"approved": ["AAA"]})
    await store.save(state)

    reloaded = await store.load("acc-persist")
    assert reloaded.latest_capital is not None
    assert reloaded.latest_capital.d_t == pytest.approx(126_000.0)
    replay = reloaded.begin_tick(tick_id="t-1", input_hash="hash-1")
    assert not replay.allowed and replay.kind == "replay"

    conflict = reloaded.begin_tick(tick_id="t-1", input_hash="hash-2")
    assert not conflict.allowed and conflict.kind == "conflict"
    assert reloaded.blocked_reason == "checkpoint_input_hash_mismatch"
    blocked = reloaded.begin_tick(tick_id="t-2", input_hash="hash-3")
    assert not blocked.allowed and blocked.kind == "blocked"


def test_reconciliacion_incoherente_bloquea_operaciones() -> None:
    result = reconcile_portfolio_state(
        positions={"AAA": 10.0},
        reservations=[
            {"orderId": "ord-1", "side": "buy", "reservedCash": 500.0},
            {"orderId": "ord-1", "side": "buy", "reservedCash": 500.0},
        ],
        cash=-10.0,
        expected_symbols={"AAA", "BBB"},
        pending_cash_confirmed=False,
    )
    assert not result.ok
    assert "cash_unmeasured_or_negative" in result.reason_codes
    assert "reservation_duplicate_id" in result.reason_codes
    assert "position_set_mismatch" in result.reason_codes
    assert "cash_pending_sale_unavailable" in result.reason_codes

    state = AutonomyState(account_id="acc-recon")
    state.apply_reconciliation(result)
    assert state.blocked_reason is not None
    assert state.blocked_reason.startswith("reconciliation_failed:")
    begin = state.begin_tick(tick_id="t", input_hash="h")
    assert not begin.allowed and begin.kind == "blocked"

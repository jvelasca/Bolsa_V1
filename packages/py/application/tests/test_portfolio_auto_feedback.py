"""Bucle de realimentación gobernado (sello C)."""

from __future__ import annotations

import pytest

from bolsa_application.auto_adopt_mandate import InMemoryMandateMutator, TopSlotCandidate
from bolsa_application.portfolio_auto_feedback import (
    PENDING_RELAB_MAX_FAILURES,
    FeedbackAuditLog,
    FeedbackSignalEvent,
    PortfolioFeedbackState,
    apply_dia_d_artifact_feedback,
    apply_feedback_signal,
    bump_pending_relab_failure,
    clear_pending_relab,
    consume_pending_relab_one,
    dia_d_verdict_to_signal,
    emit_feedback_for_account,
    entry_is_buy_frozen,
    feedback_signals_from_dia_d_artifact,
    is_buy_frozen,
    peek_pending_relab_one,
    record_pending_relab_failure,
    rehydrate_feedback_state,
    self_eval_row_is_negative,
    self_eval_row_is_recovered,
    should_emit_dia_d_confirmed,
    should_emit_dia_d_refuted,
    should_emit_self_eval_negative,
    should_emit_self_eval_recovered,
    should_emit_vigilance_degraded,
)
from bolsa_application.portfolio_auto_policy import policy_from_dict


@pytest.mark.asyncio
async def test_feedback_off_is_noop() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "off"})
    actions = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(kind="vigilance_degraded", instrument_id="i1"),
        state=PortfolioFeedbackState(),
        audit=FeedbackAuditLog(),
    )
    assert actions[0].kind == "noop"
    assert actions[0].applied is False


@pytest.mark.asyncio
async def test_governed_refuted_reweights_and_can_rotate() -> None:
    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "feedbackMode": "governed",
            "autoRotateOnDegrade": True,
            "requireLabValidated": True,
        },
    )
    state = PortfolioFeedbackState()
    mutator = InMemoryMandateMutator()
    # Pre-adopt old strategy
    from bolsa_application.auto_adopt_mandate import auto_adopt_top_mandate

    await auto_adopt_top_mandate(
        account_id="acc",
        slot=TopSlotCandidate(
            instrument_id="i1",
            strategy_definition_id="st-old",
            strategy_label="old",
            rank=1,
            evidence_level="lab_validated",
        ),
        policy=policy,
        mutator=mutator,
        kill_switch=False,
    )
    actions = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="dia_d_refuted",
            instrument_id="i1",
            strategy_definition_id="st-old",
            evidence_count=5,
            top_slot=TopSlotCandidate(
                instrument_id="i1",
                strategy_definition_id="st-new",
                strategy_label="new",
                rank=1,
                evidence_level="lab_validated",
            ),
        ),
        state=state,
        audit=FeedbackAuditLog(),
        mutator=mutator,
    )
    kinds = {a.kind for a in actions}
    assert "reweight_down" in kinds
    assert state.weight_for("st-old") < 1.0


@pytest.mark.asyncio
async def test_self_eval_negative_freezes_buys() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    state = PortfolioFeedbackState()
    await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="self_eval_negative",
            instrument_id="i1",
            strategy_definition_id="st-1",
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert is_buy_frozen(state, "st-1") is True


@pytest.mark.asyncio
async def test_confirmed_below_threshold_noop() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    actions = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="dia_d_confirmed",
            instrument_id="i1",
            strategy_definition_id="st-1",
            evidence_count=1,
        ),
        state=PortfolioFeedbackState(),
        audit=FeedbackAuditLog(),
    )
    assert actions[0].kind == "noop"


@pytest.mark.asyncio
async def test_repeated_reweight_hits_floor_and_ceiling() -> None:
    """Applies sucesivos de dia_d tocan suelo 0.25 y techo 1.5."""
    policy = policy_from_dict(
        "acc",
        {"enabled": True, "feedbackMode": "governed", "autoRotateOnDegrade": False},
    )
    down_state = PortfolioFeedbackState()
    for _ in range(12):
        await apply_feedback_signal(
            policy=policy,
            signal=FeedbackSignalEvent(
                kind="dia_d_refuted",
                instrument_id="i1",
                strategy_definition_id="st-1",
                evidence_count=5,
            ),
            state=down_state,
            audit=FeedbackAuditLog(),
        )
    assert down_state.weight_for("st-1") == 0.25

    up_state = PortfolioFeedbackState()
    for _ in range(12):
        await apply_feedback_signal(
            policy=policy,
            signal=FeedbackSignalEvent(
                kind="dia_d_confirmed",
                instrument_id="i1",
                strategy_definition_id="st-1",
                evidence_count=5,
            ),
            state=up_state,
            audit=FeedbackAuditLog(),
        )
    assert up_state.weight_for("st-1") == 1.5


def test_rehydrate_clips_poisoned_weight_multiplier() -> None:
    state = rehydrate_feedback_state(
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "reweight_up",
                "applied": True,
                "signal": "dia_d_confirmed",
                "instrumentId": "i1",
                "strategyDefinitionId": "st-1",
                "payload": {"weightMultiplier": 9.9},
            },
        ]
    )
    assert state.weights["st-1"] == 1.5


def test_rehydrate_folds_freeze_weights_and_relab() -> None:
    state = rehydrate_feedback_state(
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "relab",
                "applied": True,
                "signal": "vigilance_degraded",
                "instrumentId": "i1",
                "strategyDefinitionId": None,
                "payload": {},
            },
            {
                "id": "e2",
                "createdAt": "2026-01-01T11:00:00+00:00",
                "action": "reweight_down",
                "applied": True,
                "signal": "dia_d_refuted",
                "instrumentId": "i1",
                "strategyDefinitionId": "st-1",
                "payload": {"weightMultiplier": 0.85},
            },
            {
                "id": "e3",
                "createdAt": "2026-01-01T12:00:00+00:00",
                "action": "buy_freeze",
                "applied": True,
                "signal": "self_eval_negative",
                "instrumentId": "i1",
                "strategyDefinitionId": "st-1",
                "payload": {},
            },
            {
                "id": "e4",
                "createdAt": "2026-01-01T09:00:00+00:00",
                "action": "buy_freeze",
                "applied": False,
                "signal": "self_eval_negative",
                "instrumentId": "i2",
                "strategyDefinitionId": "st-skip",
                "payload": {},
            },
            {
                "id": "e5",
                "createdAt": "2026-01-01T13:00:00+00:00",
                "action": "buy_freeze",
                "applied": True,
                "signal": "cash_below_reserve",
                "instrumentId": "i3",
                "strategyDefinitionId": None,
                "payload": {},
            },
        ]
    )
    assert "i1" in state.pending_relab
    assert state.weight_for("st-1") == pytest.approx(0.85)
    assert is_buy_frozen(state, "st-1") is True
    assert is_buy_frozen(state, "st-skip") is True  # portfolio freeze
    assert entry_is_buy_frozen(state, strategy_id="other", instrument_id="x") is True
    assert "st-skip" not in state.buy_frozen


def test_rehydrate_empty_is_identity() -> None:
    state = rehydrate_feedback_state([])
    assert state.weights == {}
    assert state.buy_frozen == set()
    assert state.pending_relab == set()
    assert state.weight_for("any") == 1.0


@pytest.mark.asyncio
async def test_cash_restored_unfreezes_portfolio() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    state = PortfolioFeedbackState(buy_frozen={"__portfolio__", "st-1"})
    actions = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(kind="cash_restored", instrument_id="__portfolio__"),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert actions[0].kind == "buy_unfreeze"
    assert actions[0].applied is True
    assert "__portfolio__" not in state.buy_frozen
    assert "st-1" in state.buy_frozen


@pytest.mark.asyncio
async def test_self_eval_recovered_unfreezes_strategy_keys() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    state = PortfolioFeedbackState()
    await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="self_eval_negative",
            instrument_id="i1",
            strategy_definition_id="def-1",
            strategy_version="v42",
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert "def-1" in state.buy_frozen
    assert "v42" in state.buy_frozen
    await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="self_eval_recovered",
            instrument_id="i1",
            strategy_definition_id="def-1",
            strategy_version="v42",
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert "def-1" not in state.buy_frozen
    assert "v42" not in state.buy_frozen


@pytest.mark.asyncio
async def test_maybe_auto_unfreeze_when_limits_ok() -> None:
    from bolsa_application.portfolio_auto_feedback import maybe_auto_unfreeze_portfolio

    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "feedbackMode": "governed",
            "cashReserveMin": 1_000.0,
            "portfolioGrossMax": 50_000.0,
        },
    )
    state = PortfolioFeedbackState(buy_frozen={"__portfolio__"})
    actions = await maybe_auto_unfreeze_portfolio(
        policy=policy,
        state=state,
        audit=FeedbackAuditLog(),
        cash=5_000.0,
        portfolio_gross=10_000.0,
    )
    assert actions and actions[0].applied
    assert "__portfolio__" not in state.buy_frozen


@pytest.mark.asyncio
async def test_maybe_auto_unfreeze_keeps_freeze_when_cash_low() -> None:
    from bolsa_application.portfolio_auto_feedback import maybe_auto_unfreeze_portfolio

    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "feedbackMode": "governed",
            "cashReserveMin": 10_000.0,
            "portfolioGrossMax": 50_000.0,
        },
    )
    state = PortfolioFeedbackState(buy_frozen={"__portfolio__"})
    actions = await maybe_auto_unfreeze_portfolio(
        policy=policy,
        state=state,
        audit=FeedbackAuditLog(),
        cash=500.0,
        portfolio_gross=1_000.0,
    )
    assert actions == []
    assert "__portfolio__" in state.buy_frozen


def test_measure_portfolio_gross_fail_closed_on_missing_mv() -> None:
    from types import SimpleNamespace

    from bolsa_application.portfolio_auto_feedback import measure_portfolio_gross

    assert measure_portfolio_gross([]) == 0.0
    assert measure_portfolio_gross(
        [SimpleNamespace(market_value=100.0), SimpleNamespace(market_value=-50.0)]
    ) == pytest.approx(150.0)
    assert (
        measure_portfolio_gross(
            [SimpleNamespace(market_value=100.0), SimpleNamespace(market_value=None)]
        )
        is None
    )


def test_portfolio_limits_healthy_fail_closed_unknown_gross() -> None:
    from bolsa_application.portfolio_auto_feedback import portfolio_limits_healthy

    assert (
        portfolio_limits_healthy(
            cash=10_000.0,
            cash_reserve_min=1_000.0,
            portfolio_gross=None,
            portfolio_gross_max=50_000.0,
        )
        is False
    )


@pytest.mark.asyncio
async def test_maybe_auto_unfreeze_keeps_freeze_when_gross_unknown() -> None:
    from bolsa_application.portfolio_auto_feedback import maybe_auto_unfreeze_portfolio

    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "feedbackMode": "governed",
            "cashReserveMin": 1_000.0,
            "portfolioGrossMax": 50_000.0,
        },
    )
    state = PortfolioFeedbackState(buy_frozen={"__portfolio__"})
    actions = await maybe_auto_unfreeze_portfolio(
        policy=policy,
        state=state,
        audit=FeedbackAuditLog(),
        cash=5_000.0,
        portfolio_gross=None,
    )
    assert actions == []
    assert "__portfolio__" in state.buy_frozen


@pytest.mark.asyncio
async def test_maybe_auto_unfreeze_hysteresis_cash_at_reserve() -> None:
    """N4: caja exactamente en reserva no libera (hace falta ×1.05)."""
    from bolsa_application.portfolio_auto_feedback import (
        maybe_auto_unfreeze_portfolio,
        portfolio_limits_healthy,
    )

    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "feedbackMode": "governed",
            "cashReserveMin": 1_000.0,
            "portfolioGrossMax": 50_000.0,
        },
    )
    assert (
        portfolio_limits_healthy(
            cash=1_000.0,
            cash_reserve_min=1_000.0,
            portfolio_gross=10_000.0,
            portfolio_gross_max=50_000.0,
            restore_margin=False,
        )
        is True
    )
    assert (
        portfolio_limits_healthy(
            cash=1_000.0,
            cash_reserve_min=1_000.0,
            portfolio_gross=10_000.0,
            portfolio_gross_max=50_000.0,
            restore_margin=True,
        )
        is False
    )
    state = PortfolioFeedbackState(buy_frozen={"__portfolio__"})
    actions = await maybe_auto_unfreeze_portfolio(
        policy=policy,
        state=state,
        audit=FeedbackAuditLog(),
        cash=1_000.0,
        portfolio_gross=10_000.0,
    )
    assert actions == []
    assert "__portfolio__" in state.buy_frozen

    state2 = PortfolioFeedbackState(buy_frozen={"__portfolio__"})
    actions_ok = await maybe_auto_unfreeze_portfolio(
        policy=policy,
        state=state2,
        audit=FeedbackAuditLog(),
        cash=1_050.0,
        portfolio_gross=10_000.0,
    )
    assert actions_ok and actions_ok[0].applied
    assert "__portfolio__" not in state2.buy_frozen


@pytest.mark.asyncio
async def test_maybe_auto_unfreeze_hysteresis_gross_at_max() -> None:
    """N4: gross exactamente en tope no libera (hace falta ≤ tope×0.95)."""
    from bolsa_application.portfolio_auto_feedback import maybe_auto_unfreeze_portfolio

    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "feedbackMode": "governed",
            "cashReserveMin": 1_000.0,
            "portfolioGrossMax": 10_000.0,
        },
    )
    state = PortfolioFeedbackState(buy_frozen={"__portfolio__"})
    actions = await maybe_auto_unfreeze_portfolio(
        policy=policy,
        state=state,
        audit=FeedbackAuditLog(),
        cash=5_000.0,
        portfolio_gross=10_000.0,
    )
    assert actions == []
    assert "__portfolio__" in state.buy_frozen

    state2 = PortfolioFeedbackState(buy_frozen={"__portfolio__"})
    actions_ok = await maybe_auto_unfreeze_portfolio(
        policy=policy,
        state=state2,
        audit=FeedbackAuditLog(),
        cash=5_000.0,
        portfolio_gross=9_500.0,
    )
    assert actions_ok and actions_ok[0].applied
    assert "__portfolio__" not in state2.buy_frozen


def test_feedback_state_assign_from_and_copy() -> None:
    src = PortfolioFeedbackState(
        buy_frozen={"__portfolio__"},
        weights={"st-1": 0.5},
        pending_relab={"i1"},
        manual_hold=True,
    )
    dst = PortfolioFeedbackState(buy_frozen={"st-old"})
    dst.assign_from(src)
    assert dst.buy_frozen == {"__portfolio__"}
    assert dst.weights == {"st-1": 0.5}
    assert dst.pending_relab == {"i1"}
    assert dst.manual_hold is True
    cloned = src.copy()
    cloned.buy_frozen.discard("__portfolio__")
    cloned.manual_hold = False
    assert "__portfolio__" in src.buy_frozen
    assert src.manual_hold is True
    snap = src.to_snapshot()
    assert snap["manualHold"] is True
    restored = PortfolioFeedbackState.from_snapshot(snap)
    assert restored.manual_hold is True
    # Snapshots viejos sin clave ⇒ hold False (Δ = 0).
    assert PortfolioFeedbackState.from_snapshot({"buyFrozen": []}).manual_hold is False


def test_rehydrate_buy_unfreeze_and_dual_version_keys() -> None:
    state = rehydrate_feedback_state(
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "buy_freeze",
                "applied": True,
                "signal": "self_eval_negative",
                "instrumentId": "i1",
                "strategyDefinitionId": "def-1",
                "payload": {"strategyVersion": "v42"},
            },
            {
                "id": "e2",
                "createdAt": "2026-01-01T11:00:00+00:00",
                "action": "buy_freeze",
                "applied": True,
                "signal": "cash_below_reserve",
                "instrumentId": "i1",
                "strategyDefinitionId": None,
                "payload": {},
            },
            {
                "id": "e3",
                "createdAt": "2026-01-01T12:00:00+00:00",
                "action": "buy_unfreeze",
                "applied": True,
                "signal": "portfolio_limits_ok",
                "instrumentId": "__portfolio__",
                "strategyDefinitionId": None,
                "payload": {},
            },
            {
                "id": "e4",
                "createdAt": "2026-01-01T13:00:00+00:00",
                "action": "buy_unfreeze",
                "applied": True,
                "signal": "self_eval_recovered",
                "instrumentId": "i1",
                "strategyDefinitionId": "def-1",
                "payload": {"strategyVersion": "v42"},
            },
        ]
    )
    assert "__portfolio__" not in state.buy_frozen
    assert "def-1" not in state.buy_frozen
    assert "v42" not in state.buy_frozen


def test_entry_is_buy_frozen_matches_definition_or_version() -> None:
    state = PortfolioFeedbackState(buy_frozen={"def-uuid"})
    assert (
        entry_is_buy_frozen(
            state,
            strategy_definition_id="def-uuid",
            strategy_version="v42",
        )
        is True
    )
    assert (
        entry_is_buy_frozen(
            state,
            strategy_definition_id=None,
            strategy_version="v42",
        )
        is False
    )
    state2 = PortfolioFeedbackState(buy_frozen={"v42"})
    assert (
        entry_is_buy_frozen(
            state2,
            strategy_definition_id="def-uuid",
            strategy_version="v42",
        )
        is True
    )


def test_snapshot_roundtrip() -> None:
    state = PortfolioFeedbackState(
        buy_frozen={"st-1", "__portfolio__"},
        weights={"st-1": 0.7},
        pending_relab={"i1"},
    )
    restored = PortfolioFeedbackState.from_snapshot(state.to_snapshot())
    assert restored.buy_frozen == state.buy_frozen
    assert restored.weights == state.weights
    assert restored.pending_relab == state.pending_relab


@pytest.mark.asyncio
async def test_list_all_feedback_events_paginates_until_exhausted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """N3: bootstrap no se queda en la primera página ASC."""
    from datetime import UTC, datetime

    from bolsa_application import portfolio_auto_feedback as fb

    pages = [
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "buy_freeze",
                "applied": True,
                "signal": "cash_below_reserve",
                "instrumentId": "i1",
                "strategyDefinitionId": None,
                "payload": {},
            }
        ],
        [
            {
                "id": "e2",
                "createdAt": "2026-01-01T11:00:00+00:00",
                "action": "buy_unfreeze",
                "applied": True,
                "signal": "portfolio_limits_ok",
                "instrumentId": "__portfolio__",
                "strategyDefinitionId": None,
                "payload": {},
            }
        ],
    ]
    calls: list[dict[str, object]] = []

    async def _fake_page(
        session: object,
        *,
        account_id: str,
        limit: int = 5_000,
        after_created_at: object | None = None,
        after_id: str | None = None,
    ) -> list[dict[str, object]]:
        calls.append(
            {
                "account_id": account_id,
                "limit": limit,
                "after_created_at": after_created_at,
                "after_id": after_id,
            }
        )
        idx = len(calls) - 1
        if idx >= len(pages):
            return []
        return [dict(row) for row in pages[idx]]

    monkeypatch.setattr(fb, "list_feedback_events_chronological", _fake_page)
    events = await fb.list_all_feedback_events_chronological(
        object(), account_id="acc", page_size=1
    )
    assert [e["id"] for e in events] == ["e1", "e2"]
    # Página llena ⇒ sigue; tercera llamada vacía cierra el bucle.
    assert len(calls) == 3
    assert calls[1]["after_id"] == "e1"
    assert calls[1]["after_created_at"] == datetime(2026, 1, 1, 10, tzinfo=UTC)
    assert calls[2]["after_id"] == "e2"
    state = rehydrate_feedback_state(events)
    assert "__portfolio__" not in state.buy_frozen


@pytest.mark.asyncio
async def test_load_feedback_state_snapshot_for_update_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """N2: ``for_update=True`` pide ``with_for_update`` en el SELECT."""
    from bolsa_application import portfolio_auto_feedback as fb

    recorded: dict[str, object] = {}

    class _Result:
        def scalar_one_or_none(self) -> None:
            return None

    class _Session:
        async def execute(self, stmt: object) -> _Result:
            recorded["stmt"] = stmt
            return _Result()

    await fb.load_feedback_state_snapshot(
        _Session(), account_id="acc", for_update=True
    )
    stmt = recorded["stmt"]
    assert getattr(stmt, "_for_update_arg", None) is not None

    recorded.clear()
    await fb.load_feedback_state_snapshot(
        _Session(), account_id="acc", for_update=False
    )
    stmt2 = recorded["stmt"]
    assert getattr(stmt2, "_for_update_arg", None) is None


@pytest.mark.asyncio
async def test_load_feedback_state_for_update_ensures_row_then_locks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """N2: mutación ⇒ ensure fila → FOR UPDATE (aunque la fila no existiera)."""
    from bolsa_application import portfolio_auto_feedback as fb

    calls: list[str] = []

    async def _ensure(session: object, *, account_id: str) -> None:
        calls.append(f"ensure:{account_id}")

    class _Row:
        folded_through_event_id = "e-already"
        state = {"buyFrozen": ["__portfolio__"], "weights": {}, "pendingRelab": []}

    async def _fetch(
        session: object, *, account_id: str, for_update: bool = False
    ) -> _Row:
        calls.append(f"fetch:for_update={for_update}")
        assert for_update is True
        return _Row()

    monkeypatch.setattr(fb, "ensure_feedback_state_row", _ensure)
    monkeypatch.setattr(fb, "_fetch_feedback_state_row", _fetch)

    state = await fb.load_feedback_state(
        object(), account_id="acc-1", for_update=True
    )
    assert calls == ["ensure:acc-1", "fetch:for_update=True"]
    assert "__portfolio__" in state.buy_frozen


def test_portfolio_limits_healthy_zero_reserve_and_no_gross_cap() -> None:
    """N4: reserva 0 y sin tope no rompen; margen solo en restore."""
    from bolsa_application.portfolio_auto_feedback import portfolio_limits_healthy

    assert (
        portfolio_limits_healthy(
            cash=0.0,
            cash_reserve_min=0.0,
            portfolio_gross=None,
            portfolio_gross_max=None,
            restore_margin=False,
        )
        is True
    )
    assert (
        portfolio_limits_healthy(
            cash=0.0,
            cash_reserve_min=0.0,
            portfolio_gross=999.0,
            portfolio_gross_max=None,
            restore_margin=True,
        )
        is True
    )
    # Sin margen: cash == reserve OK; con margen (0*1.05=0) también OK.
    assert (
        portfolio_limits_healthy(
            cash=0.0,
            cash_reserve_min=0.0,
            portfolio_gross=10.0,
            portfolio_gross_max=100.0,
            restore_margin=True,
        )
        is True
    )


@pytest.mark.asyncio
async def test_assign_from_only_after_successful_unfreeze_semantics() -> None:
    """N5: el estado vivo no se descongela si el trabajo ocurre en una copia."""
    from bolsa_application.portfolio_auto_feedback import maybe_auto_unfreeze_portfolio

    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "feedbackMode": "governed",
            "cashReserveMin": 1_000.0,
            "portfolioGrossMax": 50_000.0,
        },
    )
    live = PortfolioFeedbackState(buy_frozen={"__portfolio__"})
    trial = live.copy()
    actions = await maybe_auto_unfreeze_portfolio(
        policy=policy,
        state=trial,
        audit=FeedbackAuditLog(),
        cash=5_000.0,
        portfolio_gross=10_000.0,
    )
    assert actions and actions[0].applied
    assert "__portfolio__" not in trial.buy_frozen
    assert "__portfolio__" in live.buy_frozen  # sin assign_from tras persist
    live.assign_from(trial)
    assert "__portfolio__" not in live.buy_frozen


@pytest.mark.asyncio
async def test_load_feedback_state_unlocked_delegates_when_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """M1: sin snapshot bootstrapped ⇒ ruta locked; nunca upsert DO UPDATE."""
    from bolsa_application import portfolio_auto_feedback as fb

    calls: list[str] = []

    async def _fetch(
        session: object, *, account_id: str, for_update: bool = False
    ) -> object | None:
        calls.append(f"fetch:for_update={for_update}")
        if for_update:
            class _Row:
                folded_through_event_id = ""
                state = {"buyFrozen": [], "weights": {}, "pendingRelab": []}

            return _Row()
        return None

    async def _ensure(session: object, *, account_id: str) -> None:
        calls.append("ensure")

    async def _upsert(*_a: object, **_k: object) -> None:
        calls.append("upsert")
        raise AssertionError("M1: unlocked path must not upsert")

    monkeypatch.setattr(fb, "_fetch_feedback_state_row", _fetch)
    monkeypatch.setattr(fb, "ensure_feedback_state_row", _ensure)
    monkeypatch.setattr(fb, "upsert_feedback_state_snapshot", _upsert)

    state = await fb.load_feedback_state(object(), account_id="acc", for_update=False)
    assert calls == ["fetch:for_update=False", "ensure", "fetch:for_update=True"]
    assert state.buy_frozen == set()


@pytest.mark.asyncio
async def test_load_feedback_state_unlocked_reads_bootstrapped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """M1: con cursor ⇒ solo SELECT; no lock ni upsert."""
    from bolsa_application import portfolio_auto_feedback as fb

    class _Row:
        folded_through_event_id = "e-last"
        state = {
            "buyFrozen": ["__portfolio__"],
            "weights": {},
            "pendingRelab": [],
            "manualHold": True,
        }

    calls: list[str] = []

    async def _fetch(
        session: object, *, account_id: str, for_update: bool = False
    ) -> _Row:
        calls.append(f"fetch:for_update={for_update}")
        return _Row()

    async def _ensure(*_a: object, **_k: object) -> None:
        calls.append("ensure")
        raise AssertionError("bootstrapped read must not ensure")

    monkeypatch.setattr(fb, "_fetch_feedback_state_row", _fetch)
    monkeypatch.setattr(fb, "ensure_feedback_state_row", _ensure)

    state = await fb.load_feedback_state(object(), account_id="acc", for_update=False)
    assert calls == ["fetch:for_update=False"]
    assert "__portfolio__" in state.buy_frozen
    assert state.manual_hold is True


@pytest.mark.asyncio
async def test_load_feedback_state_unlocked_placeholder_delegates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """M1: fila ensure sin cursor ⇒ no devolver vacío; bootstrap bajo lock."""
    from bolsa_application import portfolio_auto_feedback as fb

    class _Placeholder:
        folded_through_event_id = None
        state = {"buyFrozen": [], "weights": {}, "pendingRelab": []}

    class _Bootstrapped:
        folded_through_event_id = ""
        state = {
            "buyFrozen": ["st-1"],
            "weights": {},
            "pendingRelab": [],
            "manualHold": False,
        }

    phase = {"n": 0}

    async def _fetch(
        session: object, *, account_id: str, for_update: bool = False
    ) -> object:
        phase["n"] += 1
        if not for_update:
            return _Placeholder()
        return _Bootstrapped()

    async def _ensure(session: object, *, account_id: str) -> None:
        return None

    async def _bootstrap(
        session: object, *, account_id: str, limit: int
    ) -> PortfolioFeedbackState:
        return PortfolioFeedbackState(buy_frozen={"st-1"})

    monkeypatch.setattr(fb, "_fetch_feedback_state_row", _fetch)
    monkeypatch.setattr(fb, "ensure_feedback_state_row", _ensure)
    monkeypatch.setattr(fb, "_bootstrap_feedback_state_locked", _bootstrap)

    state = await fb.load_feedback_state(object(), account_id="acc", for_update=False)
    assert "st-1" in state.buy_frozen


@pytest.mark.asyncio
async def test_manual_hold_blocks_autolift_and_auto_unfreeze() -> None:
    """M3: manual_hold ⇒ autolift vacío; cash_restored no quita __portfolio__."""
    from bolsa_application.portfolio_auto_feedback import maybe_auto_unfreeze_portfolio

    policy = policy_from_dict(
        "acc",
        {
            "enabled": True,
            "feedbackMode": "governed",
            "cashReserveMin": 1_000.0,
            "portfolioGrossMax": 50_000.0,
        },
    )
    state = PortfolioFeedbackState(
        buy_frozen={"__portfolio__"},
        manual_hold=True,
    )
    actions = await maybe_auto_unfreeze_portfolio(
        policy=policy,
        state=state,
        audit=FeedbackAuditLog(),
        cash=10_000.0,
        portfolio_gross=1_000.0,
    )
    assert actions == []
    assert "__portfolio__" in state.buy_frozen
    assert state.manual_hold is True

    restore = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(kind="cash_restored", instrument_id="__portfolio__"),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert restore[0].kind == "noop"
    assert restore[0].reason == "manual_hold"
    assert "__portfolio__" in state.buy_frozen


@pytest.mark.asyncio
async def test_manual_portfolio_freeze_and_unfreeze() -> None:
    """M3: freeze manual pone hold; unfreeze manual lo limpia."""
    policy = policy_from_dict(
        "acc",
        {"enabled": True, "feedbackMode": "governed"},
    )
    state = PortfolioFeedbackState()
    freeze = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="manual_portfolio_freeze", instrument_id="__portfolio__"
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert freeze[0].applied and freeze[0].kind == "buy_freeze"
    assert "__portfolio__" in state.buy_frozen
    assert state.manual_hold is True

    unfreeze = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="manual_portfolio_unfreeze", instrument_id="__portfolio__"
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert unfreeze[0].applied and unfreeze[0].kind == "buy_unfreeze"
    assert "__portfolio__" not in state.buy_frozen
    assert state.manual_hold is False


@pytest.mark.asyncio
async def test_manual_portfolio_freeze_applies_in_advisory() -> None:
    """P1: hold manual muta snapshot en advisory; auto-unfreeze no libera."""
    policy = policy_from_dict(
        "acc",
        {"enabled": True, "feedbackMode": "advisory"},
    )
    state = PortfolioFeedbackState()
    freeze = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="manual_portfolio_freeze", instrument_id="__portfolio__"
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert freeze[0].applied is True
    assert freeze[0].kind == "buy_freeze"
    assert "__portfolio__" in state.buy_frozen
    assert state.manual_hold is True

    auto = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(kind="cash_restored", instrument_id="__portfolio__"),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert auto[0].kind == "noop"
    assert auto[0].reason == "manual_hold"
    assert "__portfolio__" in state.buy_frozen
    assert state.manual_hold is True

    unfreeze = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="manual_portfolio_unfreeze", instrument_id="__portfolio__"
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert unfreeze[0].applied is True
    assert unfreeze[0].kind == "buy_unfreeze"
    assert "__portfolio__" not in state.buy_frozen
    assert state.manual_hold is False


@pytest.mark.asyncio
async def test_manual_portfolio_freeze_ignored_when_feedback_off() -> None:
    """P1: en off el freeze manual es noop con razón explícita."""
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "off"})
    state = PortfolioFeedbackState()
    freeze = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="manual_portfolio_freeze", instrument_id="__portfolio__"
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert freeze[0].kind == "noop"
    assert freeze[0].applied is False
    assert freeze[0].reason == "manual_ignored_feedback_off"
    assert "__portfolio__" not in state.buy_frozen
    assert state.manual_hold is False

    unfreeze = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="manual_portfolio_unfreeze", instrument_id="__portfolio__"
        ),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert unfreeze[0].reason == "manual_ignored_feedback_off"
    assert unfreeze[0].applied is False


def test_rehydrate_manual_hold_sticky() -> None:
    """M3: fold respeta hold; portfolio_limits_ok no libera con hold activo."""
    state = rehydrate_feedback_state(
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "buy_freeze",
                "applied": True,
                "signal": "manual_portfolio_freeze",
                "instrumentId": "__portfolio__",
                "strategyDefinitionId": None,
                "payload": {},
            },
            {
                "id": "e2",
                "createdAt": "2026-01-01T11:00:00+00:00",
                "action": "buy_unfreeze",
                "applied": True,
                "signal": "portfolio_limits_ok",
                "instrumentId": "__portfolio__",
                "strategyDefinitionId": None,
                "payload": {},
            },
        ]
    )
    assert state.manual_hold is True
    assert "__portfolio__" in state.buy_frozen

    cleared = rehydrate_feedback_state(
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "buy_freeze",
                "applied": True,
                "signal": "manual_portfolio_freeze",
                "instrumentId": "__portfolio__",
                "payload": {},
            },
            {
                "id": "e2",
                "createdAt": "2026-01-01T12:00:00+00:00",
                "action": "buy_unfreeze",
                "applied": True,
                "signal": "manual_portfolio_unfreeze",
                "instrumentId": "__portfolio__",
                "payload": {},
            },
        ]
    )
    assert cleared.manual_hold is False
    assert "__portfolio__" not in cleared.buy_frozen


# ── Productores 2b: predicados / mapper / emit ───────────────────────────────


def test_should_emit_vigilance_degraded_transition_only() -> None:
    state = PortfolioFeedbackState()
    assert should_emit_vigilance_degraded(state, "AAPL", degraded=True) is True
    assert should_emit_vigilance_degraded(state, "AAPL", degraded=False) is False
    state.pending_relab.add("AAPL")
    assert should_emit_vigilance_degraded(state, "AAPL", degraded=True) is False
    # R2: agotado (≥ N) puede re-emitirse aunque siga en pending_relab.
    state.pending_relab_failures["AAPL"] = PENDING_RELAB_MAX_FAILURES
    assert should_emit_vigilance_degraded(state, "AAPL", degraded=True) is True
    state.pending_relab_failures["AAPL"] = PENDING_RELAB_MAX_FAILURES - 1
    assert should_emit_vigilance_degraded(state, "AAPL", degraded=True) is False


@pytest.mark.asyncio
async def test_advisory_vigilance_sets_pending_relab_for_idempotency() -> None:
    """2b: advisory anota pending_relab; applied=False; segundo emit se corta."""
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "advisory"})
    state = PortfolioFeedbackState()
    first = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(kind="vigilance_degraded", instrument_id="i1"),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert first[0].kind == "relab"
    assert first[0].applied is False
    assert "i1" in state.pending_relab
    assert should_emit_vigilance_degraded(state, "i1", degraded=True) is False


@pytest.mark.asyncio
async def test_vigilance_degraded_resets_pending_relab_failures() -> None:
    """R2: apply vigilance_degraded reinicia el contador anti HoL."""
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    state = PortfolioFeedbackState(
        pending_relab={"i1"},
        pending_relab_failures={"i1": PENDING_RELAB_MAX_FAILURES},
    )
    actions = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(kind="vigilance_degraded", instrument_id="i1"),
        state=state,
        audit=FeedbackAuditLog(),
    )
    assert actions[0].kind == "relab"
    assert "i1" in state.pending_relab
    assert state.pending_relab_failures.get("i1", 0) == 0
    assert peek_pending_relab_one(state) == "i1"


def test_self_eval_predicates_mirror_adaptive() -> None:
    assert self_eval_row_is_negative(
        decisive=True, expectancy_currency=-1.0, profit_factor=1.2
    )
    assert self_eval_row_is_negative(
        decisive=True, expectancy_currency=1.0, profit_factor=0.5
    )
    assert not self_eval_row_is_negative(
        decisive=False, expectancy_currency=-1.0, profit_factor=0.5
    )
    assert self_eval_row_is_recovered(
        decisive=True, expectancy_currency=1.0, profit_factor=1.10
    )
    assert not self_eval_row_is_recovered(
        decisive=True, expectancy_currency=1.0, profit_factor=1.05
    )


def test_should_emit_self_eval_edges() -> None:
    state = PortfolioFeedbackState()
    keys = ["st-1", "v1"]
    assert should_emit_self_eval_negative(state, keys, unhealthy=True) is True
    assert should_emit_self_eval_recovered(state, keys, recovered=True) is False
    state.buy_frozen.add("st-1")
    assert should_emit_self_eval_negative(state, keys, unhealthy=True) is False
    assert should_emit_self_eval_recovered(state, keys, recovered=True) is True


def test_dia_d_verdict_mapper() -> None:
    refuted = dia_d_verdict_to_signal(
        verdict="REFUTED", instrument_id="AAPL", evidence_count=5, detail="neg"
    )
    assert refuted is not None
    assert refuted.kind == "dia_d_refuted"
    supported = dia_d_verdict_to_signal(
        verdict="OOS_SUPPORTED", instrument_id="AAPL", evidence_count=20
    )
    assert supported is not None
    assert supported.kind == "dia_d_confirmed"
    assert dia_d_verdict_to_signal(verdict="MIXED", instrument_id="AAPL", evidence_count=10) is None
    assert (
        dia_d_verdict_to_signal(verdict="NOT_MEASURED", instrument_id="AAPL", evidence_count=2)
        is None
    )
    assert dia_d_verdict_to_signal(verdict="CONFIRMED", instrument_id="AAPL", evidence_count=5) is None


def test_feedback_signals_from_dia_d_artifact() -> None:
    signals = feedback_signals_from_dia_d_artifact(
        {
            "values": [
                {
                    "symbol": "AAPL",
                    "verdict": "REFUTED",
                    "measuredCycles": 8,
                    "verdictReason": "negative_expectancy",
                    "evidenceQuality": "PRELIMINARY",
                },
                {"symbol": "MSFT", "verdict": "MIXED", "measuredCycles": 12},
                {"symbol": "GOOG", "verdict": "OOS_SUPPORTED", "measuredCycles": 22},
            ],
            "cycles": [
                {"symbol": "AAPL", "strategyVersion": "sv-aapl"},
                {"symbol": "GOOG", "strategyVersion": "sv-goog"},
            ],
        }
    )
    kinds = {s.instrument_id: s.kind for s in signals}
    assert kinds == {"AAPL": "dia_d_refuted", "GOOG": "dia_d_confirmed"}
    aapl = next(s for s in signals if s.instrument_id == "AAPL")
    assert aapl.strategy_version == "sv-aapl"
    assert aapl.evidence_count == 8
    assert aapl.detail and "negative_expectancy" in aapl.detail


def test_should_emit_dia_d_weight_gates() -> None:
    state = PortfolioFeedbackState()
    assert should_emit_dia_d_refuted(state, ["AAPL"]) is True
    assert should_emit_dia_d_confirmed(state, ["AAPL"]) is True
    state.weights["AAPL"] = 0.85
    assert should_emit_dia_d_refuted(state, ["AAPL"]) is False
    assert should_emit_dia_d_confirmed(state, ["AAPL"]) is True
    state.weights["AAPL"] = 1.15
    assert should_emit_dia_d_confirmed(state, ["AAPL"]) is False


@pytest.mark.asyncio
async def test_emit_feedback_for_account_persist_false() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    state = PortfolioFeedbackState()
    result = await emit_feedback_for_account(
        None,
        account_id="acc",
        policy=policy,
        signal=FeedbackSignalEvent(
            kind="self_eval_negative",
            instrument_id="i1",
            strategy_definition_id="st-1",
        ),
        state=state,
        persist=False,
    )
    assert result.actions[0].kind == "buy_freeze"
    assert result.actions[0].applied is True
    assert "st-1" in result.state.buy_frozen


@pytest.mark.asyncio
async def test_apply_dia_d_artifact_feedback_persist_false() -> None:
    """Track C: artefacto REFUTED + OOS_SUPPORTED → reweight en memoria (persist=False)."""
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    state = PortfolioFeedbackState()
    summary = await apply_dia_d_artifact_feedback(
        None,
        account_id="acc",
        policy=policy,
        artifact={
            "values": [
                {"symbol": "AAPL", "verdict": "REFUTED", "measuredCycles": 8},
                {"symbol": "GOOG", "verdict": "OOS_SUPPORTED", "measuredCycles": 22},
            ],
            "cycles": [
                {"symbol": "AAPL", "strategyVersion": "sv-aapl"},
                {"symbol": "GOOG", "strategyVersion": "sv-goog"},
            ],
        },
        state=state,
        persist=False,
    )
    assert summary.signals == 2
    assert summary.emitted == 2
    assert summary.skipped == 0
    assert summary.failed == 0
    kinds = {a.kind for a in summary.actions}
    assert "reweight_down" in kinds
    assert "reweight_up" in kinds
    assert state.weight_for("sv-aapl") < 1.0
    assert state.weight_for("sv-goog") > 1.0


@pytest.mark.asyncio
async def test_apply_dia_d_artifact_feedback_mixed_does_not_emit() -> None:
    """MIXED / NOT_MEASURED / CONFIRMED no generan señales ni mutan pesos."""
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    state = PortfolioFeedbackState()
    summary = await apply_dia_d_artifact_feedback(
        None,
        account_id="acc",
        policy=policy,
        artifact={
            "values": [
                {"symbol": "MSFT", "verdict": "MIXED", "measuredCycles": 12},
                {"symbol": "IBM", "verdict": "NOT_MEASURED", "measuredCycles": 0},
                {"symbol": "ORCL", "verdict": "CONFIRMED", "measuredCycles": 9},
            ],
        },
        state=state,
        persist=False,
    )
    assert summary.signals == 0
    assert summary.emitted == 0
    assert summary.actions == ()
    assert state.weights == {}


@pytest.mark.asyncio
async def test_apply_dia_d_artifact_feedback_skips_already_reweighted() -> None:
    """Predicado de transición: peso ya bajado ⇒ skip, no segundo step."""
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "governed"})
    state = PortfolioFeedbackState(weights={"AAPL": 0.85})
    summary = await apply_dia_d_artifact_feedback(
        None,
        account_id="acc",
        policy=policy,
        artifact={
            "values": [
                {"symbol": "AAPL", "verdict": "REFUTED", "measuredCycles": 8},
            ],
        },
        state=state,
        persist=False,
    )
    assert summary.signals == 1
    assert summary.emitted == 0
    assert summary.skipped == 1
    assert state.weight_for("AAPL") == pytest.approx(0.85)


def test_rehydrate_advisory_relab_pending() -> None:
    state = rehydrate_feedback_state(
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "relab",
                "applied": False,
                "signal": "vigilance_degraded",
                "instrumentId": "i1",
                "payload": {},
            }
        ]
    )
    assert "i1" in state.pending_relab


# ── Consumidor pending_relab (2.11.206) ───────────────────────────────────────


def test_clear_pending_relab_and_peek() -> None:
    state = PortfolioFeedbackState(pending_relab={"ZZZ", "AAA"})
    assert peek_pending_relab_one(state) == "AAA"
    assert clear_pending_relab(state, "AAA") is True
    assert "AAA" not in state.pending_relab
    assert clear_pending_relab(state, "AAA") is False
    assert peek_pending_relab_one(state) == "ZZZ"
    assert clear_pending_relab(state, "  ") is False
    assert peek_pending_relab_one(PortfolioFeedbackState()) is None


def test_pending_relab_failures_snapshot_round_trip() -> None:
    src = PortfolioFeedbackState(
        pending_relab={"AAA", "BBB"},
        pending_relab_failures={"AAA": 2},
    )
    snap = src.to_snapshot()
    assert snap["pendingRelabFailures"] == {"AAA": 2}
    restored = PortfolioFeedbackState.from_snapshot(snap)
    assert restored.pending_relab == {"AAA", "BBB"}
    assert restored.pending_relab_failures == {"AAA": 2}
    empty = PortfolioFeedbackState.from_snapshot({"pendingRelab": ["X"]})
    assert empty.pending_relab_failures == {}


def test_peek_skips_exhausted_pending_relab_failures() -> None:
    state = PortfolioFeedbackState(
        pending_relab={"AAA", "BBB"},
        pending_relab_failures={"AAA": PENDING_RELAB_MAX_FAILURES},
    )
    assert peek_pending_relab_one(state) == "BBB"
    state.pending_relab_failures["BBB"] = PENDING_RELAB_MAX_FAILURES
    assert peek_pending_relab_one(state) is None


def test_bump_and_clear_resets_pending_relab_failures() -> None:
    state = PortfolioFeedbackState(pending_relab={"AAA"})
    assert bump_pending_relab_failure(state, "AAA") == 1
    assert bump_pending_relab_failure(state, "missing") is None
    assert clear_pending_relab(state, "AAA") is True
    assert state.pending_relab_failures == {}


@pytest.mark.asyncio
async def test_record_pending_relab_failure_increments() -> None:
    state = PortfolioFeedbackState(pending_relab={"AAA", "BBB"})
    audit = FeedbackAuditLog()
    first = await record_pending_relab_failure(
        None,
        account_id="acc",
        instrument_id="AAA",
        state=state,
        audit=audit,
        persist=False,
    )
    assert first is not None
    assert first.failures == 1
    assert state.pending_relab_failures["AAA"] == 1
    assert "AAA" in state.pending_relab
    assert audit.entries[-1]["action"] == "relab_lab_failed"
    miss = await record_pending_relab_failure(
        None,
        account_id="acc",
        instrument_id="ZZZ",
        state=state,
        persist=False,
    )
    assert miss is None


def test_rehydrate_relab_lab_failed_bumps_failures() -> None:
    state = rehydrate_feedback_state(
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "relab",
                "applied": False,
                "signal": "vigilance_degraded",
                "instrumentId": "i1",
                "payload": {},
            },
            {
                "id": "e2",
                "createdAt": "2026-01-01T11:00:00+00:00",
                "action": "relab_lab_failed",
                "applied": True,
                "signal": "relab_lab_failed",
                "instrumentId": "i1",
                "payload": {},
            },
            {
                "id": "e3",
                "createdAt": "2026-01-01T12:00:00+00:00",
                "action": "relab_lab_failed",
                "applied": False,
                "signal": "relab_lab_failed",
                "instrumentId": "i1",
                "payload": {},
            },
        ]
    )
    assert "i1" in state.pending_relab
    assert state.pending_relab_failures["i1"] == 2


def test_rehydrate_relab_after_failures_resets_counter() -> None:
    """R2/R3: un relab posterior (nueva vigilancia) deja failures=0."""
    state = rehydrate_feedback_state(
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "relab",
                "applied": True,
                "signal": "vigilance_degraded",
                "instrumentId": "i1",
                "payload": {},
            },
            {
                "id": "e2",
                "createdAt": "2026-01-01T11:00:00+00:00",
                "action": "relab_lab_failed",
                "applied": True,
                "signal": "relab_lab_failed",
                "instrumentId": "i1",
                "payload": {},
            },
            {
                "id": "e3",
                "createdAt": "2026-01-01T12:00:00+00:00",
                "action": "relab_lab_failed",
                "applied": True,
                "signal": "relab_lab_failed",
                "instrumentId": "i1",
                "payload": {},
            },
            {
                "id": "e4",
                "createdAt": "2026-01-01T13:00:00+00:00",
                "action": "relab_lab_failed",
                "applied": True,
                "signal": "relab_lab_failed",
                "instrumentId": "i1",
                "payload": {},
            },
            {
                "id": "e5",
                "createdAt": "2026-01-01T14:00:00+00:00",
                "action": "relab",
                "applied": True,
                "signal": "vigilance_degraded",
                "instrumentId": "i1",
                "payload": {},
            },
        ]
    )
    assert "i1" in state.pending_relab
    assert state.pending_relab_failures.get("i1", 0) == 0


def test_rehydrate_clear_pending_relab_audit() -> None:
    state = rehydrate_feedback_state(
        [
            {
                "id": "e1",
                "createdAt": "2026-01-01T10:00:00+00:00",
                "action": "relab",
                "applied": False,
                "signal": "vigilance_degraded",
                "instrumentId": "i1",
                "payload": {},
            },
            {
                "id": "e1b",
                "createdAt": "2026-01-01T10:30:00+00:00",
                "action": "relab_lab_failed",
                "applied": True,
                "signal": "relab_lab_failed",
                "instrumentId": "i1",
                "payload": {},
            },
            {
                "id": "e2",
                "createdAt": "2026-01-01T11:00:00+00:00",
                "action": "clear_pending_relab",
                "applied": True,
                "signal": "relab_enqueued",
                "instrumentId": "i1",
                "payload": {},
            },
        ]
    )
    assert state.pending_relab == set()
    assert state.pending_relab_failures == {}


@pytest.mark.asyncio
async def test_relab_enqueued_signal_clears_pending() -> None:
    policy = policy_from_dict("acc", {"enabled": True, "feedbackMode": "advisory"})
    state = PortfolioFeedbackState(pending_relab={"i1", "i2"})
    audit = FeedbackAuditLog()
    actions = await apply_feedback_signal(
        policy=policy,
        signal=FeedbackSignalEvent(kind="relab_enqueued", instrument_id="i1"),
        state=state,
        audit=audit,
    )
    assert actions[0].kind == "clear_pending_relab"
    assert actions[0].applied is True
    assert "i1" not in state.pending_relab
    assert "i2" in state.pending_relab
    assert audit.entries[-1]["action"] == "clear_pending_relab"
    assert audit.entries[-1]["signal"] == "relab_enqueued"


@pytest.mark.asyncio
async def test_consume_pending_relab_one_takes_and_clears() -> None:
    state = PortfolioFeedbackState(pending_relab={"BBB", "AAA"})
    audit = FeedbackAuditLog()
    first = await consume_pending_relab_one(
        None,
        account_id="acc",
        state=state,
        audit=audit,
        persist=False,
    )
    assert first is not None
    assert first.instrument_id == "AAA"
    assert first.action.kind == "clear_pending_relab"
    assert first.action.applied is True
    assert "AAA" not in state.pending_relab
    assert "BBB" in state.pending_relab
    assert audit.entries[-1]["reason"] == "relab_enqueued"

    second = await consume_pending_relab_one(
        None,
        account_id="acc",
        state=state,
        instrument_id="AAA",
        persist=False,
    )
    assert second is None  # ya no pendiente → no double-clear

    third = await consume_pending_relab_one(
        None,
        account_id="acc",
        state=state,
        persist=False,
    )
    assert third is not None
    assert third.instrument_id == "BBB"
    assert state.pending_relab == set()

"""Tests del CLI de limpieza del feedback DÍA-D antiguo (H1)."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
from types import SimpleNamespace
from typing import Any

import pytest

_SCRIPTS = pathlib.Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))


def _load(name: str) -> Any:
    path = _SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def cleanup() -> Any:
    return _load("dia_d_bbva_feedback_cleanup")


BBVA_ID = "cmvqgdwcw0001xn4gctx3pvn0"
LEGACY_PRESET = "preset:price_above_sma200"


def _event(
    event_id: str,
    *,
    account_id: str = "acc-1",
    instrument_id: str = BBVA_ID,
    detail: str,
    action: str,
    applied: bool = True,
    signal: str = "dia_d_refuted",
    strategy_definition_id: str | None = None,
    weight_multiplier: float | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"detail": detail, "strategyVersion": None}
    if weight_multiplier is not None:
        payload["weightMultiplier"] = weight_multiplier
    return {
        "id": event_id,
        "accountId": account_id,
        "signal": signal,
        "action": action,
        "applied": applied,
        "reason": "test",
        "instrumentId": instrument_id,
        "strategyDefinitionId": strategy_definition_id,
        "payload": payload,
        "createdAt": f"2026-12-21T10:0{event_id[-1]}:00+00:00",
    }


def _events() -> list[dict[str, Any]]:
    return [
        _event(
            "e1",
            detail="dia_d_study:run-bbva:counterfactual",
            action="buy_freeze",
            strategy_definition_id=LEGACY_PRESET,
        ),
        _event(
            "e2",
            detail="dia_d_study:run-bbva:walk_forward",
            action="relab",
            applied=False,
            signal="vigilance_degraded",
            strategy_definition_id=LEGACY_PRESET,
        ),
        _event(
            "e3",
            detail="dia_d_study:run-bbva:counterfactual",
            action="reweight_down",
            strategy_definition_id=LEGACY_PRESET,
            weight_multiplier=0.85,
        ),
        _event(
            "e4",
            instrument_id="other-id",
            detail="dia_d_study:run-other:counterfactual",
            action="buy_freeze",
            strategy_definition_id="preset:other_preset",
        ),
        _event(
            "e5",
            detail="auto_feedback:manual",
            action="reweight_down",
            signal="self_eval_negative",
            weight_multiplier=0.9,
        ),
        _event(
            "e6",
            detail="dia_d_study:run-bbva:counterfactual",
            action="buy_freeze",
            strategy_definition_id=None,
        ),
    ]


def test_filter_selects_only_legacy_study_feedback_for_scope(cleanup: Any) -> None:
    events = _events()
    events.append(
        _event(
            "e9",
            account_id="acc-2",
            detail="dia_d_study:run-bbva:counterfactual",
            action="buy_freeze",
            strategy_definition_id=LEGACY_PRESET,
        )
    )
    selected = cleanup.select_study_feedback_events(
        events,
        account_id="acc-1",
        instrument_id=BBVA_ID,
    )
    assert [row["id"] for row in selected] == ["e1", "e2", "e3"]

    only_run = cleanup.select_study_feedback_events(
        events,
        account_id="acc-1",
        instrument_id=BBVA_ID,
        run_ids=["run-bbva"],
    )
    assert [row["id"] for row in only_run] == ["e1", "e2", "e3"]

    other_run = cleanup.select_study_feedback_events(
        events,
        account_id="acc-1",
        instrument_id=BBVA_ID,
        run_ids=["run-other"],
    )
    assert other_run == []


def test_filter_excludes_new_instrument_scoped_study_event(cleanup: Any) -> None:
    events = _events()
    matched = cleanup.select_study_feedback_events(
        events,
        account_id="acc-1",
        instrument_id=BBVA_ID,
    )
    matched_ids = {str(row["id"]) for row in matched}
    assert "e6" not in matched_ids
    assert cleanup.study_scope_is_preset(events[-1]) is False
    assert cleanup.matches_cleanup_filter(
        events[-1],
        account_id="acc-1",
        instrument_id=BBVA_ID,
    ) is False


def test_filter_preserves_other_instrument_with_same_preset(cleanup: Any) -> None:
    events = _events()
    events.append(
        _event(
            "e7",
            instrument_id="other-id",
            detail="dia_d_study:run-shared:counterfactual",
            action="reweight_down",
            strategy_definition_id=LEGACY_PRESET,
            weight_multiplier=0.7,
        )
    )
    selected = cleanup.select_study_feedback_events(
        events,
        account_id="acc-1",
        instrument_id=BBVA_ID,
    )
    assert [row["id"] for row in selected] == ["e1", "e2", "e3"]
    preserved = cleanup.summarize_preserved_events(
        events, {str(row["id"]) for row in selected}
    )
    assert preserved["ids"] == ["e4", "e5", "e6", "e7"]
    assert preserved["byInstrument"] == {"other-id": 2, BBVA_ID: 2}
    assert preserved["byOrigin"] == {"auto_feedback": 1, "dia_d_study": 3}


def test_parser_defaults_to_dry_run_and_accepts_repeatable_run_ids(
    cleanup: Any,
) -> None:
    args = cleanup._parse_args(["--account-id", "acc-1"])
    assert args.apply is False
    assert args.instrument_id == BBVA_ID
    assert args.run_id == []

    applied = cleanup._parse_args(
        [
            "--account-id",
            "acc-1",
            "--apply",
            "--run-id",
            "run-a",
            "--run-id",
            "run-b",
        ]
    )
    assert applied.apply is True
    assert applied.run_id == ["run-a", "run-b"]


@pytest.mark.asyncio
async def test_dry_run_reports_plan_without_writing(
    cleanup: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application import portfolio_auto_feedback as feedback

    events = _events()
    current = feedback.rehydrate_feedback_state(events)
    upsert_calls: list[dict[str, Any]] = []

    async def _list_all(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return events

    async def _load_snapshot(*_a: Any, **_k: Any) -> Any:
        return current

    async def _upsert(*_a: Any, **kwargs: Any) -> None:
        upsert_calls.append(kwargs)

    monkeypatch.setattr(
        feedback, "list_all_feedback_events_chronological", _list_all
    )
    monkeypatch.setattr(feedback, "load_feedback_state_snapshot", _load_snapshot)
    monkeypatch.setattr(feedback, "upsert_feedback_state_snapshot", _upsert)

    class _ForbiddenSession:
        async def execute(self, *_a: Any, **_k: Any) -> Any:
            raise AssertionError("dry-run no debe ejecutar SQL")

        async def commit(self) -> None:
            raise AssertionError("dry-run no debe hacer commit")

    report = await cleanup.run_cleanup(
        _ForbiddenSession(),
        account_id="acc-1",
        instrument_id=BBVA_ID,
        apply=False,
    )
    assert report["dryRun"] is True
    assert report["applied"] is False
    assert report["changePlan"]["deleteEventIds"] == ["e1", "e2", "e3"]
    assert report["changePlan"]["deleteCount"] == 3
    assert report["changePlan"]["remainingEventCount"] == 3
    assert report["actions"] == {
        "buy_freeze": 1,
        "relab": 1,
        "reweight_down": 1,
    }
    assert report["changePlan"]["foldedThroughEventId"] == "e6"
    assert report["changePlan"]["stateChanged"] is True
    assert report["reconciliation"] is None
    assert report["preservedEvents"]["count"] == 3
    assert report["preservedEvents"]["ids"] == ["e4", "e5", "e6"]
    assert report["preservedEvents"]["byOrigin"] == {
        "auto_feedback": 1,
        "dia_d_study": 2,
    }
    assert "presets" in report["sharedPresetNote"]
    assert LEGACY_PRESET in report["currentState"]["buyFrozen"]
    assert LEGACY_PRESET in report["currentState"]["weights"]
    assert LEGACY_PRESET not in report["plannedState"]["buyFrozen"]
    assert LEGACY_PRESET not in report["plannedState"]["weights"]
    assert "preset:other_preset" in report["plannedState"]["buyFrozen"]
    assert BBVA_ID in report["plannedState"]["buyFrozen"]
    assert report["plannedState"]["weights"] == {BBVA_ID: pytest.approx(0.9)}
    assert report["plannedState"]["pendingRelab"] == []
    assert upsert_calls == []


@pytest.mark.asyncio
async def test_apply_deletes_only_matched_and_rebuilds_state(
    cleanup: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application import portfolio_auto_feedback as feedback

    events = _events()
    current = feedback.rehydrate_feedback_state(events)
    executed: list[Any] = []
    upsert_calls: list[dict[str, Any]] = []
    lock_calls: list[dict[str, Any]] = []
    reconcile_calls: list[dict[str, Any]] = []
    writable_checks: list[bool] = []
    commits = 0

    async def _list_all(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return events

    async def _load_state(*_a: Any, **kwargs: Any) -> Any:
        lock_calls.append(kwargs)
        return current

    async def _upsert(*_a: Any, **kwargs: Any) -> None:
        upsert_calls.append(kwargs)

    async def _ensure_writable(*_a: Any, **_k: Any) -> None:
        writable_checks.append(True)

    async def _reconcile(*_a: Any, **kwargs: Any) -> dict[str, Any]:
        reconcile_calls.append(kwargs)
        return {"ok": True, "checks": {"deletedEventsAbsent": True}}

    monkeypatch.setattr(
        feedback, "list_all_feedback_events_chronological", _list_all
    )
    monkeypatch.setattr(feedback, "load_feedback_state", _load_state)
    monkeypatch.setattr(feedback, "upsert_feedback_state_snapshot", _upsert)
    monkeypatch.setattr(cleanup, "ensure_writable_transaction", _ensure_writable)
    monkeypatch.setattr(cleanup, "reconcile_after_apply", _reconcile)

    class _FakeSession:
        async def execute(self, statement: Any, *_a: Any, **_k: Any) -> Any:
            executed.append(statement)
            return SimpleNamespace(rowcount=3)

        async def commit(self) -> None:
            nonlocal commits
            commits += 1
            assert reconcile_calls, "la reconciliación debe ocurrir antes del commit"

        async def rollback(self) -> None:
            raise AssertionError("un apply reconciliado no debe hacer rollback")

    report = await cleanup.run_cleanup(
        _FakeSession(),
        account_id="acc-1",
        instrument_id=BBVA_ID,
        apply=True,
    )
    assert report["applied"] is True
    assert report["dryRun"] is False
    assert writable_checks == [True]
    assert lock_calls == [{"account_id": "acc-1", "for_update": True}]
    assert commits == 1
    assert len(executed) == 1
    compiled = executed[0].compile()
    params: list[Any] = []
    for value in compiled.params.values():
        if isinstance(value, (list, tuple, set)):
            params.extend(value)
        else:
            params.append(value)
    assert "acc-1" in params
    assert {"e1", "e2", "e3"} <= set(params)
    assert "e4" not in params
    assert "e5" not in params
    assert "e6" not in params

    assert len(upsert_calls) == 1
    call = upsert_calls[0]
    assert call["account_id"] == "acc-1"
    assert call["folded_through_event_id"] == "e6"
    state = call["state"]
    assert LEGACY_PRESET not in state.buy_frozen
    assert LEGACY_PRESET not in state.weights
    assert "preset:other_preset" in state.buy_frozen
    assert BBVA_ID in state.buy_frozen
    assert state.weights[BBVA_ID] == pytest.approx(0.9)
    assert state.pending_relab == set()

    assert len(reconcile_calls) == 1
    reconcile_call = reconcile_calls[0]
    assert reconcile_call["account_id"] == "acc-1"
    assert reconcile_call["instrument_id"] == BBVA_ID
    assert reconcile_call["deleted_ids"] == ["e1", "e2", "e3"]
    assert reconcile_call["preserved_ids"] == ["e4", "e5", "e6"]
    assert reconcile_call["expected_folded_through"] == "e6"
    assert reconcile_call["expected_state"].to_snapshot() == state.to_snapshot()
    assert report["reconciliation"] == {
        "ok": True,
        "checks": {"deletedEventsAbsent": True},
    }


@pytest.mark.asyncio
async def test_apply_without_matches_is_a_noop(
    cleanup: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application import portfolio_auto_feedback as feedback

    events = _events()
    current = feedback.rehydrate_feedback_state(events)
    upsert_calls: list[dict[str, Any]] = []
    reconcile_calls: list[dict[str, Any]] = []
    rollbacks = 0

    async def _list_all(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return events

    async def _load_state(*_a: Any, **_k: Any) -> Any:
        return current

    async def _upsert(*_a: Any, **kwargs: Any) -> None:
        upsert_calls.append(kwargs)

    async def _ensure_writable(*_a: Any, **_k: Any) -> None:
        return None

    async def _reconcile(*_a: Any, **kwargs: Any) -> dict[str, Any]:
        reconcile_calls.append(kwargs)
        return {"ok": True}

    monkeypatch.setattr(
        feedback, "list_all_feedback_events_chronological", _list_all
    )
    monkeypatch.setattr(feedback, "load_feedback_state", _load_state)
    monkeypatch.setattr(feedback, "upsert_feedback_state_snapshot", _upsert)
    monkeypatch.setattr(cleanup, "ensure_writable_transaction", _ensure_writable)
    monkeypatch.setattr(cleanup, "reconcile_after_apply", _reconcile)

    class _ForbiddenSession:
        async def execute(self, *_a: Any, **_k: Any) -> Any:
            raise AssertionError("sin coincidencias no debe borrar")

        async def commit(self) -> None:
            raise AssertionError("sin coincidencias no debe hacer commit")

        async def rollback(self) -> None:
            nonlocal rollbacks
            rollbacks += 1

    report = await cleanup.run_cleanup(
        _ForbiddenSession(),
        account_id="acc-1",
        instrument_id=BBVA_ID,
        run_ids=["run-inexistente"],
        apply=True,
    )
    assert report["mode"] == "apply"
    assert report["applied"] is False
    assert report["changePlan"]["deleteCount"] == 0
    assert report["reconciliation"] is None
    assert upsert_calls == []
    assert reconcile_calls == []
    assert rollbacks == 1


@pytest.mark.asyncio
async def test_apply_delete_count_mismatch_aborts_without_commit_or_upsert(
    cleanup: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application import portfolio_auto_feedback as feedback

    events = _events()
    upsert_calls: list[dict[str, Any]] = []

    async def _list_all(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return events

    async def _load_state(*_a: Any, **_k: Any) -> Any:
        return feedback.rehydrate_feedback_state(events)

    async def _upsert(*_a: Any, **kwargs: Any) -> None:
        upsert_calls.append(kwargs)

    async def _ensure_writable(*_a: Any, **_k: Any) -> None:
        return None

    monkeypatch.setattr(
        feedback, "list_all_feedback_events_chronological", _list_all
    )
    monkeypatch.setattr(feedback, "load_feedback_state", _load_state)
    monkeypatch.setattr(feedback, "upsert_feedback_state_snapshot", _upsert)
    monkeypatch.setattr(cleanup, "ensure_writable_transaction", _ensure_writable)

    class _FakeSession:
        async def execute(self, *_a: Any, **_k: Any) -> Any:
            return SimpleNamespace(rowcount=2)

        async def commit(self) -> None:
            raise AssertionError("un borrado incompleto no debe commitear")

    with pytest.raises(RuntimeError, match="Borrado incompleto"):
        await cleanup.run_cleanup(
            _FakeSession(),
            account_id="acc-1",
            instrument_id=BBVA_ID,
            apply=True,
        )
    assert upsert_calls == []


@pytest.mark.asyncio
async def test_writable_transaction_guard_rejects_readonly(
    cleanup: Any,
) -> None:
    class _ReadOnlySession:
        async def execute(self, *_a: Any, **_k: Any) -> Any:
            return SimpleNamespace(scalar_one=lambda: "on")

    with pytest.raises(RuntimeError, match="transaction_read_only=on"):
        await cleanup.ensure_writable_transaction(_ReadOnlySession())

    class _WritableSession:
        async def execute(self, *_a: Any, **_k: Any) -> Any:
            return SimpleNamespace(scalar_one=lambda: "off")

    await cleanup.ensure_writable_transaction(_WritableSession())


@pytest.mark.asyncio
async def test_apply_reconcile_failure_rolls_back_without_commit(
    cleanup: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application import portfolio_auto_feedback as feedback

    events = _events()
    current = feedback.rehydrate_feedback_state(events)
    commits = 0
    rollbacks = 0

    async def _list_all(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return events

    async def _load_state(*_a: Any, **_k: Any) -> Any:
        return current

    async def _upsert(*_a: Any, **_k: Any) -> None:
        return None

    async def _ensure_writable(*_a: Any, **_k: Any) -> None:
        return None

    async def _lock(*_a: Any, **_k: Any) -> None:
        return None

    async def _reconcile(*_a: Any, **_k: Any) -> dict[str, Any]:
        return {"ok": False, "checks": {"deletedEventsAbsent": False}}

    monkeypatch.setattr(
        feedback, "list_all_feedback_events_chronological", _list_all
    )
    monkeypatch.setattr(feedback, "load_feedback_state", _load_state)
    monkeypatch.setattr(feedback, "upsert_feedback_state_snapshot", _upsert)
    monkeypatch.setattr(cleanup, "ensure_writable_transaction", _ensure_writable)
    monkeypatch.setattr(cleanup, "reconcile_after_apply", _reconcile)
    if hasattr(cleanup, "lock_feedback_account"):
        monkeypatch.setattr(cleanup, "lock_feedback_account", _lock)

    class _FakeSession:
        async def execute(self, *_a: Any, **_k: Any) -> Any:
            return SimpleNamespace(rowcount=3)

        async def commit(self) -> None:
            nonlocal commits
            commits += 1

        async def rollback(self) -> None:
            nonlocal rollbacks
            rollbacks += 1

    with pytest.raises(RuntimeError, match="Reconciliación fallida"):
        await cleanup.run_cleanup(
            _FakeSession(),
            account_id="acc-1",
            instrument_id=BBVA_ID,
            apply=True,
        )
    assert commits == 0
    assert rollbacks == 1


@pytest.mark.asyncio
async def test_reconcile_after_apply_ok(
    cleanup: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application import portfolio_auto_feedback as feedback

    initial = _events()
    after_events = [event for event in initial if event["id"] not in {"e1", "e2", "e3"}]
    expected = feedback.rehydrate_feedback_state(after_events)

    async def _list_all(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return after_events

    async def _load_snapshot(*_a: Any, **_k: Any) -> Any:
        return feedback.rehydrate_feedback_state(after_events)

    async def _cursor(*_a: Any, **_k: Any) -> str:
        return "e6"

    monkeypatch.setattr(
        feedback, "list_all_feedback_events_chronological", _list_all
    )
    monkeypatch.setattr(feedback, "load_feedback_state_snapshot", _load_snapshot)
    monkeypatch.setattr(cleanup, "load_snapshot_cursor", _cursor)

    result = await cleanup.reconcile_after_apply(
        object(),
        account_id="acc-1",
        instrument_id=BBVA_ID,
        run_ids=[],
        deleted_ids=["e1", "e2", "e3"],
        preserved_ids=["e4", "e5", "e6"],
        expected_state=expected,
        expected_folded_through="e6",
    )
    assert result["ok"] is True
    assert all(result["checks"].values()) is True
    assert result["missingDeletedEventIds"] == []
    assert result["missingPreservedEventIds"] == []
    assert result["residualTargetEventIds"] == []
    assert result["remainingHistoricalEventsForInstrumentCount"] == 0
    assert result["foldedThroughEventId"] == "e6"
    assert result["expectedFoldedThroughEventId"] == "e6"
    assert result["snapshotState"] == result["refoldedState"]
    assert result["snapshotState"] == result["plannedState"]


@pytest.mark.asyncio
async def test_reconcile_after_apply_detects_residual_target_event(
    cleanup: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application import portfolio_auto_feedback as feedback

    initial = _events()
    preserved = [event for event in initial if event["id"] not in {"e1", "e2", "e3"}]
    residual = _event(
        "e9",
        detail="dia_d_study:run-bbva:counterfactual",
        action="buy_freeze",
        strategy_definition_id=LEGACY_PRESET,
    )
    after_events = [*preserved, residual]
    expected = feedback.rehydrate_feedback_state(preserved)
    after_state = feedback.rehydrate_feedback_state(after_events)

    async def _list_all(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return after_events

    async def _load_snapshot(*_a: Any, **_k: Any) -> Any:
        return after_state

    async def _cursor(*_a: Any, **_k: Any) -> str:
        return "e9"

    monkeypatch.setattr(
        feedback, "list_all_feedback_events_chronological", _list_all
    )
    monkeypatch.setattr(feedback, "load_feedback_state_snapshot", _load_snapshot)
    monkeypatch.setattr(cleanup, "load_snapshot_cursor", _cursor)

    result = await cleanup.reconcile_after_apply(
        object(),
        account_id="acc-1",
        instrument_id=BBVA_ID,
        run_ids=[],
        deleted_ids=["e1", "e2", "e3"],
        preserved_ids=["e4", "e5", "e6"],
        expected_state=expected,
        expected_folded_through="e6",
    )
    assert result["ok"] is False
    assert result["checks"]["noResidualTargetEvents"] is False
    assert result["checks"]["snapshotMatchesPlanned"] is False
    assert result["checks"]["foldedThroughMatches"] is False
    assert result["residualTargetEventIds"] == ["e9"]
    assert result["remainingHistoricalEventsForInstrumentIds"] == ["e9"]
    assert result["remainingHistoricalEventsForInstrumentCount"] == 1


@pytest.mark.asyncio
async def test_run_uses_readonly_database_for_dry_run(
    cleanup: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: dict[str, Any] = {}

    class _SessionContext:
        async def __aenter__(self) -> Any:
            return object()

        async def __aexit__(self, *_a: Any) -> bool:
            return False

    class _Engine:
        async def dispose(self) -> None:
            calls["disposed"] = True

    def _readonly() -> tuple[Any, Any]:
        calls["readonly"] = True
        return _Engine(), lambda: _SessionContext()

    async def _fake_cleanup(_session: Any, **kwargs: Any) -> dict[str, Any]:
        calls["cleanup"] = kwargs
        return {"ok": True}

    monkeypatch.setattr(cleanup.audit_common, "create_readonly_database", _readonly)
    monkeypatch.setattr(cleanup, "run_cleanup", _fake_cleanup)

    args = cleanup._parse_args(["--account-id", "acc-1"])
    report = await cleanup._run(args)
    assert report == {"ok": True}
    assert calls["readonly"] is True
    assert calls["disposed"] is True
    assert calls["cleanup"]["apply"] is False
    assert calls["cleanup"]["account_id"] == "acc-1"


@pytest.mark.asyncio
async def test_run_uses_writable_database_for_apply_never_readonly(
    cleanup: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import bolsa_infrastructure.database.session as db_session

    calls: dict[str, Any] = {}
    fake_settings = object()

    class _SessionContext:
        async def __aenter__(self) -> Any:
            return object()

        async def __aexit__(self, *_a: Any) -> bool:
            return False

    class _Engine:
        async def dispose(self) -> None:
            calls["disposed"] = True

    def _readonly() -> tuple[Any, Any]:
        raise AssertionError("--apply no debe usar create_readonly_database")

    def _load_settings() -> Any:
        calls["settings"] = True
        return fake_settings

    def _create_engine(settings: Any) -> Any:
        calls["create_engine_settings"] = settings
        return _Engine()

    def _create_factory(engine: Any) -> Any:
        calls["factory_engine"] = engine
        return lambda: _SessionContext()

    async def _fake_cleanup(_session: Any, **kwargs: Any) -> dict[str, Any]:
        calls["cleanup"] = kwargs
        return {"ok": True, "applied": True, "reconciliation": {"ok": True}}

    monkeypatch.setattr(cleanup.audit_common, "create_readonly_database", _readonly)
    monkeypatch.setattr(cleanup.audit_common, "load_runtime_settings", _load_settings)
    monkeypatch.setattr(db_session, "create_engine", _create_engine)
    monkeypatch.setattr(db_session, "create_session_factory", _create_factory)
    monkeypatch.setattr(cleanup, "run_cleanup", _fake_cleanup)

    args = cleanup._parse_args(["--account-id", "acc-1", "--apply"])
    report = await cleanup._run(args)
    assert report["ok"] is True
    assert calls["settings"] is True
    assert calls["create_engine_settings"] is fake_settings
    assert "factory_engine" in calls
    assert calls["disposed"] is True
    assert calls["cleanup"]["apply"] is True
    assert calls["cleanup"]["account_id"] == "acc-1"


def test_main_exit_code_reflects_apply_reconciliation(
    cleanup: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _failed_run(_args: Any) -> dict[str, Any]:
        return {
            "applied": True,
            "reconciliation": {"ok": False, "checks": {"noResidualTargetEvents": False}},
        }

    monkeypatch.setattr(cleanup, "_run", _failed_run)
    assert cleanup.main(["--account-id", "acc-1", "--apply"]) == 1

    async def _ok_run(_args: Any) -> dict[str, Any]:
        return {"applied": True, "reconciliation": {"ok": True, "checks": {}}}

    monkeypatch.setattr(cleanup, "_run", _ok_run)
    assert cleanup.main(["--account-id", "acc-1", "--apply"]) == 0

    async def _noop_run(_args: Any) -> dict[str, Any]:
        return {"applied": False, "reconciliation": None}

    monkeypatch.setattr(cleanup, "_run", _noop_run)
    assert cleanup.main(["--account-id", "acc-1", "--apply"]) == 0

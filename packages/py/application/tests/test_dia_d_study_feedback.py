"""Realimentación: solo un run certificable escribe operativa."""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_application.dia_d_study_feedback import (
    build_feedback_journal_entries,
    build_open_position_recommendation,
    persist_study_feedback_after_run,
    study_run_is_certifiable,
)


def test_partial_or_short_run_is_not_certifiable() -> None:
    assert study_run_is_certifiable({"usedTradingDays": 36, "dailyCurve": []}) is False
    assert (
        study_run_is_certifiable(
            {
                "studyExperiment": "walk_forward",
                "usedTradingDays": 80,
                "declaredGaps": ["fa_pit_missing"],
                "qualityGate": {"passed": True},
            }
        )
        is False
    )
    assert (
        study_run_is_certifiable(
            {
                "studyExperiment": "walk_forward",
                "usedTradingDays": 200,
                "declaredGaps": [],
                "qualityGate": {"passed": False},
            }
        )
        is False
    )


def test_missing_study_experiment_is_not_certifiable() -> None:
    base = {
        "usedTradingDays": 200,
        "declaredGaps": [],
        "qualityGate": {"passed": True},
    }
    assert study_run_is_certifiable(base) is False
    assert study_run_is_certifiable({**base, "studyExperiment": ""}) is False
    assert study_run_is_certifiable({**base, "studyExperiment": "inventado"}) is False


def _certifiable_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "studyExperiment": "walk_forward",
        "usedTradingDays": 200,
        "requestedTradingDays": 200,
        "truncated": False,
        "dailyCurve": [{"day": f"2025-01-{i:02d}"} for i in range(1, 21)]
        * 10,
        "declaredGaps": [],
        "qualityGate": {"passed": True},
        "windowFallback": {"limited": False},
    }
    payload.update(overrides)
    return payload


def test_long_clean_run_is_certifiable() -> None:
    assert study_run_is_certifiable(_certifiable_payload()) is True
    assert (
        study_run_is_certifiable(
            _certifiable_payload(
                declaredGaps=["pit_instrument_symbol_mismatch"],
            )
        )
        is True
    )


def test_positive_contract_rejects_missing_or_non_passing_quality_gate() -> None:
    base = _certifiable_payload()
    base.pop("qualityGate")
    assert study_run_is_certifiable(base) is False
    assert study_run_is_certifiable(_certifiable_payload(qualityGate=None)) is False
    assert study_run_is_certifiable(_certifiable_payload(qualityGate="ok")) is False
    assert study_run_is_certifiable(_certifiable_payload(qualityGate={})) is False
    assert (
        study_run_is_certifiable(_certifiable_payload(qualityGate={"passed": 1}))
        is False
    )
    assert (
        study_run_is_certifiable(_certifiable_payload(qualityGate={"passed": False}))
        is False
    )


def test_positive_contract_rejects_truncated_and_session_mismatch() -> None:
    assert study_run_is_certifiable(_certifiable_payload(truncated=True)) is False
    missing_truncated = _certifiable_payload()
    missing_truncated.pop("truncated")
    assert study_run_is_certifiable(missing_truncated) is False
    assert (
        study_run_is_certifiable(_certifiable_payload(requestedTradingDays=250))
        is False
    )
    missing_requested = _certifiable_payload()
    missing_requested.pop("requestedTradingDays")
    assert study_run_is_certifiable(missing_requested) is False
    assert (
        study_run_is_certifiable(
            _certifiable_payload(
                usedTradingDays=70,
                requestedTradingDays=70,
                dailyCurve=[{"day": "2025-01-01"}] * 69,
            )
        )
        is False
    )
    assert study_run_is_certifiable(_certifiable_payload(dailyCurve=[])) is False


def test_positive_contract_requires_daily_curve_present() -> None:
    missing = _certifiable_payload()
    missing.pop("dailyCurve")
    assert study_run_is_certifiable(missing) is False
    assert study_run_is_certifiable(_certifiable_payload(dailyCurve=None)) is False


def test_positive_contract_rejects_future_sector_fallback_and_window_limits() -> None:
    assert (
        study_run_is_certifiable(
            _certifiable_payload(
                declaredGaps=["pit_sector_missing_as_of_fallback"],
            )
        )
        is False
    )
    assert (
        study_run_is_certifiable(
            _certifiable_payload(
                bindingContext={"AAA": {"sectorAsOf": "2025-06-01"}},
                effectiveWindow={"t0": "2025-01-01", "t1": "2025-12-31"},
            )
        )
        is False
    )
    assert (
        study_run_is_certifiable(
            _certifiable_payload(windowFallback={"limited": True})
        )
        is False
    )


@pytest.mark.parametrize(
    "gap",
    [
        "quality_history_short",
        "fa_pit_missing",
        "funnel_insufficient_bars",
        "funnel_no_scored_presets",
        "funnel_top3_incomplete",
        "funnel_warmup_sessions",
        "walk_forward_partial",
        "pit_sector_missing",
        "pit_sector_missing_as_of_fallback",
        "strategy_not_resolved",
        "bars_gap_skipped",
        "bars_history_start",
        "bars_history_end",
        "calendar_coverage_start",
        "calendar_coverage_end",
        "max_trading_days_safety_cap",
        "trading_days_truncated_by_max_trading_days",
        "requested_range_clamped_to_available",
        "requested_range_backfill_unavailable",
        "lab_pool_singleton_no_competition",
        "mode_b_without_research_trials",
        "gap_desconocido_nuevo",
    ],
)
def test_positive_contract_rejects_every_invalidating_or_unknown_gap(gap: str) -> None:
    assert study_run_is_certifiable(_certifiable_payload(declaredGaps=[gap])) is False


def test_journal_records_why_and_before_after() -> None:
    entries = build_feedback_journal_entries(
        run_id="run-1",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="walk_forward",
        result={
            "valueVerdict": {
                "verdict": "CONFIRMED",
                "netReturnPct": 4.0,
                "excessVsBuyHoldPct": 1.0,
                "closedRoundTrips": 3,
            },
            "usedTradingDays": 200,
            "studyFunnel": {
                "operating": {"presetKey": "sma_crossover"},
                "top3": [{"presetKey": "sma_crossover"}],
            },
        },
        before={"presetKey": "rsi_mean_reversion"},
    )
    actions = {row["action"] for row in entries}
    assert "reweight_up" in actions
    assert "replace_finalist_1" in actions
    replace = next(row for row in entries if row["action"] == "replace_finalist_1")
    assert replace["before"]["presetKey"] == "rsi_mean_reversion"
    assert replace["after"]["presetKey"] == "sma_crossover"
    assert replace["runId"] == "run-1"
    assert replace["why"]
    assert replace["experiment"] == "walk_forward"


@dataclass
class _Policy:
    feedback_mode: str = "advisory"


class _FakeSession:
    def __init__(self) -> None:
        self.added: list[Any] = []

    def add(self, row: Any) -> None:
        self.added.append(row)

    async def execute(self, *_a: Any, **_k: Any) -> None:
        return None


class _QueryResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> Any:
        return SimpleNamespace(all=lambda: self._rows)


class _JournalQuerySession(_FakeSession):
    """Sesión fake que responde el SELECT de idempotencia con lo ya insertado."""

    async def execute(self, statement: Any, params: Any = None, **_k: Any) -> Any:
        sql = str(statement)
        if "SELECT payload" in sql and isinstance(params, dict):
            run_id = params.get("run_id")
            rows = [
                {"payload": row.kwargs["payload"]}
                for row in self.added
                if row.kwargs.get("run_id") == run_id
            ]
            return _QueryResult(rows)
        return await super().execute(statement, params, **_k)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "result",
    [
        {
            "studyExperiment": "walk_forward",
            "usedTradingDays": 36,
            "declaredGaps": [],
            "qualityGate": {"passed": True},
        },
        {
            "studyExperiment": "walk_forward",
            "usedTradingDays": 80,
            "declaredGaps": ["fa_pit_missing"],
            "qualityGate": {"passed": True},
        },
        {
            "studyExperiment": "walk_forward",
            "usedTradingDays": 200,
            "declaredGaps": [],
            "qualityGate": {"passed": False},
        },
    ],
)
async def test_persist_partial_run_does_not_apply_feedback(
    result: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    apply_calls: list[str] = []

    async def _should_not_apply(**_k: Any) -> list[Any]:
        apply_calls.append("apply")
        return []

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.apply_feedback_signal",
        _should_not_apply,
    )
    session = _FakeSession()
    payload = dict(result)
    entries = await persist_study_feedback_after_run(
        session,
        run_id="run-partial",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="walk_forward",
        result=payload,
    )
    assert entries == []
    assert payload["feedbackApplied"] is False
    assert payload["feedbackSkipReason"] == "run_not_certifiable"
    assert payload["feedbackJournal"] == []
    assert session.added == []
    assert apply_calls == []


@pytest.mark.asyncio
async def test_persist_missing_study_experiment_declares_gap_and_skips(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    apply_calls: list[str] = []

    async def _should_not_apply(**_k: Any) -> list[Any]:
        apply_calls.append("apply")
        return []

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.apply_feedback_signal",
        _should_not_apply,
    )
    session = _FakeSession()
    payload: dict[str, Any] = {
        "usedTradingDays": 200,
        "declaredGaps": [],
        "qualityGate": {"passed": True},
    }
    entries = await persist_study_feedback_after_run(
        session,
        run_id="run-sin-experimento",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="walk_forward",
        result=payload,
    )
    assert entries == []
    assert payload["feedbackApplied"] is False
    assert payload["feedbackSkipReason"] == "study_experiment_missing"
    assert "study_experiment_missing" in payload["declaredGaps"]
    assert payload["feedbackJournal"] == []
    assert session.added == []
    assert apply_calls == []


@pytest.mark.asyncio
async def test_persist_experiment_mismatch_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _should_not_apply(**_k: Any) -> list[Any]:
        return []

    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.apply_feedback_signal",
        _should_not_apply,
    )
    session = _FakeSession()
    payload: dict[str, Any] = {
        "studyExperiment": "counterfactual",
        "usedTradingDays": 200,
        "declaredGaps": [],
        "qualityGate": {"passed": True},
    }
    entries = await persist_study_feedback_after_run(
        session,
        run_id="run-mismatch",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="walk_forward",
        result=payload,
    )
    assert entries == []
    assert payload["feedbackApplied"] is False
    assert payload["feedbackSkipReason"] == "study_experiment_mismatch"
    assert "study_experiment_mismatch" in payload["declaredGaps"]
    assert session.added == []


@pytest.mark.asyncio
async def test_persist_certifiable_run_writes_journal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    apply_calls: list[str] = []
    top_upserts: list[dict[str, Any]] = []

    class _TopRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def get(self, *_a: Any, **_k: Any) -> Any:
            return SimpleNamespace(
                slots=[{"presetKey": "rsi_mean_reversion"}],
                status="active",
            )

        async def upsert(self, **kwargs: Any) -> None:
            top_upserts.append(kwargs)
            return None

    class _PolicyStore:
        def __init__(self, *_a: Any, **_k: Any) -> None:
            pass

        async def load(self, _account_id: str) -> Any:
            return _Policy()

    async def _load_state(*_a: Any, **_k: Any) -> Any:
        return SimpleNamespace()

    async def _apply(**kwargs: Any) -> list[Any]:
        apply_calls.append(str(kwargs["signal"].kind))
        return []

    async def _persist_actions(*_a: Any, **_k: Any) -> None:
        return None

    class _JournalRow:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

    monkeypatch.setattr(
        "bolsa_infrastructure.database.repositories.instrument_strategy_top_repository.SqlAlchemyInstrumentStrategyTopRepository",
        _TopRepo,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _PolicyStore,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load_state,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.apply_feedback_signal",
        _apply,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.persist_feedback_actions",
        _persist_actions,
    )
    monkeypatch.setattr(
        "bolsa_infrastructure.database.models.tables.DiaDStudyFeedbackJournalRow",
        _JournalRow,
    )

    session = _FakeSession()
    result: dict[str, Any] = {
        "studyExperiment": "counterfactual",
        "usedTradingDays": 200,
        "requestedTradingDays": 200,
        "truncated": False,
        "dailyCurve": [{"day": f"d{i}"} for i in range(200)],
        "declaredGaps": [],
        "qualityGate": {"passed": True},
        "windowFallback": {"limited": False},
        "valueVerdict": {
            "verdict": "CONFIRMED",
            "netReturnPct": 4.0,
            "excessVsBuyHoldPct": 1.0,
            "closedRoundTrips": 3,
        },
        "studyFunnel": {
            "operating": {"presetKey": "sma_crossover"},
            "top3": [{"presetKey": "sma_crossover", "strategyDefinitionId": "def-1"}],
        },
        "strategyIdentity": {"strategyDefinitionId": "def-1"},
    }
    entries = await persist_study_feedback_after_run(
        session,
        run_id="run-ok",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="counterfactual",
        result=result,
    )
    assert result["feedbackApplied"] is True
    assert entries
    assert session.added
    assert apply_calls == ["dia_d_confirmed"]
    assert all(row["experiment"] == "counterfactual" for row in entries)
    assert top_upserts and top_upserts[0]["commit"] is False


@pytest.mark.asyncio
async def test_persist_uses_real_closed_round_trips_as_evidence_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application.portfolio_auto_feedback import (
        PortfolioFeedbackState,
        apply_feedback_signal,
    )
    from bolsa_application.portfolio_auto_policy import policy_from_dict

    captured: dict[str, Any] = {}

    class _TopRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def get(self, *_a: Any, **_k: Any) -> Any:
            return SimpleNamespace(
                slots=[{"presetKey": "rsi_mean_reversion"}],
                status="active",
            )

        async def upsert(self, **_k: Any) -> None:
            return None

    class _PolicyStore:
        def __init__(self, *_a: Any, **_k: Any) -> None:
            pass

        async def load(self, _account_id: str) -> Any:
            return policy_from_dict(
                "acc-1", {"enabled": True, "feedbackMode": "governed"}
            )

    async def _load_state(*_a: Any, **_k: Any) -> Any:
        return PortfolioFeedbackState()

    async def _persist_actions(*_a: Any, **kwargs: Any) -> None:
        captured["signal"] = kwargs["signal"]
        captured["actions"] = kwargs["actions"]

    class _JournalRow:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

    monkeypatch.setattr(
        "bolsa_infrastructure.database.repositories.instrument_strategy_top_repository.SqlAlchemyInstrumentStrategyTopRepository",
        _TopRepo,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _PolicyStore,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load_state,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.apply_feedback_signal",
        apply_feedback_signal,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.persist_feedback_actions",
        _persist_actions,
    )
    monkeypatch.setattr(
        "bolsa_infrastructure.database.models.tables.DiaDStudyFeedbackJournalRow",
        _JournalRow,
    )

    session = _FakeSession()
    result: dict[str, Any] = {
        "studyExperiment": "counterfactual",
        "usedTradingDays": 200,
        "requestedTradingDays": 200,
        "truncated": False,
        "dailyCurve": [{"day": f"d{i}"} for i in range(200)],
        "declaredGaps": [],
        "qualityGate": {"passed": True},
        "windowFallback": {"limited": False},
        "valueVerdict": {
            "verdict": "CONFIRMED",
            "netReturnPct": 4.0,
            "excessVsBuyHoldPct": 1.0,
            "closedRoundTrips": 2,
        },
        "studyFunnel": {
            "operating": {"presetKey": "sma_crossover"},
            "top3": [
                {"presetKey": "sma_crossover", "strategyDefinitionId": "def-1"}
            ],
        },
        "strategyIdentity": {"strategyDefinitionId": "def-1"},
    }
    await persist_study_feedback_after_run(
        session,
        run_id="run-evidence-2",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="counterfactual",
        result=result,
    )
    signal = captured["signal"]
    actions = captured["actions"]
    assert signal.evidence_count == 2
    assert actions
    assert all(action.kind != "reweight_up" for action in actions)
    assert "evidence_below_threshold" in str(actions[0].reason)


@pytest.mark.asyncio
async def test_persist_same_run_id_is_idempotent_and_does_not_reapply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    apply_calls: list[str] = []

    class _TopRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def get(self, *_a: Any, **_k: Any) -> Any:
            return SimpleNamespace(
                slots=[{"presetKey": "rsi_mean_reversion"}],
                status="active",
            )

        async def upsert(self, **_k: Any) -> None:
            return None

    class _PolicyStore:
        def __init__(self, *_a: Any, **_k: Any) -> None:
            pass

        async def load(self, _account_id: str) -> Any:
            return _Policy()

    async def _load_state(*_a: Any, **_k: Any) -> Any:
        return SimpleNamespace()

    async def _apply(**kwargs: Any) -> list[Any]:
        apply_calls.append(str(kwargs["signal"].kind))
        return []

    async def _persist_actions(*_a: Any, **_k: Any) -> None:
        return None

    class _JournalRow:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

    monkeypatch.setattr(
        "bolsa_infrastructure.database.repositories.instrument_strategy_top_repository.SqlAlchemyInstrumentStrategyTopRepository",
        _TopRepo,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _PolicyStore,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load_state,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.apply_feedback_signal",
        _apply,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.persist_feedback_actions",
        _persist_actions,
    )
    monkeypatch.setattr(
        "bolsa_infrastructure.database.models.tables.DiaDStudyFeedbackJournalRow",
        _JournalRow,
    )

    def _result() -> dict[str, Any]:
        return {
            "studyExperiment": "counterfactual",
            "usedTradingDays": 200,
            "requestedTradingDays": 200,
            "truncated": False,
            "dailyCurve": [{"day": f"d{i}"} for i in range(200)],
            "declaredGaps": [],
            "qualityGate": {"passed": True},
            "windowFallback": {"limited": False},
            "valueVerdict": {
                "verdict": "CONFIRMED",
                "netReturnPct": 4.0,
                "excessVsBuyHoldPct": 1.0,
                "closedRoundTrips": 3,
            },
            "studyFunnel": {
                "operating": {"presetKey": "sma_crossover"},
                "top3": [
                    {"presetKey": "sma_crossover", "strategyDefinitionId": "def-1"}
                ],
            },
            "strategyIdentity": {"strategyDefinitionId": "def-1"},
        }

    session = _JournalQuerySession()
    first_result = _result()
    first = await persist_study_feedback_after_run(
        session,
        run_id="run-retry",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="counterfactual",
        result=first_result,
    )
    added_after_first = len(session.added)
    second_result = _result()
    second = await persist_study_feedback_after_run(
        session,
        run_id="run-retry",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="counterfactual",
        result=second_result,
    )
    assert first
    assert second == first
    assert len(session.added) == added_after_first
    assert apply_calls == ["dia_d_confirmed"]
    assert second_result["feedbackIdempotentReplay"] is True
    assert second_result["feedbackJournal"] == first
    assert {row["id"] for row in first} == {row["id"] for row in second}


def _certifiable_result(
    *,
    verdict: str,
    closed_round_trips: int,
    operating_preset: str,
    top3: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "studyExperiment": "counterfactual",
        "usedTradingDays": 200,
        "requestedTradingDays": 200,
        "truncated": False,
        "dailyCurve": [{"day": f"d{i}"} for i in range(200)],
        "declaredGaps": [],
        "qualityGate": {"passed": True},
        "windowFallback": {"limited": False},
        "valueVerdict": {
            "verdict": verdict,
            "netReturnPct": 4.0,
            "excessVsBuyHoldPct": 1.0,
            "closedRoundTrips": closed_round_trips,
        },
        "studyFunnel": {
            "operating": {
                "presetKey": operating_preset,
                "strategyDefinitionId": "def-1",
            },
            "top3": top3
            if top3 is not None
            else [{"presetKey": operating_preset, "strategyDefinitionId": "def-1"}],
        },
        "strategyIdentity": {"strategyDefinitionId": "def-1"},
    }


def _patch_feedback_collaborators(
    monkeypatch: pytest.MonkeyPatch,
    *,
    policy_mode: str,
    state: Any,
    top_slots: list[dict[str, Any]],
    upsert_calls: list[dict[str, Any]],
    captured: dict[str, Any],
) -> None:
    from bolsa_application.portfolio_auto_policy import policy_from_dict

    policy = policy_from_dict(
        "acc-1",
        {
            "enabled": True,
            "feedbackMode": policy_mode,
            "autoRotateOnDegrade": False,
        },
    )

    class _TopRepo:
        def __init__(self, _session: Any) -> None:
            pass

        async def get(self, *_a: Any, **_k: Any) -> Any:
            return SimpleNamespace(slots=top_slots, status="active")

        async def upsert(self, **kwargs: Any) -> None:
            upsert_calls.append(kwargs)

    class _PolicyStore:
        def __init__(self, *_a: Any, **_k: Any) -> None:
            pass

        async def load(self, _account_id: str) -> Any:
            return policy

    async def _load_state(*_a: Any, **_k: Any) -> Any:
        return state

    async def _persist_actions(*_a: Any, **kwargs: Any) -> None:
        captured["signal"] = kwargs["signal"]
        captured["actions"] = kwargs["actions"]
        captured["state"] = kwargs["state"]

    class _JournalRow:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

    monkeypatch.setattr(
        "bolsa_infrastructure.database.repositories.instrument_strategy_top_repository.SqlAlchemyInstrumentStrategyTopRepository",
        _TopRepo,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _PolicyStore,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.load_feedback_state",
        _load_state,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.persist_feedback_actions",
        _persist_actions,
    )
    monkeypatch.setattr(
        "bolsa_infrastructure.database.models.tables.DiaDStudyFeedbackJournalRow",
        _JournalRow,
    )


@pytest.mark.asyncio
async def test_confirmed_two_round_trips_journal_marks_reweight_suppressed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application.portfolio_auto_feedback import (
        PortfolioFeedbackState,
        apply_feedback_signal,
    )

    captured: dict[str, Any] = {}
    upsert_calls: list[dict[str, Any]] = []
    state = PortfolioFeedbackState()
    _patch_feedback_collaborators(
        monkeypatch,
        policy_mode="governed",
        state=state,
        top_slots=[{"presetKey": "rsi_mean_reversion"}],
        upsert_calls=upsert_calls,
        captured=captured,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.apply_feedback_signal",
        apply_feedback_signal,
    )
    session = _FakeSession()
    result = _certifiable_result(
        verdict="CONFIRMED",
        closed_round_trips=2,
        operating_preset="rsi_mean_reversion",
    )
    entries = await persist_study_feedback_after_run(
        session,
        run_id="run-confirmed-2",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="counterfactual",
        result=result,
    )
    reweight = [row for row in entries if row["action"] == "reweight_up"]
    assert len(reweight) == 1
    assert reweight[0]["status"] == "suppressed"
    assert "evidence_below_threshold" in reweight[0]["reason"]
    assert captured["actions"]
    assert captured["actions"][0].kind == "noop"
    assert result["feedbackApplied"] is False
    assert result["feedbackJournalRecorded"] is True
    assert upsert_calls == []


@pytest.mark.asyncio
async def test_refuted_journal_matches_real_freeze_and_relab_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application.portfolio_auto_feedback import (
        PortfolioFeedbackState,
        apply_feedback_signal,
    )

    captured: dict[str, Any] = {}
    upsert_calls: list[dict[str, Any]] = []
    state = PortfolioFeedbackState()
    _patch_feedback_collaborators(
        monkeypatch,
        policy_mode="governed",
        state=state,
        top_slots=[{"presetKey": "rsi_mean_reversion"}],
        upsert_calls=upsert_calls,
        captured=captured,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.apply_feedback_signal",
        apply_feedback_signal,
    )
    session = _FakeSession()
    result = _certifiable_result(
        verdict="REFUTED",
        closed_round_trips=5,
        operating_preset="rsi_mean_reversion",
    )
    entries = await persist_study_feedback_after_run(
        session,
        run_id="run-refuted",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="counterfactual",
        result=result,
    )
    by_action = {row["action"]: row for row in entries}
    assert by_action["freeze_buys"]["status"] == "applied"
    assert by_action["enqueue_relab"]["status"] == "applied"
    assert by_action["reweight_down"]["status"] == "applied"
    action_kinds = {action.kind for action in captured["actions"]}
    assert {"buy_freeze", "relab", "reweight_down"} <= action_kinds
    assert captured["signal"].strategy_definition_id is None
    assert "san-id" in state.buy_frozen
    assert "def-1" not in state.buy_frozen
    assert "san-id" in state.pending_relab
    assert state.weight_for("san-id") < 1.0
    assert state.weight_for("def-1") == 1.0
    assert result["feedbackApplied"] is True
    assert result["feedbackJournalRecorded"] is True
    assert upsert_calls == []


@pytest.mark.asyncio
async def test_refuted_study_feedback_is_isolated_by_instrument(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """H1: un preset refutado en BBVA no debe congelar otros instrumentos."""

    from bolsa_application.portfolio_auto_feedback import (
        PortfolioFeedbackState,
        apply_feedback_signal,
        entry_is_buy_frozen,
    )

    captured: dict[str, Any] = {}
    upsert_calls: list[dict[str, Any]] = []
    state = PortfolioFeedbackState()
    _patch_feedback_collaborators(
        monkeypatch,
        policy_mode="governed",
        state=state,
        top_slots=[{"presetKey": "price_above_sma200"}],
        upsert_calls=upsert_calls,
        captured=captured,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.apply_feedback_signal",
        apply_feedback_signal,
    )
    session = _FakeSession()
    result = _certifiable_result(
        verdict="REFUTED",
        closed_round_trips=5,
        operating_preset="price_above_sma200",
    )
    result["strategyIdentity"] = {
        "strategyDefinitionId": "preset:price_above_sma200",
        "strategyVersion": "1",
        "presetKey": "price_above_sma200",
        "symbol": "BBVA",
    }
    entries = await persist_study_feedback_after_run(
        session,
        run_id="run-refuted-bbva",
        account_id="acc-1",
        instrument_id="bbva-id",
        symbol="BBVA",
        experiment="counterfactual",
        result=result,
    )
    by_action = {row["action"]: row for row in entries}
    assert by_action["freeze_buys"]["status"] == "applied"
    assert by_action["reweight_down"]["status"] == "applied"
    # El estado global conserva las acciones por instrumento...
    assert state.buy_frozen == {"bbva-id"}
    assert state.weights == {"bbva-id": 0.85}
    assert state.pending_relab == {"bbva-id"}
    # ...y el dictamen aislado no aplica al preset ni a otro instrumento.
    assert state.weight_for("preset:price_above_sma200") == 1.0
    assert state.weight_for("other-id") == 1.0
    assert state.weight_for("bbva-id") == pytest.approx(0.85)
    assert entry_is_buy_frozen(
        state,
        strategy_definition_id="preset:price_above_sma200",
        strategy_version="1",
        instrument_id="bbva-id",
    ) is True
    assert entry_is_buy_frozen(
        state,
        strategy_definition_id="preset:price_above_sma200",
        strategy_version="1",
        instrument_id="other-id",
    ) is False
    assert result["feedbackApplied"] is True
    assert upsert_calls == []


@pytest.mark.asyncio
async def test_feedback_off_blocks_top_feedback_state_and_opinion_invalidation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application.portfolio_auto_feedback import (
        PortfolioFeedbackState,
        apply_feedback_signal,
    )

    captured: dict[str, Any] = {}
    upsert_calls: list[dict[str, Any]] = []
    state = PortfolioFeedbackState()
    _patch_feedback_collaborators(
        monkeypatch,
        policy_mode="off",
        state=state,
        top_slots=[{"presetKey": "rsi_mean_reversion"}],
        upsert_calls=upsert_calls,
        captured=captured,
    )
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_feedback.apply_feedback_signal",
        apply_feedback_signal,
    )

    class _TrackingSession(_FakeSession):
        def __init__(self) -> None:
            super().__init__()
            self.sql: list[str] = []

        async def execute(self, statement: Any, *_a: Any, **_k: Any) -> Any:
            self.sql.append(str(statement))
            return None

    session = _TrackingSession()
    result = _certifiable_result(
        verdict="CONFIRMED",
        closed_round_trips=3,
        operating_preset="sma_crossover",
        top3=[{"presetKey": "sma_crossover", "strategyDefinitionId": "def-1"}],
    )
    entries = await persist_study_feedback_after_run(
        session,
        run_id="run-off",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="counterfactual",
        result=result,
    )
    assert upsert_calls == []
    assert state.weights == {}
    assert state.buy_frozen == set()
    assert state.pending_relab == set()
    assert captured["actions"]
    assert all(action.applied is False for action in captured["actions"])
    assert not any("InstrumentDailyOpinionRow" in sql or "DELETE" in sql for sql in session.sql)
    by_action = {row["action"]: row for row in entries}
    assert by_action["reweight_up"]["status"] == "suppressed"
    assert by_action["reweight_up"]["reason"] == "feedback_off"
    assert by_action["replace_finalist_1"]["status"] == "suppressed"
    assert by_action["replace_finalist_1"]["reason"] == "feedback_off"
    assert result["feedbackApplied"] is False
    assert result["feedbackJournalRecorded"] is True


def test_unprotected_open_position_gets_virtual_ladder_recommendation() -> None:
    result = {
        "valueVerdict": {"verdict": "CONFIRMED"},
        "dailyCurve": [{"day": "2026-12-18", "marks": {"SAN": 10.8}}],
        "faVetoDays": 0,
        "declaredGaps": [],
        "studyFunnel": {"operating": {"presetKey": "sma_crossover"}},
        "strategyIdentity": {"strategyDefinitionId": "def-1"},
    }
    position_state = {
        "status": "OPEN",
        "direction": "long",
        "remainingQuantity": 100,
        "actualEntry": 10.55,
        "currentStop": None,
        "target1": None,
        "target2": None,
    }
    rec = build_open_position_recommendation(
        symbol="SAN",
        result=result,
        position_state=position_state,
        plan_snapshot=None,
    )
    assert rec["action"] == "HOLD"
    assert rec["virtualOnly"] is True
    assert rec["mutatesPosition"] is False
    assert rec["createsOrders"] is False
    pos = rec["openPosition"]
    assert pos["protectionState"] == "OPEN_UNPROTECTED"
    assert pos["hasPlan"] is False
    assert pos["missing"] == ["structuralStop", "target1", "target2"]
    assert "OPEN_UNPROTECTED" in (pos["warning"] or "")
    levels = rec["levels"]
    assert levels["proposedStop"] == pytest.approx(10.0225)
    assert levels["target1"] == pytest.approx(11.0775)
    assert levels["target2"] == pytest.approx(11.605)
    stages = [entry["stage"] for entry in rec["ladder"]]
    assert stages == ["STOP", "T1", "T2", "TRAILING", "INVALIDATION"]
    stop_entry = rec["ladder"][0]
    assert stop_entry["price"] == pytest.approx(10.0225)
    assert stop_entry["quantity"] == pytest.approx(100)
    assert rec["ladder"][1]["quantity"] == pytest.approx(30)
    assert rec["strategy"]["presetKey"] == "sma_crossover"
    assert rec["faState"]["status"] == "OK"


def test_refuted_verdict_recommends_exit_for_open_position() -> None:
    result = {
        "valueVerdict": {"verdict": "REFUTED"},
        "dailyCurve": [{"day": "2026-12-18", "marks": {"SAN": 10.8}}],
    }
    rec = build_open_position_recommendation(
        symbol="SAN",
        result=result,
        position_state={
            "status": "OPEN",
            "remainingQuantity": 100,
            "actualEntry": 10.55,
            "currentStop": 10.0,
            "target1": 11.5,
            "target2": 12.5,
        },
    )
    assert rec["action"] == "EXIT"
    assert "refut" in rec["reason"].lower()
    assert rec["openPosition"]["protectionState"] == "PROTECTED"
    assert rec["levels"]["proposedStop"] == pytest.approx(10.0)


def test_stop_reached_recommends_exit_even_if_verdict_confirmed() -> None:
    result = {
        "valueVerdict": {"verdict": "CONFIRMED"},
        "dailyCurve": [{"day": "2026-12-18", "marks": {"SAN": 9.99}}],
    }
    rec = build_open_position_recommendation(
        symbol="SAN",
        result=result,
        position_state={
            "status": "OPEN",
            "remainingQuantity": 100,
            "actualEntry": 10.55,
            "currentStop": 10.0,
            "target1": 11.5,
            "target2": 12.5,
        },
    )
    assert rec["action"] == "EXIT"
    assert "stop" in rec["reason"].lower()


def test_no_open_position_reports_no_position_without_levels() -> None:
    rec = build_open_position_recommendation(
        symbol="SAN",
        result={"valueVerdict": {"verdict": "CONFIRMED"}, "dailyCurve": []},
        position_state=None,
    )
    assert rec["action"] == "NO_OPEN_POSITION"
    assert rec["openPosition"]["protectionState"] == "NO_OPEN_POSITION"
    assert rec["levels"]["proposedStop"] is None
    assert rec["ladder"] == []


def test_feedback_journal_includes_open_position_advice_entry() -> None:
    base_result = {
        "valueVerdict": {"verdict": "CONFIRMED"},
        "dailyCurve": [{"day": "2026-12-18", "marks": {"SAN": 10.8}}],
    }
    result = {
        "studyExperiment": "walk_forward",
        **base_result,
        "declaredGaps": [],
        "strategyIdentity": {"strategyDefinitionId": "def-1"},
        "studyFunnel": {
            "operating": {"presetKey": "sma_crossover"},
            "top3": [{"presetKey": "sma_crossover", "strategyDefinitionId": "def-1"}],
        },
        "openPositionRecommendation": build_open_position_recommendation(
            symbol="SAN",
            result=base_result,
            position_state={
                "status": "OPEN",
                "remainingQuantity": 100,
                "actualEntry": 10.55,
            },
        ),
    }
    entries = build_feedback_journal_entries(
        run_id="run-1",
        account_id="acc-1",
        instrument_id="san-id",
        symbol="SAN",
        experiment="walk_forward",
        result=result,
        before={},
        feedback_actions=[],
        feedback_mode="governed",
    )
    advice = [row for row in entries if row["action"] == "open_position_advice"]
    assert len(advice) == 1
    assert advice[0]["status"] == "proposed"
    assert advice[0]["reason"] == "open_position_unprotected"
    assert advice[0]["after"]["protectionState"] == "OPEN_UNPROTECTED"
    assert advice[0]["after"]["virtualOnly"] is True
    assert advice[0]["after"]["mutatesPosition"] is False
    assert advice[0]["after"]["createsOrders"] is False

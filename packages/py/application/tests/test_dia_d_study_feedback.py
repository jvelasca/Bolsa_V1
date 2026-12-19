"""Realimentación: solo un run certificable escribe operativa."""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_application.dia_d_study_feedback import (
    build_feedback_journal_entries,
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


def test_long_clean_run_is_certifiable() -> None:
    assert (
        study_run_is_certifiable(
            {
                "studyExperiment": "walk_forward",
                "usedTradingDays": 200,
                "declaredGaps": [],
                "qualityGate": {"passed": True},
            }
        )
        is True
    )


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

    session = _FakeSession()
    result: dict[str, Any] = {
        "studyExperiment": "counterfactual",
        "usedTradingDays": 200,
        "declaredGaps": [],
        "qualityGate": {"passed": True},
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

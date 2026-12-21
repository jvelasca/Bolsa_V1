"""Resumen ligero del último viaje DÍA-D por valor (DECISIÓN)."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

import bolsa_api.api.v1.routes.dia_d_sim as route
from bolsa_infrastructure.database.repositories.dia_d_sim_run_repository import (
    SqlAlchemyDiaDSimRunRepository,
)


def _row(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "run_id": "run-1",
        "symbol": "SAN",
        "instrument_id": "inst-san",
        "dia_d": "2024-01-02",
        "today": "2024-06-30",
        "created_at": "2024-06-30T10:00:00+00:00",
        "finished_at": "2024-06-30T10:01:00+00:00",
        "study_experiment": "walk_forward",
        "value_verdict": {
            "verdict": "CONFIRMED",
            "reason": "beats_buy_and_hold",
            "netReturnPct": 12.5,
            "excessVsBuyHoldPct": 7.0,
            "closedRoundTrips": 2,
        },
        "feedback_applied": True,
        "feedback_journal_recorded": True,
        "feedback_skip_reason": None,
        "feedback_journal": [
            {"id": "ddj-1", "action": "reweight_up", "status": "applied"}
        ],
        "dictamen_review": {
            "invalidatedAsOf": "2024-06-30",
            "reason": "dia_d_study_feedback",
        },
        "requested_window": {"t0": "2024-01-02", "t1": "2024-06-30"},
        "effective_window": {
            "t0": "2024-01-02",
            "t1": "2024-06-30",
            "sessions": 120,
        },
    }
    base.update(overrides)
    return base


class _FakeRepo:
    instances: list[_FakeRepo] = []
    row: dict[str, Any] | None = None

    def __init__(self, _session: Any) -> None:
        self.calls: list[dict[str, Any]] = []
        _FakeRepo.instances.append(self)

    async def latest_value_feedback(
        self,
        *,
        account_id: str,
        instrument_id: str | None = None,
        symbol: str | None = None,
    ) -> dict[str, Any] | None:
        self.calls.append(
            {
                "account_id": account_id,
                "instrument_id": instrument_id,
                "symbol": symbol,
            }
        )
        return _FakeRepo.row


@pytest.mark.asyncio
async def test_latest_value_feedback_route_returns_light_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _scope(*_a: Any, **_k: Any) -> str:
        return "acc-1"

    _FakeRepo.instances = []
    _FakeRepo.row = _row()
    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    monkeypatch.setattr(route, "SqlAlchemyDiaDSimRunRepository", _FakeRepo)

    out = await route.get_latest_value_feedback(
        request=MagicMock(),
        session=MagicMock(),
        instrument_id=" inst-san ",
        symbol="san",
        account_id="acc-1",
    )

    repo = _FakeRepo.instances[0]
    assert repo.calls == [
        {
            "account_id": "acc-1",
            "instrument_id": "inst-san",
            "symbol": "SAN",
        }
    ]
    assert out.notes == []
    assert out.data is not None
    assert out.data.run_id == "run-1"
    assert out.data.symbol == "SAN"
    assert out.data.instrument_id == "inst-san"
    assert out.data.dia_d == "2024-01-02"
    assert out.data.value_verdict is not None
    assert out.data.value_verdict["verdict"] == "CONFIRMED"
    assert out.data.feedback_applied is True
    assert out.data.feedback_journal[0]["action"] == "reweight_up"
    assert out.data.dictamen_review == {
        "invalidatedAsOf": "2024-06-30",
        "reason": "dia_d_study_feedback",
    }
    assert out.data.activation_allowed is False
    dumped = out.model_dump(by_alias=True)
    assert dumped["data"]["runId"] == "run-1"
    assert dumped["data"]["activationAllowed"] is False


@pytest.mark.asyncio
async def test_latest_value_feedback_route_returns_null_without_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _scope(*_a: Any, **_k: Any) -> str:
        return "acc-1"

    _FakeRepo.instances = []
    _FakeRepo.row = None
    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    monkeypatch.setattr(route, "SqlAlchemyDiaDSimRunRepository", _FakeRepo)

    out = await route.get_latest_value_feedback(
        request=MagicMock(),
        session=MagicMock(),
        instrument_id="inst-sin-runs",
        symbol=None,
        account_id="acc-1",
    )
    assert out.data is None
    assert out.notes == []


@pytest.mark.asyncio
async def test_latest_value_feedback_route_fail_closed_without_account_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _scope(*_a: Any, **_k: Any) -> None:
        return None

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)

    out = await route.get_latest_value_feedback(
        request=MagicMock(),
        session=MagicMock(),
        instrument_id="inst-san",
        symbol="SAN",
        account_id=None,
    )
    assert out.data is None
    assert out.notes == ["no_account_scope"]


@pytest.mark.asyncio
async def test_latest_value_feedback_route_requires_filter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _scope(*_a: Any, **_k: Any) -> str:
        return "acc-1"

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    with pytest.raises(HTTPException) as exc:
        await route.get_latest_value_feedback(
            request=MagicMock(),
            session=MagicMock(),
            instrument_id=None,
            symbol=None,
            account_id="acc-1",
        )
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as bad:
        await route.get_latest_value_feedback(
            request=MagicMock(),
            session=MagicMock(),
            instrument_id=None,
            symbol="san$$",
            account_id="acc-1",
        )
    assert bad.value.status_code == 400


class _FakeMappings:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def all(self) -> list[dict[str, Any]]:
        return list(self._rows)


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)


class _FakeSession:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.stmt: Any = None

    async def execute(self, stmt: Any) -> _FakeResult:
        self.stmt = stmt
        return _FakeResult(self.rows)


def _projection_row(**overrides: Any) -> dict[str, Any]:
    row = _row(**overrides)
    applied = row.get("feedback_applied")
    recorded = row.get("feedback_journal_recorded")
    return {
        "id": row["run_id"],
        "created_at": None,
        "finished_at": None,
        "payload_symbol": row["symbol"],
        "payload_instrument_id": row["instrument_id"],
        "payload_t0": row["dia_d"],
        "payload_t1": row["today"],
        "result_symbol": row["symbol"],
        "study_experiment": row["study_experiment"],
        "value_verdict": row["value_verdict"],
        "feedback_applied": None if applied is None else str(applied).lower(),
        "feedback_journal_recorded": None
        if recorded is None
        else str(recorded).lower(),
        "feedback_skip_reason": row["feedback_skip_reason"],
        "feedback_journal": row["feedback_journal"],
        "dictamen_review": row["dictamen_review"],
        "requested_window": row["requested_window"],
        "effective_window": row["effective_window"],
    }


@pytest.mark.asyncio
async def test_repository_latest_value_feedback_filters_symbol_and_projects_light_fields() -> None:
    session = _FakeSession(
        [
            _projection_row(
                run_id="run-other",
                symbol="BBB",
                instrument_id="inst-bbb",
            ),
            _projection_row(
                run_id="run-other-instrument-same-symbol",
                symbol="SAN",
                instrument_id="inst-other",
            ),
            _projection_row(
                run_id="run-match", symbol="SAN", instrument_id="inst-san"
            ),
        ]
    )
    repo = SqlAlchemyDiaDSimRunRepository(session)  # type: ignore[arg-type]

    out = await repo.latest_value_feedback(
        account_id="acc-1",
        instrument_id="inst-san",
        symbol="SAN",
    )

    assert out is not None
    assert out["run_id"] == "run-match"
    assert out["feedback_applied"] is True
    assert out["feedback_journal_recorded"] is True
    assert out["value_verdict"]["verdict"] == "CONFIRMED"
    assert out["dictamen_review"]["invalidatedAsOf"] == "2024-06-30"

    sql = str(session.stmt.compile(dialect=postgresql.dialect()))
    assert "dia_d_sim_runs.account_id" in sql
    assert "dia_d_sim_runs.status" in sql
    assert "dailyCurve" not in sql
    assert "ORDER BY dia_d_sim_runs.created_at DESC" in sql


@pytest.mark.asyncio
async def test_repository_latest_value_feedback_matches_symbol_when_legacy_row_lacks_instrument() -> None:
    session = _FakeSession(
        [
            _projection_row(
                run_id="run-legacy",
                symbol="SAN",
                instrument_id=None,
                feedback_applied=None,
                feedback_journal_recorded=None,
            )
        ]
    )
    repo = SqlAlchemyDiaDSimRunRepository(session)  # type: ignore[arg-type]

    out = await repo.latest_value_feedback(
        account_id="acc-1",
        instrument_id="inst-san",
        symbol="SAN",
    )
    assert out is not None
    assert out["run_id"] == "run-legacy"
    assert out["feedback_applied"] is None
    assert out["feedback_journal_recorded"] is None

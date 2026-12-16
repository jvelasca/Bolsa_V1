"""A-09 — el repositorio mapea y persiste ``data_quality`` en dictámenes diarios."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy.dialects import postgresql

from bolsa_infrastructure.database.repositories.instrument_daily_opinion_repository import (
    GLOBAL_ACCOUNT_SCOPE,
    SqlAlchemyInstrumentDailyOpinionRepository,
    _map,
)

NOW = datetime(2026, 12, 16, 18, 0, tzinfo=UTC)


def _quality() -> dict[str, Any]:
    return {
        "contractVersion": "dqv1",
        "fields": {"eod_bar": {"valueState": "available"}},
        "contractHash": "sha256:abc",
    }


def _row(data_quality: dict[str, Any] | None) -> Any:
    return SimpleNamespace(
        id="ido_1",
        instrument_id="inst-1",
        account_id=GLOBAL_ACCOUNT_SCOPE,
        as_of_bar_date=date(2026, 12, 16),
        stance="hold_watch",
        dictamen_stars=3,
        strategy_stars=4,
        io_score=55.0,
        fa_score=70.0,
        ta_score=60.0,
        distress=False,
        reasons=["neutral_no_position"],
        gate_status="PASS",
        top_id="top_inst-1",
        top_version=1,
        source="on_demand",
        engine_version="opinion_v1",
        idempotency_key="inst-1|2026-12-16|on_demand|__global__",
        computed_at=NOW,
        created_at=NOW,
        updated_at=NOW,
        position_open=False,
        data_quality=data_quality,
    )


def test_map_returns_data_quality_and_preserves_historical_null() -> None:
    contract = _quality()
    assert _map(_row(contract)).data_quality == contract
    assert _map(_row(None)).data_quality is None


@pytest.mark.asyncio
async def test_upsert_persists_data_quality_in_insert_and_conflict_update() -> None:
    contract = _quality()
    captured: list[Any] = []

    class _Result:
        def scalar_one(self) -> Any:
            return _row(contract)

    class _Session:
        async def execute(self, stmt: Any) -> _Result:
            captured.append(stmt)
            return _Result()

        async def commit(self) -> None:
            return None

    repo = SqlAlchemyInstrumentDailyOpinionRepository(_Session())  # type: ignore[arg-type]
    record = await repo.upsert(
        {
            "instrument_id": "inst-1",
            "account_id": None,
            "as_of_bar_date": date(2026, 12, 16),
            "stance": "hold_watch",
            "dictamen_stars": 3,
            "strategy_stars": 4,
            "source": "on_demand",
            "engine_version": "opinion_v1",
            "computed_at": NOW,
            "position_open": False,
            "data_quality": contract,
        }
    )

    assert record.data_quality == contract
    assert captured
    compiled = str(captured[0].compile(dialect=postgresql.dialect()))
    assert "data_quality" in compiled
    assert compiled.count("data_quality") >= 2

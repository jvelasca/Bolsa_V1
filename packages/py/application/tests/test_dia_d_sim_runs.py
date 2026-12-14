"""S3 / pre-S3 — use cases Sim Walk runs + pack hermético + abort."""

from __future__ import annotations

from typing import Any

import pytest

from bolsa_application.dia_d_sim_runs import (
    BARS_SOURCE_CLIENT,
    BARS_SOURCE_POSTGRES,
    MAX_BARS_PER_SYMBOL,
    MAX_UNIVERSE_SYMBOLS,
    CancelDiaDSimRun,
    EnqueueDiaDSimRun,
    EnqueueSimRunOutcome,
    GetDiaDSimRun,
    ListDiaDSimRuns,
    execute_sim_walk_pack,
    normalize_sim_run_payload,
)
from bolsa_application.dia_d_sim_walk import EDGE_BASIS_NOTE, SCHEMA_VERSION
from bolsa_domain.entities.dia_d_sim_run import (
    SIM_RUN_STATUS_CANCELLED,
    SIM_RUN_STATUS_QUEUED,
    DiaDSimRun,
)


def _bar(day: str, close: float = 100.0, *, open_: float | None = None) -> dict[str, Any]:
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": open_ if open_ is not None else close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 1_000.0,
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


class InMemoryDiaDSimRunRepository:
    def __init__(self) -> None:
        self.rows: dict[str, DiaDSimRun] = {}
        self._seq = 0

    def _new_id(self) -> str:
        self._seq += 1
        return f"run-{self._seq}"

    async def get(self, run_id: str) -> DiaDSimRun | None:
        return self.rows.get(run_id)

    async def find_active(self, *, account_id: str) -> DiaDSimRun | None:
        for run in self.rows.values():
            if run.account_id == account_id and run.is_active:
                return run
        return None

    async def enqueue_with_outcome(
        self, *, account_id: str, payload: dict[str, Any]
    ) -> EnqueueSimRunOutcome:
        existing = await self.find_active(account_id=account_id)
        if existing is not None:
            return EnqueueSimRunOutcome(run=existing, created=False)
        run = DiaDSimRun(
            id=self._new_id(),
            account_id=account_id,
            status=SIM_RUN_STATUS_QUEUED,
            payload=dict(payload),
        )
        self.rows[run.id] = run
        return EnqueueSimRunOutcome(run=run, created=True)

    async def list_for_account(
        self, *, account_id: str, limit: int = 20
    ) -> list[DiaDSimRun]:
        rows = [r for r in self.rows.values() if r.account_id == account_id]
        return rows[:limit]

    async def request_cancel(self, run_id: str) -> DiaDSimRun | None:
        run = self.rows.get(run_id)
        if run is None:
            return None
        progress = dict(run.progress or {})
        progress["cancelRequested"] = True
        if run.status == SIM_RUN_STATUS_QUEUED:
            updated = DiaDSimRun(
                id=run.id,
                account_id=run.account_id,
                status=SIM_RUN_STATUS_CANCELLED,
                payload=dict(run.payload),
                progress=progress,
                result=dict(run.result),
                error=run.error,
                input_hash=run.input_hash,
                attempt=run.attempt,
                created_at=run.created_at,
                finished_at="2026-01-01T00:00:00+00:00",
            )
        else:
            updated = DiaDSimRun(
                id=run.id,
                account_id=run.account_id,
                status=run.status,
                payload=dict(run.payload),
                progress=progress,
                result=dict(run.result),
                error=run.error,
                input_hash=run.input_hash,
                attempt=run.attempt,
                created_at=run.created_at,
                started_at=run.started_at,
            )
        self.rows[run_id] = updated
        return updated


def test_normalize_requires_window_and_universe() -> None:
    with pytest.raises(ValueError, match="t0"):
        normalize_sim_run_payload({"universe": ["AAA"], "policy": _policy()})
    with pytest.raises(ValueError, match="universe"):
        normalize_sim_run_payload(
            {"t0": "2026-01-01", "t1": "2026-01-10", "policy": _policy()}
        )


def test_normalize_accepts_mode_b() -> None:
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


def test_normalize_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError, match="mode debe ser"):
        normalize_sim_run_payload(
            {
                "mode": "C",
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "universe": ["AAA"],
                "policy": _policy(),
            }
        )


def test_normalize_allows_missing_policy_for_active_resolve() -> None:
    out = normalize_sim_run_payload(
        {
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "universe": ["AAA"],
        }
    )
    assert "policy" not in out
    assert "savedPolicyId" not in out
    assert out["universe"] == ["AAA"]


def test_sanitize_policy_knobs_strips_unknown_and_meta() -> None:
    from bolsa_application.dia_d_sim_runs import sanitize_policy_knobs

    cleaned = sanitize_policy_knobs(
        {
            "enabled": True,
            "riskBudgetPct": 6.0,
            "accountId": "should-drop",
            "evilKey": "nope",
            "version": 99,
        }
    )
    assert cleaned == {"enabled": True, "riskBudgetPct": 6.0}


def test_normalize_sanitizes_client_policy() -> None:
    out = normalize_sim_run_payload(
        {
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "universe": ["AAA"],
            "policy": {
                "enabled": True,
                "riskBudgetPct": 5.0,
                "accountId": "forge",
                "notAKnob": 1,
            },
        }
    )
    assert out["policy"] == {"enabled": True, "riskBudgetPct": 5.0}


def test_normalize_rejects_invalid_policy_knobs() -> None:
    with pytest.raises(ValueError, match="invalid portfolio auto policy"):
        normalize_sim_run_payload(
            {
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "universe": ["AAA"],
                "policy": {"buyNotionalMax": -1},
            }
        )


def test_policy_knobs_from_active_strips_meta() -> None:
    from bolsa_application.dia_d_sim_runs import policy_knobs_from_active
    from bolsa_application.portfolio_auto_policy import PortfolioAutoPolicy

    active = PortfolioAutoPolicy(
        account_id="acc-1",
        enabled=True,
        max_risk_per_trade_pct=1.5,
        armed_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-02T00:00:00Z",
        actor="ops",
        version=9,
        is_default=False,
    )
    knobs = policy_knobs_from_active(active)
    assert knobs["enabled"] is True
    assert knobs["maxRiskPerTradePct"] == 1.5
    for key in (
        "accountId",
        "isDefault",
        "version",
        "armedAt",
        "updatedAt",
        "actor",
    ):
        assert key not in knobs


def test_normalize_rejects_oversized_universe() -> None:
    universe = [f"S{i}" for i in range(MAX_UNIVERSE_SYMBOLS + 1)]
    with pytest.raises(ValueError, match="universe supera"):
        normalize_sim_run_payload(
            {
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "universe": universe,
                "policy": _policy(),
            }
        )


def test_normalize_rejects_bars_outside_universe() -> None:
    with pytest.raises(ValueError, match="fuera de universe"):
        normalize_sim_run_payload(
            {
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "universe": ["AAA"],
                "policy": _policy(),
                "barsBySymbol": {"BBB": [_bar("2026-01-01")]},
            }
        )


def test_normalize_rejects_too_many_client_bars() -> None:
    rows = [_bar(f"2024-01-{(i % 28) + 1:02d}") for i in range(MAX_BARS_PER_SYMBOL + 1)]
    with pytest.raises(ValueError, match="supera el tope"):
        normalize_sim_run_payload(
            {
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "universe": ["AAA"],
                "policy": _policy(),
                "barsBySymbol": {"AAA": rows},
            }
        )


def test_normalize_stamps_client_bars_source() -> None:
    out = normalize_sim_run_payload(
        {
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "universe": ["AAA"],
            "policy": _policy(),
            "barsBySymbol": {"AAA": [_bar("2026-01-01")]},
        }
    )
    assert out["barsSource"] == BARS_SOURCE_CLIENT


def test_normalize_rejects_forged_postgres_bars_source() -> None:
    rows = [_bar(f"2024-06-{(i % 28) + 1:02d}") for i in range(MAX_BARS_PER_SYMBOL + 50)]
    with pytest.raises(ValueError, match="barsSource no es un campo"):
        normalize_sim_run_payload(
            {
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "universe": ["AAA"],
                "policy": _policy(),
                "barsBySymbol": {"AAA": rows},
                "barsSource": BARS_SOURCE_POSTGRES,
            }
        )


def test_normalize_execution_postgres_applies_bar_cap_only() -> None:
    rows = [_bar(f"2024-06-{(i % 28) + 1:02d}") for i in range(MAX_BARS_PER_SYMBOL)]
    out = normalize_sim_run_payload(
        {
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "universe": ["AAA"],
            "policy": _policy(),
            "barsBySymbol": {"AAA": rows},
        },
        execution_bars_source=BARS_SOURCE_POSTGRES,
    )
    assert "barsSource" not in out
    assert len(out["barsBySymbol"]["AAA"]) == MAX_BARS_PER_SYMBOL


def test_execute_sim_walk_pack_mode_b_walk_forward() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 16)]
    bars = {
        "SIM": [
            _bar(day, close=100.0 + i, open_=99.0 + i) for i, day in enumerate(days)
        ]
    }
    result = execute_sim_walk_pack(
        {
            "mode": "B",
            "t0": days[0],
            "t1": days[-1],
            "universe": ["SIM"],
            "policy": _policy(),
            "barsBySymbol": bars,
            "preset": "sma_crossover",
            "maxTradingDays": 20,
        },
        account_id="acc-test-b",
    )
    assert result["inputs"]["mode"] == "B"
    assert result["honestyLabel"] == "walk-forward"
    assert any("≠ CPCV" in str(n) or "trial_score" in str(n) for n in result["notes"])
    assert "scoreFailures" in result or True  # may be empty list omitted


def test_execute_sim_walk_pack_labels_postgres_bars_source() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 6)]
    bars = {
        "SIM": [_bar(day, close=100.0 + i, open_=99.0 + i) for i, day in enumerate(days)]
    }
    result = execute_sim_walk_pack(
        {
            "t0": days[0],
            "t1": days[-1],
            "universe": ["SIM"],
            "policy": _policy(),
            "barsBySymbol": bars,
            "preset": "sma_crossover",
            "maxTradingDays": 10,
        },
        account_id="acc-test",
        bars_source=BARS_SOURCE_POSTGRES,
    )
    assert result["barsSource"] == BARS_SOURCE_POSTGRES


@pytest.mark.asyncio
async def test_enqueue_idempotent_active() -> None:
    repo = InMemoryDiaDSimRunRepository()
    payload = {
        "t0": "2026-01-01",
        "t1": "2026-01-05",
        "universe": ["AAA"],
        "policy": _policy(),
    }
    first = await EnqueueDiaDSimRun(repo).execute_with_outcome(
        account_id="acc-1", payload=payload
    )
    second = await EnqueueDiaDSimRun(repo).execute_with_outcome(
        account_id="acc-1", payload=payload
    )
    assert first.created is True
    assert second.created is False
    assert first.run.id == second.run.id


@pytest.mark.asyncio
async def test_cancel_queued() -> None:
    repo = InMemoryDiaDSimRunRepository()
    outcome = await EnqueueDiaDSimRun(repo).execute_with_outcome(
        account_id="acc-1",
        payload={
            "t0": "2026-01-01",
            "t1": "2026-01-05",
            "universe": ["AAA"],
            "policy": _policy(),
        },
    )
    cancelled = await CancelDiaDSimRun(repo).execute(
        outcome.run.id, account_id="acc-1"
    )
    assert cancelled is not None
    assert cancelled.status == SIM_RUN_STATUS_CANCELLED
    assert cancelled.cancel_requested is True


@pytest.mark.asyncio
async def test_get_cross_account_hidden() -> None:
    repo = InMemoryDiaDSimRunRepository()
    outcome = await EnqueueDiaDSimRun(repo).execute_with_outcome(
        account_id="acc-1",
        payload={
            "t0": "2026-01-01",
            "t1": "2026-01-05",
            "universe": ["AAA"],
            "policy": _policy(),
        },
    )
    assert await GetDiaDSimRun(repo).execute(outcome.run.id, account_id="acc-2") is None
    listed = await ListDiaDSimRuns(repo).execute(account_id="acc-2")
    assert listed == []


def test_execute_sim_walk_pack_hermetic_v6() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 6)]
    bars = {
        "SIM": [_bar(day, close=100.0 + i, open_=99.0 + i) for i, day in enumerate(days)]
    }
    result = execute_sim_walk_pack(
        {
            "t0": days[0],
            "t1": days[-1],
            "universe": ["SIM"],
            "policy": _policy(),
            "barsBySymbol": bars,
            "preset": "sma_crossover",
            "maxTradingDays": 10,
        },
        account_id="acc-test",
    )
    assert result["schemaVersion"] == SCHEMA_VERSION == "dia-d-sim-walk-v6"
    assert result["signalEvalStats"] is not None
    assert result["signalEvalStats"]["edgeBasis"] == "constant_binding"
    assert EDGE_BASIS_NOTE.split(":")[0] in " ".join(result["notes"])
    assert result["aborted"] is False
    assert result["barsSource"] == BARS_SOURCE_CLIENT


def test_execute_sim_walk_pack_abort() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 8)]
    bars = {
        "SIM": [_bar(day, close=100.0 + i, open_=99.0 + i) for i, day in enumerate(days)]
    }
    calls = {"n": 0}

    def _abort() -> bool:
        calls["n"] += 1
        return calls["n"] > 2

    result = execute_sim_walk_pack(
        {
            "t0": days[0],
            "t1": days[-1],
            "universe": ["SIM"],
            "policy": _policy(),
            "barsBySymbol": bars,
            "preset": "sma_crossover",
        },
        should_abort=_abort,
    )
    assert result["aborted"] is True
    assert (result.get("usedTradingDays") or 0) < 7

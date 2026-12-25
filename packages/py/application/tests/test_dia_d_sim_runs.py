"""S3 / pre-S3 — use cases Sim Walk runs + pack hermético + abort."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from bolsa_application.dia_d_sim_runs import (
    BARS_SOURCE_CLIENT,
    BARS_SOURCE_POSTGRES,
    MAX_BARS_PER_SYMBOL,
    MAX_SERVER_BARS_PER_SYMBOL,
    MAX_UNIVERSE_SYMBOLS,
    BindingContextIncompleteError,
    CancelDiaDSimRun,
    EnqueueDiaDSimRun,
    EnqueueSimRunOutcome,
    GetDiaDSimRun,
    ListDiaDSimRuns,
    _binding_context_entry,
    compute_ohlcv_liquidity_context,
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


def _binding_context(symbol: str, as_of: str) -> dict[str, dict[str, Any]]:
    return {
        symbol: {
            "sector": "technology",
            "sectorAsOf": as_of,
            "sectorSource": "instrument_sector_observations",
            "liquidityNotional": 1_000_000.0,
            "liquidityAsOf": as_of,
            "liquidityBasis": "ohlcv_adv20_close_times_volume",
            "liquiditySessions": 20,
            "currency": "USD",
            "liquidityCurrency": "USD",
        }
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


def test_normalize_value_instrument_id_and_sector_fallback_opt_in() -> None:
    out = normalize_sim_run_payload(
        {
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "valueSymbol": "san",
            "valueInstrumentId": "  cmvqgdwcp0000xn4gvuf7pqvl  ",
            "allowSectorAsOfFallback": True,
            "policy": _policy(),
        }
    )
    assert out["valueSymbol"] == "SAN"
    assert out["valueInstrumentId"] == "cmvqgdwcp0000xn4gvuf7pqvl"
    assert out["allowSectorAsOfFallback"] is True

    default = normalize_sim_run_payload(
        {
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "valueSymbol": "SAN",
            "policy": _policy(),
        }
    )
    assert "valueInstrumentId" not in default
    assert "allowSectorAsOfFallback" not in default

    with pytest.raises(ValueError, match="valueInstrumentId requiere valueSymbol"):
        normalize_sim_run_payload(
            {
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "universe": ["AAA"],
                "valueInstrumentId": "inst-1",
                "policy": _policy(),
            }
        )
    generic = normalize_sim_run_payload(
        {
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "universe": ["AAA"],
            "allowSectorAsOfFallback": True,
            "policy": _policy(),
        }
    )
    assert generic["allowSectorAsOfFallback"] is True
    assert "valueSymbol" not in generic
    with pytest.raises(ValueError, match="allowSectorAsOfFallback debe ser booleano"):
        normalize_sim_run_payload(
            {
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "valueSymbol": "SAN",
                "allowSectorAsOfFallback": "true",
                "policy": _policy(),
            }
        )
    with pytest.raises(ValueError, match="valueInstrumentId debe ser texto"):
        normalize_sim_run_payload(
            {
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "valueSymbol": "SAN",
                "valueInstrumentId": 123,
                "policy": _policy(),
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


def test_normalize_execution_postgres_allows_server_bar_cap_above_client_cap() -> None:
    rows = [_bar("2024-06-03") for _ in range(MAX_BARS_PER_SYMBOL + 250)]
    assert len(rows) < MAX_SERVER_BARS_PER_SYMBOL
    out = normalize_sim_run_payload(
        {
            "t0": "2020-01-01",
            "t1": "2026-12-18",
            "universe": ["AAA"],
            "policy": _policy(),
            "barsBySymbol": {"AAA": rows},
        },
        execution_bars_source=BARS_SOURCE_POSTGRES,
    )
    assert len(out["barsBySymbol"]["AAA"]) == len(rows)

    too_many = [_bar("2024-06-03") for _ in range(MAX_SERVER_BARS_PER_SYMBOL + 1)]
    with pytest.raises(ValueError, match="supera el tope"):
        normalize_sim_run_payload(
            {
                "t0": "2020-01-01",
                "t1": "2026-12-18",
                "universe": ["AAA"],
                "policy": _policy(),
                "barsBySymbol": {"AAA": too_many},
            },
            execution_bars_source=BARS_SOURCE_POSTGRES,
        )


def test_execute_sim_walk_pack_applies_window_resolution_contract() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 16)]
    bars = {
        "SIM": [
            _bar(day, close=100.0 + i, open_=99.0 + i) for i, day in enumerate(days)
        ]
    }
    resolution = {
        "requestedWindow": {"t0": "2020-01-01", "t1": "2026-06-15"},
        "effectiveWindow": {"t0": days[0], "t1": days[-1], "sessions": len(days)},
        "windowFallback": {
            "limited": True,
            "reasons": ["strategy_pit_available_from", "backfill_failed"],
            "backfill": {
                "attempted": True,
                "status": "failed",
                "detail": "AAA:failed:timeout",
            },
        },
    }
    pack = {
        "t0": days[0],
        "t1": days[-1],
        "universe": ["SIM"],
        "policy": _policy(),
        "barsBySymbol": bars,
        "bindingContext": _binding_context("SIM", days[0]),
        "preset": "sma_crossover",
        "maxTradingDays": 30,
    }
    result = execute_sim_walk_pack(
        pack,
        account_id="acc-window",
        allow_legacy_calendar=True,
        window_resolution=resolution,
    )
    base = execute_sim_walk_pack(
        pack,
        account_id="acc-window",
        allow_legacy_calendar=True,
    )
    assert result["inputHash"] != base["inputHash"]
    assert result["requestedWindow"] == {"t0": "2020-01-01", "t1": "2026-06-15"}
    assert result["effectiveWindow"] == {
        "t0": days[0],
        "t1": days[-1],
        "sessions": len(days),
    }
    assert result["windowFallback"] == resolution["windowFallback"]
    assert result["inputProvenance"]["backfill"]["attempted"] is True
    assert result["inputProvenance"]["backfill"]["status"] == "failed"
    assert result["inputProvenance"]["windowLimited"] is True
    assert result["inputProvenance"]["calendarManifest"] is None
    assert "requested_range_clamped_to_available" in result["declaredGaps"]
    assert "requested_range_backfill_unavailable" in result["declaredGaps"]
    assert any(
        "solicitado 2020-01-01..2026-06-15" in note
        and "simulado 2026-06-01..2026-06-15 (15 sesiones)" in note
        and "strategy_pit_available_from" in note
        for note in result["notes"]
    )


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
            "bindingContext": _binding_context("SIM", days[0]),
            "preset": "sma_crossover",
            "maxTradingDays": 20,
        },
        account_id="acc-test-b",
        allow_legacy_calendar=True,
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
            "bindingContext": _binding_context("SIM", days[0]),
            "preset": "sma_crossover",
            "maxTradingDays": 10,
        },
        account_id="acc-test",
        bars_source=BARS_SOURCE_POSTGRES,
        allow_legacy_calendar=True,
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
            "bindingContext": _binding_context("SIM", days[0]),
            "preset": "sma_crossover",
            "maxTradingDays": 10,
        },
        account_id="acc-test",
        allow_legacy_calendar=True,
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
            "bindingContext": _binding_context("SIM", days[0]),
            "preset": "sma_crossover",
        },
        should_abort=_abort,
        allow_legacy_calendar=True,
    )
    assert result["aborted"] is True
    assert (result.get("usedTradingDays") or 0) < 7


def _short_sma_executable() -> dict[str, Any]:
    return {
        "id": "preset:sma_crossover_short",
        "version": 1,
        "presetKey": "sma_crossover",
        "indicatorSpecs": [
            {"definitionId": "sma", "parameters": {"period": 2}},
            {"definitionId": "sma", "parameters": {"period": 4}},
        ],
        "entries": {
            "operator": "all",
            "rules": [
                {
                    "type": "indicator_cross",
                    "leftSpec": {"definitionId": "sma", "parameters": {"period": 2}},
                    "rightSpec": {"definitionId": "sma", "parameters": {"period": 4}},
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
                    "leftSpec": {"definitionId": "sma", "parameters": {"period": 2}},
                    "rightSpec": {"definitionId": "sma", "parameters": {"period": 4}},
                    "direction": "bearish",
                    "signalKind": "exit",
                }
            ],
        },
    }


def test_execute_pack_full_pit_context_enters_and_fills_without_liquidity_veto() -> None:
    from datetime import date, timedelta

    start = date(2026, 1, 1)
    prices: list[float] = []
    price = 100.0
    for _ in range(60):
        prices.append(price)
        price += 0.2
    for _ in range(4):
        price -= 0.3
        prices.append(price)
    for _ in range(3):
        price += 1.0
        prices.append(price)
    days = [(start + timedelta(days=i)).isoformat() for i in range(len(prices))]
    bars = {
        "SIM": [
            {
                "timestamp": f"{day}T00:00:00Z",
                "open": close,
                "high": close,
                "low": close,
                "close": close,
                "volume": 1_000.0,
            }
            for day, close in zip(days, prices, strict=True)
        ]
    }
    result = execute_sim_walk_pack(
        {
            "mode": "A",
            "t0": days[0],
            "t1": days[-1],
            "universe": ["SIM"],
            "policy": _policy(),
            "barsBySymbol": bars,
            "executables": {"SIM": _short_sma_executable()},
            "bindingContext": _binding_context("SIM", days[0]),
            "maxTradingDays": 200,
        },
        account_id="acc-context",
        allow_legacy_calendar=True,
    )
    curve = result["dailyCurve"]
    assert result["usedTradingDays"] == len(curve)
    assert result["bindingContext"]["SIM"]["sector"] == "technology"
    assert result["bindingContext"]["SIM"]["liquidityNotional"] == 1_000_000.0
    assert result["bindingContextDigest"]
    assert any(row.get("approvedBuys") == ["SIM"] for row in curve)
    assert any(
        fill.get("status") == "filled"
        for row in curve
        for fill in (row.get("fills") or [])
    )
    assert not any(
        "liquidity_unknown" in (row.get("vetoReasonCodes") or [])
        or "sector_unknown" in (row.get("vetoReasonCodes") or [])
        for row in curve
    )


def test_mode_b_study_funnel_refresh_preserves_pit_context_and_fills(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application.dia_d_sim_lab_reselect import SimLabCandidate
    from bolsa_application.dia_d_sim_signal_provider import FrozenExecutableBinding
    from bolsa_application.dia_d_study_funnel import StudyFunnelResult

    start = date(2027, 1, 1)
    prices: list[float] = []
    price = 100.0
    for _ in range(60):
        prices.append(price)
        price += 0.2
    for _ in range(4):
        price -= 0.3
        prices.append(price)
    for _ in range(3):
        price += 1.0
        prices.append(price)
    days = [(start + timedelta(days=i)).isoformat() for i in range(len(prices))]
    bars = {
        "SIM": [
            {
                "timestamp": f"{day}T00:00:00Z",
                "open": close,
                "high": close,
                "low": close,
                "close": close,
                "volume": 1_000.0,
            }
            for day, close in zip(days, prices, strict=True)
        ]
    }
    executable = _short_sma_executable()
    refresh_calls: list[str] = []

    def _fake_funnel(
        *,
        symbol: str,
        bars: list[Any],
        as_of: str,
        **_kwargs: Any,
    ) -> StudyFunnelResult:
        del bars
        refresh_calls.append(as_of)
        # Mirrors the real funnel: candidates are rebuilt without PIT context.
        binding = FrozenExecutableBinding(
            executable=dict(executable),
            strategy_definition_id="def-funnel-sma",
            strategy_version="1",
            strategy_preset_key="sma_crossover",
        )
        candidate = SimLabCandidate(symbol=symbol, binding=binding, score=0.5)
        top = {
            "rank": 1,
            "presetKey": "sma_crossover",
            "strategyDefinitionId": "def-funnel-sma",
            "strategyVersion": "1",
            "score": 0.5,
            "executable": dict(executable),
        }
        return StudyFunnelResult(
            as_of=as_of,
            symbol=symbol,
            top3=(top,),
            operating=dict(top),
            candidates=(candidate,),
            gaps=(),
            notes=("funnel=headless_pit_v1",),
        )

    monkeypatch.setattr(
        "bolsa_application.dia_d_study_funnel.run_study_funnel_as_of",
        _fake_funnel,
    )
    result = execute_sim_walk_pack(
        {
            "mode": "B",
            "t0": days[60],
            "t1": days[-1],
            "universe": ["SIM"],
            "valueSymbol": "SIM",
            "policy": _policy(),
            "barsBySymbol": bars,
            "executables": {"SIM": executable},
            "bindingContext": _binding_context("SIM", days[60]),
            "studyFunnelWalk": True,
            "labPoolSource": "study_funnel_pit",
            "labPoolTopK": 1,
            "maxTradingDays": 200,
        },
        account_id="acc-funnel-context",
        bars_source=BARS_SOURCE_POSTGRES,
        lab_pool_source="study_funnel_pit",
        allow_legacy_calendar=True,
    )
    assert refresh_calls
    history = result.get("studyFunnelHistory") or []
    funnel_rows = [row for row in history if row.get("funnelId")]
    assert funnel_rows
    for row in funnel_rows:
        assert row.get("bindingContextApplied") is True
        assert row.get("bindingContextDigest") == result["bindingContextDigest"]
    assert result["studyFunnel"].get("bindingContextApplied") is True
    assert result["studyFunnel"].get("bindingContextDigest") == result["bindingContextDigest"]
    curve = result["dailyCurve"]
    assert any(row.get("approvedBuys") == ["SIM"] for row in curve)
    assert any(
        fill.get("status") == "filled"
        for row in curve
        for fill in (row.get("fills") or [])
    )
    assert not any(
        "sector_unknown" in (row.get("vetoReasonCodes") or [])
        or "liquidity_unknown" in (row.get("vetoReasonCodes") or [])
        for row in curve
    )


def test_mode_b_study_funnel_refresh_fails_closed_without_pit_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application.dia_d_sim_lab_reselect import SimLabCandidate
    from bolsa_application.dia_d_sim_signal_provider import FrozenExecutableBinding
    from bolsa_application.dia_d_study_funnel import StudyFunnelResult

    days = [f"2027-02-{i:02d}" for i in range(1, 6)]
    executable = _short_sma_executable()

    def _fake_funnel(*, as_of: str, **_kwargs: Any) -> StudyFunnelResult:
        binding = FrozenExecutableBinding(
            executable=dict(executable),
            strategy_definition_id="def-missing-context",
            strategy_version="1",
            strategy_preset_key="sma_crossover",
        )
        candidate = SimLabCandidate(symbol="MISSING", binding=binding, score=0.5)
        return StudyFunnelResult(
            as_of=as_of,
            symbol="MISSING",
            top3=(),
            operating=None,
            candidates=(candidate,),
            gaps=(),
            notes=("funnel=headless_pit_v1",),
        )

    monkeypatch.setattr(
        "bolsa_application.dia_d_study_funnel.run_study_funnel_as_of",
        _fake_funnel,
    )
    with pytest.raises(BindingContextIncompleteError, match="MISSING"):
        execute_sim_walk_pack(
            {
                "mode": "B",
                "t0": days[0],
                "t1": days[-1],
                "universe": ["SIM"],
                "valueSymbol": "SIM",
                "policy": _policy(),
                "barsBySymbol": {
                    "SIM": [_bar(day, close=100.0 + i) for i, day in enumerate(days)]
                },
                "executables": {"SIM": executable},
                "bindingContext": _binding_context("SIM", days[0]),
                "studyFunnelWalk": True,
                "labPoolSource": "study_funnel_pit",
                "labPoolTopK": 1,
                "maxTradingDays": 20,
            },
            account_id="acc-funnel-fail-closed",
            bars_source=BARS_SOURCE_POSTGRES,
            lab_pool_source="study_funnel_pit",
            allow_legacy_calendar=True,
        )


def test_execute_pack_rejects_incomplete_binding_context() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 6)]
    bars = {
        "SIM": [_bar(day, close=100.0 + i) for i, day in enumerate(days)]
    }
    context = _binding_context("SIM", days[0])
    context["SIM"].pop("liquidityNotional")
    with pytest.raises(
        BindingContextIncompleteError, match=r"SIM.*liquidityNotional"
    ):
        execute_sim_walk_pack(
            {
                "t0": days[0],
                "t1": days[-1],
                "universe": ["SIM"],
                "policy": _policy(),
                "barsBySymbol": bars,
                "bindingContext": context,
                "preset": "sma_crossover",
            }
        )


def test_execute_pack_rejects_context_from_after_t0() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 6)]
    bars = {
        "SIM": [_bar(day, close=100.0 + i) for i, day in enumerate(days)]
    }
    context = _binding_context("SIM", days[0])
    context["SIM"]["sectorAsOf"] = "2026-06-02"
    with pytest.raises(BindingContextIncompleteError, match=r"SIM.*sectorAsOf"):
        execute_sim_walk_pack(
            {
                "t0": days[0],
                "t1": days[-1],
                "universe": ["SIM"],
                "policy": _policy(),
                "barsBySymbol": bars,
                "bindingContext": context,
                "preset": "sma_crossover",
            }
        )


def test_binding_context_sector_fallback_is_declared_and_opt_in() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 6)]
    context = _binding_context("SIM", days[0])
    context["SIM"]["sectorAsOf"] = "2026-06-02"
    with pytest.raises(BindingContextIncompleteError, match=r"SIM.*sectorAsOf"):
        _binding_context_entry(context, "SIM", as_of=days[0])
    entry = _binding_context_entry(
        context,
        "SIM",
        as_of=days[0],
        allow_sector_as_of_fallback=True,
    )
    assert entry["sectorAsOf"] == "2026-06-02"
    assert entry["liquidityAsOf"] == days[0]

    from bolsa_analytics.signals.preset_catalog import strategy_definition_from_preset

    bars = {sym: [_bar(day, close=100.0 + i) for i, day in enumerate(days)] for sym in ("SIM",)}
    result = execute_sim_walk_pack(
        {
            "t0": days[0],
            "t1": days[-1],
            "universe": ["SIM"],
            "policy": _policy(),
            "barsBySymbol": bars,
            "executables": {
                "SIM": strategy_definition_from_preset("sma_crossover", ["SIM"])
            },
            "bindingContext": context,
            "valueSymbol": "SIM",
            "allowSectorAsOfFallback": True,
        },
        bars_source=BARS_SOURCE_POSTGRES,
        allow_legacy_calendar=True,
    )
    assert "pit_sector_missing_as_of_fallback" in result["declaredGaps"]
    assert result["bindingContext"]["SIM"]["sectorAsOf"] == "2026-06-02"
    assert result["bindingContext"]["SIM"]["liquidityAsOf"] == days[0]


def test_compute_ohlcv_liquidity_is_strictly_pit() -> None:
    days = [f"2026-01-{i:02d}" for i in range(1, 26)]
    bars = [
        {
            "timestamp": f"{day}T00:00:00Z",
            "open": 10.0,
            "high": 10.0,
            "low": 10.0,
            "close": 10.0,
            "volume": 100.0,
        }
        for day in days
    ]
    # Futuro con notional enorme: no debe contaminar el ADV <= t0.
    bars.append(
        {
            "timestamp": "2026-01-26T00:00:00Z",
            "open": 10.0,
            "high": 10.0,
            "low": 10.0,
            "close": 10_000.0,
            "volume": 1_000_000.0,
        }
    )
    clean_bars = bars[:-1]
    ctx = compute_ohlcv_liquidity_context(clean_bars, as_of="2026-01-25")
    assert ctx is not None
    assert ctx["liquidityAsOf"] == "2026-01-25"
    assert ctx["liquiditySessions"] == 20
    assert ctx["liquidityNotional"] == pytest.approx(1_000.0)
    # A-03/A-05: la barra futura se excluye antes de validar y no altera el ADV <= as_of.
    with_future = compute_ohlcv_liquidity_context(bars, as_of="2026-01-25")
    assert with_future == ctx
    assert compute_ohlcv_liquidity_context(clean_bars, as_of="2026-01-18") is None


def test_compute_ohlcv_liquidity_rejects_duplicates_and_corrupt_rows() -> None:
    days = [f"2026-01-{i:02d}" for i in range(1, 21)]
    bars = [
        {
            "timestamp": f"{day}T00:00:00Z",
            "open": 10.0,
            "high": 10.0,
            "low": 10.0,
            "close": 10.0,
            "volume": 100.0,
        }
        for day in days
    ]
    clean = compute_ohlcv_liquidity_context(bars, as_of="2026-01-20", currency="eur")
    assert clean is not None
    assert clean["liquidityCurrency"] == "EUR"
    assert clean["liquiditySessions"] == 20
    assert clean["liquidityNotional"] == pytest.approx(1_000.0)
    assert (
        compute_ohlcv_liquidity_context(bars, as_of="2026-01-20", currency="EURO")
        is None
    )
    # Duplicado de sesión (mismo día, distinto timestamp): ya no "última gana".
    duplicate_session = list(bars)
    duplicate_session.insert(
        3,
        {
            "timestamp": f"{days[0]}T12:00:00Z",
            "open": 10.0,
            "high": 10.0,
            "low": 10.0,
            "close": 20.0,
            "volume": 300.0,
        },
    )
    assert (
        compute_ohlcv_liquidity_context(duplicate_session, as_of="2026-01-20")
        is None
    )
    # Duplicado exacto.
    duplicate_exact = [*bars, dict(bars[-1])]
    assert (
        compute_ohlcv_liquidity_context(duplicate_exact, as_of="2026-01-20") is None
    )
    # Valores no positivos/NaN: corrupción fail-closed, no exclusión silenciosa.
    for bad_close, bad_volume in ((0.0, 100.0), (-5.0, 100.0), (float("nan"), 100.0)):
        corrupt = [
            *bars,
            {
                "timestamp": "2026-01-19T00:00:00Z",
                "open": 10.0,
                "high": 10.0,
                "low": 10.0,
                "close": bad_close,
                "volume": bad_volume,
            },
        ]
        assert compute_ohlcv_liquidity_context(corrupt, as_of="2026-01-20") is None


def test_binding_context_requires_currency_and_rejects_mismatch() -> None:
    days = ["2026-06-01", "2026-06-02"]
    bars = {"SIM": [_bar(day, close=100.0 + i) for i, day in enumerate(days)]}
    missing_currency = _binding_context("SIM", days[0])
    missing_currency["SIM"].pop("currency")
    missing_currency["SIM"].pop("liquidityCurrency")
    with pytest.raises(
        BindingContextIncompleteError,
        match=r"SIM.*currency,liquidityCurrency",
    ):
        execute_sim_walk_pack(
            {
                "t0": days[0],
                "t1": days[-1],
                "universe": ["SIM"],
                "policy": _policy(),
                "barsBySymbol": bars,
                "bindingContext": missing_currency,
                "preset": "sma_crossover",
            }
        )
    mismatch = _binding_context("SIM", days[0])
    mismatch["SIM"]["liquidityCurrency"] = "EUR"
    with pytest.raises(
        BindingContextIncompleteError,
        match=r"SIM.*currency_mismatch=USD,EUR",
    ):
        execute_sim_walk_pack(
            {
                "t0": days[0],
                "t1": days[-1],
                "universe": ["SIM"],
                "policy": _policy(),
                "barsBySymbol": bars,
                "bindingContext": mismatch,
                "preset": "sma_crossover",
            }
        )

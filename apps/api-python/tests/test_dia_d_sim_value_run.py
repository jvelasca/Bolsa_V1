"""Run Sim Walk por valor — símbolo único, estrategia servidor y fail-closed."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

import bolsa_api.api.v1.routes.dia_d_sim as route
import bolsa_api.background.dia_d_sim_run_worker as worker
from bolsa_application.dia_d_sim_lab_reselect import SimLabCandidate
from bolsa_application.dia_d_sim_runs import (
    BARS_SOURCE_POSTGRES,
    VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS,
    derive_value_verdict,
    execute_sim_walk_pack,
    normalize_sim_run_payload,
)
from bolsa_application.dia_d_sim_signal_provider import FrozenExecutableBinding
from bolsa_application.portfolio_auto_policy import PortfolioAutoPolicy
from bolsa_domain.entities.dia_d_sim_run import SIM_RUN_STATUS_QUEUED, DiaDSimRun


@pytest.fixture(autouse=True)
def _dia_d_worker_available(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        route,
        "dia_d_sim_worker_status",
        lambda: {"canProcess": True, "reason": "ok"},
    )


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


def _bar(day: str, close: float = 100.0, *, open_: float | None = None) -> dict[str, Any]:
    return {
        "timestamp": f"{day}T00:00:00Z",
        "open": open_ if open_ is not None else close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 1_000.0,
    }


def _candidate(
    *,
    symbol: str = "AAA",
    def_id: str = "def-1",
    preset: str = "sma_crossover",
    fast: int = 5,
    slow: int = 20,
    version: str | None = None,
) -> SimLabCandidate:
    executable: dict[str, Any] = {
        "id": def_id,
        "presetKey": preset,
        "kind": "indicator_signals",
        "entries": {
            "operator": "all",
            "rules": [
                {
                    "type": "indicator_cross",
                    "leftSpec": {
                        "definitionId": "sma",
                        "parameters": {"period": fast},
                    },
                    "rightSpec": {
                        "definitionId": "sma",
                        "parameters": {"period": slow},
                    },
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
                    "leftSpec": {
                        "definitionId": "sma",
                        "parameters": {"period": fast},
                    },
                    "rightSpec": {
                        "definitionId": "sma",
                        "parameters": {"period": slow},
                    },
                    "direction": "bearish",
                    "signalKind": "exit",
                }
            ],
        },
    }
    if version is not None:
        executable["version"] = version
    return SimLabCandidate(
        symbol=symbol,
        binding=FrozenExecutableBinding(
            executable=executable,
            strategy_definition_id=def_id,
            strategy_version=version,
            strategy_preset_key=preset,
        ),
        score=1.0,
    )


def test_normalize_value_symbol_forces_single_symbol_universe() -> None:
    out = normalize_sim_run_payload(
        {
            "t0": "2026-01-01",
            "t1": "2026-01-10",
            "valueSymbol": "san.mc",
            "universe": [],
            "policy": _policy(),
        }
    )
    assert out["valueSymbol"] == "SAN.MC"
    assert out["universe"] == ["SAN.MC"]


def test_normalize_value_symbol_rejects_other_universe_and_client_strategy() -> None:
    with pytest.raises(ValueError, match="exactamente \\[valueSymbol\\]"):
        normalize_sim_run_payload(
            {
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "valueSymbol": "AAA",
                "universe": ["AAA", "BBB"],
                "policy": _policy(),
            }
        )
    with pytest.raises(ValueError, match="executables"):
        normalize_sim_run_payload(
            {
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "valueSymbol": "AAA",
                "universe": ["AAA"],
                "executables": {"AAA": {"id": "x"}},
                "policy": _policy(),
            }
        )
    with pytest.raises(ValueError, match="preset no admitido"):
        normalize_sim_run_payload(
            {
                "t0": "2026-01-01",
                "t1": "2026-01-10",
                "valueSymbol": "AAA",
                "universe": ["AAA"],
                "preset": "sma_crossover",
                "policy": _policy(),
            }
        )


def test_create_payload_accepts_value_instrument_id_and_sector_fallback() -> None:
    payload = route._create_payload(
        route.DiaDSimRunCreateDto(
            t0="2026-11-18",
            t1="2026-12-18",
            valueSymbol="san",
            valueInstrumentId="  cmvqgdwcp0000xn4gvuf7pqvl  ",
            allowSectorAsOfFallback=True,
        )
    )
    assert payload["valueSymbol"] == "SAN"
    assert payload["universe"] == ["SAN"]
    assert payload["valueInstrumentId"] == "cmvqgdwcp0000xn4gvuf7pqvl"
    assert payload["allowSectorAsOfFallback"] is True

    with pytest.raises(ValueError, match="valueInstrumentId requiere valueSymbol"):
        route._create_payload(
            route.DiaDSimRunCreateDto(
                t0="2026-11-18",
                t1="2026-12-18",
                valueInstrumentId="cmvqgdwcp0000xn4gvuf7pqvl",
            )
        )
    generic = route._create_payload(
        route.DiaDSimRunCreateDto(
            t0="2026-11-18",
            t1="2026-12-18",
            universe=["SAN"],
            allowSectorAsOfFallback=True,
        )
    )
    assert generic["allowSectorAsOfFallback"] is True
    assert "valueSymbol" not in generic
    assert generic["universe"] == ["SAN"]


@pytest.mark.asyncio
async def test_create_value_run_defaults_mode_b_and_freezes_active_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    async def _scope(*_a: Any, **_k: Any) -> str:
        return "acc-1"

    class _Store:
        def __init__(self, _session: Any) -> None:
            pass

        async def load(self, account_id: str) -> PortfolioAutoPolicy:
            return PortfolioAutoPolicy(
                account_id=account_id,
                enabled=True,
                max_risk_per_trade_pct=2.0,
                armed_at="2026-01-01T00:00:00Z",
                updated_at="2026-01-02T00:00:00Z",
                actor="ops",
                version=3,
            )

    class _Enqueue:
        def __init__(self, _repo: Any) -> None:
            pass

        async def execute_with_outcome(
            self, *, account_id: str, payload: dict[str, Any]
        ) -> Any:
            captured["payload"] = dict(payload)
            run = DiaDSimRun(
                id="run-value",
                account_id=account_id,
                status=SIM_RUN_STATUS_QUEUED,
                payload=dict(payload),
            )
            return SimpleNamespace(run=run, created=True)

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    monkeypatch.setattr(
        "bolsa_application.portfolio_auto_policy.PostgresPortfolioAutoPolicyStore",
        _Store,
    )
    monkeypatch.setattr(route, "EnqueueDiaDSimRun", _Enqueue)
    monkeypatch.setattr(route, "SqlAlchemyDiaDSimRunRepository", lambda _s: object())

    preflight_calls: list[dict[str, Any]] = []

    async def _preflight_ok(session: Any, **kwargs: Any) -> dict[str, Any]:
        preflight_calls.append({"session": session, **kwargs})
        return {
            "ok": True,
            "t0": kwargs.get("t0"),
            "gaps": [],
            "blockingGaps": [],
            "gapMessages": [],
        }

    monkeypatch.setattr(
        "bolsa_api.services.dia_d_sim_pit_preflight.collect_pit_preflight_report",
        _preflight_ok,
    )

    body = route.DiaDSimRunCreateDto(
        t0="2026-01-01",
        t1="2026-01-10",
        valueSymbol="aaa",
    )
    session = MagicMock()
    session.commit = AsyncMock()
    dto = await route.create_dia_d_sim_run(
        body,
        request=MagicMock(),
        session=session,
        account_id="acc-1",
    )
    assert dto.created is True
    payload = captured["payload"]
    assert payload["valueSymbol"] == "AAA"
    assert payload["universe"] == ["AAA"]
    assert payload["mode"] == "B"
    assert payload["policy"]["enabled"] is True
    assert "actor" not in payload["policy"]
    assert len(preflight_calls) == 1
    preflight_call = preflight_calls[0]
    assert preflight_call["session"] is session
    assert preflight_call["identifiers"] == ["AAA"]
    assert preflight_call["t0"] == "2026-01-01"
    assert preflight_call["allow_sector_as_of_fallback"] is False
    assert preflight_call["universe_mode"] == "value"
    assert preflight_call["universe_source"] == "argument:valueSymbol"


@pytest.mark.asyncio
async def test_create_value_run_rejects_when_pit_preflight_is_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _scope(*_a: Any, **_k: Any) -> str:
        return "acc-1"

    enqueue_calls: list[dict[str, Any]] = []

    class _Enqueue:
        def __init__(self, _repo: Any) -> None:
            pass

        async def execute_with_outcome(
            self, *, account_id: str, payload: dict[str, Any]
        ) -> Any:
            enqueue_calls.append({"account_id": account_id, "payload": payload})
            raise AssertionError("no debe encolarse un run bloqueado")

    preflight_calls: list[dict[str, Any]] = []

    async def _preflight_blocked(
        session: Any, **kwargs: Any
    ) -> dict[str, Any]:
        preflight_calls.append({"session": session, **kwargs})
        return {
            "ok": False,
            "t0": "2024-01-02",
            "gaps": ["fa_pit_missing"],
            "blockingGaps": ["fa_pit_missing"],
            "gapMessages": [
                "Sin dato todavía: falta FA PIT v2 con availableAt oficial ≤ DÍA-D."
            ],
        }

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    monkeypatch.setattr(route, "EnqueueDiaDSimRun", _Enqueue)
    monkeypatch.setattr(route, "SqlAlchemyDiaDSimRunRepository", lambda _s: object())
    monkeypatch.setattr(
        "bolsa_api.services.dia_d_sim_pit_preflight.collect_pit_preflight_report",
        _preflight_blocked,
    )

    body = route.DiaDSimRunCreateDto(
        t0="2024-01-02",
        t1="2024-01-10",
        valueSymbol="bbva",
        valueInstrumentId=" inst-bbva ",
        allowSectorAsOfFallback=True,
    )
    session = MagicMock()
    session.commit = AsyncMock()
    with pytest.raises(HTTPException) as exc:
        await route.create_dia_d_sim_run(
            body,
            request=MagicMock(),
            session=session,
            account_id="acc-1",
        )
    assert exc.value.status_code == 409
    detail = exc.value.detail
    assert detail["code"] == "pit_preflight_blocked"
    assert detail["message"] == (
        "Sin dato todavía: falta FA PIT v2 con availableAt oficial ≤ DÍA-D."
    )
    assert detail["t0"] == "2024-01-02"
    assert detail["gaps"] == ["fa_pit_missing"]
    assert detail["blockingGaps"] == ["fa_pit_missing"]
    assert detail["gapMessages"] == [
        "Sin dato todavía: falta FA PIT v2 con availableAt oficial ≤ DÍA-D."
    ]
    assert enqueue_calls == []
    session.commit.assert_not_called()
    assert len(preflight_calls) == 1
    preflight_call = preflight_calls[0]
    assert preflight_call["session"] is session
    assert preflight_call["identifiers"] == ["inst-bbva"]
    assert preflight_call["t0"] == "2024-01-02"
    assert preflight_call["allow_sector_as_of_fallback"] is True
    assert preflight_call["universe_mode"] == "value"
    assert preflight_call["universe_source"] == "argument:valueInstrumentId"


@pytest.mark.asyncio
async def test_create_value_run_rejects_client_preset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _scope(*_a: Any, **_k: Any) -> str:
        return "acc-1"

    monkeypatch.setattr(route, "resolve_account_scope_or_default", _scope)
    body = route.DiaDSimRunCreateDto(
        t0="2026-01-01",
        t1="2026-01-10",
        valueSymbol="AAA",
        preset="sma_crossover",
    )
    with pytest.raises(HTTPException) as exc:
        await route.create_dia_d_sim_run(
            body,
            request=MagicMock(),
            session=MagicMock(),
            account_id="acc-1",
        )
    assert exc.value.status_code == 400
    assert "preset" in str(exc.value.detail)


@pytest.mark.asyncio
async def test_value_strategy_mode_b_resolves_headless_funnel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application.dia_d_study_funnel import StudyFunnelResult

    candidates = (
        _candidate(def_id="def-hi", version="1"),
        _candidate(def_id="def-lo", version="2"),
        _candidate(def_id="def-third", version="3"),
    )

    def _fake_funnel(**_kwargs: Any) -> StudyFunnelResult:
        top3 = tuple(
            {
                "rank": index,
                "presetKey": cand.binding.strategy_preset_key,
                "strategyDefinitionId": cand.binding.strategy_definition_id,
                "score": 1.0 - index * 0.1,
                "executable": dict(cand.binding.executable),
            }
            for index, cand in enumerate(candidates, start=1)
        )
        return StudyFunnelResult(
            as_of="2026-01-15",
            symbol="AAA",
            top3=top3,
            operating=dict(top3[0]),
            candidates=candidates,
            gaps=(),
            notes=("funnel=headless_pit_v1",),
        )

    monkeypatch.setattr(
        "bolsa_application.dia_d_study_funnel.run_study_funnel_as_of",
        _fake_funnel,
    )
    pack: dict[str, Any] = {
        "mode": "B",
        "t0": "2026-01-15",
        "t1": "2026-02-15",
        "universe": ["AAA"],
        "valueSymbol": "AAA",
        "labPoolTopK": 2,
        "barsBySymbol": {"AAA": [_bar("2026-01-15")]},
    }
    await worker._resolve_value_strategy(
        pack, session=object(), symbol="AAA", account_id="acc-1"  # type: ignore[arg-type]
    )
    assert pack["labPoolSource"] == "study_funnel_pit"
    assert pack["studyFunnelWalk"] is True
    assert len(pack["labCandidates"]) == 3
    assert pack["executables"]["AAA"]["id"] == "def-hi"
    identity = pack["strategyIdentity"]
    assert identity["source"] == "study_funnel_pit"
    assert identity["mode"] == "B"
    assert identity["selection"] == "headless_funnel_as_of_d"
    assert identity["strategyVersion"] == "1"
    assert len(identity["top3"]) == 3

    from bolsa_application.dia_d_sim_runs import strategy_identity_gaps

    assert strategy_identity_gaps(identity) == []


@pytest.mark.asyncio
async def test_value_strategy_mode_a_uses_durable_identity_not_default_preset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _empty_fetch(**_kwargs: Any) -> Any:
        return SimpleNamespace(candidates=())

    async def _durable(**_kwargs: Any) -> tuple[dict[str, Any], str]:
        exe = dict(_candidate(def_id="durable-1", version="3").binding.executable)
        return exe, "durable_value_strategy_definition"

    monkeypatch.setattr(worker, "_fetch_research_trials_candidates", _empty_fetch)
    monkeypatch.setattr(worker, "_resolve_durable_value_executable", _durable)
    pack: dict[str, Any] = {
        "mode": "A",
        "t0": "2026-01-15",
        "t1": "2026-02-15",
        "universe": ["AAA"],
        "valueSymbol": "AAA",
    }
    await worker._resolve_value_strategy(
        pack, session=object(), symbol="AAA", account_id="acc-1"  # type: ignore[arg-type]
    )
    assert pack["executables"]["AAA"]["id"] == "durable-1"
    assert pack["strategyIdentity"]["source"] == "durable_value_strategy_definition"
    assert pack["strategyIdentity"]["strategyDefinitionId"] == "durable-1"
    assert pack["strategyIdentity"]["strategyVersion"] == "3"
    assert "strategy_definition_id_not_declared" not in pack["declaredGaps"]


@pytest.mark.asyncio
async def test_value_strategy_mode_b_without_funnel_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_application.dia_d_study_funnel import StudyFunnelResult

    def _empty_funnel(**_kwargs: Any) -> StudyFunnelResult:
        return StudyFunnelResult(
            as_of="2026-01-15",
            symbol="AAA",
            top3=(),
            operating=None,
            candidates=(),
            gaps=("funnel_insufficient_bars",),
            notes=("funnel=headless_pit_v1",),
        )

    monkeypatch.setattr(
        "bolsa_application.dia_d_study_funnel.run_study_funnel_as_of",
        _empty_funnel,
    )
    pack: dict[str, Any] = {
        "mode": "B",
        "t0": "2026-01-15",
        "t1": "2026-02-15",
        "universe": ["AAA"],
        "valueSymbol": "AAA",
        "labPoolTopK": 3,
    }
    with pytest.raises(worker.ValueStrategyNotResolvedError, match="embudo headless"):
        await worker._resolve_value_strategy(
            pack, session=object(), symbol="AAA", account_id="acc-1"  # type: ignore[arg-type]
        )


@pytest.mark.asyncio
async def test_value_strategy_fails_closed_with_strategy_not_resolved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _empty_fetch(**_kwargs: Any) -> Any:
        return SimpleNamespace(candidates=())

    async def _none(**_kwargs: Any) -> None:
        return None

    monkeypatch.setattr(worker, "_fetch_research_trials_candidates", _empty_fetch)
    monkeypatch.setattr(worker, "_resolve_durable_value_executable", _none)
    pack: dict[str, Any] = {
        "mode": "A",
        "t0": "2026-01-15",
        "t1": "2026-02-15",
        "universe": ["AAA"],
        "valueSymbol": "AAA",
    }
    with pytest.raises(worker.ValueStrategyNotResolvedError, match="strategy_not_resolved"):
        await worker._resolve_value_strategy(
            pack, session=object(), symbol="AAA", account_id="acc-1"  # type: ignore[arg-type]
        )


def test_execute_value_run_without_strategy_fails_closed() -> None:
    days = ["2026-06-01", "2026-06-02"]
    with pytest.raises(ValueError, match="strategy_not_resolved"):
        execute_sim_walk_pack(
            {
                "mode": "A",
                "t0": days[0],
                "t1": days[-1],
                "universe": ["SIM"],
                "valueSymbol": "SIM",
                "policy": _policy(),
                "barsBySymbol": {"SIM": [_bar(d, 100.0 + i) for i, d in enumerate(days)]},
            },
            bars_source=BARS_SOURCE_POSTGRES,
        )


def test_execute_value_run_includes_identity_policy_and_gaps() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 8)]
    bars = {"SIM": [_bar(d, 100.0 + i, open_=99.0 + i) for i, d in enumerate(days)]}
    exe = dict(_candidate(def_id="def-v", version="2").binding.executable)
    identity = {
        "mode": "A",
        "source": "durable_value_strategy_definition",
        "symbol": "SIM",
        "asOf": days[0],
        "strategyDefinitionId": "def-v",
        "strategyVersion": "2",
        "presetKey": "sma_crossover",
        "candidates": [
            {
                "symbol": "SIM",
                "strategyDefinitionId": "def-v",
                "strategyVersion": "2",
                "presetKey": "sma_crossover",
            }
        ],
    }
    result = execute_sim_walk_pack(
        {
            "mode": "A",
            "t0": days[0],
            "t1": days[-1],
            "universe": ["SIM"],
            "valueSymbol": "SIM",
            "policy": _policy(),
            "barsBySymbol": bars,
            "bindingContext": _binding_context("SIM", days[0]),
            "executables": {"SIM": exe},
            "strategyIdentity": identity,
            "declaredGaps": ["durable_identity_selected_as_of_t0"],
        },
        bars_source=BARS_SOURCE_POSTGRES,
        allow_legacy_calendar=True,
    )
    assert result["valueSymbol"] == "SIM"
    assert result["studyExperiment"] == "counterfactual"
    assert result["metrics"]["studyExperiment"] == "counterfactual"
    assert result["honestyLabel"] == "hindsight"
    assert result["strategyIdentity"]["strategyDefinitionId"] == "def-v"
    assert result["policyIdentity"]["frozen"] is True
    assert result["policyIdentity"]["knobs"]["enabled"] is True
    assert "durable_identity_selected_as_of_t0" in result["declaredGaps"]
    assert result["dailyCurve"]
    assert result["barsSource"] == BARS_SOURCE_POSTGRES
    verdict = result["valueVerdict"]
    assert verdict["source"] == "server"
    assert verdict["verdict"] in {"CONFIRMED", "REFUTED", "INCONCLUSIVE"}
    assert verdict["strategyDefinitionId"] == "def-v"
    assert isinstance(verdict["proposedActions"], list)
    assert verdict["proposedActions"]
    assert "feedbackActions" in result or result.get("feedbackActions") is None


def test_execute_value_run_mode_b_labels_walk_forward() -> None:
    days = [f"2026-06-{i:02d}" for i in range(1, 8)]
    bars = {"SIM": [_bar(d, 100.0 + i, open_=99.0 + i) for i, d in enumerate(days)]}
    cand = _candidate(symbol="SIM", def_id="def-wf", version="1")
    result = execute_sim_walk_pack(
        {
            "mode": "B",
            "t0": days[0],
            "t1": days[-1],
            "universe": ["SIM"],
            "valueSymbol": "SIM",
            "policy": _policy(),
            "barsBySymbol": bars,
            "bindingContext": _binding_context("SIM", days[0]),
            "labCandidates": [
                {
                    "symbol": "SIM",
                    "rank": 1,
                    "score": 1.0,
                    "executable": dict(cand.binding.executable),
                    "strategyDefinitionId": "def-wf",
                    "strategyVersion": "1",
                    "presetKey": "sma_crossover",
                }
            ],
            "labPoolSource": "study_funnel_pit",
        },
        bars_source=BARS_SOURCE_POSTGRES,
        lab_pool_source="study_funnel_pit",
        allow_legacy_calendar=True,
    )
    assert result["studyExperiment"] == "walk_forward"
    assert result["metrics"]["studyExperiment"] == "walk_forward"
    assert result["honestyLabel"] == "walk-forward"
    assert result["valueSymbol"] == "SIM"


def test_derive_value_verdict_confirmed_when_beats_buy_hold() -> None:
    verdict = derive_value_verdict(
        metrics={
            "netReturnPct": 12.5,
            "excessVsBuyHoldPct": 4.0,
            "closedRoundTrips": [{"symbol": "AAA"}, {"symbol": "AAA"}],
        },
        strategy_identity={
            "strategyDefinitionId": "def-1",
            "strategyVersion": "3",
        },
    )
    assert verdict["verdict"] == "CONFIRMED"
    assert verdict["signal"] == "dia_d_confirmed"
    assert verdict["reason"] == "beats_buy_and_hold"
    assert verdict["proposedActions"][0]["kind"] == "dia_d_confirmed"
    assert verdict["strategyDefinitionId"] == "def-1"
    assert verdict["strategyVersion"] == "3"
    assert verdict["minClosedRoundTrips"] == VALUE_VERDICT_MIN_CLOSED_ROUND_TRIPS


def test_derive_value_verdict_refuted_and_relab_when_lags() -> None:
    verdict = derive_value_verdict(
        metrics={
            "netReturnPct": 1.0,
            "excessVsBuyHoldPct": -2.5,
            "closedRoundTrips": [{}, {}],
        }
    )
    assert verdict["verdict"] == "REFUTED"
    assert verdict["signal"] == "dia_d_refuted"
    assert verdict["reason"] == "lags_buy_and_hold"
    kinds = [row["kind"] for row in verdict["proposedActions"]]
    assert kinds == ["dia_d_refuted", "relab_enqueued"]


def test_derive_value_verdict_inconclusive_without_enough_trips() -> None:
    verdict = derive_value_verdict(
        metrics={
            "netReturnPct": 8.0,
            "excessVsBuyHoldPct": 3.0,
            "closedRoundTrips": [{"symbol": "AAA"}],
        }
    )
    assert verdict["verdict"] == "INCONCLUSIVE"
    assert verdict["signal"] is None
    assert verdict["reason"] == "insufficient_closed_round_trips"
    assert verdict["proposedActions"][0]["kind"] == "relab_enqueued"

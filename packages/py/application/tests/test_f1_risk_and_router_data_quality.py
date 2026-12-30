"""F1 / A-02 — contrato de calidad obligatorio en RiskDecision y ExecutionRouter."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from policy_metrics_fakes import MeasuredInstruments

from bolsa_analytics.cognitive.data_quality_contract import (
    DataQualityContractError,
    build_data_quality_contract,
    validate_data_quality_contract,
)
from bolsa_analytics.signals.strategy import SignalEventV1
from bolsa_application.execution_router import ExecutionRouter
from bolsa_application.risk_engine import RiskDecision, check_opening
from bolsa_domain.entities.execution_policy import ExecutionPolicyRecord


class _FakePolicyRepo:
    def __init__(self, policy: ExecutionPolicyRecord) -> None:
        self._policy = policy

    async def get_policy(self, policy_id: str) -> ExecutionPolicyRecord | None:
        return self._policy if self._policy.id == policy_id else None


class _FakeAccount:
    id = "acc-1"
    type = "simulated"
    status = "active"
    is_default = True
    initial_deposit = 10_000.0
    active_profile_id = None


class _FakeScope:
    account = _FakeAccount()


class _FakeAccountRepo:
    async def resolve_scope(self, account_id: str, portfolio_id: str | None = None):
        _ = account_id, portfolio_id
        return _FakeScope()

    async def get_account(self, account_id: str) -> _FakeAccount:
        _ = account_id
        return _FakeAccount()

    async def get_settings_json(self, account_id: str) -> dict[str, Any]:
        _ = account_id
        return {
            "operatingBook": {
                "mode": "auto",
                "autoArmed": True,
                "autoArmedAt": "2026-08-30T00:00:00Z",
                "maxOpenPositions": 10,
                "defaultSizePctOfCash": 10,
                "countryPrefer": "home_first",
            }
        }

    async def merge_settings_json(self, account_id: str, fragment: dict[str, Any]) -> None:
        _ = account_id, fragment
        return None


class _FakeSummary:
    def __init__(self, positions: list[Any] | None = None) -> None:
        self.positions = positions or []
        self.total_equity = 10_000.0

    async def execute(self, account_id: str | None = None, portfolio_id: str | None = None):
        _ = account_id, portfolio_id
        return self


class _FakeTrade:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def execute(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        tx = type("Tx", (), {"id": "tx-f1"})()
        return type("TradeResult", (), {"transaction": tx})()


class _FakeJournal:
    def __init__(self) -> None:
        self.entries: list[Any] = []

    async def append(self, entry: Any) -> Any:
        self.entries.append(entry)
        return entry


class _FakeCognitiveStore:
    def __init__(self) -> None:
        self.sessions: list[Any] = []
        self.memories: list[Any] = []

    async def append_decision_session(self, record: Any) -> Any:
        self.sessions.append(record)
        return record

    async def append_decision_memory(self, record: Any) -> Any:
        self.memories.append(record)
        return record


class _FakeEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    async def publish(
        self,
        event_type: str,
        payload: dict[str, Any],
        *,
        correlation_id: str | None = None,
        user_id: str | None = None,
    ) -> None:
        _ = correlation_id, user_id
        self.events.append((event_type, payload))


def _policy(**definition: Any) -> ExecutionPolicyRecord:
    return ExecutionPolicyRecord(
        id="pol-f1",
        name="pol-f1",
        definition={"signalKinds": ["entry_long"], **definition},
        mode="paper_auto",
        account_id="acc-1",
        strategy_definition_id=None,
        origin="test",
        enabled=True,
        user_id=None,
        created_at="2026-08-26T00:00:00Z",
        updated_at="2026-08-26T00:00:00Z",
    )


def _signal(*, fresh: bool = True) -> SignalEventV1:
    timestamp = (
        (datetime.now(UTC) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        if fresh
        else "2026-08-30T12:00:00Z"
    )
    return SignalEventV1(
        id="sig-f1",
        instrument_id="inst-1",
        timestamp=timestamp,
        kind="entry_long",
        strategy_definition_id="st-1",
        strategy_version=1,
        bar_index=0,
        price=10.0,
    )


def _hit(signal: SignalEventV1) -> dict[str, Any]:
    plan = {
        "decisionId": "dec-f1",
        "instrumentId": "inst-1",
        "direction": "long",
        "status": "TRIGGERED",
        "quantity": 5.0,
        "entry": 10.0,
        "structuralStop": 9.5,
        "riskAmount": 2.5,
        "initialRiskR": 1,
        "whyNot": [],
        "executionAllowed": True,
    }
    return {
        "instrumentId": "inst-1",
        "symbol": "SAN",
        "autoSource": "estudio_dictamen",
        "tradePlan": plan,
        "signal": {
            "id": signal.id,
            "instrumentId": signal.instrument_id,
            "timestamp": signal.timestamp,
            "kind": signal.kind,
            "strategyDefinitionId": signal.strategy_definition_id,
            "strategyVersion": signal.strategy_version,
            "barIndex": signal.bar_index,
            "price": signal.price,
        },
    }


def _router(
    *,
    policy: ExecutionPolicyRecord,
    gate: bool,
    cognitive_store: _FakeCognitiveStore | None = None,
    journal: _FakeJournal | None = None,
    event_bus: _FakeEventBus | None = None,
    positions: list[Any] | None = None,
) -> ExecutionRouter:
    return ExecutionRouter(
        policy_repo=_FakePolicyRepo(policy),  # type: ignore[arg-type]
        account_repo=_FakeAccountRepo(),  # type: ignore[arg-type]
        strategy_repo=object(),  # type: ignore[arg-type]
        backtest_repo=object(),  # type: ignore[arg-type]
        execute_trade=_FakeTrade(),  # type: ignore[arg-type]
        portfolio_summary=_FakeSummary(positions),  # type: ignore[arg-type]
        profile_store=None,
        enforce_cognitive_gate=gate,
        cognitive_store=cognitive_store,  # type: ignore[arg-type]
        journal_writer=journal,
        event_bus=event_bus,  # type: ignore[arg-type]
        instrument_repo=MeasuredInstruments(),  # type: ignore[arg-type]
    )


def test_risk_decision_cannot_be_created_without_quality_contract() -> None:
    with pytest.raises(DataQualityContractError):
        RiskDecision(verdict="DENY", reasons=("kill_switch_active",))


def test_risk_decision_rejects_invalid_quality_contract() -> None:
    contract = build_data_quality_contract(
        {"marketData": {"value": 1.0, "freshness": "fresh"}}
    )
    contract["fields"]["marketData"]["value"] = 99.0
    with pytest.raises(DataQualityContractError):
        RiskDecision(verdict="ALLOW", reasons=(), data_quality=contract)


def test_check_opening_always_attaches_valid_contract_and_preserves_supplied_one() -> None:
    defaulted = check_opening(
        profile=None,
        instrument_id="i1",
        symbol="SAN",
        trade_type="buy",
        quantity=1,
        price=10,
        signal_kind="entry_long",
        kill_switch=True,
    )
    assert defaulted.data_quality is not None
    dumped = defaulted.to_dict()
    assert dumped["dataQuality"] is not None
    validated_missing = validate_data_quality_contract(dumped["dataQuality"])
    assert validated_missing["summary"]["blocksNewEntry"] is True
    assert validated_missing["fields"]["marketData"]["valueState"] == "not_evaluated"

    supplied = build_data_quality_contract(
        {"marketData": {"value": 123.5, "freshness": "fresh"}},
        as_of=datetime.now(UTC).isoformat(),
    )
    decision = check_opening(
        profile=None,
        instrument_id="i1",
        symbol="SAN",
        trade_type="buy",
        quantity=1,
        price=10,
        signal_kind="entry_long",
        kill_switch=True,
        data_quality=supplied,
    )
    assert decision.to_dict()["dataQuality"] == validate_data_quality_contract(supplied)


def test_check_opening_fails_closed_on_invalid_supplied_contract() -> None:
    invalid = build_data_quality_contract(
        {"marketData": {"value": 1.0, "freshness": "fresh"}}
    )
    invalid["fields"]["marketData"]["value"] = 99.0
    with pytest.raises(DataQualityContractError):
        check_opening(
            profile=None,
            instrument_id="i1",
            symbol="SAN",
            trade_type="buy",
            quantity=1,
            price=10,
            signal_kind="entry_long",
            data_quality=invalid,
        )


@pytest.mark.asyncio
async def test_accepted_session_never_persists_null_quality(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    policy = _policy()
    store = _FakeCognitiveStore()
    journal = _FakeJournal()
    router = _router(
        policy=policy,
        gate=False,
        cognitive_store=store,
        journal=journal,
    )
    signal = _signal()
    result = await router._execute_paper_trade(
        policy,
        signal,
        hit=_hit(signal),
        sizing_value=1000.0,
    )
    assert result.status == "trade_executed", result.reason
    accepted = [record for record in store.sessions if record.payload.get("execution", {}).get("status") == "accepted"]
    assert len(accepted) == 1
    risk_engine = accepted[0].payload["policyGate"]["riskEngine"]
    assert risk_engine["dataQuality"] is not None
    validate_data_quality_contract(risk_engine["dataQuality"])
    lineage_engine = accepted[0].payload["lineage"]["riskEngine"]
    assert lineage_engine["dataQuality"] == risk_engine["dataQuality"]


@pytest.mark.asyncio
async def test_veto_journal_lineage_and_session_share_same_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PAPER_D_EXECUTE", "1")
    policy = _policy(bookMaxOpenPositions=1)
    store = _FakeCognitiveStore()
    journal = _FakeJournal()
    bus = _FakeEventBus()
    router = _router(
        policy=policy,
        gate=True,
        cognitive_store=store,
        journal=journal,
        event_bus=bus,
        positions=[SimpleNamespace(instrument_id="held", quantity=1.0, market_value=10.0, sector=None)],
    )
    signal = _signal()
    result = await router._execute_paper_trade(
        policy,
        signal,
        hit=_hit(signal),
        sizing_value=1000.0,
    )
    assert result.status == "skipped"
    assert result.reason is not None and "book_max_open_positions" in result.reason

    gate_events = [entry for entry in journal.entries if entry.event_type == "gate_evaluated"]
    assert len(gate_events) == 1
    journal_quality = gate_events[0].payload["dataQuality"]
    assert journal_quality is not None
    validate_data_quality_contract(journal_quality)

    veto_events = [payload for name, payload in bus.events if name == "execution.order_vetoed"]
    assert len(veto_events) == 1
    assert veto_events[0]["riskEngine"]["dataQuality"] == journal_quality

    veto_sessions = [
        record
        for record in store.sessions
        if record.payload.get("execution", {}).get("status") == "vetoed"
    ]
    assert len(veto_sessions) == 1
    session_engine = veto_sessions[0].payload["policyGate"]["riskEngine"]
    assert session_engine["dataQuality"] == journal_quality
    assert veto_sessions[0].payload["lineage"]["riskEngine"]["dataQuality"] == journal_quality


@pytest.mark.asyncio
async def test_persist_risk_session_rejects_flat_dict_without_quality() -> None:
    policy = _policy()
    store = _FakeCognitiveStore()
    router = _router(policy=policy, gate=False, cognitive_store=store)
    with pytest.raises(DataQualityContractError):
        await router._persist_risk_session(
            kind="paper_auto",
            instrument_id="inst-1",
            account_id="acc-1",
            symbol="SAN",
            risk_decision={"verdict": "ALLOW", "reasons": ["fill"]},
            execution_status="accepted",
        )
    assert store.sessions == []

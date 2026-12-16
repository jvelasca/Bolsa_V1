"""A-02 — DTO del monitor tipa y valida el contrato de calidad (nunca ``None``)."""

from __future__ import annotations

from bolsa_analytics.cognitive.data_quality_contract import (
    build_data_quality_contract,
    validate_data_quality_contract,
)
from bolsa_api.api.v1.routes.auto_operational_monitor import AutoMonitorCycleDecisionDto


def _valid() -> dict:
    return build_data_quality_contract(
        {"marketData": {"value": 0, "freshness": "fresh"}},
        as_of="2026-12-16T10:00:00Z",
    )


def test_dto_missing_quality_reflects_explicit_absence_contract() -> None:
    dto = AutoMonitorCycleDecisionDto(decisionId="D-1")
    assert dto.dataQuality is not None
    dumped = dto.model_dump(by_alias=True)
    validated = validate_data_quality_contract(dumped["dataQuality"])
    assert validated["fields"]["marketData"]["reason"] == "decision_quality_missing"
    assert validated["summary"]["blocksNewEntry"] is True


def test_dto_invalid_quality_reflects_absence_contract() -> None:
    tampered = _valid()
    tampered["fields"]["marketData"]["value"] = 99
    dto = AutoMonitorCycleDecisionDto(decisionId="D-2", dataQuality=tampered)
    validated = validate_data_quality_contract(dto.model_dump()["dataQuality"])
    assert validated["fields"]["marketData"]["reason"].startswith(
        "decision_quality_invalid:"
    )


def test_dto_valid_quality_roundtrips_with_zero_preserved() -> None:
    contract = _valid()
    dto = AutoMonitorCycleDecisionDto(decisionId="D-3", dataQuality=contract)
    dumped = dto.model_dump(by_alias=True)
    assert dumped["dataQuality"]["fields"]["marketData"]["value"] == 0
    assert validate_data_quality_contract(dumped["dataQuality"]) == contract

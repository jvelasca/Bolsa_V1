"""A-09 — DTO de dictamen diario propaga y valida ``dataQuality`` (nunca ``null``)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from bolsa_analytics.cognitive.data_quality_contract import (
    build_data_quality_contract,
    validate_data_quality_contract,
)
from bolsa_api.schemas.instrument_daily_opinions import to_instrument_daily_opinion_dto
from bolsa_infrastructure.database.repositories.instrument_daily_opinion_repository import (
    InstrumentDailyOpinionRecord,
)

NOW = datetime(2026, 12, 16, 18, 0, tzinfo=UTC)


def _valid() -> dict:
    return build_data_quality_contract(
        {
            "eod_bar": {
                "value": "2026-12-16",
                "freshness": "fresh",
                "source": "ohlcv_d1",
            },
            "position_open": {
                "value": "closed",
                "freshness": "fresh",
                "source": "position_state",
            },
        },
        as_of=NOW.isoformat(),
        provenance={"source": "daily_opinion_service"},
    )


def _record(data_quality: dict | None) -> InstrumentDailyOpinionRecord:
    return InstrumentDailyOpinionRecord(
        id="ido_1",
        instrument_id="inst-1",
        account_id="acc-1",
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
        idempotency_key="inst-1|2026-12-16|on_demand|acc-1",
        computed_at=NOW,
        created_at=NOW,
        updated_at=NOW,
        position_open=False,
        data_quality=data_quality,
    )


def test_dto_valid_data_quality_roundtrips() -> None:
    contract = _valid()
    dto = to_instrument_daily_opinion_dto(_record(contract))
    dumped = dto.model_dump(by_alias=True)
    assert dumped["dataQuality"] is not None
    assert validate_data_quality_contract(dumped["dataQuality"]) == contract


def test_dto_missing_data_quality_becomes_explicit_absence_contract() -> None:
    dto = to_instrument_daily_opinion_dto(_record(None))
    dumped = dto.model_dump(by_alias=True)
    assert dumped["dataQuality"] is not None
    validated = validate_data_quality_contract(dumped["dataQuality"])
    assert validated["fields"]["marketData"]["reason"] == "decision_quality_missing"
    assert validated["summary"]["blocksNewEntry"] is True


def test_dto_tampered_data_quality_becomes_explicit_absence_contract() -> None:
    tampered = _valid()
    tampered["fields"]["eod_bar"]["value"] = "1999-01-01"
    dto = to_instrument_daily_opinion_dto(_record(tampered))
    dumped = dto.model_dump(by_alias=True)
    assert dumped["dataQuality"] is not None
    validated = validate_data_quality_contract(dumped["dataQuality"])
    assert validated["fields"]["marketData"]["reason"].startswith(
        "decision_quality_invalid:"
    )
    assert validated["summary"]["blocksNewEntry"] is True

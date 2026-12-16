"""Importador PIT de sector — validaciones fail-closed y sin sobrescritura."""

from __future__ import annotations

from datetime import date
from typing import Any

from bolsa_application.dia_d_sector_pit_import import (
    SectorObservationRecord,
    build_sector_observation_import_plan,
)

_TODAY = date(2026, 2, 1)
_KNOWN = {"02f4563312794f9a813d60f1a": "02f4563312794f9a813d60f1a"}


def _row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "instrument_id": "02f4563312794f9a813d60f1a",
        "as_of": "2025-12-31",
        "sector": "consumer cyclical",
        "source": "external_sector_history",
        "source_reference": "export:2025:OR:row=17",
        "source_version": "2025.1",
        "retrieved_at": "2026-01-02T10:00:00Z",
    }
    row.update(overrides)
    return row


def test_valid_batch_plans_insert_with_canonical_instrument_id() -> None:
    plan = build_sector_observation_import_plan(
        [_row(instrument_id="02F4563312794F9A813D60F1A")],
        known_instrument_ids=_KNOWN,
        today=_TODAY,
    )
    assert plan.ok is True
    assert len(plan.to_insert) == 1
    inserted = plan.to_insert[0]
    assert inserted.instrument_id == "02f4563312794f9a813d60f1a"
    assert inserted.as_of == "2025-12-31"
    assert inserted.source_reference == "export:2025:OR:row=17"
    assert plan.summary() == {
        "ok": True,
        "toInsert": 1,
        "duplicates": 0,
        "conflicts": 0,
        "rejected": 0,
    }


def test_rejects_missing_provenance_invalid_dates_unknown_instrument_and_backdating() -> None:
    rows = [
        _row(source_reference=""),
        _row(source_version=""),
        _row(source=""),
        _row(source="instruments.sector"),
        _row(instrument_id="ffffffffffffffffffffffff"),
        _row(as_of="2026-02-02"),
        _row(as_of="2025-12-31", retrieved_at="2025-12-30T00:00:00Z"),
        _row(retrieved_at="2026-02-02T00:00:00Z"),
        _row(as_of="2025-13-40"),
        "not-an-object",
    ]
    plan = build_sector_observation_import_plan(
        rows,
        known_instrument_ids=_KNOWN,
        today=_TODAY,
    )
    assert plan.ok is False
    assert plan.to_insert == ()
    assert len(plan.rejected) == len(rows)
    reasons = {reason for item in plan.rejected for reason in item["reasons"]}
    assert "source_reference_missing" in reasons
    assert "source_version_missing" in reasons
    assert "source_missing" in reasons
    assert "backdating_from_current_catalog_forbidden" in reasons
    assert "instrument_unknown:ffffffffffffffffffffffff" in reasons
    assert "as_of_future" in reasons
    assert "as_of_after_retrieved_at" in reasons
    assert "retrieved_at_future" in reasons
    assert "as_of_invalid" in reasons
    assert "row_not_object" in reasons


def test_existing_identical_is_duplicate_and_conflict_is_not_overwritten() -> None:
    existing = [
        SectorObservationRecord(
            instrument_id="02f4563312794f9a813d60f1a",
            as_of="2025-12-31",
            sector="consumer cyclical",
            source="external_sector_history",
            source_reference="export:2025:OR:row=17",
            source_version="2025.1",
            retrieved_at="2026-01-02T10:00:00+00:00",
        ),
        SectorObservationRecord(
            instrument_id="02f4563312794f9a813d60f1a",
            as_of="2025-11-30",
            sector="consumer cyclical",
            source="external_sector_history",
            source_reference="export:2025:OR:row=16",
            source_version="2025.1",
            retrieved_at="2026-01-02T10:00:00+00:00",
        ),
    ]
    duplicate_plan = build_sector_observation_import_plan(
        [_row()],
        known_instrument_ids=_KNOWN,
        existing=existing,
        today=_TODAY,
    )
    assert duplicate_plan.ok is True
    assert duplicate_plan.to_insert == ()
    assert len(duplicate_plan.duplicates) == 1
    assert duplicate_plan.duplicates[0]["reason"] == "duplicate_existing"

    conflict_plan = build_sector_observation_import_plan(
        [_row(as_of="2025-11-30", sector="technology")],
        known_instrument_ids=_KNOWN,
        existing=existing,
        today=_TODAY,
    )
    assert conflict_plan.ok is False
    assert conflict_plan.to_insert == ()
    assert len(conflict_plan.conflicts) == 1
    assert conflict_plan.conflicts[0]["reason"] == "conflict_existing"
    assert conflict_plan.conflicts[0]["existingSector"] == "consumer cyclical"


def test_batch_conflict_blocks_whole_batch_and_identical_duplicates_skip() -> None:
    rows = [
        _row(),
        _row(),
        _row(as_of="2025-11-30", sector="energy"),
        _row(as_of="2025-11-30", sector="technology"),
    ]
    plan = build_sector_observation_import_plan(
        rows,
        known_instrument_ids=_KNOWN,
        today=_TODAY,
    )
    assert plan.ok is False
    assert len(plan.conflicts) == 1
    assert plan.conflicts[0]["reason"] == "conflict_in_batch"
    assert len(plan.duplicates) == 1
    assert plan.duplicates[0]["reason"] == "duplicate_in_batch"
    # El plan conserva candidatos, pero ``ok=False`` bloquea cualquier escritura.
    assert len(plan.to_insert) == 2

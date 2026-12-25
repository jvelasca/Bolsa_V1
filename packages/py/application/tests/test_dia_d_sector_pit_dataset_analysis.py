"""Análisis puro del dataset sectorial PIT — cobertura, procedencia y estado."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_application.dia_d_sector_pit_dataset_analysis import (
    DATASET_ANALYSIS_SCHEMA_VERSION,
    analyze_sector_pit_dataset,
)

_TODAY = date(2026, 12, 15)
_T0 = "2026-11-02"


def _iid(index: int) -> str:
    return f"{index:024x}"


def _row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "instrument_id": _iid(1),
        "as_of": "2026-11-01",
        "sector": "consumer cyclical",
        "source": "external_sector_history",
        "source_reference": "export:2025:row=17",
        "source_version": "2025.1",
        "retrieved_at": "2026-11-02T10:00:00Z",
    }
    row.update(overrides)
    return row


def test_zero_rows_is_not_started() -> None:
    report = analyze_sector_pit_dataset(
        [],
        universe_ids=[_iid(1), _iid(2)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["schemaVersion"] == DATASET_ANALYSIS_SCHEMA_VERSION
    assert report["status"] == "NOT_STARTED"
    assert report["coverage"] == {
        "expectedCount": 2,
        "observedCount": 0,
        "missingCount": 2,
        "futureOnlyCount": 0,
        "coveragePct": 0.0,
        "complete": False,
    }
    assert report["missing"] == [_iid(1), _iid(2)]
    assert report["issues"] == ["missing:2"]
    assert [item["status"] for item in report["perInstrument"]] == ["missing", "missing"]
    assert report["distribution"]["sectors"] == {}
    assert report["distribution"]["asOfRange"] == {"min": None, "max": None}
    assert report["distribution"]["retrievedAtRange"] == {"min": None, "max": None}


def test_partial_coverage_is_in_progress() -> None:
    report = analyze_sector_pit_dataset(
        [_row(instrumentId=_iid(1))],
        universe_ids=[_iid(1), _iid(2)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["status"] == "IN_PROGRESS"
    assert report["coverage"]["observedCount"] == 1
    assert report["coverage"]["expectedCount"] == 2
    assert report["coverage"]["coveragePct"] == 50.0
    assert report["coverage"]["complete"] is False
    assert report["missing"] == [_iid(2)]
    assert report["distribution"]["sectors"] == {"consumer cyclical": 1}
    by_id = {item["instrumentId"]: item for item in report["perInstrument"]}
    assert by_id[_iid(1)]["status"] == "observed"
    assert by_id[_iid(2)]["status"] == "missing"


def test_full_81_universe_is_complete_and_deterministic() -> None:
    universe = [_iid(index) for index in range(1, 82)]
    observations: list[dict[str, Any]] = []
    for index in range(1, 82):
        sector = "energy" if index % 2 == 0 else "technology"
        observations.append(
            _row(
                instrument_id=_iid(index),
                as_of="2026-06-01",
                sector="old sector",
                source_reference=f"export:old:row={index}",
            )
        )
        observations.append(
            _row(
                instrument_id=_iid(index),
                as_of="2026-11-01",
                sector=sector,
                source_reference=f"export:2026:row={index}",
                retrieved_at="2026-11-02T10:00:00Z",
            )
        )

    report = analyze_sector_pit_dataset(
        observations,
        universe_ids=universe,
        t0=_T0,
        today=_TODAY,
    )
    assert report["status"] == "COMPLETE"
    assert report["coverage"] == {
        "expectedCount": 81,
        "observedCount": 81,
        "missingCount": 0,
        "futureOnlyCount": 0,
        "coveragePct": 100.0,
        "complete": True,
    }
    assert report["issues"] == []
    assert report["counts"]["rows"] == 162
    assert report["counts"]["validRows"] == 162
    assert report["distribution"]["sectors"] == {
        "energy": 40,
        "technology": 41,
    }
    assert report["distribution"]["asOfRange"] == {
        "min": "2026-11-01",
        "max": "2026-11-01",
    }
    assert report["distribution"]["retrievedAtRange"] == {
        "min": "2026-11-02T10:00:00+00:00",
        "max": "2026-11-02T10:00:00+00:00",
    }
    assert len(report["perInstrument"]) == 81
    first = report["perInstrument"][0]
    assert first["instrumentId"] == _iid(1)
    assert first["sector"] == "technology"
    assert first["asOf"] == "2026-11-01"
    assert first["observations"] == 2

    reversed_report = analyze_sector_pit_dataset(
        list(reversed(observations)),
        universe_ids=list(reversed(universe)),
        t0=_T0,
        today=_TODAY,
    )
    assert json.dumps(report, sort_keys=True) == json.dumps(
        reversed_report, sort_keys=True
    )


def test_missing_provenance_and_invalid_values_block() -> None:
    rows = [
        _row(source_reference=""),
        _row(source_version=""),
        _row(source=""),
        _row(retrieved_at="not-a-date"),
    ]
    report = analyze_sector_pit_dataset(
        rows,
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["status"] == "BLOCKED"
    assert report["coverage"]["observedCount"] == 0
    assert report["counts"]["invalidRows"] == 4
    reasons = {reason for item in report["invalidRows"] for reason in item["reasons"]}
    assert "source_reference_missing" in reasons
    assert "source_version_missing" in reasons
    assert "source_missing" in reasons
    assert "retrieved_at_invalid" in reasons
    assert report["invalidReasonCounts"]["source_reference_missing"] == 1
    assert "invalid_rows:4" in report["issues"]


def test_future_retrieved_at_and_as_of_after_retrieved_at_block() -> None:
    report = analyze_sector_pit_dataset(
        [
            _row(retrieved_at="2026-12-16T00:00:00Z"),
            _row(as_of="2026-11-01", retrieved_at="2026-10-31T00:00:00Z"),
        ],
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["status"] == "BLOCKED"
    reasons = {reason for item in report["invalidRows"] for reason in item["reasons"]}
    assert "retrieved_at_future" in reasons
    assert "as_of_after_retrieved_at" in reasons


def test_as_of_future_relative_to_today_blocks() -> None:
    report = analyze_sector_pit_dataset(
        [_row(as_of="2026-12-20", retrieved_at="2026-12-20T00:00:00Z")],
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["status"] == "BLOCKED"
    reasons = {reason for item in report["invalidRows"] for reason in item["reasons"]}
    assert "as_of_future" in reasons


def test_forbidden_source_blocks_backdating() -> None:
    report = analyze_sector_pit_dataset(
        [_row(source="instruments.sector")],
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["status"] == "BLOCKED"
    reasons = {reason for item in report["invalidRows"] for reason in item["reasons"]}
    assert "backdating_from_current_catalog_forbidden" in reasons


def test_identical_duplicate_is_idempotent_and_conflict_blocks() -> None:
    duplicate = analyze_sector_pit_dataset(
        [_row(), _row()],
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
    )
    assert duplicate["status"] == "COMPLETE"
    assert duplicate["counts"]["duplicates"] == 1
    assert duplicate["counts"]["conflicts"] == 0
    assert duplicate["duplicates"][0]["reason"] == "duplicate_identical"

    conflict = analyze_sector_pit_dataset(
        [_row(sector="consumer cyclical"), _row(sector="technology")],
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
    )
    assert conflict["status"] == "BLOCKED"
    assert conflict["counts"]["conflicts"] == 1
    assert conflict["conflicts"][0]["reason"] == "conflict_same_day"
    assert conflict["conflicts"][0]["existingSector"] == "consumer cyclical"
    assert conflict["conflicts"][0]["incomingSector"] == "technology"
    assert "conflicts:1" in conflict["issues"]


def test_observation_after_t0_is_future_only_and_not_used() -> None:
    report = analyze_sector_pit_dataset(
        [
            _row(instrument_id=_iid(1), as_of="2026-11-01"),
            _row(
                instrument_id=_iid(2),
                as_of="2026-11-03",
                retrieved_at="2026-11-04T00:00:00Z",
            ),
        ],
        universe_ids=[_iid(1), _iid(2)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["status"] == "IN_PROGRESS"
    assert report["coverage"]["observedCount"] == 1
    assert report["coverage"]["missingCount"] == 0
    assert report["coverage"]["futureOnlyCount"] == 1
    assert report["futureOnly"] == [_iid(2)]
    assert report["missing"] == []
    by_id = {item["instrumentId"]: item for item in report["perInstrument"]}
    assert by_id[_iid(2)]["status"] == "future_only"
    assert by_id[_iid(2)]["sector"] is None
    assert by_id[_iid(2)]["observationsAfterT0"] == 1
    assert "future_only:1" in report["issues"]


def test_empty_sector_invalid_date_and_missing_instrument_block() -> None:
    report = analyze_sector_pit_dataset(
        [
            _row(sector=""),
            _row(as_of="2026-13-40"),
            _row(instrument_id=""),
        ],
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["status"] == "BLOCKED"
    reasons = {reason for item in report["invalidRows"] for reason in item["reasons"]}
    assert "sector_missing" in reasons
    assert "as_of_invalid" in reasons
    assert "instrument_id_missing" in reasons


def test_empty_universe_and_invalid_t0_fail_closed() -> None:
    report = analyze_sector_pit_dataset([], universe_ids=[], t0=_T0, today=_TODAY)
    assert report["status"] == "BLOCKED"
    assert report["issues"] == ["universe_empty"]

    with pytest.raises(ValueError, match="t0_invalid"):
        analyze_sector_pit_dataset([], universe_ids=[_iid(1)], t0="bad-date", today=_TODAY)


def test_out_of_universe_rows_are_reported_not_counted_as_coverage() -> None:
    report = analyze_sector_pit_dataset(
        [_row(instrument_id=_iid(1)), _row(instrument_id=_iid(99))],
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["status"] == "COMPLETE"
    assert report["counts"]["outOfUniverseRows"] == 1
    assert report["counts"]["universeRows"] == 1
    assert "out_of_universe:1" in report["issues"]


def test_accepts_attribute_objects_and_date_values() -> None:
    observation = SimpleNamespace(
        instrument_id=_iid(1),
        as_of=date(2026, 11, 1),
        sector="technology",
        source="external_sector_history",
        source_reference="export:2026:row=1",
        source_version="2026.1",
        retrieved_at=datetime(2026, 11, 2, 10, 0, tzinfo=UTC),
    )
    report = analyze_sector_pit_dataset(
        [observation],
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["status"] == "COMPLETE"
    entry = report["perInstrument"][0]
    assert entry["sector"] == "technology"
    assert entry["asOf"] == "2026-11-01"
    assert entry["retrievedAt"] == "2026-11-02T10:00:00+00:00"
    assert entry["ageDays"] == 44
    assert entry["freshness"] == "stale"


def test_schema_version_is_v2() -> None:
    assert DATASET_ANALYSIS_SCHEMA_VERSION == "dia-d-sector-pit-dataset-analysis-v2"


def test_freshness_is_informative_and_does_not_change_status_or_issues() -> None:
    report = analyze_sector_pit_dataset(
        [
            _row(
                instrument_id=_iid(1),
                as_of="2026-12-15",
                retrieved_at="2026-12-15T10:00:00Z",
                source="yahoo_quote_summary",
                source_reference="https://query2.finance.yahoo.com/v10/quoteSummary/X",
                source_version="yahoo_quote_summary_v10",
            ),
            _row(
                instrument_id=_iid(2),
                as_of="2026-11-01",
                retrieved_at="2026-11-02T10:00:00Z",
            ),
        ],
        universe_ids=[_iid(1), _iid(2)],
        t0="2026-12-15",
        today=_TODAY,
    )
    assert report["status"] == "COMPLETE"
    assert report["issues"] == []
    assert report["warnings"] == ["stale_instruments:1"]
    by_id = {item["instrumentId"]: item for item in report["perInstrument"]}
    assert by_id[_iid(1)]["ageDays"] == 0
    assert by_id[_iid(1)]["freshness"] == "fresh"
    assert by_id[_iid(2)]["ageDays"] == 44
    assert by_id[_iid(2)]["freshness"] == "stale"
    assert report["freshness"] == {
        "referenceDay": "2026-12-15",
        "maxAgeDays": 0,
        "freshCount": 1,
        "staleCount": 1,
        "stalePct": 50.0,
        "oldestAsOf": "2026-11-01",
        "newestAsOf": "2026-12-15",
    }


def test_freshness_max_age_days_is_configurable() -> None:
    observations = [
        _row(
            instrument_id=_iid(1),
            as_of="2026-12-13",
            retrieved_at="2026-12-13T10:00:00Z",
        )
    ]
    default = analyze_sector_pit_dataset(
        observations,
        universe_ids=[_iid(1)],
        t0="2026-12-15",
        today=_TODAY,
    )
    assert default["perInstrument"][0]["ageDays"] == 2
    assert default["perInstrument"][0]["freshness"] == "stale"
    assert default["freshness"]["staleCount"] == 1
    assert default["warnings"] == ["stale_instruments:1"]

    threshold = analyze_sector_pit_dataset(
        observations,
        universe_ids=[_iid(1)],
        t0="2026-12-15",
        today=_TODAY,
        max_age_days=2,
    )
    assert threshold["perInstrument"][0]["freshness"] == "fresh"
    assert threshold["freshness"]["freshCount"] == 1
    assert threshold["freshness"]["staleCount"] == 0
    assert threshold["freshness"]["maxAgeDays"] == 2
    assert threshold["freshness"]["stalePct"] == 0.0
    assert threshold["warnings"] == []

    wider = analyze_sector_pit_dataset(
        observations,
        universe_ids=[_iid(1)],
        t0="2026-12-15",
        today=_TODAY,
        max_age_days=3,
    )
    assert wider["perInstrument"][0]["freshness"] == "fresh"


def test_freshness_negative_or_non_integer_threshold_rejected() -> None:
    with pytest.raises(ValueError, match="max_age_days_invalid"):
        analyze_sector_pit_dataset(
            [], universe_ids=[_iid(1)], t0=_T0, today=_TODAY, max_age_days=-1
        )
    with pytest.raises(ValueError, match="max_age_days_invalid"):
        analyze_sector_pit_dataset(
            [], universe_ids=[_iid(1)], t0=_T0, today=_TODAY, max_age_days=True
        )


def test_freshness_without_observations_has_null_ranges() -> None:
    report = analyze_sector_pit_dataset(
        [],
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["freshness"] == {
        "referenceDay": "2026-12-15",
        "maxAgeDays": 0,
        "freshCount": 0,
        "staleCount": 0,
        "stalePct": 0.0,
        "oldestAsOf": None,
        "newestAsOf": None,
    }
    assert report["perInstrument"][0]["ageDays"] is None
    assert report["perInstrument"][0]["freshness"] == "not_observed"


def test_max_age_days_zero_means_same_utc_day_not_unlimited() -> None:
    """Con umbral 0 solo es fresca la observación del mismo día UTC de referencia."""
    same_day = analyze_sector_pit_dataset(
        [
            _row(
                instrument_id=_iid(1),
                as_of="2026-12-15",
                retrieved_at="2026-12-15T10:00:00Z",
            )
        ],
        universe_ids=[_iid(1)],
        t0="2026-12-15",
        today=_TODAY,
        max_age_days=0,
    )
    assert same_day["status"] == "COMPLETE"
    assert same_day["perInstrument"][0]["ageDays"] == 0
    assert same_day["perInstrument"][0]["freshness"] == "fresh"
    assert same_day["freshness"]["freshCount"] == 1
    assert same_day["freshness"]["staleCount"] == 0
    assert same_day["warnings"] == []
    assert same_day["issues"] == []

    previous_day = analyze_sector_pit_dataset(
        [
            _row(
                instrument_id=_iid(1),
                as_of="2026-12-14",
                retrieved_at="2026-12-14T10:00:00Z",
            )
        ],
        universe_ids=[_iid(1)],
        t0="2026-12-15",
        today=_TODAY,
        max_age_days=0,
    )
    assert previous_day["status"] == "COMPLETE"
    assert previous_day["issues"] == []
    assert previous_day["perInstrument"][0]["ageDays"] == 1
    assert previous_day["perInstrument"][0]["freshness"] == "stale"
    assert previous_day["freshness"]["freshCount"] == 0
    assert previous_day["freshness"]["staleCount"] == 1
    assert previous_day["warnings"] == ["stale_instruments:1"]


@pytest.mark.parametrize("bad", [True, False, -1, -7, 1.0, 2.5, "2"])
def test_max_age_days_rejects_bool_float_negative_and_string(bad: Any) -> None:
    with pytest.raises(ValueError, match="max_age_days_invalid"):
        analyze_sector_pit_dataset(
            [], universe_ids=[_iid(1)], t0=_T0, today=_TODAY, max_age_days=bad
        )


def test_freshness_reference_is_today_not_t0() -> None:
    """Una observación pegada a t0 pero antigua frente a hoy es stale, no fresh."""
    report = analyze_sector_pit_dataset(
        [
            _row(
                instrument_id=_iid(1),
                as_of="2026-11-02",
                retrieved_at="2026-11-02T10:00:00Z",
            )
        ],
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
        max_age_days=0,
    )
    assert report["status"] == "COMPLETE"
    assert report["t0"] == "2026-11-02"
    assert report["asOfToday"] == "2026-12-15"
    assert report["freshness"]["referenceDay"] == "2026-12-15"
    entry = report["perInstrument"][0]
    assert entry["asOf"] == "2026-11-02"
    assert entry["ageDays"] == 43
    assert entry["freshness"] == "stale"
    assert report["freshness"]["freshCount"] == 0
    assert report["freshness"]["staleCount"] == 1
    # La frescura no altera la validez PIT: COMPLETE e issues vacío.
    assert report["issues"] == []
    assert report["warnings"] == ["stale_instruments:1"]


def test_stale_pct_uses_observed_denominator_not_universe() -> None:
    report = analyze_sector_pit_dataset(
        [_row(instrument_id=_iid(1), as_of="2026-11-01")],
        universe_ids=[_iid(1), _iid(2)],
        t0=_T0,
        today=_TODAY,
        max_age_days=0,
    )
    assert report["coverage"]["observedCount"] == 1
    assert report["coverage"]["expectedCount"] == 2
    assert report["freshness"]["freshCount"] == 0
    assert report["freshness"]["staleCount"] == 1
    # Denominador = observados (1), no universo (2) ni filas ausentes.
    assert report["freshness"]["stalePct"] == 100.0
    by_id = {item["instrumentId"]: item for item in report["perInstrument"]}
    assert by_id[_iid(1)]["freshness"] == "stale"
    assert by_id[_iid(2)]["freshness"] == "not_observed"
    assert by_id[_iid(2)]["ageDays"] is None
    assert by_id[_iid(2)]["status"] == "missing"


def test_future_only_is_not_observed_for_freshness() -> None:
    report = analyze_sector_pit_dataset(
        [
            _row(
                instrument_id=_iid(1),
                as_of="2026-12-15",
                retrieved_at="2026-12-15T10:00:00Z",
            )
        ],
        universe_ids=[_iid(1), _iid(2)],
        t0=_T0,
        today=_TODAY,
        max_age_days=0,
    )
    assert report["status"] == "IN_PROGRESS"
    by_id = {item["instrumentId"]: item for item in report["perInstrument"]}
    future_entry = by_id[_iid(1)]
    assert future_entry["status"] == "future_only"
    assert future_entry["freshness"] == "not_observed"
    assert future_entry["ageDays"] is None
    assert report["freshness"] == {
        "referenceDay": "2026-12-15",
        "maxAgeDays": 0,
        "freshCount": 0,
        "staleCount": 0,
        "stalePct": 0.0,
        "oldestAsOf": None,
        "newestAsOf": None,
    }
    assert report["warnings"] == []
    assert "future_only:1" in report["issues"]
    assert "missing:1" in report["issues"]


def test_conflict_summary_reports_discrepant_sources_and_sectors() -> None:
    report = analyze_sector_pit_dataset(
        [
            _row(
                sector="consumer cyclical",
                source="external_sector_history",
                source_reference="export:2025:row=17",
            ),
            _row(
                sector="technology",
                source="yahoo_quote_summary",
                source_reference="https://query2.finance.yahoo.com/v10/quoteSummary/X",
                source_version="yahoo_quote_summary_v10",
            ),
        ],
        universe_ids=[_iid(1)],
        t0=_T0,
        today=_TODAY,
    )
    assert report["status"] == "BLOCKED"
    assert report["conflictSummary"] == [
        {
            "instrumentId": _iid(1),
            "asOf": "2026-11-01",
            "existingSector": "consumer cyclical",
            "incomingSector": "technology",
            "existingSource": "external_sector_history",
            "incomingSource": "yahoo_quote_summary",
        }
    ]

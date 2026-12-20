"""Importador PIT de vintages FA v2 — validaciones fail-closed y vintages inmutables."""

from __future__ import annotations

from datetime import date
from typing import Any

from bolsa_application.dia_d_fa_pit_import import (
    build_fa_pit_import_plan,
    material_fingerprint,
)
from bolsa_market.fundamentals_as_of import (
    build_fundamentals_as_of_from_pack,
    filter_statement_rows,
    statement_available_at,
)

_TODAY = date(2026, 12, 20)
_IID = "cmvqgdwd80007xn4gqshq1me7"
_KNOWN = {_IID: _IID}
_CAPTURED = "2026-12-20T14:00:00Z"


def _row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "endDate": "2020-12-31",
        "availableAt": "2021-04-05",
        "availableAtSource": "cnmv_ifa_official_publication",
        "totalAssets": 37_333_720_000.0,
        "totalStockholderEquity": 3_528_479_000.0,
        "totalRevenue": 34_937_356_000.0,
        "netIncome": 574_005_000.0,
        "totalCashFromOperatingActivities": 1_141_688_000.0,
        "capitalExpenditures": -876_461_000.0,
    }
    row.update(overrides)
    return row


def _payload(
    *,
    balance: list[Any] | None = None,
    income: list[Any] | None = None,
    cashflow: list[Any] | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    pack: dict[str, Any] = {
        "schemaVersion": "fa_statement_pack_v2",
        "capturedAt": _CAPTURED,
        "balanceSheetHistory": [_row(totalAssets=37_333_720_000.0)]
        if balance is None
        else balance,
        "incomeStatementHistory": [_row(totalRevenue=34_937_356_000.0)]
        if income is None
        else income,
        "cashflowStatementHistory": [_row(totalCashFromOperatingActivities=1_141_688_000.0)]
        if cashflow is None
        else cashflow,
    }
    payload: dict[str, Any] = {
        "instrumentId": _IID,
        "source": "cnmv_ifa_audited_annual_accounts",
        "sourceReference": "CNMV IFA registro 18826",
        "sourceVersion": "CNMV-IFA-ACS-2020",
        "retrievedAt": _CAPTURED,
        "pack": pack,
    }
    payload.update(overrides)
    return payload


def test_valid_batch_merges_with_v2_and_preserves_legacy_v1_rows() -> None:
    previous = {
        "schemaVersion": "fa_statement_pack_v1",
        "sector": "Industrials",
        "capturedAt": "2026-12-19T10:00:00Z",
        "balanceSheetHistory": [
            {"endDate": "2022-12-31", "totalAssets": 37_580_300_000.0}
        ],
    }
    plan = build_fa_pit_import_plan(
        _payload(),
        known_instrument_ids=_KNOWN,
        previous_pack=previous,
        today=_TODAY,
    )
    assert plan.ok is True
    assert plan.summary() == {
        "ok": True,
        "toInsert": 3,
        "rowsAdded": 3,
        "duplicates": 0,
        "discarded": 0,
        "conflicts": 0,
        "rejected": 0,
    }
    assert plan.merged_pack is not None
    assert plan.merged_pack["schemaVersion"] == "fa_statement_pack_v2"
    assert plan.merged_pack["sector"] == "Industrials"
    assert plan.merged_pack["capturedAt"] == _CAPTURED
    # La fila legacy v1 sin availableAt se conserva intacta, pero el filtro PIT la ignora.
    balance_rows = plan.merged_pack["balanceSheetHistory"]
    assert any("availableAt" not in row for row in balance_rows)
    kept = filter_statement_rows(balance_rows, "2021-12-18")
    assert len(kept) == 1
    assert statement_available_at(kept[0]) == "2021-04-05"
    assert kept[0]["availableAtSource"] == "cnmv_ifa_official_publication"
    rebuilt = build_fundamentals_as_of_from_pack(plan.merged_pack, "2021-12-18")
    assert rebuilt is not None
    assert rebuilt["totalAssets"] == 37_333_720_000.0
    assert rebuilt["statementAvailableAt"] == "2021-04-05"


def test_rejects_missing_provenance_dates_and_bad_sources() -> None:
    bad_rows: list[tuple[dict[str, Any], str]] = [
        ({k: v for k, v in _row().items() if k != "availableAt"}, "available_at_missing"),
        (_row(availableAt="2020-12-31"), "available_at_not_after_end_date"),
        (_row(availableAt="2020-12-30"), "available_at_not_after_end_date"),
        (_row(availableAt="2027-01-01"), "available_at_future"),
        (_row(availableAtSource="first_capture"), "available_at_source_forbidden"),
        ({k: v for k, v in _row().items() if k != "availableAtSource"}, "available_at_source_missing"),
        (_row(totalAssets="not-a-number"), "invalid_numeric_field:totalAssets"),
        (_row(filingDate="2021-04-06"), "invalid_numeric_field:filingDate"),
        (_row(availableAt="2026-12-21T00:00:00Z"), "available_at_future"),
    ]
    for row, reason in bad_rows:
        plan = build_fa_pit_import_plan(
            _payload(balance=[row]),
            known_instrument_ids=_KNOWN,
            previous_pack=None,
            today=_TODAY,
        )
        assert plan.ok is False, reason
        assert plan.current_pack is None
        assert plan.merged_pack is None
        reasons = {item for entry in plan.rejected for item in entry["reasons"]}
        assert reason in reasons, (reason, reasons)

    bad_top_levels: list[tuple[dict[str, Any], str]] = [
        (_payload(source="instruments.sector"), "backdating_source_forbidden"),
        (_payload(source=""), "source_missing"),
        (_payload(sourceReference=""), "source_reference_missing"),
        (_payload(instrumentId="ffffffffffffffffffffffff"), "instrument_unknown:ffffffffffffffffffffffff"),
        (_payload(retrievedAt="2026-12-21T00:00:00Z"), "retrieved_at_future"),
        (_payload(retrievedAt="not-a-date"), "retrieved_at_invalid"),
        (_payload(pack={"schemaVersion": "fa_statement_pack_v1", "capturedAt": _CAPTURED}), "pack_schema_version_invalid"),
        (_payload(pack={"schemaVersion": "fa_statement_pack_v2", "capturedAt": _CAPTURED}), "no_statement_rows"),
    ]
    for payload, reason in bad_top_levels:
        plan = build_fa_pit_import_plan(
            payload,
            known_instrument_ids=_KNOWN,
            previous_pack=None,
            today=_TODAY,
        )
        assert plan.ok is False, reason
        reasons = {item for entry in plan.rejected for item in entry["reasons"]}
        assert reason in reasons, (reason, reasons)


def test_available_at_cannot_be_after_capture_or_retrieval() -> None:
    plan = build_fa_pit_import_plan(
        _payload(retrievedAt="2021-04-04T00:00:00Z", pack={
            "schemaVersion": "fa_statement_pack_v2",
            "capturedAt": "2021-04-04T00:00:00Z",
            "balanceSheetHistory": [_row(availableAt="2021-04-05")],
        }),
        known_instrument_ids=_KNOWN,
        previous_pack=None,
        today=_TODAY,
    )
    assert plan.ok is False
    reasons = {item for entry in plan.rejected for item in entry["reasons"]}
    assert "available_at_after_captured_at" in reasons
    assert "available_at_after_retrieved_at" in reasons


def test_existing_duplicate_is_idempotent_and_conflict_blocks_batch() -> None:
    first = build_fa_pit_import_plan(
        _payload(balance=[_row()], income=[], cashflow=[]),
        known_instrument_ids=_KNOWN,
        previous_pack=None,
        today=_TODAY,
    )
    assert first.ok and first.merged_pack is not None

    duplicate = build_fa_pit_import_plan(
        _payload(balance=[_row()], income=[], cashflow=[]),
        known_instrument_ids=_KNOWN,
        previous_pack=first.merged_pack,
        today=_TODAY,
    )
    assert duplicate.ok is True
    assert duplicate.to_insert == ()
    assert duplicate.rows_added == ()
    assert duplicate.merged_pack is None
    assert duplicate.duplicates[0]["reason"] == "duplicate_existing"

    conflict = build_fa_pit_import_plan(
        _payload(balance=[_row(totalAssets=99_999_999_000.0)], income=[], cashflow=[]),
        known_instrument_ids=_KNOWN,
        previous_pack=first.merged_pack,
        today=_TODAY,
    )
    assert conflict.ok is False
    assert conflict.merged_pack is None
    assert conflict.current_pack is None
    assert conflict.conflicts[0]["reason"] == "conflict_existing"
    assert (
        conflict.conflicts[0]["existingMaterialSha256"]
        != conflict.conflicts[0]["incomingMaterialSha256"]
    )


def test_batch_duplicates_and_conflicts_use_period_and_available_at_key() -> None:
    plan = build_fa_pit_import_plan(
        _payload(
            balance=[
                _row(totalAssets=100.0),
                _row(totalAssets=100.0),
                _row(totalAssets=200.0),
            ],
            income=[],
            cashflow=[],
        ),
        known_instrument_ids=_KNOWN,
        previous_pack=None,
        today=_TODAY,
    )
    assert plan.ok is False
    assert plan.merged_pack is None
    assert plan.duplicates[0]["reason"] == "duplicate_in_batch"
    assert plan.conflicts[0]["reason"] == "conflict_in_batch"
    assert len(plan.to_insert) == 1


def test_revised_vintage_for_same_period_is_preserved_without_overwriting() -> None:
    original = build_fa_pit_import_plan(
        _payload(
            balance=[_row(totalAssets=37_333_720_000.0)],
            income=[_row(availableAt="2021-04-05", totalRevenue=34_937_356_000.0)],
            cashflow=[],
        ),
        known_instrument_ids=_KNOWN,
        previous_pack=None,
        today=_TODAY,
    )
    assert original.ok and original.merged_pack is not None
    revised = build_fa_pit_import_plan(
        _payload(
            balance=[],
            income=[
                _row(
                    availableAt="2022-03-31",
                    availableAtSource="cnmv_ifa_official_publication_restated",
                    totalRevenue=29_304_697_000.0,
                )
            ],
            cashflow=[],
            sourceReference="CNMV IFA registro 19280",
            pack={
                "schemaVersion": "fa_statement_pack_v2",
                "capturedAt": _CAPTURED,
                "balanceSheetHistory": [],
                "incomeStatementHistory": [
                    _row(
                        availableAt="2022-03-31",
                        availableAtSource="cnmv_ifa_official_publication_restated",
                        totalRevenue=29_304_697_000.0,
                    )
                ],
                "cashflowStatementHistory": [],
            },
        ),
        known_instrument_ids=_KNOWN,
        previous_pack=original.merged_pack,
        today=_TODAY,
    )
    assert revised.ok is True
    assert len(revised.rows_added) == 1
    assert revised.merged_pack is not None
    rows = revised.merged_pack["incomeStatementHistory"]
    assert len(rows) == 2
    kept_before = filter_statement_rows(rows, "2021-12-18")
    kept_after = filter_statement_rows(rows, "2022-06-01")
    assert kept_before[0]["totalRevenue"] == 34_937_356_000.0
    assert statement_available_at(kept_before[0]) == "2021-04-05"
    assert kept_after[0]["totalRevenue"] == 29_304_697_000.0
    assert statement_available_at(kept_after[0]) == "2022-03-31"
    assert kept_after[0]["availableAtSource"] == "cnmv_ifa_official_publication_restated"


def test_material_fingerprint_ignores_availability_and_wraps_numbers() -> None:
    plain = _row(totalAssets=100.0)
    wrapped = _row(
        totalAssets={"raw": 100.0},
        availableAt="2022-01-01",
        availableAtSource="other_source",
    )
    assert material_fingerprint(plain) == material_fingerprint(wrapped)

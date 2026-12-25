"""FA as-of desde statementPack con vintage PIT."""

from __future__ import annotations

from datetime import UTC, datetime

from bolsa_market.fundamentals_as_of import (
    ASOF_SOURCE_VERSION,
    build_fundamentals_as_of_from_pack,
    extract_statement_pack,
    filter_statement_rows,
    merge_statement_packs,
    statement_available_at,
    statement_end_date,
)


def _stmt(
    end: str,
    *,
    available: str | None = None,
    source: str | None = None,
    **fields: float,
) -> dict:
    row: dict = {"endDate": {"fmt": end, "raw": end}}
    if available is not None:
        row["availableAt"] = available
    if source is not None:
        row["availableAtSource"] = source
    for k, v in fields.items():
        row[k] = {"raw": v}
    return row


def test_statement_end_date():
    assert statement_end_date({"endDate": {"fmt": "2023-12-31"}}) == "2023-12-31"
    assert statement_end_date({"endDate": "2022-06-30"}) == "2022-06-30"


def test_filter_statement_rows_cuts_future():
    rows = [
        _stmt("2024-12-31", available="2025-02-15", totalAssets=100),
        _stmt("2023-12-31", available="2024-02-15", totalAssets=90),
        _stmt("2022-12-31", available="2023-02-15", totalAssets=80),
    ]
    kept = filter_statement_rows(rows, "2023-06-15")
    assert [statement_end_date(r) for r in kept] == ["2022-12-31"]


def test_filter_statement_rows_excludes_unavailable_before_publication():
    rows = [
        _stmt("2021-12-31", available="2022-02-20", totalAssets=100),
        _stmt("2021-12-31", available="2022-01-10", totalAssets=90),
    ]
    kept = filter_statement_rows(rows, "2022-01-15")
    assert [statement_available_at(r) for r in kept] == ["2022-01-10"]


def test_filter_statement_rows_excludes_missing_vintage():
    rows = [_stmt("2023-12-31", totalAssets=100)]
    assert filter_statement_rows(rows, "2024-06-01") == []


def test_extract_stamps_real_capture_when_provider_has_no_publication():
    captured_at = datetime(2024, 5, 15, 9, 30, tzinfo=UTC)
    modules = {
        "balanceSheetHistory": {
            "balanceSheetStatements": [
                _stmt("2023-12-31", totalAssets=100),
            ]
        }
    }
    pack = extract_statement_pack(modules, captured_at=captured_at)
    row = pack["balanceSheetHistory"][0]
    assert row["availableAt"] == "2024-05-15T09:30:00+00:00"
    assert row["availableAtSource"] == "first_capture"
    assert pack["capturedAt"] == "2024-05-15T09:30:00+00:00"
    # No muta la fila original de Yahoo.
    assert "availableAt" not in modules["balanceSheetHistory"][
        "balanceSheetStatements"
    ][0]


def test_extract_preserves_provider_publication_date():
    captured_at = datetime(2024, 5, 15, 9, 30, tzinfo=UTC)
    modules = {
        "incomeStatementHistory": {
            "incomeStatementHistory": [
                {
                    "endDate": "2021-12-31",
                    "filingDate": {"fmt": "2022-02-18"},
                    "netIncome": {"raw": 10},
                }
            ]
        }
    }
    pack = extract_statement_pack(modules, captured_at=captured_at)
    row = pack["incomeStatementHistory"][0]
    assert row["availableAt"] == "2022-02-18"
    assert row["availableAtSource"] == "provider_publication"


def test_merge_statement_packs_preserves_immutable_vintages_without_backdating():
    previous = {
        "schemaVersion": "fa_statement_pack_v1",
        "capturedAt": "2024-05-15T09:30:00+00:00",
        "sector": "Technology",
        "balanceSheetHistory": [
            _stmt(
                "2023-12-31",
                available="2024-05-15T09:30:00+00:00",
                source="first_capture",
                totalAssets=180,
            ),
            _stmt(
                "2022-12-31",
                available="2023-05-15T09:30:00+00:00",
                source="first_capture",
                totalAssets=160,
            ),
        ],
    }
    current = {
        "schemaVersion": "fa_statement_pack_v2",
        "capturedAt": "2024-08-20T09:30:00+00:00",
        "sector": "Technology",
        "balanceSheetHistory": [
            _stmt(
                "2023-12-31",
                available="2024-08-20T09:30:00+00:00",
                source="first_capture",
                totalAssets=181,
            ),
        ],
    }
    merged = merge_statement_packs(previous, current)
    assert merged is not None
    assert merged["schemaVersion"] == "fa_statement_pack_v2"
    rows = merged["balanceSheetHistory"]
    assert len(rows) == 3
    by_available = {r["availableAt"]: r for r in rows}
    assert by_available["2024-05-15T09:30:00+00:00"]["totalAssets"]["raw"] == 180
    assert by_available["2024-08-20T09:30:00+00:00"]["totalAssets"]["raw"] == 181
    assert by_available["2023-05-15T09:30:00+00:00"]["totalAssets"]["raw"] == 160
    # La revisión de agosto no queda asociada a la disponibilidad de mayo.
    assert (
        statement_available_at(by_available["2024-08-20T09:30:00+00:00"])
        == "2024-08-20T09:30:00+00:00"
    )


def test_merge_statement_packs_skips_identical_material_revision():
    previous = {
        "schemaVersion": "fa_statement_pack_v2",
        "capturedAt": "2024-05-15T09:30:00+00:00",
        "balanceSheetHistory": [
            _stmt(
                "2023-12-31",
                available="2024-05-15T09:30:00+00:00",
                source="first_capture",
                totalAssets=180,
            ),
        ],
    }
    current = {
        "schemaVersion": "fa_statement_pack_v2",
        "capturedAt": "2024-08-20T09:30:00+00:00",
        "balanceSheetHistory": [
            _stmt(
                "2023-12-31",
                available="2024-08-20T09:30:00+00:00",
                source="first_capture",
                totalAssets=180,
            ),
        ],
    }
    merged = merge_statement_packs(previous, current)
    assert merged is not None
    rows = merged["balanceSheetHistory"]
    assert len(rows) == 1
    assert rows[0]["availableAt"] == "2024-05-15T09:30:00+00:00"
    assert rows[0]["totalAssets"]["raw"] == 180


def test_merge_preserves_incoming_earlier_availability_vintage():
    previous = {
        "schemaVersion": "fa_statement_pack_v2",
        "capturedAt": "2024-05-15T09:30:00+00:00",
        "balanceSheetHistory": [
            _stmt(
                "2023-12-31",
                available="2024-05-15T09:30:00+00:00",
                source="first_capture",
                totalAssets=180,
            ),
        ],
    }
    current = {
        "schemaVersion": "fa_statement_pack_v2",
        "capturedAt": "2024-08-20T09:30:00+00:00",
        "balanceSheetHistory": [
            _stmt(
                "2023-12-31",
                available="2024-05-01",
                source="provider_publication",
                totalAssets=180,
            ),
        ],
    }
    merged = merge_statement_packs(previous, current)
    assert merged is not None
    rows = merged["balanceSheetHistory"]
    # La fila existente se conserva y el vintage entrante anterior no se pierde.
    assert len(rows) == 2
    existing = [r for r in rows if r["availableAt"] == "2024-05-15T09:30:00+00:00"]
    incoming = [r for r in rows if r["availableAt"] == "2024-05-01"]
    assert len(existing) == 1
    assert existing[0]["availableAtSource"] == "first_capture"
    assert existing[0]["totalAssets"]["raw"] == 180
    assert len(incoming) == 1
    assert incoming[0]["availableAtSource"] == "provider_publication"
    assert incoming[0]["totalAssets"]["raw"] == 180

    # El vintage entrante acredita disponibilidad anterior y permite reconstruir.
    may = build_fundamentals_as_of_from_pack(merged, "2024-05-10")
    assert may is not None
    assert may["totalAssets"] == 180
    # Para fechas posteriores la fila existente sigue disponible.
    later = build_fundamentals_as_of_from_pack(merged, "2024-05-20")
    assert later is not None
    assert later["totalAssets"] == 180


def test_merge_legacy_pack_without_availability_incorporates_identical_v2_vintage():
    previous = {
        "schemaVersion": "fa_statement_pack_v1",
        "capturedAt": "2024-05-15T09:30:00+00:00",
        "balanceSheetHistory": [
            _stmt("2023-12-31", totalAssets=180),
        ],
    }
    current = {
        "schemaVersion": "fa_statement_pack_v2",
        "capturedAt": "2024-08-20T09:30:00+00:00",
        "balanceSheetHistory": [
            _stmt(
                "2023-12-31",
                available="2024-08-20T09:30:00+00:00",
                source="first_capture",
                totalAssets=180,
            ),
        ],
    }
    merged = merge_statement_packs(previous, current)
    assert merged is not None
    rows = merged["balanceSheetHistory"]
    # La fila legacy se conserva intacta y el vintage v2 verificable se incorpora.
    assert len(rows) == 2
    legacy = [r for r in rows if statement_available_at(r) is None]
    assert len(legacy) == 1
    assert legacy[0]["totalAssets"]["raw"] == 180
    verified = [r for r in rows if statement_available_at(r) is not None]
    assert len(verified) == 1
    assert statement_available_at(verified[0]) == "2024-08-20T09:30:00+00:00"
    assert verified[0]["totalAssets"]["raw"] == 180

    # Antes de la disponibilidad verificable del vintage v2 no se usa la fila.
    assert build_fundamentals_as_of_from_pack(merged, "2024-06-01") is None
    # Desde su disponibilidad sí se puede reconstruir con el vintage v2.
    august = build_fundamentals_as_of_from_pack(merged, "2024-08-21")
    assert august is not None
    assert august["totalAssets"] == 180


def test_rebuild_180_in_june_and_181_in_august_from_merged_vintages():
    previous = {
        "schemaVersion": "fa_statement_pack_v1",
        "capturedAt": "2024-05-15T09:30:00+00:00",
        "balanceSheetHistory": [
            _stmt(
                "2023-12-31",
                available="2024-05-15T09:30:00+00:00",
                source="first_capture",
                totalAssets=180,
            ),
        ],
    }
    current = {
        "schemaVersion": "fa_statement_pack_v2",
        "capturedAt": "2024-08-20T09:30:00+00:00",
        "balanceSheetHistory": [
            _stmt(
                "2023-12-31",
                available="2024-08-20T09:30:00+00:00",
                source="first_capture",
                totalAssets=181,
            ),
        ],
    }
    merged = merge_statement_packs(previous, current)
    assert merged is not None

    june = build_fundamentals_as_of_from_pack(merged, "2024-06-01")
    august = build_fundamentals_as_of_from_pack(merged, "2024-08-21")
    assert june is not None
    assert august is not None
    assert june["totalAssets"] == 180
    assert august["totalAssets"] == 181


def test_extract_and_rebuild_as_of():
    captured_at = datetime(2024, 5, 15, 9, 30, tzinfo=UTC)
    modules = {
        "summaryProfile": {"sector": "Technology"},
        "balanceSheetHistory": {
            "balanceSheetStatements": [
                _stmt(
                    "2024-12-31",
                    totalAssets=200,
                    totalCurrentAssets=80,
                    totalCurrentLiabilities=40,
                    retainedEarnings=50,
                    totalLiab=100,
                    totalStockholderEquity=100,
                    ordinarySharesNumber=10,
                    totalDebt=20,
                    cash=5,
                ),
                _stmt(
                    "2023-12-31",
                    totalAssets=180,
                    totalCurrentAssets=70,
                    totalCurrentLiabilities=35,
                    retainedEarnings=40,
                    totalLiab=90,
                    totalStockholderEquity=90,
                    ordinarySharesNumber=10,
                    totalDebt=25,
                    cash=4,
                ),
            ]
        },
        "incomeStatementHistory": {
            "incomeStatementHistory": [
                _stmt(
                    "2024-12-31",
                    totalRevenue=120,
                    operatingIncome=30,
                    netIncome=20,
                    ebit=30,
                ),
                _stmt(
                    "2023-12-31",
                    totalRevenue=100,
                    operatingIncome=22,
                    netIncome=15,
                    ebit=22,
                ),
            ]
        },
        "cashflowStatementHistory": {
            "cashflowStatements": [
                _stmt(
                    "2024-12-31",
                    totalCashFromOperatingActivities=25,
                    capitalExpenditures=-5,
                    netIncome=20,
                ),
                _stmt(
                    "2023-12-31",
                    totalCashFromOperatingActivities=18,
                    capitalExpenditures=-4,
                    netIncome=15,
                ),
            ]
        },
    }
    pack = extract_statement_pack(modules, captured_at=captured_at)
    assert pack["sector"] == "Technology"
    assert len(pack["balanceSheetHistory"]) == 2

    # As-of mid-2024: only 2023 statements
    snap = build_fundamentals_as_of_from_pack(pack, "2024-06-01", close_price=15.0)
    assert snap is not None
    assert snap["asOfReconstructed"] is True
    assert snap["asOfDate"] == "2024-06-01"
    assert snap["sourceVersion"] == ASOF_SOURCE_VERSION
    assert snap["sector"] == "Technology"
    assert snap["marketCap"] == 15.0 * 10
    # Procedencia real de captura: nunca se finge fetchedAt = D.
    assert snap["fetchedAt"].startswith("2024-05-15")
    assert snap["capturedAt"].startswith("2024-05-15")
    assert snap["statementAvailableAt"].startswith("2024-05-15")
    assert not snap["fetchedAt"].startswith("2024-06-01")
    # 2024 statements must not leak
    assert snap["totalAssets"] == 180


def test_rebuild_uses_only_available_statements_at_as_of():
    pack = {
        "schemaVersion": "fa_statement_pack_v1",
        "capturedAt": "2024-08-20T09:30:00+00:00",
        "balanceSheetHistory": [
            _stmt(
                "2023-12-31",
                available="2024-08-20T09:30:00+00:00",
                totalAssets=180,
                ordinarySharesNumber=10,
            ),
        ],
    }
    assert build_fundamentals_as_of_from_pack(pack, "2024-06-01") is None
    snap = build_fundamentals_as_of_from_pack(pack, "2024-09-01")
    assert snap is not None
    assert snap["totalAssets"] == 180


def test_rebuild_legacy_pack_without_available_at_is_missing():
    pack = {
        "schemaVersion": "fa_statement_pack_v1",
        "balanceSheetHistory": [
            _stmt("2023-12-31", totalAssets=180),
        ],
    }
    assert build_fundamentals_as_of_from_pack(pack, "2024-06-01") is None


def test_rebuild_none_without_statements():
    assert build_fundamentals_as_of_from_pack({"schemaVersion": "fa_statement_pack_v1"}, "2020-01-01") is None


def test_filter_orders_vintages_by_utc_instant_not_text():
    # B empieza por "10:00" pero su instante UTC (08:00Z) es anterior a A (09:00Z).
    later = _stmt(
        "2023-12-31",
        available="2024-05-15T09:00:00+00:00",
        source="provider_publication",
        totalAssets=200,
    )
    earlier = _stmt(
        "2023-12-31",
        available="2024-05-15T10:00:00+02:00",
        source="provider_publication",
        totalAssets=100,
    )
    pack = {
        "schemaVersion": "fa_statement_pack_v2",
        "capturedAt": "2024-05-15T12:00:00+00:00",
        "balanceSheetHistory": [earlier, later],
    }
    kept = filter_statement_rows(pack["balanceSheetHistory"], "2024-05-15")
    assert len(kept) == 1
    assert statement_available_at(kept[0]) == "2024-05-15T09:00:00+00:00"
    rebuilt = build_fundamentals_as_of_from_pack(pack, "2024-05-15")
    assert rebuilt is not None
    assert rebuilt["totalAssets"] == 200
    assert rebuilt["statementAvailableAt"] == "2024-05-15T09:00:00+00:00"


def test_filter_cutoff_is_end_of_day_utc():
    rows = [
        _stmt(
            "2023-12-31",
            available="2024-05-15T23:30:00+00:00",
            source="provider_publication",
            totalAssets=300,
        ),
        _stmt(
            "2022-12-31",
            available="2024-05-16T00:30:00+02:00",  # 22:30Z del 2024-05-15
            source="provider_publication",
            totalAssets=200,
        ),
        _stmt(
            "2021-12-31",
            available="2024-05-16T00:00:00+00:00",
            source="provider_publication",
            totalAssets=100,
        ),
    ]
    kept = filter_statement_rows(rows, "2024-05-15")
    assert [statement_end_date(r) for r in kept] == ["2023-12-31", "2022-12-31"]
    # Al día siguiente el vintage de medianoche UTC sí está disponible.
    next_day = filter_statement_rows(rows, "2024-05-16")
    assert [statement_end_date(r) for r in next_day] == [
        "2023-12-31",
        "2022-12-31",
        "2021-12-31",
    ]


def test_filter_deterministic_tie_break_same_instant():
    first = _stmt(
        "2023-12-31",
        available="2024-05-15T09:00:00+00:00",
        source="provider_publication",
        totalAssets=150,
    )
    second = _stmt(
        "2023-12-31",
        available="2024-05-15T11:00:00+02:00",  # mismo instante UTC 09:00Z
        source="provider_publication",
        totalAssets=175,
    )
    ordered = filter_statement_rows([first, second], "2024-05-15")
    reversed_order = filter_statement_rows([second, first], "2024-05-15")
    assert len(ordered) == 1
    assert ordered[0]["totalAssets"]["raw"] == 175
    assert len(reversed_order) == 1
    assert reversed_order[0]["totalAssets"]["raw"] == 150
    assert filter_statement_rows([first, second], "2024-05-15") == ordered

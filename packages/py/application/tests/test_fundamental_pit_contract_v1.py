"""Contrato PIT fundamental ``fundamental_pit_v1``: separación, cortes y huecos."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from bolsa_analytics.knowledge.fundamental_assessment import bias_from_fund_score
from bolsa_application.fundamental_pit_contract_v1 import (
    ESSENTIAL_FUNDAMENTAL_FIELDS,
    FUNDAMENTAL_PIT_CHANNEL,
    FUNDAMENTAL_PIT_CONSUMPTION_GUARD_VERSION,
    FUNDAMENTAL_PIT_CONTRACT_VERSION,
    FUNDAMENTAL_PIT_RECOGNIZED_AVAILABLE_AT_SOURCES,
    FUNDAMENTAL_PIT_SUPPORTED_SCHEMA_VERSIONS,
    NEWS_CHANNEL_VERSION,
    TECHNICAL_ENGINE_VERSION,
    build_fundamental_pit_contract,
    compute_fundamental_pit_contract_hash,
    evaluate_fundamental_pit_consumption,
)

_INSTRUMENT_ID = "cmvqgdwd80007xn4gqshq1me7"


def _row(
    end_date: str,
    available_at: str,
    *,
    total_assets: float,
    total_equity: float,
    total_debt: float,
    cash: float,
    total_revenue: float,
    operating_income: float,
    net_income: float,
    ebitda: float,
    cfo: float,
    capex: float,
    source: str = "cnmv_ifa_official_publication",
) -> dict[str, Any]:
    return {
        "endDate": end_date,
        "availableAt": available_at,
        "availableAtSource": source,
        "totalAssets": total_assets,
        "totalStockholderEquity": total_equity,
        "totalDebt": total_debt,
        "cash": cash,
        "ordinarySharesNumber": 6_000_000_000.0,
        "totalCurrentAssets": 10_000_000_000.0,
        "totalCurrentLiabilities": 8_000_000_000.0,
        "retainedEarnings": 1_000_000_000.0,
        "totalLiab": total_assets - total_equity,
        "totalRevenue": total_revenue,
        "operatingIncome": operating_income,
        "netIncome": net_income,
        "ebitda": ebitda,
        "totalCashFromOperatingActivities": cfo,
        "capitalExpenditures": capex,
        "netIncomeCashflow": net_income,
    }


def _snapshot(
    *,
    include_second_year: bool = True,
    source: str = "cnmv_ifa_official_publication",
) -> dict[str, Any]:
    histories: dict[str, list[dict[str, Any]]] = {
        "balanceSheetHistory": [
            _row(
                "2020-12-31",
                "2021-02-12",
                total_assets=37_333_720_000.0,
                total_equity=3_528_479_000.0,
                total_debt=20_000_000_000.0,
                cash=5_000_000_000.0,
                total_revenue=34_937_356_000.0,
                operating_income=1_500_000_000.0,
                net_income=574_005_000.0,
                ebitda=2_000_000_000.0,
                cfo=1_141_688_000.0,
                capex=-876_461_000.0,
                source=source,
            )
        ],
        "incomeStatementHistory": [
            _row(
                "2020-12-31",
                "2021-02-12",
                total_assets=37_333_720_000.0,
                total_equity=3_528_479_000.0,
                total_debt=20_000_000_000.0,
                cash=5_000_000_000.0,
                total_revenue=34_937_356_000.0,
                operating_income=1_500_000_000.0,
                net_income=574_005_000.0,
                ebitda=2_000_000_000.0,
                cfo=1_141_688_000.0,
                capex=-876_461_000.0,
                source=source,
            )
        ],
        "cashflowStatementHistory": [
            _row(
                "2020-12-31",
                "2021-02-12",
                total_assets=37_333_720_000.0,
                total_equity=3_528_479_000.0,
                total_debt=20_000_000_000.0,
                cash=5_000_000_000.0,
                total_revenue=34_937_356_000.0,
                operating_income=1_500_000_000.0,
                net_income=574_005_000.0,
                ebitda=2_000_000_000.0,
                cfo=1_141_688_000.0,
                capex=-876_461_000.0,
                source=source,
            )
        ],
    }
    if include_second_year:
        row_2021 = _row(
            "2021-12-31",
            "2022-02-15",
            total_assets=38_000_000_000.0,
            total_equity=4_000_000_000.0,
            total_debt=21_000_000_000.0,
            cash=6_000_000_000.0,
            total_revenue=41_000_000_000.0,
            operating_income=2_500_000_000.0,
            net_income=2_000_000_000.0,
            ebitda=3_000_000_000.0,
            cfo=2_500_000_000.0,
            capex=-1_000_000_000.0,
            source=source,
        )
        for history in histories:
            histories[history].append(dict(row_2021))
    return {
        "statementPack": {
            "schemaVersion": "fa_statement_pack_v2",
            "capturedAt": "2026-12-25T00:00:00Z",
            "sector": "Financial Services",
            **histories,
        }
    }


def _call(
    snapshot: dict[str, Any] | None,
    *,
    as_of: str,
    close_price: float | None = 6.0,
    regime: str | None = None,
) -> dict[str, Any]:
    return build_fundamental_pit_contract(
        instrument_id=_INSTRUMENT_ID,
        ticker="BBVA",
        as_of=as_of,
        profile_snapshot=snapshot,
        close_price=close_price,
        regime=regime,
    )


def _rehash(contract: dict[str, Any]) -> dict[str, Any]:
    updated = copy.deepcopy(contract)
    updated["contractHash"] = compute_fundamental_pit_contract_hash(updated)
    return updated


def _blocking_names(guard: dict[str, Any]) -> list[str]:
    return [reason.split(":", 1)[0] for reason in guard["blockingReasons"]]


def test_contract_declares_gap_before_publication_without_backdating() -> None:
    before = _call(_snapshot(), as_of="2021-02-11")
    assert before["contract"] == FUNDAMENTAL_PIT_CONTRACT_VERSION
    assert before["channel"] == FUNDAMENTAL_PIT_CHANNEL
    assert before["status"] == "gap"
    assert before["usableForScoring"] is False
    assert before["gaps"] == [
        {
            "code": "fa_pit_missing",
            "group": "statements",
            "field": None,
            "reason": "no_statement_vintage_available_at_as_of",
        }
    ]
    assert before["provenance"]["publications"] == []
    assert before["provenance"]["excludedStatementRows"] == 6
    assert before["provenance"]["pointInTime"] is None
    assert before["financials"]["income"]["totalRevenue"] is None
    assert before["financials"]["balance"]["totalAssets"] is None
    assert before["scoring"]["scoreFund"] is None
    assert before["interpretation"]["bias"] == "unknown"
    assert before["separation"]["activationAllowed"] is False


def test_contract_uses_only_the_vintage_available_at_each_cut() -> None:
    snapshot = _snapshot()
    june_2021 = _call(snapshot, as_of="2021-06-01")
    assert june_2021["status"] == "partial"
    assert june_2021["usableForScoring"] is True
    assert june_2021["provenance"]["pointInTime"] == "reconstructed"
    assert june_2021["provenance"]["statementAvailableAt"] == "2021-02-12"
    assert june_2021["provenance"]["excludedStatementRows"] == 3
    assert len(june_2021["provenance"]["publications"]) == 3
    assert {
        item["availableAt"] for item in june_2021["provenance"]["publications"]
    } == {"2021-02-12"}
    assert {
        item["availableAtSource"] for item in june_2021["provenance"]["publications"]
    } == {"cnmv_ifa_official_publication"}
    assert june_2021["financials"]["income"]["totalRevenue"] == 34_937_356_000.0
    assert june_2021["financials"]["income"]["netIncome"] == 574_005_000.0
    assert june_2021["financials"]["balance"]["totalAssets"] == 37_333_720_000.0
    assert june_2021["financials"]["margins"]["operatingMargin"] == pytest.approx(
        1_500_000_000.0 / 34_937_356_000.0
    )
    assert june_2021["financials"]["debt"]["currentRatio"] == pytest.approx(10 / 8)
    assert june_2021["financials"]["ratios"]["trailingPe"] is not None
    assert june_2021["interpretation"]["bias"] == bias_from_fund_score(
        float(june_2021["scoring"]["scoreFund"])
    )
    assert any("reconstruida" in warning for warning in june_2021["interpretation"]["warnings"])

    june_2022 = _call(snapshot, as_of="2022-06-01")
    assert june_2022["provenance"]["statementAvailableAt"] == "2022-02-15"
    assert june_2022["provenance"]["excludedStatementRows"] == 0
    assert len(june_2022["provenance"]["publications"]) == 6
    assert june_2022["financials"]["income"]["totalRevenue"] == 41_000_000_000.0
    assert june_2022["financials"]["balance"]["totalAssets"] == 38_000_000_000.0
    assert june_2022["financials"]["growth"]["revenueGrowth"] == pytest.approx(
        (41_000_000_000.0 - 34_937_356_000.0) / 34_937_356_000.0
    )
    assert june_2021["contractHash"] != june_2022["contractHash"]


def test_contract_declares_each_missing_field_as_gap() -> None:
    snapshot = _snapshot()
    result = _call(snapshot, as_of="2022-06-01")
    gap_keys = {(gap["group"], gap["field"]) for gap in result["gaps"]}
    # El pack reconstruido no trae múltiplos forward/book ni earningsGrowth:
    # deben aparecer como huecos explícitos, no como ceros.
    assert gap_keys == {
        ("growth", "earningsGrowth"),
        ("ratios", "forwardPe"),
        ("ratios", "priceToBook"),
    }
    assert all(gap["code"] == "fa_pit_field_missing" for gap in result["gaps"])
    assert all(gap["reason"] == "not_available_at_as_of" for gap in result["gaps"])

    balance_only = {
        "statementPack": {
            "schemaVersion": "fa_statement_pack_v2",
            "capturedAt": "2026-12-25T00:00:00Z",
            "balanceSheetHistory": [
                {
                    "endDate": "2021-12-31",
                    "availableAt": "2022-02-15",
                    "availableAtSource": "cnmv_ifa_official_publication",
                    "totalAssets": 100.0,
                    "totalStockholderEquity": 40.0,
                }
            ],
        }
    }
    partial = _call(balance_only, as_of="2022-06-01")
    assert partial["status"] == "partial"
    assert partial["financials"]["balance"]["totalAssets"] == 100.0
    partial_gaps = {(gap["group"], gap["field"]) for gap in partial["gaps"]}
    assert ("income", "totalRevenue") in partial_gaps
    assert ("income", "netIncome") in partial_gaps
    assert ("balance", "totalDebt") in partial_gaps
    assert ("margins", "operatingMargin") in partial_gaps


def test_contract_does_not_backdate_a_revised_vintage() -> None:
    original = _row(
        "2021-12-31",
        "2022-02-15",
        total_assets=38_000_000_000.0,
        total_equity=4_000_000_000.0,
        total_debt=21_000_000_000.0,
        cash=6_000_000_000.0,
        total_revenue=41_000_000_000.0,
        operating_income=2_500_000_000.0,
        net_income=2_000_000_000.0,
        ebitda=3_000_000_000.0,
        cfo=2_500_000_000.0,
        capex=-1_000_000_000.0,
    )
    revised = _row(
        "2021-12-31",
        "2022-03-31",
        total_assets=38_000_000_000.0,
        total_equity=4_000_000_000.0,
        total_debt=21_000_000_000.0,
        cash=6_000_000_000.0,
        total_revenue=41_000_000_000.0,
        operating_income=2_500_000_000.0,
        net_income=2_500_000_000.0,
        ebitda=3_000_000_000.0,
        cfo=2_500_000_000.0,
        capex=-1_000_000_000.0,
        source="cnmv_ifa_official_publication_restated",
    )
    snapshot = {
        "statementPack": {
            "schemaVersion": "fa_statement_pack_v2",
            "capturedAt": "2026-12-25T00:00:00Z",
            "incomeStatementHistory": [original, revised],
        }
    }
    before_revision = _call(snapshot, as_of="2022-03-01")
    after_revision = _call(snapshot, as_of="2022-06-01")
    assert before_revision["financials"]["income"]["netIncome"] == 2_000_000_000.0
    assert after_revision["financials"]["income"]["netIncome"] == 2_500_000_000.0
    published_before = before_revision["provenance"]["publications"]
    published_after = after_revision["provenance"]["publications"]
    assert len(published_before) == 1
    assert published_before[0]["availableAt"] == "2022-02-15"
    assert published_before[0]["availableAtSource"] == "cnmv_ifa_official_publication"
    assert len(published_after) == 1
    assert published_after[0]["availableAt"] == "2022-03-31"
    assert (
        published_after[0]["availableAtSource"]
        == "cnmv_ifa_official_publication_restated"
    )
    assert after_revision["provenance"]["excludedStatementRows"] == 1


def test_contract_missing_or_legacy_pack_is_gap_and_deterministic() -> None:
    for snapshot in (
        None,
        {},
        {"statementPack": {"schemaVersion": "fa_statement_pack_v1"}},
        {
            "statementPack": {
                "schemaVersion": "fa_statement_pack_v1",
                "balanceSheetHistory": [{"endDate": "2023-12-31", "totalAssets": 1.0}],
                "incomeStatementHistory": [{"endDate": "2023-12-31", "netIncome": 1.0}],
            }
        },
    ):
        result = _call(snapshot, as_of="2024-06-01")
        assert result["status"] == "gap"
        assert result["usableForScoring"] is False
        assert result["gaps"][0]["code"] == "fa_pit_missing"
        assert result["financials"]["income"]["totalRevenue"] is None

    first = _call(_snapshot(), as_of="2022-06-01")
    second = _call(_snapshot(), as_of="2022-06-01")
    assert first == second
    assert len(first["contractHash"]) == 64


def test_contract_separation_and_regime_context() -> None:
    base = _call(_snapshot(), as_of="2022-06-01")
    separation = base["separation"]
    assert separation == {
        "newsChannelVersion": NEWS_CHANNEL_VERSION,
        "technicalEngineVersion": TECHNICAL_ENGINE_VERSION,
        "independentOfNewsChannel": True,
        "independentOfTechnicalEngine": True,
        "separateFromTechnicalPercentages": True,
        "writesTechnicalAnalysis": False,
        "writesNewsChannel": False,
        "integratesAutomatically": False,
        "activationAllowed": False,
    }
    assert "mediasMovilesPct" not in base
    assert "indicadoresTecnicosPct" not in base
    assert "newsChannel" not in base
    assert base["interpretation"]["scope"] == "per_asset"
    assert base["regime"] == "unspecified"
    assert base["interpretation"]["regimeApplied"] is False

    with_regime = _call(_snapshot(), as_of="2022-06-01", regime="high_volatility")
    assert with_regime["regime"] == "high_volatility"
    assert with_regime["interpretation"]["regime"] == "high_volatility"
    assert with_regime["scoring"] == base["scoring"]
    assert with_regime["financials"] == base["financials"]
    assert with_regime["gaps"] == base["gaps"]
    assert with_regime["interpretation"]["regimeApplied"] is False
    assert with_regime["contractHash"] != base["contractHash"]


def test_partial_scoring_is_not_complete_and_strict_guard_blocks_it() -> None:
    june_2021 = _call(_snapshot(), as_of="2021-06-01")
    assert june_2021["status"] == "partial"
    assert june_2021["usableForScoring"] is True
    completeness = june_2021["completeness"]
    assert completeness["level"] == "partial"
    assert completeness["complete"] is False
    assert completeness["usableForScoring"] is True
    assert completeness["scoringUsableDoesNotImplyComplete"] is True
    assert "growth.revenueGrowth" in completeness["missingEssentialFields"]
    assert completeness["coverage"] == june_2021["scoring"]["coverage"]
    assert completeness["confidence"] == june_2021["scoring"]["confidence"]
    assert all(
        field
        for group, fields in ESSENTIAL_FUNDAMENTAL_FIELDS.items()
        for field in fields
    )

    strict = evaluate_fundamental_pit_consumption(june_2021)
    assert strict["mode"] == "complete"
    assert strict["consumable"] is False
    assert any(
        reason.startswith("essential_fields_complete:")
        for reason in strict["blockingReasons"]
    )

    scoring_only = evaluate_fundamental_pit_consumption(
        june_2021, require_complete=False
    )
    assert scoring_only["mode"] == "scoring_only"
    assert scoring_only["consumable"] is True
    assert scoring_only["blockingReasons"] == []


def test_complete_cut_is_consumable_with_explicit_coverage_and_confidence_policy() -> None:
    result = _call(_snapshot(), as_of="2022-06-01")
    assert result["status"] == "partial"
    assert result["usableForScoring"] is True
    completeness = result["completeness"]
    assert completeness["level"] == "complete"
    assert completeness["complete"] is True
    assert completeness["missingEssentialFields"] == []
    assert "growth.earningsGrowth" in completeness["auxiliaryFieldsMissing"]
    assert "ratios.forwardPe" in completeness["auxiliaryFieldsMissing"]
    assert "ratios.priceToBook" in completeness["auxiliaryFieldsMissing"]
    assert completeness["essentialPresent"] == completeness["essentialFields"]

    guard = evaluate_fundamental_pit_consumption(result)
    assert guard["consumable"] is True
    assert guard["blockingReasons"] == []
    assert all(check["passed"] for check in guard["checks"])
    assert any(check["name"] == "provenance_verified" for check in guard["checks"])

    coverage = result["scoring"]["coverage"]
    assert isinstance(coverage, (int, float))
    too_high = evaluate_fundamental_pit_consumption(
        result, min_coverage=float(coverage) + 0.01
    )
    assert too_high["consumable"] is False
    assert any(reason.startswith("coverage:") for reason in too_high["blockingReasons"])

    confidence = result["scoring"]["confidence"]
    disallowed = "HIGH" if confidence != "HIGH" else "LOW"
    wrong_confidence = evaluate_fundamental_pit_consumption(
        result, allowed_confidence=(disallowed,)
    )
    assert wrong_confidence["consumable"] is False
    assert any(
        reason.startswith("confidence:") for reason in wrong_confidence["blockingReasons"]
    )


def test_gap_and_unverified_provenance_are_blocked_by_guard() -> None:
    gap = _call(_snapshot(), as_of="2021-02-11")
    assert gap["completeness"]["level"] == "gap"
    assert gap["completeness"]["complete"] is False
    for guard in (
        evaluate_fundamental_pit_consumption(gap),
        evaluate_fundamental_pit_consumption(gap, require_complete=False),
    ):
        assert guard["consumable"] is False
        assert any(
            reason.startswith("status_and_scoring:")
            for reason in guard["blockingReasons"]
        )

    complete = _call(_snapshot(), as_of="2022-06-01")
    tampered_source = copy.deepcopy(complete)
    tampered_source["provenance"]["publications"][0]["availableAtSource"] = ""
    blocked_source = evaluate_fundamental_pit_consumption(tampered_source)
    assert blocked_source["consumable"] is False
    assert any(
        "provenance_verified" in reason
        and "availableAtSource_missing" in reason
        for reason in blocked_source["blockingReasons"]
    )
    assert any(
        reason.startswith("contract_hash:")
        for reason in blocked_source["blockingReasons"]
    )
    rehashed_source = copy.deepcopy(tampered_source)
    rehashed_source["contractHash"] = compute_fundamental_pit_contract_hash(
        rehashed_source
    )
    assert (
        evaluate_fundamental_pit_consumption(
            rehashed_source, require_verified_provenance=False
        )["consumable"]
        is True
    )

    tampered_time = copy.deepcopy(complete)
    tampered_time["provenance"]["publications"][0]["availableAt"] = "2022-06-02"
    blocked_time = evaluate_fundamental_pit_consumption(tampered_time)
    assert blocked_time["consumable"] is False
    assert any(
        "availableAt_after_cutoff" in reason
        for reason in blocked_time["blockingReasons"]
    )

    tampered_empty = copy.deepcopy(complete)
    tampered_empty["provenance"]["publications"] = []
    blocked_empty = evaluate_fundamental_pit_consumption(tampered_empty)
    assert blocked_empty["consumable"] is False
    assert any(
        "publications_empty" in reason
        for reason in blocked_empty["blockingReasons"]
    )


def test_completeness_and_guard_are_deterministic() -> None:
    first = _call(_snapshot(), as_of="2022-06-01")
    second = _call(_snapshot(), as_of="2022-06-01")
    assert first == second
    assert first["completeness"] == second["completeness"]
    assert evaluate_fundamental_pit_consumption(first) == (
        evaluate_fundamental_pit_consumption(second)
    )


def test_guard_rejects_tampered_or_missing_contract_hash() -> None:
    complete = _call(_snapshot(), as_of="2022-06-01")
    assert complete["contractHash"] == compute_fundamental_pit_contract_hash(
        complete
    )
    assert evaluate_fundamental_pit_consumption(complete)["consumable"] is True

    tampered = copy.deepcopy(complete)
    tampered["financials"]["income"]["totalRevenue"] = 1.0
    blocked = evaluate_fundamental_pit_consumption(tampered)
    assert _blocking_names(blocked) == ["contract_hash"]
    assert any(
        "contract_hash_mismatch" in reason
        for reason in blocked["blockingReasons"]
    )

    missing = copy.deepcopy(complete)
    missing.pop("contractHash")
    blocked_missing = evaluate_fundamental_pit_consumption(missing)
    assert _blocking_names(blocked_missing) == ["contract_hash"]
    assert any(
        "contract_hash_missing" in reason
        for reason in blocked_missing["blockingReasons"]
    )

    malformed = copy.deepcopy(complete)
    malformed["contractHash"] = "not-a-hash"
    blocked_malformed = evaluate_fundamental_pit_consumption(malformed)
    assert _blocking_names(blocked_malformed) == ["contract_hash"]
    assert any(
        "contract_hash_invalid_format" in reason
        for reason in blocked_malformed["blockingReasons"]
    )

    unserializable = copy.deepcopy(complete)
    unserializable["financials"]["income"]["totalRevenue"] = object()
    unserializable["contractHash"] = "0" * 64
    blocked_unserializable = evaluate_fundamental_pit_consumption(unserializable)
    assert _blocking_names(blocked_unserializable) == ["contract_hash"]
    assert any(
        "contract_hash_uncomputable" in reason
        for reason in blocked_unserializable["blockingReasons"]
    )


def test_guard_enforces_supported_schema_versions_and_1_0_0_compatibility() -> None:
    complete = _call(_snapshot(), as_of="2022-06-01")
    assert complete["schemaVersion"] == "1.1.0"
    assert FUNDAMENTAL_PIT_SUPPORTED_SCHEMA_VERSIONS == frozenset(
        {"1.0.0", "1.1.0"}
    )

    unknown = copy.deepcopy(complete)
    unknown["schemaVersion"] = "2.0.0"
    blocked_unknown = evaluate_fundamental_pit_consumption(_rehash(unknown))
    assert _blocking_names(blocked_unknown) == ["schema_version"]

    missing = copy.deepcopy(complete)
    missing.pop("schemaVersion")
    blocked_missing = evaluate_fundamental_pit_consumption(_rehash(missing))
    assert _blocking_names(blocked_missing) == ["schema_version"]

    non_text = copy.deepcopy(complete)
    non_text["schemaVersion"] = 110
    blocked_non_text = evaluate_fundamental_pit_consumption(_rehash(non_text))
    assert _blocking_names(blocked_non_text) == ["schema_version"]

    legacy = copy.deepcopy(complete)
    legacy["schemaVersion"] = "1.0.0"
    legacy.pop("completeness")
    legacy = _rehash(legacy)
    strict = evaluate_fundamental_pit_consumption(legacy)
    assert strict["mode"] == "complete"
    assert strict["consumable"] is False
    assert _blocking_names(strict) == ["essential_fields_complete"]
    scoring_only = evaluate_fundamental_pit_consumption(
        legacy, require_complete=False
    )
    assert scoring_only["mode"] == "scoring_only"
    assert scoring_only["consumable"] is True


@pytest.mark.parametrize(
    "source",
    [
        "cnmv_ifa_official_publication",
        "cnmv_ifa_official_publication_restated",
        "afm_esef_nl_official_publication",
        "afm_esef_nl_official_publication_restated",
    ],
)
def test_guard_accepts_recognized_publication_sources(source: str) -> None:
    assert source in FUNDAMENTAL_PIT_RECOGNIZED_AVAILABLE_AT_SOURCES
    contract = _call(_snapshot(source=source), as_of="2022-06-01")
    assert evaluate_fundamental_pit_consumption(contract)["consumable"] is True


@pytest.mark.parametrize(
    "source",
    ["first_capture", "provider_publication", "capture", "unknown_source"],
)
def test_guard_blocks_unrecognized_publication_sources(source: str) -> None:
    contract = _call(_snapshot(source=source), as_of="2022-06-01")
    guard = evaluate_fundamental_pit_consumption(contract)
    assert guard["consumable"] is False
    assert _blocking_names(guard) == ["provenance_sources_recognized"]


def test_guard_accepts_custom_recognized_sources_and_rehashed_tampering() -> None:
    custom = _call(_snapshot(source="custom_publication"), as_of="2022-06-01")
    default_guard = evaluate_fundamental_pit_consumption(custom)
    assert default_guard["consumable"] is False
    assert _blocking_names(default_guard) == ["provenance_sources_recognized"]
    assert (
        evaluate_fundamental_pit_consumption(
            custom, recognized_available_at_sources=("custom_publication",)
        )["consumable"]
        is True
    )

    tampered = copy.deepcopy(custom)
    tampered["provenance"]["publications"][0]["availableAtSource"] = ""
    guard = evaluate_fundamental_pit_consumption(_rehash(tampered))
    assert guard["consumable"] is False
    assert _blocking_names(guard) == [
        "provenance_verified",
        "provenance_sources_recognized",
    ]


def test_guard_requires_statement_available_at_to_match_latest_publication() -> None:
    complete = _call(_snapshot(), as_of="2022-06-01")
    assert evaluate_fundamental_pit_consumption(complete)["consumable"] is True

    equivalent = copy.deepcopy(complete)
    equivalent["provenance"]["statementAvailableAt"] = "2022-02-15T00:00:00+00:00"
    assert (
        evaluate_fundamental_pit_consumption(_rehash(equivalent))["consumable"]
        is True
    )

    incoherent = copy.deepcopy(complete)
    incoherent["provenance"]["statementAvailableAt"] = "2022-02-14"
    guard = evaluate_fundamental_pit_consumption(_rehash(incoherent))
    assert _blocking_names(guard) == ["statement_available_at_coherent"]
    assert any(
        "statementAvailableAt_not_latest_publication" in reason
        for reason in guard["blockingReasons"]
    )

    earlier_publications = copy.deepcopy(complete)
    for item in earlier_publications["provenance"]["publications"]:
        item["availableAt"] = "2022-02-10"
    guard_earlier = evaluate_fundamental_pit_consumption(
        _rehash(earlier_publications)
    )
    assert _blocking_names(guard_earlier) == ["statement_available_at_coherent"]

    one_earlier_same_max = copy.deepcopy(complete)
    one_earlier_same_max["provenance"]["publications"][0]["availableAt"] = (
        "2022-02-10"
    )
    assert (
        evaluate_fundamental_pit_consumption(_rehash(one_earlier_same_max))[
            "consumable"
        ]
        is True
    )

    latest_after_cutoff = copy.deepcopy(complete)
    latest_after_cutoff["provenance"]["statementAvailableAt"] = "2022-06-02"
    guard_cutoff = evaluate_fundamental_pit_consumption(
        _rehash(latest_after_cutoff)
    )
    assert set(_blocking_names(guard_cutoff)) >= {
        "provenance_verified",
        "statement_available_at_coherent",
    }


def test_integrity_and_schema_checks_survive_disabling_provenance() -> None:
    complete = _call(_snapshot(), as_of="2022-06-01")

    tampered_financials = copy.deepcopy(complete)
    tampered_financials["financials"]["income"]["totalRevenue"] = 1.0
    guard = evaluate_fundamental_pit_consumption(
        tampered_financials, require_verified_provenance=False
    )
    assert _blocking_names(guard) == ["contract_hash"]
    check_names = {check["name"] for check in guard["checks"]}
    assert check_names.isdisjoint(
        {
            "provenance_verified",
            "provenance_sources_recognized",
            "statement_available_at_coherent",
        }
    )

    bad_schema = copy.deepcopy(complete)
    bad_schema["schemaVersion"] = "9.9.9"
    guard_schema = evaluate_fundamental_pit_consumption(
        _rehash(bad_schema), require_verified_provenance=False
    )
    assert _blocking_names(guard_schema) == ["schema_version"]


def test_guard_v2_exposes_integrity_and_provenance_checks_deterministically() -> None:
    complete = _call(_snapshot(), as_of="2022-06-01")
    first = evaluate_fundamental_pit_consumption(complete)
    second = evaluate_fundamental_pit_consumption(complete)
    assert first == second
    assert first["guard"] == FUNDAMENTAL_PIT_CONSUMPTION_GUARD_VERSION
    assert first["guard"] == "fundamental_pit_consumption_guard_v2"
    assert [check["name"] for check in first["checks"]] == [
        "contract_version",
        "schema_version",
        "contract_hash",
        "status_and_scoring",
        "essential_fields_complete",
        "coverage",
        "confidence",
        "provenance_verified",
        "provenance_sources_recognized",
        "statement_available_at_coherent",
    ]

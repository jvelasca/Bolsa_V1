"""Contrato PIT fundamental ``fundamental_pit_v1``: separación, cortes y huecos."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from bolsa_analytics.knowledge.fundamental_assessment import bias_from_fund_score
from bolsa_application.fundamental_pit_contract_v1 import (
    ESSENTIAL_FUNDAMENTAL_FIELDS,
    FUNDAMENTAL_PIT_CHANNEL,
    FUNDAMENTAL_PIT_CONTRACT_VERSION,
    NEWS_CHANNEL_VERSION,
    TECHNICAL_ENGINE_VERSION,
    build_fundamental_pit_contract,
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


def _snapshot(*, include_second_year: bool = True) -> dict[str, Any]:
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
    assert (
        evaluate_fundamental_pit_consumption(
            tampered_source, require_verified_provenance=False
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

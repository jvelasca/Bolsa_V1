"""Parser ESEF y fechas oficiales del generador FA PIT BME — fixtures fail-closed."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
from typing import Any

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[3]
_SCRIPTS = _ROOT / "apps" / "api-python" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))


@pytest.fixture(scope="module")
def generator() -> Any:
    name = "dia_d_fa_estudio_bme_generate"
    path = _SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _fact(concept: str, period: str, value: Any) -> dict[str, Any]:
    return {
        "value": value,
        "dimensions": {
            "concept": concept,
            "period": period,
            "entity": "fixture",
            "unit": "EUR",
        },
    }


def _esef_fixture(*, assets_values: list[str] | None = None) -> dict[str, Any]:
    """Minimal TEF FY2021 ESEF JSON with exclusive period boundaries.

    Raw instant ``2022-01-01`` and duration ending ``2022-01-01`` must normalize
    to fiscal close ``2021-12-31``.
    """
    facts: dict[str, Any] = {
        "assets": _fact(
            "ifrs-full:Assets", "2022-01-01T00:00:00", (assets_values or ["1000"])[0]
        ),
        "equity": _fact(
            "ifrs-full:EquityAttributableToOwnersOfParent",
            "2022-01-01T00:00:00",
            "400",
        ),
        "revenue": _fact(
            "ifrs-full:Revenue",
            "2021-01-01T00:00:00/2022-01-01T00:00:00",
            "1000",
        ),
        "net_income": _fact(
            "ifrs-full:ProfitLossAttributableToOwnersOfParent",
            "2021-01-01T00:00:00/2022-01-01T00:00:00",
            "100",
        ),
        "operating_income": _fact(
            "ifrs-full:ProfitLossFromOperatingActivities",
            "2021-01-01T00:00:00/2022-01-01T00:00:00",
            "200",
        ),
        "cfo": _fact(
            "ifrs-full:CashFlowsFromUsedInOperatingActivities",
            "2021-01-01T00:00:00/2022-01-01T00:00:00",
            "300",
        ),
        "capex": _fact(
            "tef:PaymentsOnInvestmentsProceedsFromTheSaleInPropertyPlantAndEquipmentAndIntangibleAssetsNet",
            "2021-01-01T00:00:00/2022-01-01T00:00:00",
            "-50",
        ),
    }
    if assets_values and len(assets_values) > 1:
        for index, value in enumerate(assets_values[1:], start=1):
            facts[f"assets_dup_{index}"] = _fact(
                "ifrs-full:Assets", "2022-01-01T00:00:00", value
            )
    return {"documentInfo": {"documentType": "fixture"}, "facts": facts}


def test_load_report_facts_normalizes_exclusive_periods_and_extracts(
    generator: Any, tmp_path: pathlib.Path
) -> None:
    fixture = tmp_path / "TEF-2021-12-31.json"
    fixture.write_text(json.dumps(_esef_fixture()), encoding="utf-8")

    data, texts = generator.load_report_facts(fixture, "2021-12-31")
    assert texts == []
    assert generator._get(data, "ifrs-full:Assets", "instant", "2021-12-31") == 1000.0
    assert (
        generator._get(data, "ifrs-full:Revenue", "duration", "2021-12-31")
        == 1000.0
    )

    year = generator._extract_year(
        "TEF",
        "2021-12-31",
        data,
        report_period="2021-12-31",
        source_kind="esef_xbrl_json",
        share_texts=texts,
    )
    assert year["missingCoreFields"] == []
    assert year["totalAssets"] == 1000.0
    assert year["totalStockholderEquity"] == 400.0
    assert year["totalRevenue"] == 1000.0
    assert year["netIncome"] == 100.0
    assert year["operatingIncome"] == 200.0
    assert year["totalCashFromOperatingActivities"] == 300.0
    # TEF uses a single net investments line; sign is normalized to negative.
    assert year["capitalExpenditures"] == -50.0
    assert "net_investments_net_of_disposals" in str(year["capexFormula"])


def test_conflicting_duplicate_fact_fails_closed(generator: Any, tmp_path: pathlib.Path) -> None:
    fixture = tmp_path / "TEF-2021-12-31-ambiguous.json"
    fixture.write_text(
        json.dumps(_esef_fixture(assets_values=["1000", "999"])), encoding="utf-8"
    )
    data, texts = generator.load_report_facts(fixture, "2021-12-31")
    # Two different values for the same period/concept are ambiguous: _get
    # refuses to pick one and the year is rejected as missing totalAssets.
    assert generator._get(data, "ifrs-full:Assets", "instant", "2021-12-31") is None
    year = generator._extract_year(
        "TEF",
        "2021-12-31",
        data,
        report_period="2021-12-31",
        source_kind="esef_xbrl_json",
        share_texts=texts,
    )
    assert "totalAssets" in year["missingCoreFields"]


def test_official_publication_requires_present_and_unambiguous_iso_date(
    generator: Any,
) -> None:
    end = "2021-12-31"

    # Missing publication record or empty date -> fail-closed gap.
    assert generator._resolve_official_publication("TEF", end, []) == (None, None, None)
    empty_record = {"fiscalClose": end, "publicationDate": ""}
    assert generator._resolve_official_publication("TEF", end, [empty_record]) == (
        None,
        None,
        None,
    )

    ok_record = {"fiscalClose": end, "publicationDate": "2022-03-31"}
    pub, source, rec = generator._resolve_official_publication(
        "TEF", end, [ok_record]
    )
    assert (pub, source, rec) == (
        "2022-03-31",
        "cnmv_ifa_official_publication",
        ok_record,
    )
    assert generator._validate_publication_date(end, pub) is None

    # Ambiguous/ambiguous locale dates (DD/MM vs MM/DD) and non-ISO values are
    # rejected, never parsed heuristically.
    ambiguous = {"fiscalClose": end, "publicationDate": "05/04/2021"}
    pub_bad, _, _ = generator._resolve_official_publication("TEF", end, [ambiguous])
    assert pub_bad == "05/04/2021"
    assert generator._validate_publication_date(end, pub_bad) == (
        f"cnmv_publication_invalid:{end}:05/04/2021"
    )
    assert generator._validate_publication_date(end, "2021-12-31") == (
        f"cnmv_publication_not_after_close:{end}:2021-12-31"
    )
    assert generator._validate_publication_date(end, "2022-04-05T00:00:00") is not None

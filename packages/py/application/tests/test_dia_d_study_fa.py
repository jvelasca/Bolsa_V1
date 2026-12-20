"""FA as-of D: sin pack no se compra."""

from __future__ import annotations

import pytest

from bolsa_application.dia_d_study_fa import evaluate_fa_as_of


def test_missing_pack_is_fail_closed() -> None:
    decision = evaluate_fa_as_of(
        instrument_id="san-id",
        ticker="SAN",
        as_of="2024-01-02",
        profile_snapshot=None,
        close_price=4.0,
    )
    assert decision.missing is True
    assert decision.blocks_buy is True
    assert decision.reason == "fa_pit_missing"


def test_empty_snapshot_is_fail_closed() -> None:
    decision = evaluate_fa_as_of(
        instrument_id="san-id",
        ticker="SAN",
        as_of="2024-01-02",
        profile_snapshot={},
        close_price=4.0,
    )
    assert decision.blocks_buy is True


def test_pack_after_as_of_is_missing_not_backdated() -> None:
    snapshot = {
        "statementPack": {
            "schemaVersion": "fa_statement_pack_v1",
            "incomeStatementHistory": [{"endDate": "2024-12-31", "netIncome": 1}],
            "balanceSheetHistory": [{"endDate": "2024-12-31", "totalAssets": 1}],
        }
    }
    decision = evaluate_fa_as_of(
        instrument_id="san-id",
        ticker="SAN",
        as_of="2021-06-01",
        profile_snapshot=snapshot,
        close_price=4.0,
    )
    assert decision.missing is True
    assert decision.blocks_buy is True
    assert decision.reason == "fa_pit_missing"


def test_statement_closed_before_as_of_but_published_after_is_missing() -> None:
    snapshot = {
        "statementPack": {
            "schemaVersion": "fa_statement_pack_v1",
            "capturedAt": "2022-02-25T10:00:00+00:00",
            "incomeStatementHistory": [
                {
                    "endDate": "2021-12-31",
                    "availableAt": "2022-02-20",
                    "netIncome": 1,
                }
            ],
            "balanceSheetHistory": [
                {
                    "endDate": "2021-12-31",
                    "availableAt": "2022-02-20",
                    "totalAssets": 1,
                }
            ],
        }
    }
    # D = 15-ene-2022: cierre anterior, pero publicación posterior ⇒ no usable.
    decision = evaluate_fa_as_of(
        instrument_id="san-id",
        ticker="SAN",
        as_of="2022-01-15",
        profile_snapshot=snapshot,
        close_price=4.0,
    )
    assert decision.missing is True
    assert decision.blocks_buy is True
    assert decision.reason == "fa_pit_missing"


def test_legacy_pack_without_vintage_is_missing() -> None:
    snapshot = {
        "statementPack": {
            "schemaVersion": "fa_statement_pack_v1",
            "incomeStatementHistory": [{"endDate": "2023-12-31", "netIncome": 1}],
            "balanceSheetHistory": [{"endDate": "2023-12-31", "totalAssets": 1}],
        }
    }
    decision = evaluate_fa_as_of(
        instrument_id="san-id",
        ticker="SAN",
        as_of="2024-06-01",
        profile_snapshot=snapshot,
        close_price=4.0,
    )
    assert decision.missing is True
    assert decision.reason == "fa_pit_missing"


def test_distress_card_blocks_buy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "bolsa_application.dia_d_study_fa.build_fundamentals_as_of_from_pack",
        lambda *_a, **_k: {"asOfDate": "2024-01-02"},
    )
    monkeypatch.setattr(
        "bolsa_application.dia_d_study_fa.build_fundamental_card",
        lambda **_k: {"distress": True},
    )
    decision = evaluate_fa_as_of(
        instrument_id="san-id",
        ticker="SAN",
        as_of="2024-01-02",
        profile_snapshot={"statementPack": {"schemaVersion": "fa_statement_pack_v1"}},
        close_price=4.0,
    )
    assert decision.missing is False
    assert decision.distress is True
    assert decision.blocks_buy is True
    assert decision.reason == "fa_distress"

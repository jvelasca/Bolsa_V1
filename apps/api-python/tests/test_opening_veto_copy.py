"""Copy ES del veto de apertura (``403 `` de ``POST /portfolio/trade``)."""

from __future__ import annotations

from bolsa_api.api.v1.opening_veto_copy import describe_opening_veto


def test_missing_mandate_gets_actionable_copy() -> None:
    detail = describe_opening_veto(["account_mandate:no_open_tenure"])
    assert detail["code"] == "risk_veto"
    assert "mandato" in detail["message"].lower()
    assert "adopta" in detail["message"].lower()
    assert detail["reasons"] == ["account_mandate:no_open_tenure"]


def test_lifecycle_drift_explains_the_reconciliation_step() -> None:
    detail = describe_opening_veto(["reconciliation:lifecycle_drift"])
    assert "reconcil" in detail["message"].lower()
    assert detail["reasons"] == ["reconciliation:lifecycle_drift"]


def test_stale_data_prefix_matches() -> None:
    detail = describe_opening_veto(["data_freshness:stale:age_s=129600>432000"])
    assert "obsoletos" in detail["message"].lower()


def test_unknown_reason_falls_back_and_keeps_reasons() -> None:
    detail = describe_opening_veto(["policy:min_market_cap_unmeasured"])
    assert detail["code"] == "risk_veto"
    assert detail["message"]
    assert detail["reasons"] == ["policy:min_market_cap_unmeasured"]


def test_empty_reasons_still_returns_the_contract() -> None:
    detail = describe_opening_veto([])
    assert detail == {"code": "risk_veto", "message": detail["message"], "reasons": []}
    assert detail["message"]

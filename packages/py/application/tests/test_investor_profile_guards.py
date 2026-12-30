"""Mandato ART-PROFILE: pérdida máxima y ACK de mismatch."""

from __future__ import annotations

import pytest

from bolsa_application.investor_profile_guards import (
    InvestorProfileGuardError,
    declared_risk_mismatches_template,
    require_risk_mismatch_ack,
    validate_max_acceptable_loss_pct,
)


def test_max_loss_accepts_bounds() -> None:
    validate_max_acceptable_loss_pct(None)
    validate_max_acceptable_loss_pct(0)
    validate_max_acceptable_loss_pct(100)


def test_max_loss_rejects_out_of_range() -> None:
    with pytest.raises(InvestorProfileGuardError) as exc:
        validate_max_acceptable_loss_pct(-0.1)
    assert exc.value.code == "max_acceptable_loss_pct_invalid"
    with pytest.raises(InvestorProfileGuardError):
        validate_max_acceptable_loss_pct(100.1)
    with pytest.raises(InvestorProfileGuardError):
        validate_max_acceptable_loss_pct(float("nan"))


def test_mismatch_requires_ack() -> None:
    assert declared_risk_mismatches_template("low", "aggressive_swing") is True
    with pytest.raises(InvestorProfileGuardError) as exc:
        require_risk_mismatch_ack(
            risk_tolerance="low",
            template_id="aggressive_swing",
            acknowledged=False,
        )
    assert exc.value.code == "risk_mismatch_ack_required"
    require_risk_mismatch_ack(
        risk_tolerance="low",
        template_id="aggressive_swing",
        acknowledged=True,
    )

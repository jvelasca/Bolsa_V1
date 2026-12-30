"""422 de mandato: pérdida máxima fuera de rango."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from bolsa_api.schemas.accounts import CreateAccountInvestorProfileDto
from bolsa_api.schemas.investor_profiles import CreateInvestorProfileDto


def test_create_profile_rejects_loss_above_100() -> None:
    with pytest.raises(ValidationError):
        CreateInvestorProfileDto(
            name="X",
            horizon="swing",
            riskTolerance="moderate",
            experience="intermediate",
            maxAcceptableLossPct=101,
        )


def test_create_account_profile_rejects_negative_loss() -> None:
    with pytest.raises(ValidationError):
        CreateAccountInvestorProfileDto(maxAcceptableLossPct=-1)

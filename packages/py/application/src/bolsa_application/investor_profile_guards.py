"""Validación de mandato ART-PROFILE: pérdida máxima y ACK de mismatch."""

from __future__ import annotations

import math

MAX_ACCEPTABLE_LOSS_PCT_MIN = 0.0
MAX_ACCEPTABLE_LOSS_PCT_MAX = 100.0
RISK_MISMATCH_CODE = "risk_mismatch_ack_required"
MAX_LOSS_CODE = "max_acceptable_loss_pct_invalid"


class InvestorProfileGuardError(ValueError):
    """Rechazo de mandato: el llamador HTTP lo convierte en 422."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def declared_risk_mismatches_template(
    risk_tolerance: str | None,
    template_id: str | None,
) -> bool:
    return str(risk_tolerance or "") == "low" and str(template_id or "") == "aggressive_swing"


def validate_max_acceptable_loss_pct(value: float | None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvestorProfileGuardError(
            MAX_LOSS_CODE,
            "Pérdida máxima aceptable debe ser un número entre 0 y 100.",
        )
    number = float(value)
    if not math.isfinite(number) or number < MAX_ACCEPTABLE_LOSS_PCT_MIN or number > MAX_ACCEPTABLE_LOSS_PCT_MAX:
        raise InvestorProfileGuardError(
            MAX_LOSS_CODE,
            "Pérdida máxima aceptable debe estar entre 0 y 100.",
        )


def require_risk_mismatch_ack(
    *,
    risk_tolerance: str | None,
    template_id: str | None,
    acknowledged: bool,
) -> None:
    if declared_risk_mismatches_template(risk_tolerance, template_id) and not acknowledged:
        raise InvestorProfileGuardError(
            RISK_MISMATCH_CODE,
            "Riesgo bajo con plantilla Swing agresivo exige ACK explícito.",
        )

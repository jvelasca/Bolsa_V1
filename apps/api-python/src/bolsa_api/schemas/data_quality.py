"""Schemas compartidos del contrato de calidad de decisión (A-02 / A-09).

El borde HTTP valida y recomputa el contrato canónico. Un contrato ausente o
manipulado NUNCA se serializa como ``null``: se publica el contrato de ausencia
explícito (fail-closed) con el motivo real.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from bolsa_analytics.cognitive.data_quality_contract import (
    DataQualityContractError,
    build_missing_data_quality_contract,
    validate_data_quality_contract,
)


class DataQualityFieldBlockingDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    blocksNewEntry: bool
    blocksProtectiveExit: bool


class DataQualityFieldProvenanceDto(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    source: str
    version: str
    observedAt: str | None = None


class DataQualityFieldDto(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    field: str
    value: Any = None
    valueState: str
    freshness: str
    severity: str
    blocking: DataQualityFieldBlockingDto
    allowsProtectiveExit: bool
    provenance: DataQualityFieldProvenanceDto
    reason: str | None = None


class DataQualityProvenanceDto(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    source: str
    version: str


class DataQualityPolicyDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    policyVersion: str
    thresholds: dict[str, float | None]


class DataQualitySummaryDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    fieldCount: int
    valueStates: dict[str, int]
    freshnessStates: dict[str, int]
    severity: str
    blocksNewEntry: bool
    blocksProtectiveExit: bool
    allowsProtectiveExit: bool


class DataQualityContractDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    contractVersion: str
    policyVersion: str
    asOf: str | None = None
    provenance: DataQualityProvenanceDto
    policy: DataQualityPolicyDto
    fields: dict[str, DataQualityFieldDto]
    summary: DataQualitySummaryDto
    contractHash: str


def validated_data_quality_or_missing(
    value: Any,
    *,
    source: str,
    missing_reason: str = "decision_quality_missing",
) -> Any:
    """Valida el contrato o devuelve el contrato de ausencia explícito."""
    if value is None:
        return build_missing_data_quality_contract(
            source=source,
            reason=missing_reason,
        )
    if isinstance(value, DataQualityContractDto):
        return value
    try:
        return validate_data_quality_contract(value)
    except DataQualityContractError as exc:
        return build_missing_data_quality_contract(
            source=source,
            reason=f"decision_quality_invalid:{exc}",
        )

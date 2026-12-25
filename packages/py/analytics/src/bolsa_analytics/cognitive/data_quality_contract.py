"""Contrato de calidad de datos versionado y puro (A-02 / A-09).

Una sola política de caducidad, severidad y bloqueo para decisiones, snapshots,
journal, API y UI. Invariantes:

* Seis estados de valor explícitos y distinguibles: ``available``, ``null``,
  ``empty``, ``unknown``, ``not_evaluated`` y ``unavailable``.
* Cuatro estados de frescura: ``fresh``, ``stale``, ``unknown`` y ``not_measured``.
  ``unknown`` y ``not_measured`` no se colapsan a ``stale``.
* ``0`` es un valor ``available`` con ``value: 0``; nunca se confunde con ausencia.
* Ningún estado ausente se rellena con ``0``; un ``null``/``""``/``unknown`` no
  puede declararse ``available``.
* ``stale``/``unknown``/``not_measured`` (y cualquier valor no disponible) bloquean
  aperturas; las salidas protectoras NUNCA se bloquean por calidad de datos.
* Versión de contrato, versión de política y hash canónico son obligatorios.

Módulo puro y determinista: no lee reloj ni red.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Literal

DATA_QUALITY_CONTRACT_VERSION = "data-quality-contract-v1"
DATA_QUALITY_POLICY_VERSION = "data-quality-policy-v1"

ValueState = Literal[
    "available",
    "null",
    "empty",
    "unknown",
    "not_evaluated",
    "unavailable",
]
FreshnessState = Literal["fresh", "stale", "unknown", "not_measured"]
SeverityLevel = Literal["ok", "info", "warning", "error", "critical"]

VALUE_STATES: tuple[ValueState, ...] = (
    "available",
    "null",
    "empty",
    "unknown",
    "not_evaluated",
    "unavailable",
)
FRESHNESS_STATES: tuple[FreshnessState, ...] = (
    "fresh",
    "stale",
    "unknown",
    "not_measured",
)
SEVERITY_LEVELS: tuple[SeverityLevel, ...] = (
    "ok",
    "info",
    "warning",
    "error",
    "critical",
)

_SEVERITY_PRIORITY: dict[SeverityLevel, int] = {
    "ok": 0,
    "info": 1,
    "warning": 2,
    "error": 3,
    "critical": 4,
}

_UNSET = object()


class DataQualityContractError(ValueError):
    """Violación del contrato de calidad (fail-closed)."""


@dataclass(frozen=True, slots=True)
class QualityPolicy:
    """Política única de caducidad, severidad y bloqueo.

    Los umbrales son los mismos que usa ``data_freshness.FreshnessPolicy`` (que se
    mantiene como alias compatible). ``None`` significa "dimensión no medida aquí".
    """

    max_market_data_age_s: float | None = 300.0
    max_atr_age_s: float | None = 3600.0
    max_quote_age_s: float | None = 60.0
    max_volume_age_s: float | None = 3600.0
    policy_version: str = DATA_QUALITY_POLICY_VERSION

    def __post_init__(self) -> None:
        if self.policy_version != DATA_QUALITY_POLICY_VERSION:
            raise DataQualityContractError(
                f"data_quality_policy_version_unknown:{self.policy_version}"
            )
        for field_name in (
            "max_market_data_age_s",
            "max_atr_age_s",
            "max_quote_age_s",
            "max_volume_age_s",
        ):
            value = getattr(self, field_name)
            if value is not None and value < 0:
                raise ValueError(f"{field_name} must be >= 0 or None")

    def threshold_for(self, dimension: str | None) -> float | None:
        mapping = {
            "market_data": self.max_market_data_age_s,
            "atr": self.max_atr_age_s,
            "quote": self.max_quote_age_s,
            "volume": self.max_volume_age_s,
        }
        if dimension is None:
            return None
        return mapping.get(str(dimension))

    def to_dict(self) -> dict[str, Any]:
        return {
            "policyVersion": self.policy_version,
            "thresholds": {
                "market_data": self.max_market_data_age_s,
                "atr": self.max_atr_age_s,
                "quote": self.max_quote_age_s,
                "volume": self.max_volume_age_s,
            },
        }


DEFAULT_QUALITY_POLICY = QualityPolicy()


def _parse_instant(value: Any) -> float | None:
    """Epoch o ISO-8601 a segundos; ``None`` si no es interpretable."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, datetime):
        parsed = value
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return None
        return parsed.timestamp()
    if isinstance(value, (int, float)):
        number = float(value)
        if not math.isfinite(number):
            return None
        return number
    if isinstance(value, str) and value.strip():
        text = value.strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return None
        return parsed.timestamp()
    return None


def classify_freshness(
    observed_at: Any,
    *,
    now: Any,
    max_age_seconds: float | None = None,
    dimension: str | None = None,
    policy: QualityPolicy | None = None,
) -> tuple[FreshnessState, str | None]:
    """Clasifica frescura en los cuatro estados explícitos.

    - Sin observación (``None``) o umbral no medible ⇒ ``not_measured``.
    - Timestamp no interpretable o futuro ⇒ ``unknown`` (nunca ``fresh``).
    - Edad ``<=`` umbral ⇒ ``fresh``; edad ``>`` umbral ⇒ ``stale`` (umbral exacto
      es ``fresh``, sin ambigüedad de borde).
    """
    resolved = policy if policy is not None else DEFAULT_QUALITY_POLICY
    if observed_at is None:
        return "not_measured", "observation_missing"
    threshold = max_age_seconds
    if threshold is None:
        threshold = resolved.threshold_for(dimension)
    if threshold is None:
        return "not_measured", "threshold_not_measured"
    instant = _parse_instant(observed_at)
    if instant is None:
        return "unknown", "timestamp_invalid"
    now_instant = _parse_instant(now)
    if now_instant is None:
        return "unknown", "now_invalid"
    age = now_instant - instant
    if age < 0:
        return "unknown", "timestamp_in_future"
    if age <= float(threshold):
        return "fresh", None
    return "stale", f"age_exceeds_threshold:{age:.6f}>{float(threshold):.6f}"


def infer_value_state(value: Any) -> ValueState:
    """Infere el estado explícito del valor sin coaccionar ausencias a cero."""
    if value is _UNSET:
        raise DataQualityContractError("data_quality_value_missing")
    if value is None:
        return "null"
    if isinstance(value, bool):
        raise DataQualityContractError("data_quality_value_bool_not_allowed")
    if isinstance(value, (int, float)):
        number = float(value)
        if not math.isfinite(number):
            raise DataQualityContractError("data_quality_value_non_finite")
        return "available"  # 0 es un valor real disponible.
    if isinstance(value, str):
        return "empty" if value == "" else "available"
    if isinstance(value, (list, tuple, dict)):
        return "empty" if len(value) == 0 else "available"
    raise DataQualityContractError(f"data_quality_value_type_invalid:{type(value).__name__}")


def _validate_value_for_state(value: Any, state: ValueState) -> Any:
    if state == "available":
        if value is _UNSET or value is None:
            raise DataQualityContractError("data_quality_available_requires_value")
        if isinstance(value, bool):
            raise DataQualityContractError("data_quality_value_bool_not_allowed")
        if isinstance(value, (int, float)):
            if not math.isfinite(float(value)):
                raise DataQualityContractError("data_quality_value_non_finite")
            return value
        if isinstance(value, str):
            if value == "":
                raise DataQualityContractError("data_quality_empty_cannot_be_available")
            return value
        raise DataQualityContractError("data_quality_available_value_type_invalid")
    if state == "null":
        if value is not _UNSET and value is not None:
            raise DataQualityContractError("data_quality_null_value_must_be_none")
        return None
    if state == "empty":
        if value is _UNSET or value not in ("", [], {}, ()):
            raise DataQualityContractError("data_quality_empty_value_inconsistent")
        return value
    # unknown / not_evaluated / unavailable: nunca llevan un 0 u otro valor.
    if value is not _UNSET and value is not None:
        raise DataQualityContractError(
            f"data_quality_{state}_must_not_carry_value"
        )
    return None


def _severity_and_blocking(
    value_state: ValueState,
    freshness: FreshnessState,
) -> tuple[SeverityLevel, bool]:
    """Severidad y bloqueo derivados por la política única.

    Cualquier campo no disponible o no fresco bloquea la apertura. La salida
    protectora no se bloquea nunca (se publica explícitamente en el contrato).
    """
    if value_state == "unavailable":
        return "error", True
    if value_state in ("unknown", "null", "empty", "not_evaluated"):
        return "warning", True
    if freshness == "fresh":
        return "ok", False
    if freshness == "stale":
        return "warning", True
    if freshness == "unknown":
        return "warning", True
    return "warning", True  # not_measured


def build_quality_field(
    name: str,
    value: Any = _UNSET,
    *,
    value_state: ValueState | str | None = None,
    freshness: FreshnessState | str | None = None,
    observed_at: Any = None,
    now: Any = None,
    max_age_seconds: float | None = None,
    dimension: str | None = None,
    policy: QualityPolicy | None = None,
    source: str = "unspecified",
    version: str = DATA_QUALITY_CONTRACT_VERSION,
    reason: str | None = None,
) -> dict[str, Any]:
    """Construye un campo de calidad validado (fail-closed)."""
    field_name = str(name or "").strip()
    if not field_name:
        raise DataQualityContractError("data_quality_field_name_required")
    if value_state is None:
        resolved_state = infer_value_state(value)
    else:
        text = str(value_state).strip()
        if text not in VALUE_STATES:
            raise DataQualityContractError(f"data_quality_value_state_invalid:{value_state}")
        resolved_state = text  # type: ignore[assignment]
    checked_value = _validate_value_for_state(value, resolved_state)

    resolved_freshness: FreshnessState
    freshness_reason = reason
    if freshness is not None:
        text = str(freshness).strip()
        if text not in FRESHNESS_STATES:
            raise DataQualityContractError(f"data_quality_freshness_invalid:{freshness}")
        resolved_freshness = text  # type: ignore[assignment]
    else:
        computed, computed_reason = classify_freshness(
            observed_at,
            now=now,
            max_age_seconds=max_age_seconds,
            dimension=dimension,
            policy=policy,
        )
        resolved_freshness = computed
        freshness_reason = freshness_reason or computed_reason

    severity, blocks_new_entry = _severity_and_blocking(resolved_state, resolved_freshness)
    observed_iso: str | None = None
    if observed_at is not None:
        if isinstance(observed_at, datetime) and observed_at.tzinfo is not None:
            observed_iso = observed_at.isoformat()
        elif isinstance(observed_at, date):
            observed_iso = observed_at.isoformat()
        else:
            instant = _parse_instant(observed_at)
            if instant is not None:
                observed_iso = datetime.fromtimestamp(instant, UTC).isoformat()
            else:
                observed_iso = str(observed_at)

    return {
        "field": field_name,
        "value": checked_value,
        "valueState": resolved_state,
        "freshness": resolved_freshness,
        "severity": severity,
        "blocking": {
            "blocksNewEntry": blocks_new_entry,
            "blocksProtectiveExit": False,
        },
        "allowsProtectiveExit": True,
        "provenance": {
            "source": str(source or "unspecified"),
            "version": str(version or DATA_QUALITY_CONTRACT_VERSION),
            "observedAt": observed_iso,
        },
        "reason": freshness_reason,
    }


def _coerce_field(name: str, spec: Any, *, policy: QualityPolicy, as_of: Any) -> dict[str, Any]:
    if isinstance(spec, Mapping):
        if "valueState" in spec or "freshness" in spec or "value" in spec or "availability" in spec:
            state = spec.get("valueState") or spec.get("availability")
            value = spec.get("value", _UNSET)
            if value is _UNSET and state in ("null", "empty"):
                value = None if state == "null" else ""
            return build_quality_field(
                name,
                value,
                value_state=state,
                freshness=spec.get("freshness"),
                observed_at=spec.get("observedAt"),
                now=spec.get("now", as_of),
                max_age_seconds=spec.get("maxAgeSeconds"),
                dimension=spec.get("dimension"),
                policy=policy,
                source=str(spec.get("source") or "unspecified"),
                version=str(spec.get("version") or DATA_QUALITY_CONTRACT_VERSION),
                reason=spec.get("reason"),
            )
    return build_quality_field(
        name,
        spec,
        now=as_of,
        policy=policy,
        source="unspecified",
    )


def _canonical_number(value: int | float) -> str:
    """Número canónico compartido Python/TS (IEEE-754 a 17 dígitos significativos).

    Se normaliza todo número a ``<mantisa>e<exponente>`` sin ceros sobrantes. La
    representación es idéntica en Python y TypeScript (``toExponential(16)``) y
    colapsa ``300`` y ``300.0`` en el mismo token ``3e2``.
    """
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise DataQualityContractError("data_quality_non_finite_number") from exc
    if not math.isfinite(number):
        raise DataQualityContractError("data_quality_non_finite_number")
    if number == 0:
        return "0e0"
    text = format(number, ".16e")
    mantissa, exponent = text.split("e")
    sign = ""
    if mantissa.startswith("-"):
        sign = "-"
        mantissa = mantissa[1:]
    mantissa = mantissa.rstrip("0")
    if mantissa.endswith("."):
        mantissa = mantissa[:-1]
    return f"{sign}{mantissa}e{int(exponent)}"


def _canonical_value(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, (int, float)):
        return _canonical_number(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(_canonical_value(item) for item in value) + "]"
    if isinstance(value, Mapping):
        items = sorted(
            ((str(key), item) for key, item in value.items()),
            key=lambda pair: pair[0],
        )
        return (
            "{"
            + ",".join(
                f"{json.dumps(key, ensure_ascii=False)}:{_canonical_value(item)}"
                for key, item in items
            )
            + "}"
        )
    return _canonical_value(str(value))


def _canonical(payload: Mapping[str, Any]) -> str:
    return _canonical_value(payload)


def quality_contract_hash(payload: Mapping[str, Any]) -> str:
    """SHA-256 canónico del contrato (sin incluir ``contractHash``)."""
    body = {key: value for key, value in payload.items() if key != "contractHash"}
    return "sha256:" + hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()


def build_data_quality_contract(
    fields: Mapping[str, Any],
    *,
    as_of: Any = None,
    policy: QualityPolicy | None = None,
    provenance: Mapping[str, Any] | None = None,
    contract_version: str = DATA_QUALITY_CONTRACT_VERSION,
) -> dict[str, Any]:
    """Construye el contrato ``dataQuality`` completo con hash canónico."""
    if contract_version != DATA_QUALITY_CONTRACT_VERSION:
        raise DataQualityContractError(
            f"data_quality_contract_version_unknown:{contract_version}"
        )
    resolved_policy = policy if policy is not None else DEFAULT_QUALITY_POLICY
    if not isinstance(fields, Mapping):
        raise DataQualityContractError("data_quality_fields_mapping_required")
    normalized: dict[str, dict[str, Any]] = {}
    for raw_name in sorted(fields.keys(), key=str):
        field_name = str(raw_name)
        normalized[field_name] = _coerce_field(
            field_name, fields[raw_name], policy=resolved_policy, as_of=as_of
        )
    value_state_counts: dict[str, int] = {state: 0 for state in VALUE_STATES}
    freshness_counts: dict[str, int] = {state: 0 for state in FRESHNESS_STATES}
    worst_severity: SeverityLevel = "ok"
    blocks_new_entry = False
    for field in normalized.values():
        value_state_counts[str(field["valueState"])] += 1
        freshness_counts[str(field["freshness"])] += 1
        severity = str(field["severity"])
        if _SEVERITY_PRIORITY[severity] > _SEVERITY_PRIORITY[worst_severity]:
            worst_severity = severity  # type: ignore[assignment]
        if field["blocking"]["blocksNewEntry"]:
            blocks_new_entry = True
    if not normalized:
        # Un contrato sin campos no puede afirmar calidad: fail-closed.
        blocks_new_entry = True
        worst_severity = "warning"
    as_of_iso: str | None = None
    if as_of is not None:
        instant = _parse_instant(as_of)
        as_of_iso = (
            datetime.fromtimestamp(instant, UTC).isoformat()
            if instant is not None
            else str(as_of)
        )
    contract: dict[str, Any] = {
        "contractVersion": contract_version,
        "policyVersion": resolved_policy.policy_version,
        "asOf": as_of_iso,
        "provenance": {
            "source": str((provenance or {}).get("source") or "unspecified"),
            "version": str((provenance or {}).get("version") or contract_version),
            **{
                str(k): v
                for k, v in (provenance or {}).items()
                if str(k) not in ("source", "version")
            },
        },
        "policy": resolved_policy.to_dict(),
        "fields": normalized,
        "summary": {
            "fieldCount": len(normalized),
            "valueStates": value_state_counts,
            "freshnessStates": freshness_counts,
            "severity": worst_severity,
            "blocksNewEntry": blocks_new_entry,
            "blocksProtectiveExit": False,
            "allowsProtectiveExit": True,
        },
    }
    contract["contractHash"] = quality_contract_hash(contract)
    return contract


def _validate_policy_block(raw: Mapping[str, Any]) -> None:
    policy = raw.get("policy")
    if not isinstance(policy, Mapping):
        raise DataQualityContractError("data_quality_policy_missing")
    if policy.get("policyVersion") != raw.get("policyVersion"):
        raise DataQualityContractError("data_quality_policy_version_mismatch")
    thresholds = policy.get("thresholds")
    expected_keys = ("market_data", "atr", "quote", "volume")
    if not isinstance(thresholds, Mapping) or set(thresholds.keys()) != set(expected_keys):
        raise DataQualityContractError("data_quality_policy_thresholds_invalid")
    for key in expected_keys:
        value = thresholds.get(key)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise DataQualityContractError(
                f"data_quality_policy_threshold_invalid:{key}"
            )
        if not math.isfinite(float(value)) or float(value) < 0:
            raise DataQualityContractError(
                f"data_quality_policy_threshold_invalid:{key}"
            )
    try:
        reconstructed = QualityPolicy(
            max_market_data_age_s=(
                None
                if thresholds["market_data"] is None
                else float(thresholds["market_data"])
            ),
            max_atr_age_s=(
                None if thresholds["atr"] is None else float(thresholds["atr"])
            ),
            max_quote_age_s=(
                None if thresholds["quote"] is None else float(thresholds["quote"])
            ),
            max_volume_age_s=(
                None if thresholds["volume"] is None else float(thresholds["volume"])
            ),
            policy_version=str(policy.get("policyVersion") or ""),
        )
    except (TypeError, ValueError, DataQualityContractError) as exc:
        raise DataQualityContractError("data_quality_policy_incoherent") from exc
    if reconstructed.to_dict() != dict(policy):
        raise DataQualityContractError("data_quality_policy_incoherent")


def validate_data_quality_contract(raw: Any) -> dict[str, Any]:
    """Valida un contrato recibido y RECOMPUTA todas sus derivaciones (fail-closed).

    No basta con que el hash canónico cuadre: un contrato manipulado con el hash
    recalculado se rechaza si severidad, bloqueo, contadores, severidad global o
    política no coinciden con lo derivado de sus propios campos.
    """
    if not isinstance(raw, Mapping):
        raise DataQualityContractError("data_quality_contract_missing")
    if raw.get("contractVersion") != DATA_QUALITY_CONTRACT_VERSION:
        raise DataQualityContractError(
            f"data_quality_contract_version_unknown:{raw.get('contractVersion')!r}"
        )
    if raw.get("policyVersion") != DATA_QUALITY_POLICY_VERSION:
        raise DataQualityContractError(
            f"data_quality_policy_version_unknown:{raw.get('policyVersion')!r}"
        )
    _validate_policy_block(raw)
    fields = raw.get("fields")
    if not isinstance(fields, Mapping):
        raise DataQualityContractError("data_quality_fields_missing")
    expected_value_counts: dict[str, int] = {state: 0 for state in VALUE_STATES}
    expected_freshness_counts: dict[str, int] = {state: 0 for state in FRESHNESS_STATES}
    worst_severity: SeverityLevel = "ok"
    blocks_new_entry = False
    for name, field in fields.items():
        if not isinstance(field, Mapping):
            raise DataQualityContractError(f"data_quality_field_invalid:{name}")
        if "field" in field and field.get("field") != name:
            raise DataQualityContractError(f"data_quality_field_name_mismatch:{name}")
        value_state = field.get("valueState")
        freshness = field.get("freshness")
        if value_state not in VALUE_STATES:
            raise DataQualityContractError(f"data_quality_value_state_invalid:{name}")
        if freshness not in FRESHNESS_STATES:
            raise DataQualityContractError(f"data_quality_freshness_invalid:{name}")
        if field.get("severity") not in SEVERITY_LEVELS:
            raise DataQualityContractError(f"data_quality_severity_invalid:{name}")
        _validate_value_for_state(field.get("value", _UNSET), value_state)
        expected_severity, expected_blocks = _severity_and_blocking(
            value_state, freshness
        )
        if field.get("severity") != expected_severity:
            raise DataQualityContractError(f"data_quality_severity_mismatch:{name}")
        blocking = field.get("blocking")
        if not isinstance(blocking, Mapping):
            raise DataQualityContractError(f"data_quality_blocking_missing:{name}")
        if blocking.get("blocksNewEntry") is not expected_blocks:
            raise DataQualityContractError(
                f"data_quality_blocks_entry_mismatch:{name}"
            )
        if blocking.get("blocksProtectiveExit") is not False:
            raise DataQualityContractError(
                f"data_quality_blocks_protective_exit_forbidden:{name}"
            )
        if field.get("allowsProtectiveExit") is not True:
            raise DataQualityContractError(
                f"data_quality_allows_protective_exit_invalid:{name}"
            )
        expected_value_counts[str(value_state)] += 1
        expected_freshness_counts[str(freshness)] += 1
        if _SEVERITY_PRIORITY[str(expected_severity)] > _SEVERITY_PRIORITY[worst_severity]:
            worst_severity = expected_severity  # type: ignore[assignment]
        if expected_blocks:
            blocks_new_entry = True
    if not fields:
        worst_severity = "warning"
        blocks_new_entry = True
    summary = raw.get("summary")
    if not isinstance(summary, Mapping):
        raise DataQualityContractError("data_quality_summary_missing")
    if summary.get("fieldCount") != len(fields):
        raise DataQualityContractError("data_quality_summary_field_count_mismatch")
    if summary.get("valueStates") != expected_value_counts:
        raise DataQualityContractError("data_quality_summary_value_states_mismatch")
    if summary.get("freshnessStates") != expected_freshness_counts:
        raise DataQualityContractError("data_quality_summary_freshness_states_mismatch")
    if summary.get("severity") != worst_severity:
        raise DataQualityContractError("data_quality_summary_severity_mismatch")
    if summary.get("blocksNewEntry") is not blocks_new_entry:
        raise DataQualityContractError("data_quality_summary_blocks_entry_mismatch")
    if summary.get("blocksProtectiveExit") is not False:
        raise DataQualityContractError("data_quality_summary_blocks_protective_exit_forbidden")
    if summary.get("allowsProtectiveExit") is not True:
        raise DataQualityContractError("data_quality_summary_allows_protective_exit_invalid")
    expected_hash = quality_contract_hash(raw)
    if raw.get("contractHash") != expected_hash:
        raise DataQualityContractError("data_quality_contract_hash_mismatch")
    return dict(raw)


def build_missing_data_quality_contract(
    *,
    as_of: Any = None,
    source: str = "unspecified",
    reason: str = "decision_quality_missing",
    value_state: ValueState = "unknown",
    freshness: FreshnessState = "unknown",
) -> dict[str, Any]:
    """Contrato fail-closed explícito para decisiones sin contrato válido."""
    if value_state not in ("unknown", "not_evaluated", "unavailable", "null"):
        raise DataQualityContractError(
            f"data_quality_missing_state_invalid:{value_state}"
        )
    return build_data_quality_contract(
        {
            "marketData": {
                "value": None,
                "valueState": value_state,
                "freshness": freshness,
                "source": source,
                "version": DATA_QUALITY_CONTRACT_VERSION,
                "reason": reason,
            }
        },
        as_of=as_of or None,
        provenance={"source": source, "version": DATA_QUALITY_CONTRACT_VERSION},
    )


def freshness_label_to_state(label: Any) -> FreshnessState:
    """Mapea la etiqueta canónica del snapshot a estado de frescura explícito."""
    text = str(label or "").strip().lower()
    if text == "fresh":
        return "fresh"
    if text == "stale":
        return "stale"
    if text == "not_measured":
        return "not_measured"
    return "unknown"


def build_snapshot_data_quality(
    *,
    as_of: Any,
    data_freshness: Any,
    market_value: Any = _UNSET,
    fields: Mapping[str, Any] | None = None,
    policy: QualityPolicy | None = None,
) -> dict[str, Any]:
    """Contrato de calidad canónico para un ``AutoPortfolioSnapshot`` o decisión.

    Cuando no se aportan campos explícitos, publica la dimensión de frescura del
    snapshot como campo de calidad sin inventar un valor: un dato ausente queda
    ``null``, un valor ``0`` queda ``available`` con ``value: 0``.
    """
    resolved_policy = policy if policy is not None else DEFAULT_QUALITY_POLICY
    freshness_state = freshness_label_to_state(data_freshness)
    base_fields: dict[str, Any] = dict(fields or {})
    if "market_data" not in base_fields:
        if market_value is _UNSET:
            base_fields["market_data"] = {
                "value": None,
                "valueState": "null",
                "freshness": freshness_state,
                "source": "auto_portfolio_snapshot",
                "version": DATA_QUALITY_CONTRACT_VERSION,
                "reason": None if freshness_state == "fresh" else f"freshness:{data_freshness}",
            }
        else:
            base_fields["market_data"] = {
                "value": market_value,
                "freshness": freshness_state,
                "source": "auto_portfolio_snapshot",
                "version": DATA_QUALITY_CONTRACT_VERSION,
            }
    return build_data_quality_contract(
        base_fields,
        as_of=as_of,
        policy=resolved_policy,
        provenance={
            "source": "auto_portfolio_snapshot",
            "version": DATA_QUALITY_CONTRACT_VERSION,
        },
    )


__all__ = [
    "DATA_QUALITY_CONTRACT_VERSION",
    "DATA_QUALITY_POLICY_VERSION",
    "DEFAULT_QUALITY_POLICY",
    "FRESHNESS_STATES",
    "SEVERITY_LEVELS",
    "VALUE_STATES",
    "DataQualityContractError",
    "FreshnessState",
    "QualityPolicy",
    "SeverityLevel",
    "ValueState",
    "build_data_quality_contract",
    "build_missing_data_quality_contract",
    "build_quality_field",
    "build_snapshot_data_quality",
    "classify_freshness",
    "freshness_label_to_state",
    "infer_value_state",
    "quality_contract_hash",
    "validate_data_quality_contract",
]

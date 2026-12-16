"""Genera los vectores canónicos compartidos Python/TS del contrato de calidad (A-02/A-09).

Uso:
    uv run --no-sync python tests/fixtures/data-quality/generate_vectors.py

El JSON resultante es consumido por pytest y Vitest: contratos válidos (0, null,
vacío, desconocido, no evaluado, no disponible, obsoleto, Unicode y claves
desordenadas), contratos manipulados con error esperado, casos de frescura y el
DTO real del monitor (journal → decisión → DTO API).
"""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable

from bolsa_analytics.cognitive.data_quality_contract import (
    DataQualityContractError,
    build_data_quality_contract,
    build_missing_data_quality_contract,
    classify_freshness,
    quality_contract_hash,
    validate_data_quality_contract,
)

VECTORS_PATH = Path(__file__).with_name("vectors.json")
AS_OF = "2026-12-16T10:00:00+00:00"


def _reverse_keys(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _reverse_keys(item)
            for key, item in reversed(list(value.items()))
        }
    if isinstance(value, list):
        return [_reverse_keys(item) for item in value]
    return value


def _rehash(contract: dict[str, Any]) -> dict[str, Any]:
    contract["contractHash"] = quality_contract_hash(contract)
    return contract


def _tampered_case(
    name: str,
    base: dict[str, Any],
    mutate: Callable[[dict[str, Any]], None],
    *,
    rehash: bool = True,
) -> dict[str, Any]:
    work = copy.deepcopy(base)
    mutate(work)
    if rehash:
        _rehash(work)
    try:
        validate_data_quality_contract(work)
    except DataQualityContractError as exc:
        expected_error = str(exc)
    else:
        raise AssertionError(f"mutación no detectada: {name}")
    return {
        "name": name,
        "contract": work,
        "expectedError": expected_error,
    }


def _valid_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    all_states = build_data_quality_contract(
        {
            "zero": {"value": 0, "freshness": "fresh"},
            "null": {"value": None, "valueState": "null", "freshness": "fresh"},
            "emptyString": {
                "value": "",
                "valueState": "empty",
                "freshness": "fresh",
            },
            "emptyList": {
                "value": [],
                "valueState": "empty",
                "freshness": "not_measured",
            },
            "unknown": {
                "valueState": "unknown",
                "freshness": "unknown",
                "reason": "not_loaded",
            },
            "notEvaluated": {
                "valueState": "not_evaluated",
                "freshness": "not_measured",
            },
            "unavailable": {
                "valueState": "unavailable",
                "freshness": "stale",
                "reason": "source_down",
            },
            "stale": {"value": 12.5, "freshness": "stale"},
        },
        as_of=AS_OF,
        provenance={"source": "fixture-vector", "version": "v1"},
    )
    cases.append(
        {
            "name": "all-states-zero-null-empty-unknown-not-evaluated-unavailable-stale",
            "contract": all_states,
        }
    )

    cases.append(
        {
            "name": "unordered-keys",
            "contract": _reverse_keys(all_states),
        }
    )

    unicode_contract = build_data_quality_contract(
        {
            "señal_€": {
                "value": "Alcista — € 😀",
                "freshness": "fresh",
                "source": "fuente-ñandú",
                "version": "v1",
            },
            "café": {
                "value": "mañana",
                "freshness": "fresh",
                "source": "fuente-ñandú",
                "version": "v1",
            },
        },
        as_of=AS_OF,
        provenance={
            "source": "fuente-ñandú",
            "version": "v1",
            "nota": "áéíóú — 東京 😀",
        },
    )
    cases.append({"name": "unicode", "contract": unicode_contract})

    numeric_contract = build_data_quality_contract(
        {
            "intAsFloat": {"value": 300.0, "freshness": "fresh"},
            "fraction": {"value": 0.1, "freshness": "fresh"},
            "negative": {"value": -12.5, "freshness": "fresh"},
            "large": {"value": 1e20, "freshness": "fresh"},
            "tiny": {"value": 1e-7, "freshness": "fresh"},
        },
        as_of=AS_OF,
    )
    cases.append({"name": "numeric-canonicalization", "contract": numeric_contract})

    empty_contract = build_data_quality_contract({}, as_of=AS_OF)
    cases.append({"name": "empty-contract-fail-closed", "contract": empty_contract})

    return cases


def _freshness_cases() -> list[dict[str, Any]]:
    now = 1_000_000.0
    raw_cases = [
        {
            "name": "fresh-at-exact-threshold",
            "observedAt": now - 300,
            "now": now,
            "maxAgeSeconds": 300,
        },
        {
            "name": "stale-beyond-threshold",
            "observedAt": now - 300.0001,
            "now": now,
            "maxAgeSeconds": 300,
        },
        {
            "name": "not-measured-missing-observation",
            "observedAt": None,
            "now": now,
        },
        {
            "name": "unknown-invalid-observed",
            "observedAt": "not-a-date",
            "now": now,
            "dimension": "quote",
        },
        {
            "name": "unknown-now-invalid",
            "observedAt": now,
            "now": "not-a-date",
            "maxAgeSeconds": 300,
        },
        {
            "name": "unknown-in-future",
            "observedAt": now + 1,
            "now": now,
            "maxAgeSeconds": 300,
        },
        {
            "name": "not-measured-unknown-dimension",
            "observedAt": now,
            "now": now,
            "dimension": "unknown_dim",
        },
        {
            "name": "fresh-iso-with-z",
            "observedAt": "2026-12-16T10:00:00Z",
            "now": "2026-12-16T10:01:00Z",
            "dimension": "quote",
        },
    ]
    cases: list[dict[str, Any]] = []
    for raw in raw_cases:
        state, reason = classify_freshness(
            raw["observedAt"],
            now=raw["now"],
            max_age_seconds=raw.get("maxAgeSeconds"),
            dimension=raw.get("dimension"),
        )
        cases.append({**raw, "expectedState": state, "expectedReason": reason})
    return cases


def _tampered_cases() -> list[dict[str, Any]]:
    base = build_data_quality_contract(
        {
            "score": {"value": 0, "freshness": "fresh"},
            "quote": {"value": None, "valueState": "null", "freshness": "stale"},
        },
        as_of=AS_OF,
        provenance={"source": "tamper-base", "version": "v1"},
    )
    mutations: list[tuple[str, Callable[[dict[str, Any]], None], bool]] = [
        (
            "value-changed-without-rehash",
            lambda c: c["fields"]["score"].__setitem__("value", 1),
            False,
        ),
        (
            "severity-mismatch-rehashed",
            lambda c: c["fields"]["score"].__setitem__("severity", "critical"),
            True,
        ),
        (
            "blocks-new-entry-mismatch-rehashed",
            lambda c: c["fields"]["score"]["blocking"].__setitem__(
                "blocksNewEntry", True
            ),
            True,
        ),
        (
            "blocks-protective-exit-forbidden-rehashed",
            lambda c: c["fields"]["score"]["blocking"].__setitem__(
                "blocksProtectiveExit", True
            ),
            True,
        ),
        (
            "allows-protective-exit-invalid-rehashed",
            lambda c: c["fields"]["score"].__setitem__(
                "allowsProtectiveExit", False
            ),
            True,
        ),
        (
            "summary-value-states-mismatch-rehashed",
            lambda c: c["summary"]["valueStates"].__setitem__("available", 99),
            True,
        ),
        (
            "summary-freshness-states-mismatch-rehashed",
            lambda c: c["summary"]["freshnessStates"].__setitem__("fresh", 99),
            True,
        ),
        (
            "summary-field-count-mismatch-rehashed",
            lambda c: c["summary"].__setitem__("fieldCount", 99),
            True,
        ),
        (
            "summary-severity-mismatch-rehashed",
            lambda c: c["summary"].__setitem__("severity", "critical"),
            True,
        ),
        (
            "summary-blocks-entry-mismatch-rehashed",
            lambda c: c["summary"].__setitem__("blocksNewEntry", False),
            True,
        ),
        (
            "summary-blocks-protective-exit-forbidden-rehashed",
            lambda c: c["summary"].__setitem__("blocksProtectiveExit", True),
            True,
        ),
        (
            "summary-allows-protective-exit-invalid-rehashed",
            lambda c: c["summary"].__setitem__("allowsProtectiveExit", False),
            True,
        ),
        (
            "policy-negative-threshold-rehashed",
            lambda c: c["policy"]["thresholds"].__setitem__("market_data", -1),
            True,
        ),
        (
            "policy-version-mismatch-rehashed",
            lambda c: c["policy"].__setitem__("policyVersion", "other"),
            True,
        ),
        (
            "policy-extra-key-rehashed",
            lambda c: c["policy"].__setitem__("extra", True),
            True,
        ),
        (
            "policy-thresholds-extra-key-rehashed",
            lambda c: c["policy"]["thresholds"].__setitem__("extra", 1),
            True,
        ),
        (
            "zero-with-unknown-state-rehashed",
            lambda c: (
                c["fields"]["quote"].__setitem__("value", 0),
                c["fields"]["quote"].__setitem__("valueState", "unknown"),
            )
            and None,
            True,
        ),
        (
            "available-with-null-value-rehashed",
            lambda c: c["fields"]["score"].__setitem__("value", None),
            True,
        ),
        (
            "available-bool-value-rehashed",
            lambda c: c["fields"]["score"].__setitem__("value", True),
            True,
        ),
        (
            "field-name-mismatch-rehashed",
            lambda c: c["fields"]["score"].__setitem__("field", "other"),
            True,
        ),
        (
            "unknown-versions-rehashed",
            lambda c: c.__setitem__("contractVersion", "data-quality-contract-v999"),
            True,
        ),
        (
            "invalid-value-state-rehashed",
            lambda c: c["fields"]["score"].__setitem__("valueState", "invented"),
            True,
        ),
    ]
    return [
        _tampered_case(name, base, mutate, rehash=rehash)
        for name, mutate, rehash in mutations
    ]


def _build_pipeline_inline() -> dict[str, Any]:
    """Decisión/journal → read-model del monitor → DTO API (sin red ni BD)."""
    from bolsa_api.api.v1.routes.auto_operational_monitor import (  # noqa: PLC0415
        AutoMonitorCycleDecisionDto,
    )
    from bolsa_application.auto_operational_monitor import (  # noqa: PLC0415
        _cycle_decision,
    )

    quality = build_data_quality_contract(
        {
            "marketData": {
                "value": 0,
                "freshness": "fresh",
                "source": "journal-decision",
                "reason": None,
            },
            "quote": {
                "value": None,
                "valueState": "null",
                "freshness": "stale",
                "source": "journal-decision",
                "reason": "observation_missing",
            },
            "señal": {
                "value": "Alcista — €",
                "freshness": "fresh",
                "source": "journal-decision",
            },
        },
        as_of=AS_OF,
        provenance={"source": "journal-decision", "version": "v1"},
    )
    journal_entry = {
        "event_type": "auto_entry_decision",
        "decision_id": "dec-2026-12-16-AAPL",
        "created_at": AS_OF,
        "payload": {
            "approved": False,
            "action": "HOLD",
            "reasonCodes": ["stale_data"],
            "dataQuality": quality,
        },
    }
    decision = _cycle_decision([journal_entry])
    assert decision is not None
    dto = AutoMonitorCycleDecisionDto(**decision).model_dump(by_alias=True)
    return {
        "journalEntry": journal_entry,
        "decisionDto": dto,
        "contract": quality,
    }


def _missing_contract_cases() -> list[dict[str, Any]]:
    return [
        {
            "name": "auto-no-trade-panel-fallback",
            "input": {
                "source": "auto_no_trade_panel",
                "reason": "decision_quality_missing",
            },
            "contract": build_missing_data_quality_contract(
                source="auto_no_trade_panel",
                reason="decision_quality_missing",
            ),
        },
        {
            "name": "decision-explain-panel-fallback",
            "input": {
                "source": "decision_explain_panel",
                "reason": "decision_quality_missing",
            },
            "contract": build_missing_data_quality_contract(
                source="decision_explain_panel",
                reason="decision_quality_missing",
            ),
        },
        {
            "name": "not-evaluated-not-measured",
            "input": {
                "source": "ui_fixture",
                "reason": "manual_absence",
                "valueState": "not_evaluated",
                "freshness": "not_measured",
            },
            "contract": build_missing_data_quality_contract(
                source="ui_fixture",
                reason="manual_absence",
                value_state="not_evaluated",
                freshness="not_measured",
            ),
        },
    ]


def build_vectors() -> dict[str, Any]:
    return {
        "asOf": AS_OF,
        "validContracts": _valid_cases(),
        "missingContracts": _missing_contract_cases(),
        "tamperedContracts": _tampered_cases(),
        "freshnessCases": _freshness_cases(),
        "pipeline": _build_pipeline_inline(),
    }


def main() -> None:
    vectors = build_vectors()
    VECTORS_PATH.write_text(
        json.dumps(vectors, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"vectors escritos: {VECTORS_PATH} ({VECTORS_PATH.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

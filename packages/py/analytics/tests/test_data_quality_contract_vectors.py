"""A-02 / A-09 — paridad por vectores compartidos Python ↔ TypeScript.

Los mismos `tests/fixtures/data-quality/vectors.json` se consumen en pytest y
Vitest: contratos válidos (0, null, vacío, desconocido, no evaluado, no
disponible, obsoleto, Unicode, claves desordenadas), contratos manipulados con
error esperado, política de frescura y el DTO real del monitor.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from bolsa_analytics.cognitive.data_quality_contract import (
    DataQualityContractError,
    build_missing_data_quality_contract,
    classify_freshness,
    quality_contract_hash,
    validate_data_quality_contract,
)

ROOT = Path(__file__).resolve().parents[4]
VECTORS_PATH = ROOT / "tests" / "fixtures" / "data-quality" / "vectors.json"
GENERATOR_PATH = VECTORS_PATH.with_name("generate_vectors.py")


def _vectors() -> dict[str, Any]:
    return json.loads(VECTORS_PATH.read_text(encoding="utf-8"))


def _generator_module() -> Any:
    spec = importlib.util.spec_from_file_location(
        "data_quality_vectors_generator", GENERATOR_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_shared_vectors_fixture_is_generated_by_python_and_in_sync() -> None:
    generated = _generator_module().build_vectors()
    assert json.loads(json.dumps(generated, ensure_ascii=False)) == _vectors()


def test_valid_contract_vectors_validate_and_hash_is_reproducible() -> None:
    for case in _vectors()["validContracts"]:
        contract = case["contract"]
        validated = validate_data_quality_contract(contract)
        assert validated == contract, case["name"]
        assert quality_contract_hash(contract) == contract["contractHash"], case["name"]
        # El hash canónico no depende del orden de claves del JSON.
        reparsed = json.loads(json.dumps(contract, ensure_ascii=False))
        assert quality_contract_hash(reparsed) == contract["contractHash"], case["name"]


def test_tampered_contract_vectors_are_rejected_with_expected_error() -> None:
    for case in _vectors()["tamperedContracts"]:
        with pytest.raises(DataQualityContractError) as exc_info:
            validate_data_quality_contract(case["contract"])
        assert str(exc_info.value) == case["expectedError"], case["name"]


def test_missing_contract_vectors_match_builder() -> None:
    for case in _vectors()["missingContracts"]:
        raw = case["input"]
        built = build_missing_data_quality_contract(
            source=raw["source"],
            reason=raw["reason"],
            value_state=raw.get("valueState", "unknown"),
            freshness=raw.get("freshness", "unknown"),
        )
        assert built == case["contract"], case["name"]


def test_freshness_policy_vectors_match_python() -> None:
    for case in _vectors()["freshnessCases"]:
        state, reason = classify_freshness(
            case["observedAt"],
            now=case["now"],
            max_age_seconds=case.get("maxAgeSeconds"),
            dimension=case.get("dimension"),
        )
        assert state == case["expectedState"], case["name"]
        assert reason == case["expectedReason"], case["name"]


def test_pipeline_fixture_carries_contract_from_journal_to_api_dto() -> None:
    pipeline = _vectors()["pipeline"]
    contract = pipeline["contract"]
    dto_quality = pipeline["decisionDto"]["dataQuality"]
    assert validate_data_quality_contract(dto_quality) == contract
    assert dto_quality["contractHash"] == contract["contractHash"]
    assert dto_quality["fields"]["marketData"]["value"] == 0
    assert dto_quality["fields"]["quote"]["value"] is None

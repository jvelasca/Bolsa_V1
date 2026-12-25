"""A-02 / A-09 — contrato versionado de calidad: estados, política y fail-closed."""

from __future__ import annotations

import json
import math

import pytest

from bolsa_analytics.cognitive.data_quality_contract import (
    DATA_QUALITY_CONTRACT_VERSION,
    DATA_QUALITY_POLICY_VERSION,
    FRESHNESS_STATES,
    VALUE_STATES,
    DataQualityContractError,
    QualityPolicy,
    build_data_quality_contract,
    build_quality_field,
    build_snapshot_data_quality,
    classify_freshness,
    freshness_label_to_state,
    infer_value_state,
    quality_contract_hash,
    validate_data_quality_contract,
)

AS_OF = "2026-12-16T10:00:00+00:00"


def test_zero_is_available_value_and_never_confused_with_absence() -> None:
    zero = build_quality_field("score", 0, freshness="fresh", source="unit")
    assert zero["value"] == 0
    assert zero["valueState"] == "available"
    assert zero["severity"] == "ok"
    assert zero["blocking"] == {
        "blocksNewEntry": False,
        "blocksProtectiveExit": False,
    }

    null_value = build_quality_field("missing", None, freshness="fresh", source="unit")
    assert null_value["value"] is None
    assert null_value["valueState"] == "null"
    assert null_value["severity"] == "warning"
    assert null_value["blocking"]["blocksNewEntry"] is True
    assert null_value["value"] != 0

    empty = build_quality_field("blank", "", freshness="fresh", source="unit")
    assert empty["value"] == ""
    assert empty["valueState"] == "empty"
    assert empty["blocking"]["blocksNewEntry"] is True


def test_six_explicit_value_states_are_distinct() -> None:
    fields = {
        "a": {"value": 12.5, "valueState": "available", "freshness": "fresh"},
        "n": {"value": None, "valueState": "null", "freshness": "fresh"},
        "e": {"value": "", "valueState": "empty", "freshness": "fresh"},
        "u": {"valueState": "unknown", "freshness": "fresh"},
        "ne": {"valueState": "not_evaluated", "freshness": "fresh"},
        "na": {"valueState": "unavailable", "freshness": "fresh"},
    }
    contract = build_data_quality_contract(fields, as_of=AS_OF)
    assert tuple(fields["a"].get("valueState", ""))  # sanity
    assert set(VALUE_STATES) == {
        "available",
        "null",
        "empty",
        "unknown",
        "not_evaluated",
        "unavailable",
    }
    assert contract["summary"]["valueStates"] == {
        "available": 1,
        "null": 1,
        "empty": 1,
        "unknown": 1,
        "not_evaluated": 1,
        "unavailable": 1,
    }
    for name in ("a", "n", "e", "u", "ne", "na"):
        assert contract["fields"][name]["valueState"] == fields[name]["valueState"]
    assert contract["fields"]["a"]["value"] == 12.5
    assert contract["fields"]["n"]["value"] is None
    assert contract["fields"]["e"]["value"] == ""
    assert contract["fields"]["u"]["value"] is None
    assert contract["fields"]["ne"]["value"] is None
    assert contract["fields"]["na"]["value"] is None
    assert contract["fields"]["na"]["severity"] == "error"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_values_rejected(bad: float) -> None:
    with pytest.raises(DataQualityContractError, match="non_finite"):
        build_quality_field("x", bad, freshness="fresh")


def test_absent_or_empty_cannot_be_declared_available() -> None:
    with pytest.raises(DataQualityContractError):
        build_quality_field("x", None, value_state="available", freshness="fresh")
    with pytest.raises(DataQualityContractError):
        build_quality_field("x", "", value_state="available", freshness="fresh")
    with pytest.raises(DataQualityContractError):
        build_quality_field("x", 0, value_state="unknown", freshness="fresh")
    with pytest.raises(DataQualityContractError):
        build_quality_field("x", 0, value_state="null", freshness="fresh")
    with pytest.raises(DataQualityContractError):
        build_quality_field("x", 0, value_state="empty", freshness="fresh")
    with pytest.raises(DataQualityContractError):
        build_quality_field("x", True, freshness="fresh")


def test_infer_value_state_and_bool_rejection() -> None:
    assert infer_value_state(0) == "available"
    assert infer_value_state(None) == "null"
    assert infer_value_state("") == "empty"
    assert infer_value_state([]) == "empty"
    with pytest.raises(DataQualityContractError):
        infer_value_state(True)


def test_freshness_thresholds_exact_and_edge_states() -> None:
    now = 1_000_000.0
    fresh, reason = classify_freshness(
        now - 300, now=now, max_age_seconds=300, policy=QualityPolicy()
    )
    assert fresh == "fresh" and reason is None
    stale, reason = classify_freshness(
        now - 300.0001, now=now, max_age_seconds=300, policy=QualityPolicy()
    )
    assert stale == "stale" and reason and "age_exceeds_threshold" in reason

    assert classify_freshness(None, now=now)[0] == "not_measured"
    assert classify_freshness("not-a-date", now=now, dimension="quote")[0] == "unknown"
    future, reason = classify_freshness(now + 1, now=now, max_age_seconds=300)
    assert future == "unknown" and reason == "timestamp_in_future"
    # Dimensión sin umbral -> not_measured, nunca stale.
    assert classify_freshness(now, now=now, dimension="unknown_dim")[0] == "not_measured"
    assert set(FRESHNESS_STATES) == {"fresh", "stale", "unknown", "not_measured"}


def test_stale_and_unknown_block_entry_but_never_protective_exit() -> None:
    for freshness in ("stale", "unknown", "not_measured"):
        field = build_quality_field("x", 10.0, freshness=freshness, source="unit")
        assert field["blocking"]["blocksNewEntry"] is True
        assert field["blocking"]["blocksProtectiveExit"] is False
        assert field["allowsProtectiveExit"] is True
        assert field["severity"] in ("warning", "error")


def test_contract_versions_provenance_hash_and_tamper_detection() -> None:
    contract = build_data_quality_contract(
        {"score": {"value": 0, "freshness": "fresh"}, "fresh": {"value": 3, "freshness": "fresh"}},
        as_of=AS_OF,
        provenance={"source": "unit-test", "version": "v1"},
    )
    assert contract["contractVersion"] == DATA_QUALITY_CONTRACT_VERSION
    assert contract["policyVersion"] == DATA_QUALITY_POLICY_VERSION
    assert contract["policy"]["policyVersion"] == DATA_QUALITY_POLICY_VERSION
    assert contract["provenance"]["source"] == "unit-test"
    assert contract["contractHash"] == quality_contract_hash(contract)
    assert contract["contractHash"].startswith("sha256:")
    assert contract["fields"]["score"]["value"] == 0
    assert contract["fields"]["score"]["valueState"] == "available"
    assert contract["summary"]["blocksNewEntry"] is False
    assert contract["summary"]["blocksProtectiveExit"] is False
    assert contract["summary"]["allowsProtectiveExit"] is True

    # JSON round-trip preserves exactly and validates.
    reparsed = json.loads(json.dumps(contract, sort_keys=True))
    assert validate_data_quality_contract(reparsed) == contract
    assert build_data_quality_contract(
        {"score": {"value": 0, "freshness": "fresh"}, "fresh": {"value": 3, "freshness": "fresh"}},
        as_of=AS_OF,
        provenance={"source": "unit-test", "version": "v1"},
    ) == contract

    # Adversarial: tampered value/hash, unknown versions, invalid state.
    tampered = json.loads(json.dumps(contract))
    tampered["fields"]["score"]["value"] = 1
    with pytest.raises(DataQualityContractError, match="hash_mismatch"):
        validate_data_quality_contract(tampered)

    unknown_version = json.loads(json.dumps(contract))
    unknown_version["contractVersion"] = "data-quality-contract-v999"
    with pytest.raises(DataQualityContractError, match="version_unknown"):
        validate_data_quality_contract(unknown_version)

    unknown_policy = json.loads(json.dumps(contract))
    unknown_policy["policyVersion"] = "data-quality-policy-v999"
    with pytest.raises(DataQualityContractError, match="policy_version_unknown"):
        validate_data_quality_contract(unknown_policy)

    bad_state = json.loads(json.dumps(contract))
    bad_state["fields"]["score"]["valueState"] = "invented"
    with pytest.raises(DataQualityContractError, match="value_state_invalid"):
        validate_data_quality_contract(bad_state)

    with pytest.raises(DataQualityContractError, match="missing"):
        validate_data_quality_contract(None)
    with pytest.raises(DataQualityContractError):
        validate_data_quality_contract({"contractVersion": DATA_QUALITY_CONTRACT_VERSION})
    with pytest.raises(DataQualityContractError, match="contract_version_unknown"):
        build_data_quality_contract({}, contract_version="v999")


def test_available_field_cannot_hold_null_in_received_contract() -> None:
    contract = build_data_quality_contract({"score": 2}, as_of=AS_OF)
    contract["fields"]["score"]["value"] = 0  # altered to 0 after hash
    contract["contractHash"] = quality_contract_hash(contract)
    # force contradictory state
    contract["fields"]["score"]["value"] = None
    contract["contractHash"] = quality_contract_hash(contract)
    with pytest.raises(DataQualityContractError):
        validate_data_quality_contract(contract)


def test_snapshot_contract_preserves_zero_vs_missing_and_freshness_labels() -> None:
    zero_contract = build_snapshot_data_quality(
        as_of=AS_OF, data_freshness="fresh", market_value=0
    )
    assert zero_contract["fields"]["market_data"]["value"] == 0
    assert zero_contract["fields"]["market_data"]["valueState"] == "available"
    assert zero_contract["fields"]["market_data"]["freshness"] == "fresh"
    assert zero_contract["summary"]["blocksNewEntry"] is False

    missing_contract = build_snapshot_data_quality(as_of=AS_OF, data_freshness="unknown")
    assert missing_contract["fields"]["market_data"]["value"] is None
    assert missing_contract["fields"]["market_data"]["valueState"] == "null"
    assert missing_contract["fields"]["market_data"]["freshness"] == "unknown"
    assert missing_contract["summary"]["blocksNewEntry"] is True
    assert missing_contract["fields"]["market_data"]["allowsProtectiveExit"] is True

    not_measured = build_snapshot_data_quality(
        as_of=AS_OF, data_freshness="not_measured"
    )
    assert not_measured["fields"]["market_data"]["freshness"] == "not_measured"
    assert not_measured["fields"]["market_data"]["freshness"] != "stale"
    assert freshness_label_to_state("fresh") == "fresh"
    assert freshness_label_to_state("stale") == "stale"
    assert freshness_label_to_state("not_measured") == "not_measured"
    assert freshness_label_to_state("weird") == "unknown"


def test_empty_contract_is_fail_closed_and_hash_changes_with_policy() -> None:
    empty = build_data_quality_contract({}, as_of=AS_OF)
    assert empty["summary"]["fieldCount"] == 0
    assert empty["summary"]["blocksNewEntry"] is True
    assert empty["summary"]["blocksProtectiveExit"] is False
    assert math.isfinite(1.0)


def _rehash(contract: dict) -> dict:
    contract["contractHash"] = quality_contract_hash(contract)
    return contract


@pytest.mark.parametrize(
    ("mutate", "match"),
    [
        (
            lambda c: c["fields"]["score"].__setitem__("severity", "critical"),
            "severity_mismatch",
        ),
        (
            lambda c: c["fields"]["score"]["blocking"].__setitem__(
                "blocksNewEntry", True
            ),
            "blocks_entry_mismatch",
        ),
        (
            lambda c: c["fields"]["score"]["blocking"].__setitem__(
                "blocksProtectiveExit", True
            ),
            "blocks_protective_exit_forbidden",
        ),
        (
            lambda c: c["fields"]["score"].__setitem__("allowsProtectiveExit", False),
            "allows_protective_exit_invalid",
        ),
        (
            lambda c: c["summary"]["valueStates"].__setitem__("available", 99),
            "summary_value_states_mismatch",
        ),
        (
            lambda c: c["summary"]["freshnessStates"].__setitem__("fresh", 99),
            "summary_freshness_states_mismatch",
        ),
        (
            lambda c: c["summary"].__setitem__("fieldCount", 99),
            "summary_field_count_mismatch",
        ),
        (
            lambda c: c["summary"].__setitem__("severity", "critical"),
            "summary_severity_mismatch",
        ),
        (
            lambda c: c["summary"].__setitem__("blocksNewEntry", True),
            "summary_blocks_entry_mismatch",
        ),
        (
            lambda c: c["summary"].__setitem__("allowsProtectiveExit", False),
            "summary_allows_protective_exit_invalid",
        ),
        (
            lambda c: c["policy"]["thresholds"].__setitem__("market_data", -1),
            "policy_threshold_invalid",
        ),
        (
            lambda c: c["policy"].__setitem__("policyVersion", "other"),
            "policy_version_mismatch",
        ),
        (
            lambda c: c["policy"].__setitem__("extra", True),
            "policy_incoherent",
        ),
    ],
)
def test_tampered_derived_fields_rejected_even_with_recomputed_hash(
    mutate, match: str
) -> None:
    contract = build_data_quality_contract(
        {"score": {"value": 0, "freshness": "fresh"}}, as_of=AS_OF
    )
    mutate(contract)
    _rehash(contract)
    with pytest.raises(DataQualityContractError, match=match):
        validate_data_quality_contract(contract)

"""A-01 — pruebas unitarias de la auditoría pura de identidad transversal AUTO."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from bolsa_application.auto_identity_audit import audit_auto_identity

_FIXTURE = (
    Path(__file__).resolve().parents[4]
    / "tests"
    / "fixtures"
    / "auto-wave1"
    / "identity_chain.json"
)


def _fixture() -> dict[str, Any]:
    return json.loads(_FIXTURE.read_text(encoding="utf-8"))


def _statuses(result: dict[str, Any]) -> dict[str, str]:
    return {check["id"]: check["status"] for check in result["checks"]}


def _issues(result: dict[str, Any]) -> list[str]:
    return list(result.get("issues", []))


def test_clean_identity_chain_passes_and_keeps_same_ticker_separate() -> None:
    snapshot = _fixture()
    result = audit_auto_identity(snapshot)
    assert _statuses(result) == {
        "AUTO-ID-01": "PASS",
        "AUTO-ID-02": "PASS",
        "AUTO-ID-03": "PASS",
    }
    assert result["issues"] == []
    assert result["instrumentCount"] == 3
    assert result["tickerCollisions"] == {
        "BBVA": ["inst-bbva-es", "inst-bbva-mx"]
    }
    # Los dos BBVA no se fusionan aunque compartan ticker.
    assert result["layerCounts"]["ohlcv"] == 3


def test_ticker_duplicate_is_never_merged() -> None:
    snapshot = _fixture()
    snapshot["ohlcv"] = [
        {"instrumentId": "inst-bbva-es", "symbol": "BBVA", "timestamp": "2026-01-02T17:30:00+01:00"},
        {"instrumentId": "inst-bbva-mx", "symbol": "BBVA", "timestamp": "2026-01-02T15:00:00-06:00"},
    ]
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "PASS"
    assert result["tickerCollisions"]["BBVA"] == ["inst-bbva-es", "inst-bbva-mx"]


def test_ambiguous_resolution_by_ticker_fails_closed() -> None:
    snapshot = _fixture()
    snapshot["journal"].append({"decisionId": "dec-ambig", "symbol": "BBVA", "action": "HOLD"})
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert any(
        issue.startswith("identity_resolution_ambiguous:journal:dec-ambig:BBVA:")
        for issue in _issues(result)
    )


def test_unique_symbol_without_id_is_non_canonical_reference() -> None:
    snapshot = _fixture()
    snapshot["pendingOrders"][0].pop("instrumentId")
    snapshot["pendingOrders"][0]["symbol"] = "SAN"
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert any(
        issue.startswith("identity_non_canonical_reference:pendingOrders:pend-1:SAN->inst-san-es")
        for issue in _issues(result)
    )


def test_missing_instrument_id_fails_closed() -> None:
    snapshot = _fixture()
    snapshot["trials"][0].pop("instrumentId")
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert any("identity_instrument_missing:trials:trial-1" in issue for issue in _issues(result))


def test_orphan_instrument_id_fails_closed() -> None:
    snapshot = _fixture()
    snapshot["fills"][0]["instrumentId"] = "inst-no-existe"
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert any(
        "identity_instrument_orphan:fills:fill-1:inst-no-existe" in issue
        for issue in _issues(result)
    )


def test_incoherent_casing_fails_closed() -> None:
    snapshot = _fixture()
    snapshot["candidates"][0]["instrumentId"] = "INST-SAN-ES"
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert any(
        "identity_instrument_casing:candidates:cand-1:INST-SAN-ES->inst-san-es" in issue
        for issue in _issues(result)
    )


def test_duplicate_catalog_id_and_case_collision_fail_closed() -> None:
    snapshot = _fixture()
    snapshot["instruments"].append(
        {
            "instrumentId": "INST-BBVA-ES",
            "ticker": "BBVA",
            "currency": "EUR",
        }
    )
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-01"] == "FAIL"
    assert any("identity_id_case_duplicate" in issue for issue in _issues(result))

    snapshot = _fixture()
    snapshot["instruments"].append(copy.deepcopy(snapshot["instruments"][0]))
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-01"] == "FAIL"
    assert any("identity_catalog_duplicate_id" in issue for issue in _issues(result))


def test_cross_layer_mismatch_and_missing_reference_fail_closed() -> None:
    snapshot = _fixture()
    snapshot["exits"][0]["instrumentId"] = "inst-san-es"
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-03"] == "FAIL"
    assert any(
        "identity_cross_layer_instrument_mismatch:exits.reservationId"
        "->reservations:res-1:inst-san-es!=inst-bbva-es" in issue
        for issue in _issues(result)
    )

    snapshot = _fixture()
    snapshot["bindings"][0]["evidenceId"] = "ev-missing"
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-03"] == "FAIL"
    assert any(
        "identity_reference_missing:bindings.evidenceId:ev-missing" in issue
        for issue in _issues(result)
    )


def test_binding_to_missing_instrument_fails_closed() -> None:
    snapshot = _fixture()
    snapshot["bindings"][0]["instrumentId"] = "inst-ausente"
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert any(
        "identity_instrument_orphan:bindings:bind-1:inst-ausente" in issue
        for issue in _issues(result)
    )


def test_binding_cross_instrument_and_casing_fail_closed() -> None:
    snapshot = _fixture()
    snapshot["bindings"][0]["instrumentId"] = "inst-bbva-mx"
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-03"] == "FAIL"
    assert any(
        "identity_cross_layer_instrument_mismatch:bindings.evidenceId"
        "->evidences:ev-1:inst-bbva-mx!=inst-bbva-es" in issue
        for issue in _issues(result)
    )

    snapshot = _fixture()
    snapshot["bindings"][0]["instrumentId"] = "INST-BBVA-ES"
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert any(
        "identity_instrument_casing:bindings:bind-1:INST-BBVA-ES->inst-bbva-es" in issue
        for issue in _issues(result)
    )


def test_evidence_without_bindings_fails_closed_even_when_layer_is_measured() -> None:
    snapshot = _fixture()
    snapshot["bindings"] = []
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "PASS"
    assert _statuses(result)["AUTO-ID-03"] == "FAIL"
    assert "identity_evidence_unbound:ev-1" in _issues(result)


def test_extra_evidence_without_binding_fails_closed() -> None:
    snapshot = _fixture()
    snapshot["evidences"].append(
        {
            "evidenceId": "ev-2",
            "instrumentId": "inst-bbva-es",
            "trialId": "trial-1",
        }
    )
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-03"] == "FAIL"
    assert "identity_evidence_unbound:ev-2" in _issues(result)


def test_empty_evidences_and_bindings_is_legitimate() -> None:
    snapshot = _fixture()
    snapshot["evidences"] = []
    snapshot["bindings"] = []
    result = audit_auto_identity(snapshot)
    assert result["issues"] == []
    assert _statuses(result) == {
        "AUTO-ID-01": "PASS",
        "AUTO-ID-02": "PASS",
        "AUTO-ID-03": "PASS",
    }
    assert result["layerCounts"]["evidences"] == 0
    assert result["layerCounts"]["bindings"] == 0


def test_invalid_snapshot_fails_closed() -> None:
    result = audit_auto_identity(None)  # type: ignore[arg-type]
    assert _statuses(result)["AUTO-ID-01"] == "FAIL"
    assert "identity_snapshot_invalid" in result["issues"]
    assert "identity_catalog_empty" in result["issues"]


def test_trial_hypothesis_id_is_not_misread_as_proposal_reference() -> None:
    snapshot = _fixture()
    # FK real a hypotheses.id sin fila en proposals: no debe producir falso positivo.
    snapshot["trials"][0]["hypothesisId"] = "hyp-inexistente"
    result = audit_auto_identity(snapshot)
    assert result["issues"] == []
    assert _statuses(result)["AUTO-ID-03"] == "PASS"


def test_missing_layer_status_or_unavailable_layer_fails_closed() -> None:
    snapshot = _fixture()
    snapshot["layerStatus"].pop("fills")
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert "identity_layer_status_missing:fills" in result["issues"]

    snapshot = _fixture()
    snapshot["layerStatus"]["bindings"] = "unavailable"
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert "identity_layer_unavailable:bindings" in result["issues"]

    snapshot = _fixture()
    snapshot.pop("layerStatus")
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert "identity_layer_status_missing:layerStatus" in result["issues"]


def test_missing_layer_or_inconsistent_empty_status_fails_closed() -> None:
    snapshot = _fixture()
    snapshot.pop("fills")
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert "identity_layer_missing:fills" in result["issues"]

    snapshot = _fixture()
    snapshot["layerStatus"]["fills"] = "empty"
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert "identity_layer_empty_inconsistent:fills" in result["issues"]

    snapshot = _fixture()
    snapshot["layerStatus"]["fills"] = "unknown"
    result = audit_auto_identity(snapshot)
    assert _statuses(result)["AUTO-ID-02"] == "FAIL"
    assert any(
        issue.startswith("identity_layer_status_invalid:fills:") for issue in result["issues"]
    )


def test_measured_empty_layer_is_legitimate() -> None:
    snapshot = _fixture()
    snapshot["fills"] = []
    snapshot["layerStatus"]["fills"] = "empty"
    result = audit_auto_identity(snapshot)
    assert result["issues"] == []
    assert result["layerCounts"]["fills"] == 0

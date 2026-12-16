"""Gate 0 — contrato común de informes de auditoría DÍA-D (Sim Walk)."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any, cast

import pytest

from bolsa_application.dia_d_sim_audit import (
    AUDIT_SCHEMA_VERSION,
    aggregate_status,
    build_audit_report,
    exit_code_for,
    make_check,
    normalize_status,
    serialize_audit_report,
)
from bolsa_application.dia_d_sim_causality_audit import (
    append_future_bars,
    build_db_causality_report,
    build_pack_causality_report,
    mutate_bars_after_day,
    static_causality_checks,
)
from bolsa_application.dia_d_sim_identity_audit import (
    audit_identity,
    collect_run_symbols,
)
from bolsa_application.dia_d_sim_pit_audit import build_pit_integrity_report
from bolsa_application.dia_d_sim_pit_preflight import PitPreflightInstrument


def test_schema_version_is_stable() -> None:
    assert AUDIT_SCHEMA_VERSION == "dia-d-sim-audit-v1"


def test_aggregate_status_priority_order() -> None:
    assert aggregate_status(["PASS", "PASS"]) == "PASS"
    assert aggregate_status(["PASS", "NOT_RUN"]) == "NOT_RUN"
    assert aggregate_status(["NOT_RUN", "INCONCLUSIVE", "PASS"]) == "INCONCLUSIVE"
    assert aggregate_status(["PASS", "INCONCLUSIVE", "FAIL", "NOT_RUN"]) == "FAIL"
    assert aggregate_status(["PASS", "FAIL", "FAIL"]) == "FAIL"


def test_aggregate_status_empty_is_not_run() -> None:
    assert aggregate_status([]) == "NOT_RUN"


def test_normalize_status_rejects_unknown() -> None:
    assert normalize_status("pass") == "PASS"
    with pytest.raises(ValueError, match="audit_status_invalid"):
        normalize_status("OK")


def test_make_check_requires_id_and_valid_status() -> None:
    check = make_check(
        "G0-X-01",
        "PASS",
        expected="a",
        observed="a",
        evidence={"z": 1, "a": [date(2026, 1, 2), datetime(2026, 1, 2, 10, 0, 0)]},
    )
    assert check["id"] == "G0-X-01"
    assert check["status"] == "PASS"
    assert check["reason"] is None
    assert check["evidence"] == {
        "a": ["2026-01-02", "2026-01-02T10:00:00"],
        "z": 1,
    }
    with pytest.raises(ValueError, match="audit_check_id_required"):
        make_check("", "PASS", expected="a", observed="a")
    with pytest.raises(ValueError, match="audit_status_invalid"):
        make_check("id", "MAYBE", expected="a", observed="a")


def test_build_report_structure_and_defaults() -> None:
    report = build_audit_report(
        audit="pit-integrity",
        checks=[
            make_check("G0-PIT-03", "PASS", expected="ok", observed="ok"),
        ],
        run_id="run-1",
        code={"sha": "abc", "dirty": False},
        inputs={"t0": "2026-01-20", "universe": ["OR"]},
    )
    assert report["schemaVersion"] == AUDIT_SCHEMA_VERSION
    assert report["audit"] == "pit-integrity"
    assert report["runId"] == "run-1"
    assert report["code"] == {"dirty": False, "packageVersion": None, "sha": "abc"}
    assert report["inputs"]["t0"] == "2026-01-20"
    assert report["inputs"]["universe"] == ["OR"]
    assert report["inputs"]["inputHash"] is None
    assert set(report["frozen"]) == {
        "mode",
        "strategyIdentity",
        "policyIdentity",
        "bindingContextDigest",
    }
    assert set(report["pit"]) == {
        "barsSource",
        "sectorSources",
        "liquidity",
        "currency",
        "gaps",
    }
    assert report["issues"] == []
    assert report["notMeasured"] == []
    assert report["overall"] == "PASS"


def test_build_report_degrades_pass_with_not_measured() -> None:
    report = build_audit_report(
        audit="causality",
        checks=[make_check("G0-CAUS-01", "PASS", expected="ok", observed="ok")],
        not_measured=["engine-invariance"],
    )
    assert report["overall"] == "INCONCLUSIVE"
    assert report["notMeasured"] == ["engine-invariance"]


def test_build_report_empty_checks_is_not_run() -> None:
    report = build_audit_report(audit="identity", checks=[])
    assert report["overall"] == "NOT_RUN"


def test_build_report_issue_with_status_participates() -> None:
    report = build_audit_report(
        audit="identity",
        checks=[make_check("G0-PIT-10", "PASS", expected="ok", observed="ok")],
        issues=[{"status": "FAIL", "message": "ticker duplicado"}],
    )
    assert report["overall"] == "FAIL"
    assert report["issues"] == [{"message": "ticker duplicado", "status": "FAIL"}]


def test_build_report_rejects_duplicate_check_ids() -> None:
    with pytest.raises(ValueError, match="audit_check_duplicate"):
        build_audit_report(
            audit="pit",
            checks=[
                make_check("G0-PIT-02", "PASS", expected="a", observed="a"),
                make_check("G0-PIT-02", "FAIL", expected="a", observed="b"),
            ],
        )


def test_exit_code_only_zero_for_pass() -> None:
    assert exit_code_for("PASS") == 0
    assert exit_code_for("FAIL") == 2
    assert exit_code_for("INCONCLUSIVE") == 2
    assert exit_code_for("NOT_RUN") == 2
    with pytest.raises(ValueError, match="audit_status_invalid"):
        exit_code_for("UNKNOWN")


def test_serialize_is_deterministic_and_sorted() -> None:
    report_a = build_audit_report(
        audit="pit",
        checks=[
            make_check(
                "B",
                "PASS",
                expected="x",
                observed="x",
                evidence={"b": 2, "a": 1},
            ),
            make_check("A", "PASS", expected="x", observed="x"),
        ],
        inputs={"universe": ["OR", "SAN.MC"], "t0": "2026-01-20"},
    )
    report_b = build_audit_report(
        audit="pit",
        checks=[
            make_check("A", "PASS", expected="x", observed="x"),
            make_check(
                "B",
                "PASS",
                expected="x",
                observed="x",
                evidence={"a": 1, "b": 2},
            ),
        ],
        inputs={"t0": "2026-01-20", "universe": ["OR", "SAN.MC"]},
    )
    text_a = serialize_audit_report(report_a)
    text_b = serialize_audit_report(report_b)
    assert text_a == text_b
    assert text_a.endswith("\n")
    parsed = json.loads(text_a)
    assert list(parsed.keys()) == sorted(parsed.keys())
    assert parsed["checks"][0]["id"] == "A"
    assert parsed["checks"][1]["id"] == "B"
    assert parsed["checks"][1]["evidence"] == {"a": 1, "b": 2}


# ---------------------------------------------------------------------------
# Gate 0 — lógica pura de auditorías PIT, identidad y causalidad
# ---------------------------------------------------------------------------

_T0 = "2026-01-20"
_OR_ID = "02f4563312794f9a813d60f1a"
_SAN_ID = "03a4573312794f9a813d60f1b"


def _check_by_id(report: dict[str, Any], check_id: str) -> dict[str, Any]:
    for check in report["checks"]:
        if check["id"] == check_id:
            return cast(dict[str, Any], check)
    raise AssertionError(f"check no encontrado: {check_id}")


def _pit_bars(
    count: int = 20,
    *,
    end: date = date(2026, 1, 20),
    price: float = 10.0,
) -> list[dict[str, Any]]:
    start = end - timedelta(days=count - 1)
    rows: list[dict[str, Any]] = []
    for index in range(count):
        day = (start + timedelta(days=index)).isoformat()
        rows.append(
            {
                "timestamp": f"{day}T00:00:00Z",
                "open": price,
                "high": price,
                "low": price,
                "close": price,
                "volume": 100.0,
            }
        )
    return rows


def _sector_row(
    *,
    instrument_id: str = _OR_ID,
    as_of: str = "2025-12-31",
    sector: str = "consumer cyclical",
    source: str = "external_sector_history",
    reference: str = "export:2025:OR:row=17",
    version: str = "2025.1",
    retrieved_at: str = "2026-01-02T10:00:00+00:00",
) -> dict[str, Any]:
    return {
        "instrumentId": instrument_id,
        "asOf": as_of,
        "sector": sector,
        "source": source,
        "sourceReference": reference,
        "sourceVersion": version,
        "retrievedAt": retrieved_at,
    }


def _pit_instrument(
    *,
    key: str = "OR",
    instrument_id: str = _OR_ID,
    symbol: str = "OR",
    currency: str | None = "EUR",
) -> PitPreflightInstrument:
    return PitPreflightInstrument(
        key=key,
        instrument_id=instrument_id,
        symbol=symbol,
        currency=currency,
    )


def _pit_report(**overrides: Any) -> dict[str, Any]:
    row = _sector_row()
    history = overrides.pop("observation_history", [row])
    observations_as_of = overrides.pop(
        "observations_as_of",
        {
            _OR_ID: {
                "sector": row["sector"],
                "asOf": row["asOf"],
                "source": row["source"],
                "sourceReference": row["sourceReference"],
                "sourceVersion": row["sourceVersion"],
                "retrievedAt": row["retrievedAt"],
            }
        },
    )
    defaults: dict[str, Any] = {
        "t0": _T0,
        "instruments": [_pit_instrument()],
        "observations_as_of": observations_as_of,
        "observation_history": history,
        "bars_by_symbol": {"OR": _pit_bars()},
        "future_bars_by_symbol": {"OR": []},
    }
    defaults.update(overrides)
    return build_pit_integrity_report(**defaults)


def test_pit_audit_passes_with_future_rows_ignored() -> None:
    history = [
        _sector_row(as_of="2025-06-30", sector="old sector"),
        _sector_row(as_of="2025-12-31", sector="consumer cyclical"),
        _sector_row(as_of="2026-02-01", sector="future sector"),
    ]
    report = _pit_report(observation_history=history)
    assert report["overall"] == "PASS"
    assert report["pit"]["futureObservationsSeen"] == 1
    assert _check_by_id(report, "G0-PIT-02")["status"] == "PASS"
    assert _check_by_id(report, "G0-PIT-02")["evidence"]["selected"][_OR_ID]["asOf"] == "2025-12-31"
    assert _check_by_id(report, "G0-PIT-04")["status"] == "PASS"
    assert _check_by_id(report, "G0-PIT-07")["status"] == "PASS"
    assert _check_by_id(report, "G0-PIT-PREFLIGHT")["status"] == "PASS"


def test_pit_audit_only_future_observation_is_fail_not_inconclusive() -> None:
    future_row = _sector_row(as_of="2026-02-01", sector="future sector")
    report = _pit_report(observations_as_of={}, observation_history=[future_row])
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-01")["status"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-02")["status"] == "FAIL"
    assert "sector_only_future_observations" in " ".join(
        _check_by_id(report, "G0-PIT-02")["evidence"]["issues"]
    )
    assert report["notMeasured"] == []


def test_pit_audit_selected_after_t0_fails() -> None:
    future_row = _sector_row(as_of="2026-02-01", sector="future sector")
    report = _pit_report(
        observations_as_of={
            _OR_ID: {
                "sector": future_row["sector"],
                "asOf": future_row["asOf"],
                "source": future_row["source"],
                "sourceReference": future_row["sourceReference"],
                "sourceVersion": future_row["sourceVersion"],
                "retrievedAt": future_row["retrievedAt"],
            }
        },
        observation_history=[future_row],
    )
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-02")["status"] == "FAIL"


def test_pit_audit_missing_provenance_fails() -> None:
    row = _sector_row(source="", reference="", version="")
    selected = {
        _OR_ID: {
            "sector": row["sector"],
            "asOf": row["asOf"],
            "source": "",
            "sourceReference": "",
            "sourceVersion": "",
            "retrievedAt": row["retrievedAt"],
        }
    }
    report = _pit_report(
        observations_as_of=selected,
        observation_history=[row],
    )
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-03")["status"] == "FAIL"


def test_pit_audit_retrieved_after_t0_and_unknown_source_fail() -> None:
    row = _sector_row(
        source="unknown",
        retrieved_at="2026-02-10T10:00:00+00:00",
    )
    selected = {
        _OR_ID: {
            "sector": row["sector"],
            "asOf": row["asOf"],
            "source": row["source"],
            "sourceReference": row["sourceReference"],
            "sourceVersion": row["sourceVersion"],
            "retrievedAt": row["retrievedAt"],
        }
    }
    report = _pit_report(observations_as_of=selected, observation_history=[row])
    assert report["overall"] == "FAIL"
    issues = " ".join(_check_by_id(report, "G0-PIT-03")["evidence"]["issues"])
    assert "sector_provenance_missing" in issues
    assert "sector_retrieved_after_t0" in issues


def test_pit_audit_forbidden_current_catalog_source_fails() -> None:
    row = _sector_row(source="instruments.sector")
    selected = {
        _OR_ID: {
            "sector": row["sector"],
            "asOf": row["asOf"],
            "source": row["source"],
            "sourceReference": row["sourceReference"],
            "sourceVersion": row["sourceVersion"],
            "retrievedAt": row["retrievedAt"],
        }
    }
    report = _pit_report(observations_as_of=selected, observation_history=[row])
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-04")["status"] == "FAIL"


def test_pit_audit_same_day_conflict_fails() -> None:
    row_a = _sector_row(sector="industry a")
    row_b = _sector_row(sector="industry b")
    selected = {
        _OR_ID: {
            "sector": row_a["sector"],
            "asOf": row_a["asOf"],
            "source": row_a["source"],
            "sourceReference": row_a["sourceReference"],
            "sourceVersion": row_a["sourceVersion"],
            "retrievedAt": row_a["retrievedAt"],
        }
    }
    report = _pit_report(
        observations_as_of=selected,
        observation_history=[row_a, row_b],
    )
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-05")["status"] == "FAIL"


def test_pit_audit_incomplete_adv_fails() -> None:
    report = _pit_report(bars_by_symbol={"OR": _pit_bars(19, end=date(2026, 1, 19))})
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-06")["status"] == "FAIL"


def test_pit_audit_future_bar_not_future_probe_fails() -> None:
    report = _pit_report(
        future_bars_by_symbol={
            "OR": [
                {
                    "timestamp": "2026-01-10T00:00:00Z",
                    "open": 10.0,
                    "high": 10.0,
                    "low": 10.0,
                    "close": 10.0,
                    "volume": 100.0,
                }
            ]
        }
    )
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-07")["status"] == "FAIL"


def test_pit_audit_mixed_currency_fails() -> None:
    second = _sector_row(instrument_id=_SAN_ID, reference="export:2025:SAN:row=1")
    selected = {
        _OR_ID: {
            "sector": "consumer cyclical",
            "asOf": "2025-12-31",
            "source": "external_sector_history",
            "sourceReference": "export:2025:OR:row=17",
            "sourceVersion": "2025.1",
            "retrievedAt": "2026-01-02T10:00:00+00:00",
        },
        _SAN_ID: {
            "sector": second["sector"],
            "asOf": second["asOf"],
            "source": second["source"],
            "sourceReference": second["sourceReference"],
            "sourceVersion": second["sourceVersion"],
            "retrievedAt": second["retrievedAt"],
        },
    }
    report = _pit_report(
        instruments=[
            _pit_instrument(),
            _pit_instrument(
                key="SAN.MC",
                instrument_id=_SAN_ID,
                symbol="SAN.MC",
                currency="USD",
            ),
        ],
        observations_as_of=selected,
        observation_history=[_sector_row(), second],
        bars_by_symbol={"OR": _pit_bars(), "SAN.MC": _pit_bars()},
        future_bars_by_symbol={"OR": [], "SAN.MC": []},
    )
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-08")["status"] == "FAIL"
    assert "currency_mixed:EUR,USD" in report["pit"]["gaps"]


def test_pit_audit_identity_error_and_history_casing_fail() -> None:
    report = _pit_report(identity_error="pit_instrument_missing:OR")
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-10")["status"] == "FAIL"

    uppercase_history = [_sector_row(instrument_id=_OR_ID.upper())]
    report_casing = _pit_report(observation_history=uppercase_history)
    assert report_casing["overall"] == "FAIL"
    assert _check_by_id(report_casing, "G0-PIT-11")["status"] == "FAIL"


def _identity_catalog() -> list[dict[str, Any]]:
    return [
        {"id": _OR_ID, "symbol": "OR", "currency": "EUR"},
        {"id": _SAN_ID, "symbol": "SAN.MC", "currency": "EUR"},
    ]


def test_identity_audit_passes_with_case_insensitive_inputs() -> None:
    result = audit_identity(
        keys=["or", _SAN_ID.upper()],
        catalog_rows=_identity_catalog(),
        table_references={
            "ohlcv_bars": [_OR_ID, _SAN_ID],
            "instrument_sector_observations": [_OR_ID],
            "research_trials": [],
            "estudio_daily_proposals": [_SAN_ID],
        },
        proposal_symbols=[{"instrumentId": _SAN_ID, "symbol": "san.mc"}],
    )
    assert all(check["status"] == "PASS" for check in result["checks"])
    assert result["issues"] == []
    assert result["resolved"]["OR"]["instrumentId"] == _OR_ID
    assert result["resolved"][_SAN_ID.upper()]["matchedBy"] == "id"


def test_identity_audit_missing_ambiguous_and_collision_fail() -> None:
    missing = audit_identity(keys=["UNKNOWN"], catalog_rows=_identity_catalog())
    assert _check_by_id({"checks": missing["checks"]}, "G0-PIT-10")["status"] == "FAIL"

    duplicate_symbol_catalog = [
        *_identity_catalog(),
        {"id": "04b000000000000000000000a", "symbol": "OR", "currency": "EUR"},
    ]
    ambiguous = audit_identity(keys=["OR"], catalog_rows=duplicate_symbol_catalog)
    assert _check_by_id({"checks": ambiguous["checks"]}, "G0-PIT-10")["status"] == "FAIL"
    assert any("ambiguous" in issue for issue in ambiguous["issues"])

    collision_catalog = [
        {"id": "AAA", "symbol": "AAA", "currency": "EUR"},
        {"id": "BBB", "symbol": "AAA", "currency": "EUR"},
        {"id": "AAA.SYMBOL", "symbol": "BBB", "currency": "EUR"},
    ]
    collision = audit_identity(keys=["AAA"], catalog_rows=collision_catalog)
    assert _check_by_id({"checks": collision["checks"]}, "G0-PIT-10")["status"] == "FAIL"


def test_identity_audit_cross_layer_mismatch_and_run_fail() -> None:
    result = audit_identity(
        keys=["OR"],
        catalog_rows=_identity_catalog(),
        table_references={
            "ohlcv_bars": [_SAN_ID],
            "instrument_sector_observations": [_OR_ID.upper()],
        },
        proposal_symbols=[{"instrumentId": _OR_ID, "symbol": "SAN.MC"}],
    )
    assert _check_by_id({"checks": result["checks"]}, "G0-PIT-11")["status"] == "FAIL"
    assert any("identity_reference_casing" in issue for issue in result["issues"])
    assert any("identity_proposal_symbol_mismatch" in issue for issue in result["issues"])

    run = {
        "runId": "run-1",
        "payload": {"t0": _T0, "universe": ["OR"], "bindingContext": {"OR": {}}},
        "result": {
            "inputs": {"t0": _T0, "universe": ["OR"]},
            "bindingContext": {"OR": {}},
            "strategyIdentity": {"candidates": [{"symbol": "SAN.MC"}]},
            "dailyCurve": [{"day": _T0, "positions": {"OR": 1}, "fills": []}],
        },
    }
    run_result = audit_identity(
        keys=["OR"],
        catalog_rows=_identity_catalog(),
        run=run,
    )
    run_check = _check_by_id({"checks": run_result["checks"]}, "G0-ID-RUN-01")
    assert run_check["status"] == "FAIL"
    assert "identity_run_strategy_symbol_outside_universe" in " ".join(
        run_check["evidence"]["issues"]
    )
    assert "OR" in collect_run_symbols(run)
    assert "SAN.MC" in collect_run_symbols(run)


def _policy() -> dict[str, Any]:
    return {
        "enabled": True,
        "buyNotionalMin": 10,
        "buyNotionalMax": 100_000,
        "maxRiskPerTradePct": 5.0,
        "maxPositionPct": 50,
        "maxSingleNamePct": 50,
        "maxSectorExposurePct": 100,
        "maxOpenPositions": 10,
        "minNamesTarget": 1,
        "riskBudgetPct": 6.0,
    }


def _pack_bars(days: list[str]) -> list[dict[str, Any]]:
    return [
        {
            "timestamp": f"{day}T00:00:00Z",
            "open": 99.0 + index,
            "high": 100.0 + index,
            "low": 98.0 + index,
            "close": 100.0 + index,
            "volume": 5_000.0,
        }
        for index, day in enumerate(days)
    ]


def _synthetic_pack() -> dict[str, Any]:
    days = [f"2026-06-{index:02d}" for index in range(1, 11)]
    return {
        "t0": days[0],
        "t1": days[-1],
        "universe": ["SIM"],
        "policy": _policy(),
        "barsBySymbol": {"SIM": _pack_bars(days)},
        "bindingContext": {
            "SIM": {
                "sector": "technology",
                "sectorAsOf": days[0],
                "sectorSource": "instrument_sector_observations",
                "liquidityNotional": 1_000_000.0,
                "liquidityAsOf": days[0],
                "liquidityBasis": "ohlcv_adv20_close_times_volume",
                "liquiditySessions": 20,
                "currency": "USD",
                "liquidityCurrency": "USD",
            }
        },
        "preset": "sma_crossover",
        "maxTradingDays": 20,
    }


def test_causality_pack_report_passes_and_mutation_helpers_work() -> None:
    pack = _synthetic_pack()
    report = build_pack_causality_report(pack)
    assert report["overall"] == "PASS", report
    assert _check_by_id(report, "G0-PIT-09")["status"] == "PASS"
    assert _check_by_id(report, "G0-CAUS-01")["status"] == "PASS"
    assert _check_by_id(report, "G0-CAUS-02")["status"] == "PASS"
    assert _check_by_id(report, "G0-CAUS-03")["status"] == "PASS"
    assert _check_by_id(report, "G0-CAUS-04")["status"] == "PASS"
    assert _check_by_id(report, "G0-CAUS-05")["status"] == "PASS"
    assert _check_by_id(report, "G0-PIT-07")["status"] == "PASS"

    mutated = append_future_bars(pack, after_day=pack["t1"])
    assert len(mutated["barsBySymbol"]["SIM"]) == len(pack["barsBySymbol"]["SIM"]) + 3
    after_d, count = mutate_bars_after_day(pack, decision_day="2026-06-05")
    assert count == 5
    assert after_d["barsBySymbol"]["SIM"][0] == pack["barsBySymbol"]["SIM"][0]
    assert after_d["barsBySymbol"]["SIM"][-1]["close"] != pack["barsBySymbol"]["SIM"][-1]["close"]


def test_causality_pack_detects_engine_change(monkeypatch: pytest.MonkeyPatch) -> None:
    import bolsa_application.dia_d_sim_causality_audit as causality_module
    from bolsa_application.dia_d_sim_runs import execute_sim_walk_pack

    real_execute = execute_sim_walk_pack

    def fake_execute(pack: Any, **kwargs: Any) -> dict[str, Any]:
        result: dict[str, Any] = real_execute(pack, **kwargs)
        bars = pack.get("barsBySymbol", {}).get("SIM", [])
        if any(str(bar.get("timestamp", ""))[:10] > "2026-06-10" for bar in bars):
            tampered = dict(result)
            tampered["metrics"] = {**dict(result.get("metrics") or {}), "tampered": True}
            return tampered
        return result

    monkeypatch.setattr(causality_module, "execute_sim_walk_pack", fake_execute)
    report = build_pack_causality_report(_synthetic_pack())
    assert report["overall"] == "FAIL"
    check = _check_by_id(report, "G0-PIT-09")
    assert check["status"] == "FAIL"
    assert "metrics" in check["evidence"]["differingTopLevelKeys"]


def test_causality_pack_invalid_decision_day_fails() -> None:
    report = build_pack_causality_report(_synthetic_pack(), decision_day="2026-05-01")
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-CAUS-01")["status"] == "FAIL"


def test_causality_pack_baseline_error_is_fail() -> None:
    report = build_pack_causality_report({"t0": "bad", "t1": "bad", "universe": ["SIM"]})
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-09")["status"] == "FAIL"


def _fake_sector_selector(rows: Any, *, as_of: str) -> dict[str, dict[str, Any]]:
    cut = str(as_of)[:10]
    best: dict[str, dict[str, Any]] = {}
    for row in rows:
        instrument_id = str(row[0])
        as_of_text = str(row[1])[:10]
        if as_of_text > cut:
            continue
        existing = best.get(instrument_id)
        if existing is None or as_of_text > existing["asOf"]:
            best[instrument_id] = {
                "asOf": as_of_text,
                "sector": str(row[2]),
                "source": str(row[3]),
            }
    return best


def test_db_causality_without_pack_is_not_run_and_helpers_invariant() -> None:
    report = build_db_causality_report(
        run_id=None,
        t0=_T0,
        universe=["OR"],
        bars_by_symbol={"OR": _pit_bars()},
        currency_by_symbol={"OR": "EUR"},
        sector_rows=[(_OR_ID, "2025-12-31", "consumer cyclical", "external", "ref", "1", "2026-01-02T10:00:00+00:00")],
        sector_selector=_fake_sector_selector,
    )
    assert report["overall"] == "NOT_RUN"
    assert _check_by_id(report, "G0-PIT-09")["status"] == "NOT_RUN"
    assert "pack_no_proporcionado" in str(_check_by_id(report, "G0-PIT-09")["reason"])
    assert _check_by_id(report, "G0-PIT-07")["status"] == "PASS"
    assert _check_by_id(report, "G0-PIT-02")["status"] == "PASS"
    assert _check_by_id(report, "G0-CAUS-02")["status"] == "NOT_RUN"
    assert exit_code_for(report["overall"]) == 2


def test_db_causality_without_sector_rows_does_not_pass_sector_check() -> None:
    report = build_db_causality_report(
        run_id=None,
        t0=_T0,
        universe=["OR"],
        bars_by_symbol={"OR": _pit_bars()},
        currency_by_symbol={"OR": "EUR"},
        sector_rows=[],
        sector_selector=_fake_sector_selector,
    )
    sector_check = _check_by_id(report, "G0-PIT-02")
    assert sector_check["status"] == "NOT_RUN"
    assert sector_check["reason"] == "sin_observaciones_sector"
    assert report["overall"] == "NOT_RUN"


def test_db_causality_detects_non_pit_selector() -> None:
    def leaky_selector(rows: Any, *, as_of: str) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for row in rows:
            out[str(row[0])] = {"asOf": str(row[1])[:10], "sector": str(row[2]), "source": str(row[3])}
        return out

    report = build_db_causality_report(
        run_id=None,
        t0=_T0,
        universe=["OR"],
        bars_by_symbol={"OR": _pit_bars()},
        sector_rows=[(_OR_ID, "2025-12-31", "consumer cyclical", "external", "ref", "1", "2026-01-02T10:00:00+00:00")],
        sector_selector=leaky_selector,
    )
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-02")["status"] == "FAIL"


def test_db_causality_run_missing_fails() -> None:
    report = build_db_causality_report(run_id="missing-run", run_present=False, code={"sha": "x"})
    assert report["overall"] == "FAIL"
    assert _check_by_id(report, "G0-CAUS-02")["status"] == "FAIL"
    assert _check_by_id(report, "G0-PIT-09")["status"] == "NOT_RUN"


def test_static_causality_checks_detect_lookahead_fill() -> None:
    result = {
        "inputs": {"t0": "2026-06-01", "t1": "2026-06-03", "universe": ["SIM"], "mode": "A"},
        "usedTradingDays": 2,
        "dailyCurve": [
            {
                "day": "2026-06-01",
                "fills": [{"symbol": "SIM", "decisionDay": "2026-06-01"}],
                "queuedFills": [],
            },
            {"day": "2026-06-03", "fills": [], "queuedFills": []},
        ],
        "bindingContext": {
            "SIM": {
                "sectorAsOf": "2026-06-02",
                "liquidityAsOf": "2026-06-01",
            }
        },
        "metrics": {"tradingDays": 2},
    }
    checks = {check["id"]: check for check in static_causality_checks(result)}
    assert checks["G0-CAUS-03"]["status"] == "FAIL"
    assert checks["G0-CAUS-04"]["status"] == "FAIL"
    assert checks["G0-CAUS-02"]["status"] == "PASS"
    assert checks["G0-CAUS-05"]["status"] == "NOT_RUN"

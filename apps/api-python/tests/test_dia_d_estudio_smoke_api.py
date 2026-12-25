"""Tests del script de matriz DÍA-D por valor (política de estudio virtual)."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
from typing import Any

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "apps" / "api-python" / "scripts" / "dia_d_estudio_smoke_api.py"


def _load() -> Any:
    name = "dia_d_estudio_smoke_api"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def smoke() -> Any:
    return _load()


def _artifact(
    *,
    mode: str = "A",
    profile: str = "estudio_concentrado",
    enabled: bool = True,
    fills: int = 4,
    buys: int = 2,
    sells: int = 2,
    closed: int = 1,
    truncated: bool = False,
    gaps: list[str] | None = None,
    effective_t0: str = "2021-12-21",
    effective_t1: str = "2026-12-21",
) -> dict[str, Any]:
    smoke_mod = _load()
    payload = smoke_mod.build_request_payload(
        ticker="BBVA",
        instrument_id="inst-bbva",
        t0="2021-12-21",
        t1="2026-12-21",
        mode=mode,
        policy_profile=profile,
        policy_enabled=enabled,
    )
    knobs = dict(payload["policy"])
    sides = ["BUY"] * buys + ["SELL"] * sells
    filler = "BUY" if buys else "SELL"
    sides.extend([filler] * max(0, fills - len(sides)))
    curve = [
        {
            "day": "2021-12-21",
            "fills": [
                {"symbol": "BBVA", "side": side, "quantity": 10}
                for side in sides[:fills]
            ],
        }
    ]
    return {
        "schemaVersion": "dia-d-estudio-smoke-api-v1",
        "requestPayload": payload,
        "run": {
            "id": "run-test",
            "status": "completed",
            "result": {
                "truncated": truncated,
                "declaredGaps": gaps or [],
                "requestedWindow": {
                    "t0": payload["t0"],
                    "t1": payload["t1"],
                },
                "effectiveWindow": {
                    "t0": effective_t0,
                    "t1": effective_t1,
                    "sessions": 1279,
                },
                "usedTradingDays": 1279,
                "policyIdentity": {
                    "frozen": True,
                    "source": "policy_frozen_in_run",
                    "knobs": knobs,
                },
                "dailyCurve": curve,
                "metrics": {
                    "closedRoundTrips": [
                        {"symbol": "BBVA"} for _ in range(closed)
                    ],
                    "netReturnPct": 24.0,
                },
            },
        },
    }


def test_study_profiles_declare_enabled_and_sizing(smoke: Any) -> None:
    policy_20 = smoke.build_study_policy("estudio_20")
    assert policy_20["enabled"] is True
    assert policy_20["buyNotionalMax"] == 20000.0
    assert policy_20["maxPositionPct"] == 20.0
    assert policy_20["maxSingleNamePct"] == 20.0
    assert policy_20["riskBudgetPct"] == 10.0
    assert policy_20["maxRiskPerTradePct"] == 2.0

    policy_conc = smoke.build_study_policy("estudio_concentrado")
    assert policy_conc["enabled"] is True
    assert policy_conc["buyNotionalMax"] == 100000.0
    assert policy_conc["maxPositionPct"] == 95.0
    assert policy_conc["maxSingleNamePct"] == 95.0
    assert policy_conc["riskBudgetPct"] == 10.0
    assert policy_conc["maxRiskPerTradePct"] == 10.0
    assert policy_conc["maxOpenPositions"] == 1
    assert policy_conc["targetPositions"] == 1
    assert policy_conc["minNamesTarget"] == 1
    assert policy_conc["maxSectorExposurePct"] == 95.0
    assert policy_conc["maxCorrelationClusterExposurePct"] == 95.0
    assert policy_conc["cashReserveMin"] == 0.0

    # El perfil legado mantiene los knobs del smoke original.
    legacy = smoke.build_study_policy("smoke")
    assert legacy == {**smoke.SMOKE_POLICY, "enabled": True}
    with pytest.raises(ValueError):
        smoke.build_study_policy("desconocido")


def test_build_payload_modes_and_matrix_order(smoke: Any) -> None:
    payload_a = smoke.build_request_payload(
        ticker="BBVA",
        instrument_id="inst-bbva",
        t0="2021-12-21",
        t1="2026-12-21",
        mode="a",
        policy_profile="estudio_concentrado",
    )
    assert payload_a["mode"] == "A"
    assert payload_a["valueSymbol"] == "BBVA"
    assert payload_a["maxTradingDays"] == 1600
    assert payload_a["initialCapital"] == 100000.0
    assert payload_a["policy"]["enabled"] is True
    assert payload_a["policy"]["buyNotionalMax"] == 100000.0
    assert "labPoolTopK" not in payload_a

    payload_b = smoke.build_request_payload(
        ticker="BBVA",
        instrument_id="inst-bbva",
        t0="2021-12-21",
        t1="2026-12-21",
        mode="B",
        policy_profile="estudio_20",
    )
    assert payload_b["labPoolTopK"] == 5
    assert payload_b["policy"]["buyNotionalMax"] == 20000.0
    with pytest.raises(ValueError):
        smoke.build_request_payload(
            ticker="BBVA",
            instrument_id="inst-bbva",
            t0="2021-12-21",
            t1="2026-12-21",
            mode="C",
        )

    assert smoke.MATRIX_CASES == (
        ("A", "estudio_20"),
        ("A", "estudio_concentrado"),
        ("B", "estudio_20"),
        ("B", "estudio_concentrado"),
    )


def test_verify_artifact_accepts_complete_run_with_trades(smoke: Any) -> None:
    artifact = _artifact()
    assert smoke.verify_artifact(artifact) == []


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"truncated": True}, "result_truncated_or_unknown"),
        ({"gaps": ["trading_days_truncated"]}, "declared_gaps:trading_days_truncated"),
        ({"effective_t1": "2026-01-01"}, "effective_window_incomplete"),
        ({"fills": 0, "buys": 0, "sells": 0, "closed": 0}, "no_fills"),
        ({"buys": 0}, "no_buys"),
        ({"sells": 0}, "no_sells"),
        ({"closed": 0}, "no_closed_round_trips"),
    ],
)
def test_verify_artifact_rejects_incomplete_or_unoperated(
    smoke: Any, overrides: dict[str, Any], expected: str
) -> None:
    failures = smoke.verify_artifact(_artifact(**overrides))
    assert any(item.startswith(expected) for item in failures), failures


def test_verify_artifact_rejects_disabled_or_mismatched_policy(smoke: Any) -> None:
    disabled = _artifact(enabled=False)
    failures = smoke.verify_artifact(disabled, expect_enabled=True)
    assert any(item.startswith("policy_enabled:") for item in failures)

    artifact = _artifact()
    artifact["run"]["result"]["policyIdentity"]["knobs"]["buyNotionalMax"] = 5000.0
    failures = smoke.verify_artifact(artifact)
    assert "policy_knob_mismatch:buyNotionalMax" in failures

    artifact["run"]["result"]["policyIdentity"]["frozen"] = False
    failures = smoke.verify_artifact(artifact)
    assert "policy_not_frozen" in failures


def test_sanitize_db_dsn_drops_prisma_schema_query(smoke: Any) -> None:
    dsn = smoke._sanitize_db_dsn(
        "postgresql+psycopg://user:pass@localhost:5432/bolsa?schema=public&sslmode=disable"
    )
    assert dsn.startswith("postgresql://user:pass@localhost:5432/bolsa?")
    assert "schema=" not in dsn
    assert "sslmode=disable" in dsn


def test_compare_policy_snapshots_detects_changes(smoke: Any) -> None:
    before = {
        "digests": {
            "activePolicy": "aaa",
            "savedPolicies": "bbb",
        }
    }
    same = {
        "digests": {
            "activePolicy": "aaa",
            "savedPolicies": "bbb",
        }
    }
    changed_active = {
        "digests": {
            "activePolicy": "changed",
            "savedPolicies": "bbb",
        }
    }
    assert smoke.compare_policy_snapshots(before, same)["ok"] is True
    result = smoke.compare_policy_snapshots(before, changed_active)
    assert result["ok"] is False
    assert result["activePolicyUnchanged"] is False
    assert result["savedPoliciesUnchanged"] is True

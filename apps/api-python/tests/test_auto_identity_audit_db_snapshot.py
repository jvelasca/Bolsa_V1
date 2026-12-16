"""A-01 — contrato hermético del snapshot ``--db`` (sin PostgreSQL real).

Verifica el mapeo semántico de la carga BD:
* ``ResearchTrialRow.hypothesis_id`` → ``hypothesisId`` (nunca ``proposalId``);
* ``fills`` se cargan desde ``sim_fill_finance_context``;
* ``reservations`` expone ``exitOrderId`` real (no un ``pendingOrderId`` inventado);
* ``bindings`` se declara ``unavailable`` y la auditoría falla cerrada.
"""

from __future__ import annotations

import asyncio
import importlib
import sys
from pathlib import Path
from typing import Any

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))


class _FakeResult:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows

    def all(self) -> list[tuple[Any, ...]]:
        return list(self._rows)


class _FakeSession:
    def __init__(self, rows_by_table: dict[str, list[tuple[Any, ...]]]) -> None:
        self._rows_by_table = rows_by_table

    async def execute(self, statement: Any) -> _FakeResult:
        froms = statement.get_final_froms()
        table_name = str(froms[0].name)
        return _FakeResult(self._rows_by_table.get(table_name, []))


def test_db_snapshot_maps_trial_hypothesis_fills_and_unavailable_bindings(
    monkeypatch: Any,
) -> None:
    script = importlib.import_module("auto_identity_audit")
    from bolsa_application.auto_identity_audit import (
        AUTO_IDENTITY_LAYERS,
        audit_auto_identity,
    )

    rows_by_table: dict[str, list[tuple[Any, ...]]] = {
        "instruments": [("inst-es", "ABC", "BMAD", "EUR", "ISINES")],
        "ohlcv_bars": [("inst-es",)],
        "instrument_sector_observations": [("inst-es", "2026-01-02")],
        "research_trials": [("trial-1", "inst-es", "hyp-real")],
        "sim_fill_finance_context": [("fill-1", "inst-es", "cycle-1", "ver-1")],
        "portfolio_reservations": [("res-1", "inst-es", "exit-1")],
        "auto_exit_orders": [("exit-1", "inst-es", "res-1")],
        "research_evidence": [("ev-1", "inst-es", "trial-1")],
        "strategy_candidates": [("cand-1", "inst-es")],
        "strategy_versions": [("ver-1", "cand-1", "inst-es")],
    }

    async def _fake_with_readonly_session(callback: Any) -> Any:
        return await callback(_FakeSession(rows_by_table))

    monkeypatch.setattr(
        script.audit_common,
        "with_readonly_session",
        _fake_with_readonly_session,
    )
    snapshot = asyncio.run(script._load_db_snapshot())

    assert snapshot["trials"] == [
        {"trialId": "trial-1", "instrumentId": "inst-es", "hypothesisId": "hyp-real"}
    ]
    assert all("proposalId" not in row for row in snapshot["trials"])
    assert snapshot["fills"] == [
        {
            "fillId": "fill-1",
            "instrumentId": "inst-es",
            "cycleId": "cycle-1",
            "versionId": "ver-1",
        }
    ]
    assert snapshot["reservations"] == [
        {"reservationId": "res-1", "instrumentId": "inst-es", "exitOrderId": "exit-1"}
    ]
    assert set(snapshot["layerStatus"]) == set(AUTO_IDENTITY_LAYERS)
    assert snapshot["layerStatus"]["fills"] == "measured"
    assert snapshot["layerStatus"]["bindings"] == "unavailable"

    result = audit_auto_identity(snapshot)
    issues = set(result["issues"])
    assert "identity_layer_unavailable:bindings" in issues
    assert "identity_reference_missing:trials.proposalId" not in " ".join(issues)
    # Las relaciones reales sembradas son coherentes.
    assert not any(issue.startswith("identity_cross_layer_") for issue in issues)
    assert result["layerCounts"]["fills"] == 1


def test_audit_pg_isolation_helper_rejects_application_and_missing_db(
    monkeypatch: Any,
) -> None:
    from tests import _audit_pg_isolation as isolation

    assert isolation.declared_audit_pg_url() is None

    monkeypatch.setenv(
        "AUTO_AUDIT_PG_DATABASE_URL",
        "postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1",
    )
    try:
        isolation.isolated_audit_pg_url()
    except AssertionError as exc:
        assert "audit_pg_not_isolated_database:bolsa_v1" in str(exc)
    else:  # pragma: no cover - debe fallar cerrado
        raise AssertionError("bolsa_v1 debió ser rechazada")

    monkeypatch.setenv(
        "AUTO_AUDIT_PG_DATABASE_URL",
        "postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit",
    )
    assert isolation.isolated_audit_pg_url().startswith("postgresql+psycopg://")

"""A-01 — contrato hermético del snapshot ``--db`` (sin PostgreSQL real).

Verifica el mapeo semántico de la carga BD:
* ``ResearchTrialRow.hypothesis_id`` → ``hypothesisId`` (nunca ``proposalId``);
* ``fills`` se cargan desde ``sim_fill_finance_context``;
* ``reservations`` expone ``exitOrderId`` real (no un ``pendingOrderId`` inventado);
* ``bindings`` se carga desde ``auto_evidence_bindings`` y se declara ``measured``;
* una fuente de bindings ausente/ilegible sigue fallando cerrada.
* La configuración de conexión de auditoría es explícita y fail-closed.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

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


def test_db_snapshot_maps_trial_hypothesis_fills_and_measured_bindings(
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
        "auto_evidence_bindings": [("bind-1", "inst-es", "ev-1")],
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
    assert snapshot["bindings"] == [
        {"bindingId": "bind-1", "instrumentId": "inst-es", "evidenceId": "ev-1"}
    ]
    assert set(snapshot["layerStatus"]) == set(AUTO_IDENTITY_LAYERS)
    assert snapshot["layerStatus"]["fills"] == "measured"
    assert snapshot["layerStatus"]["bindings"] == "measured"

    result = audit_auto_identity(snapshot)
    assert result["issues"] == []
    assert "identity_layer_unavailable:bindings" not in result["issues"]
    assert result["layerCounts"]["fills"] == 1
    assert result["layerCounts"]["bindings"] == 1
    assert {check["id"]: check["status"] for check in result["checks"]} == {
        "AUTO-ID-01": "PASS",
        "AUTO-ID-02": "PASS",
        "AUTO-ID-03": "PASS",
    }


def test_db_cli_fails_closed_when_bindings_source_is_unreadable(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    script = importlib.import_module("auto_identity_audit")

    async def _failing_with_readonly_session(_callback: Any) -> Any:
        raise RuntimeError("auto_evidence_bindings missing or unreadable")

    monkeypatch.setattr(
        script.audit_common,
        "with_readonly_session",
        _failing_with_readonly_session,
    )
    code = asyncio.run(script.run_audit(script._parse_args(["--db"])))
    captured = capsys.readouterr()
    assert code == 2
    report = json.loads(captured.out)["report"]
    assert report["overall"] == "FAIL"
    joined = " ".join(str(item) for item in report.get("issues", []))
    assert "identity_source_unavailable:RuntimeError:" in joined
    assert "auto_evidence_bindings missing or unreadable" in joined


def test_resolve_audit_database_url_requires_explicit_isolated_environment() -> None:
    from bolsa_infrastructure.database.audit_pg import (
        AuditDatabaseError,
        resolve_audit_database_url,
    )

    with pytest.raises(AuditDatabaseError, match="audit_pg_database_url_missing"):
        resolve_audit_database_url({})
    with pytest.raises(AuditDatabaseError, match="audit_pg_database_url_missing"):
        resolve_audit_database_url(
            {
                "AUTO_AUDIT_PG_DATABASE_URL": "   ",
                "AUDIT_PG_DATABASE_URL": "postgresql://u:p@h:5432/bolsa_v1_audit_a01",
                "DATABASE_URL": "postgresql://u:p@h:5432/bolsa_v1_audit_a01",
            }
        )
    with pytest.raises(AuditDatabaseError, match="audit_pg_not_isolated_database:bolsa_v1"):
        resolve_audit_database_url(
            {"AUTO_AUDIT_PG_DATABASE_URL": "postgresql://u:p@h:5432/bolsa_v1"}
        )
    with pytest.raises(AuditDatabaseError, match="audit_pg_database_not_allowed:otra_base"):
        resolve_audit_database_url(
            {"AUTO_AUDIT_PG_DATABASE_URL": "postgresql://u:p@h:5432/otra_base"}
        )
    with pytest.raises(AuditDatabaseError, match="audit_pg_url_invalid"):
        resolve_audit_database_url({"AUTO_AUDIT_PG_DATABASE_URL": "sqlite:///tmp/x.db"})
    resolved = resolve_audit_database_url(
        {
            "AUTO_AUDIT_PG_DATABASE_URL": "postgresql://u:p@h:5432/bolsa_v1_audit_a01",
            "DATABASE_URL": "postgresql://u:p@h:5432/bolsa_v1",
        }
    )
    assert resolved == "postgresql+psycopg://u:p@h:5432/bolsa_v1_audit_a01"
    for database in ("bolsa_v1_audit", "bolsa_v1_audit_a01", "bolsa_v1_auditx"):
        assert resolve_audit_database_url(
            {"AUTO_AUDIT_PG_DATABASE_URL": f"postgresql://u:p@h:5432/{database}"}
        ) == f"postgresql+psycopg://u:p@h:5432/{database}"


@pytest.mark.parametrize(
    "suffix",
    [
        "?dbname=bolsa_v1",
        "?host=other-host",
        "?hostaddr=127.0.0.1",
        "?port=5432",
        "?user=other",
        "?password=other",
        "?passfile=/tmp/pgpass",
        "?service=other",
        "?options=-c%20default_transaction_read_only=off",
        "?sslmode=disable",
        "?DBNAME=bolsa_v1",
        "?dbname=bolsa_v1_audit_a01&dbname=bolsa_v1",
        "?dbname=bolsa_v1&host=attacker",
        "#fragment",
    ],
)
def test_resolve_audit_database_url_rejects_query_and_fragment(suffix: str) -> None:
    from bolsa_infrastructure.database.audit_pg import (
        AuditDatabaseError,
        resolve_audit_database_url,
    )

    url = f"postgresql://u:p@localhost:5432/bolsa_v1_audit_a01{suffix}"
    with pytest.raises(AuditDatabaseError, match="audit_pg_url_query_not_allowed"):
        resolve_audit_database_url({"AUTO_AUDIT_PG_DATABASE_URL": url})


@pytest.mark.parametrize(
    "database",
    [
        "bolsa_v1_audit/../bolsa_v1",
        "bolsa_v1_audit%2F..%2Fbolsa_v1",
        "bolsa_v1_audit..",
        "bolsa_v1_audit%2e%2e",
        "bolsa_v1_audit_a01%20",
        "bolsa_v1_audit_a01%3Fdbname=bolsa_v1",
        "bolsa_v1_audit_a01;host=evil",
        "bolsa_v1_audit\\..\\bolsa_v1",
        "BOLSA_V1_AUDIT_A01",
        "bolsa_v1_audit-a01",
        "bolsa_v1_audit.a01",
    ],
)
def test_resolve_audit_database_url_rejects_ambiguous_database_names(database: str) -> None:
    from bolsa_infrastructure.database.audit_pg import (
        AuditDatabaseError,
        resolve_audit_database_url,
    )

    url = f"postgresql://u:p@h:5432/{database}"
    with pytest.raises(AuditDatabaseError, match="audit_pg_database_not_allowed"):
        resolve_audit_database_url({"AUTO_AUDIT_PG_DATABASE_URL": url})


@pytest.mark.parametrize(
    "database",
    [
        " bolsa_v1_audit_a01",
        "bolsa_v1_audit_a01 ",
        "\tbolsa_v1_audit_a01",
        "bolsa_v1_audit_a01\t",
        "\nbolsa_v1_audit_a01",
        "bolsa_v1_audit_a01\n",
        "\rbolsa_v1_audit_a01",
        "bolsa_v1_audit_a01\r",
    ],
)
def test_resolve_audit_database_url_rejects_literal_whitespace_database_names(
    database: str,
) -> None:
    from bolsa_infrastructure.database.audit_pg import (
        AuditDatabaseError,
        resolve_audit_database_url,
    )

    url = f"postgresql://u:p@h:5432/{database}"
    with pytest.raises(AuditDatabaseError, match="audit_pg_database_not_allowed"):
        resolve_audit_database_url({"AUTO_AUDIT_PG_DATABASE_URL": url})


@pytest.mark.parametrize(
    "url",
    [
        " postgresql://u:p@h:5432/bolsa_v1_audit_a01",
        "postgresql://u:p@h:5432/bolsa_v1_audit_a01 ",
        "\tpostgresql://u:p@h:5432/bolsa_v1_audit_a01\n",
    ],
)
def test_resolve_audit_database_url_rejects_outer_whitespace_url(url: str) -> None:
    from bolsa_infrastructure.database.audit_pg import (
        AuditDatabaseError,
        resolve_audit_database_url,
    )

    with pytest.raises(
        AuditDatabaseError,
        match="audit_pg_(url_invalid|database_not_allowed)",
    ):
        resolve_audit_database_url({"AUTO_AUDIT_PG_DATABASE_URL": url})


def test_with_audit_readonly_session_rejects_literal_space_db_before_creating_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_infrastructure.database import audit_pg

    monkeypatch.setenv(
        audit_pg.AUDIT_PG_URL_ENV,
        "postgresql://u:p@localhost:5432/ bolsa_v1_audit_a01",
    )
    monkeypatch.setattr(audit_pg, "create_async_engine", _must_not_create_engine)
    callback_invoked = False

    async def _callback(_session: Any) -> None:
        nonlocal callback_invoked
        callback_invoked = True

    with pytest.raises(audit_pg.AuditDatabaseError, match="audit_pg_database_not_allowed"):
        asyncio.run(audit_pg.with_audit_readonly_session(_callback))
    assert callback_invoked is False


def test_verify_destination_rejects_literal_whitespace_database_name() -> None:
    from bolsa_infrastructure.database import audit_pg

    class _ScalarResult:
        def __init__(self, value: str) -> None:
            self._value = value

        def scalar_one(self) -> str:
            return self._value

    class _StubSession:
        async def execute(self, _statement: Any) -> _ScalarResult:
            return _ScalarResult(" bolsa_v1_audit_a01")

    session: Any = _StubSession()
    with pytest.raises(audit_pg.AuditDatabaseError, match="audit_pg_destination_mismatch"):
        asyncio.run(
            audit_pg._verify_destination_and_readonly(session, "bolsa_v1_audit_a01")
        )


def test_with_audit_readonly_session_rejects_query_url_before_creating_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bolsa_infrastructure.database import audit_pg

    monkeypatch.setenv(
        audit_pg.AUDIT_PG_URL_ENV,
        "postgresql://u:p@localhost:5432/bolsa_v1_audit_a01?dbname=bolsa_v1",
    )
    monkeypatch.setattr(audit_pg, "create_async_engine", _must_not_create_engine)
    callback_invoked = False

    async def _callback(_session: Any) -> None:
        nonlocal callback_invoked
        callback_invoked = True

    with pytest.raises(audit_pg.AuditDatabaseError, match="audit_pg_url_query_not_allowed"):
        asyncio.run(audit_pg.with_audit_readonly_session(_callback))
    assert callback_invoked is False


@pytest.mark.parametrize(
    ("audit_url", "expected_issue"),
    [
        (None, "audit_pg_database_url_missing"),
        ("postgresql://u:p@localhost:5432/bolsa_v1", "audit_pg_not_isolated_database:bolsa_v1"),
        ("postgresql://u:p@localhost:5432/otra_base", "audit_pg_database_not_allowed:otra_base"),
        (
            "postgresql://u:p@localhost:5432/bolsa_v1_audit_a01?dbname=bolsa_v1",
            "audit_pg_url_query_not_allowed",
        ),
        (
            "postgresql://u:p@localhost:5432/bolsa_v1_audit_a01?host=other-host",
            "audit_pg_url_query_not_allowed",
        ),
        (
            "postgresql://u:p@localhost:5432/bolsa_v1_audit/../bolsa_v1",
            "audit_pg_database_not_allowed",
        ),
    ],
)
def test_db_cli_rejects_invalid_audit_config_before_connecting(
    audit_url: str | None,
    expected_issue: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    script = importlib.import_module("auto_identity_audit")
    from bolsa_infrastructure.database import audit_pg

    if audit_url is None:
        monkeypatch.delenv("AUTO_AUDIT_PG_DATABASE_URL", raising=False)
    else:
        monkeypatch.setenv("AUTO_AUDIT_PG_DATABASE_URL", audit_url)
    monkeypatch.delenv("AUDIT_PG_DATABASE_URL", raising=False)
    # Aunque DATABASE_URL/.env apunten a la base operativa, nunca se usan.
    monkeypatch.setenv("DATABASE_URL", "postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1")
    monkeypatch.setattr(audit_pg, "create_async_engine", _must_not_create_engine)

    code = script.main(["--db"])
    captured = capsys.readouterr()
    assert code == 2
    report = json.loads(captured.out)["report"]
    assert report["overall"] == "FAIL"
    issues = " ".join(str(item) for item in report.get("issues", []))
    assert expected_issue in issues


def _must_not_create_engine(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("la auditoría no debe crear engine con URL ausente/no permitida")


def test_audit_pg_isolation_helper_rejects_application_and_missing_db(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests import _audit_pg_isolation as isolation

    monkeypatch.delenv("AUTO_AUDIT_PG_DATABASE_URL", raising=False)
    monkeypatch.delenv("AUDIT_PG_DATABASE_URL", raising=False)
    monkeypatch.delenv("AUTO_AUDIT_PG_REQUIRED", raising=False)
    assert isolation.declared_audit_pg_url() is None

    # La variable legacy aislada por sí sola no habilita la suite (NOT_RUN).
    monkeypatch.setenv(
        "AUDIT_PG_DATABASE_URL",
        "postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit_a01",
    )
    with pytest.raises(pytest.skip.Exception, match="NOT_RUN"):
        isolation.isolated_audit_pg_url()
    monkeypatch.delenv("AUDIT_PG_DATABASE_URL", raising=False)

    # Ausencia con REQUIRED=1 es fallo duro explícito.
    monkeypatch.setenv("AUTO_AUDIT_PG_REQUIRED", "1")
    with pytest.raises(AssertionError, match="audit_pg_database_url_missing"):
        isolation.isolated_audit_pg_url()
    monkeypatch.delenv("AUTO_AUDIT_PG_REQUIRED", raising=False)

    monkeypatch.setenv(
        "AUTO_AUDIT_PG_DATABASE_URL",
        "postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1",
    )
    with pytest.raises(AssertionError, match="audit_pg_not_isolated_database:bolsa_v1"):
        isolation.isolated_audit_pg_url()

    monkeypatch.setenv(
        "AUTO_AUDIT_PG_DATABASE_URL",
        "postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1_otra",
    )
    with pytest.raises(AssertionError, match="audit_pg_database_not_allowed:bolsa_v1_otra"):
        isolation.isolated_audit_pg_url()

    monkeypatch.setenv(
        "AUTO_AUDIT_PG_DATABASE_URL",
        "postgresql://bolsa:bolsa_dev@localhost:5432/bolsa_v1_audit",
    )
    assert isolation.isolated_audit_pg_url().startswith("postgresql+psycopg://")

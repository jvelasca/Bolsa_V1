"""Integración PostgreSQL real (BD scratch) de la limpieza de feedback H1.

Certifica el CLI `dia_d_bbva_feedback_cleanup.py` contra PostgreSQL 16:

1. Dry-run con conexión de solo lectura: no modifica eventos ni snapshot.
2. `--apply` con conexión escribible: borra solo los eventos históricos
   `dia_d_study:` con alcance por preset del instrumento/cuenta, preserva el
   evento nuevo aislado por instrumento, los eventos de otros instrumentos con
   el mismo preset y los de otros productores, y reescribe snapshot/cursor.
3. Reconciliación posterior al commit: sin residuos objetivo, snapshot igual al
   refold de los eventos restantes y cursor correcto.
4. Un segundo `--apply` es idempotente: no borra, no commitea y no cambia el
   snapshot.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import psycopg
import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[3]
_SCRIPTS = pathlib.Path(__file__).resolve().parents[1] / "scripts"
_INFRA_TESTS = _ROOT / "packages" / "py" / "infrastructure" / "tests"
for _path in (_SCRIPTS, _INFRA_TESTS):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from _profile_pg_helpers import (  # noqa: E402
    admin_url,
    require_or_skip,
    scratch_database,
)

from bolsa_infrastructure.database.migrations import migrate_to  # noqa: E402

_REQUIRED_ENV = "DIA_D_FEEDBACK_PG_REQUIRED"
BBVA_ID = "cmvqgdwcw0001xn4gctx3pvn0"
OTHER_ID = "cmvqgdwcp0000xn4gvuf7pqvl"
SHARED_PRESET = "preset:price_above_sma200"


def _load_cleanup() -> Any:
    name = "dia_d_bbva_feedback_cleanup"
    if name in sys.modules:
        return sys.modules[name]
    path = _SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module", autouse=True)
def _require_scratch_database() -> None:
    try:
        with psycopg.connect(admin_url(), autocommit=True) as conn:
            row = conn.execute(
                "SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user"
            ).fetchone()
        if not row or not row[0]:
            raise RuntimeError("el usuario de BD no puede crear bases scratch (rolcreatedb)")
    except Exception as exc:  # noqa: BLE001
        require_or_skip(
            exc,
            required_env=_REQUIRED_ENV,
            what="limpieza feedback DÍA-D BBVA sobre BD scratch",
        )


def _seed_account(url: str, account_id: str) -> None:
    now = datetime.now(UTC)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO investment_accounts (id, name, type, status, currency,"
            " base_currency, initial_deposit, leverage, is_default, created_at,"
            " updated_at) VALUES (%s, 'Cleanup H1', 'simulated', 'active', 'EUR',"
            " 'EUR', 100000, 1, false, %s, %s)",
            (account_id, now, now),
        )


def _event_specs(account_id: str) -> list[dict[str, Any]]:
    base = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
    raw: list[tuple[str, str, str, str, bool, str, str | None, float | None]] = [
        (
            "e1",
            BBVA_ID,
            "dia_d_study:run-legacy:counterfactual",
            "buy_freeze",
            True,
            "dia_d_refuted",
            SHARED_PRESET,
            None,
        ),
        (
            "e2",
            BBVA_ID,
            "dia_d_study:run-legacy:walk_forward",
            "relab",
            False,
            "vigilance_degraded",
            SHARED_PRESET,
            None,
        ),
        (
            "e3",
            BBVA_ID,
            "dia_d_study:run-legacy:counterfactual",
            "reweight_down",
            True,
            "dia_d_refuted",
            SHARED_PRESET,
            0.85,
        ),
        (
            "e4",
            BBVA_ID,
            "dia_d_study:run-new:counterfactual",
            "buy_freeze",
            True,
            "dia_d_refuted",
            None,
            None,
        ),
        (
            "e5",
            OTHER_ID,
            "dia_d_study:run-other:counterfactual",
            "buy_freeze",
            True,
            "dia_d_refuted",
            SHARED_PRESET,
            None,
        ),
        (
            "e6",
            OTHER_ID,
            "dia_d_study:run-other:counterfactual",
            "reweight_down",
            True,
            "dia_d_refuted",
            SHARED_PRESET,
            0.8,
        ),
        (
            "e7",
            BBVA_ID,
            "auto_feedback:manual",
            "reweight_down",
            True,
            "self_eval_negative",
            None,
            0.9,
        ),
        (
            "e8",
            BBVA_ID,
            "dia_d_study:run-new:walk_forward",
            "relab",
            True,
            "vigilance_degraded",
            None,
            None,
        ),
    ]
    events: list[dict[str, Any]] = []
    for index, (
        event_id,
        instrument_id,
        detail,
        action,
        applied,
        signal,
        strategy_definition_id,
        weight_multiplier,
    ) in enumerate(raw):
        payload: dict[str, Any] = {"detail": detail, "strategyVersion": None}
        if weight_multiplier is not None:
            payload["weightMultiplier"] = weight_multiplier
        created = base + timedelta(minutes=index)
        events.append(
            {
                "id": event_id,
                "accountId": account_id,
                "signal": signal,
                "action": action,
                "applied": applied,
                "reason": "test",
                "instrumentId": instrument_id,
                "strategyDefinitionId": strategy_definition_id,
                "payload": payload,
                "createdAt": created.isoformat(),
                "_createdAt": created,
            }
        )
    return events


def _seed_events_and_snapshot(
    url: str, account_id: str, events: list[dict[str, Any]]
) -> None:
    from bolsa_application.portfolio_auto_feedback import rehydrate_feedback_state

    initial_state = rehydrate_feedback_state(events)
    with psycopg.connect(url, autocommit=True) as conn:
        for event in events:
            conn.execute(
                "INSERT INTO portfolio_auto_feedback_events (id, account_id, signal,"
                " action, applied, reason, instrument_id, strategy_definition_id,"
                " payload, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s,"
                " %s::jsonb, %s)",
                (
                    event["id"],
                    account_id,
                    event["signal"],
                    event["action"],
                    event["applied"],
                    event["reason"],
                    event["instrumentId"],
                    event["strategyDefinitionId"],
                    json.dumps(event["payload"]),
                    event["_createdAt"],
                ),
            )
        conn.execute(
            "INSERT INTO portfolio_auto_feedback_state (account_id, state,"
            " folded_through_event_id, updated_at, version) VALUES (%s, %s::jsonb,"
            " %s, %s, 1)",
            (
                account_id,
                json.dumps(initial_state.to_snapshot()),
                events[-1]["id"],
                datetime.now(UTC),
            ),
        )


def _db_events(url: str, account_id: str) -> list[str]:
    with psycopg.connect(url, autocommit=True) as conn:
        rows = conn.execute(
            "SELECT id FROM portfolio_auto_feedback_events WHERE account_id = %s"
            " ORDER BY id",
            (account_id,),
        ).fetchall()
    return [str(row[0]) for row in rows]


def _db_snapshot(url: str, account_id: str) -> dict[str, Any] | None:
    with psycopg.connect(url, autocommit=True) as conn:
        row = conn.execute(
            "SELECT state, folded_through_event_id, version"
            " FROM portfolio_auto_feedback_state WHERE account_id = %s",
            (account_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "state": row[0],
        "foldedThroughEventId": row[1],
        "version": int(row[2]),
    }


@pytest.mark.asyncio
async def test_cleanup_dry_run_apply_reconcile_and_idempotent_on_postgres(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cleanup = _load_cleanup()
    from bolsa_application.portfolio_auto_feedback import rehydrate_feedback_state

    with scratch_database("bolsa_cleanup_h1") as url:
        migrate_to("head", database_url=url)
        account_id = f"acc-cleanup-{uuid4().hex[:10]}"
        _seed_account(url, account_id)
        events = _event_specs(account_id)
        _seed_events_and_snapshot(url, account_id, events)

        preserved_events = [
            event for event in events if event["id"] not in {"e1", "e2", "e3"}
        ]
        planned_state = rehydrate_feedback_state(preserved_events).to_snapshot()
        expected_preserved_ids = ["e4", "e5", "e6", "e7", "e8"]

        settings = SimpleNamespace(
            database_url=url,
            db_connect_timeout_seconds=5,
        )
        monkeypatch.setattr(
            cleanup.audit_common,
            "load_runtime_settings",
            lambda: settings,
        )

        dry_run = await cleanup._run(
            cleanup._parse_args(["--account-id", account_id])
        )
        assert dry_run["mode"] == "dry-run"
        assert dry_run["dryRun"] is True
        assert dry_run["applied"] is False
        assert dry_run["changePlan"]["deleteEventIds"] == ["e1", "e2", "e3"]
        assert dry_run["changePlan"]["foldedThroughEventId"] == "e8"
        assert dry_run["preservedEvents"]["count"] == 5
        assert dry_run["preservedEvents"]["ids"] == expected_preserved_ids
        assert dry_run["preservedEvents"]["byInstrument"] == {
            BBVA_ID: 3,
            OTHER_ID: 2,
        }
        assert dry_run["preservedEvents"]["byOrigin"] == {
            "auto_feedback": 1,
            "dia_d_study": 4,
        }
        assert dry_run["plannedState"] == planned_state
        assert dry_run["reconciliation"] is None
        assert "preset:*" in dry_run["sharedPresetNote"]

        before_events = _db_events(url, account_id)
        before_snapshot = _db_snapshot(url, account_id)
        assert before_events == ["e1", "e2", "e3", "e4", "e5", "e6", "e7", "e8"]
        assert before_snapshot is not None
        assert before_snapshot["version"] == 1
        assert before_snapshot["foldedThroughEventId"] == "e8"

        applied = await cleanup._run(
            cleanup._parse_args(["--account-id", account_id, "--apply"])
        )
        assert applied["mode"] == "apply"
        assert applied["applied"] is True
        reconciliation = applied["reconciliation"]
        assert reconciliation["ok"] is True
        assert all(reconciliation["checks"].values()) is True
        assert reconciliation["missingDeletedEventIds"] == []
        assert reconciliation["missingPreservedEventIds"] == []
        assert reconciliation["residualTargetEventIds"] == []
        assert reconciliation["remainingHistoricalEventsForInstrumentCount"] == 0
        assert reconciliation["foldedThroughEventId"] == "e8"
        assert reconciliation["snapshotState"] == planned_state
        assert reconciliation["refoldedState"] == planned_state
        assert applied["plannedState"] == planned_state

        assert _db_events(url, account_id) == expected_preserved_ids
        after_snapshot = _db_snapshot(url, account_id)
        assert after_snapshot is not None
        assert after_snapshot["state"] == planned_state
        assert after_snapshot["foldedThroughEventId"] == "e8"
        assert after_snapshot["version"] == 2
        assert after_snapshot["state"]["buyFrozen"] == [BBVA_ID, SHARED_PRESET]
        assert after_snapshot["state"]["weights"] == {
            BBVA_ID: 0.9,
            SHARED_PRESET: 0.8,
        }
        assert after_snapshot["state"]["pendingRelab"] == [BBVA_ID]

        second_apply = await cleanup._run(
            cleanup._parse_args(["--account-id", account_id, "--apply"])
        )
        assert second_apply["mode"] == "apply"
        assert second_apply["applied"] is False
        assert second_apply["changePlan"]["deleteCount"] == 0
        assert second_apply["reconciliation"] is None
        assert _db_events(url, account_id) == expected_preserved_ids
        final_snapshot = _db_snapshot(url, account_id)
        assert final_snapshot == after_snapshot

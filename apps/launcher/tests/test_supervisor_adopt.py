"""Reenganche de la APP si el lanzador abortó y el stack siguió vivo."""

from __future__ import annotations

import json

from bolsa_launcher.paths import REPO_ROOT
from bolsa_launcher.supervisor import Supervisor

REPO_CMD = f"node {REPO_ROOT / 'scripts' / 'run-dev.mjs'}"


def _manifest(pid: int, created_at: str = "111") -> str:
    return json.dumps(
        {
            "session_id": "sess-1",
            "pid": pid,
            "created_at": created_at,
            "repo_root": str(REPO_ROOT.resolve()),
            "command": REPO_CMD,
            "child_pids": [],
            "log": "",
            "at": "2026-12-23T08:34:37+00:00",
        }
    )


def test_try_adopt_owned_from_saved_pid(monkeypatch, tmp_path) -> None:
    owned = tmp_path / "launcher-owned.json"
    owned.write_text(_manifest(4242), encoding="utf-8")
    monkeypatch.setattr("bolsa_launcher.supervisor.OWNED_FILE", owned)
    monkeypatch.setattr("bolsa_launcher.supervisor.pid_alive", lambda pid: pid == 4242)
    monkeypatch.setattr("bolsa_launcher.supervisor.process_created_at", lambda pid: "111" if pid == 4242 else "")
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.process_parent_and_command",
        lambda pid: (1, REPO_CMD) if pid == 4242 else (None, ""),
    )
    monkeypatch.setattr("bolsa_launcher.supervisor.list_this_repo_run_dev", lambda: [])
    monkeypatch.setattr("bolsa_launcher.supervisor.list_descendant_identities", lambda _pid: [])

    supervisor = Supervisor()

    assert supervisor.owned_app_running is True
    assert supervisor._owned_pid == 4242
    assert "reenganchada" in supervisor.last_message.lower()


def test_try_adopt_orphan_when_parent_is_dead(monkeypatch, tmp_path) -> None:
    owned = tmp_path / "launcher-owned.json"
    monkeypatch.setattr("bolsa_launcher.supervisor.OWNED_FILE", owned)
    monkeypatch.setattr("bolsa_launcher.supervisor.pid_alive", lambda pid: pid == 20656)
    monkeypatch.setattr("bolsa_launcher.supervisor.process_created_at", lambda _pid: "222")
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.process_parent_and_command",
        lambda pid: (10760, REPO_CMD) if pid == 20656 else (None, ""),
    )
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.list_this_repo_run_dev",
        lambda: [(20656, 10760, REPO_CMD)],
    )
    monkeypatch.setattr("bolsa_launcher.supervisor.list_descendant_identities", lambda _pid: [])

    supervisor = Supervisor()

    assert supervisor.owned_app_running is True
    assert supervisor._owned_pid == 20656
    assert owned.exists()
    assert "huérfana" in supervisor.last_message.lower() or "huerfana" in supervisor.last_message.lower()


def test_does_not_adopt_foreign_run_dev_with_live_parent(monkeypatch, tmp_path) -> None:
    owned = tmp_path / "launcher-owned.json"
    monkeypatch.setattr("bolsa_launcher.supervisor.OWNED_FILE", owned)
    monkeypatch.setattr("bolsa_launcher.supervisor.pid_alive", lambda pid: pid in {20656, 999})
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.list_this_repo_run_dev",
        lambda: [(20656, 999, REPO_CMD)],
    )

    supervisor = Supervisor()

    assert supervisor.owned_app_running is False
    assert supervisor._owned_pid is None
    assert not owned.exists()


def test_does_not_adopt_reused_pid(monkeypatch, tmp_path) -> None:
    owned = tmp_path / "launcher-owned.json"
    owned.write_text(_manifest(4242, created_at="111"), encoding="utf-8")
    monkeypatch.setattr("bolsa_launcher.supervisor.OWNED_FILE", owned)
    monkeypatch.setattr("bolsa_launcher.supervisor.pid_alive", lambda pid: pid == 4242)
    monkeypatch.setattr("bolsa_launcher.supervisor.process_created_at", lambda _pid: "999")
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.process_parent_and_command",
        lambda _pid: (1, REPO_CMD),
    )
    monkeypatch.setattr("bolsa_launcher.supervisor.list_this_repo_run_dev", lambda: [])

    supervisor = Supervisor()

    assert supervisor.owned_app_running is False
    assert supervisor._owned_pid is None


def test_does_not_adopt_incomplete_manifest(monkeypatch, tmp_path) -> None:
    owned = tmp_path / "launcher-owned.json"
    owned.write_text(json.dumps({"pid": 4242, "repo_root": str(REPO_ROOT.resolve())}), encoding="utf-8")
    monkeypatch.setattr("bolsa_launcher.supervisor.OWNED_FILE", owned)
    monkeypatch.setattr("bolsa_launcher.supervisor.pid_alive", lambda pid: pid == 4242)
    monkeypatch.setattr("bolsa_launcher.supervisor.process_created_at", lambda _pid: "111")
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.process_parent_and_command",
        lambda _pid: (1, REPO_CMD),
    )
    monkeypatch.setattr("bolsa_launcher.supervisor.list_this_repo_run_dev", lambda: [])

    supervisor = Supervisor()

    assert supervisor.owned_app_running is False
    assert supervisor._owned_pid is None
    assert not owned.exists()


def test_does_not_adopt_corrupt_manifest(monkeypatch, tmp_path) -> None:
    owned = tmp_path / "launcher-owned.json"
    owned.write_text("{no-json", encoding="utf-8")
    monkeypatch.setattr("bolsa_launcher.supervisor.OWNED_FILE", owned)
    monkeypatch.setattr("bolsa_launcher.supervisor.list_this_repo_run_dev", lambda: [])

    supervisor = Supervisor()

    assert supervisor.owned_app_running is False
    assert supervisor._owned_pid is None
    assert not owned.exists()


def test_does_not_adopt_sibling_repo_path(monkeypatch, tmp_path) -> None:
    owned = tmp_path / "launcher-owned.json"
    sibling_cmd = f"node {REPO_ROOT.resolve()}_old\\scripts\\run-dev.mjs"
    owned.write_text(
        json.dumps(
            {
                "session_id": "sess-1",
                "pid": 4242,
                "created_at": "111",
                "repo_root": str(REPO_ROOT.resolve()),
                "command": sibling_cmd,
                "child_pids": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("bolsa_launcher.supervisor.OWNED_FILE", owned)
    monkeypatch.setattr("bolsa_launcher.supervisor.pid_alive", lambda pid: pid == 4242)
    monkeypatch.setattr("bolsa_launcher.supervisor.process_created_at", lambda _pid: "111")
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.process_parent_and_command",
        lambda _pid: (1, sibling_cmd),
    )
    monkeypatch.setattr("bolsa_launcher.supervisor.list_this_repo_run_dev", lambda: [])

    supervisor = Supervisor()

    assert supervisor.owned_app_running is False
    assert supervisor._owned_pid is None


def test_does_not_adopt_other_repo_orphan(monkeypatch, tmp_path) -> None:
    owned = tmp_path / "launcher-owned.json"
    other_cmd = r"node C:\otra\copia\scripts\run-dev.mjs"
    monkeypatch.setattr("bolsa_launcher.supervisor.OWNED_FILE", owned)
    monkeypatch.setattr("bolsa_launcher.supervisor.pid_alive", lambda pid: pid == 20656)
    monkeypatch.setattr("bolsa_launcher.supervisor.list_this_repo_run_dev", lambda: [])
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.process_parent_and_command",
        lambda _pid: (1, other_cmd),
    )

    supervisor = Supervisor()

    assert supervisor.owned_app_running is False
    assert supervisor._owned_pid is None
    assert not owned.exists()

"""Parada: protocolo, legado e identidad antes de taskkill."""

from __future__ import annotations

import json

from bolsa_launcher.paths import REPO_ROOT
from bolsa_launcher.supervisor import Supervisor

REPO_CMD = f"node {REPO_ROOT / 'scripts' / 'run-dev.mjs'}"


def _owned_supervisor(monkeypatch, tmp_path, *, protocol: bool) -> tuple[Supervisor, dict[str, int]]:
    supervisor = Supervisor()
    supervisor._owned_pid = 4242
    supervisor._owned_created_at = "111"
    supervisor._owned_command = REPO_CMD
    supervisor._session_id = "sess-1"
    supervisor._child_records = []
    supervisor._child_pids = []
    state = {"alive": True, "created": "111", "kills": 0}

    monkeypatch.setattr("bolsa_launcher.supervisor.pid_alive", lambda pid: pid == 4242 and state["alive"])
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.process_created_at",
        lambda pid: state["created"] if pid == 4242 else "",
    )
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.process_parent_and_command",
        lambda pid: (1, REPO_CMD) if pid == 4242 else (None, ""),
    )
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.is_this_repo_run_dev",
        lambda pid, require_repo_path=True: pid == 4242,
    )
    monkeypatch.setattr("bolsa_launcher.supervisor.time.sleep", lambda _s: None)

    def fake_kill(pid: int) -> None:
        state["kills"] += 1
        if pid == 4242:
            state["alive"] = False

    monkeypatch.setattr("bolsa_launcher.supervisor.kill_tree", fake_kill)

    dev_status = tmp_path / "dev.json"
    if protocol:
        dev_status.write_text(
            json.dumps({"pid": 4242, "stop_protocol": 1, "status": "ready"}),
            encoding="utf-8",
        )
    monkeypatch.setattr("bolsa_launcher.supervisor.DEV_STATUS", dev_status)
    return supervisor, state


def test_ordered_stop_does_not_kill_when_identity_changes(monkeypatch, tmp_path) -> None:
    supervisor, state = _owned_supervisor(monkeypatch, tmp_path, protocol=True)

    def wait_until_gone(pid, children, timeout_s):
        del pid, children, timeout_s
        state["created"] = "999"
        return False

    supervisor._wait_until_gone = wait_until_gone  # type: ignore[method-assign]

    ok, detail = supervisor.stop_app()

    assert ok is False
    assert "identidad" in detail.lower()
    assert state["kills"] == 0
    assert state["alive"] is True


def test_legacy_stack_does_not_claim_ordered_stop(monkeypatch, tmp_path) -> None:
    supervisor, state = _owned_supervisor(monkeypatch, tmp_path, protocol=False)
    requested = {"count": 0}

    def request_ordered_stop(pid: int) -> None:
        del pid
        requested["count"] += 1

    supervisor._request_ordered_stop = request_ordered_stop  # type: ignore[method-assign]

    ok, detail = supervisor.stop_app()

    assert ok is True, detail
    assert requested["count"] == 0
    assert state["kills"] == 1
    assert "parada_forzada_legacy" in detail


def test_legacy_timeout_does_not_kill_unproven_identity(monkeypatch, tmp_path) -> None:
    supervisor, state = _owned_supervisor(monkeypatch, tmp_path, protocol=False)
    state["created"] = "999"

    ok, detail = supervisor.stop_app()

    assert state["kills"] == 0
    assert ok is True or "identidad" in detail.lower() or "PID guardado" in detail


def test_protocol_stack_requests_ordered_stop(monkeypatch, tmp_path) -> None:
    supervisor, state = _owned_supervisor(monkeypatch, tmp_path, protocol=True)
    requested = {"payload": None}

    def request_ordered_stop(pid: int) -> None:
        requested["payload"] = pid
        state["alive"] = False

    supervisor._request_ordered_stop = request_ordered_stop  # type: ignore[method-assign]
    supervisor._wait_until_gone = lambda pid, children, timeout_s: True  # type: ignore[method-assign]

    ok, detail = supervisor.stop_app()

    assert ok is True, detail
    assert requested["payload"] == 4242
    assert state["kills"] == 0
    assert "parada_ordenada" in detail

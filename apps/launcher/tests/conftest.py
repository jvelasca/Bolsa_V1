"""Aísla los tests del lanzador del stack real en marcha."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

LAUNCHER_DIR = Path(__file__).resolve().parents[1]
if str(LAUNCHER_DIR) not in sys.path:
    sys.path.insert(0, str(LAUNCHER_DIR))


@pytest.fixture(autouse=True)
def isolate_launcher_files(monkeypatch, tmp_path):
    owned = tmp_path / "launcher-owned.json"
    stop = tmp_path / "launcher-stop.request"
    dev_status = tmp_path / "dev.json"
    monkeypatch.setattr("bolsa_launcher.supervisor.OWNED_FILE", owned)
    monkeypatch.setattr("bolsa_launcher.supervisor.STOP_REQUEST_FILE", stop)
    monkeypatch.setattr("bolsa_launcher.supervisor.DEV_STATUS", dev_status)
    monkeypatch.setattr("bolsa_launcher.supervisor.list_this_repo_run_dev", lambda: [])
    monkeypatch.setattr("bolsa_launcher.supervisor.list_descendant_identities", lambda _pid: [])
    return owned

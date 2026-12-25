"""La sonda no muta la propiedad mientras hay una operación exclusiva."""

from __future__ import annotations

import threading

from bolsa_launcher.probes import ProbeSnapshot
from bolsa_launcher.supervisor import Supervisor


def test_probe_thread_does_not_refresh_child_during_exclusive(monkeypatch) -> None:
    supervisor = Supervisor()
    supervisor._owned_pid = 4242
    called = {"refresh": 0}

    def fake_refresh() -> None:
        called["refresh"] += 1

    supervisor._refresh_child_locked = fake_refresh  # type: ignore[method-assign]
    monkeypatch.setattr("bolsa_launcher.supervisor.snapshot", lambda: ProbeSnapshot())

    assert supervisor.begin_exclusive() is True

    def probe() -> None:
        supervisor.current_snapshot()

    worker = threading.Thread(target=probe)
    worker.start()
    worker.join(timeout=5)

    assert called["refresh"] == 0
    supervisor.end_exclusive()

    supervisor.current_snapshot()
    assert called["refresh"] == 1


def test_hold_mutations_blocks_probe_refresh(monkeypatch) -> None:
    supervisor = Supervisor()
    called = {"refresh": 0}

    def fake_refresh() -> None:
        called["refresh"] += 1

    supervisor._refresh_child_locked = fake_refresh  # type: ignore[method-assign]
    monkeypatch.setattr("bolsa_launcher.supervisor.snapshot", lambda: ProbeSnapshot())
    supervisor.hold_mutations(True)
    supervisor.current_snapshot()
    assert called["refresh"] == 0

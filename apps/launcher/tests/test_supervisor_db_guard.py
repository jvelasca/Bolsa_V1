"""PostgreSQL no se detiene mientras la APP o un stack sigan vivos."""

from __future__ import annotations

from bolsa_launcher.probes import ProbeSnapshot
from bolsa_launcher.supervisor import Supervisor


def test_stop_db_refuses_when_owned_app_running(monkeypatch) -> None:
    supervisor = Supervisor()
    monkeypatch.setattr(type(supervisor), "owned_app_running", property(lambda _self: True))
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.which_docker",
        lambda: (_ for _ in ()).throw(AssertionError("no docker")),
    )

    ok, detail = supervisor.stop_db()

    assert ok is False
    assert "APP propia" in detail


def test_stop_db_refuses_when_foreign_stack_running(monkeypatch) -> None:
    supervisor = Supervisor()
    monkeypatch.setattr(type(supervisor), "owned_app_running", property(lambda _self: False))
    monkeypatch.setattr(supervisor, "refresh_child", lambda: None)
    monkeypatch.setattr(supervisor, "current_snapshot", lambda: ProbeSnapshot(api_up=True))
    monkeypatch.setattr(
        "bolsa_launcher.supervisor.which_docker",
        lambda: (_ for _ in ()).throw(AssertionError("no docker")),
    )

    ok, detail = supervisor.stop_db()

    assert ok is False
    assert "stack" in detail.lower()

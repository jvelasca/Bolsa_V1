"""El actualizador no muta si la APP no se detuvo o hay stack ajeno."""

from __future__ import annotations

from bolsa_launcher.probes import ProbeSnapshot
from bolsa_launcher.supervisor import Supervisor
from bolsa_launcher.updater import run_update


def test_update_aborts_when_foreign_stack_running(monkeypatch) -> None:
    supervisor = Supervisor()
    monkeypatch.setattr(
        supervisor,
        "current_snapshot",
        lambda: ProbeSnapshot(api_up=True),
    )
    monkeypatch.setattr(type(supervisor), "owned_app_running", property(lambda _self: False))
    called = {"install": 0}

    def fake_run(args, timeout=120):
        del timeout
        called["install"] += 1
        raise AssertionError(f"no debía ejecutar {args}")

    monkeypatch.setattr("bolsa_launcher.updater.run_captured", fake_run)

    ok, detail = run_update(supervisor)

    assert ok is False
    assert "stack ajeno" in detail
    assert called["install"] == 0


def test_update_aborts_when_stop_app_fails(monkeypatch) -> None:
    supervisor = Supervisor()
    monkeypatch.setattr(
        supervisor,
        "current_snapshot",
        lambda: ProbeSnapshot(),
    )
    monkeypatch.setattr(type(supervisor), "owned_app_running", property(lambda _self: True))
    monkeypatch.setattr(supervisor, "stop_app", lambda: (False, "no se detuvo"))
    monkeypatch.setattr(
        "bolsa_launcher.updater.run_captured",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no install")),
    )

    ok, detail = run_update(supervisor)

    assert ok is False
    assert "no se detuvo" in detail
    assert "No se instala ni se migra" in detail


def test_update_aborts_when_stack_still_running_after_stop(monkeypatch) -> None:
    supervisor = Supervisor()
    monkeypatch.setattr(supervisor, "current_snapshot", lambda: ProbeSnapshot())
    monkeypatch.setattr(supervisor, "refresh_child", lambda: None)
    monkeypatch.setattr(type(supervisor), "owned_app_running", property(lambda _self: True))
    monkeypatch.setattr(supervisor, "stop_app", lambda: (True, "APP detenida"))
    monkeypatch.setattr(
        "bolsa_launcher.updater.run_captured",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no install")),
    )

    ok, detail = run_update(supervisor)

    assert ok is False
    assert "Sigue habiendo un stack" in detail

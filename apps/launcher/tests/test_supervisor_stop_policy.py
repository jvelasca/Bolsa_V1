"""Política de parada: no tocar la BD si la APP no se pudo detener."""

from __future__ import annotations

from bolsa_launcher.supervisor import Supervisor

FOREIGN_APP = (
    "Hay una APP en marcha que este lanzador no arrancó. "
    "Detén esa sesión (F5 / terminal) o usa Liberar puertos."
)


def _supervisor_with_stop(
    *,
    stop_ok: bool,
) -> tuple[Supervisor, dict[str, int]]:
    supervisor = Supervisor()
    calls = {"stop_db": 0, "start_db": 0, "start_app": 0, "wait": 0}

    def stop_app() -> tuple[bool, str]:
        if stop_ok:
            return True, "APP detenida. La BD sigue en marcha."
        return False, FOREIGN_APP

    def stop_db(*, include_ollama: bool = True) -> tuple[bool, str]:
        calls["stop_db"] += 1
        calls["include_ollama"] = int(include_ollama)
        return True, "bolsa-postgres detenido"

    def start_db() -> tuple[bool, str]:
        calls["start_db"] += 1
        return True, "BD lista"

    def start_app() -> tuple[bool, str]:
        calls["start_app"] += 1
        return True, "Stack lanzado"

    def wait_until_ready(timeout_s: int = 180) -> tuple[bool, str]:
        del timeout_s
        calls["wait"] += 1
        return True, "APP lista"

    supervisor.stop_app = stop_app  # type: ignore[method-assign]
    supervisor.stop_db = stop_db  # type: ignore[method-assign]
    supervisor.start_db = start_db  # type: ignore[method-assign]
    supervisor.start_app = start_app  # type: ignore[method-assign]
    supervisor.wait_until_ready = wait_until_ready  # type: ignore[method-assign]
    return supervisor, calls


def test_restart_app_does_not_stop_db_when_stop_app_fails(monkeypatch) -> None:
    monkeypatch.setattr("bolsa_launcher.supervisor.time.sleep", lambda _s: None)
    supervisor, calls = _supervisor_with_stop(stop_ok=False)

    ok, detail = supervisor.restart_app()

    assert ok is False
    assert detail == FOREIGN_APP
    assert calls["stop_db"] == 0
    assert calls["start_db"] == 0
    assert calls["start_app"] == 0
    assert calls["wait"] == 0


def test_stop_all_does_not_stop_db_when_stop_app_fails() -> None:
    supervisor, calls = _supervisor_with_stop(stop_ok=False)

    ok, detail = supervisor.stop_all()

    assert ok is False
    assert FOREIGN_APP in detail
    assert "BD se deja en marcha" in detail
    assert calls["stop_db"] == 0
    assert supervisor.last_message == detail


def test_restart_app_stops_db_when_stop_app_succeeds(monkeypatch) -> None:
    monkeypatch.setattr("bolsa_launcher.supervisor.time.sleep", lambda _s: None)
    supervisor, calls = _supervisor_with_stop(stop_ok=True)

    ok, detail = supervisor.restart_app()

    assert ok is True
    assert detail == "APP lista"
    assert calls["stop_db"] == 1
    assert calls["include_ollama"] == 0
    assert calls["start_db"] == 1
    assert calls["start_app"] == 1
    assert calls["wait"] == 1


def test_stop_all_stops_db_when_stop_app_succeeds() -> None:
    supervisor, calls = _supervisor_with_stop(stop_ok=True)

    ok, detail = supervisor.stop_all()

    assert ok is True
    assert "APP detenida" in detail
    assert "bolsa-postgres detenido" in detail
    assert calls["stop_db"] == 1
    assert calls["include_ollama"] == 1
    assert supervisor.last_message == "APP y BD detenidas."


def test_restart_server_aborts_when_stop_app_fails(monkeypatch) -> None:
    monkeypatch.setattr("bolsa_launcher.supervisor.time.sleep", lambda _s: None)
    supervisor, calls = _supervisor_with_stop(stop_ok=False)

    ok, detail = supervisor.restart_server()

    assert ok is False
    assert detail == FOREIGN_APP
    assert calls["start_app"] == 0
    assert calls["wait"] == 0
    assert calls["stop_db"] == 0

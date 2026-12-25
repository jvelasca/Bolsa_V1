"""Heartbeats: PID vivo, reloj y marcas futuras."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from bolsa_launcher.probes import _heartbeat_fresh


def _payload(*, age_s: float, pid: int = 50) -> dict[str, object]:
    stamp = datetime.now(timezone.utc) - timedelta(seconds=age_s)
    return {"pid": pid, "at": stamp.isoformat()}


def test_heartbeat_fresh_requires_live_pid(monkeypatch) -> None:
    monkeypatch.setattr("bolsa_launcher.probes.pid_alive", lambda pid: pid == 50)
    assert _heartbeat_fresh(_payload(age_s=2, pid=50)) is True
    assert _heartbeat_fresh(_payload(age_s=2, pid=51)) is False


def test_heartbeat_rejects_future_stamp(monkeypatch) -> None:
    monkeypatch.setattr("bolsa_launcher.probes.pid_alive", lambda _pid: True)
    future = datetime.now(timezone.utc) + timedelta(seconds=30)
    assert _heartbeat_fresh({"pid": 50, "at": future.isoformat()}) is False


def test_heartbeat_rejects_stale(monkeypatch) -> None:
    monkeypatch.setattr("bolsa_launcher.probes.pid_alive", lambda _pid: True)
    assert _heartbeat_fresh(_payload(age_s=45, pid=50)) is False


def test_heartbeat_allows_small_clock_skew(monkeypatch) -> None:
    monkeypatch.setattr("bolsa_launcher.probes.pid_alive", lambda _pid: True)
    slightly_future = datetime.now(timezone.utc) + timedelta(seconds=1)
    assert _heartbeat_fresh({"pid": 50, "at": slightly_future.isoformat()}) is True

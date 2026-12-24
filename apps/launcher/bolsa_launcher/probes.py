"""Sondas de salud: puertos, HTTP, Docker y PostgreSQL."""

from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from bolsa_launcher.commands import pid_alive, run_captured, which_docker
from bolsa_launcher.paths import (
    AGENT_LOGS_DIR,
    ALEMBIC_VERSIONS_DIR,
    API_HEALTH_URL,
    API_PORT,
    API_READY_URL,
    DEV_STATUS,
    ENV_FILE,
    OLLAMA_PORT,
    PG_PORT,
    REPO_ROOT,
    WEB_PORT,
    WEB_URL,
    WORKER_STATUS_URL,
    XTB_PORT,
)


@dataclass
class ProbeSnapshot:
    docker_cli: bool = False
    docker_daemon: bool = False
    docker_autostart: bool | None = None
    postgres_ready: bool = False
    ollama_up: bool = False
    api_up: bool = False
    api_ready: bool = False
    web_up: bool = False
    xtb_up: bool = False
    api_port_busy: bool = False
    web_port_busy: bool = False
    xtb_port_busy: bool = False
    health_status: str = "parado"
    health_detail: str = ""
    last_stop_reason: str = ""
    alembic: str = ""
    components: dict[str, str] = field(default_factory=dict)
    scheduler_alive: bool = False
    queue_alive: bool = False
    scheduler_pid: int | None = None
    queue_pid: int | None = None
    scheduler_pid_alive: bool = False
    queue_pid_alive: bool = False
    scheduler_heartbeat_fresh: bool = False
    queue_heartbeat_fresh: bool = False
    alembic_head: str = ""
    dia_d_worker_enabled: bool = False
    dia_d_can_process: bool = False
    dia_d_reason: str = ""
    auto_sim_enabled: bool = False
    paper_enabled: bool = False
    activation_allowed: bool = False


def port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def http_get(url: str, timeout: float = 2.5) -> tuple[bool, int, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            return True, int(response.status), body
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace") if error.fp else ""
        return False, int(error.code), body
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return False, 0, str(error)


def docker_autostart_enabled() -> bool | None:
    settings = Path.home() / "AppData" / "Roaming" / "Docker" / "settings-store.json"
    if not settings.exists():
        return None
    try:
        data = json.loads(settings.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    value = data.get("AutoStart")
    if isinstance(value, bool):
        return value
    return None


_ALEMBIC_CACHE: tuple[float, str] = (0.0, "")


def docker_daemon_up() -> bool:
    docker = which_docker()
    if not docker:
        return False
    result = run_captured([docker, "ps", "-q"], timeout=4)
    return result.returncode == 0


def postgres_ready() -> bool:
    if not port_open(PG_PORT):
        return False
    docker = which_docker()
    if not docker:
        return True
    result = run_captured(
        [docker, "exec", "bolsa-postgres", "pg_isready", "-U", "bolsa", "-d", "bolsa_v1"],
        timeout=4,
    )
    return result.returncode == 0


def alembic_revision() -> str:
    global _ALEMBIC_CACHE
    now = time.time()
    cached_at, cached = _ALEMBIC_CACHE
    if cached and now - cached_at < 15:
        return cached
    docker = which_docker()
    if not docker or not postgres_ready():
        return ""
    result = run_captured(
        [
            docker,
            "exec",
            "bolsa-postgres",
            "psql",
            "-U",
            "bolsa",
            "-d",
            "bolsa_v1",
            "-t",
            "-A",
            "-c",
            "SELECT version_num FROM alembic_version;",
        ],
        timeout=8,
    )
    if result.returncode != 0:
        return ""
    value = (result.stdout or "").strip()
    _ALEMBIC_CACHE = (now, value)
    return value


HEARTBEAT_TTL_SECONDS = 20.0
HEARTBEAT_CLOCK_SKEW_SECONDS = 2.0


def _read_heartbeat(role: str) -> dict[str, object] | None:
    path = AGENT_LOGS_DIR / f"{role}-heartbeat.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _heartbeat_pid(payload: dict[str, object] | None) -> int | None:
    if not payload:
        return None
    raw = payload.get("pid")
    if isinstance(raw, int):
        return raw if raw > 0 else None
    if isinstance(raw, str) and raw.isdigit():
        value = int(raw)
        return value if value > 0 else None
    return None


def _heartbeat_fresh(payload: dict[str, object] | None) -> bool:
    if not payload:
        return False
    stamp = str(payload.get("at") or "").strip()
    if not stamp:
        return False
    try:
        at = datetime_from_iso(stamp)
    except ValueError:
        return False
    age = time.time() - at
    if age < -HEARTBEAT_CLOCK_SKEW_SECONDS:
        return False
    if age < 0:
        age = 0.0
    if age > HEARTBEAT_TTL_SECONDS:
        return False
    pid = _heartbeat_pid(payload)
    if pid is None or not pid_alive(pid):
        return False
    return True


def alembic_head_revision() -> str:
    if not ALEMBIC_VERSIONS_DIR.exists():
        return ""
    revisions: dict[str, str | None] = {}
    for path in ALEMBIC_VERSIONS_DIR.glob("*.py"):
        revision = ""
        down: str | None = None
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("revision ="):
                revision = stripped.split("=", 1)[1].strip().strip("\"'")
            elif stripped.startswith("down_revision ="):
                raw = stripped.split("=", 1)[1].strip()
                down = None if raw in {"None", "none"} else raw.strip("\"'")
        if revision:
            revisions[revision] = down
    downs = {down for down in revisions.values() if down}
    heads = [rev for rev in revisions if rev not in downs]
    if len(heads) == 1:
        return heads[0]
    return heads[0] if heads else ""


def datetime_from_iso(stamp: str) -> float:
    from datetime import datetime

    parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return parsed.timestamp()


def _env_flag(name: str, default: str = "") -> str:
    value = os_environ_get(name)
    if value is not None and str(value).strip():
        return str(value).strip()
    if ENV_FILE.exists():
        try:
            for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
                trimmed = line.strip()
                if not trimmed or trimmed.startswith("#") or "=" not in trimmed:
                    continue
                key, raw = trimmed.split("=", 1)
                if key.strip() == name:
                    return raw.strip().strip('"').strip("'")
        except OSError:
            return default
    return default


def os_environ_get(name: str) -> str | None:
    import os

    if name in os.environ:
        return os.environ.get(name)
    return None


def _truthy(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def last_dev_reason() -> str:
    if not DEV_STATUS.exists():
        return ""
    try:
        data = json.loads(DEV_STATUS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    reason = data.get("reason") or data.get("status") or ""
    return str(reason)


def snapshot() -> ProbeSnapshot:
    docker = which_docker()
    snap = ProbeSnapshot()
    snap.docker_cli = docker is not None
    snap.docker_daemon = docker_daemon_up()
    snap.docker_autostart = docker_autostart_enabled()
    snap.postgres_ready = postgres_ready()
    snap.ollama_up = port_open(OLLAMA_PORT)
    snap.api_port_busy = port_open(API_PORT)
    snap.web_port_busy = port_open(WEB_PORT)
    snap.xtb_port_busy = port_open(XTB_PORT)
    ok, status, body = http_get(API_HEALTH_URL)
    snap.api_up = ok and status == 200
    if snap.api_up:
        try:
            payload = json.loads(body)
            snap.health_status = str(payload.get("status") or "ok")
            components = payload.get("components") or {}
            if isinstance(components, dict):
                snap.components = {
                    str(name): str((item or {}).get("status") or "")
                    for name, item in components.items()
                    if isinstance(item, dict)
                }
        except json.JSONDecodeError:
            snap.health_status = "ok"
    ready_ok, ready_status, ready_body = http_get(API_READY_URL)
    snap.api_ready = False
    if ready_ok and ready_status == 200:
        try:
            ready_payload = json.loads(ready_body)
            snap.api_ready = str(ready_payload.get("status") or "") == "ready"
        except json.JSONDecodeError:
            snap.api_ready = False
    web_ok, web_status, _ = http_get(WEB_URL)
    snap.web_up = web_ok and web_status < 500
    snap.xtb_up = snap.xtb_port_busy
    snap.last_stop_reason = last_dev_reason()
    scheduler_hb = _read_heartbeat("scheduler")
    queue_hb = _read_heartbeat("queue")
    snap.scheduler_pid = _heartbeat_pid(scheduler_hb)
    snap.queue_pid = _heartbeat_pid(queue_hb)
    snap.scheduler_pid_alive = bool(snap.scheduler_pid and pid_alive(snap.scheduler_pid))
    snap.queue_pid_alive = bool(snap.queue_pid and pid_alive(snap.queue_pid))
    snap.scheduler_heartbeat_fresh = _heartbeat_fresh(scheduler_hb)
    snap.queue_heartbeat_fresh = _heartbeat_fresh(queue_hb)
    snap.scheduler_alive = snap.scheduler_heartbeat_fresh
    snap.queue_alive = snap.queue_heartbeat_fresh
    snap.alembic_head = alembic_head_revision()
    worker_ok, worker_status, worker_body = http_get(WORKER_STATUS_URL)
    if worker_ok and worker_status == 200:
        try:
            worker_payload = json.loads(worker_body)
            snap.dia_d_worker_enabled = bool(worker_payload.get("workerEnabled"))
            snap.dia_d_can_process = worker_payload.get("canProcess") is True
            snap.dia_d_reason = str(worker_payload.get("reason") or "")
            snap.activation_allowed = worker_payload.get("activationAllowed") is True
        except json.JSONDecodeError:
            snap.dia_d_reason = "worker-status ilegible"
    else:
        snap.dia_d_worker_enabled = _truthy(_env_flag("DIA_D_SIM_RUN_WORKER_ENABLED", "false"))
        snap.dia_d_reason = "worker-status no disponible"
    snap.auto_sim_enabled = _truthy(_env_flag("AUTO_SIMULATION_WORKER_ENABLED", "0"))
    snap.paper_enabled = _truthy(_env_flag("PAPER_D_EXECUTE", "0"))
    if snap.postgres_ready:
        snap.alembic = alembic_revision()
    if not snap.api_up and snap.api_port_busy:
        snap.health_detail = "Puerto 8000 ocupado pero /api/health no responde"
    return snap


def stack_already_running(snap: ProbeSnapshot) -> bool:
    return snap.api_up or snap.web_up or snap.api_port_busy or snap.web_port_busy


def repo_root() -> str:
    return str(REPO_ROOT)

"""Latido durable de procesos scheduler y cola.

La API HTTP no ejecuta esos procesos. El fail-closed de DÍA-D y la readiness
del lanzador necesitan saber si el consumidor está vivo, no solo si el flag
de entorno está encendido.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HEARTBEAT_TTL_SECONDS = 20.0
HEARTBEAT_INTERVAL_SECONDS = 5.0

def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for candidate in (here, *here.parents):
        if (candidate / "package.json").is_file() and (candidate / "apps").is_dir():
            return candidate
    return here.parents[4]


def heartbeat_dir() -> Path:
    override = (os.environ.get("BOLSA_PROCESS_HEARTBEAT_DIR") or "").strip()
    if override:
        return Path(override)
    return _repo_root() / "logs" / "agent"


def heartbeat_path(role: str) -> Path:
    safe = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in role)
    return heartbeat_dir() / f"{safe}-heartbeat.json"


def write_process_heartbeat(role: str, payload: dict[str, Any]) -> Path:
    directory = heartbeat_dir()
    directory.mkdir(parents=True, exist_ok=True)
    body = {
        "role": role,
        "pid": os.getpid(),
        "at": datetime.now(tz=UTC).isoformat(),
        **payload,
    }
    path = heartbeat_path(role)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=True), encoding="utf-8")
    tmp.replace(path)
    return path


def read_process_heartbeat(role: str) -> dict[str, Any] | None:
    path = heartbeat_path(role)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def heartbeat_age_seconds(payload: dict[str, Any] | None) -> float | None:
    if not payload:
        return None
    stamp = str(payload.get("at") or "").strip()
    if not stamp:
        return None
    try:
        at = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    return max(0.0, (datetime.now(tz=UTC) - at).total_seconds())


def heartbeat_is_fresh(
    payload: dict[str, Any] | None,
    *,
    ttl_seconds: float = HEARTBEAT_TTL_SECONDS,
) -> bool:
    age = heartbeat_age_seconds(payload)
    return age is not None and age <= ttl_seconds


def dia_d_sim_worker_status() -> dict[str, Any]:
    """Estado fail-closed del consumidor de runs DÍA-D."""
    from bolsa_infrastructure.config import get_settings

    settings = get_settings()
    flag_enabled = bool(settings.dia_d_sim_run_worker_enabled)
    scheduler = read_process_heartbeat("scheduler")
    scheduler_alive = heartbeat_is_fresh(scheduler)
    worker_running = bool(scheduler and scheduler.get("diaDWorkerRunning") is True)
    can_process = flag_enabled and scheduler_alive and worker_running
    if not flag_enabled:
        reason = "dia_d_worker_disabled"
        message = (
            "El worker de simulacion DIA-D esta apagado "
            "(DIA_D_SIM_RUN_WORKER_ENABLED=false)."
        )
    elif not scheduler_alive:
        reason = "scheduler_heartbeat_missing"
        message = "El proceso scheduler no declara un latido reciente."
    elif not worker_running:
        reason = "dia_d_worker_not_running"
        message = "El scheduler esta vivo, pero el worker DIA-D no esta procesando."
    else:
        reason = "ok"
        message = "Worker DIA-D habilitado y con latido reciente."
    return {
        "schemaVersion": "dia-d-sim-worker-status-v1",
        "workerEnabled": flag_enabled,
        "schedulerAlive": scheduler_alive,
        "workerRunning": worker_running,
        "canProcess": can_process,
        "reason": reason,
        "message": message,
        "schedulerHeartbeatAt": None if not scheduler else scheduler.get("at"),
        "activationAllowed": False,
    }

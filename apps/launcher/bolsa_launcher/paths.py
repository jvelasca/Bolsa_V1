"""Rutas del repositorio usadas por el lanzador."""

from __future__ import annotations

import json
from pathlib import Path

LAUNCHER_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = LAUNCHER_DIR.parents[1]
ASSETS_DIR = LAUNCHER_DIR / "assets"
ICON_PNG = ASSETS_DIR / "bolsa-launcher.png"
ICON_ICO = ASSETS_DIR / "bolsa-launcher.ico"
LOGS_DIR = REPO_ROOT / "logs"
DEV_LOGS_DIR = LOGS_DIR / "dev"
AGENT_LOGS_DIR = LOGS_DIR / "agent"
STARTUP_LOG = LOGS_DIR / "startup" / "latest.json"
DEV_STATUS = AGENT_LOGS_DIR / "dev.json"
LOCK_FILE = AGENT_LOGS_DIR / "launcher.lock"
OWNED_FILE = AGENT_LOGS_DIR / "launcher-owned.json"
STOP_REQUEST_FILE = AGENT_LOGS_DIR / "launcher-stop.request"
CRASH_LOG = AGENT_LOGS_DIR / "launcher-crash.log"
ALEMBIC_VERSIONS_DIR = REPO_ROOT / "packages" / "py" / "infrastructure" / "alembic" / "versions"
PACKAGE_JSON = REPO_ROOT / "package.json"
ENV_FILE = REPO_ROOT / ".env"

API_PORT = 8000
WEB_PORT = 5173
XTB_PORT = 3002
PG_PORT = 5432
OLLAMA_PORT = 11434

WEB_URL = f"http://localhost:{WEB_PORT}"
API_HEALTH_URL = f"http://127.0.0.1:{API_PORT}/api/health"
API_READY_URL = f"http://127.0.0.1:{API_PORT}/api/health/ready"
WORKER_STATUS_URL = f"http://127.0.0.1:{API_PORT}/api/dia-d-sim/worker-status"


def bolsa_package_version() -> str:
    try:
        data = json.loads(PACKAGE_JSON.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "desconocida"
    version = data.get("version")
    return str(version) if version else "desconocida"

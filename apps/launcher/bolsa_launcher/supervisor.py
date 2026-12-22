"""Supervisión de APP, BD y procesos del stack."""

from __future__ import annotations

import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from bolsa_launcher.commands import (
    close_logged,
    kill_tree,
    popen_logged,
    run_captured,
    which_docker,
    which_node,
    which_pnpm,
)
from bolsa_launcher.paths import AGENT_LOGS_DIR, REPO_ROOT
from bolsa_launcher.probes import ProbeSnapshot, snapshot, stack_already_running


class Supervisor:
    def __init__(self) -> None:
        self._app: subprocess.Popen[str] | None = None
        self._app_log: Path | None = None
        self.busy = False
        self.last_message = "Lanzador listo. APP y BD no se inician solas."

    @property
    def owned_app_running(self) -> bool:
        return self._app is not None and self._app.poll() is None

    def refresh_child(self) -> None:
        if self._app is not None and self._app.poll() is not None:
            close_logged(self._app)
            code = self._app.returncode
            self._app = None
            self.last_message = f"El stack se detuvo (código {code})."

    def start_db(self) -> tuple[bool, str]:
        result = run_captured([which_node(), str(REPO_ROOT / "scripts" / "db-ensure.mjs")], timeout=180)
        output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
        if result.returncode != 0:
            self.last_message = "No se pudo iniciar la BD."
            return False, output or self.last_message
        self.last_message = "BD lista (Docker + PostgreSQL + migraciones)."
        return True, output or self.last_message

    def stop_db(self, *, include_ollama: bool = True) -> tuple[bool, str]:
        docker = which_docker()
        if not docker:
            return False, "No se encontró docker."
        messages: list[str] = []
        pg = run_captured([docker, "stop", "bolsa-postgres"], timeout=60)
        messages.append((pg.stdout or pg.stderr or "").strip() or "bolsa-postgres detenido")
        if include_ollama:
            inspect = run_captured([docker, "inspect", "-f", "{{.State.Running}}", "bolsa-ollama"], timeout=15)
            if inspect.returncode == 0 and "true" in (inspect.stdout or "").lower():
                ol = run_captured([docker, "stop", "bolsa-ollama"], timeout=60)
                messages.append((ol.stdout or ol.stderr or "").strip() or "bolsa-ollama detenido")
        ok = pg.returncode == 0
        self.last_message = "BD detenida." if ok else "No se pudo detener PostgreSQL."
        return ok, "\n".join(messages)

    def start_app(self) -> tuple[bool, str]:
        self.refresh_child()
        snap = snapshot()
        if self.owned_app_running:
            return False, "La APP ya está en marcha bajo este lanzador."
        if stack_already_running(snap):
            return False, (
                "Los puertos de la APP ya están ocupados (posible F5 o pnpm dev). "
                "No se lanza un segundo stack."
            )
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
        self._app_log = AGENT_LOGS_DIR / f"launcher-dev-{stamp}.log"
        self._app = popen_logged(
            [which_node(), str(REPO_ROOT / "scripts" / "run-dev.mjs")],
            self._app_log,
        )
        self.last_message = (
            "Arrancando APP con node scripts/run-dev.mjs (API, Web y workers)…"
        )
        return True, (
            f"Stack lanzado con node scripts/run-dev.mjs (PID {self._app.pid}). "
            f"Log: {self._app_log}"
        )

    def wait_until_ready(self, timeout_s: int = 180) -> tuple[bool, str]:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            self.refresh_child()
            if self._app is not None and self._app.poll() is not None:
                return False, f"El stack salió antes de estar listo (código {self._app.returncode})."
            snap = snapshot()
            if (
                snap.api_ready
                and snap.web_up
                and snap.scheduler_alive
                and snap.queue_alive
            ):
                dia_d = "ON" if snap.dia_d_can_process else "OFF"
                self.last_message = f"APP lista. Worker DÍA-D: {dia_d}."
                return True, (
                    "API ready, Web y workers vivos. "
                    f"Worker DÍA-D {dia_d} (no se finge)."
                )
            time.sleep(2)
        return False, "Tiempo de espera agotado: la APP no llegó a /api/health/ready."

    def stop_app(self) -> tuple[bool, str]:
        self.refresh_child()
        if self._app is not None and self._app.pid:
            kill_tree(self._app.pid)
            try:
                self._app.wait(timeout=15)
            except subprocess.TimeoutExpired:
                kill_tree(self._app.pid)
            close_logged(self._app)
            self._app = None
            self.last_message = "APP detenida. La BD sigue en marcha."
            return True, self.last_message
        snap = snapshot()
        if stack_already_running(snap):
            self.last_message = (
                "Hay un stack ajeno en marcha; no se presenta como parada limpia."
            )
            return False, (
                "Hay una APP en marcha que este lanzador no arrancó. "
                "Detén esa sesión (F5 / terminal) o usa Liberar puertos."
            )
        self.last_message = "La APP ya estaba parada."
        return True, self.last_message

    def restart_server(self) -> tuple[bool, str]:
        ok, detail = self.stop_app()
        if not ok:
            return False, detail
        time.sleep(1)
        ok, detail = self.start_app()
        if not ok:
            return False, detail
        return self.wait_until_ready()

    def restart_app(self) -> tuple[bool, str]:
        self.stop_app()
        self.stop_db(include_ollama=False)
        time.sleep(1)
        ok, detail = self.start_db()
        if not ok:
            return False, detail
        ok, detail = self.start_app()
        if not ok:
            return False, detail
        return self.wait_until_ready()

    def stop_all(self) -> tuple[bool, str]:
        app_ok, app_detail = self.stop_app()
        db_ok, db_detail = self.stop_db(include_ollama=True)
        self.last_message = "APP y BD detenidas."
        return app_ok and db_ok, f"{app_detail}\n{db_detail}"

    def free_ports(self) -> tuple[bool, str]:
        result = run_captured([which_pnpm(), "doctor:fix"], timeout=60)
        output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
        return result.returncode == 0, output

    def doctor(self) -> tuple[bool, str]:
        result = run_captured([which_pnpm(), "doctor"], timeout=60)
        output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
        return result.returncode == 0, output

    def health(self) -> tuple[bool, str]:
        result = run_captured([which_pnpm(), "health"], timeout=30)
        output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
        return result.returncode == 0, output

    def dump_db(self, *, require_ready: bool = True) -> tuple[bool, str]:
        args = [which_node(), str(REPO_ROOT / "scripts" / "db-dump.mjs")]
        if require_ready:
            args.append("--require-ready")
        result = run_captured(args, timeout=180)
        output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
        return result.returncode == 0, output

    def list_backups(self) -> tuple[bool, str]:
        result = run_captured([which_pnpm(), "db:backup:list"], timeout=30)
        output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
        return result.returncode == 0, output

    def startup_report(self) -> tuple[bool, str]:
        result = run_captured([which_pnpm(), "startup:report"], timeout=30)
        output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
        return result.returncode == 0, output

    def current_snapshot(self) -> ProbeSnapshot:
        self.refresh_child()
        return snapshot()

"""Supervisión de APP, BD y procesos del stack."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from bolsa_launcher.commands import (
    close_logged,
    command_belongs_to_this_repo,
    command_has_absolute_run_dev_path,
    command_is_run_dev,
    is_this_repo_run_dev,
    kill_tree,
    list_descendant_identities,
    list_this_repo_run_dev,
    pid_alive,
    popen_logged,
    process_created_at,
    process_parent_and_command,
    run_captured,
    text_contains_repo_root,
    which_docker,
    which_node,
    which_pnpm,
)
from bolsa_launcher.paths import AGENT_LOGS_DIR, DEV_STATUS, OWNED_FILE, REPO_ROOT, STOP_REQUEST_FILE
from bolsa_launcher.probes import ProbeSnapshot, snapshot, stack_already_running

STOP_PROTOCOL_VERSION = 1


def _read_json(path: Path) -> dict[str, object]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_owned() -> dict[str, object]:
    return _read_json(OWNED_FILE)


def _as_int(value: object) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return 0


def _clear_owned() -> None:
    try:
        OWNED_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def _clear_stop_request() -> None:
    try:
        STOP_REQUEST_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def _repo_root_matches(recorded: str) -> bool:
    if not recorded:
        return False
    try:
        return Path(recorded).resolve() == REPO_ROOT.resolve()
    except OSError:
        return text_contains_repo_root(recorded) and text_contains_repo_root(str(REPO_ROOT.resolve()), recorded)


def _manifest_complete(record: dict[str, object]) -> bool:
    if not record:
        return False
    if not str(record.get("session_id") or "").strip():
        return False
    if _as_int(record.get("pid")) <= 0:
        return False
    if not str(record.get("created_at") or "").strip():
        return False
    if not str(record.get("repo_root") or "").strip():
        return False
    if not str(record.get("command") or "").strip():
        return False
    return True


def _parse_child_records(raw: object) -> list[dict[str, str]]:
    parsed: list[dict[str, str]] = []
    if not isinstance(raw, list):
        return parsed
    for item in raw:
        if isinstance(item, dict):
            pid = _as_int(item.get("pid"))
            created = str(item.get("created_at") or "")
            if pid:
                parsed.append({"pid": str(pid), "created_at": created})
            continue
        pid = _as_int(item)
        if pid:
            parsed.append({"pid": str(pid), "created_at": ""})
    return parsed


class Supervisor:
    def __init__(self) -> None:
        self._app: subprocess.Popen[str] | None = None
        self._app_log: Path | None = None
        self._owned_pid: int | None = None
        self._owned_created_at = ""
        self._owned_command = ""
        self._session_id = ""
        self._child_pids: list[int] = []
        self._child_records: list[dict[str, str]] = []
        self._lock = threading.RLock()
        self._exclusive = False
        self._exclusive_owner: int | None = None
        self._hold_mutations = False
        self.busy = False
        self.last_message = "Lanzador listo. APP y BD no se inician solas."
        self.try_adopt_owned()

    @property
    def owned_app_running(self) -> bool:
        with self._lock:
            return self._owned_pid_locked() is not None

    @property
    def exclusive(self) -> bool:
        with self._lock:
            return self._exclusive

    def begin_exclusive(self) -> bool:
        with self._lock:
            if self._exclusive:
                return False
            self._exclusive = True
            self._exclusive_owner = threading.get_ident()
            self.busy = True
            return True

    def end_exclusive(self) -> None:
        with self._lock:
            self._exclusive = False
            self._exclusive_owner = None
            self.busy = False

    def hold_mutations(self, hold: bool) -> None:
        with self._lock:
            self._hold_mutations = hold

    def supervised_state(self) -> dict[str, object]:
        with self._lock:
            return {
                "owned_pid": self._owned_pid,
                "session_id": self._session_id,
                "exclusive": self._exclusive,
                "child_pids": list(self._child_pids),
            }

    def _created_at_matches(self, pid: int, recorded: str) -> bool:
        if not recorded:
            return False
        current = process_created_at(pid)
        return bool(current) and current == recorded

    def _owned_pid_locked(self) -> int | None:
        pid: int | None = None
        if self._app is not None and self._app.poll() is None and self._app.pid:
            pid = int(self._app.pid)
        elif self._owned_pid is not None and pid_alive(self._owned_pid):
            pid = self._owned_pid
        if pid is None:
            return None
        if not self._owned_created_at:
            return pid
        current = process_created_at(pid)
        if current and current != self._owned_created_at:
            return None
        return pid

    def _child_records_now(self, pid: int) -> list[dict[str, str]]:
        records: list[dict[str, str]] = []
        for item in list_descendant_identities(pid):
            child = _as_int(item.get("pid"))
            created = str(item.get("created_at") or "")
            if child and created:
                records.append({"pid": str(child), "created_at": created})
        return records

    def _live_matching_children(self, records: list[dict[str, str]]) -> list[int]:
        live: list[int] = []
        for item in records:
            pid = _as_int(item.get("pid"))
            created = str(item.get("created_at") or "")
            if not pid or not pid_alive(pid):
                continue
            if created:
                if not self._created_at_matches(pid, created):
                    continue
            live.append(pid)
        return live

    def _write_manifest_locked(self, pid: int, log_path: Path | None, command: str) -> None:
        created = process_created_at(pid)
        children = self._child_records_now(pid)
        if not self._session_id:
            self._session_id = str(uuid.uuid4())
        self._owned_created_at = created
        self._owned_command = command
        self._child_records = children
        self._child_pids = [_as_int(item["pid"]) for item in children]
        OWNED_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "session_id": self._session_id,
            "pid": int(pid),
            "created_at": created,
            "repo_root": str(REPO_ROOT.resolve()),
            "command": command,
            "child_pids": self._child_pids,
            "children": children,
            "stop_protocol": STOP_PROTOCOL_VERSION,
            "log": str(log_path) if log_path is not None else "",
            "at": datetime.now(timezone.utc).isoformat(),
        }
        OWNED_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _command_compatible(self, command: str, recorded_command: str = "") -> bool:
        if not command_is_run_dev(command):
            return False
        if command_belongs_to_this_repo(command):
            return True
        if command_has_absolute_run_dev_path(command):
            return False
        recorded = recorded_command or self._owned_command
        if recorded and command_belongs_to_this_repo(recorded):
            return True
        return bool(recorded) and command_is_run_dev(recorded) and not command_has_absolute_run_dev_path(command)

    def _identity_matches_record(self, pid: int, record: dict[str, object]) -> bool:
        if not _manifest_complete(record):
            return False
        if not pid_alive(pid):
            return False
        recorded_created = str(record.get("created_at") or "")
        if not self._created_at_matches(pid, recorded_created):
            return False
        if not _repo_root_matches(str(record.get("repo_root") or "")):
            return False
        recorded_command = str(record.get("command") or "")
        if not command_is_run_dev(recorded_command):
            return False
        _ppid, command = process_parent_and_command(pid)
        if not self._command_compatible(command, recorded_command):
            return False
        if command_belongs_to_this_repo(recorded_command) and command_has_absolute_run_dev_path(command):
            return command_belongs_to_this_repo(command)
        return True

    def _live_identity_proven(self, pid: int, created: str, command_hint: str = "") -> bool:
        if pid <= 0 or not pid_alive(pid):
            return False
        if not self._created_at_matches(pid, created):
            return False
        _ppid, command = process_parent_and_command(pid)
        if not self._command_compatible(command, command_hint):
            return False
        return is_this_repo_run_dev(pid, require_repo_path=False)

    def try_adopt_owned(self) -> bool:
        with self._lock:
            if self._owned_pid_locked() is not None:
                return True
            record = _read_owned()
            pid = _as_int(record.get("pid"))
            if pid and self._identity_matches_record(pid, record):
                self._owned_pid = pid
                self._session_id = str(record.get("session_id") or "")
                self._owned_created_at = str(record.get("created_at") or "")
                self._owned_command = str(record.get("command") or "")
                log_value = record.get("log")
                self._app_log = Path(str(log_value)) if log_value else None
                raw_children = record.get("children")
                if not isinstance(raw_children, list):
                    raw_children = record.get("child_pids")
                recorded_children = _parse_child_records(raw_children)
                live_recorded = self._live_matching_children(recorded_children)
                current_children = self._child_records_now(pid)
                self._child_records = current_children
                self._child_pids = [_as_int(item["pid"]) for item in current_children] or live_recorded
                _ppid, command = process_parent_and_command(pid)
                self._write_manifest_locked(pid, self._app_log, command or self._owned_command)
                self.last_message = (
                    f"APP reenganchada (PID {pid}). El lanzador anterior se cerró de forma inesperada."
                )
                return True
            for candidate, parent, command in list_this_repo_run_dev():
                created = process_created_at(candidate)
                if (
                    pid_alive(candidate)
                    and created
                    and not pid_alive(parent)
                    and command_belongs_to_this_repo(command)
                    and command_is_run_dev(command)
                ):
                    self._owned_pid = candidate
                    self._session_id = str(uuid.uuid4())
                    self._owned_created_at = created
                    self._owned_command = command
                    self._app_log = None
                    self._write_manifest_locked(candidate, None, command)
                    self.last_message = (
                        f"APP huérfana reenganchada (PID {candidate}). "
                        "El lanzador anterior no llegó a cerrarla."
                    )
                    return True
            if record or OWNED_FILE.exists():
                _clear_owned()
            return False

    def refresh_child(self) -> None:
        with self._lock:
            self._refresh_child_locked()

    def _refresh_child_locked(self) -> None:
        if self._app is not None and self._app.poll() is not None:
            close_logged(self._app)
            code = self._app.returncode
            self._app = None
            self._owned_pid = None
            self._owned_created_at = ""
            self._owned_command = ""
            self._child_pids = []
            self._child_records = []
            _clear_owned()
            _clear_stop_request()
            self.last_message = f"El stack se detuvo (código {code})."
            return
        if self._app is None and self._owned_pid is not None:
            alive = pid_alive(self._owned_pid)
            current = process_created_at(self._owned_pid) if alive else ""
            reused = bool(alive and self._owned_created_at and current and current != self._owned_created_at)
            if not alive or reused:
                self._owned_pid = None
                self._owned_created_at = ""
                self._owned_command = ""
                self._child_pids = []
                self._child_records = []
                _clear_owned()
                _clear_stop_request()
                self.last_message = "El stack reenganchado ya no está en marcha."
                return
            if not self._live_identity_proven(
                self._owned_pid,
                self._owned_created_at,
                self._owned_command,
            ):
                self.last_message = (
                    "La identidad del stack propio no queda demostrada; no se pierde el control."
                )
                return
            self._child_records = self._child_records_now(self._owned_pid)
            self._child_pids = [_as_int(item["pid"]) for item in self._child_records]

    def start_db(self) -> tuple[bool, str]:
        result = run_captured([which_node(), str(REPO_ROOT / "scripts" / "db-ensure.mjs")], timeout=180)
        output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
        if result.returncode != 0:
            self.last_message = "No se pudo iniciar la BD."
            return False, output or self.last_message
        self.last_message = "BD lista (Docker + PostgreSQL + migraciones)."
        return True, output or self.last_message

    def _stack_blocks_db_stop(self) -> str:
        self.refresh_child()
        if self.owned_app_running:
            return (
                "No se detiene PostgreSQL mientras la APP propia sigue en marcha."
            )
        snap = self.current_snapshot()
        if stack_already_running(snap):
            return "No se detiene PostgreSQL mientras hay un stack de la APP en marcha."
        return ""

    def stop_db(self, *, include_ollama: bool = True) -> tuple[bool, str]:
        blocked = self._stack_blocks_db_stop()
        if blocked:
            self.last_message = blocked
            return False, blocked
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
        with self._lock:
            self._refresh_child_locked()
            if self._owned_pid_locked() is not None:
                return False, "La APP ya está en marcha bajo este lanzador."
        snap = self.current_snapshot()
        if stack_already_running(snap):
            return False, (
                "Los puertos de la APP ya están ocupados (posible F5 o pnpm dev). "
                "No se lanza un segundo stack."
            )
        _clear_stop_request()
        session_id = str(uuid.uuid4())
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
        log_path = AGENT_LOGS_DIR / f"launcher-dev-{stamp}.log"
        env = os.environ.copy()
        env["BOLSA_LAUNCHER_SESSION_ID"] = session_id
        proc = popen_logged(
            [which_node(), str(REPO_ROOT / "scripts" / "run-dev.mjs")],
            log_path,
            env=env,
        )
        pid = int(proc.pid) if proc.pid else None
        command = ""
        created = ""
        if pid:
            for _attempt in range(8):
                _ppid, command = process_parent_and_command(pid)
                created = process_created_at(pid)
                if command and created:
                    break
                time.sleep(0.15)
        with self._lock:
            self._app_log = log_path
            self._app = proc
            self._owned_pid = pid
            self._session_id = session_id
            self._owned_created_at = created
            self._owned_command = command
            if pid and created:
                self._write_manifest_locked(pid, log_path, command)
        self.last_message = (
            "Arrancando APP con node scripts/run-dev.mjs (API, Web y workers)…"
        )
        return True, (
            f"Stack lanzado con node scripts/run-dev.mjs (PID {pid}). "
            f"Log: {log_path}"
        )

    def wait_until_ready(self, timeout_s: int = 180) -> tuple[bool, str]:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            self.refresh_child()
            if not self.owned_app_running:
                code = self._app.returncode if self._app is not None else "?"
                return False, f"El stack salió antes de estar listo (código {code})."
            snap = self.current_snapshot()
            if (
                snap.api_ready
                and snap.web_up
                and snap.scheduler_alive
                and snap.queue_alive
            ):
                dia_d = "ON" if snap.dia_d_can_process else "OFF"
                self.last_message = f"APP lista (disponibilidad básica). Worker DÍA-D: {dia_d}."
                return True, (
                    "API ready, Web y heartbeats de workers. "
                    f"Worker DÍA-D {dia_d} (no se finge)."
                )
            time.sleep(2)
        return False, "Tiempo de espera agotado: la APP no llegó a /api/health/ready."

    def _stack_still_alive(self, pid: int, children: list[dict[str, str]]) -> bool:
        if pid_alive(pid):
            return True
        return bool(self._live_matching_children(children))

    def _wait_until_gone(self, pid: int, children: list[dict[str, str]], timeout_s: float) -> bool:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if not self._stack_still_alive(pid, children):
                return True
            time.sleep(0.3)
        return not self._stack_still_alive(pid, children)

    def _supports_ordered_stop(self, pid: int) -> bool:
        data = _read_json(DEV_STATUS)
        if _as_int(data.get("pid")) != int(pid):
            return False
        try:
            return int(data.get("stop_protocol") or 0) >= STOP_PROTOCOL_VERSION
        except (TypeError, ValueError):
            return False

    def _request_ordered_stop(self, pid: int) -> None:
        STOP_REQUEST_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "session_id": self._session_id,
            "pid": int(pid),
            "repo_root": str(REPO_ROOT.resolve()),
            "stop_protocol": STOP_PROTOCOL_VERSION,
            "at": datetime.now(timezone.utc).isoformat(),
        }
        STOP_REQUEST_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _force_kill_if_proven(
        self,
        pid: int,
        created: str,
        command: str,
    ) -> tuple[bool, str]:
        if not pid_alive(pid):
            return True, ""
        if not self._live_identity_proven(pid, created, command):
            return False, (
                "La identidad del stack ya no queda demostrada; "
                "no se ejecuta taskkill."
            )
        kill_tree(pid)
        return True, ""

    def stop_app(self) -> tuple[bool, str]:
        self.refresh_child()
        with self._lock:
            pid = self._owned_pid_locked()
            proc = self._app
            created = self._owned_created_at
            command = self._owned_command
            children = list(self._child_records) or (self._child_records_now(pid) if pid else [])
        if pid:
            if not created or not self._created_at_matches(pid, created):
                with self._lock:
                    self._app = None
                    self._owned_pid = None
                    self._owned_created_at = ""
                    self._owned_command = ""
                    self._child_pids = []
                    self._child_records = []
                _clear_owned()
                self.last_message = "El PID guardado ya no corresponde al stack propio."
                return False, self.last_message
            if not self._live_identity_proven(pid, created, command):
                self.last_message = "El proceso propio ya no acredita identidad de este repo; no se fuerza la parada."
                return False, self.last_message
            ordered = False
            forced = False
            legacy = not self._supports_ordered_stop(pid)
            if legacy:
                gone = False
            else:
                self._request_ordered_stop(pid)
                gone = self._wait_until_gone(pid, children, 20)
                ordered = gone
            if not gone:
                killed, kill_detail = self._force_kill_if_proven(pid, created, command)
                if not killed:
                    _clear_stop_request()
                    self.last_message = kill_detail
                    return False, self.last_message
                forced = True
                if proc is not None:
                    try:
                        proc.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        killed_again, kill_detail = self._force_kill_if_proven(pid, created, command)
                        if not killed_again:
                            _clear_stop_request()
                            self.last_message = kill_detail
                            return False, self.last_message
                    close_logged(proc)
                gone = self._wait_until_gone(pid, children, 10)
            else:
                if proc is not None:
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
                    close_logged(proc)
            still_alive = self._stack_still_alive(pid, children)
            _clear_stop_request()
            if still_alive:
                prefix = "stack legado sin stop_protocol; " if legacy else ""
                self.last_message = (
                    f"{prefix}stack_sigue_vivo: la APP propia no terminó. "
                    f"parada_ordenada={'sí' if ordered else 'no'}; "
                    f"parada_forzada={'sí' if forced else 'no'}."
                )
                return False, self.last_message
            with self._lock:
                self._app = None
                self._owned_pid = None
                self._owned_created_at = ""
                self._owned_command = ""
                self._child_pids = []
                self._child_records = []
            _clear_owned()
            if ordered:
                mode = "parada_ordenada"
            elif legacy:
                mode = "parada_forzada_legacy"
            else:
                mode = "parada_forzada"
            self.last_message = f"APP detenida ({mode}). La BD sigue en marcha."
            return True, self.last_message
        snap = self.current_snapshot()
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
        ok, detail = self.stop_app()
        if not ok:
            return False, detail
        db_ok, db_detail = self.stop_db(include_ollama=False)
        if not db_ok:
            return False, db_detail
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
        if not app_ok:
            self.last_message = (
                f"{app_detail} La BD se deja en marcha porque la APP "
                "no se pudo detener de forma segura."
            )
            return False, self.last_message
        db_ok, db_detail = self.stop_db(include_ollama=True)
        if db_ok:
            self.last_message = "APP y BD detenidas."
        else:
            self.last_message = "APP detenida; no se pudo detener PostgreSQL."
        return db_ok, f"{app_detail}\n{db_detail}"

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
        with self._lock:
            owner = self._exclusive_owner
            can_mutate = (not self._hold_mutations) and (
                (not self._exclusive) or owner == threading.get_ident()
            )
            if can_mutate:
                self._refresh_child_locked()
            return snapshot()

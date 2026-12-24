"""Ejecución de comandos del repo sin ventana de consola."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from bolsa_launcher.paths import REPO_ROOT

CREATE_NO_WINDOW = 0x08000000


def which_pnpm() -> str:
    found = shutil.which("pnpm.cmd") or shutil.which("pnpm")
    if found:
        return found
    return "pnpm.cmd" if sys.platform == "win32" else "pnpm"


def which_node() -> str:
    return shutil.which("node.exe") or shutil.which("node") or "node"


def which_docker() -> str | None:
    found = shutil.which("docker.exe") or shutil.which("docker")
    if found:
        return found
    candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Docker" / "Docker" / "resources" / "bin" / "docker.exe"
    return str(candidate) if candidate.exists() else None


def run_captured(
    args: Sequence[str],
    *,
    timeout: int = 120,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    encoding: str | None = None,
) -> subprocess.CompletedProcess[str]:
    text_encoding = encoding or "utf-8"
    kwargs: dict[str, object] = {
        "cwd": str(cwd or REPO_ROOT),
        "capture_output": True,
        "text": True,
        "encoding": text_encoding,
        "errors": "replace",
        "timeout": timeout,
        "env": env or os.environ.copy(),
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = CREATE_NO_WINDOW
        kwargs["shell"] = False
    return subprocess.run(list(args), **kwargs)  # type: ignore[arg-type]


def popen_logged(
    args: Sequence[str],
    log_path: Path,
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.Popen[str]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = log_path.open("a", encoding="utf-8")
    kwargs: dict[str, object] = {
        "cwd": str(cwd or REPO_ROOT),
        "stdout": handle,
        "stderr": subprocess.STDOUT,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "env": env or os.environ.copy(),
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    proc = subprocess.Popen(list(args), **kwargs)  # type: ignore[arg-type]
    proc._bolsa_log_handle = handle  # type: ignore[attr-defined]
    return proc


def close_logged(proc: subprocess.Popen[str] | None) -> None:
    if proc is None:
        return
    handle = getattr(proc, "_bolsa_log_handle", None)
    if handle is not None:
        try:
            handle.close()
        except OSError:
            pass


def kill_tree(pid: int) -> None:
    if pid <= 0:
        return
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            creationflags=CREATE_NO_WINDOW,
            check=False,
        )
        return
    try:
        os.kill(pid, 15)
    except OSError:
        pass


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        process_query_limited = 0x1000
        still_active = 259
        handle = kernel32.OpenProcess(process_query_limited, False, int(pid))
        if not handle:
            return False
        code = wintypes.DWORD(0)
        ok = bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(code)))
        kernel32.CloseHandle(handle)
        return bool(ok and code.value == still_active)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def process_created_at(pid: int) -> str:
    """Marca de creación estable para detectar reutilización de PID."""
    if pid <= 0:
        return ""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class FILETIME(ctypes.Structure):
            _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.GetProcessTimes.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(FILETIME),
            ctypes.POINTER(FILETIME),
            ctypes.POINTER(FILETIME),
            ctypes.POINTER(FILETIME),
        ]
        kernel32.GetProcessTimes.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        handle = kernel32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return ""
        created = FILETIME()
        exited = FILETIME()
        kernel = FILETIME()
        user = FILETIME()
        ok = bool(
            kernel32.GetProcessTimes(
                handle,
                ctypes.byref(created),
                ctypes.byref(exited),
                ctypes.byref(kernel),
                ctypes.byref(user),
            )
        )
        kernel32.CloseHandle(handle)
        if not ok:
            return ""
        value = (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)
        return str(value)
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        return stat.split()[21]
    except (OSError, IndexError):
        return ""


def normalize_command(command: str) -> str:
    return command.replace("\\", "/").lower()


def normalize_path_text(value: str) -> str:
    return str(value or "").replace("\\", "/").rstrip("/").lower()


def repo_root_normalized() -> str:
    return normalize_path_text(str(REPO_ROOT.resolve()))


def text_contains_repo_root(text: str, root: str | None = None) -> bool:
    """True si la ruta del repo aparece con frontera de directorio, no como subcadena."""
    haystack = normalize_path_text(text)
    needle = normalize_path_text(root or str(REPO_ROOT.resolve()))
    if not haystack or not needle:
        return False
    start = 0
    while True:
        idx = haystack.find(needle, start)
        if idx < 0:
            return False
        before_ok = idx == 0 or haystack[idx - 1] in {" ", '"', "'", "="}
        after = idx + len(needle)
        after_ok = after >= len(haystack) or haystack[after] in {"/", " ", '"', "'"}
        if before_ok and after_ok:
            return True
        start = idx + 1


def command_belongs_to_this_repo(command: str) -> bool:
    if not command:
        return False
    return text_contains_repo_root(command)


def command_is_run_dev(command: str) -> bool:
    return "run-dev.mjs" in normalize_command(command)


def command_has_absolute_run_dev_path(command: str) -> bool:
    normalized = normalize_command(command)
    if "run-dev.mjs" not in normalized:
        return False
    return ":/" in normalized or normalized.startswith("/")


def process_parent_and_command(pid: int) -> tuple[int | None, str]:
    if pid <= 0:
        return None, ""
    if sys.platform == "win32":
        script = (
            f"$p = Get-CimInstance Win32_Process -Filter \"ProcessId={int(pid)}\"; "
            "if ($p) { Write-Output $p.ParentProcessId; Write-Output $p.CommandLine }"
        )
        result = run_captured(
            ["powershell", "-NoProfile", "-Command", script],
            timeout=8,
        )
        lines = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
        if not lines:
            return None, ""
        try:
            ppid = int(lines[0])
        except ValueError:
            return None, ""
        command = lines[1] if len(lines) > 1 else ""
        return ppid, command
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        command = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", "replace")
        ppid = int(stat.split()[3])
        return ppid, command
    except (OSError, IndexError, ValueError):
        return None, ""


def is_run_dev_process(pid: int) -> bool:
    _ppid, command = process_parent_and_command(pid)
    return "run-dev.mjs" in normalize_command(command)


def is_this_repo_run_dev(pid: int, *, require_repo_path: bool = True) -> bool:
    _ppid, command = process_parent_and_command(pid)
    if not command_is_run_dev(command):
        return False
    if require_repo_path:
        return command_belongs_to_this_repo(command)
    if command_belongs_to_this_repo(command):
        return True
    return not command_has_absolute_run_dev_path(command)


def list_run_dev_processes() -> list[tuple[int, int, str]]:
    found: list[tuple[int, int, str]] = []
    if sys.platform == "win32":
        script = (
            "Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" | "
            "Where-Object { $_.CommandLine -and $_.CommandLine -like '*run-dev.mjs*' } | "
            "ForEach-Object { "
            "Write-Output (\"{0}`t{1}`t{2}\" -f $_.ProcessId, $_.ParentProcessId, $_.CommandLine) "
            "}"
        )
        result = run_captured(
            ["powershell", "-NoProfile", "-Command", script],
            timeout=12,
        )
        for line in (result.stdout or "").splitlines():
            parts = line.split("\t", 2)
            if len(parts) < 2:
                continue
            try:
                pid = int(parts[0])
                ppid = int(parts[1])
            except ValueError:
                continue
            command = parts[2] if len(parts) > 2 else ""
            found.append((pid, ppid, command))
        return found
    try:
        output = run_captured(["ps", "-eo", "pid,ppid,args"], timeout=8).stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return found
    for line in output.splitlines()[1:]:
        if "run-dev.mjs" not in line:
            continue
        parts = line.split(None, 2)
        if len(parts) < 2:
            continue
        try:
            command = parts[2] if len(parts) > 2 else ""
            found.append((int(parts[0]), int(parts[1]), command))
        except ValueError:
            continue
    return found


def list_this_repo_run_dev() -> list[tuple[int, int, str]]:
    return [
        (pid, ppid, command)
        for pid, ppid, command in list_run_dev_processes()
        if command_belongs_to_this_repo(command) and "run-dev.mjs" in normalize_command(command)
    ]


def list_child_pids(pid: int) -> list[int]:
    if pid <= 0:
        return []
    children: list[int] = []
    if sys.platform == "win32":
        script = (
            f"Get-CimInstance Win32_Process -Filter \"ParentProcessId={int(pid)}\" | "
            "ForEach-Object { Write-Output $_.ProcessId }"
        )
        result = run_captured(
            ["powershell", "-NoProfile", "-Command", script],
            timeout=8,
        )
        for line in (result.stdout or "").splitlines():
            text = line.strip()
            if text.isdigit():
                children.append(int(text))
        return children
    try:
        output = run_captured(["ps", "-eo", "pid,ppid"], timeout=8).stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return children
    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            child, parent = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        if parent == pid:
            children.append(child)
    return children


def list_descendant_pids(pid: int) -> list[int]:
    found: list[int] = []
    pending = list_child_pids(pid)
    seen = {pid}
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        found.append(current)
        pending.extend(list_child_pids(current))
    return found


def list_descendant_identities(pid: int) -> list[dict[str, object]]:
    identities: list[dict[str, object]] = []
    for child in list_descendant_pids(pid):
        created = process_created_at(child)
        if not created:
            continue
        identities.append({"pid": int(child), "created_at": created})
    return identities

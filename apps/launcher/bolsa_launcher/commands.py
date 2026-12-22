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

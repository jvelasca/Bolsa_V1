"""Actualización controlada del árbol local."""

from __future__ import annotations

from bolsa_launcher.commands import run_captured, which_pnpm
from bolsa_launcher.paths import REPO_ROOT
from bolsa_launcher.supervisor import Supervisor


def git_porcelain() -> str:
    result = run_captured(["git", "status", "--porcelain"], timeout=20)
    return (result.stdout or "").strip()


def run_update(supervisor: Supervisor) -> tuple[bool, str]:
    lines: list[str] = []
    dirty = git_porcelain()
    if dirty:
        lines.append("Árbol git con cambios locales: no se hace git pull.")
    else:
        pull = run_captured(["git", "pull", "--ff-only"], timeout=120)
        lines.append((pull.stdout or pull.stderr or "").strip() or "git pull --ff-only")
        if pull.returncode != 0:
            return False, "\n".join(lines)

    install = run_captured([which_pnpm(), "install"], timeout=300)
    lines.append((install.stdout or install.stderr or "").strip() or "pnpm install")
    if install.returncode != 0:
        return False, "\n".join(lines)

    py = run_captured([which_pnpm(), "test:py:install"], timeout=300)
    lines.append((py.stdout or py.stderr or "").strip() or "dependencias Python")
    if py.returncode != 0:
        return False, "\n".join(lines)

    was_running = supervisor.owned_app_running
    if was_running:
        supervisor.stop_app()

    ensure = run_captured([which_pnpm(), "db:ensure"], timeout=180)
    lines.append((ensure.stdout or ensure.stderr or "").strip() or "pnpm db:ensure")
    if ensure.returncode != 0:
        return False, "\n".join(lines)

    if was_running:
        ok, detail = supervisor.start_app()
        lines.append(detail)
        if not ok:
            return False, "\n".join(lines)
        ok, detail = supervisor.wait_until_ready()
        lines.append(detail)
        if not ok:
            return False, "\n".join(lines)

    lines.append(f"Actualización terminada en {REPO_ROOT}.")
    return True, "\n".join(line for line in lines if line)

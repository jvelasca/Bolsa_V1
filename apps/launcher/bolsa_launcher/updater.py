"""Actualización controlada del árbol local."""

from __future__ import annotations

from bolsa_launcher.commands import run_captured, which_pnpm
from bolsa_launcher.paths import REPO_ROOT
from bolsa_launcher.probes import stack_already_running
from bolsa_launcher.supervisor import Supervisor


def git_porcelain() -> str:
    result = run_captured(["git", "status", "--porcelain"], timeout=20)
    return (result.stdout or "").strip()


def run_update(supervisor: Supervisor) -> tuple[bool, str]:
    lines: list[str] = [
        "Actualizador de desarrollo: git pull --ff-only, sin tag fijado ni rollback.",
    ]
    snap = supervisor.current_snapshot()
    owned = supervisor.owned_app_running
    foreign = stack_already_running(snap) and not owned
    if foreign:
        supervisor.last_message = (
            "Hay un stack ajeno en marcha. No se actualiza ni se migra mientras esa APP siga viva."
        )
        return False, supervisor.last_message

    was_running = owned
    if was_running:
        stop_ok, stop_detail = supervisor.stop_app()
        lines.append(stop_detail)
        if not stop_ok:
            supervisor.last_message = (
                f"{stop_detail} No se instala ni se migra porque la APP no se detuvo."
            )
            return False, "\n".join(lines + [supervisor.last_message])

    supervisor.refresh_child()
    snap = supervisor.current_snapshot()
    if supervisor.owned_app_running or stack_already_running(snap):
        supervisor.last_message = (
            "Sigue habiendo un stack en marcha. No se instala ni se migra."
        )
        return False, "\n".join(lines + [supervisor.last_message])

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

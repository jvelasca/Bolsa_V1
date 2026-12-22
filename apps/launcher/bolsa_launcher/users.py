"""Lectura de la tabla users. Nunca expone password_hash."""

from __future__ import annotations

from dataclasses import dataclass

from bolsa_launcher.commands import run_captured, which_docker
from bolsa_launcher.probes import postgres_ready


@dataclass
class UserRow:
    login: str
    role: str
    created_at: str
    disabled_at: str


def list_users() -> tuple[list[UserRow], str]:
    if not postgres_ready():
        return [], "PostgreSQL no está en marcha. Inicia la BD para ver usuarios."
    docker = which_docker()
    if not docker:
        return [], "No se encontró el cliente docker."
    sql = (
        "SELECT login, COALESCE(role, ''), "
        "COALESCE(created_at::text, ''), COALESCE(disabled_at::text, '') "
        "FROM users ORDER BY login;"
    )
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
            "-F",
            "|",
            "-c",
            sql,
        ],
        timeout=12,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "error desconocido").strip()
        return [], f"No se pudo leer users: {detail}"
    rows: list[UserRow] = []
    for line in (result.stdout or "").splitlines():
        if not line.strip():
            continue
        parts = line.split("|")
        while len(parts) < 4:
            parts.append("")
        rows.append(
            UserRow(
                login=parts[0].strip(),
                role=parts[1].strip() or "—",
                created_at=parts[2].strip() or "—",
                disabled_at=parts[3].strip() or "activo",
            )
        )
    if not rows:
        return [], "La tabla users está vacía."
    return rows, ""

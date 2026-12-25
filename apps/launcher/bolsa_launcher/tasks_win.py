"""Inventario de tareas programadas BolsaV1_*."""

from __future__ import annotations

import sys
from dataclasses import dataclass

from bolsa_launcher.commands import run_captured

KNOWN_TASKS = (
    "BolsaV1_StackReady",
    "BolsaV1_StackReadyBars",
    "BolsaV1_StackReadyLate",
    "BolsaV1_BarsSync",
    "BolsaV1_WindowForward",
    "BolsaV1_WindowWatch",
    "BolsaV1_ClosesSnapshot",
    "BolsaV1_ClosesCompare",
    "BolsaV1_DB_Backup",
    "BolsaV1_DR_RestoreTest",
)

STACK_START_TASKS = (
    "BolsaV1_StackReady",
    "BolsaV1_StackReadyBars",
    "BolsaV1_StackReadyLate",
)


@dataclass
class TaskInfo:
    name: str
    present: bool
    status: str
    next_run: str
    last_result: str


def _parse_list(output: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for raw in output.splitlines():
        if ":" not in raw:
            continue
        key, value = raw.split(":", 1)
        data[key.strip().lower()] = value.strip()
    return data


def query_task(name: str) -> TaskInfo:
    if sys.platform != "win32":
        return TaskInfo(name, False, "solo Windows", "", "")
    encoding = "oem" if sys.platform == "win32" else "utf-8"
    result = run_captured(
        ["schtasks", "/query", "/tn", name, "/fo", "LIST", "/v"],
        timeout=15,
        encoding=encoding,
    )
    if result.returncode != 0:
        return TaskInfo(name, False, "no registrada", "", "")
    parsed = _parse_list(result.stdout or "")
    status = (
        parsed.get("status")
        or parsed.get("estado")
        or parsed.get("estado de tarea programada")
        or "presente"
    )
    next_run = (
        parsed.get("next run time")
        or parsed.get("hora próxima ejecución")
        or parsed.get("próxima ejecución")
        or ""
    )
    last_result = parsed.get("last result") or parsed.get("último resultado") or ""
    return TaskInfo(name, True, status, next_run, last_result)


def list_tasks() -> list[TaskInfo]:
    return [query_task(name) for name in KNOWN_TASKS]


def disable_task(name: str) -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "solo Windows"
    result = run_captured(["schtasks", "/change", "/tn", name, "/disable"], timeout=15)
    if result.returncode != 0:
        return False, (result.stderr or result.stdout or "error").strip()
    return True, f"{name} deshabilitada"

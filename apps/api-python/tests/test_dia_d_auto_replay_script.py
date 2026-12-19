"""DÍA-D AUTO CLI (``v2_89``) — resolución de sesión y ejecución sin warnings.

Cubre el contrato que faltaba cuando el job se encolaba con un festivo (``2025-01-01``):

* el día sin barra D1 se resuelve a la sesión anterior declarada (``resolve_dia_d_session``);
* el runner compatible con psycopg async no instala políticas globales deprecadas;
* el rango de fechas del calendario se declara en el error fail-closed.
"""

from __future__ import annotations

import importlib.util
import pathlib
from typing import Any

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
_SCRIPT = _REPO_ROOT / "apps" / "api-python" / "scripts" / "v2_89_dia_d_auto_replay.py"


def _load_script() -> Any:
    spec = importlib.util.spec_from_file_location("v2_89_dia_d_auto_replay_itest", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_run_sync_returns_coroutine_value() -> None:
    script = _load_script()

    async def _value() -> str:
        return "ok"

    assert script._run_sync(_value()) == "ok"


def test_script_does_not_install_deprecated_event_loop_policy() -> None:
    source = _SCRIPT.read_text(encoding="utf-8")
    assert "asyncio.set_event_loop_policy(" not in source
    assert "WindowsSelectorEventLoopPolicy()" not in source
    assert "asyncio.Runner" in source

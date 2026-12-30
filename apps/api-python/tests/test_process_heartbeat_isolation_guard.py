"""Guarda estática de higiene del heartbeat: ningún test debe crear procesos sin aislar.

El hallazgo de higiene no se cierra solo con que los tests actuales funcionen: hace falta
un tripwire que detecte un punto de creación de procesos nuevo o un ``env`` construido a
mano que deje ``BOLSA_PROCESS_HEARTBEAT_DIR`` apuntando al ``logs/agent/`` del repo.

Reglas:
- Solo los módulos de :data:`_process_isolation.REVIEWED_PROCESS_MODULES` pueden crear
  procesos reales; uno nuevo falla hasta auditarlo.
- Un ``env=`` explícito debe fijar ``BOLSA_PROCESS_HEARTBEAT_DIR`` o derivar de
  ``os.environ`` (heredado, sin eliminar la clave); ``env={}`` o diccionarios literales
  sin la clave fallan.
- ``env`` omitido hereda el ``os.environ`` que el fixture autouse de ``conftest.py``
  mantiene aislado.

Este módulo NO lanza procesos: audita fuentes con AST y prueba la lógica del guardián
con fuentes sintéticas.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
if str(_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(_TESTS_DIR))
import _process_isolation as process_isolation  # noqa: E402
from _process_isolation import (  # noqa: E402
    PROCESS_HEARTBEAT_DIR_ENV,
    ProcessCall,
    assert_process_heartbeat_isolated,
    audit_process_creation_source,
    audit_tests_tree,
    changed_heartbeats,
    ensure_process_heartbeat_isolated,
    find_process_creation_calls,
    fingerprint_heartbeats,
    isolated_process_heartbeat_dir,
    pin_process_heartbeat,
)

_ALLOWED = frozenset({"test_synthetic.py"})


# ── Guarda sobre el árbol real de tests ───────────────────────────────────────────────


def test_only_reviewed_modules_create_processes() -> None:
    """Cualquier módulo nuevo con una llamada de proceso debe auditarse y listarse."""
    modules_with_calls: set[str] = set()
    for path in sorted(_TESTS_DIR.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        relative = path.relative_to(_TESTS_DIR).as_posix()
        calls = find_process_creation_calls(
            path.read_text(encoding="utf-8"), relative
        )
        if calls:
            modules_with_calls.add(relative)

    assert modules_with_calls == set(process_isolation.REVIEWED_PROCESS_MODULES)


def test_all_reviewed_process_calls_receive_an_isolated_env() -> None:
    """La auditoría del árbol real no debe reportar ningún env sin aislar."""
    assert audit_tests_tree(_TESTS_DIR) == []


def test_reviewed_modules_list_is_the_expected_five() -> None:
    assert process_isolation.REVIEWED_PROCESS_MODULES == frozenset(
        {
            "chaos/live_a7/test_c3_crash_injection_recovery_worker.py",
            "test_a9_scheduler_process_pg_zero_human.py",
            "test_auto_paper_evidence_restart_pg.py",
            "test_auto_wave1_audit_clis.py",
            "test_golden_day_v2_process_pg.py",
        }
    )


# ── Lógica del escáner AST ────────────────────────────────────────────────────────────


def test_find_process_calls_resolves_aliases_and_ignores_annotations() -> None:
    source = '''
import subprocess as sp
from subprocess import Popen as Spawn
from os import system as run_shell
import asyncio, multiprocessing

def f(proc: sp.Popen[bytes]) -> None:
    sp.run(["x"])
    Spawn(["y"])
    run_shell("echo hola")
    asyncio.create_subprocess_exec("z")
    multiprocessing.Process(target=None)
    raise sp.TimeoutExpired(["x"], 1)
'''
    calls = find_process_creation_calls(source, "test_synthetic.py")
    assert [(c.lineno, c.qualified_name) for c in calls] == [
        (8, "subprocess.run"),
        (9, "subprocess.Popen"),
        (10, "os.system"),
        (11, "asyncio.create_subprocess_exec"),
        (12, "multiprocessing.Process"),
    ]


def test_rejects_process_call_in_non_reviewed_module() -> None:
    source = "import subprocess\nsubprocess.run(['x'])\n"
    violations = audit_process_creation_source(
        source, "test_nuevo.py", reviewed_modules=_ALLOWED
    )
    assert violations
    assert any("no auditado" in v for v in violations)


def test_accepts_inherited_env_copy() -> None:
    source = (
        "import os, subprocess\n"
        "def _run(cmd):\n"
        "    env = os.environ.copy()\n"
        "    return subprocess.run(cmd, env=env)\n"
    )
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert violations == []


def test_accepts_inherited_env_via_dict_environ() -> None:
    source = (
        "import os, subprocess\n"
        "def _run(cmd):\n"
        "    env = dict(os.environ)\n"
        "    return subprocess.run(cmd, env=env)\n"
    )
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert violations == []


def test_accepts_omitted_env() -> None:
    source = "import subprocess\nsubprocess.run(['x'])\n"
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert violations == []


def test_rejects_empty_literal_env() -> None:
    source = "import subprocess\nsubprocess.run(['x'], env={})\n"
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert len(violations) == 1
    assert PROCESS_HEARTBEAT_DIR_ENV in violations[0]


def test_rejects_literal_env_without_heartbeat_key() -> None:
    source = 'import subprocess\nsubprocess.run(["x"], env={"FOO": "1"})\n'
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert len(violations) == 1


def test_accepts_literal_env_with_heartbeat_key() -> None:
    source = (
        "import subprocess\n"
        'subprocess.run(["x"], env={"BOLSA_PROCESS_HEARTBEAT_DIR": "/tmp/hb"})\n'
    )
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert violations == []


def test_accepts_env_with_setdefault_pin() -> None:
    source = (
        "import subprocess\n"
        "def _spawn(env):\n"
        '    env.setdefault("BOLSA_PROCESS_HEARTBEAT_DIR", "/tmp/hb")\n'
        '    return subprocess.Popen(["x"], env=env)\n'
    )
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert violations == []


def test_accepts_env_pinned_with_shared_helper() -> None:
    source = (
        "import subprocess\n"
        "import _process_isolation as process_isolation\n"
        "def _spawn(env, tmp_path):\n"
        "    process_isolation.pin_process_heartbeat(env, tmp_path)\n"
        '    return subprocess.Popen(["x"], env=env)\n'
    )
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert violations == []


def test_rejects_env_that_removes_the_heartbeat_key() -> None:
    source = (
        "import os, subprocess\n"
        "def _run(cmd):\n"
        "    env = os.environ.copy()\n"
        '    env.pop("BOLSA_PROCESS_HEARTBEAT_DIR", None)\n'
        "    return subprocess.run(cmd, env=env)\n"
    )
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert len(violations) == 1


def test_rejects_unknown_env_source() -> None:
    source = (
        "import subprocess\n"
        "def _run(cmd, env):\n"
        "    return subprocess.run(cmd, env=env)\n"
    )
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert len(violations) == 1


def test_accepts_module_local_env_builder_inheriting_environ() -> None:
    source = (
        "import os, subprocess\n"
        "def _probe_env(extra=None):\n"
        "    env = dict(os.environ)\n"
        "    env.setdefault('OTHER', '1')\n"
        "    if extra:\n"
        "        env.update(extra)\n"
        "    return env\n"
        "def _run():\n"
        "    return subprocess.Popen(['x'], env=_probe_env())\n"
    )
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert violations == []


def test_rejects_module_local_env_builder_without_isolation() -> None:
    source = (
        "import subprocess\n"
        "def _probe_env():\n"
        "    return {'ONLY': '1'}\n"
        "def _run():\n"
        "    return subprocess.Popen(['x'], env=_probe_env())\n"
    )
    violations = audit_process_creation_source(
        source, "test_synthetic.py", reviewed_modules=_ALLOWED
    )
    assert len(violations) == 1


def test_process_call_dataclass_keeps_location() -> None:
    call = ProcessCall(module="m.py", lineno=3, qualified_name="subprocess.run")
    assert (call.module, call.lineno, call.qualified_name) == (
        "m.py",
        3,
        "subprocess.run",
    )


# ── Lógica de aislamiento y fingerprint ──────────────────────────────────────────────


def test_isolated_process_heartbeat_dir_is_absolute_and_outside_repo(
    tmp_path: Path,
) -> None:
    directory = isolated_process_heartbeat_dir(tmp_path)
    assert directory.is_absolute()
    assert directory != process_isolation.REPO_ROOT
    assert process_isolation.REPO_ROOT not in directory.parents


def test_pin_and_ensure_force_isolation(tmp_path: Path) -> None:
    base = tmp_path / "base"
    env: dict[str, str] = {}
    pin_process_heartbeat(env, base)
    assert env[PROCESS_HEARTBEAT_DIR_ENV] == str(
        isolated_process_heartbeat_dir(base)
    )
    assert_process_heartbeat_isolated(env)

    # Un env que apunta al repo se corrige.
    env[PROCESS_HEARTBEAT_DIR_ENV] = str(process_isolation.REPO_HEARTBEAT_DIR)
    ensure_process_heartbeat_isolated(env, base)
    assert_process_heartbeat_isolated(env)

    # Un override explícito fuera del repo se respeta.
    custom = (tmp_path / "custom").resolve()
    env[PROCESS_HEARTBEAT_DIR_ENV] = str(custom)
    ensure_process_heartbeat_isolated(env, base)
    assert env[PROCESS_HEARTBEAT_DIR_ENV] == str(custom)


@pytest.mark.parametrize(
    "env",
    [
        {},
        {PROCESS_HEARTBEAT_DIR_ENV: ""},
        {PROCESS_HEARTBEAT_DIR_ENV: "relative/heartbeat"},
        {PROCESS_HEARTBEAT_DIR_ENV: str(process_isolation.REPO_ROOT)},
        {PROCESS_HEARTBEAT_DIR_ENV: str(process_isolation.REPO_HEARTBEAT_DIR)},
    ],
)
def test_assert_rejects_missing_relative_or_repo_paths(env: dict[str, str]) -> None:
    with pytest.raises(AssertionError):
        assert_process_heartbeat_isolated(env)


def test_fingerprint_detects_new_modified_and_removed_heartbeats(
    tmp_path: Path,
) -> None:
    (tmp_path / "scheduler-heartbeat.json").write_text(
        '{"at": "1"}', encoding="utf-8"
    )
    (tmp_path / "otro.json").write_text('{"x": 1}', encoding="utf-8")
    before = fingerprint_heartbeats(tmp_path)
    assert set(before) == {"scheduler-heartbeat.json"}

    (tmp_path / "queue-heartbeat.json").write_text('{"at": "2"}', encoding="utf-8")
    after_new = fingerprint_heartbeats(tmp_path)
    assert changed_heartbeats(before, after_new) == ["queue-heartbeat.json"]

    (tmp_path / "scheduler-heartbeat.json").write_text(
        '{"at": "3"}', encoding="utf-8"
    )
    after_modified = fingerprint_heartbeats(tmp_path)
    assert changed_heartbeats(after_new, after_modified) == [
        "scheduler-heartbeat.json"
    ]

    (tmp_path / "queue-heartbeat.json").unlink()
    after_removed = fingerprint_heartbeats(tmp_path)
    assert changed_heartbeats(after_modified, after_removed) == [
        "queue-heartbeat.json"
    ]


def test_fingerprint_of_missing_directory_is_empty(tmp_path: Path) -> None:
    assert fingerprint_heartbeats(tmp_path / "no-existe") == {}

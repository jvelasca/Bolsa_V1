"""Aislamiento de los latidos de proceso en tests.

El proceso ``scheduler_worker`` escribe ``scheduler-heartbeat.json`` en
``<repo>/logs/agent/`` cuando ``BOLSA_PROCESS_HEARTBEAT_DIR`` no está fijado. Ese
directorio no está trackeado por git, así que un test que lance el worker real puede
sobrescribir el latido histórico del launcher sin que ``git status`` lo detecte.

Este módulo concentra la política en un solo sitio: el fixture autouse de
``conftest.py`` manda los latidos a un temporal, los tests de procesos pueden pedir un
directorio aislado con :func:`isolated_process_heartbeat_dir` y la guarda de sesión
compara el fingerprint de ``logs/agent/*-heartbeat.json`` antes y después.

Igual que ``_day_watch_guard.py``, vive fuera del ``conftest`` para poder probar su
lógica sin arrancar una sesión de pytest anidada.
"""

from __future__ import annotations

import ast
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

#: Variable de entorno que redirige el directorio de latidos de proceso.
PROCESS_HEARTBEAT_DIR_ENV = "BOLSA_PROCESS_HEARTBEAT_DIR"

#: Subdirectorio que se crea bajo la base temporal elegida por el llamante.
PROCESS_HEARTBEAT_SUBDIR = "process-heartbeat"

#: Patrón de artefactos que el scheduler/cola escriben (p. ej. scheduler-heartbeat.json).
HEARTBEAT_ARTIFACT_GLOB = "*-heartbeat.json"

#: Raíz del repositorio (``apps/api-python/tests/_process_isolation.py`` -> raíz).
REPO_ROOT = Path(__file__).resolve().parents[3]

#: Directorio donde el producto deja los latidos por defecto.
REPO_HEARTBEAT_DIR = REPO_ROOT / "logs" / "agent"

Fingerprint = tuple[str, int, int, str]


def isolated_process_heartbeat_dir(base: Path) -> Path:
    """Devuelve un directorio absoluto de latidos fuera del árbol del repositorio."""
    return Path(base).resolve() / PROCESS_HEARTBEAT_SUBDIR


def _points_outside_repo(raw: str, repo_root: Path) -> bool:
    """``True`` si ``raw`` es una ruta absoluta que no vive dentro de ``repo_root``."""
    try:
        path = Path(raw)
        if not path.is_absolute():
            return False
        resolved = path.resolve()
        root = Path(repo_root).resolve()
    except OSError:
        return False
    return resolved != root and root not in resolved.parents


def pin_process_heartbeat(env: dict[str, str], base: Path) -> None:
    """Fija de forma forzada el directorio de latidos de un entorno de subproceso."""
    env[PROCESS_HEARTBEAT_DIR_ENV] = str(isolated_process_heartbeat_dir(base))


def ensure_process_heartbeat_isolated(env: dict[str, str], base: Path) -> None:
    """Defensa en profundidad: corrige un entorno ausente o apuntando al repo.

    Respeta un override explícito que ya apunte fuera del repositorio (útil para tests
    que quieren aislar en un ``tmp_path`` propio).
    """
    current = (env.get(PROCESS_HEARTBEAT_DIR_ENV) or "").strip()
    if current and _points_outside_repo(current, REPO_ROOT):
        return
    pin_process_heartbeat(env, base)


def assert_process_heartbeat_isolated(
    env: Mapping[str, str],
    repo_root: Path = REPO_ROOT,
) -> Path:
    """Valida que ``env`` tiene un directorio de latidos absoluto y fuera del repo."""
    raw = (env.get(PROCESS_HEARTBEAT_DIR_ENV) or "").strip()
    assert raw, f"{PROCESS_HEARTBEAT_DIR_ENV} no está definido en el entorno del subproceso"
    path = Path(raw)
    assert path.is_absolute(), f"{PROCESS_HEARTBEAT_DIR_ENV} debe ser absoluto: {raw}"
    resolved = path.resolve()
    root = Path(repo_root).resolve()
    assert resolved != root, f"{PROCESS_HEARTBEAT_DIR_ENV} no puede ser la raíz del repo: {raw}"
    assert root not in resolved.parents, (
        f"{PROCESS_HEARTBEAT_DIR_ENV} no puede vivir dentro del repo: {raw}"
    )
    return resolved


def fingerprint_heartbeats(base: Path = REPO_HEARTBEAT_DIR) -> dict[str, Fingerprint]:
    """``{fichero: (sha256, bytes, mtime_ns, contenido_json)}`` de ``*-heartbeat.json``.

    El cuarto campo es el JSON canónico (claves ordenadas) cuando el fichero es JSON
    válido; si no, el texto crudo. Se usa para diagnosticar una reescritura, no como
    sustituto del hash.
    """
    result: dict[str, Fingerprint] = {}
    if not base.exists():
        return result
    for path in sorted(base.glob(HEARTBEAT_ARTIFACT_GLOB)):
        if not path.is_file():
            continue
        try:
            raw = path.read_bytes()
            stat = path.stat()
        except OSError as exc:
            result[path.name] = (f"<error:{type(exc).__name__}>", 0, 0, "")
            continue
        try:
            parsed = json.loads(raw.decode("utf-8"))
            content = json.dumps(
                parsed,
                sort_keys=True,
                ensure_ascii=True,
                separators=(",", ":"),
            )
        except (UnicodeDecodeError, json.JSONDecodeError):
            content = raw.decode("utf-8", errors="replace")
        result[path.name] = (
            hashlib.sha256(raw).hexdigest(),
            len(raw),
            stat.st_mtime_ns,
            content,
        )
    return result


def changed_heartbeats(
    before: Mapping[str, Fingerprint],
    after: Mapping[str, Fingerprint],
) -> list[str]:
    """Nombres de latidos nuevos, borrados o modificados entre dos fingerprints."""
    names = sorted(set(before) | set(after))
    return [name for name in names if before.get(name) != after.get(name)]


# ── Guarda estática de puntos de creación de procesos ────────────────────────────────

#: Ficheros de test auditados que pueden crear procesos reales (rutas relativas a
#: ``apps/api-python/tests``). Un módulo NUEVO con una llamada de creación de procesos
#: falla hasta que se audite su entorno y se añada aquí de forma explícita.
REVIEWED_PROCESS_MODULES: frozenset[str] = frozenset(
    {
        "chaos/live_a7/test_c3_crash_injection_recovery_worker.py",
        "test_a9_scheduler_process_pg_zero_human.py",
        "test_auto_paper_evidence_restart_pg.py",
        "test_auto_wave1_audit_clis.py",
        "test_golden_day_v2_process_pg.py",
    }
)

_SUBPROCESS_FUNCS = frozenset({"Popen", "run", "call", "check_call", "check_output"})
_OS_PROCESS_FUNCS = frozenset(
    {
        "system",
        "popen",
        "fork",
        "forkpty",
        "spawnl",
        "spawnle",
        "spawnlp",
        "spawnlpe",
        "spawnv",
        "spawnve",
        "spawnvp",
        "spawnvpe",
        "execl",
        "execle",
        "execlp",
        "execlpe",
        "execv",
        "execve",
        "execvp",
        "execvpe",
        "posix_spawn",
        "posix_spawnp",
    }
)
_PROCESS_FUNCS_BY_MODULE: dict[str, frozenset[str]] = {
    "subprocess": _SUBPROCESS_FUNCS,
    "os": _OS_PROCESS_FUNCS,
    "asyncio": frozenset({"create_subprocess_exec", "create_subprocess_shell"}),
    "multiprocessing": frozenset({"Process", "Pool"}),
}
_PROCESS_DOTTED_FUNCS = frozenset(
    {
        "asyncio.subprocess.create_subprocess_exec",
        "asyncio.subprocess.create_subprocess_shell",
        "multiprocessing.context.BaseContext.Process",
        "multiprocessing.context.BaseContext.Pool",
    }
)
_ISOLATION_HELPER_NAMES = frozenset(
    {"pin_process_heartbeat", "ensure_process_heartbeat_isolated"}
)


@dataclass(frozen=True)
class ProcessCall:
    """Una llamada de creación de procesos localizada en un fichero de test."""

    module: str
    lineno: int
    qualified_name: str


def _import_maps(tree: ast.AST) -> tuple[dict[str, str], dict[str, str]]:
    module_aliases: dict[str, str] = {}
    symbol_aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    module_aliases[alias.asname] = alias.name
                else:
                    root = alias.name.split(".")[0]
                    module_aliases[root] = root
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                if alias.name == "*":
                    continue
                symbol_aliases[alias.asname or alias.name] = (
                    f"{node.module}.{alias.name}"
                )
    return module_aliases, symbol_aliases


def _qualified_name(
    func: ast.expr,
    module_aliases: Mapping[str, str],
    symbol_aliases: Mapping[str, str],
) -> str | None:
    if isinstance(func, ast.Name):
        return symbol_aliases.get(func.id, func.id)
    parts: list[str] = []
    cur: ast.expr = func
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(module_aliases.get(cur.id, cur.id))
        return ".".join(reversed(parts))
    return None


def _is_process_call(qualified: str) -> bool:
    if qualified in _PROCESS_DOTTED_FUNCS:
        return True
    module, _, attr = qualified.rpartition(".")
    return attr in _PROCESS_FUNCS_BY_MODULE.get(module, frozenset())


def find_process_creation_calls(
    source: str,
    filename: str = "<string>",
) -> list[ProcessCall]:
    """Localiza las llamadas de creación de procesos de un fichero Python.

    Resuelve alias de importación (``import subprocess as sp``,
    ``from subprocess import Popen``). No cuenta anotaciones de tipo, comentarios,
    docstrings ni excepciones como ``subprocess.TimeoutExpired``.
    """
    tree = ast.parse(source, filename=filename)
    module_aliases, symbol_aliases = _import_maps(tree)
    calls: list[ProcessCall] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        qualified = _qualified_name(node.func, module_aliases, symbol_aliases)
        if qualified and _is_process_call(qualified):
            calls.append(
                ProcessCall(
                    module=filename,
                    lineno=node.lineno,
                    qualified_name=qualified,
                )
            )
    return sorted(calls, key=lambda call: (call.lineno, call.qualified_name))


def _parent_map(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _owned_nodes(scope: ast.AST) -> list[ast.AST]:
    """Nodos que pertenecen al ámbito, sin entrar en funciones/clases anidadas."""
    nodes: list[ast.AST] = []
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        nodes.append(node)
        if isinstance(
            node,
            (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef),
        ):
            continue
        stack.extend(ast.iter_child_nodes(node))
    return nodes


def _is_heartbeat_key_node(node: ast.AST) -> bool:
    """¿Es el nombre o la constante de la variable de aislamiento del heartbeat?"""
    if isinstance(node, ast.Constant):
        return node.value == PROCESS_HEARTBEAT_DIR_ENV
    if isinstance(node, ast.Name):
        return node.id == "PROCESS_HEARTBEAT_DIR_ENV"
    if isinstance(node, ast.Attribute):
        return node.attr == "PROCESS_HEARTBEAT_DIR_ENV"
    return False


def _contains_heartbeat_key(node: ast.AST) -> bool:
    return any(_is_heartbeat_key_node(child) for child in ast.walk(node))


def _is_inherited_env_expr(
    expr: ast.expr,
    module_aliases: Mapping[str, str],
    symbol_aliases: Mapping[str, str],
) -> bool:
    """``True`` si la expresión copia/referencia el ``os.environ`` heredado."""
    if isinstance(expr, ast.Call):
        qualified = _qualified_name(expr.func, module_aliases, symbol_aliases)
        if qualified == "os.environ.copy":
            return True
        if isinstance(expr.func, ast.Name) and expr.func.id == "dict":
            args = list(expr.args)
            if len(args) == 1 and _is_inherited_env_expr(
                args[0], module_aliases, symbol_aliases
            ):
                return True
        return False
    return _qualified_name(expr, module_aliases, symbol_aliases) == "os.environ"


def _scope_removes_heartbeat_key(scope: ast.AST) -> bool:
    for node in _owned_nodes(scope):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "pop" and any(
                _contains_heartbeat_key(arg) for arg in node.args
            ):
                return True
        if isinstance(node, ast.Delete):
            for target in node.targets:
                if isinstance(target, ast.Subscript) and _contains_heartbeat_key(
                    target.slice
                ):
                    return True
    return False


def _scope_pins_heartbeat_key(scope: ast.AST) -> bool:
    """``True`` si el ámbito fija ``BOLSA_PROCESS_HEARTBEAT_DIR`` en un env."""
    for node in _owned_nodes(scope):
        if isinstance(node, ast.Call):
            qualified = _qualified_name(node.func, {}, {})
            func_attr = (
                node.func.attr if isinstance(node.func, ast.Attribute)
                else node.func.id if isinstance(node.func, ast.Name)
                else None
            )
            if qualified and qualified.rpartition(".")[2] in _ISOLATION_HELPER_NAMES:
                return True
            if func_attr in _ISOLATION_HELPER_NAMES:
                return True
            if isinstance(node.func, ast.Attribute) and node.func.attr in {
                "setdefault",
                "update",
            }:
                if any(_contains_heartbeat_key(arg) for arg in node.args):
                    return True
        if isinstance(node, ast.Subscript) and _contains_heartbeat_key(node.slice):
            return True
    return False


def _function_returns_isolated_env(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    module_aliases: Mapping[str, str],
    symbol_aliases: Mapping[str, str],
) -> bool:
    if _scope_pins_heartbeat_key(fn):
        return True
    for node in _owned_nodes(fn):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
            for key in node.value.keys:
                if key is not None and _is_heartbeat_key_node(key):
                    return True
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            value = node.value
            if value is not None and _is_inherited_env_expr(
                value, module_aliases, symbol_aliases
            ):
                return not _scope_removes_heartbeat_key(fn)
    return False


def _local_functions(tree: ast.AST) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    return {
        node.name: node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _env_expr_is_isolated(
    env_expr: ast.expr,
    tree: ast.Module,
    call_node: ast.Call,
    parents: Mapping[ast.AST, ast.AST],
    module_aliases: Mapping[str, str],
    symbol_aliases: Mapping[str, str],
    functions: Mapping[str, ast.FunctionDef | ast.AsyncFunctionDef],
) -> bool:
    if isinstance(env_expr, ast.Constant) and env_expr.value is None:
        return True

    if isinstance(env_expr, ast.Dict):
        for key, value in zip(env_expr.keys, env_expr.values, strict=False):
            if key is not None and _is_heartbeat_key_node(key):
                return True
            if key is None and _is_inherited_env_expr(
                value, module_aliases, symbol_aliases
            ):
                return True
        return False

    if _is_inherited_env_expr(env_expr, module_aliases, symbol_aliases):
        return True

    if isinstance(env_expr, ast.Call):
        func = env_expr.func
        if isinstance(func, ast.Name):
            target = functions.get(func.id)
            if target is not None:
                return _function_returns_isolated_env(
                    target, module_aliases, symbol_aliases
                )
        # ``dict(os.environ)`` y ``os.environ.copy()`` ya se han aceptado arriba.
        return False

    if isinstance(env_expr, ast.Name):
        var_name = env_expr.id
        scopes: list[ast.AST] = []
        cur: ast.AST | None = parents.get(call_node)
        while cur is not None:
            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                scopes.append(cur)
            cur = parents.get(cur)
        scopes.append(tree)
        for scope in scopes:
            if _scope_pins_heartbeat_key(scope):
                return True
            for node in _owned_nodes(scope):
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = (
                        node.targets if isinstance(node, ast.Assign) else [node.target]
                    )
                    if not any(
                        isinstance(target, ast.Name) and target.id == var_name
                        for target in targets
                    ):
                        continue
                    value = node.value
                    if value is None:
                        continue
                    if _is_inherited_env_expr(value, module_aliases, symbol_aliases):
                        return not _scope_removes_heartbeat_key(scope)
                    if isinstance(value, ast.Call) and isinstance(
                        value.func, ast.Name
                    ):
                        target = functions.get(value.func.id)
                        if target is not None and _function_returns_isolated_env(
                            target, module_aliases, symbol_aliases
                        ):
                            return not _scope_removes_heartbeat_key(scope)
                    return False
        return False

    return False


def audit_process_creation_source(
    source: str,
    filename: str,
    *,
    reviewed_modules: frozenset[str] = REVIEWED_PROCESS_MODULES,
) -> list[str]:
    """Devuelve las violaciones de higiene de un fichero (vacío si cumple)."""
    tree = ast.parse(source, filename=filename)
    module_aliases, symbol_aliases = _import_maps(tree)
    calls = find_process_creation_calls(source, filename)
    if not calls:
        return []
    violations: list[str] = []
    if filename not in reviewed_modules:
        violations.append(
            f"{filename}: módulo con creación de procesos no auditado ({', '.join(c.qualified_name for c in calls)}); audita su entorno y añádelo a REVIEWED_PROCESS_MODULES"
        )
    parents = _parent_map(tree)
    functions = _local_functions(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        qualified = _qualified_name(node.func, module_aliases, symbol_aliases)
        if not qualified or not _is_process_call(qualified):
            continue
        env_kw = next((kw.value for kw in node.keywords if kw.arg == "env"), None)
        if env_kw is None:
            continue  # Hereda os.environ del proceso pytest (fixture autouse).
        if not _env_expr_is_isolated(
            env_kw,
            tree,
            node,
            parents,
            module_aliases,
            symbol_aliases,
            functions,
        ):
            violations.append(
                f"{filename}:{node.lineno}: {qualified} recibe un env sin "
                f"{PROCESS_HEARTBEAT_DIR_ENV} aislado (usa os.environ heredado, fija la clave o usa el helper)"
            )
    return violations


def audit_tests_tree(
    tests_root: Path,
    *,
    reviewed_modules: frozenset[str] = REVIEWED_PROCESS_MODULES,
) -> list[str]:
    """Audita todos los ``*.py`` de ``tests_root`` y devuelve las violaciones."""
    violations: list[str] = []
    for path in sorted(Path(tests_root).rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        relative = path.relative_to(tests_root).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
        except OSError as exc:
            violations.append(f"{relative}: no se pudo leer ({exc})")
            continue
        violations.extend(
            audit_process_creation_source(
                source,
                relative,
                reviewed_modules=reviewed_modules,
            )
        )
    return violations

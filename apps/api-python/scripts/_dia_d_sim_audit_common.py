"""Helpers comunes de los scripts de auditoría de solo lectura del Gate 0 DÍA-D.

- Abre engine/sesión de lectura sin ejecutar migraciones ni escrituras.
- Resuelve el universo con tres modos mutuamente excluyentes:
  ``--value-symbol``, ``--estudio`` (LISTA ESTUDIO id ``estudio``, sin crearla) y
  ``--universe`` explícito.
- Emite el informe JSON determinista y calcula el código de salida estricto.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import selectors
import subprocess
import sys
from collections.abc import Callable, Coroutine, Mapping
from datetime import date
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DOTENV = _REPO_ROOT / ".env"
ESTUDIO_LIST_ID = "estudio"
READONLY_SESSION_SQL = "SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"


class UniverseResolutionError(RuntimeError):
    """Universo no resoluble en modo auditoría de solo lectura."""


def add_universe_arguments(
    parser: argparse.ArgumentParser,
    *,
    required: bool = True,
) -> argparse._MutuallyExclusiveGroup:
    group = parser.add_mutually_exclusive_group(required=required)
    group.add_argument(
        "--value-symbol",
        type=str,
        default=None,
        help="Símbolo único a auditar (p. ej. OR)",
    )
    group.add_argument(
        "--estudio",
        action="store_true",
        help="Todos los valores de la LISTA ESTUDIO (lista id='estudio')",
    )
    group.add_argument(
        "--universe",
        type=str,
        default=None,
        help="Identificadores separados por coma (ticker o instrument_id)",
    )
    return group


def universe_mode_from_args(args: argparse.Namespace) -> str | None:
    if getattr(args, "value_symbol", None):
        return "value"
    if getattr(args, "estudio", False):
        return "estudio"
    if getattr(args, "universe", None):
        return "explicit"
    return None


def universe_arguments_count(args: argparse.Namespace) -> int:
    count = 0
    if getattr(args, "value_symbol", None):
        count += 1
    if getattr(args, "estudio", False):
        count += 1
    if getattr(args, "universe", None):
        count += 1
    return count


def parse_t0(raw: object) -> str:
    text = str(raw or "").strip()[:10]
    if not text:
        raise ValueError("--t0 es obligatorio (YYYY-MM-DD)")
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"--t0 inválido: {raw!r}") from exc
    return text


async def resolve_universe_identifiers(
    session: Any,
    args: argparse.Namespace,
) -> dict[str, Any]:
    """Devuelve ``{mode, source, symbols}``; en modo estudio lee sin crear la lista."""
    mode = universe_mode_from_args(args)
    if mode == "value":
        symbol = str(args.value_symbol or "").strip().upper()
        if not symbol:
            raise UniverseResolutionError("value_symbol_empty")
        return {
            "mode": "value",
            "source": "argument:--value-symbol",
            "symbols": [symbol],
        }
    if mode == "explicit":
        raw = [part.strip() for part in str(args.universe or "").split(",")]
        symbols = [part for part in raw if part]
        if not symbols:
            raise UniverseResolutionError("universe_empty")
        return {
            "mode": "explicit",
            "source": "argument:--universe",
            "symbols": list(dict.fromkeys(symbols)),
        }
    if mode == "estudio":
        from bolsa_infrastructure.database.repositories.list_repository import (
            SqlAlchemyListRepository,
        )

        detail = await SqlAlchemyListRepository(session).get_by_id(ESTUDIO_LIST_ID)
        if detail is None:
            raise UniverseResolutionError("estudio_list_missing")
        symbols = [
            str(instrument_id).strip()
            for instrument_id in detail.instrument_ids
            if str(instrument_id or "").strip()
        ]
        symbols = list(dict.fromkeys(symbols))
        if not symbols:
            raise UniverseResolutionError("estudio_list_empty")
        return {
            "mode": "estudio",
            "source": f"lista:{ESTUDIO_LIST_ID}",
            "symbols": symbols,
        }
    raise UniverseResolutionError("universe_mode_missing")


async def resolve_universe_instruments(
    session: Any,
    symbols: list[str],
) -> tuple[list[Any], str | None]:
    """Resuelve identidades canónicas capturando ``InstrumentResolutionError``."""
    from bolsa_infrastructure.database.repositories.instrument_identity_repository import (
        InstrumentResolutionError,
        resolve_canonical_instruments,
    )

    try:
        resolved = await resolve_canonical_instruments(session, symbols)
    except InstrumentResolutionError as exc:
        return [], str(exc)
    return sorted(resolved.values(), key=lambda item: item.key), None


def load_runtime_settings() -> Any:
    from dotenv import load_dotenv

    load_dotenv(_DOTENV, override=False)
    from bolsa_infrastructure.config import get_settings

    get_settings.cache_clear()
    return get_settings()


def enable_readonly_default(dbapi_connection: Any, _connection_record: Any = None) -> None:
    """Fuerza transacciones ``READ ONLY`` en cada conexión del engine de auditoría."""
    previous_autocommit = dbapi_connection.autocommit
    try:
        dbapi_connection.autocommit = True
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute(READONLY_SESSION_SQL)
        finally:
            close = getattr(cursor, "close", None)
            if close is not None:
                close()
    finally:
        dbapi_connection.autocommit = previous_autocommit


def create_readonly_database() -> tuple[Any, Any]:
    """Crea engine y session factory sin ejecutar migraciones ni DDL.

    Además de no escribir explícitamente, la sesión PostgreSQL se abre con
    transacciones de solo lectura (``default_transaction_read_only`` a nivel de
    sesión), de modo que cualquier INSERT/UPDATE/DDL indirecto falla cerrado.
    """
    from sqlalchemy import event

    from bolsa_infrastructure.database.session import create_engine, create_session_factory

    settings = load_runtime_settings()
    engine = create_engine(settings)
    event.listen(engine.sync_engine, "connect", enable_readonly_default)
    factory = create_session_factory(engine)
    return engine, factory


async def with_readonly_session[T](
    callback: Callable[[Any], Coroutine[Any, Any, T]],
) -> T:
    """Ejecuta ``callback(session)`` en sesión de lectura y libera el engine."""
    engine, factory = create_readonly_database()
    try:
        async with factory() as session:
            return await callback(session)
    finally:
        dispose = getattr(engine, "dispose", None)
        if dispose is not None:
            await dispose()


def run_async[T](coro: Coroutine[Any, Any, T]) -> T:
    """Ejecuta con SelectorEventLoop en Windows (psycopg async no soporta Proactor)."""
    if sys.platform == "win32":
        with asyncio.Runner(
            loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())
        ) as runner:
            return runner.run(coro)
    return asyncio.run(coro)


def emit_report(report: Mapping[str, Any], out: Path | None) -> int:
    """Escribe el informe (``--out`` y stdout) y devuelve el código de salida."""
    from bolsa_application.dia_d_sim_audit import exit_code_for, serialize_audit_report

    text = serialize_audit_report(report)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return exit_code_for(report.get("overall"))


def load_json_file(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def collect_code_metadata() -> dict[str, Any]:
    """SHA/versión/dirty de forma tolerante a errores (auditoría reproducible)."""

    def _git(*args: str) -> str | None:
        try:
            proc = subprocess.run(
                ["git", *args],
                cwd=_REPO_ROOT,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if proc.returncode != 0:
            return None
        return proc.stdout.strip()

    sha = _git("rev-parse", "HEAD")
    status = _git("status", "--porcelain")
    version: str | None = None
    version_file = _REPO_ROOT / "apps" / "api-python" / "pyproject.toml"
    try:
        text = version_file.read_text(encoding="utf-8")
        match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
        if match:
            version = match.group(1)
    except OSError:
        version = None
    return {
        "sha": sha or None,
        "packageVersion": version,
        "dirty": None if status is None else bool(status),
    }

#!/usr/bin/env python3
"""Compuerta de cobertura PIT previa al E2E del Sim Walk (#132).

Modos de universo (mutuamente excluyentes, solo lectura, sin migraciones)::

    # Por valor único
    uv run --no-sync python apps/api-python/scripts/dia_d_sim_pit_preflight.py \\
        --t0 2026-01-15 --value-symbol OR --out preflight-or.json

    # Todos los valores de la LISTA ESTUDIO (id canónico "estudio", sin crearla)
    uv run --no-sync python apps/api-python/scripts/dia_d_sim_pit_preflight.py \\
        --t0 2026-01-15 --estudio --out preflight-estudio.json

    # Universo explícito por compatibilidad
    uv run --no-sync python apps/api-python/scripts/dia_d_sim_pit_preflight.py \\
        --t0 2026-01-15 --universe OR,SAN.MC --out preflight.json

Resuelve los identificadores con la misma resolución canónica que el worker,
consulta ``instrument_sector_observations`` (``as_of <= t0``) y OHLCV ``<= t0``,
y devuelve un informe JSON con sector/procedencia, sesiones válidas, ADV y
divisa por instrumento. Sale con código ``2`` si hay cualquier hueco, si falta
la LISTA ESTUDIO o si hay error de lectura/esquema. No ejecuta migraciones ni
escribe en base de datos.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from collections.abc import Coroutine
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _dia_d_sim_audit_common as audit_common  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DOTENV = _REPO_ROOT / ".env"

logger = logging.getLogger("dia_d_sim_pit_preflight")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Preflight de cobertura PIT (sector + ADV + divisa) para Sim Walk"
    )
    parser.add_argument("--t0", type=str, required=True, help="Fecha de corte YYYY-MM-DD")
    audit_common.add_universe_arguments(parser, required=True)
    parser.add_argument(
        "--allow-sector-as-of-fallback",
        action="store_true",
        help="Permite sector posterior a t0 como fallback declarado (aviso)",
    )
    parser.add_argument("--out", type=Path, default=None, help="Ruta del informe JSON")
    return parser.parse_args(argv)


def _blocked_report(
    *,
    t0: str,
    gaps: list[str],
    universe_mode: str | None,
    universe_source: str | None,
) -> dict[str, Any]:
    from bolsa_application.dia_d_sim_pit_preflight import gap_message

    return {
        "schemaVersion": "dia-d-sim-pit-preflight-v1",
        "ok": False,
        "t0": t0,
        "gaps": gaps,
        "blockingGaps": list(gaps),
        "warnings": [],
        "gapMessages": [gap_message(gap) for gap in gaps],
        "summary": {
            "total": 0,
            "ready": 0,
            "blocked": 0,
            "readySymbols": [],
        },
        "instruments": [],
        "universeMode": universe_mode,
        "universeSource": universe_source,
    }


def _universe_source_for_args(args: argparse.Namespace) -> tuple[str | None, str | None]:
    mode = audit_common.universe_mode_from_args(args)
    if mode == "value":
        return mode, "argument:--value-symbol"
    if mode == "estudio":
        return mode, f"lista:{audit_common.ESTUDIO_LIST_ID}"
    if mode == "explicit":
        return mode, "argument:--universe"
    return None, None


async def _run(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    from bolsa_api.services.dia_d_sim_pit_preflight import (
        collect_pit_preflight_report,
    )

    t0 = audit_common.parse_t0(args.t0)
    mode_fallback, source_fallback = _universe_source_for_args(args)
    engine, factory = audit_common.create_readonly_database()
    try:
        async with factory() as session:
            try:
                selection = await audit_common.resolve_universe_identifiers(session, args)
            except audit_common.UniverseResolutionError as exc:
                return 2, _blocked_report(
                    t0=t0,
                    gaps=[str(exc)],
                    universe_mode=mode_fallback,
                    universe_source=source_fallback,
                )
            report = await collect_pit_preflight_report(
                session,
                identifiers=list(selection["symbols"]),
                t0=t0,
                allow_sector_as_of_fallback=bool(
                    getattr(args, "allow_sector_as_of_fallback", False)
                ),
                universe_mode=str(selection["mode"]),
                universe_source=str(selection["source"]),
            )
            return (0 if report["ok"] else 2), report
    finally:
        await engine.dispose()


def _run_async[T](coro: Coroutine[Any, Any, T]) -> T:
    """Ejecuta con SelectorEventLoop en Windows (psycopg async no soporta Proactor)."""
    if sys.platform == "win32":
        import selectors

        with asyncio.Runner(
            loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())
        ) as runner:
            return runner.run(coro)
    return asyncio.run(coro)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _parse_args(argv)
    try:
        code, report = _run_async(_run(args))
        text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.out is not None:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(text, encoding="utf-8")
        sys.stdout.write(text)
        return code
    except Exception as exc:  # noqa: BLE001 — CLI: mensaje claro, código 2
        logger.exception("sim walk pit preflight failed")
        print(f"blocked: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

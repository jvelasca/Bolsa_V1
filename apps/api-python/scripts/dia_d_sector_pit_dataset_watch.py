#!/usr/bin/env python3
"""Vigilancia de solo lectura del dataset sectorial PIT — Gate 0 DÍA-D.

Comprueba la cobertura y procedencia de ``instrument_sector_observations``
sobre el universo canónico (por defecto la LISTA ESTUDIO, 81 instrumentos) y
repite cada ``--interval`` segundos hasta que el dataset queda ``COMPLETE``.

Uso::

    # Una pasada (estado actual del dataset)
    uv run --no-sync python apps/api-python/scripts/dia_d_sector_pit_dataset_watch.py \\
        --t0 2026-11-02 --estudio --once --out dataset-estudio.json

    # Vigilancia continua hasta completitud (sin migraciones ni escrituras)
    uv run --no-sync python apps/api-python/scripts/dia_d_sector_pit_dataset_watch.py \\
        --t0 2026-11-02 --estudio --watch --interval 30 --out dataset-estudio.json

Solo lee ``instruments``, ``lists``/``list_items`` (LISTA ESTUDIO sin crearla) y
``instrument_sector_observations`` dentro de una sesión PostgreSQL READ ONLY;
no ejecuta migraciones ni escribe en base de datos. Códigos de salida:

- ``0``: dataset ``COMPLETE`` (universo exacto cubierto, sin bloqueos).
- ``2``: ``BLOCKED``, o ``NOT_STARTED``/``IN_PROGRESS`` con ``--once``/timeout.
- ``1``: error de argumentos.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _dia_d_sim_audit_common as audit_common  # noqa: E402

logger = logging.getLogger("dia_d_sector_pit_dataset_watch")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Vigilancia de solo lectura de cobertura/procedencia del dataset sectorial PIT"
        )
    )
    parser.add_argument("--t0", type=str, required=True, help="Fecha de corte YYYY-MM-DD")
    audit_common.add_universe_arguments(parser, required=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--once",
        action="store_true",
        help="Ejecuta una única pasada y sale (comportamiento por defecto)",
    )
    mode.add_argument(
        "--watch",
        action="store_true",
        help="Repite cada --interval hasta COMPLETE, BLOCKED o --timeout",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=30.0,
        help="Segundos entre pasadas en modo --watch (por defecto 30)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Límite opcional en segundos para --watch",
    )
    parser.add_argument(
        "--max-age-days",
        type=int,
        default=0,
        help=(
            "Umbral informativo de frescura en días (0 = solo observaciones del "
            "día de referencia). No altera el estado ni el código de salida."
        ),
    )
    parser.add_argument("--out", type=Path, default=None, help="Ruta del informe JSON final")
    args = parser.parse_args(argv)
    if audit_common.universe_mode_from_args(args) is None:
        args.estudio = True
    return args


def _universe_source(args: argparse.Namespace) -> str | None:
    mode = audit_common.universe_mode_from_args(args)
    if mode == "value":
        return "argument:--value-symbol"
    if mode == "estudio":
        return f"lista:{audit_common.ESTUDIO_LIST_ID}"
    if mode == "explicit":
        return "argument:--universe"
    return None


def _serialize(report: dict[str, Any]) -> str:
    return (
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n"
    )


def _blocked_snapshot(
    *,
    t0: str,
    reason: str,
    today: Any,
    universe_mode: str | None,
    universe_source: str | None,
    max_age_days: int = 0,
) -> dict[str, Any]:
    from bolsa_application.dia_d_sector_pit_dataset_analysis import (
        analyze_sector_pit_dataset,
    )

    report = analyze_sector_pit_dataset(
        [],
        universe_ids=[],
        t0=t0,
        today=today,
        max_age_days=max_age_days,
    )
    report["status"] = "BLOCKED"
    report["issues"] = [reason]
    report["universeMode"] = universe_mode
    report["universeSource"] = universe_source
    return report


async def _snapshot_async(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    from bolsa_application.dia_d_sector_pit_dataset_analysis import (
        analyze_sector_pit_dataset,
    )
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        SqlAlchemyInstrumentSectorObservationRepository,
    )

    t0 = str(args.t0)
    today = datetime.now(UTC).date()
    mode = audit_common.universe_mode_from_args(args)
    source = _universe_source(args)
    engine, factory = audit_common.create_readonly_database()
    try:
        async with factory() as session:
            try:
                selection = await audit_common.resolve_universe_identifiers(session, args)
                resolved, identity_error = await audit_common.resolve_universe_instruments(
                    session,
                    list(selection["symbols"]),
                )
                if identity_error is not None:
                    raise audit_common.UniverseResolutionError(identity_error)
                canonical_ids = sorted({item.instrument_id for item in resolved})
                repo = SqlAlchemyInstrumentSectorObservationRepository(session)
                history = await repo.list_for_instruments(canonical_ids)
                report = analyze_sector_pit_dataset(
                    history,
                    universe_ids=canonical_ids,
                    t0=t0,
                    today=today,
                    max_age_days=int(args.max_age_days),
                )
                report["universeMode"] = str(selection["mode"])
                report["universeSource"] = str(selection["source"])
            except audit_common.UniverseResolutionError as exc:
                report = _blocked_snapshot(
                    t0=t0,
                    reason=str(exc),
                    today=today,
                    universe_mode=mode,
                    universe_source=source,
                    max_age_days=int(args.max_age_days),
                )
            return (0 if report.get("status") == "COMPLETE" else 2), report
    finally:
        dispose = getattr(engine, "dispose", None)
        if dispose is not None:
            await dispose()


def _snapshot(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    return audit_common.run_async(_snapshot_async(args))


def run_cycles(
    snapshot_fn: Callable[[], tuple[int, dict[str, Any]]],
    *,
    once: bool,
    interval: float,
    timeout: float | None,
    emit: Callable[[dict[str, Any]], None] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> tuple[int, dict[str, Any]]:
    """Ejecuta pasadas hasta COMPLETE, BLOCKED, ``once`` o timeout."""
    started = monotonic()
    last_report: dict[str, Any] = {}
    while True:
        _, report = snapshot_fn()
        last_report = report
        if emit is not None:
            emit(report)
        status = str(report.get("status") or "")
        if status == "COMPLETE":
            return 0, report
        if once or status == "BLOCKED":
            return 2, report
        if timeout is not None:
            remaining = timeout - (monotonic() - started)
            if remaining <= 0:
                return 2, last_report
            sleep(min(interval, remaining))
        else:
            sleep(interval)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _parse_args(argv)
    try:
        args.t0 = audit_common.parse_t0(args.t0)
    except ValueError as exc:
        print(f"usage error: {exc}", file=sys.stderr)
        return 1
    if args.interval <= 0:
        print("usage error: --interval debe ser > 0", file=sys.stderr)
        return 1
    if args.timeout is not None and args.timeout <= 0:
        print("usage error: --timeout debe ser > 0", file=sys.stderr)
        return 1
    if args.max_age_days < 0:
        print("usage error: --max-age-days debe ser >= 0", file=sys.stderr)
        return 1

    once = not bool(args.watch)

    def _emit(report: dict[str, Any]) -> None:
        sys.stdout.write(_serialize(report))

    code, report = run_cycles(
        lambda: _snapshot(args),
        once=once,
        interval=float(args.interval),
        timeout=float(args.timeout) if args.timeout is not None else None,
        emit=_emit,
    )
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(_serialize(report), encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())

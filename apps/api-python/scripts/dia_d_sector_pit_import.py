#!/usr/bin/env python3
"""Importador CLI de observaciones PIT de sector (fuente histórica externa).

Uso::

    uv run --no-sync python apps/api-python/scripts/dia_d_sector_pit_import.py \\
        --input observaciones_sector.json --dry-run

El fichero debe ser una lista (o ``{"observations": [...]}``) de objetos con
``instrument_id`` (id canónico del catálogo), ``as_of`` (YYYY-MM-DD, fecha en la
que la clasificación era conocida/efectiva según la fuente), ``sector``,
``source``, ``source_reference``, ``source_version`` y ``retrieved_at``.

Códigos: ``0`` ok (incluye dry-run sin conflictos); ``2`` bloqueado por
conflictos, rechazos o error de BD; ``1`` uso incorrecto.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from collections.abc import Coroutine
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _dia_d_sim_audit_common as audit_common  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DOTENV = _REPO_ROOT / ".env"

logger = logging.getLogger("dia_d_sector_pit_import")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Importa observaciones PIT de sector con procedencia verificable"
    )
    parser.add_argument("--input", type=Path, required=True, help="JSON de observaciones")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Valida y genera informe sin escribir en la BD",
    )
    parser.add_argument("--out", type=Path, default=None, help="Ruta opcional del informe JSON")
    return parser.parse_args(argv)


def _load_rows(path: Path) -> list[Any]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(raw, dict):
        raw_rows = raw.get("observations")
    else:
        raw_rows = raw
    if not isinstance(raw_rows, list):
        raise RuntimeError("input debe ser una lista o {observations: [...]}")
    return list(raw_rows)


def _write_report(report: dict[str, Any], out: Path | None) -> None:
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)


async def _run(args: argparse.Namespace) -> int:
    from dotenv import load_dotenv
    from sqlalchemy import select

    load_dotenv(_DOTENV, override=False)
    from bolsa_application.dia_d_sector_pit_import import (
        SectorObservationRecord,
        build_sector_observation_import_plan,
    )
    from bolsa_infrastructure.database.models.tables import InstrumentRow
    from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
        InstrumentSectorObservationInsert,
        SqlAlchemyInstrumentSectorObservationRepository,
    )

    rows = _load_rows(args.input)
    if args.dry_run:
        # El dry-run es de solo lectura: no aplica migraciones ni escribe.
        engine, factory = audit_common.create_readonly_database()
    else:
        from bolsa_infrastructure.config import get_settings
        from bolsa_infrastructure.database.migrations import ensure_migrated
        from bolsa_infrastructure.database.session import (
            create_engine,
            create_session_factory,
        )

        get_settings.cache_clear()
        settings = get_settings()
        await asyncio.to_thread(ensure_migrated)
        engine = create_engine(settings)
        factory = create_session_factory(engine)
    try:
        async with factory() as session:
            instrument_rows = (
                await session.execute(select(InstrumentRow.id))
            ).all()
            known_instrument_ids = {
                str(row[0]).strip().lower(): str(row[0]).strip()
                for row in instrument_rows
                if str(row[0] or "").strip()
            }
            candidate_ids: set[str] = set()
            for row in rows:
                if not isinstance(row, dict):
                    continue
                raw_id = str(
                    row.get("instrument_id") or row.get("instrumentId") or ""
                ).strip()
                canonical = known_instrument_ids.get(raw_id.lower())
                if canonical:
                    candidate_ids.add(canonical)
            repo = SqlAlchemyInstrumentSectorObservationRepository(session)
            existing_rows = await repo.list_for_instruments(sorted(candidate_ids))
            existing = [
                SectorObservationRecord(
                    instrument_id=row.instrument_id,
                    as_of=row.as_of,
                    sector=row.sector,
                    source=row.source,
                    source_reference=row.source_reference,
                    source_version=row.source_version,
                    retrieved_at=row.retrieved_at,
                )
                for row in existing_rows
            ]
            plan = build_sector_observation_import_plan(
                rows,
                known_instrument_ids=known_instrument_ids,
                existing=existing,
                today=datetime.now(UTC).date(),
            )
            report: dict[str, Any] = {
                "ok": plan.ok,
                "dryRun": bool(args.dry_run),
                "applied": False,
                **plan.summary(),
                "toInsert": [
                    {
                        "instrumentId": row.instrument_id,
                        "asOf": row.as_of,
                        "sector": row.sector,
                        "source": row.source,
                        "sourceReference": row.source_reference,
                        "sourceVersion": row.source_version,
                        "retrievedAt": row.retrieved_at,
                    }
                    for row in plan.to_insert
                ],
                "duplicates": list(plan.duplicates),
                "conflicts": list(plan.conflicts),
                "rejected": list(plan.rejected),
            }
            if not plan.ok:
                _write_report(report, args.out)
                return 2
            if args.dry_run:
                _write_report(report, args.out)
                return 0
            inserted = await repo.insert_observations(
                [
                    InstrumentSectorObservationInsert(
                        instrument_id=row.instrument_id,
                        as_of=row.as_of,
                        sector=row.sector,
                        source=row.source,
                        source_reference=row.source_reference,
                        source_version=row.source_version,
                        retrieved_at=row.retrieved_at,
                    )
                    for row in plan.to_insert
                ]
            )
            expected = len(plan.to_insert)
            if inserted < expected:
                # Otro escritor concurrente insertó alguna de nuestras claves entre
                # el plan y la escritura (ON CONFLICT DO NOTHING): no se sobrescribe,
                # pero si el contenido difiere el lote entero es conflicto.
                current_rows = await repo.list_for_instruments(sorted(candidate_ids))
                current_by_key = {
                    (row.instrument_id, str(row.as_of)[:10]): row
                    for row in current_rows
                }
                concurrent_conflicts: list[dict[str, Any]] = []
                concurrent_duplicates: list[dict[str, Any]] = []
                for row in plan.to_insert:
                    stored = current_by_key.get((row.instrument_id, row.as_of[:10]))
                    if stored is None:
                        continue
                    matches = (
                        stored.sector.strip() == row.sector.strip()
                        and stored.source.strip() == row.source.strip()
                        and stored.source_reference.strip()
                        == row.source_reference.strip()
                        and stored.source_version.strip()
                        == row.source_version.strip()
                    )
                    entry: dict[str, Any] = {
                        "instrumentId": row.instrument_id,
                        "asOf": row.as_of,
                        "existingSector": stored.sector,
                        "incomingSector": row.sector,
                        "existingSource": stored.source,
                        "incomingSource": row.source,
                        "reason": (
                            "duplicate_concurrent"
                            if matches
                            else "conflict_concurrent"
                        ),
                    }
                    if matches:
                        concurrent_duplicates.append(entry)
                    else:
                        concurrent_conflicts.append(entry)
                report["duplicates"] = [*report["duplicates"], *concurrent_duplicates]
                report["conflicts"] = [*report["conflicts"], *concurrent_conflicts]
                if concurrent_conflicts:
                    await session.rollback()
                    report["ok"] = False
                    report["applied"] = False
                    report["inserted"] = 0
                    _write_report(report, args.out)
                    return 2
            await session.commit()
            report["applied"] = inserted > 0
            report["inserted"] = inserted
            _write_report(report, args.out)
            return 0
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
        return _run_async(_run(args))
    except Exception as exc:  # noqa: BLE001 — CLI: mensaje claro, código 2
        logger.exception("sector pit import failed")
        print(f"blocked: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

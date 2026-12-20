#!/usr/bin/env python3
"""Importador CLI de vintages FA PIT (``fa_statement_pack_v2``).

Uso::

    uv run --no-sync python apps/api-python/scripts/dia_d_fa_pit_import.py \\
        --input fa_vintages.json --dry-run

El fichero de entrada es un objeto con procedencia (``instrumentId``,
``source``, ``sourceReference``, ``retrievedAt``) y un ``pack`` con
``schemaVersion=fa_statement_pack_v2``, ``capturedAt`` real y los historiales
``balanceSheetHistory`` / ``incomeStatementHistory`` / ``cashflowStatementHistory``.
Cada fila exige ``endDate``, ``availableAt`` oficial, ``availableAtSource`` y
campos financieros numéricos.

Códigos: ``0`` ok (incluye dry-run sin conflictos); ``2`` bloqueado por
conflictos, rechazos o error de BD; ``1`` uso incorrecto.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from collections.abc import Coroutine, Mapping
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _dia_d_sim_audit_common as audit_common  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DOTENV = _REPO_ROOT / ".env"

logger = logging.getLogger("dia_d_fa_pit_import")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Importa vintages FA PIT con disponibilidad oficial verificable"
    )
    parser.add_argument("--input", type=Path, required=True, help="JSON del lote FA")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Valida y genera informe sin escribir en la BD",
    )
    parser.add_argument("--out", type=Path, default=None, help="Ruta opcional del informe JSON")
    return parser.parse_args(argv)


def _load_payload(path: Path) -> Mapping[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, Mapping):
        raise RuntimeError("input debe ser un objeto JSON con procedencia y pack")
    return raw


def _write_report(report: dict[str, Any], out: Path | None) -> None:
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)


def _canonical_hash(value: Any) -> str | None:
    if value is None:
        return None
    canonical = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return sha256(canonical.encode("utf-8")).hexdigest()


def _candidate_report(candidate: Any) -> dict[str, Any]:
    return {
        "history": candidate.history,
        "endDate": candidate.end_date,
        "availableAt": candidate.available_at,
        "availableAtSource": candidate.available_at_source,
        "materialSha256": candidate.material_sha256,
        "row": candidate.row,
    }


async def _run(args: argparse.Namespace) -> int:
    from dotenv import load_dotenv
    from sqlalchemy import select

    load_dotenv(_DOTENV, override=False)
    from bolsa_application.dia_d_fa_pit_import import build_fa_pit_import_plan
    from bolsa_infrastructure.database.models.tables import InstrumentRow

    input_bytes = args.input.read_bytes()
    input_sha256 = sha256(input_bytes).hexdigest()
    payload = _load_payload(args.input)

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
            raw_instrument = str(
                payload.get("instrumentId") or payload.get("instrument_id") or ""
            ).strip()
            canonical = known_instrument_ids.get(raw_instrument.lower())
            instrument_row: Any = None
            previous_snapshot: dict[str, Any] | None = None
            previous_pack: dict[str, Any] | None = None
            if canonical is not None:
                statement = select(InstrumentRow).where(InstrumentRow.id == canonical)
                if not args.dry_run:
                    statement = statement.with_for_update()
                instrument_row = (await session.execute(statement)).scalar_one_or_none()
                if instrument_row is not None and isinstance(
                    instrument_row.profile_snapshot, Mapping
                ):
                    previous_snapshot = dict(instrument_row.profile_snapshot)
                    raw_pack = previous_snapshot.get("statementPack")
                    if isinstance(raw_pack, Mapping):
                        previous_pack = dict(raw_pack)

            plan = build_fa_pit_import_plan(
                payload,
                known_instrument_ids=known_instrument_ids,
                previous_pack=previous_pack,
                today=datetime.now(UTC).date(),
            )
            previous_hash = _canonical_hash(previous_pack)
            merged_hash = (
                _canonical_hash(plan.merged_pack)
                if plan.merged_pack is not None
                else previous_hash
            )
            report: dict[str, Any] = {
                "ok": plan.ok,
                "dryRun": bool(args.dry_run),
                "applied": False,
                "appliedRows": 0,
                "instrumentId": plan.instrument_id,
                "source": plan.source,
                "sourceReference": plan.source_reference,
                "sourceVersion": plan.source_version,
                "retrievedAt": plan.retrieved_at,
                "capturedAt": plan.captured_at,
                "inputSha256": input_sha256,
                "previousPackSha256": previous_hash,
                "mergedPackSha256": merged_hash,
                "counts": plan.summary(),
                "previousRowCounts": dict(plan.previous_row_counts),
                "mergedRowCounts": dict(plan.merged_row_counts),
                "toInsert": [_candidate_report(row) for row in plan.to_insert],
                "rowsAdded": [_candidate_report(row) for row in plan.rows_added],
                "duplicates": list(plan.duplicates),
                "discarded": list(plan.discarded),
                "conflicts": list(plan.conflicts),
                "rejected": list(plan.rejected),
            }
            if not plan.ok:
                _write_report(report, args.out)
                return 2
            if args.dry_run:
                _write_report(report, args.out)
                return 0
            if instrument_row is None:
                report["ok"] = False
                report["rejected"] = [
                    *report["rejected"],
                    {
                        "rowIndex": -1,
                        "reasons": [f"instrument_row_missing:{plan.instrument_id}"],
                    },
                ]
                _write_report(report, args.out)
                return 2
            if not plan.rows_added or plan.merged_pack is None:
                # Idempotente: todo era duplicado/contenido ya presente; no se escribe.
                _write_report(report, args.out)
                return 0
            new_snapshot = dict(previous_snapshot or {})
            new_snapshot["statementPack"] = plan.merged_pack
            instrument_row.profile_snapshot = new_snapshot
            await session.commit()
            report["applied"] = True
            report["appliedRows"] = len(plan.rows_added)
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
        logger.exception("fa pit import failed")
        print(f"blocked: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Auditoría de identidad de instrumentos de solo lectura — Gate 0 DÍA-D.

Uso::

    uv run --no-sync python apps/api-python/scripts/sim_walk_identity_audit.py \\
        --value-symbol OR --out identidad-or.json
    uv run --no-sync python apps/api-python/scripts/sim_walk_identity_audit.py \\
        --estudio --run-id <run> --out identidad-estudio.json
    uv run --no-sync python apps/api-python/scripts/sim_walk_identity_audit.py \\
        --universe OR,SAN.MC --t0 2026-01-20 --out identidad.json

Comprueba resolución canónica, ausencia/ambigüedad/colisión ticker-ID,
casing de ids canónicos y referencias cruzadas en ``ohlcv_bars``,
``instrument_sector_observations``, ``research_trials``,
``estudio_daily_proposals`` y, si se pasa ``--run-id``, en ``dia_d_sim_runs``
(payload/result/bindingContext/strategyIdentity). Solo lectura: sin migraciones
ni escrituras. Cualquier discrepancia produce ``FAIL`` y salida ``2``.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _dia_d_sim_audit_common as audit_common  # noqa: E402

logger = logging.getLogger("sim_walk_identity_audit")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Auditoría de identidad canónica y referencias cruzadas (solo lectura)"
    )
    parser.add_argument(
        "--t0",
        type=str,
        default=None,
        help="Fecha de corte opcional YYYY-MM-DD (informativa)",
    )
    audit_common.add_universe_arguments(parser, required=True)
    parser.add_argument("--run-id", type=str, default=None, help="Run de dia_d_sim_runs a cruzar")
    parser.add_argument("--out", type=Path, default=None, help="Ruta del informe JSON")
    return parser.parse_args(argv)


def _universe_source(args: argparse.Namespace) -> str | None:
    mode = audit_common.universe_mode_from_args(args)
    if mode == "value":
        return "argument:--value-symbol"
    if mode == "estudio":
        return f"lista:{audit_common.ESTUDIO_LIST_ID}"
    if mode == "explicit":
        return "argument:--universe"
    return None


def _blocked_report(
    *,
    reason: str,
    t0: str | None,
    mode: str | None,
    source: str | None,
    run_id: str | None,
    code: dict[str, Any],
) -> dict[str, Any]:
    from bolsa_application.dia_d_sim_audit import build_audit_report, make_check

    checks = [
        make_check(
            "G0-PIT-10",
            "FAIL",
            expected="universo resoluble con identidad canónica única",
            observed=reason,
            evidence={"universeMode": mode, "universeSource": source},
        ),
        make_check(
            "G0-PIT-11",
            "NOT_RUN",
            expected="misma identidad canónica en todas las capas",
            observed="no ejecutado",
            reason=reason,
        ),
    ]
    if run_id is not None:
        checks.append(
            make_check(
                "G0-ID-RUN-01",
                "NOT_RUN",
                expected="run coherente con el universo auditado",
                observed="no ejecutado",
                reason=reason,
            )
        )
    return build_audit_report(
        audit="identity",
        checks=checks,
        run_id=run_id,
        code=code,
        inputs={
            "t0": t0,
            "universe": [],
            "universeMode": mode,
            "universeSource": source,
        },
        issues=[reason],
    )


async def _audit(args: argparse.Namespace) -> dict[str, Any]:
    from sqlalchemy import func, or_, select

    from bolsa_application.dia_d_sim_audit import build_audit_report
    from bolsa_application.dia_d_sim_identity_audit import audit_identity, collect_run_symbols
    from bolsa_infrastructure.database.models.tables import (
        DiaDSimRunRow,
        EstudioDailyProposalRow,
        InstrumentRow,
        InstrumentSectorObservationRow,
        OhlcvBarRow,
        ResearchEvidenceRow,
        ResearchTrialRow,
    )

    t0 = audit_common.parse_t0(args.t0) if args.t0 else None
    code = audit_common.collect_code_metadata()
    mode_fallback = audit_common.universe_mode_from_args(args)
    source_fallback = _universe_source(args)
    engine, factory = audit_common.create_readonly_database()
    try:
        async with factory() as session:
            try:
                selection = await audit_common.resolve_universe_identifiers(session, args)
            except audit_common.UniverseResolutionError as exc:
                return _blocked_report(
                    reason=str(exc),
                    t0=t0,
                    mode=mode_fallback,
                    source=source_fallback,
                    run_id=args.run_id,
                    code=code,
                )
            identifiers = list(selection["symbols"])

            run_data: dict[str, Any] | None = None
            if args.run_id is not None:
                run_row = (
                    await session.execute(
                        select(
                            DiaDSimRunRow.id,
                            DiaDSimRunRow.payload,
                            DiaDSimRunRow.result,
                        ).where(DiaDSimRunRow.id == str(args.run_id))
                    )
                ).first()
                if run_row is None:
                    run_data = {
                        "runId": str(args.run_id),
                        "missing": True,
                        "payload": {},
                        "result": {},
                    }
                else:
                    run_data = {
                        "runId": str(run_row[0]),
                        "payload": dict(run_row[1] or {}),
                        "result": dict(run_row[2] or {}),
                    }

            run_symbols = collect_run_symbols(run_data)
            lowered_terms = sorted(
                {str(term).strip().lower() for term in [*identifiers, *run_symbols] if str(term).strip()}
            )
            catalog_rows_raw = (
                await session.execute(
                    select(
                        InstrumentRow.id,
                        InstrumentRow.symbol,
                        InstrumentRow.currency,
                    ).where(
                        or_(
                            func.lower(InstrumentRow.id).in_(lowered_terms),
                            func.lower(InstrumentRow.symbol).in_(lowered_terms),
                        )
                    )
                )
            ).all()
            catalog_rows = [
                {
                    "id": str(row[0]),
                    "symbol": str(row[1] or ""),
                    "currency": row[2],
                }
                for row in catalog_rows_raw
            ]

            resolved_list, resolution_error = await audit_common.resolve_universe_instruments(
                session,
                identifiers,
            )
            resolved_ids = [item.instrument_id for item in resolved_list]
            catalog_ids = [
                str(row["id"]).strip().lower()
                for row in catalog_rows
                if str(row.get("id") or "").strip()
            ]
            candidate_lowers = sorted(
                set(lowered_terms)
                | set(catalog_ids)
                | {str(iid).strip().lower() for iid in resolved_ids if str(iid).strip()}
            )

            table_references: dict[str, list[str]] = {}
            if candidate_lowers:
                for table, column in (
                    ("ohlcv_bars", OhlcvBarRow.instrument_id),
                    (
                        "instrument_sector_observations",
                        InstrumentSectorObservationRow.instrument_id,
                    ),
                    ("research_trials", ResearchTrialRow.instrument_id),
                    ("research_evidence", ResearchEvidenceRow.instrument_id),
                ):
                    rows = (
                        await session.execute(
                            select(column).distinct().where(
                                func.lower(column).in_(candidate_lowers)
                            )
                        )
                    ).all()
                    table_references[table] = [
                        str(row[0]) for row in rows if row[0] is not None
                    ]
                proposal_rows = (
                    await session.execute(
                        select(
                            EstudioDailyProposalRow.instrument_id,
                            EstudioDailyProposalRow.symbol,
                        ).where(
                            or_(
                                func.lower(EstudioDailyProposalRow.instrument_id).in_(
                                    candidate_lowers
                                ),
                                func.lower(EstudioDailyProposalRow.symbol).in_(candidate_lowers),
                            )
                        )
                    )
                ).all()
                table_references["estudio_daily_proposals"] = [
                    str(row[0]) for row in proposal_rows if row[0] is not None
                ]
                proposal_symbols = [
                    {
                        "instrumentId": str(row[0] or ""),
                        "symbol": str(row[1] or ""),
                    }
                    for row in proposal_rows
                ]
            else:
                table_references = {}
                proposal_symbols = []

            result = audit_identity(
                keys=identifiers,
                catalog_rows=catalog_rows,
                table_references=table_references,
                proposal_symbols=proposal_symbols,
                run=run_data,
                resolution_error=resolution_error,
            )
            return build_audit_report(
                audit="identity",
                checks=result["checks"],
                run_id=args.run_id,
                code=code,
                inputs={
                    "t0": t0,
                    "universe": identifiers,
                    "universeMode": str(selection["mode"]),
                    "universeSource": str(selection["source"]),
                },
                frozen={"resolvedInstruments": result["resolved"]},
                issues=list(result["issues"]),
            )
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _parse_args(argv)
    try:
        report = audit_common.run_async(_audit(args))
        return audit_common.emit_report(report, args.out)
    except Exception as exc:  # noqa: BLE001 — CLI: mensaje claro, código 2
        logger.exception("sim walk identity audit failed")
        print(f"blocked: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

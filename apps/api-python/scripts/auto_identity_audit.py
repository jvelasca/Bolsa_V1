#!/usr/bin/env python3
"""A-01 / A-10 — auditoría CLI de identidad canónica transversal AUTO.

Modos:
* Fixture hermético (por defecto): lee ``identity_chain.json`` del paquete
  sintético etiquetado (``fixtureClass=SYNTHETIC_TECHNICAL``).
* ``--db``: lee la BD aislada en transacción READ ONLY (sin migraciones).

Salida: envoltura JSON determinista con ``evidenceHash`` y fecha UTC externa;
exit ``0`` solo si ``overall == PASS`` y ``2`` en cualquier otro caso.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _auto_audit_common as audit_common  # noqa: E402


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Auditoría read-only de identidad canónica transversal AUTO"
    )
    audit_common.add_common_audit_arguments(parser)
    parser.add_argument(
        "--identity-fixture",
        type=str,
        default="identity_chain.json",
        help="Nombre del fixture de identidad dentro del paquete sintético.",
    )
    return parser.parse_args(argv)


def _snapshot_hash(snapshot: Any) -> str:
    canonical = json.dumps(
        snapshot,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _failure_report(
    *,
    check_id: str,
    expected: str,
    message: str,
    inputs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return audit_common.auto_report(
        audit="auto_identity",
        checks=[
            audit_common.make_check(
                check_id,
                "FAIL",
                expected=expected,
                observed=message,
                evidence={"error": message},
            )
        ],
        inputs=inputs or {"inputHash": None},
        issues=[message],
    )


def _fixture_snapshot(args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, Any]]:
    fixtures_dir = Path(args.fixtures)
    audit_common.fixture_manifest(fixtures_dir)
    raw = audit_common.load_fixture_json(fixtures_dir, str(args.identity_fixture))
    snapshot = audit_common.require_synthetic_fixture(raw, "identity_chain")
    return snapshot, {
        "mode": "fixture",
        "fixture": str(args.identity_fixture),
        "fixtureClass": snapshot.get("fixtureClass"),
        "fixtureVersion": snapshot.get("fixtureVersion") or snapshot.get("version"),
    }


async def _load_db_snapshot() -> dict[str, Any]:
    from sqlalchemy import select

    from bolsa_application.auto_identity_audit import AUTO_IDENTITY_LAYERS
    from bolsa_infrastructure.database.models.tables import (
        AutoEvidenceBindingRow,
        AutoExitOrderRow,
        DecisionJournalEntryRow,
        EstudioDailyProposalRow,
        InstrumentRow,
        InstrumentSectorObservationRow,
        OhlcvBarRow,
        PendingOrderRow,
        PortfolioReservationRow,
        ResearchEvidenceRow,
        ResearchTrialRow,
        SimFillFinanceContextRow,
        StrategyCandidateRow,
        StrategyVersionRow,
        TransactionRow,
    )

    async def _load(session: Any) -> dict[str, Any]:
        async def _rows(query: Any) -> list[Any]:
            result = await session.execute(query)
            return list(result.all())

        instruments = [
            {
                "instrumentId": row[0],
                "symbol": row[1],
                "exchange": row[2],
                "currency": row[3],
                "isin": row[4],
            }
            for row in await _rows(
                select(
                    InstrumentRow.id,
                    InstrumentRow.symbol,
                    InstrumentRow.exchange,
                    InstrumentRow.currency,
                    InstrumentRow.isin,
                )
            )
        ]
        ohlcv_ids = [
            {"instrumentId": row[0]}
            for row in await _rows(select(OhlcvBarRow.instrument_id).distinct())
        ]
        sector_ids = [
            {"instrumentId": row[0], "asOf": row[1]}
            for row in await _rows(
                select(
                    InstrumentSectorObservationRow.instrument_id,
                    InstrumentSectorObservationRow.as_of,
                ).distinct()
            )
        ]
        trials = [
            {
                "trialId": row[0],
                "instrumentId": row[1],
                # FK real a ``hypotheses.id``; nunca se expone como proposalId.
                "hypothesisId": row[2],
            }
            for row in await _rows(
                select(
                    ResearchTrialRow.id,
                    ResearchTrialRow.instrument_id,
                    ResearchTrialRow.hypothesis_id,
                )
            )
        ]
        proposals = [
            {
                "proposalId": row[0],
                "instrumentId": row[1],
                "symbol": row[2],
                "decisionId": row[3],
            }
            for row in await _rows(
                select(
                    EstudioDailyProposalRow.id,
                    EstudioDailyProposalRow.instrument_id,
                    EstudioDailyProposalRow.symbol,
                    EstudioDailyProposalRow.decision_id,
                )
            )
        ]
        candidates = [
            {"candidateId": row[0], "instrumentId": row[1]}
            for row in await _rows(
                select(StrategyCandidateRow.id, StrategyCandidateRow.instrument_id)
            )
        ]
        versions = [
            {
                "versionId": row[0],
                "candidateId": row[1],
                "instrumentId": row[2],
            }
            for row in await _rows(
                select(
                    StrategyVersionRow.id,
                    StrategyVersionRow.candidate_id,
                    StrategyVersionRow.instrument_id,
                )
            )
        ]
        journal = [
            {
                "decisionId": row[0],
                "instrumentId": row[1],
                "eventType": row[2],
            }
            for row in await _rows(
                select(
                    DecisionJournalEntryRow.decision_id,
                    DecisionJournalEntryRow.instrument_id,
                    DecisionJournalEntryRow.event_type,
                )
            )
        ]
        reservations = [
            {
                "reservationId": row[0],
                "instrumentId": row[1],
                # Columna real ``exit_order_id`` -> auto_exit_orders.exit_order_id.
                "exitOrderId": row[2],
            }
            for row in await _rows(
                select(
                    PortfolioReservationRow.reservation_id,
                    PortfolioReservationRow.instrument_id,
                    PortfolioReservationRow.exit_order_id,
                )
            )
        ]
        pending_orders = [
            {"pendingOrderId": row[0], "instrumentId": row[1], "symbol": row[2]}
            for row in await _rows(
                select(
                    PendingOrderRow.id,
                    PendingOrderRow.instrument_id,
                    PendingOrderRow.symbol,
                )
            )
        ]
        exits = [
            {
                "exitId": row[0],
                "instrumentId": row[1],
                "reservationId": row[2],
            }
            for row in await _rows(
                select(
                    AutoExitOrderRow.exit_order_id,
                    AutoExitOrderRow.instrument_id,
                    AutoExitOrderRow.reservation_id,
                )
            )
        ]
        transactions_rows = [
            {"transactionId": row[0], "instrumentId": row[1]}
            for row in await _rows(
                select(TransactionRow.id, TransactionRow.instrument_id)
            )
        ]
        fills = [
            {
                "fillId": row[0],
                "instrumentId": row[1],
                "cycleId": row[2],
                "versionId": row[3],
            }
            for row in await _rows(
                select(
                    SimFillFinanceContextRow.execution_id,
                    SimFillFinanceContextRow.instrument_id,
                    SimFillFinanceContextRow.cycle_id,
                    SimFillFinanceContextRow.strategy_version_id,
                )
            )
        ]
        evidences = [
            {"evidenceId": row[0], "instrumentId": row[1], "trialId": row[2]}
            for row in await _rows(
                select(
                    ResearchEvidenceRow.id,
                    ResearchEvidenceRow.instrument_id,
                    ResearchEvidenceRow.trial_id,
                )
            )
        ]
        bindings = [
            {
                "bindingId": row[0],
                "instrumentId": row[1],
                "evidenceId": row[2],
            }
            for row in await _rows(
                select(
                    AutoEvidenceBindingRow.binding_id,
                    AutoEvidenceBindingRow.instrument_id,
                    AutoEvidenceBindingRow.evidence_id,
                )
            )
        ]
        # Todas las capas tienen fuente durable (migración 080 para ``bindings``).
        # Una tabla ausente/ilegible aborta la carga y ``run_audit`` falla cerrado.
        layer_status = {layer: "measured" for layer in AUTO_IDENTITY_LAYERS}
        return {
            "instruments": instruments,
            "ohlcv": ohlcv_ids,
            "sectorObservations": sector_ids,
            "trials": trials,
            "proposals": proposals,
            "candidates": candidates,
            "versions": versions,
            "journal": journal,
            "reservations": reservations,
            "pendingOrders": pending_orders,
            "exits": exits,
            "transactions": transactions_rows,
            "fills": fills,
            "evidences": evidences,
            "bindings": bindings,
            "layerStatus": layer_status,
        }

    return await audit_common.with_readonly_session(_load)


async def run_audit(args: argparse.Namespace) -> int:
    """Implementación asíncrona reutilizable (sin abrir event loops propios)."""
    try:
        audit_common.reject_write_mode(args)
    except SystemExit:
        report = _failure_report(
            check_id="AUTO-ID-READONLY",
            expected="auditoría read-only sin escrituras ni migraciones",
            message="audit_read_only_violation: write/migrate no permitido",
        )
        return audit_common.emit_auto_report(report, args.out)

    try:
        if args.db:
            snapshot = await _load_db_snapshot()
            source_inputs: dict[str, Any] = {"mode": "db_readonly"}
        else:
            snapshot, source_inputs = _fixture_snapshot(args)
    except Exception as exc:  # noqa: BLE001 — fixture/BD ilegible ⇒ FAIL explícito
        report = _failure_report(
            check_id="AUTO-ID-SOURCE",
            expected="fuente de identidad legible y etiquetada",
            message=f"identity_source_unavailable:{type(exc).__name__}:{exc}",
            inputs={"mode": "db_readonly" if args.db else "fixture"},
        )
        return audit_common.emit_auto_report(report, args.out)

    from bolsa_application.auto_identity_audit import audit_auto_identity

    result = audit_auto_identity(snapshot)
    inputs = {
        **source_inputs,
        "inputHash": _snapshot_hash(snapshot),
        "instrumentCount": result.get("instrumentCount", 0),
        "tickerCollisions": result.get("tickerCollisions", {}),
    }
    report = audit_common.auto_report(
        audit="auto_identity",
        checks=result["checks"],
        inputs=inputs,
        issues=result.get("issues", []),
        code=audit_common.collect_code_metadata(),
    )
    return audit_common.emit_auto_report(report, args.out)


def main(argv: list[str] | None = None) -> int:
    """Interfaz CLI síncrona: el event loop solo se crea en este borde."""
    args = _parse_args(argv)
    return audit_common.run_async(run_audit(args))


if __name__ == "__main__":
    raise SystemExit(main())

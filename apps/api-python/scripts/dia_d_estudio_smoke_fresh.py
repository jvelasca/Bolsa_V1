#!/usr/bin/env python3
"""Smoke económico DÍA-D walk-forward con código fresco y feedback aplicado.

Mismo patrón que ``agent-tools/run_san_study_economics_fresh.py``: encola y
reclama el run en la misma transacción (evita colas sin worker), ejecuta
``run_dia_d_sim_run`` y aplica el cierre con fencing y
``persist_study_feedback_after_run`` igual que el worker real.

Uso::

    python apps/api-python/scripts/dia_d_estudio_smoke_fresh.py \\
        --ticker ITX --instrument-id cmvq... --out ...json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
for _path in (
    _REPO_ROOT / "apps" / "api-python" / "src",
    _REPO_ROOT / "packages" / "py" / "application" / "src",
    _REPO_ROOT / "packages" / "py" / "market" / "src",
    _REPO_ROOT / "packages" / "py" / "analytics" / "src",
    _REPO_ROOT / "packages" / "py" / "domain" / "src",
    _REPO_ROOT / "packages" / "py" / "infrastructure" / "src",
):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

ACCOUNT_ID = "default-account-seed"

POLICY: dict[str, Any] = {
    "enabled": True,
    "feedbackMode": "governed",
    "riskBudgetPct": 6.0,
    "buyNotionalMax": 5000.0,
    "buyNotionalMin": 100.0,
    "cashReserveMin": 0.0,
    "maxPositionPct": 20.0,
    "minNamesTarget": 3,
    "sellNotionalMin": 50.0,
    "autoAdoptTopRank": 1,
    "maxOpenPositions": 10,
    "maxSingleNamePct": 20.0,
    "buyNotionalDayMax": None,
    "portfolioGrossMax": None,
    "buyNotionalWeekMax": None,
    "maxRiskPerTradePct": 1.0,
    "autoRotateOnDegrade": True,
    "requireLabValidated": True,
    "maxSectorExposurePct": 40.0,
}


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Smoke económico DÍA-D fresh-code")
    parser.add_argument("--ticker", required=True)
    parser.add_argument("--instrument-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--t0", default="2021-12-21")
    parser.add_argument("--t1", default="2026-12-21")
    parser.add_argument("--mode", default="B")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--initial-capital", type=float, default=100000.0)
    parser.add_argument("--slippage-bps", type=float, default=5.0)
    parser.add_argument("--max-trading-days", type=int, default=1600)
    parser.add_argument("--timeout-s", type=float, default=1200.0)
    return parser.parse_args(argv)


async def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    ticker = args.ticker.strip().upper()
    from bolsa_api.background.dia_d_sim_run_worker import (
        _terminal_progress_from_result,
        _validate_curve_progress,
        run_dia_d_sim_run,
    )
    from bolsa_application.dia_d_sim_runs import EnqueueDiaDSimRun
    from bolsa_application.dia_d_study_feedback import (
        persist_study_feedback_after_run,
    )
    from bolsa_infrastructure.config import get_settings
    from bolsa_infrastructure.database.repositories.dia_d_sim_run_repository import (
        SqlAlchemyDiaDSimRunRepository,
    )
    from bolsa_infrastructure.database.session import (
        create_engine,
        create_session_factory,
    )

    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    try:
        payload = {
            "t0": args.t0,
            "t1": args.t1,
            "mode": args.mode,
            "seed": args.seed,
            "initialCapital": args.initial_capital,
            "slippageBps": args.slippage_bps,
            "valueSymbol": ticker,
            "valueInstrumentId": args.instrument_id,
            "computeContrast": False,
            "labPoolTopK": 5,
            "maxTradingDays": args.max_trading_days,
            "allowSectorAsOfFallback": False,
            "policy": dict(POLICY),
        }
        async with session_factory() as session:
            repo = SqlAlchemyDiaDSimRunRepository(session)
            outcome = await EnqueueDiaDSimRun(repo).execute_with_outcome(
                account_id=ACCOUNT_ID,
                payload=payload,
            )
            if not outcome.created:
                raise RuntimeError(
                    f"active_run_exists:{outcome.run.id}:{outcome.run.status}"
                )
            claimed = await repo.claim_next()
            if claimed is None or claimed.id != outcome.run.id:
                raise RuntimeError("claim_mismatch")
            await session.commit()
            run_id = claimed.id
            print(
                json.dumps(
                    {"runId": run_id, "payload": claimed.payload},
                    ensure_ascii=False,
                    indent=2,
                ),
                flush=True,
            )

        result: dict[str, Any] = await run_dia_d_sim_run(claimed, session_factory)
        _validate_curve_progress(result)
        terminal_progress = _terminal_progress_from_result(result)

        async with session_factory() as session:
            repo = SqlAlchemyDiaDSimRunRepository(session)
            expected = claimed.attempt
            locked = await repo.lock_attempt(run_id, expected_attempt=expected)
            if not locked:
                await session.rollback()
                raise RuntimeError("attempt_mismatch_on_lock")
            if result.get("aborted"):
                applied = await repo.mark_cancelled(
                    run_id,
                    result=result,
                    expected_attempt=expected,
                    progress=terminal_progress,
                )
            else:
                value_symbol = str(result.get("valueSymbol") or ticker).strip()
                try:
                    async with session.begin_nested():
                        await persist_study_feedback_after_run(
                            session,
                            run_id=run_id,
                            account_id=ACCOUNT_ID,
                            instrument_id=args.instrument_id,
                            symbol=value_symbol,
                            experiment=str(
                                result.get("studyExperiment") or ""
                            ).strip(),
                            result=result,
                        )
                except Exception:  # noqa: BLE001
                    import logging

                    logging.getLogger(__name__).exception(
                        "dia_d_study_feedback failed id=%s", run_id
                    )
                    result["feedbackApplied"] = False
                    result["feedbackJournalRecorded"] = False
                    result["feedbackSkipReason"] = "journal_write_failed"
                applied = await repo.complete(
                    run_id,
                    result,
                    expected_attempt=expected,
                    input_hash=str(result.get("inputHash") or "") or None,
                    progress=terminal_progress,
                )
            if not applied:
                await session.rollback()
                raise RuntimeError("complete_not_applied")
            await session.commit()

        async with session_factory() as session:
            repo = SqlAlchemyDiaDSimRunRepository(session)
            final = await repo.get(run_id)
            if final is None:
                raise RuntimeError("final_run_missing")
            artifact = {
                "schemaVersion": "dia-d-estudio-smoke-fresh-v1",
                "ticker": ticker,
                "accountId": final.account_id,
                "run": {
                    "id": final.id,
                    "status": final.status,
                    "payload": final.payload,
                    "progress": final.progress,
                    "result": final.result,
                    "error": final.error,
                    "inputHash": final.input_hash,
                    "attempt": final.attempt,
                    "createdAt": final.created_at,
                    "startedAt": final.started_at,
                    "finishedAt": final.finished_at,
                    "heartbeatAt": final.heartbeat_at,
                },
                "summary": {
                    "status": final.status,
                    "error": final.error,
                    "feedbackApplied": (final.result or {}).get("feedbackApplied"),
                    "feedbackJournalRecorded": (final.result or {}).get(
                        "feedbackJournalRecorded"
                    ),
                    "studyExperiment": (final.result or {}).get("studyExperiment"),
                    "verdict": (final.result or {}).get("verdict")
                    or (final.result or {}).get("dictamen"),
                },
            }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(
            json.dumps(
                {
                    "runId": run_id,
                    "status": final.status,
                    "error": final.error,
                    "inputHash": final.input_hash,
                    "out": str(args.out),
                    "summary": artifact["summary"],
                },
                ensure_ascii=False,
                indent=2,
            ),
            flush=True,
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())

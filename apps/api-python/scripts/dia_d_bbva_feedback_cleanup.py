"""Limpieza selectiva del feedback DÍA-D antiguo (H1) de un instrumento/cuenta.

Contexto
--------
Antes de corregir H1, ``persist_study_feedback_after_run`` escribía el feedback
del estudio usando ``strategyDefinitionId`` como clave de freeze/peso
(``preset:...``), afectando a cualquier instrumento de la cuenta que compartiera
ese preset. Este CLI permite retirar los eventos históricos de auditoría del
estudio de un instrumento concreto (por defecto BBVA) y reconstruir el snapshot
``PortfolioAutoFeedbackState`` plegando los eventos restantes con el mismo
motor ``rehydrate_feedback_state``.

Reglas
------
* **Dry-run por defecto**: sin ``--apply`` abre una sesión PostgreSQL de solo
  lectura (``_dia_d_sim_audit_common.create_readonly_database``) y no escribe
  nada; emite un informe JSON con eventos encontrados, acciones, estado actual,
  estado planificado y plan de cambios.
* **Filtro cerrado (solo legado por preset)**: solo eventos
  ``PortfolioAutoFeedbackEventRow`` cuyo ``account_id`` coincide,
  ``instrument_id`` coincide, ``strategy_definition_id`` no está vacío (alcance
  histórico por preset), ``payload["detail"]`` empieza por ``dia_d_study:`` y,
  si se indican ``--run-id``, pertenecen a alguno de ellos. Los eventos nuevos
  del estudio ya aislados por instrumento (``strategy_definition_id`` nulo) no
  se tocan.
* **``--apply`` explícito y escribible**: exige una transacción escribible
  (``SHOW transaction_read_only``), bloquea el snapshot de la cuenta con
  ``load_feedback_state(..., for_update=True)``, borra únicamente los IDs
  seleccionados y reescribe el snapshot con los eventos restantes en la misma
  transacción. No toca el diario ``dia_d_study_feedback_journal`` ni eventos de
  otros instrumentos/productores. La reconciliación corre **dentro** de la
  misma transacción: el commit solo ocurre si las postcondiciones pasan; si no,
  se hace rollback.
* **Presets compartidos**: los eventos válidos de otros instrumentos que usen
  los mismos presets se preservan y pueden mantener claves ``preset:*`` en el
  snapshot global. El informe lo declara; no es un residuo del ámbito limpiado.

Uso::

    uv run --no-sync python apps/api-python/scripts/dia_d_bbva_feedback_cleanup.py \\
        --account-id <cuenta>

    # aplicar de verdad (borrado + refold + reconciliación):
    uv run --no-sync python apps/api-python/scripts/dia_d_bbva_feedback_cleanup.py \\
        --account-id <cuenta> --apply
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import _dia_d_sim_audit_common as audit_common

#: ``instrument_id`` canónico de BBVA en el catálogo BME.
DEFAULT_INSTRUMENT_ID = "cmvqgdwcw0001xn4gctx3pvn0"
STUDY_DETAIL_PREFIX = "dia_d_study:"
SCHEMA_VERSION = "dia-d-bbva-feedback-cleanup-v2"
SHARED_PRESET_NOTE = (
    "La limpieza retira solo eventos históricos dia_d_study: con alcance por "
    "preset del instrumento indicado. Los eventos válidos de otros instrumentos "
    "con los mismos presets se conservan y pueden mantener claves preset:* en "
    "el snapshot global de la cuenta."
)


def study_detail(event: Mapping[str, Any]) -> str | None:
    """Devuelve ``payload.detail`` si es texto; ``None`` si no consta."""
    payload = event.get("payload")
    if not isinstance(payload, Mapping):
        return None
    detail = payload.get("detail")
    if not isinstance(detail, str):
        return None
    cleaned = detail.strip()
    return cleaned or None


def study_run_id(detail: str | None) -> str | None:
    """Extrae ``run_id`` de ``dia_d_study:<run_id>:<experiment>``."""
    if not detail or not detail.startswith(STUDY_DETAIL_PREFIX):
        return None
    rest = detail[len(STUDY_DETAIL_PREFIX) :]
    run_id = rest.split(":", 1)[0].strip()
    return run_id or None


def study_scope_is_preset(event: Mapping[str, Any]) -> bool:
    """True si el evento histórico usa ``strategyDefinitionId`` como alcance."""
    raw = event.get("strategyDefinitionId")
    return bool(str(raw or "").strip())


def matches_cleanup_filter(
    event: Mapping[str, Any],
    *,
    account_id: str,
    instrument_id: str = DEFAULT_INSTRUMENT_ID,
    run_ids: Sequence[str] = (),
) -> bool:
    """True solo si el evento es feedback legado del estudio del ámbito pedido."""
    wanted_account = str(account_id or "").strip()
    wanted_instrument = str(instrument_id or "").strip()
    if not wanted_account or not wanted_instrument:
        return False
    event_account = str(event.get("accountId") or "").strip()
    if event_account != wanted_account:
        return False
    event_instrument = str(event.get("instrumentId") or "").strip()
    if event_instrument != wanted_instrument:
        return False
    if not study_scope_is_preset(event):
        return False
    detail = study_detail(event)
    if not detail or not detail.startswith(STUDY_DETAIL_PREFIX):
        return False
    wanted_runs = [str(item).strip() for item in run_ids if str(item or "").strip()]
    if wanted_runs:
        return study_run_id(detail) in set(wanted_runs)
    return True


def select_study_feedback_events(
    events: Sequence[Mapping[str, Any]],
    *,
    account_id: str,
    instrument_id: str = DEFAULT_INSTRUMENT_ID,
    run_ids: Sequence[str] = (),
) -> list[Mapping[str, Any]]:
    """Filtra eventos legados del estudio del instrumento/cuenta/runs indicados."""
    return [
        event
        for event in events
        if matches_cleanup_filter(
            event,
            account_id=account_id,
            instrument_id=instrument_id,
            run_ids=run_ids,
        )
    ]


def summarize_state(state: Any) -> dict[str, Any] | None:
    if state is None:
        return None
    to_snapshot = getattr(state, "to_snapshot", None)
    if not callable(to_snapshot):
        return None
    return dict(to_snapshot())


def _event_origin(event: Mapping[str, Any]) -> str:
    detail = study_detail(event)
    if not detail:
        return "unknown"
    if detail.startswith(STUDY_DETAIL_PREFIX):
        return "dia_d_study"
    if ":" in detail:
        return detail.split(":", 1)[0].strip() or "unknown"
    return detail


def summarize_preserved_events(
    events: Sequence[Mapping[str, Any]],
    matched_ids: set[str],
) -> dict[str, Any]:
    """Resumen determinista de eventos que la limpieza no toca."""
    preserved = [
        event
        for event in events
        if str(event.get("id") or "") not in matched_ids
    ]
    by_instrument: dict[str, int] = {}
    by_origin: dict[str, int] = {}
    actions: dict[str, int] = {}
    for event in preserved:
        instrument = str(event.get("instrumentId") or "").strip() or "unknown"
        by_instrument[instrument] = by_instrument.get(instrument, 0) + 1
        origin = _event_origin(event)
        by_origin[origin] = by_origin.get(origin, 0) + 1
        action = str(event.get("action") or "").strip() or "unknown"
        actions[action] = actions.get(action, 0) + 1
    return {
        "count": len(preserved),
        "ids": [str(event.get("id") or "") for event in preserved],
        "byInstrument": dict(sorted(by_instrument.items())),
        "byOrigin": dict(sorted(by_origin.items())),
        "actions": dict(sorted(actions.items())),
    }


def _event_report_row(event: Mapping[str, Any]) -> dict[str, Any]:
    detail = study_detail(event)
    return {
        "id": str(event.get("id") or ""),
        "action": str(event.get("action") or ""),
        "signal": str(event.get("signal") or ""),
        "applied": bool(event.get("applied")),
        "reason": str(event.get("reason") or ""),
        "instrumentId": str(event.get("instrumentId") or ""),
        "strategyDefinitionId": (
            str(event.get("strategyDefinitionId"))
            if event.get("strategyDefinitionId") is not None
            else None
        ),
        "createdAt": event.get("createdAt"),
        "detail": detail,
        "runId": study_run_id(detail),
    }


def build_cleanup_report(
    *,
    account_id: str,
    instrument_id: str,
    run_ids: Sequence[str],
    events: Sequence[Mapping[str, Any]],
    current_state: Any,
    planned_state: Any,
    apply: bool,
    applied: bool = False,
    reconciliation: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Construye el informe determinista a partir de los eventos ya leídos."""
    matched = select_study_feedback_events(
        events,
        account_id=account_id,
        instrument_id=instrument_id,
        run_ids=run_ids,
    )
    matched_ids = [str(event.get("id") or "") for event in matched]
    matched_set = set(matched_ids)
    remaining = [
        event for event in events if str(event.get("id") or "") not in matched_set
    ]
    actions: dict[str, int] = {}
    for event in matched:
        action = str(event.get("action") or "").strip() or "unknown"
        actions[action] = actions.get(action, 0) + 1
    folded_through = str(remaining[-1].get("id") or "") if remaining else ""
    current_snapshot = summarize_state(current_state)
    planned_snapshot = summarize_state(planned_state)
    return {
        "schemaVersion": SCHEMA_VERSION,
        "mode": "apply" if apply else "dry-run",
        "dryRun": not apply,
        "applied": bool(applied),
        "filters": {
            "accountId": account_id,
            "instrumentId": instrument_id,
            "runIds": [str(item).strip() for item in run_ids if str(item or "").strip()],
            "scope": "legacy_preset_dia_d_study",
        },
        "events": [_event_report_row(event) for event in matched],
        "actions": dict(sorted(actions.items())),
        "currentState": current_snapshot,
        "plannedState": planned_snapshot,
        "changePlan": {
            "deleteEventIds": matched_ids,
            "deleteCount": len(matched_ids),
            "remainingEventCount": len(remaining),
            "foldedThroughEventId": folded_through or None,
            "rehydrate": bool(matched_ids),
            "stateChanged": current_snapshot != planned_snapshot,
        },
        "preservedEvents": summarize_preserved_events(events, matched_set),
        "sharedPresetNote": SHARED_PRESET_NOTE,
        "reconciliation": dict(reconciliation) if reconciliation is not None else None,
    }


async def delete_feedback_events(
    session: Any,
    *,
    account_id: str,
    event_ids: Sequence[str],
) -> int:
    """Borra por ID los eventos seleccionados, acotados a la cuenta."""
    ids = [str(event_id) for event_id in event_ids if str(event_id or "").strip()]
    if not ids:
        return 0
    import sqlalchemy as sa

    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackEventRow

    result = await session.execute(
        sa.delete(PortfolioAutoFeedbackEventRow).where(
            PortfolioAutoFeedbackEventRow.account_id == account_id,
            PortfolioAutoFeedbackEventRow.id.in_(ids),
        )
    )
    rowcount = getattr(result, "rowcount", None)
    return int(rowcount) if isinstance(rowcount, int) else len(ids)


async def ensure_writable_transaction(session: Any) -> None:
    """Fail-closed: ``--apply`` exige una transacción PostgreSQL escribible."""
    import sqlalchemy as sa

    result = await session.execute(sa.text("SHOW transaction_read_only"))
    value = str(result.scalar_one() or "").strip().lower()
    if value not in {"off", "false", "0"}:
        raise RuntimeError(
            "La conexión de --apply no es escribible "
            f"(transaction_read_only={value or 'desconocido'})."
        )


async def load_snapshot_cursor(session: Any, *, account_id: str) -> str:
    """Lee ``folded_through_event_id`` del snapshot persistido."""
    import sqlalchemy as sa

    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackStateRow

    value = (
        await session.execute(
            sa.select(PortfolioAutoFeedbackStateRow.folded_through_event_id).where(
                PortfolioAutoFeedbackStateRow.account_id == account_id
            )
        )
    ).scalar_one_or_none()
    return str(value or "")


async def reconcile_after_apply(
    session: Any,
    *,
    account_id: str,
    instrument_id: str,
    run_ids: Sequence[str],
    deleted_ids: Sequence[str],
    preserved_ids: Sequence[str],
    expected_state: Any,
    expected_folded_through: str,
) -> dict[str, Any]:
    """Relee PostgreSQL dentro de la transacción y reconcilia el ``--apply``."""
    from bolsa_application.portfolio_auto_feedback import (
        list_all_feedback_events_chronological,
        load_feedback_state_snapshot,
        rehydrate_feedback_state,
    )

    after_events = await list_all_feedback_events_chronological(
        session, account_id=account_id
    )
    after_state = await load_feedback_state_snapshot(session, account_id=account_id)
    actual_cursor = await load_snapshot_cursor(session, account_id=account_id)
    after_ids = {str(event.get("id") or "") for event in after_events}

    deleted_remaining = [
        str(event_id) for event_id in deleted_ids if str(event_id) in after_ids
    ]
    preserved_missing = [
        str(event_id) for event_id in preserved_ids if str(event_id) not in after_ids
    ]
    residual_target = select_study_feedback_events(
        after_events,
        account_id=account_id,
        instrument_id=instrument_id,
        run_ids=run_ids,
    )
    remaining_for_instrument = select_study_feedback_events(
        after_events,
        account_id=account_id,
        instrument_id=instrument_id,
    )
    refolded = rehydrate_feedback_state(after_events)
    actual_snapshot = summarize_state(after_state)
    refolded_snapshot = summarize_state(refolded)
    expected_snapshot = summarize_state(expected_state)
    expected_cursor = str(expected_folded_through or "")
    checks = {
        "deletedEventsAbsent": not deleted_remaining,
        "preservedEventsPresent": not preserved_missing,
        "noResidualTargetEvents": not residual_target,
        "snapshotMatchesRefold": actual_snapshot == refolded_snapshot,
        "snapshotMatchesPlanned": actual_snapshot == expected_snapshot,
        "foldedThroughMatches": actual_cursor == expected_cursor,
    }
    return {
        "ok": all(checks.values()),
        "checks": checks,
        "missingDeletedEventIds": deleted_remaining,
        "missingPreservedEventIds": preserved_missing,
        "residualTargetEventIds": [
            str(event.get("id") or "") for event in residual_target
        ],
        "remainingHistoricalEventsForInstrumentCount": len(remaining_for_instrument),
        "remainingHistoricalEventsForInstrumentIds": [
            str(event.get("id") or "") for event in remaining_for_instrument
        ],
        "remainingEventCount": len(after_events),
        "snapshotState": actual_snapshot,
        "refoldedState": refolded_snapshot,
        "plannedState": expected_snapshot,
        "foldedThroughEventId": actual_cursor or None,
        "expectedFoldedThroughEventId": expected_cursor or None,
    }


async def run_cleanup(
    session: Any,
    *,
    account_id: str,
    instrument_id: str = DEFAULT_INSTRUMENT_ID,
    run_ids: Sequence[str] = (),
    apply: bool = False,
) -> dict[str, Any]:
    """Lee eventos, calcula el plan y, solo con ``apply=True``, borra y repliega."""
    from bolsa_application.portfolio_auto_feedback import (
        list_all_feedback_events_chronological,
        load_feedback_state,
        load_feedback_state_snapshot,
        rehydrate_feedback_state,
        upsert_feedback_state_snapshot,
    )

    if apply:
        await ensure_writable_transaction(session)
        # Mecanismo canónico (N2): asegura fila, la bloquea FOR UPDATE y conserva
        # el lock hasta el commit/rollback de esta misma transacción.
        current_state = await load_feedback_state(
            session, account_id=account_id, for_update=True
        )
    else:
        current_state = await load_feedback_state_snapshot(
            session, account_id=account_id
        )
    events = await list_all_feedback_events_chronological(
        session, account_id=account_id
    )
    matched = select_study_feedback_events(
        events,
        account_id=account_id,
        instrument_id=instrument_id,
        run_ids=run_ids,
    )
    delete_ids = [str(event.get("id") or "") for event in matched]
    delete_set = set(delete_ids)
    preserved_ids = [
        str(event.get("id") or "")
        for event in events
        if str(event.get("id") or "") not in delete_set
    ]
    remaining = [
        event for event in events if str(event.get("id") or "") not in delete_set
    ]
    planned_state = rehydrate_feedback_state(remaining)
    folded_through = str(remaining[-1].get("id") or "") if remaining else ""

    applied = False
    reconciliation: dict[str, Any] | None = None
    if apply:
        if delete_ids:
            deleted = await delete_feedback_events(
                session, account_id=account_id, event_ids=delete_ids
            )
            if deleted != len(delete_ids):
                raise RuntimeError(
                    "Borrado incompleto: se esperaban "
                    f"{len(delete_ids)} eventos y se borraron {deleted}."
                )
            await upsert_feedback_state_snapshot(
                session,
                account_id=account_id,
                state=planned_state,
                folded_through_event_id=folded_through,
            )
            reconciliation = await reconcile_after_apply(
                session,
                account_id=account_id,
                instrument_id=instrument_id,
                run_ids=run_ids,
                deleted_ids=delete_ids,
                preserved_ids=preserved_ids,
                expected_state=planned_state,
                expected_folded_through=folded_through,
            )
            if reconciliation.get("ok") is not True:
                rollback = getattr(session, "rollback", None)
                if callable(rollback):
                    await rollback()
                raise RuntimeError(
                    "Reconciliación fallida: se aborta el apply y se revierte la transacción."
                )
            await session.commit()
            applied = True
        else:
            # Sin coincidencias no se commitea; se libera el lock de la transacción.
            rollback = getattr(session, "rollback", None)
            if callable(rollback):
                await rollback()

    return build_cleanup_report(
        account_id=account_id,
        instrument_id=instrument_id,
        run_ids=run_ids,
        events=events,
        current_state=current_state,
        planned_state=planned_state,
        apply=apply,
        applied=applied,
        reconciliation=reconciliation,
    )


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Limpia feedback DÍA-D legado del estudio por instrumento y repliega "
            "PortfolioAutoFeedbackState. Dry-run por defecto."
        )
    )
    parser.add_argument(
        "--account-id",
        required=True,
        help="Cuenta cuya realimentación se inspecciona/limpia.",
    )
    parser.add_argument(
        "--instrument-id",
        default=DEFAULT_INSTRUMENT_ID,
        help=f"Instrumento a limpiar (por defecto BBVA: {DEFAULT_INSTRUMENT_ID}).",
    )
    parser.add_argument(
        "--run-id",
        action="append",
        default=[],
        help="Run DÍA-D concreto a limpiar (repetible). Si se omite, todos.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Solo lectura y plan (modo por defecto).",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Borra los eventos seleccionados y reescribe el snapshot.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Ruta opcional donde escribir el informe JSON.",
    )
    return parser.parse_args(argv)


def _open_database(apply: bool) -> tuple[Any, Any]:
    """Dry-run: solo lectura. Apply: conexión escribible desde runtime settings."""
    if apply:
        from bolsa_infrastructure.database.session import (
            create_engine,
            create_session_factory,
        )

        settings = audit_common.load_runtime_settings()
        engine = create_engine(settings)
        return engine, create_session_factory(engine)
    return audit_common.create_readonly_database()


async def _run(args: argparse.Namespace) -> dict[str, Any]:
    engine, factory = _open_database(bool(args.apply))
    try:
        async with factory() as session:
            return await run_cleanup(
                session,
                account_id=str(args.account_id).strip(),
                instrument_id=str(args.instrument_id).strip(),
                run_ids=list(args.run_id or []),
                apply=bool(args.apply),
            )
    finally:
        dispose = getattr(engine, "dispose", None)
        if dispose is not None:
            await dispose()


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    report = audit_common.run_async(_run(args))
    text = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    if args.apply and report.get("applied") is True:
        reconciliation = report.get("reconciliation")
        if not isinstance(reconciliation, Mapping) or reconciliation.get("ok") is not True:
            return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

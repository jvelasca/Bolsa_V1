"""Tests puros de ``auto_operational_monitor`` (M1) — proyección read-only de la cadena AUTO.

No hay I/O: se pasan hechos durables ya leídos (objetos ligeros) y se comprueba la forma del
DTO, el orden de pasos, la declaración de huecos (``unknown``/``absent`` con nota) y la
honestidad de no materializar ``0`` cuando no hay medida.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_application.auto_operational_monitor import (
    AUTO_ACTIVE_STRATEGY_HOLD_EVENT,
    AUTO_CYCLE_SETTLEMENT_EVENT,
    AUTO_ENTRY_DECISION_EVENT,
    AUTO_ENTRY_ORDER_EVENT,
    AUTO_PROTECTION_EVENT,
    MONITOR_READ_SOURCES,
    MONITOR_STATE_COMPLETE,
    MONITOR_STATE_INCOMPLETE,
    OPERATIONAL_STEPS,
    READ_COMPLETE,
    READ_FAILED,
    STEP_ABSENT,
    STEP_REACHED,
    STEP_UNKNOWN,
    _entry_reservation,
    build_operational_monitor,
    read_operational_monitor,
)


def _fill(
    *,
    side: str,
    qty: float,
    price: float,
    cycle_id: str = "cyc-1",
    reference_mid: float | None = None,
    price_source: str | None = None,
) -> Any:
    return SimpleNamespace(
        side=side,
        quantity=qty,
        price=price,
        cycle_id=cycle_id,
        reference_mid=reference_mid,
        # v2.88.25 — la FUENTE de precio realmente usada (migración 047).
        price_source=price_source,
        created_at="2026-01-02T00:00:00Z",
        strategy_version_id="sv-1",
    )


def _engine(**overrides: Any) -> Any:
    base: dict[str, Any] = {
        "engine_id": "auto-sim",
        "state": "RUNNING",
        "venue": "paper",
        "last_tick_at": "2026-01-02T10:00:00Z",
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _reservation(**overrides: Any) -> Any:
    base: dict[str, Any] = {
        "reservation_id": "res-1",
        "cycle_id": "cyc-1",
        "side": "buy",
        "quantity": 10.0,
        "remaining_qty": 0.0,
        "released_qty": 10.0,
        "status": "RELEASED_BY_FILL",
        "created_at": "2026-01-01T00:00:00Z",
        "reserved_risk": 50.0,
        "stop": 95.0,
        "entry": 100.0,
        "instrument_id": "AAPL",
        "strategy_version_id": "sv-1",
        "release_reason": "fill",
        "is_live": False,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _step(steps: list[dict[str, Any]], step_id: str) -> dict[str, Any]:
    return next(step for step in steps if step["id"] == step_id)


def _fact(step: dict[str, Any], key: str) -> dict[str, Any]:
    return next(fact for fact in step["facts"] if fact["key"] == key)


def _hold_fact(hold: dict[str, Any], key: str) -> dict[str, Any]:
    return next(fact for fact in hold["facts"] if fact["key"] == key)


def test_step_order_is_canonical() -> None:
    dto = build_operational_monitor(account_id="acc-1", reservations=[_reservation()])
    cycle = dto["cycles"][0]
    assert [step["id"] for step in cycle["steps"]] == list(OPERATIONAL_STEPS)
    assert dto["readOnly"] is True
    assert dto["key"] == "auto_operational_monitor_v1"


def test_signal_top_n_risk_declared_unknown_without_durable_journal() -> None:
    dto = build_operational_monitor(
        account_id="acc-1", reservations=[_reservation()], fills=[_fill(side="buy", qty=10, price=100)]
    )
    steps = dto["cycles"][0]["steps"]
    for step_id in ("SIGNAL", "TOP_N", "RISK"):
        step = _step(steps, step_id)
        assert step["state"] == STEP_UNKNOWN
        assert step["measurement"] == "UNKNOWN"
        assert step["note"] is not None
    assert "decision_journal_not_durable" in dto["notes"]


def test_journal_entry_turns_signal_reached() -> None:
    entry = SimpleNamespace(
        decision_id="dec-1",
        event_type=AUTO_ENTRY_DECISION_EVENT,
        created_at="2026-01-01T12:00:00Z",
        session_id="sess-a",
        payload={
            "cycleId": "cyc-1",
            "instrumentId": "AAPL",
            "strategyVersion": "sv-1",
            "rank": 1,
            "opportunityScore": 0.9,
        },
    )
    dto = build_operational_monitor(
        account_id="acc-1", reservations=[_reservation()], journal=[entry]
    )
    steps = dto["cycles"][0]["steps"]
    assert _step(steps, "SIGNAL")["state"] == STEP_REACHED
    assert _step(steps, "TOP_N")["state"] == STEP_REACHED
    assert _fact(_step(steps, "TOP_N"), "rank")["value"] == 1


def test_cycle_exposes_strategy_preset_key_when_the_journal_declares_it() -> None:
    """H1 — la identidad EXACTA (``strategyPresetKey``) sale del hecho durable del ciclo.

    Presente cuando el productor la selló en el ``auto_entry_decision`` (se publica también
    como hecho aditivo del paso ``SIGNAL``); ``None`` cuando el hecho no la declara.
    """
    entry = SimpleNamespace(
        decision_id="dec-1",
        event_type=AUTO_ENTRY_DECISION_EVENT,
        created_at="2026-01-01T12:00:00Z",
        session_id="sess-a",
        payload={
            "cycleId": "cyc-1",
            "instrumentId": "AAPL",
            "strategyVersion": "sv-1",
            "strategyPresetKey": "trend",
        },
    )
    dto = build_operational_monitor(
        account_id="acc-1", reservations=[_reservation()], journal=[entry]
    )
    cycle = dto["cycles"][0]
    assert cycle["strategyPresetKey"] == "trend"
    signal_fact = _fact(_step(cycle["steps"], "SIGNAL"), "strategyPresetKey")
    assert signal_fact["value"] == "trend"


def test_cycle_strategy_preset_key_is_absent_when_not_declared() -> None:
    """H1 — sin ``strategyPresetKey`` en el hecho, el ciclo lo declara ``None`` (no lo inventa)."""
    entry = SimpleNamespace(
        decision_id="dec-1",
        event_type=AUTO_ENTRY_DECISION_EVENT,
        created_at="2026-01-01T12:00:00Z",
        session_id="sess-a",
        payload={"cycleId": "cyc-1", "instrumentId": "AAPL", "strategyVersion": "sv-1"},
    )
    dto = build_operational_monitor(
        account_id="acc-1", reservations=[_reservation()], journal=[entry]
    )
    cycle = dto["cycles"][0]
    assert cycle["strategyPresetKey"] is None
    assert all(fact["key"] != "strategyPresetKey" for fact in _step(cycle["steps"], "SIGNAL")["facts"])


def test_top_n_exposes_durable_ranking_motive() -> None:
    """F5 — el paso ``TOP_N`` publica el MOTIVO de selección durable (desglose del score).

    El productor sella el desglose del score de ranking (``opportunityComponents``) en la
    entrada durable de la decisión; el read-model lo publica como el hecho ``components``
    (medido), junto al score y el régimen. ``ranking ≠ decisión``: son los factores del
    ranking, no la cartera.
    """
    entry = SimpleNamespace(
        decision_id="dec-1",
        event_type=AUTO_ENTRY_DECISION_EVENT,
        created_at="2026-01-01T12:00:00Z",
        session_id="sess-a",
        payload={
            "cycleId": "cyc-1",
            "instrumentId": "AAPL",
            "strategyVersion": "sv-1",
            "rank": 2,
            "opportunityScore": 0.71,
            "regime": "trend_up",
            "opportunityComponents": {
                "edge": 0.9,
                "robustness": 0.6,
                "regime_fit": 0.0,
            },
        },
    )
    dto = build_operational_monitor(
        account_id="acc-1", reservations=[_reservation()], journal=[entry]
    )
    step = _step(dto["cycles"][0]["steps"], "TOP_N")
    assert step["state"] == STEP_REACHED
    assert _fact(step, "rank")["value"] == 2
    assert _fact(step, "score")["value"] == 0.71
    assert _fact(step, "regime")["value"] == "trend_up"
    components = _fact(step, "components")
    assert components["value"] == {
        "edge": 0.9,
        "robustness": 0.6,
        "regime_fit": 0.0,
    }
    assert components["measurement"] == "COMPLETE"


def test_top_n_without_durable_motive_does_not_fabricate_one() -> None:
    """Sin desglose durable, ``TOP_N`` NO inventa un ``components``: el hueco se declara.

    El paso sigue ``reached`` por su ``rank``, pero el MOTIVO (``components``) no consta; la
    superficie lo declara «Sin dato todavía» (``UNKNOWN``), nunca un ``0`` ni un relleno.
    """
    entry = SimpleNamespace(
        decision_id="dec-1",
        event_type=AUTO_ENTRY_DECISION_EVENT,
        created_at="2026-01-01T12:00:00Z",
        session_id="sess-a",
        payload={
            "cycleId": "cyc-1",
            "instrumentId": "AAPL",
            "strategyVersion": "sv-1",
            "rank": 1,
            "opportunityScore": 0.9,
        },
    )
    dto = build_operational_monitor(
        account_id="acc-1", reservations=[_reservation()], journal=[entry]
    )
    step = _step(dto["cycles"][0]["steps"], "TOP_N")
    assert step["state"] == STEP_REACHED
    # El motivo NO se fabrica: no hay hecho ``components`` cuando el desglose no es durable.
    assert all(fact["key"] != "components" for fact in step["facts"])


def test_reservation_step_reaches_and_carries_durable_risk() -> None:
    dto = build_operational_monitor(account_id="acc-1", reservations=[_reservation()])
    step = _step(dto["cycles"][0]["steps"], "RESERVATION")
    assert step["state"] == STEP_REACHED
    risk = _fact(step, "reservedRisk")
    assert risk["value"] == 50.0
    assert risk["measurement"] == "COMPLETE"


def test_cycle_without_reservation_declares_absent_not_fabricated() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        fills=[_fill(side="buy", qty=10, price=100)],
        cycle_id="cyc-1",
    )
    step = _step(dto["cycles"][0]["steps"], "RESERVATION")
    assert step["state"] == STEP_ABSENT
    assert step["note"] == "no_reservation_for_cycle"


def test_order_step_unknown_without_durable_exit_intent() -> None:
    dto = build_operational_monitor(account_id="acc-1", reservations=[_reservation()])
    step = _step(dto["cycles"][0]["steps"], "ORDER")
    assert step["state"] == STEP_UNKNOWN
    assert step["note"] == "entry_order_not_durable"


def test_fill_friction_never_materializes_zero_without_reference() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[_fill(side="buy", qty=10, price=100)],
    )
    step = _step(dto["cycles"][0]["steps"], "FILL")
    friction = _fact(step, "appliedFriction")
    assert friction["value"] is None
    assert friction["measurement"] == "UNKNOWN"
    assert _fact(step, "buyVwap")["value"] == 100.0


def test_fill_friction_partial_when_some_references_missing() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100, reference_mid=99.9),
            _fill(side="sell", qty=10, price=110),
        ],
    )
    friction = _fact(_step(dto["cycles"][0]["steps"], "FILL"), "appliedFriction")
    assert friction["value"] is not None
    assert friction["measurement"] == "PARTIAL"


def test_closed_cycle_reuses_cycles_from_fills_for_pnl() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100),
            _fill(side="sell", qty=10, price=110),
        ],
    )
    cycle = dto["cycles"][0]
    assert cycle["closed"] is True
    assert cycle["result"]["pnl"] == 100
    assert _step(cycle["steps"], "CYCLE_CLOSED")["state"] == STEP_REACHED
    # Un ciclo cerrado (``cycles_from_fills``) NO demuestra settlement durable.
    settlement = _step(cycle["steps"], "SETTLEMENT")
    assert settlement["state"] == STEP_UNKNOWN
    assert settlement["measurement"] == "UNKNOWN"
    assert settlement["note"] == "settlement_not_durable"


def test_settlement_is_unknown_and_never_derived_from_cycle_closed() -> None:
    """``fill + PnL + ciclo cerrado`` NO es un settlement durable (regla de la casa).

    Con una costura durable explícita (``settlements``) el paso SÍ alcanza; sin ella se declara.
    """
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100),
            _fill(side="sell", qty=10, price=110),
        ],
    )
    cycle = dto["cycles"][0]
    assert cycle["closed"] is True
    settlement = _step(cycle["steps"], "SETTLEMENT")
    assert settlement["state"] == STEP_UNKNOWN
    assert settlement["note"] == "settlement_not_durable"
    assert settlement["facts"] == []
    assert "settlement_not_durable" in cycle["notes"]

    durable = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[_fill(side="buy", qty=10, price=100)],
        settlements=[
            {
                "cycle_id": "cyc-1",
                "settlementId": "SET-1",
                "pnl": 100,
                "settledAt": "2026-01-02T00:00:00Z",
                # ADR-051 — el hecho durable declara la aritmética con la que se midió el PnL.
                "pnlPolicy": "applied_per_fill_v1",
            }
        ],
    )
    reached = _step(durable["cycles"][0]["steps"], "SETTLEMENT")
    assert reached["state"] == STEP_REACHED
    assert _fact(reached, "settlementId")["value"] == "SET-1"


def test_open_cycle_settlement_pending_and_not_closed() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation(status="OPEN", remaining_qty=10.0, released_qty=0.0, is_live=True)],
        fills=[_fill(side="buy", qty=10, price=100)],
    )
    cycle = dto["cycles"][0]
    assert cycle["closed"] is False
    assert _step(cycle["steps"], "SETTLEMENT")["state"] == STEP_UNKNOWN
    assert _step(cycle["steps"], "CYCLE_CLOSED")["state"] == "pending"


def test_reservation_view_ownership_declared_not_measured() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        reconciliation_entries=(),
        grace_seconds=30.0,
    )
    view = dto["reservations"][0]
    assert view["ownerSession"] is None
    assert view["ownerMeasurement"] == "UNKNOWN"
    assert view["state"] == "RELEASED"
    assert view["fillProgress"]["filled"] == 10.0
    assert view["expires"] is not None


def test_concurrency_declares_unmeasured_when_no_audit() -> None:
    dto = build_operational_monitor(account_id="acc-1", reservations=[_reservation()])
    concurrency = dto["concurrency"]
    for key in ("claimAttempts", "successfulClaims", "lostClaims", "raceConflicts"):
        assert concurrency[key] is None
        assert concurrency[f"{key}Measurement"] == "UNKNOWN"
    assert concurrency["reconciliations"] is None
    assert concurrency["forcedReleases"] == 0


def test_concurrency_counts_audit_entries_when_present() -> None:
    reconciliation = SimpleNamespace(
        decision_id="dec-1",
        created_at="2026-01-03T00:00:00Z",
        session_id="sess-a",
        payload={
            "reservation_id": "res-1",
            "caller": "sess-a",
            "decision": "KEEP",
            "reason": "grace_window_keep",
            "aged": False,
            "graceWindowSeconds": 30,
        },
    )
    claim = SimpleNamespace(
        decision_id="dec-1",
        created_at="2026-01-03T00:00:00Z",
        session_id="sess-b",
        payload={"reservation_id": "res-1", "claimed": False, "conflict": True},
    )
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        reconciliation_entries=[reconciliation],
        claim_entries=[claim],
    )
    view = dto["reservations"][0]
    assert view["reconciliations"][0]["decision"] == "KEEP"
    concurrency = dto["concurrency"]
    assert concurrency["claimAttempts"] == 1
    assert concurrency["successfulClaims"] == 0
    assert concurrency["lostClaims"] == 1
    assert concurrency["raceConflicts"] == 1
    assert concurrency["graceWindowKeeps"] == 1
    assert concurrency["reconciliations"] == 1
    assert concurrency["activeSessions"] == 2
    assert "reconciliation_not_durable" not in dto["notes"]


def test_reconciliation_projection_keeps_the_five_measurement_flags() -> None:
    """Las 5 banderas de medición SOBREVIVEN a la proyección hacia la UI (§14).

    El backend las calcula con rigor en ``build_reservation_reconciliation_entry``; la
    proyección las perdía, así que un ``reason`` NO MEDIDO y uno vacío se veían iguales.
    """
    from bolsa_application.auto_operational_audit import (
        build_reservation_reconciliation_entry,
    )

    entry = build_reservation_reconciliation_entry(
        reservation_id="res-1",
        cycle_id="cyc-1",
        decision="KEEP",
        reason=None,  # NO medido: debe llegar UNKNOWN, nunca COMPLETE.
        mine=True,
        aged=None,
        grace_window_seconds=None,
        actor="sweep",
        session_id="sess-a",
        as_of="2026-01-03T00:00:00Z",
    )
    assert entry is not None
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        reconciliation_entries=[entry],
    )
    event = dto["reservations"][0]["reconciliations"][0]
    assert event["reason"] is None
    assert event["reasonMeasurement"] == "UNKNOWN"
    assert event["callerMeasurement"] == "COMPLETE"
    assert event["agedMeasurement"] == "UNKNOWN"
    assert event["graceWindowMeasurement"] == "UNKNOWN"
    assert event["reconciliationMeasurement"] == "COMPLETE"


def test_reconciliation_projection_declares_unknown_without_measurement_keys() -> None:
    """Un payload antiguo SIN banderas se declara UNKNOWN (nunca se asume COMPLETE)."""
    legacy = SimpleNamespace(
        decision_id="dec-1",
        created_at="2026-01-03T00:00:00Z",
        session_id="sess-a",
        payload={
            "reservation_id": "res-1",
            "caller": "sess-a",
            "decision": "KEEP",
            "reason": "grace_window_keep",
        },
    )
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        reconciliation_entries=[legacy],
    )
    event = dto["reservations"][0]["reconciliations"][0]
    for key in (
        "reasonMeasurement",
        "callerMeasurement",
        "agedMeasurement",
        "graceWindowMeasurement",
        "reconciliationMeasurement",
    ):
        assert event[key] == "UNKNOWN"


def test_concurrency_separates_lost_claims_from_declared_race_conflicts() -> None:
    """``claimed=False`` NO equivale a carrera: solo cuenta como tal si el productor la declara."""
    lost_but_not_race = SimpleNamespace(
        decision_id="dec-1",
        created_at="2026-01-03T00:00:00Z",
        session_id="sess-a",
        payload={"reservation_id": "res-1", "claimed": False, "conflict": False},
    )
    declared_race = SimpleNamespace(
        decision_id="dec-1",
        created_at="2026-01-03T00:01:00Z",
        session_id="sess-b",
        payload={
            "reservation_id": "res-1",
            "claimed": False,
            "conflict": True,
            "conflictReason": "duplicate_claim",
        },
    )
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        claim_entries=[lost_but_not_race, declared_race],
    )
    concurrency = dto["concurrency"]
    assert concurrency["claimAttempts"] == 2
    assert concurrency["successfulClaims"] == 0
    assert concurrency["lostClaims"] == 2
    assert concurrency["raceConflicts"] == 1


def _claim(
    *,
    claimed: bool,
    session_id: str,
    reservation_id: str = "res-1",
    created_at: str = "2026-01-03T00:00:00Z",
    conflict: bool | None = None,
) -> Any:
    payload: dict[str, Any] = {
        "reservation_id": reservation_id,
        "claimed": claimed,
        "caller": session_id,
    }
    # ``conflict`` sólo viaja si el productor lo DECLARÓ: ausente = NO DECLARADO (UNKNOWN).
    if conflict is not None:
        payload["conflict"] = conflict
    return SimpleNamespace(
        decision_id="dec-1",
        created_at=created_at,
        session_id=session_id,
        payload=payload,
    )


def test_owner_session_comes_from_won_claim_on_the_spine() -> None:
    """(``M2``) el dueño durable es la sesión del claim GANADO; no se infiere del proceso."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        claim_entries=[_claim(claimed=True, session_id="sess-owner")],
    )
    view = dto["reservations"][0]
    assert view["ownerSession"] == "sess-owner"
    assert view["ownerMeasurement"] == "COMPLETE"
    assert "owner_session_not_durable" not in dto["notes"]


def test_owner_session_stays_unmeasured_without_won_claim() -> None:
    """Un claim PERDIDO no es propiedad: el dueño se declara ``NO MEDIDO``, no se inventa."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        claim_entries=[_claim(claimed=False, session_id="sess-loser")],
    )
    view = dto["reservations"][0]
    assert view["ownerSession"] is None
    assert view["ownerMeasurement"] == "UNKNOWN"
    assert "owner_session_not_durable" in dto["notes"]


def test_last_conflict_measured_from_declared_race_only() -> None:
    """El último conflicto es la carrera DECLARADA más reciente; un claim perdido no lo es."""
    older = _claim(
        claimed=False, session_id="sess-a", created_at="2026-01-02T00:00:00Z", conflict=True
    )
    newer = _claim(
        claimed=False, session_id="sess-b", created_at="2026-01-04T00:00:00Z", conflict=True
    )
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        claim_entries=[older, newer],
    )
    conflict = dto["concurrency"]["lastConflict"]
    assert conflict["reservationId"] == "res-1"
    assert conflict["loserSession"] == "sess-b"
    assert dto["concurrency"]["lastConflictMeasurement"] == "COMPLETE"

    won = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        claim_entries=[_claim(claimed=True, session_id="sess-owner")],
    )
    assert won["concurrency"]["lastConflict"] is None
    assert won["concurrency"]["lastConflictMeasurement"] == "COMPLETE"

    unknown = build_operational_monitor(account_id="acc-1", reservations=[_reservation()])
    assert unknown["concurrency"]["lastConflict"] is None
    assert unknown["concurrency"]["lastConflictMeasurement"] == "UNKNOWN"


def test_last_conflict_ignores_lost_claim_without_declared_conflict() -> None:
    """Un claim perdido sin ``conflict`` es ``lostClaims``, NO una carrera: ``lastConflict`` None."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        claim_entries=[_claim(claimed=False, session_id="sess-loser")],
    )
    concurrency = dto["concurrency"]
    assert concurrency["lostClaims"] == 1
    assert concurrency["raceConflicts"] == 0
    assert concurrency["lastConflict"] is None
    # Los claims SÍ se midieron (hay filas): la afirmación "no hay carrera declarada" es completa.
    assert concurrency["lastConflictMeasurement"] == "COMPLETE"


def test_concurrency_uses_aggregate_counts_independent_from_row_window() -> None:
    """El agregado manda: contadores COMPLETE aunque la ventana de filas esté vacía/truncada."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        claim_entries=[],
        concurrency_counts={
            "claimAttempts": 347,
            "successfulClaims": 100,
            "lostClaims": 247,
            "raceConflicts": 3,
            "lostClaimsUndeclaredConflict": 0,
            "reconciliations": 12,
            "graceWindowKeeps": 2,
        },
    )
    concurrency = dto["concurrency"]
    # 347 (no 100 por el ``limit``): el conteo sale de la base, no de las filas cargadas.
    assert concurrency["claimAttempts"] == 347
    assert concurrency["successfulClaims"] == 100
    assert concurrency["lostClaims"] == 247
    assert concurrency["raceConflicts"] == 3
    assert concurrency["raceConflictsMeasurement"] == "COMPLETE"
    assert concurrency["claimAttemptsMeasurement"] == "COMPLETE"
    assert concurrency["reconciliations"] == 12
    assert concurrency["graceWindowKeeps"] == 2


def test_concurrency_marks_race_partial_when_conflicts_are_undeclared() -> None:
    """Claims perdidos sin ``conflict`` declarado ⇒ ``raceConflicts`` no puede ser COMPLETE."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        concurrency_counts={
            "claimAttempts": 5,
            "successfulClaims": 1,
            "lostClaims": 4,
            "raceConflicts": 1,
            "lostClaimsUndeclaredConflict": 2,
            "reconciliations": 0,
            "graceWindowKeeps": 0,
        },
    )
    concurrency = dto["concurrency"]
    assert concurrency["raceConflicts"] == 1
    assert concurrency["raceConflictsMeasurement"] == "PARTIAL"
    # El total y el desglose de claims SÍ son completos.
    assert concurrency["claimAttemptsMeasurement"] == "COMPLETE"
    assert concurrency["lostClaimsMeasurement"] == "COMPLETE"
    # El agregado SE EJECUTÓ y devolvió 0 reconciliaciones: es una medición COMPLETA
    # ("cero eventos"), no un hueco. Solo la ausencia de lectura sería UNKNOWN.
    assert concurrency["reconciliations"] == 0
    assert concurrency["reconciliationsMeasurement"] == "COMPLETE"


def test_concurrency_marks_partial_when_row_window_is_truncated() -> None:
    """Sin agregado: el ``total`` de ``list_entries`` acota el conteo y el desglose es PARTIAL."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        claim_entries=[_claim(claimed=True, session_id="sess-a")],
        claims_total=250,
    )
    concurrency = dto["concurrency"]
    assert concurrency["claimAttempts"] == 250
    assert concurrency["claimAttemptsMeasurement"] == "COMPLETE"
    # El desglose por estado NO puede afirmarse sobre 1 fila de 250.
    assert concurrency["successfulClaimsMeasurement"] == "PARTIAL"
    assert concurrency["lostClaimsMeasurement"] == "PARTIAL"
    assert concurrency["raceConflictsMeasurement"] == "PARTIAL"


def test_concurrency_forced_releases_use_the_aggregate_when_available() -> None:
    """El agregado manda sobre la ventana: ``forcedReleases`` completo aunque la ventana se trunque."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        limit=1,
        forced_releases_total=42,
    )
    concurrency = dto["concurrency"]
    assert concurrency["forcedReleases"] == 42
    assert concurrency["forcedReleasesMeasurement"] == "COMPLETE"


def test_concurrency_forced_releases_partial_when_the_reservation_window_is_full() -> None:
    """Sin agregado: con la ventana LLENA (``len == limit``) el conteo puede estar truncado."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[
            _reservation(reservation_id="res-1", cycle_id="cyc-1"),
            _reservation(reservation_id="res-2", cycle_id="cyc-2"),
        ],
        limit=1,
    )
    concurrency = dto["concurrency"]
    # Ambas tienen ``release_reason='fill'``: no son retiradas forzadas, pero el conteo de la
    # ventana no puede afirmarse completo con la ventana llena.
    assert concurrency["forcedReleases"] == 0
    assert concurrency["forcedReleasesMeasurement"] == "PARTIAL"


def test_concurrency_forced_releases_complete_when_the_window_is_not_full() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        limit=20,
    )
    concurrency = dto["concurrency"]
    assert concurrency["forcedReleases"] == 0
    assert concurrency["forcedReleasesMeasurement"] == "COMPLETE"


def test_concurrency_forced_releases_counts_forced_reasons_in_the_window() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation(release_reason="cancel")],
        limit=20,
    )
    concurrency = dto["concurrency"]
    assert concurrency["forcedReleases"] == 1
    assert concurrency["forcedReleasesMeasurement"] == "COMPLETE"


def test_header_uses_global_decision_entries_over_visible_cycle_journal() -> None:
    """``lastDecisionAt`` sale de la lectura GLOBAL, no de los ciclos/reservas visibles."""
    entry = SimpleNamespace(
        decision_id="dec-global",
        event_type=AUTO_ENTRY_DECISION_EVENT,
        created_at="2026-01-05T09:00:00Z",
        session_id="sess-a",
        payload={"cycleId": "cyc-otro", "instrumentId": "AAPL"},
    )
    dto = build_operational_monitor(
        account_id="acc-1",
        engine=_engine(),
        reservations=[_reservation()],
        journal=[],
        header_decision_entries=[entry],
        interval_seconds=3600.0,
    )
    header = dto["header"]
    assert header["lastDecisionAt"] == "2026-01-05T09:00:00Z"
    assert header["lastDecisionMeasurement"] == "COMPLETE"
    assert header["nextDecisionAt"] == "2026-01-05T10:00:00Z"


def test_header_falls_back_to_cycle_journal_when_global_not_supplied() -> None:
    """Sin lectura global (``None``) el header conserva el journal del ciclo (compatibilidad)."""
    entry = SimpleNamespace(
        decision_id="dec-1",
        event_type=AUTO_ENTRY_DECISION_EVENT,
        created_at="2026-01-01T22:00:00Z",
        session_id="sess-a",
        payload={"cycleId": "cyc-1", "instrumentId": "AAPL"},
    )
    dto = build_operational_monitor(
        account_id="acc-1",
        engine=_engine(),
        reservations=[_reservation()],
        journal=[entry],
    )
    assert dto["header"]["lastDecisionAt"] == "2026-01-01T22:00:00Z"


def test_header_separates_last_heartbeat_from_last_decision() -> None:
    """El heartbeat del motor NUNCA se publica como 'última decisión'."""
    dto = build_operational_monitor(account_id="acc-1", engine=_engine())
    header = dto["header"]
    assert header["lastHeartbeatAt"] == "2026-01-02T10:00:00Z"
    assert header["lastHeartbeatMeasurement"] == "COMPLETE"
    assert header["lastDecisionAt"] is None
    assert header["lastDecisionMeasurement"] == "UNKNOWN"
    assert header["nextDecisionAt"] is None

    entry = SimpleNamespace(
        decision_id="dec-1",
        event_type=AUTO_ENTRY_DECISION_EVENT,
        created_at="2026-01-01T22:00:00Z",
        session_id="sess-a",
        payload={"cycleId": "cyc-1", "instrumentId": "AAPL", "rank": 1},
    )
    dto2 = build_operational_monitor(
        account_id="acc-1",
        engine=_engine(),
        reservations=[_reservation()],
        journal=[entry],
        interval_seconds=3600.0,
    )
    header2 = dto2["header"]
    assert header2["lastDecisionAt"] == "2026-01-01T22:00:00Z"
    assert header2["lastDecisionMeasurement"] == "COMPLETE"
    assert header2["nextDecisionAt"] == "2026-01-01T23:00:00Z"
    assert header2["lastHeartbeatAt"] == "2026-01-02T10:00:00Z"


def test_header_heartbeats_persisted_is_not_an_operational_event_count() -> None:
    dto = build_operational_monitor(account_id="acc-1", engine=_engine(), engine_ticks=1234)
    assert dto["header"]["heartbeatsPersisted"] == 1234
    assert dto["concurrency"]["heartbeatsPersisted"] == 1234


def test_header_activity_is_declared_and_never_inferred_from_running() -> None:
    """``currentActivity`` copia el hecho durable del tick; sin él es UNKNOWN, nunca ``RUNNING``."""
    dto = build_operational_monitor(account_id="acc-1", engine=_engine())
    assert dto["header"]["currentActivity"] is None
    assert dto["header"]["currentActivityMeasurement"] == "UNKNOWN"
    assert dto["header"]["currentActivityAt"] is None
    assert dto["header"]["currentActivityAtMeasurement"] == "UNKNOWN"

    dto2 = build_operational_monitor(
        account_id="acc-1", engine=_engine(activity="ANALYZING")
    )
    assert dto2["header"]["currentActivity"] == "ANALYZING"
    assert dto2["header"]["currentActivityMeasurement"] == "COMPLETE"
    assert dto2["header"]["currentActivityAt"] == "2026-01-02T10:00:00Z"
    assert dto2["header"]["currentActivityAtMeasurement"] == "COMPLETE"


def test_facts_without_value_are_never_declared_measured() -> None:
    """Un hecho SIN valor no puede viajar ``COMPLETE``: la UI lo rotularía ``MEDIDO``."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        positions={
            "AAPL": {
                "positionState": {"cycleId": "cyc-1"},
                "stopPrice": None,
                "highWatermark": None,
                "t1State": None,
                "trailingState": None,
            }
        },
        # v2.88.26 — con el HECHO durable el paso se enciende; los facts proyectados SIN valor
        # siguen viajando ``UNKNOWN`` (no se rotulan medidos por el hecho).
        protection_events=[dict(_protection_event().payload)],
    )
    step = _step(dto["cycles"][0]["steps"], "PROTECTION")
    assert step["state"] == STEP_REACHED
    for key in ("stopPrice", "currentStop", "highWatermark", "t1State", "trailingState"):
        fact = _fact(step, key)
        assert fact["value"] is None
        assert fact["measurement"] == "UNKNOWN"


def test_fallback_marks_race_partial_on_undeclared_conflict() -> None:
    """Sin agregado, la ruta de filas debe degradar igual que el agregado ante conflicto no declarado."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        claim_entries=[_claim(claimed=False, session_id="sess-loser")],
    )
    concurrency = dto["concurrency"]
    assert concurrency["lostClaims"] == 1
    assert concurrency["raceConflicts"] == 0
    assert concurrency["raceConflictsMeasurement"] == "PARTIAL"


def test_fill_with_unclassifiable_side_is_declared_partial_not_dropped() -> None:
    """Un ``side`` no clasificable no se descarta en silencio: el paso FILL se declara ``PARTIAL``."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100),
            _fill(side="", qty=5, price=101),
        ],
    )
    step = _step(dto["cycles"][0]["steps"], "FILL")
    assert step["measurement"] == "PARTIAL"
    assert step["note"] is not None and "fill_side_undeclared" in step["note"]
    # El bucket de compras SÍ se mide, pero es un suelo: la cantidad lo declara ``PARTIAL``.
    assert _fact(step, "buyQty")["measurement"] == "PARTIAL"
    assert _fact(step, "buyQty")["value"] == 10.0
    # Con un ``side`` no clasificable el neto está incompleto: tampoco se AFIRMA el cierre.
    assert dto["cycles"][0]["closed"] is None
    assert dto["cycles"][0]["closedMeasurement"] == "PARTIAL"


def test_cycle_result_not_published_when_close_is_partial_by_unclassified_side() -> None:
    """Regresión: un cierre ``PARTIAL`` por ``side`` no clasificable NO publica el PnL.

    Hueco de ``v2.88.50``: ``closed`` se degradaba a ``None``/``PARTIAL`` pero el bloque
    ``result`` sólo miraba ``window_truncated``. Con un ciclo que CIERRA (``buy``+``sell``)
    más un fill de ``side`` ilegible, ``cycles_from_fills`` sí reconstruye un ``pnl`` y el
    ``result`` lo publicaba junto a un cierre que no se puede afirmar. La cifra de dinero
    desaparece cuando ``closed_measurement != COMPLETE``.
    """
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100),
            _fill(side="sell", qty=10, price=110),
            _fill(side="", qty=5, price=101),
        ],
    )
    cycle = dto["cycles"][0]
    # El PnL reconstruido existe (100) pero el cierre NO se puede afirmar: no se publica.
    assert cycle["closed"] is None
    assert cycle["closedMeasurement"] == "PARTIAL"
    assert cycle["result"] is None
    # Control: sin el ``side`` ilegible el MISMO ciclo SÍ publica su PnL (ver
    # ``test_closed_cycle_reuses_cycles_from_fills_for_pnl``).


def test_fill_window_full_is_declared_partial() -> None:
    """Con la ventana de fills LLENA el paso FILL declara ``PARTIAL`` (pudo truncarse)."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[_fill(side="buy", qty=10, price=100)],
        fills_window_full=True,
    )
    step = _step(dto["cycles"][0]["steps"], "FILL")
    assert step["measurement"] == "PARTIAL"
    assert step["note"] is not None and "fill_window_truncated" in step["note"]


def test_cycle_window_truncated_degrades_cycle_closed_and_pnl() -> None:
    """(A1) Ventana de fills truncada ⇒ NO se afirma CYCLE_CLOSED ni el PnL reconstruido.

    Con ``fills_total_by_cycle`` el ciclo declara 250 fills existentes frente a 2 cargados: el
    ``cycles_from_fills`` sobre el subconjunto puede reconstruir un cierre que la evidencia
    completa desmintiera, así que ``CYCLE_CLOSED`` pasa a ``unknown``/``PARTIAL`` y ``closed``/
    ``result`` dejan de afirmarse.
    """
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100),
            _fill(side="sell", qty=10, price=110),
        ],
        fills_total_by_cycle={"cyc-1": 250},
    )
    cycle = dto["cycles"][0]
    fill = _step(cycle["steps"], "FILL")
    assert fill["measurement"] == "PARTIAL"
    assert fill["note"] is not None and "fill_window_truncated" in fill["note"]
    closed_step = _step(cycle["steps"], "CYCLE_CLOSED")
    assert closed_step["state"] == STEP_UNKNOWN
    assert closed_step["measurement"] == "PARTIAL"
    assert closed_step["note"] == "cycle_closed_window_truncated"
    assert closed_step["facts"] == []
    assert cycle["closed"] is None
    assert cycle["closedMeasurement"] == "PARTIAL"
    assert cycle["result"] is None


def test_cycle_window_complete_keeps_cycle_closed_even_with_global_window_full() -> None:
    """(A1) La completitud es POR CICLO: un ciclo corto completo no se degrada por la ventana global.

    ``fills_window_full`` es solo el suelo cuando NO hay agregado. Con ``fills_total_by_cycle``
    que demuestra ``2/2``, el ciclo conserva su cierre y su PnL aunque la ventana global esté llena.
    """
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100),
            _fill(side="sell", qty=10, price=110),
        ],
        fills_window_full=True,
        fills_total_by_cycle={"cyc-1": 2},
    )
    cycle = dto["cycles"][0]
    assert _step(cycle["steps"], "FILL")["measurement"] == "COMPLETE"
    assert _step(cycle["steps"], "CYCLE_CLOSED")["state"] == STEP_REACHED
    assert cycle["closed"] is True
    assert cycle["closedMeasurement"] == "COMPLETE"
    assert cycle["result"]["pnl"] == 100


def test_cycle_window_full_without_aggregate_falls_back_to_global() -> None:
    """(A1) Sin agregado por ciclo el suelo GLOBAL vuelve a mandar (fail-closed)."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100),
            _fill(side="sell", qty=10, price=110),
        ],
        fills_window_full=True,
        fills_total_by_cycle=None,
    )
    cycle = dto["cycles"][0]
    assert _step(cycle["steps"], "CYCLE_CLOSED")["state"] == STEP_UNKNOWN
    assert cycle["closed"] is None
    assert cycle["result"] is None


def test_concurrency_aggregate_zero_is_measured_not_unknown() -> None:
    """(A2) El agregado EJECUTADO con COUNT=0 es evidencia COMPLETA, no un hueco ``UNKNOWN``."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        concurrency_counts={
            "claimAttempts": 0,
            "successfulClaims": 0,
            "lostClaims": 0,
            "raceConflicts": 0,
            "lostClaimsUndeclaredConflict": 0,
            "reconciliations": 0,
            "graceWindowKeeps": 0,
        },
    )
    concurrency = dto["concurrency"]
    for key in (
        "claimAttempts",
        "successfulClaims",
        "lostClaims",
        "raceConflicts",
        "reconciliations",
        "graceWindowKeeps",
    ):
        assert concurrency[key] == 0
        assert concurrency[f"{key}Measurement"] == "COMPLETE"


# ── v2.88.25 — hechos durables: ENTRY_ORDER, SETTLEMENT y price_source por fill ──


def _entry_order_entry(**overrides: Any) -> Any:
    payload: dict[str, Any] = {
        "cycleId": "cyc-1",
        "orderId": "ORD-1",
        "instrumentId": "AAPL",
        "side": "buy",
        "requestedQty": 100.0,
        "appliedQty": 73.5,
        "partial": True,
        "priceSource": "MARKET_CLOSE",
    }
    payload.update(overrides)
    return SimpleNamespace(
        decision_id="dec-cyc-1",
        event_type=AUTO_ENTRY_ORDER_EVENT,
        created_at="2026-01-02T00:00:00Z",
        account_id="acc-1",
        payload=payload,
    )


def _settlement_event(**overrides: Any) -> Any:
    payload: dict[str, Any] = {
        "cycleId": "cyc-1",
        "settlementId": "SET-1",
        "closedQty": 10.0,
        "pnl": 100.0,
        "pnlMeasurement": "COMPLETE",
        "settledAt": "2026-01-02T03:00:00Z",
        "priceSource": "MARKET_CLOSE",
        # ADR-051 — sin política declarada el hecho se lee como histórico y el paso se degrada.
        "pnlPolicy": "applied_per_fill_v1",
    }
    payload.update(overrides)
    return SimpleNamespace(
        decision_id="dec-cyc-1",
        event_type=AUTO_CYCLE_SETTLEMENT_EVENT,
        created_at="2026-01-02T03:00:00Z",
        account_id="acc-1",
        payload=payload,
    )


def test_order_step_reached_from_durable_entry_order_event() -> None:
    """La ORDEN DE ENTRADA durable enciende ``ORDER`` y expone pedido vs materializado."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        journal=[_entry_order_entry()],
    )
    step = _step(dto["cycles"][0]["steps"], "ORDER")
    assert step["state"] == STEP_REACHED
    # Con hecho de entrada el hueco ya no se declara.
    assert step["note"] is None
    entry = _fact(step, "entryOrder")["value"]
    assert entry["orderId"] == "ORD-1"
    assert entry["requestedQty"] == 100.0
    assert entry["appliedQty"] == 73.5
    assert entry["partial"] is True
    assert entry["priceSource"] == "MARKET_CLOSE"


def test_order_step_declares_gap_when_only_exit_orders_are_durable() -> None:
    """Salida durable SIN hecho de entrada: el hueco se declara (no se esconde)."""
    order = SimpleNamespace(
        exit_order_id="EX-1",
        cycle_id="cyc-1",
        state="FILLED",
        requested_qty=10.0,
        filled_qty=10.0,
        remaining_qty=0.0,
        created_at="2026-01-02T01:00:00Z",
    )
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        exit_orders=[order],
    )
    step = _step(dto["cycles"][0]["steps"], "ORDER")
    assert step["state"] == STEP_REACHED
    assert step["note"] == "entry_order_not_durable"
    assert _fact(step, "exitOrder")["value"]["exitOrderId"] == "EX-1"


def test_settlement_step_reached_from_durable_settlement_event() -> None:
    """Sólo el evento durable de liquidación enciende ``SETTLEMENT`` (no el ciclo cerrado)."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100, price_source="MARKET_CLOSE"),
            _fill(side="sell", qty=10, price=110, price_source="MARKET_CLOSE"),
        ],
        settlements=[dict(_settlement_event().payload)],
    )
    cycle = dto["cycles"][0]
    assert cycle["closed"] is True
    step = _step(cycle["steps"], "SETTLEMENT")
    assert step["state"] == STEP_REACHED
    assert _fact(step, "settlementId")["value"] == "SET-1"
    pnl = _fact(step, "pnl")
    assert pnl["value"] == 100.0
    assert pnl["measurement"] == "COMPLETE"


def test_settlement_partial_pnl_is_not_published_as_affirmed() -> None:
    """Un PnL marcado ``PARTIAL`` (evidencia truncada) viaja sin cifra y con su medición."""
    payload = dict(_settlement_event(pnl=None, pnlMeasurement="PARTIAL").payload)
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        settlements=[payload],
    )
    step = _step(dto["cycles"][0]["steps"], "SETTLEMENT")
    assert step["state"] == STEP_REACHED
    pnl = _fact(step, "pnl")
    assert pnl["value"] is None
    assert pnl["measurement"] == "PARTIAL"


def test_fill_price_sources_measured_complete_when_every_fill_declares() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100, price_source="MARKET_CLOSE"),
            _fill(side="sell", qty=10, price=110, price_source="MARKET_CLOSE"),
        ],
    )
    fact = _fact(_step(dto["cycles"][0]["steps"], "FILL"), "priceSources")
    assert fact["value"] == {"MARKET_CLOSE": 2}
    assert fact["measurement"] == "COMPLETE"


def test_fill_price_sources_partial_when_some_fills_lack_the_source() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100, price_source="SYNTHETIC"),
            _fill(side="sell", qty=10, price=110),
        ],
    )
    fact = _fact(_step(dto["cycles"][0]["steps"], "FILL"), "priceSources")
    assert fact["value"] == {"SYNTHETIC": 1}
    assert fact["measurement"] == "PARTIAL"


def test_fill_price_sources_unknown_when_no_fill_declares_the_source() -> None:
    """Ninguna fuente declarada ⇒ ``None`` + ``UNKNOWN`` (nunca un ``{}`` que afirme "ninguna")."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[_fill(side="buy", qty=10, price=100)],
    )
    fact = _fact(_step(dto["cycles"][0]["steps"], "FILL"), "priceSources")
    assert fact["value"] is None
    assert fact["measurement"] == "UNKNOWN"


# ── v2.88.26 — PROTECTION durable ──


def _protection_event(**overrides: Any) -> Any:
    payload: dict[str, Any] = {
        "cycleId": "cyc-1",
        "kind": "PROTECT_APPLIED",
        "instrumentId": "AAPL",
        "positionId": "pos-1",
        "lifecycleFrom": "OPEN",
        "lifecycleTo": "PROTECTED",
        "stopBefore": None,
        "stopAfter": 99.0,
        "target": None,
        "trailingStatus": None,
        "revisionId": "REV-1",
        "source": "plan",
        "at": "2026-01-02T00:30:00Z",
    }
    payload.update(overrides)
    return SimpleNamespace(
        decision_id="dec-cyc-1",
        event_type=AUTO_PROTECTION_EVENT,
        created_at="2026-01-02T00:30:00Z",
        account_id="acc-1",
        payload=payload,
    )


def test_protection_without_durable_event_is_declared_unknown_not_reached() -> None:
    """Sin hecho durable el paso NO se enciende con la proyección: ``protection_not_durable``."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        positions={
            "AAPL": {
                "positionState": {"cycleId": "cyc-1", "currentStop": 99.0},
                "stopPrice": 99.0,
                "highWatermark": 101.0,
                "t1State": "pending",
                "trailingState": "off",
            }
        },
    )
    step = _step(dto["cycles"][0]["steps"], "PROTECTION")
    assert step["state"] == STEP_UNKNOWN
    assert step["measurement"] == "UNKNOWN"
    assert step["note"] == "protection_not_durable"
    # La proyección NO se presenta como medida: todos sus facts viajan ``UNKNOWN``.
    for key in ("stopPrice", "currentStop", "highWatermark", "t1State", "trailingState"):
        fact = _fact(step, key)
        assert fact["value"] is not None
        assert fact["measurement"] == "UNKNOWN"


def test_protection_reached_from_durable_event_and_exposes_the_transition() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        positions={
            "AAPL": {
                "positionState": {"cycleId": "cyc-1", "currentStop": 101.5},
                "stopPrice": 101.5,
                "highWatermark": 103.0,
                "t1State": "done",
                "trailingState": "armed",
            }
        },
        protection_events=[
            dict(
                _protection_event(
                    kind="TRAIL_ADVANCED",
                    lifecycleFrom="T1_REACHED",
                    lifecycleTo="TRAILING",
                    stopBefore=99.0,
                    stopAfter=101.5,
                    target=1,
                    trailingStatus="armed",
                ).payload
            )
        ],
    )
    step = _step(dto["cycles"][0]["steps"], "PROTECTION")
    assert step["state"] == STEP_REACHED
    assert step["measurement"] == "COMPLETE"
    assert step["note"] is None
    assert step["at"] == "2026-01-02T00:30:00Z"
    assert _fact(step, "protectionKind")["value"] == "TRAIL_ADVANCED"
    assert _fact(step, "lifecycleFrom")["value"] == "T1_REACHED"
    assert _fact(step, "lifecycleTo")["value"] == "TRAILING"
    assert _fact(step, "stopBefore")["value"] == 99.0
    assert _fact(step, "stopAfter")["value"] == 101.5
    assert _fact(step, "target")["value"] == 1
    assert _fact(step, "trailingStatus")["value"] == "armed"
    assert _fact(step, "revisionId")["value"] == "REV-1"
    # Con el hecho durable la proyección SÍ es medible.
    assert _fact(step, "currentStop")["value"] == 101.5
    assert _fact(step, "currentStop")["measurement"] == "COMPLETE"


def test_protection_keeps_the_latest_transition_of_the_cycle() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        protection_events=[
            dict(_protection_event(kind="PROTECT_APPLIED", at="2026-01-02T00:10:00Z").payload),
            dict(
                _protection_event(
                    kind="T2_HIT",
                    target=2,
                    at="2026-01-02T01:00:00Z",
                ).payload
            ),
            dict(
                _protection_event(
                    kind="T1_HIT",
                    target=1,
                    at="2026-01-02T00:40:00Z",
                ).payload
            ),
        ],
    )
    step = _step(dto["cycles"][0]["steps"], "PROTECTION")
    assert step["state"] == STEP_REACHED
    assert _fact(step, "protectionKind")["value"] == "T2_HIT"
    assert _fact(step, "target")["value"] == 2


def test_protection_exit_requested_without_materialization_is_declared() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        protection_events=[
            dict(_protection_event(kind="EXIT_REQUESTED", lifecycleTo="EXIT_PENDING").payload)
        ],
    )
    step = _step(dto["cycles"][0]["steps"], "PROTECTION")
    assert step["state"] == STEP_REACHED
    assert step["note"] == "protection_exit_requested_without_materialization"


# ── Recorrido integral de un ciclo por las 9 etapas (auditoría por ``cycle_id``) ──


def _decision_entry(**overrides: Any) -> Any:
    """Entrada durable ``auto_entry_decision`` con el envoltorio de riesgo y el plan."""
    payload: dict[str, Any] = {
        "cycleId": "cyc-1",
        "instrumentId": "AAPL",
        "strategyVersion": "sv-1",
        "rank": 1,
        "opportunityScore": 0.9,
        "risk": {"quantity": 10.0, "riskAmount": 50.0, "riskPct": 0.5},
        "tradePlan": {"entry": 100.0, "structuralStop": 95.0},
    }
    payload.update(overrides)
    return SimpleNamespace(
        decision_id="dec-1",
        event_type=AUTO_ENTRY_DECISION_EVENT,
        created_at="2026-01-01T12:00:00Z",
        session_id="sess-a",
        payload=payload,
    )


def test_a_full_cycle_reaches_all_nine_steps_only_from_durable_facts() -> None:
    """Un ciclo con TODOS sus hechos durables recorre SIGNAL..CYCLE_CLOSED sin proyección.

    Cada etapa se enciende por su hecho (decisión, orden de entrada, reserva, fills,
    protección, settlement y cierre FIFO), nunca por inferencia del estado del motor.
    """
    dto = build_operational_monitor(
        account_id="acc-1",
        cycle_id="cyc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100, price_source="MARKET_CLOSE"),
            _fill(side="sell", qty=10, price=110, price_source="MARKET_CLOSE"),
        ],
        journal=[_decision_entry(), _entry_order_entry()],
        protection_events=[dict(_protection_event().payload)],
        settlements=[dict(_settlement_event().payload)],
    )

    cycle = dto["cycles"][0]
    assert [step["id"] for step in cycle["steps"]] == list(OPERATIONAL_STEPS)
    for step_id in OPERATIONAL_STEPS:
        step = _step(cycle["steps"], step_id)
        assert step["state"] == STEP_REACHED, (step_id, step)
    # El resultado del cierre sale del MISMO FIFO (AUTO-17) que alimenta el informe.
    assert cycle["closed"] is True
    assert cycle["result"]["pnl"] == 100


def test_a_cycle_without_durable_facts_reaches_no_step_by_projection() -> None:
    """Sin los hechos durables, NINGUNA etapa se enciende por proyección (``*_not_durable``).

    Hay reserva viva y una posición proyectada en el motor: aun así SIGNAL/TOP_N/RISK/ORDER/
    PROTECTION/SETTLEMENT quedan ``unknown`` con su nota, y CYCLE_CLOSED no se afirma.
    """
    dto = build_operational_monitor(
        account_id="acc-1",
        cycle_id="cyc-1",
        reservations=[_reservation()],
        positions={
            "AAPL": {
                "positionState": {"cycleId": "cyc-1", "currentStop": 99.0},
                "stopPrice": 99.0,
                "highWatermark": 101.0,
                "t1State": "pending",
                "trailingState": "off",
            }
        },
    )

    steps = dto["cycles"][0]["steps"]
    for step_id, note in (
        ("SIGNAL", "signal_not_durable"),
        ("TOP_N", "top_n_not_durable"),
        ("RISK", "risk_not_durable"),
        ("ORDER", "entry_order_not_durable"),
        ("PROTECTION", "protection_not_durable"),
        ("SETTLEMENT", "settlement_not_durable"),
    ):
        step = _step(steps, step_id)
        assert step["state"] == STEP_UNKNOWN, step_id
        assert step["note"] == note, (step_id, step)
    # La RESERVA sí es durable: es la única etapa encendida por su propio hecho.
    assert _step(steps, "RESERVATION")["state"] == STEP_REACHED


def test_cycle_result_pnl_uses_the_single_fifo_not_the_settlement() -> None:
    """El PnL del cierre sale del FIFO (AUTO-17); un settlement con otra cifra NO lo reescribe."""
    dto = build_operational_monitor(
        account_id="acc-1",
        cycle_id="cyc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100),
            _fill(side="sell", qty=10, price=110),
        ],
        settlements=[dict(_settlement_event(pnl=999.0).payload)],
    )

    cycle = dto["cycles"][0]
    # Autoridad ÚNICA de cierre: el FIFO reconstruido de los propios fills.
    assert cycle["result"]["pnl"] == 100
    # El settlement es un hecho INDEPENDIENTE: no se promedia ni sustituye el PnL del ciclo.
    assert _fact(_step(cycle["steps"], "SETTLEMENT"), "pnl")["value"] == 999.0


# ── H1 — el motivo de cierre es un HECHO durable, JAMÁS el literal ``"flat"`` ──────


def test_cycle_closed_publishes_the_durable_exit_reason() -> None:
    """H1 — ``CYCLE_CLOSED.reason`` sale del ``exitReason`` durable del settlement del ciclo.

    ``cycles_from_fills`` no emite motivo; el único hecho que lo declara es la liquidación
    durable (``SETTLEMENT.facts.exitReason``). Presente, el cierre lo publica MEDIDO.
    """
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100),
            _fill(side="sell", qty=10, price=110),
        ],
        settlements=[dict(_settlement_event(exitReason="time_exit").payload)],
    )
    reason = _fact(_step(dto["cycles"][0]["steps"], "CYCLE_CLOSED"), "reason")
    assert reason["value"] == "time_exit"
    assert reason["measurement"] == "COMPLETE"


def test_cycle_closed_without_durable_reason_declares_a_gap_not_flat() -> None:
    """H1 — sin hecho durable del motivo, el cierre declara el hueco: NUNCA un ``"flat"`` falso."""
    # (a) Ciclo cerrado por fills SIN settlement durable: el motivo no consta.
    without_settlement = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100),
            _fill(side="sell", qty=10, price=110),
        ],
    )
    reason = _fact(_step(without_settlement["cycles"][0]["steps"], "CYCLE_CLOSED"), "reason")
    assert reason["value"] is None
    assert reason["measurement"] == "UNKNOWN"
    assert reason["value"] != "flat"

    # (b) Settlement durable presente pero SIN motivo declarado (p. ej. recuperación de un
    # crash, ``exitReason=None``): el hueco se conserva, no se rellena con el defecto histórico.
    without_reason = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        fills=[
            _fill(side="buy", qty=10, price=100),
            _fill(side="sell", qty=10, price=110),
        ],
        settlements=[dict(_settlement_event(exitReason=None).payload)],
    )
    reason = _fact(_step(without_reason["cycles"][0]["steps"], "CYCLE_CLOSED"), "reason")
    assert reason["value"] is None
    assert reason["measurement"] == "UNKNOWN"


def test_filter_instrument_is_declared_and_empty_is_flagged() -> None:
    """H5 — el DTO declara el filtro APLICADO y, si no deja ciclos, el vacío es POR FILTRO."""
    # Sin filtro: eco nulo (ventana global de la cuenta).
    dto_global = build_operational_monitor(
        account_id="acc-1", reservations=[_reservation()]
    )
    assert dto_global["filterInstrumentId"] is None
    assert "filter_instrument_empty" not in dto_global["notes"]

    # Con filtro y ciclos presentes: se declara, sin nota de vacío.
    dto_filtered = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation(instrument_id="AAPL")],
        instrument_id="AAPL",
    )
    assert dto_filtered["filterInstrumentId"] == "AAPL"
    assert "filter_instrument_empty" not in dto_filtered["notes"]

    # Con filtro y SIN ciclos: vacío HONESTO por filtro, declarado (no una ausencia global).
    dto_empty = build_operational_monitor(
        account_id="acc-1",
        reservations=[],
        instrument_id="ZZZ",
    )
    assert dto_empty["cycles"] == []
    assert dto_empty["filterInstrumentId"] == "ZZZ"
    assert "filter_instrument_empty" in dto_empty["notes"]

# ── H2/H3 de la auditoría del sello .154: la reserva de ENTRADA gobierna el ciclo ─────


def _exit_reservation(**overrides: Any) -> Any:
    """Reserva de SALIDA del ciclo tal y como la persiste el worker (V2.47)."""
    base: dict[str, Any] = {
        "reservation_id": "exit:ord-1",
        "cycle_id": "cyc-1",
        "side": "sell",
        "quantity": 10.0,
        "remaining_qty": 0.0,
        "released_qty": 10.0,
        "status": "RELEASED_BY_FILL",
        "created_at": "2026-01-01T02:00:00Z",
        "reserved_risk": 0.0,
        "stop": None,
        "entry": 110.0,
        "instrument_id": "AAPL",
        # La salida NO sella la identidad de estrategia: es el hueco que gobernaba el ciclo.
        "strategy_version_id": None,
        "release_reason": "fill",
        "is_live": False,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_entry_reservation_prefers_the_entry_when_the_exit_is_listed_first() -> None:
    """El orden durable (DESC) pone la salida primero: no puede gobernar la identidad."""
    entry = _reservation()
    exit_row = _exit_reservation()
    assert _entry_reservation([exit_row, entry]) is entry
    # El orden inverso NO cambia la elección: la regla es el lado, no la posición.
    assert _entry_reservation([entry, exit_row]) is entry


def test_entry_reservation_is_none_when_only_the_exit_is_in_the_window() -> None:
    """N-155-1 — la salida NUNCA se usa como entrada: sin fila de entrada, ``None``.

    Antes se caía a ``reservations[0]`` (la salida), que publicaba ``short`` y la versión
    vacía: un valor confianzoso derivado de un hecho que contradice la entrada.
    """
    exit_row = _exit_reservation()
    assert _entry_reservation([exit_row]) is None


def test_closed_cycle_with_only_the_exit_declares_unknown_direction_and_version() -> None:
    """N-155-1 — falsable en el punto exacto: sin entrada, dirección y versión son huecos.

    La salida está en la ventana y declara ``side='sell'``: NO puede gobernar la dirección del
    ciclo. Se declara la nota ``entry_reservation_not_in_window`` y ``instrumentIdSource``
    distingue que el valor viene de otra fila de la ventana, no del hecho de entrada.
    """
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_exit_reservation()],
        fills=[_fill(side="buy", qty=10, price=100), _fill(side="sell", qty=10, price=110)],
    )
    cycle = dto["cycles"][0]
    assert cycle["direction"] is None
    assert cycle["strategyVersion"] is None
    assert cycle["instrumentId"] == "AAPL"
    assert cycle["instrumentIdSource"] == "reservation_in_window"
    assert "entry_reservation_not_in_window" in cycle["notes"]
    reservation_step = _step(cycle["steps"], "RESERVATION")
    assert reservation_step["state"] == "absent"
    assert reservation_step["note"] == "entry_reservation_not_in_window"
    # La UI no puede rotular «Largo» ni «Corto» desde un ternario: el hueco viaja como tal.
    assert cycle["direction"] != "long"
    assert cycle["direction"] != "short"


def test_cycle_without_any_reservation_does_not_assume_long() -> None:
    """N-155-1 — sin reservas tampoco se inventa ``long`` (antes el ternario lo hacía)."""
    dto = build_operational_monitor(
        account_id="acc-1",
        fills=[_fill(side="buy", qty=10, price=100)],
    )
    cycle = dto["cycles"][0]
    assert cycle["direction"] is None
    assert cycle["strategyVersion"] is None
    assert cycle["instrumentIdSource"] is None


def test_cycle_publishes_the_signal_to_plan_attribution_from_the_decision() -> None:
    """Gap 2 — ``signalId`` y el id del plan salen del hecho durable, no de una inferencia."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        journal=[
            _decision_entry(
                signalId="sig-inst-1",
                tradePlan={
                    "decisionId": "tp-2026-01-01-aapl",
                    "entry": 100.0,
                    "structuralStop": 95.0,
                },
            )
        ],
    )
    cycle = dto["cycles"][0]
    assert cycle["signalId"] == "sig-inst-1"
    assert cycle["planId"] == "tp-2026-01-01-aapl"
    # Y viaja también como hecho de la etapa que la declara (aditivo: no cambia su estado).
    assert _step(cycle["steps"], "SIGNAL")["state"] == "reached"
    assert _fact(_step(cycle["steps"], "SIGNAL"), "signalId")["value"] == "sig-inst-1"
    assert _fact(_step(cycle["steps"], "RISK"), "planId")["value"] == "tp-2026-01-01-aapl"


def test_cycle_without_the_decision_declares_attribution_as_none() -> None:
    """Sin hecho durable de decisión no hay atribución: ``None``, nunca el ``cycleId``."""
    dto = build_operational_monitor(account_id="acc-1", reservations=[_reservation()])
    cycle = dto["cycles"][0]
    assert cycle["signalId"] is None
    assert cycle["planId"] is None


def test_a_blank_signal_id_is_not_published_as_a_signal_fact() -> None:
    """R-4 — un ``signalId`` en blanco no es una identidad: no se añade el hecho."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        journal=[_decision_entry(signalId="   ")],
    )
    cycle = dto["cycles"][0]
    assert cycle["signalId"] is None
    signal = _step(cycle["steps"], "SIGNAL")
    # El paso sigue REACHED por sus otros hechos; lo que no viaja es el id vacío.
    assert signal["state"] == "reached"
    assert all(fact["key"] != "signalId" for fact in signal["facts"])

    padded = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        journal=[_decision_entry(signalId="  sig-inst-1  ")],
    )
    padded_signal = _step(padded["cycles"][0]["steps"], "SIGNAL")
    assert _fact(padded_signal, "signalId")["value"] == "sig-inst-1"


def test_entry_reservation_is_none_without_rows() -> None:
    assert _entry_reservation([]) is None


def test_closed_cycle_reads_direction_and_version_from_the_entry_reservation() -> None:
    """Falsable en el punto del hallazgo: un ciclo cerrado se publicaba ``short`` y sin versión.

    La salida va PRIMERO (como en la ventana durable real) y declara ``side='sell'`` sin
    ``strategy_version_id``. El ciclo debe leerse largo, con la versión de su entrada, y el
    paso RESERVATION debe describir la ENTRADA.
    """
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_exit_reservation(), _reservation()],
        fills=[_fill(side="buy", qty=10, price=100), _fill(side="sell", qty=10, price=110)],
    )
    cycle = dto["cycles"][0]
    assert cycle["direction"] == "long"
    assert cycle["strategyVersion"] == "sv-1"
    reservation_step = _step(cycle["steps"], "RESERVATION")
    assert _fact(reservation_step, "side")["value"] == "buy"
    assert _fact(reservation_step, "reservedRisk")["value"] == 50.0


# ── B-5 / ADR-048 — el HOLD declarado y la procedencia de la señal llegan al DTO ─────────


def _hold_entry(
    *,
    reason: str = "no_signal",
    symbol: str = "AAPL",
    bar: str = "2026-01-02T00:00:00Z",
    **payload_extra: Any,
) -> Any:
    payload: dict[str, Any] = {
        "event": AUTO_ACTIVE_STRATEGY_HOLD_EVENT,
        "instrumentId": symbol,
        "action": "HOLD",
        "reasonCodes": [reason],
        "barTimestamp": bar,
    }
    payload.update(payload_extra)
    return SimpleNamespace(
        decision_id=f"HLD-{symbol}",
        event_type=AUTO_ACTIVE_STRATEGY_HOLD_EVENT,
        created_at="2026-01-02T09:00:00Z",
        session_id="sess-a",
        payload=payload,
    )


def test_the_hold_declaration_reaches_the_dto_with_its_reason() -> None:
    """El evento existía en el journal y NO tenía proyección: el monitor no podía explicarlo."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        journal=[_hold_entry(reason="no_snapshot")],
    )

    holds = dto["signalHolds"]
    assert len(holds) == 1
    assert holds[0]["reason"] == "no_snapshot"
    assert holds[0]["instrumentId"] == "AAPL"
    assert holds[0]["barTimestamp"] == "2026-01-02T00:00:00Z"
    assert _hold_fact(holds[0], "holdReason")["value"] == "no_snapshot"


def test_the_hold_projection_omits_the_fields_the_producer_did_not_declare() -> None:
    """O-6 / ADR-048: lo no medido se OMITE; un ``false`` de relleno volvería a mentir."""
    dto = build_operational_monitor(
        account_id="acc-1", reservations=[_reservation()], journal=[_hold_entry()]
    )

    keys = {fact["key"] for fact in dto["signalHolds"][0]["facts"]}
    assert keys == {"holdReason", "barTimestamp"}
    assert "gatedState" not in keys
    assert "featureSource" not in keys


def test_the_hold_projection_carries_the_gated_state_and_the_window() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        journal=[
            _hold_entry(
                reason="gated_unavailable",
                featureSource="real",
                signalWindowBars=201,
                warmupBars=201,
                signalWindowSource="preset_warmup",
                gatedState={"holdsLong": None, "source": "unavailable", "exitEvaluated": "last_bar"},
                holdDetail="gated_unavailable: el libro no se pudo leer",
            )
        ],
    )

    hold = dto["signalHolds"][0]
    assert _hold_fact(hold, "featureSource")["value"] == "real"
    assert _hold_fact(hold, "signalWindowBars")["value"] == 201
    assert _hold_fact(hold, "warmupBars")["value"] == 201
    assert _hold_fact(hold, "signalWindowSource")["value"] == "preset_warmup"
    assert _hold_fact(hold, "gatedState")["value"] == {
        "holdsLong": None,
        "source": "unavailable",
        "exitEvaluated": "last_bar",
    }
    assert _hold_fact(hold, "holdDetail")["value"].startswith("gated_unavailable")


def test_the_hold_projection_filters_by_instrument() -> None:
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        journal=[
            _hold_entry(symbol="AAPL"),
            _hold_entry(symbol="MSFT", bar="2026-01-02T00:00:00Z"),
        ],
        instrument_id="MSFT",
    )

    assert [hold["instrumentId"] for hold in dto["signalHolds"]] == ["MSFT"]


def test_without_hold_declarations_the_list_is_empty_not_invented() -> None:
    dto = build_operational_monitor(account_id="acc-1", reservations=[_reservation()])

    assert dto["signalHolds"] == []


def test_a_hold_without_a_reason_is_not_complete() -> None:
    """H-1 — el motivo es el dato que la tarjeta existe para explicar.

    ``facts`` no vacío (barra declarada) hacía ``COMPLETE`` un HOLD sin ``reasonCodes``:
    la medición afirmaba que el HOLD estaba explicado cuando faltaba justo lo esencial.
    """
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        journal=[_hold_entry(reason="")],
    )

    hold = dto["signalHolds"][0]
    assert hold["reason"] is None
    assert hold["measurement"] == "PARTIAL"
    assert {fact["key"] for fact in hold["facts"]} == {"barTimestamp"}


def test_a_hold_with_neither_reason_nor_facts_is_unknown() -> None:
    """H-1 — sin motivo ni ningún otro hecho no hay nada medido: ``UNKNOWN``."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        journal=[_hold_entry(reason="", bar="")],
    )

    hold = dto["signalHolds"][0]
    assert hold["reason"] is None
    assert hold["facts"] == []
    assert hold["measurement"] == "UNKNOWN"


def test_a_hold_with_its_reason_is_complete() -> None:
    """H-1 — con motivo el HOLD sí está explicado: ``COMPLETE``."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        journal=[_hold_entry(reason="no_snapshot")],
    )

    assert dto["signalHolds"][0]["measurement"] == "COMPLETE"


def test_the_signal_step_publishes_the_provenance_of_the_decision() -> None:
    """``SIGNAL reached`` decía con qué se llegó; ahora lo declara (u omite si no hay dato)."""
    entry = SimpleNamespace(
        decision_id="dec-1",
        event_type=AUTO_ENTRY_DECISION_EVENT,
        created_at="2026-01-01T12:00:00Z",
        session_id="sess-a",
        payload={
            "cycleId": "cyc-1",
            "instrumentId": "AAPL",
            "featureSource": "real",
            "signalWindowBars": 201,
            "warmupBars": 201,
            "signalWindowSource": "preset_warmup",
            "gatedState": {"holdsLong": False, "source": "book", "exitEvaluated": "last_bar"},
        },
    )
    dto = build_operational_monitor(
        account_id="acc-1", reservations=[_reservation()], journal=[entry]
    )

    signal = _step(dto["cycles"][0]["steps"], "SIGNAL")
    assert _fact(signal, "featureSource")["value"] == "real"
    assert _fact(signal, "signalWindowBars")["value"] == 201
    assert _fact(signal, "warmupBars")["value"] == 201
    assert _fact(signal, "signalWindowSource")["value"] == "preset_warmup"
    assert _fact(signal, "gatedState")["value"]["holdsLong"] is False


def test_the_signal_step_omits_the_provenance_when_the_producer_did_not_declare_it() -> None:
    entry = SimpleNamespace(
        decision_id="dec-1",
        event_type=AUTO_ENTRY_DECISION_EVENT,
        created_at="2026-01-01T12:00:00Z",
        session_id="sess-a",
        payload={"cycleId": "cyc-1", "instrumentId": "AAPL"},
    )
    dto = build_operational_monitor(
        account_id="acc-1", reservations=[_reservation()], journal=[entry]
    )

    keys = {fact["key"] for fact in _step(dto["cycles"][0]["steps"], "SIGNAL")["facts"]}
    assert "featureSource" not in keys
    assert "gatedState" not in keys


# ---------------------------------------------------------------------------
# M13 (auditoría .183) — estado INCOMPLETO explícito frente a lecturas caídas
# ---------------------------------------------------------------------------


def test_monitor_state_is_complete_when_every_read_is_complete() -> None:
    """Sin declaración de fallos el DTO se publica COMPLETO con TODAS las fuentes medidas."""
    dto = build_operational_monitor(account_id="acc-1", reservations=[_reservation()])

    assert dto["state"] == MONITOR_STATE_COMPLETE
    assert dto["incompleteReads"] == []
    assert list(dto["readStatus"]) == list(MONITOR_READ_SOURCES)
    assert set(dto["readStatus"].values()) == {READ_COMPLETE}


def test_monitor_state_is_incomplete_and_names_the_failed_reads() -> None:
    """Una lectura caída se declara: estado INCOMPLETO + fuentes + nota (nunca silencio)."""
    dto = build_operational_monitor(
        account_id="acc-1",
        reservations=[_reservation()],
        read_status={"journal": READ_FAILED, "claims": READ_FAILED},
    )

    assert dto["state"] == MONITOR_STATE_INCOMPLETE
    # El orden es el canónico de las fuentes, no el del dict de entrada.
    assert dto["incompleteReads"] == ["journal", "claims"]
    assert dto["readStatus"]["journal"] == READ_FAILED
    assert dto["readStatus"]["claims"] == READ_FAILED
    assert dto["readStatus"]["reservations"] == READ_COMPLETE
    # La nota va PRIMERO: cambia el significado del resto de huecos del DTO.
    assert dto["notes"][:2] == ["read_failed:journal", "read_failed:claims"]


def test_monitor_state_complete_with_an_empty_but_proven_scope() -> None:
    """Un ámbito vacío DEMOSTRADO (sin ciclos) no es una lectura caída."""
    dto = build_operational_monitor(account_id="acc-1")

    assert dto["cycles"] == []
    assert dto["state"] == MONITOR_STATE_COMPLETE
    assert dto["incompleteReads"] == []
    assert not any(note.startswith("read_failed:") for note in dto["notes"])


class _FakeSession:
    async def scalar(self, *_args: Any, **_kwargs: Any) -> int:
        return 0


class _FakeReservations:
    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    async def list_recent_with_cycle(self, *_args: Any, **_kwargs: Any) -> list[Any]:
        return []

    async def list_by_cycle_ids(self, *_args: Any, **_kwargs: Any) -> list[Any]:
        return []

    async def count_forced_releases(self, *_args: Any, **_kwargs: Any) -> int:
        return 0


class _BrokenReservations(_FakeReservations):
    async def list_recent_with_cycle(self, *_args: Any, **_kwargs: Any) -> list[Any]:
        raise RuntimeError("db caída")

    async def list_by_cycle_ids(self, *_args: Any, **_kwargs: Any) -> list[Any]:
        raise RuntimeError("db caída")


class _FakeFills:
    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    async def list_by_cycle_ids(self, *_args: Any, **_kwargs: Any) -> list[Any]:
        return []

    async def count_by_cycle_ids(self, *_args: Any, **_kwargs: Any) -> dict[str, int]:
        return {}

    async def read_projection(self, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {}


class _FakeExitOrders:
    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    async def list_by_cycle_ids(self, *_args: Any, **_kwargs: Any) -> list[Any]:
        return []


class _FakeEngine:
    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    async def read(self, *_args: Any, **_kwargs: Any) -> None:
        return None


class _FakeJournal:
    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    async def list_by_decision_ids(self, *_args: Any, **_kwargs: Any) -> list[Any]:
        return []

    async def list_entries(self, *_args: Any, **_kwargs: Any) -> tuple[list[Any], int]:
        return [], 0

    async def aggregate_auto_operational_audit(
        self, *_args: Any, **_kwargs: Any
    ) -> dict[str, Any]:
        return {}


def _patch_reader_stores(monkeypatch: Any, *, reservations: type) -> None:
    from bolsa_application import (
        auto_engine_state_store,
        exit_order_store,
        reservation_store,
        sim_durable_store,
    )
    from bolsa_infrastructure.database.repositories import journal_repository

    monkeypatch.setattr(reservation_store, "PostgresReservationStore", reservations)
    monkeypatch.setattr(exit_order_store, "PostgresExitOrderStore", _FakeExitOrders)
    monkeypatch.setattr(sim_durable_store, "PostgresSimAutoPositionStore", _FakeFills)
    monkeypatch.setattr(
        sim_durable_store, "PostgresSimFillFinanceContextStore", _FakeFills
    )
    monkeypatch.setattr(auto_engine_state_store, "PostgresAutoEngineStore", _FakeEngine)
    monkeypatch.setattr(
        journal_repository, "SqlAlchemyJournalRepository", _FakeJournal
    )


@pytest.mark.asyncio
async def test_read_operational_monitor_declares_incomplete_when_a_read_falls(
    monkeypatch: Any,
) -> None:
    """(I/O) La reserva caída NO es una ventana vacía: el DTO sale INCOMPLETO y lo nombra."""
    _patch_reader_stores(monkeypatch, reservations=_BrokenReservations)

    dto = await read_operational_monitor(_FakeSession(), "acc-1")

    assert dto["state"] == MONITOR_STATE_INCOMPLETE
    # La caída de reservas arrastra a las fuentes que dependen de su ámbito: sin saber si hay
    # ciclos, no se puede afirmar que no haya fills, órdenes ni decisiones.
    assert dto["incompleteReads"] == [
        "reservations",
        "fills",
        "fill_counts",
        "exit_orders",
        "journal",
    ]
    assert dto["readStatus"]["reservations"] == READ_FAILED
    # Las lecturas independientes sí respondieron: no se contaminan con el fallo ajeno.
    assert dto["readStatus"]["engine"] == READ_COMPLETE
    assert dto["readStatus"]["positions"] == READ_COMPLETE
    assert dto["readStatus"]["claims"] == READ_COMPLETE
    assert dto["cycles"] == []
    assert "read_failed:reservations" in dto["notes"]


@pytest.mark.asyncio
async def test_read_operational_monitor_is_complete_with_an_empty_but_healthy_scope(
    monkeypatch: Any,
) -> None:
    """(I/O) Todo responde y no hay ciclos: COMPLETO (el vacío es un hecho, no un fallo)."""
    _patch_reader_stores(monkeypatch, reservations=_FakeReservations)

    dto = await read_operational_monitor(_FakeSession(), "acc-1")

    assert dto["state"] == MONITOR_STATE_COMPLETE
    assert dto["incompleteReads"] == []
    assert set(dto["readStatus"].values()) == {READ_COMPLETE}
    assert not any(note.startswith("read_failed:") for note in dto["notes"])


def _quality_decision_entry(data_quality: Any) -> dict[str, Any]:
    return {
        "event_type": "auto_entry_decision",
        "decision_id": "D-1",
        "created_at": "2026-12-16T10:00:00Z",
        "payload": {
            "approved": False,
            "action": "HOLD",
            "reasonCodes": ["stale_data"],
            "dataQuality": data_quality,
        },
    }


def test_cycle_decision_missing_or_invalid_quality_emits_explicit_contract() -> None:
    from bolsa_analytics.cognitive.data_quality_contract import (
        validate_data_quality_contract,
    )
    from bolsa_application import auto_operational_monitor as monitor

    missing = monitor._cycle_decision([_quality_decision_entry(None)])
    assert missing is not None
    validated = validate_data_quality_contract(missing["dataQuality"])
    assert validated["fields"]["marketData"]["reason"] == "decision_quality_missing"
    assert validated["summary"]["blocksNewEntry"] is True

    tampered = build_quality_contract_for_monitor()
    tampered["fields"]["marketData"]["severity"] = "ok"
    invalid = monitor._cycle_decision([_quality_decision_entry(tampered)])
    assert invalid is not None
    validated_invalid = validate_data_quality_contract(invalid["dataQuality"])
    assert validated_invalid["fields"]["marketData"]["reason"].startswith(
        "decision_quality_invalid:"
    )
    assert validated_invalid["summary"]["blocksNewEntry"] is True


def build_quality_contract_for_monitor() -> dict[str, Any]:
    from bolsa_analytics.cognitive.data_quality_contract import (
        build_data_quality_contract,
    )

    return build_data_quality_contract(
        {"marketData": {"value": None, "valueState": "unknown", "freshness": "unknown"}},
        as_of="2026-12-16T10:00:00Z",
    )

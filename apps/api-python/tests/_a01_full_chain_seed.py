"""Siembra sintética de cadena completa A-01 (14 capas) en PostgreSQL aislado.

Usado por las pruebas PG de identidad y por la generación reproducible de evidencia
CLI con ``overall=PASS``. Todos los identificadores llevan el prefijo
``a01-{token}-`` para que la limpieza sea estricta y verificable. Nunca toca una
base distinta de la declarada por el llamante (``bolsa_v1_audit*``).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

PROFILES: tuple[tuple[str, str, str, str], ...] = (
    ("es", "EUR", "BMAD", "ES"),
    ("mx", "MXN", "BMV", "MX"),
)


async def seed_full_identity_chain(
    session: Any,
    *,
    token: str,
    symbol: str = "BBVA",
    profiles: tuple[tuple[str, str, str, str], ...] = PROFILES,
    at: datetime | None = None,
) -> dict[str, Any]:
    """Inserta dos cadenas completas (mismo ticker, distinto instrumentId) sin commit.

    Los ``flush`` por etapas respetan las FK sin depender del orden de inserción del
    ORM (los modelos no declaran ``relationship`` para todas las asociaciones).
    """
    from bolsa_infrastructure.database.models.tables import (
        AutoEvidenceBindingRow,
        AutoExitOrderRow,
        DecisionJournalEntryRow,
        EstudioDailyProposalRow,
        HypothesisRow,
        InstrumentRow,
        InstrumentSectorObservationRow,
        OhlcvBarRow,
        PendingOrderRow,
        PortfolioReservationRow,
        PortfolioRow,
        ResearchEvidenceRow,
        ResearchTrialRow,
        SimFillFinanceContextRow,
        StrategyCandidateRow,
        StrategyVersionRow,
        TransactionRow,
    )

    now = at or datetime.now(UTC)
    prefix = f"a01-{token}-"
    portfolio_id = f"{prefix}portfolio"
    session.add(
        PortfolioRow(
            id=portfolio_id,
            name="SYNTHETIC-A01-CHAIN",
            currency="EUR",
            cash=Decimal("100000"),
            created_at=now,
            updated_at=now,
        )
    )
    await session.flush()

    instruments: list[str] = []
    for suffix, currency, exchange, country in profiles:
        instrument_id = f"{prefix}inst-{suffix}"
        instruments.append(instrument_id)
        session.add(
            InstrumentRow(
                id=instrument_id,
                symbol=symbol,
                yahoo_symbol=f"{symbol}.A01-{token}-{suffix}",
                isin=None,
                name="SYNTHETIC-A01-CHAIN",
                exchange=exchange,
                country=country,
                currency=currency,
                type="stock",
                is_active=True,
                sector="FINANCIALS",
                profile_snapshot={},
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            HypothesisRow(
                id=f"{prefix}hyp-{suffix}",
                kind="hypothesis",
                statement="A-01 full chain hypothesis",
                falsifiers=[],
                status="open",
                created_at=now,
                updated_at=now,
            )
        )
    await session.flush()

    for suffix, currency, exchange, country in profiles:
        del currency, exchange, country
        instrument_id = f"{prefix}inst-{suffix}"
        decision_id = f"{prefix}dec-{suffix}"
        candidate_id = f"{prefix}cand-{suffix}"
        version_id = f"{prefix}ver-{suffix}"
        exit_id = f"{prefix}exit-{suffix}"
        reservation_id = f"{prefix}res-{suffix}"
        cycle_id = f"{prefix}cycle-{suffix}"
        strategy_definition_id = f"{prefix}strat-{suffix}"
        session.add(
            OhlcvBarRow(
                id=f"{prefix}bar-{suffix}",
                instrument_id=instrument_id,
                timeframe="1d",
                timestamp=datetime(2026, 1, 2, 17, 30, tzinfo=UTC),
                open=Decimal("10"),
                high=Decimal("11"),
                low=Decimal("9"),
                close=Decimal("10.5"),
                volume=1_000_000,
                adj_close=None,
                source="yahoo",
                created_at=now,
            )
        )
        session.add(
            InstrumentSectorObservationRow(
                id=f"{prefix}sector-{suffix}",
                instrument_id=instrument_id,
                as_of=date(2026, 1, 2),
                sector="FINANCIALS",
                source="synthetic",
                source_reference="a01-full-chain",
                source_version="synthetic-v1",
                retrieved_at=now,
                created_at=now,
            )
        )
        session.add(
            ResearchTrialRow(
                id=f"{prefix}trial-{suffix}",
                instrument_id=instrument_id,
                hypothesis_id=f"{prefix}hyp-{suffix}",
                params={},
                is_metrics={},
                k_contribution=1,
                proposed_by="synthetic-a01",
                created_at=now,
            )
        )
        session.add(
            EstudioDailyProposalRow(
                id=f"{prefix}prop-{suffix}",
                account_id=f"{prefix}account",
                day="2026-01-02",
                instrument_id=instrument_id,
                symbol=symbol,
                decision_id=decision_id,
                signal_id=f"{prefix}sig-{suffix}",
                strategy_definition_id=strategy_definition_id,
                strategy_version=1,
                preset_key="synthetic-a01",
                bar_date="2026-01-02",
                plan={"decisionId": decision_id},
                status="proposed",
                consumed_cycle_id=None,
                consumed_at=None,
                reason=None,
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            StrategyCandidateRow(
                id=candidate_id,
                instrument_id=instrument_id,
                strategy_family="synthetic-a01",
                params={},
                origin="estudio",
                data_snapshot_id=None,
                preset_key="synthetic-a01",
                strategy_definition_id=strategy_definition_id,
                state="estudio",
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            StrategyVersionRow(
                id=version_id,
                candidate_id=candidate_id,
                instrument_id=instrument_id,
                name="synthetic-a01-v1",
                definition_hash=f"{prefix}hash-{suffix}",
                definition={},
                is_finalist=True,
                created_at=now,
            )
        )
        session.add(
            DecisionJournalEntryRow(
                id=f"{prefix}journal-{suffix}",
                decision_id=decision_id,
                instrument_id=instrument_id,
                event_type="HOLD",
                actor="synthetic-a01",
                payload={},
                created_at=now,
                dedupe_key=None,
            )
        )
        session.add(
            PortfolioReservationRow(
                reservation_id=reservation_id,
                account_id=None,
                exit_order_id=exit_id,
                cycle_id=cycle_id,
                tick_id=None,
                instrument_id=instrument_id,
                sector="FINANCIALS",
                strategy_version_id=version_id,
                side="buy",
                quantity=Decimal("1"),
                entry=Decimal("10"),
                stop=Decimal("9"),
                reserved_cash=Decimal("10"),
                reserved_risk=Decimal("1"),
                asset_exposure=Decimal("10"),
                sector_exposure=Decimal("10"),
                correlation=None,
                strategy_capacity=None,
                liquidity_capacity=None,
                cost=None,
                status="OPEN",
                created_at=now,
                released_at=None,
                release_reason=None,
                released_qty=Decimal("0"),
                remaining_qty=Decimal("1"),
                lease_generation=0,
            )
        )
        session.add(
            PendingOrderRow(
                id=f"{prefix}pend-{suffix}",
                account_id=None,
                instrument_id=instrument_id,
                symbol=symbol,
                side="buy",
                order_type="stop_limit",
                quantity=Decimal("1"),
                limit_price=Decimal("10"),
                expiry_at=None,
                created_at=now,
                trade_plan_snapshot=None,
            )
        )
        session.add(
            AutoExitOrderRow(
                exit_order_id=exit_id,
                account_id=None,
                engine_id="synthetic-a01",
                instrument_id=instrument_id,
                side="sell",
                requested_qty=Decimal("1"),
                filled_qty=Decimal("0"),
                remaining_qty=Decimal("1"),
                reservation_id=reservation_id,
                venue_order_id=None,
                state="INTENT",
                emergency=False,
                reason=None,
                created_at=now,
                updated_at=now,
                cycle_id=cycle_id,
            )
        )
        session.add(
            TransactionRow(
                id=f"{prefix}txn-{suffix}",
                portfolio_id=portfolio_id,
                instrument_id=instrument_id,
                type="buy",
                quantity=Decimal("1"),
                price=Decimal("10"),
                total=Decimal("10"),
                executed_at=now,
                idempotency_key=f"{prefix}idem-{suffix}",
            )
        )
        session.add(
            SimFillFinanceContextRow(
                execution_id=f"{prefix}fill-{suffix}",
                instrument_id=instrument_id,
                side="buy",
                quantity=Decimal("1"),
                price=Decimal("10"),
                venue="simulated",
                cycle_id=cycle_id,
                strategy_version_id=version_id,
                created_at=now,
            )
        )
    await session.flush()

    for suffix, _currency, _exchange, _country in profiles:
        instrument_id = f"{prefix}inst-{suffix}"
        session.add(
            ResearchEvidenceRow(
                id=f"{prefix}ev-{suffix}",
                instrument_id=instrument_id,
                trial_id=f"{prefix}trial-{suffix}",
                hypothesis_id=f"{prefix}hyp-{suffix}",
                edge_report_id=None,
                level="L1",
                source="synthetic-a01",
                evidence_weight=Decimal("1"),
                summary={},
                math_version="synthetic-v1",
                created_at=now,
            )
        )
    await session.flush()

    for suffix, _currency, _exchange, _country in profiles:
        session.add(
            AutoEvidenceBindingRow(
                binding_id=f"{prefix}bind-{suffix}",
                instrument_id=f"{prefix}inst-{suffix}",
                evidence_id=f"{prefix}ev-{suffix}",
                strategy_definition_id=f"{prefix}strat-{suffix}",
                source="synthetic-a01",
                created_at=now,
            )
        )
    await session.flush()
    return {
        "token": token,
        "prefix": prefix,
        "symbol": symbol,
        "instruments": instruments,
        "layers": [
            "instruments",
            "ohlcv",
            "sectorObservations",
            "trials",
            "proposals",
            "candidates",
            "versions",
            "journal",
            "reservations",
            "pendingOrders",
            "exits",
            "transactions",
            "fills",
            "evidences",
            "bindings",
        ],
        "profileCount": len(profiles),
    }


async def cleanup_full_identity_chain(session: Any, *, token: str) -> None:
    """Borra todas las filas sintéticas del token en orden seguro (sin commit)."""
    from sqlalchemy import delete

    from bolsa_infrastructure.database.models.tables import (
        AutoEvidenceBindingRow,
        AutoExitOrderRow,
        DecisionJournalEntryRow,
        EstudioDailyProposalRow,
        HypothesisRow,
        InstrumentRow,
        InstrumentSectorObservationRow,
        OhlcvBarRow,
        PendingOrderRow,
        PortfolioReservationRow,
        PortfolioRow,
        ResearchEvidenceRow,
        ResearchTrialRow,
        SimFillFinanceContextRow,
        StrategyCandidateRow,
        StrategyVersionRow,
        TransactionRow,
    )

    pattern = f"a01-{token}-%"
    statements = [
        delete(AutoEvidenceBindingRow).where(AutoEvidenceBindingRow.binding_id.like(pattern)),
        delete(ResearchEvidenceRow).where(ResearchEvidenceRow.id.like(pattern)),
        delete(ResearchTrialRow).where(ResearchTrialRow.id.like(pattern)),
        delete(HypothesisRow).where(HypothesisRow.id.like(pattern)),
        delete(SimFillFinanceContextRow).where(
            SimFillFinanceContextRow.execution_id.like(pattern)
        ),
        delete(TransactionRow).where(TransactionRow.id.like(pattern)),
        delete(PortfolioReservationRow).where(
            PortfolioReservationRow.reservation_id.like(pattern)
        ),
        delete(AutoExitOrderRow).where(AutoExitOrderRow.exit_order_id.like(pattern)),
        delete(PendingOrderRow).where(PendingOrderRow.id.like(pattern)),
        delete(DecisionJournalEntryRow).where(DecisionJournalEntryRow.id.like(pattern)),
        delete(StrategyVersionRow).where(StrategyVersionRow.id.like(pattern)),
        delete(StrategyCandidateRow).where(StrategyCandidateRow.id.like(pattern)),
        delete(EstudioDailyProposalRow).where(EstudioDailyProposalRow.id.like(pattern)),
        delete(InstrumentSectorObservationRow).where(
            InstrumentSectorObservationRow.id.like(pattern)
        ),
        delete(OhlcvBarRow).where(OhlcvBarRow.id.like(pattern)),
        delete(PortfolioRow).where(PortfolioRow.id.like(pattern)),
        delete(InstrumentRow).where(InstrumentRow.id.like(pattern)),
    ]
    for statement in statements:
        await session.execute(statement)
    await session.flush()


__all__ = ["PROFILES", "cleanup_full_identity_chain", "seed_full_identity_chain"]

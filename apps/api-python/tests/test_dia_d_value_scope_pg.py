"""PG — la verificación DÍA-D por valor solo cuenta hechos durables de SU valor.

Dos símbolos con hechos durables el mismo día en la misma cuenta. El artefacto del watch
de uno solo debe contar los hechos de ese instrumento en ``day_durable_chain_counts`` y en
``_read_executed_facts`` (fills, reservas, protección, journal y TOP3). Sin filtro
(modo día completo) se siguen contando los de toda la cuenta.

Requiere PostgreSQL. Si no está disponible, ``pytest.skip`` (salvo
``DIA_D_CYCLE_VERIFICATION_PG_REQUIRED=1``).
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import pathlib
import sys
import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from decimal import Decimal
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

_REQUIRED = "DIA_D_CYCLE_VERIFICATION_PG_REQUIRED"
_REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
_SCRIPT = _REPO_ROOT / "apps" / "api-python" / "scripts" / "v2_89_dia_d_auto_replay.py"


def _load_script() -> Any:
    spec = importlib.util.spec_from_file_location(
        "v2_89_dia_d_auto_replay_scope_itest", _SCRIPT
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_env() -> None:
    env_path = _REPO_ROOT / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(env_path, override=False)


@pytest_asyncio.fixture
async def pg_session() -> AsyncIterator[AsyncSession]:
    _load_env()
    from sqlalchemy import text

    from bolsa_infrastructure.config import get_settings
    from bolsa_infrastructure.database.session import create_engine, create_session_factory

    get_settings.cache_clear()
    settings = get_settings()
    engine = create_engine(settings)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        await engine.dispose()
        if os.environ.get(_REQUIRED) == "1":
            raise AssertionError(f"PG required but unavailable: {exc}") from exc
        pytest.skip(f"PostgreSQL no disponible: {exc}")
    factory = create_session_factory(engine)
    async with factory() as session:
        try:
            yield session
        finally:
            await session.rollback()
    await engine.dispose()


class _SameSessionFactory:
    """Factory mínima: reutiliza la sesión de prueba (lectura, sin abrir pool)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def __call__(self) -> Any:
        session = self._session

        class _Ctx:
            async def __aenter__(self) -> AsyncSession:
                return session

            async def __aexit__(self, *exc: object) -> None:
                return None

        return _Ctx()


async def _seed_two_symbols(session: AsyncSession, account: str, day: str) -> None:
    from bolsa_infrastructure.database.models.tables import (
        AutoExitOrderRow,
        DecisionJournalEntryRow,
        PortfolioReservationRow,
        SimFillFinanceContextRow,
        Top3OpportunityRow,
    )

    created = datetime.fromisoformat(f"{day}T12:00:00+00:00")
    closed_at = datetime.fromisoformat(f"{day}T16:00:00+00:00")
    suffix = uuid.uuid4().hex[:10]
    for index, symbol in enumerate(("SYM-A", "SYM-B")):
        cycle_id = f"itest-cycle-{suffix}-{index}"
        journal_base = {
            "account_id": account,
            "instrument_id": symbol,
            "actor": "itest",
            "created_at": created,
        }
        session.add_all(
            [
                DecisionJournalEntryRow(
                    id=f"itest-j-dec-{suffix}-{index}",
                    decision_id=f"itest-dec-{suffix}-{index}",
                    event_type="auto_entry_decision",
                    payload={
                        "cycleId": cycle_id,
                        "instrumentId": symbol,
                        "tradePlan": {"decisionId": f"plan-{index}"},
                    },
                    created_at=created,
                    account_id=account,
                    instrument_id=symbol,
                    actor="itest",
                ),
                DecisionJournalEntryRow(
                    id=f"itest-j-ord-{suffix}-{index}",
                    decision_id=f"itest-ord-dec-{suffix}-{index}",
                    event_type="auto_entry_order",
                    payload={"cycleId": cycle_id},
                    **journal_base,
                ),
                DecisionJournalEntryRow(
                    id=f"itest-j-set-{suffix}-{index}",
                    decision_id=f"itest-set-dec-{suffix}-{index}",
                    event_type="auto_cycle_settlement",
                    payload={"cycleId": cycle_id},
                    **journal_base,
                ),
                Top3OpportunityRow(
                    id=f"itest-top3-{suffix}-{index}",
                    run_id=f"top3-{account}-{day}",
                    rank=index + 1,
                    asset_id=symbol,
                    combined=1.0,
                    components={},
                    reasons=[],
                    created_at=created,
                ),
                PortfolioReservationRow(
                    reservation_id=f"itest-res-{suffix}-{index}",
                    account_id=account,
                    instrument_id=symbol,
                    reserved_risk=Decimal("10"),
                    reserved_cash=Decimal("100"),
                    status="OPEN",
                    created_at=created,
                ),
                SimFillFinanceContextRow(
                    execution_id=f"itest-fill-{suffix}-{index}",
                    instrument_id=symbol,
                    side="buy",
                    quantity=Decimal("1"),
                    price=Decimal("10"),
                    account_id=account,
                    venue="paper",
                    cycle_id=cycle_id,
                    created_at=created,
                ),
                SimFillFinanceContextRow(
                    execution_id=f"itest-sell-{suffix}-{index}",
                    instrument_id=symbol,
                    side="sell",
                    quantity=Decimal("1"),
                    price=Decimal("11"),
                    account_id=account,
                    venue="paper",
                    cycle_id=cycle_id,
                    created_at=closed_at,
                ),
                AutoExitOrderRow(
                    exit_order_id=f"itest-exit-{suffix}-{index}",
                    account_id=account,
                    instrument_id=symbol,
                    side="sell",
                    requested_qty=Decimal("1"),
                    filled_qty=Decimal("0"),
                    remaining_qty=Decimal("1"),
                    state="INTENT",
                    emergency=False,
                    cycle_id=cycle_id,
                    created_at=created,
                    updated_at=created,
                ),
            ]
        )
    await session.flush()


@pytest.mark.asyncio
async def test_day_counts_are_filtered_by_instrument_scope(
    pg_session: AsyncSession,
) -> None:
    from bolsa_application.auto_chain_durable_reader import day_durable_chain_counts

    account = f"itest-scope-{uuid.uuid4().hex[:8]}"
    day = "2025-01-01"
    await _seed_two_symbols(pg_session, account, day)

    scoped = await day_durable_chain_counts(
        pg_session, account, day, instrument_ids=["SYM-A"]
    )
    assert scoped == {
        "SIGNAL": 1,
        "TOP_N": 1,
        "RISK": 1,
        "ORDER": 1,
        "SETTLEMENT": 1,
    }
    full = await day_durable_chain_counts(pg_session, account, day)
    assert full == {
        "SIGNAL": 2,
        "TOP_N": 2,
        "RISK": 2,
        "ORDER": 2,
        "SETTLEMENT": 2,
    }


@pytest.mark.asyncio
async def test_executed_facts_are_filtered_to_the_watched_symbol(
    pg_session: AsyncSession,
) -> None:
    script = _load_script()
    account = f"itest-scope-{uuid.uuid4().hex[:8]}"
    day = "2025-01-01"
    await _seed_two_symbols(pg_session, account, day)
    factory = _SameSessionFactory(pg_session)

    executed, detail = await script._read_executed_facts(
        factory,
        account_id=account,
        day=day,
        instrument_ids=["SYM-A"],
    )
    assert detail["scope"] == {"kind": "watch", "instrumentIds": ["SYM-A"]}
    assert executed["RESERVATION"] == 1
    assert executed["FILL"] == 2
    assert executed["PROTECTION"] == 1
    assert executed["SIGNAL"] == 1
    assert executed["TOP_N"] == 1
    assert executed["RISK"] == 1
    assert executed["ORDER"] == 1
    assert executed["SETTLEMENT"] == 1
    assert detail["cycleIdentities"]
    assert all(
        identity.get("instrumentId") == "SYM-A"
        for identity in detail["cycleIdentities"]
    )

    full_executed, full_detail = await script._read_executed_facts(
        factory,
        account_id=account,
        day=day,
    )
    assert full_detail["scope"] == {"kind": "account", "instrumentIds": []}
    assert full_executed["RESERVATION"] == 2
    assert full_executed["PROTECTION"] == 2
    assert full_executed["SIGNAL"] == 2
    assert full_executed["TOP_N"] == 2

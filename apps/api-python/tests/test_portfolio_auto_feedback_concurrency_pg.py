"""M4 — Concurrencia real del snapshot feedback (dos sesiones Postgres).

* ``test_for_update_serializes_second_session`` — A bloquea con FOR UPDATE; B
  espera hasta que A libera.
* ``test_unlocked_bootstrap_does_not_clobber_locked_writer`` — A escribe bajo
  lock un estado nuevo; B en path unlocked no debe pisarlo (M1).

Requiere DATABASE_URL. ``LIVE_PG_REQUIRED=1`` ⇒ fail-hard; sin DB ⇒ skip.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def _load_env() -> None:
    from pathlib import Path

    env_path = Path(__file__).resolve().parents[3] / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover — optional dep
        return
    load_dotenv(env_path, override=False)


def _require_or_skip(exc: Exception) -> None:
    if os.environ.get("LIVE_PG_REQUIRED") == "1":
        raise AssertionError(
            f"live-pg feedback concurrency required but PostgreSQL unavailable: {exc}"
        ) from exc
    pytest.skip(f"PostgreSQL/Alembic no disponible: {exc}")


@pytest_asyncio.fixture
async def pg_engine() -> AsyncIterator[AsyncEngine]:
    _load_env()
    from bolsa_infrastructure.config import get_settings
    from bolsa_infrastructure.database.migrations import alembic_head
    from bolsa_infrastructure.database.session import create_engine

    get_settings.cache_clear()
    settings = get_settings()
    engine = create_engine(settings)
    try:
        async with engine.connect() as conn:
            await conn.execute(select(1))
            version = await conn.execute(text("SELECT version_num FROM alembic_version"))
            versions = {row[0] for row in version}
            head = alembic_head()
            if head not in versions:
                raise RuntimeError(
                    f"alembic_version is {versions!r}; expected {head} (head aplicada)"
                )
    except Exception as exc:  # noqa: BLE001
        await engine.dispose()
        _require_or_skip(exc)
        raise

    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def session_factory(
    pg_engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(pg_engine, expire_on_commit=False)


async def _new_account(session: AsyncSession, tag: str) -> str:
    from bolsa_infrastructure.database.models.tables import InvestmentAccountRow

    account_id = f"acc_fb_conc_{tag}_{uuid4().hex[:10]}"
    now = datetime.now(UTC)
    session.add(
        InvestmentAccountRow(
            id=account_id,
            user_id=None,
            name=f"feedback conc {tag}",
            type="simulated",
            status="active",
            currency="EUR",
            base_currency="EUR",
            initial_deposit=Decimal("0"),
            leverage=Decimal("1"),
            is_default=False,
            created_at=now,
            updated_at=now,
        )
    )
    await session.flush()
    return account_id


async def _purge_account(
    session_factory: async_sessionmaker[AsyncSession], account_id: str
) -> None:
    from bolsa_infrastructure.database.models.tables import (
        InvestmentAccountRow,
        PortfolioAutoFeedbackEventRow,
        PortfolioAutoFeedbackStateRow,
    )

    async with session_factory() as session:
        await session.execute(
            delete(PortfolioAutoFeedbackEventRow).where(
                PortfolioAutoFeedbackEventRow.account_id == account_id
            )
        )
        await session.execute(
            delete(PortfolioAutoFeedbackStateRow).where(
                PortfolioAutoFeedbackStateRow.account_id == account_id
            )
        )
        await session.execute(
            delete(InvestmentAccountRow).where(InvestmentAccountRow.id == account_id)
        )
        await session.commit()


@pytest.mark.asyncio
async def test_for_update_serializes_second_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    from bolsa_application.portfolio_auto_feedback import load_feedback_state
    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackStateRow

    account_id = ""
    try:
        async with session_factory() as seed:
            account_id = await _new_account(seed, "lock")
            await seed.commit()

        started_b = asyncio.Event()
        b_done = asyncio.Event()
        order: list[str] = []

        async def _holder() -> None:
            async with session_factory() as session_a:
                await load_feedback_state(
                    session_a, account_id=account_id, for_update=True
                )
                order.append("a_locked")
                started_b.set()
                # Mantener el lock mientras B intenta entrar.
                await asyncio.sleep(0.35)
                await session_a.commit()
                order.append("a_released")

        async def _waiter() -> None:
            await started_b.wait()
            # Pequeño margen para que B llegue al SELECT FOR UPDATE bloqueado.
            await asyncio.sleep(0.05)
            async with session_factory() as session_b:
                order.append("b_enter")
                await load_feedback_state(
                    session_b, account_id=account_id, for_update=True
                )
                order.append("b_got_lock")
                await session_b.commit()
            b_done.set()

        await asyncio.gather(_holder(), _waiter())
        await asyncio.wait_for(b_done.wait(), timeout=10.0)

        # B no puede obtener el lock antes de que A lo libere.
        assert order.index("b_got_lock") > order.index("a_released")
        assert "a_locked" in order

        async with session_factory() as check:
            row = (
                await check.execute(
                    select(PortfolioAutoFeedbackStateRow).where(
                        PortfolioAutoFeedbackStateRow.account_id == account_id
                    )
                )
            ).scalar_one_or_none()
            assert row is not None
            assert row.folded_through_event_id is not None
    finally:
        if account_id:
            await _purge_account(session_factory, account_id)


@pytest.mark.asyncio
async def test_unlocked_bootstrap_does_not_clobber_locked_writer(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """M1: writer bajo lock gana frente a bootstrap unlocked concurrente."""
    from bolsa_application.portfolio_auto_feedback import (
        PortfolioFeedbackState,
        load_feedback_state,
        upsert_feedback_state_snapshot,
    )
    from bolsa_infrastructure.database.models.tables import PortfolioAutoFeedbackStateRow

    account_id = ""
    try:
        async with session_factory() as seed:
            account_id = await _new_account(seed, "clobber")
            await seed.commit()

        # Sin fila de snapshot: B intentará bootstrap; A escribirá estado rico.
        a_wrote = asyncio.Event()
        b_started = asyncio.Event()

        async def _locked_writer() -> None:
            async with session_factory() as session_a:
                await load_feedback_state(
                    session_a, account_id=account_id, for_update=True
                )
                # Placeholder o bootstrap vacío; sobrescribir con estado "nuevo".
                rich = PortfolioFeedbackState(
                    buy_frozen={"__portfolio__", "st-rich"},
                    manual_hold=True,
                    weights={"st-rich": 0.4},
                )
                await upsert_feedback_state_snapshot(
                    session_a,
                    account_id=account_id,
                    state=rich,
                    folded_through_event_id="evt-rich-m1",
                )
                a_wrote.set()
                # Mantener lock un poco para solapar con B.
                await b_started.wait()
                await asyncio.sleep(0.2)
                await session_a.commit()

        async def _unlocked_reader() -> None:
            await a_wrote.wait()
            b_started.set()
            async with session_factory() as session_b:
                # Path unlocked: si no hay cursor visible aún, delega a locked
                # y espera; al liberar A, B debe ver el estado rico (no clobber).
                state = await load_feedback_state(
                    session_b, account_id=account_id, for_update=False
                )
                await session_b.commit()
                assert "st-rich" in state.buy_frozen
                assert state.manual_hold is True

        await asyncio.gather(_locked_writer(), _unlocked_reader())

        async with session_factory() as check:
            row = (
                await check.execute(
                    select(PortfolioAutoFeedbackStateRow).where(
                        PortfolioAutoFeedbackStateRow.account_id == account_id
                    )
                )
            ).scalar_one_or_none()
            assert row is not None
            assert row.folded_through_event_id == "evt-rich-m1"
            snap = row.state if isinstance(row.state, dict) else {}
            assert "st-rich" in (snap.get("buyFrozen") or [])
            assert snap.get("manualHold") is True
    finally:
        if account_id:
            await _purge_account(session_factory, account_id)

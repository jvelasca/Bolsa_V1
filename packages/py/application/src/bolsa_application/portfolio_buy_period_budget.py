"""Cupos BUY día/semana (EUR) — Fase 1 · ADR-054 · sello ``2.11.210`` (+S3–S6 ``2.11.214``).

Contrato: techos fijos en EUR sobre fills ``side=buy`` (+ reservas BUY vivas).
Al agotarse solo se vetan BUY nuevos. ``None`` en el max = desactivado.
Calendario UTC (día 00:00–24:00; semana ISO lun→lun).
Techo duro: ``spent + candidate_notional > max`` (no solo ``spent >= max``).

S3–S6 (anclados, no-goal de cambio): FIFO sin reparto por pesos; gasto bruto
``qty×price`` sin comisiones; UTC; ``reserved_cash`` bruto (fees vía TradingCost).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from bolsa_application.auto_reason_codes import (
    PORTFOLIO_BUY_BUDGET_UNMEASURED,
    PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED,
    PORTFOLIO_BUY_WEEK_BUDGET_EXCEEDED,
)

logger = logging.getLogger(__name__)

__all__ = [
    "BuyFillNotional",
    "BuyPeriodBudgetSnapshot",
    "BuyPeriodSpendReader",
    "period_budget_gate",
    "period_caps_active",
    "buy_period_budget_reason",
    "sum_buy_notional",
    "sum_live_buy_reserved_notional",
    "utc_day_window",
    "utc_iso_week_window",
    "build_buy_period_budget_snapshot",
    "load_buy_period_budget_snapshot",
    "PostgresBuyPeriodSpendReader",
]


@dataclass(frozen=True, slots=True)
class BuyFillNotional:
    """Fill mínimo para sumar notional BUY en ventana."""

    side: str
    quantity: float
    price: float
    created_at: datetime


@dataclass(frozen=True, slots=True)
class BuyPeriodBudgetSnapshot:
    """Gasto medido (fills + reservas) para el gate del tick."""

    day_spent: float = 0.0
    week_spent: float = 0.0
    unmeasured: bool = False


def period_caps_active(policy: Any | None) -> bool:
    """True si la política enabled declara al menos un cupo día/semana."""
    if policy is None or not bool(getattr(policy, "enabled", False)):
        return False
    day = getattr(policy, "buy_notional_day_max", None)
    week = getattr(policy, "buy_notional_week_max", None)
    return day is not None or week is not None


def utc_day_window(as_of: datetime) -> tuple[datetime, datetime]:
    """``[start, end)`` del día UTC que contiene ``as_of``."""
    instant = _as_utc(as_of)
    start = datetime(instant.year, instant.month, instant.day, tzinfo=UTC)
    return start, start + timedelta(days=1)


def utc_iso_week_window(as_of: datetime) -> tuple[datetime, datetime]:
    """``[start, end)`` de la semana ISO (lunes 00:00 UTC)."""
    instant = _as_utc(as_of)
    day_start = datetime(instant.year, instant.month, instant.day, tzinfo=UTC)
    # Monday=0 … Sunday=6
    start = day_start - timedelta(days=day_start.weekday())
    return start, start + timedelta(days=7)


def sum_buy_notional(
    fills: Iterable[BuyFillNotional],
    *,
    start: datetime,
    end: datetime,
) -> float:
    """Σ qty×price de fills ``buy`` con ``created_at`` en ``[start, end)``."""
    start_u = _as_utc(start)
    end_u = _as_utc(end)
    total = 0.0
    for fill in fills:
        if str(fill.side or "").strip().lower() != "buy":
            continue
        created = _as_utc(fill.created_at)
        if created < start_u or created >= end_u:
            continue
        qty = float(fill.quantity)
        price = float(fill.price)
        if qty <= 0.0 or price <= 0.0:
            continue
        total += qty * price
    return total


def period_budget_gate(
    *,
    day_max: float | None,
    week_max: float | None,
    day_spent: float,
    week_spent: float,
    unmeasured: bool = False,
    candidate_notional: float = 0.0,
) -> str | None:
    """Reason code si el cupo bloquea BUY; ``None`` si pasa.

    ``None`` en un max = sin límite en ese periodo (no confundir con ``0``;
    ``0`` no es valor válido de política). ``unmeasured`` con algún max
    activo ⇒ fail-closed. Techo duro: ``spent + candidate_notional > max``.
    """
    if day_max is None and week_max is None:
        return None
    if unmeasured:
        return PORTFOLIO_BUY_BUDGET_UNMEASURED
    candidate = max(0.0, float(candidate_notional or 0.0))
    if day_max is not None and float(day_spent) + candidate > float(day_max) + 1e-9:
        return PORTFOLIO_BUY_DAY_BUDGET_EXCEEDED
    if week_max is not None and float(week_spent) + candidate > float(week_max) + 1e-9:
        return PORTFOLIO_BUY_WEEK_BUDGET_EXCEEDED
    return None


def buy_period_budget_reason(
    policy: Any | None,
    snapshot: BuyPeriodBudgetSnapshot | None,
    *,
    candidate_notional: float = 0.0,
) -> str | None:
    """Única vía de veto para ``plan_v2_tick`` y ``opening_decision``.

    Sin cupos activos ⇒ ``None``. Cupos activos y snapshot ausente/unmeasured
    ⇒ unmeasured. En caso contrario delega en ``period_budget_gate``.
    ``candidate_notional`` es el notional de la compra candidata (0 si ya está
    contado en reservas del snapshot, p.ej. fill de orden ya reservada).
    """
    if not period_caps_active(policy):
        return None
    if snapshot is None or bool(getattr(snapshot, "unmeasured", False)):
        return PORTFOLIO_BUY_BUDGET_UNMEASURED
    return period_budget_gate(
        day_max=getattr(policy, "buy_notional_day_max", None),
        week_max=getattr(policy, "buy_notional_week_max", None),
        day_spent=float(getattr(snapshot, "day_spent", 0.0) or 0.0),
        week_spent=float(getattr(snapshot, "week_spent", 0.0) or 0.0),
        candidate_notional=candidate_notional,
    )


def sum_live_buy_reserved_notional(reservations: Iterable[Any]) -> float:
    """Σ ``reserved_cash`` de reservas BUY vivas (remaining).

    Las reservas de venta llevan ``reserved_cash=0``. Tras fills parciales el
    ledger escala ``reserved_cash`` al remanente: sumar fills ya ejecutados +
    este remanente no doble-cuenta el mismo euro.
    """
    total = 0.0
    for row in reservations:
        side = str(getattr(row, "side", "") or "").strip().lower()
        if side and side not in ("buy", "long", "entry"):
            # side vacío: legado BUY-only; side sell/short ⇒ skip
            if side in ("sell", "short", "exit"):
                continue
        if hasattr(row, "is_live") and not bool(row.is_live):
            continue
        remaining = float(getattr(row, "remaining_qty", 0.0) or 0.0)
        if remaining <= 0.0:
            continue
        cash = getattr(row, "reserved_cash", None)
        if cash is None:
            continue
        total += max(0.0, float(cash))
    return total


def build_buy_period_budget_snapshot(
    fills: Iterable[BuyFillNotional],
    *,
    as_of: datetime,
    reserved_buy_notional: float = 0.0,
    unmeasured: bool = False,
) -> BuyPeriodBudgetSnapshot:
    """Compone el snapshot de gasto (fills en ventanas + remanente reservado BUY).

    Fills: cada fila ``qty×price`` ya liquidada (parciales = varias filas).
    Canceladas sin fill: no hay fila y la reserva deja de ser live ⇒ 0.
    """
    if unmeasured:
        return BuyPeriodBudgetSnapshot(unmeasured=True)
    day_start, day_end = utc_day_window(as_of)
    week_start, week_end = utc_iso_week_window(as_of)
    reserved = max(0.0, float(reserved_buy_notional or 0.0))
    day = sum_buy_notional(fills, start=day_start, end=day_end) + reserved
    week = sum_buy_notional(fills, start=week_start, end=week_end) + reserved
    return BuyPeriodBudgetSnapshot(day_spent=day, week_spent=week)


async def load_buy_period_budget_snapshot(
    *,
    policy: Any | None,
    account_id: str | None,
    session: Any | None = None,
    reservation_store: Any | None = None,
    as_of: datetime | None = None,
    policy_load_failed: bool = False,
) -> BuyPeriodBudgetSnapshot | None:
    """Carga el snapshot de gasto BUY día/semana si hay cupos activos.

    Sin cupos / ``policy_load_failed`` ⇒ ``None`` (Δ = 0, sin gate).
    Con cupos y sin sesión o fallo de lectura ⇒ ``unmeasured=True`` (fail-closed).
    """
    if policy_load_failed or not period_caps_active(policy):
        return None
    if session is None or not account_id:
        return BuyPeriodBudgetSnapshot(unmeasured=True)
    try:
        instant = as_of if isinstance(as_of, datetime) else datetime.now(UTC)
        if getattr(instant, "tzinfo", None) is None:
            instant = instant.replace(tzinfo=UTC)
        week_start, week_end = utc_iso_week_window(instant)
        reader = PostgresBuyPeriodSpendReader(session)
        fills = await reader.load_buy_fills(
            str(account_id), start=week_start, end=week_end
        )
        reserved = 0.0
        if reservation_store is not None:
            live = await reservation_store.list_live(str(account_id))
            reserved = sum_live_buy_reserved_notional(live)
        return build_buy_period_budget_snapshot(
            fills, as_of=instant, reserved_buy_notional=reserved
        )
    except Exception:  # noqa: BLE001 — fail-closed
        logger.exception(
            "buy_period_budget load failed account=%s",
            account_id,
        )
        return BuyPeriodBudgetSnapshot(unmeasured=True)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class BuyPeriodSpendReader(Protocol):
    async def load_buy_fills(
        self,
        account_id: str,
        *,
        start: datetime,
        end: datetime,
    ) -> list[BuyFillNotional]: ...


class PostgresBuyPeriodSpendReader:
    """Suma fills BUY desde ``sim_fill_finance_context`` (ventana inclusive-start)."""

    def __init__(self, session: Any) -> None:
        self._session = session

    async def load_buy_fills(
        self,
        account_id: str,
        *,
        start: datetime,
        end: datetime,
    ) -> list[BuyFillNotional]:
        import sqlalchemy as sa

        from bolsa_infrastructure.database.models.tables import SimFillFinanceContextRow

        start_u = _as_utc(start)
        end_u = _as_utc(end)
        rows = (
            await self._session.execute(
                sa.select(
                    SimFillFinanceContextRow.side,
                    SimFillFinanceContextRow.quantity,
                    SimFillFinanceContextRow.price,
                    SimFillFinanceContextRow.created_at,
                ).where(
                    SimFillFinanceContextRow.account_id == account_id,
                    SimFillFinanceContextRow.side == "buy",
                    SimFillFinanceContextRow.created_at >= start_u,
                    SimFillFinanceContextRow.created_at < end_u,
                )
            )
        ).all()
        out: list[BuyFillNotional] = []
        for side, quantity, price, created_at in rows:
            if created_at is None:
                continue
            out.append(
                BuyFillNotional(
                    side=str(side),
                    quantity=float(quantity),
                    price=float(price),
                    created_at=created_at
                    if isinstance(created_at, datetime)
                    else _as_utc(datetime.fromisoformat(str(created_at))),
                )
            )
        return out

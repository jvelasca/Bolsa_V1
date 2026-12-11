"""API: DÍA-D walker calendario T0→Di — contraste planificado vs mercado + libro AUTO.

Read-only. Construye el paso ``Di`` en vivo desde OHLCV/fills durables + artefacto
``dia-d-auto`` si existe. No escribe, no encola workers. Fail-closed sin cuenta.
"""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_api.api.dependencies import (
    get_account_id_header,
    get_session_factory,
    resolve_account_scope_or_default,
)
from bolsa_application.dia_d_artifacts import account_segment, artifacts_root
from bolsa_application.dia_d_walk import SCHEMA_VERSION, build_walk_step, calendar_days
from bolsa_domain.entities.ohlcv_bar import OhlcvBar
from bolsa_infrastructure.database.models.tables import (
    InstrumentRow,
    OhlcvBarRow,
    SimFillFinanceContextRow,
)

router = APIRouter()

_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ARTIFACT_RE = re.compile(r"^dia-d-auto-(\d{4}-\d{2}-\d{2})\.json$")
_DEFAULT_DIR = Path(__file__).resolve().parents[7] / "operability_runs" / "dia-d-auto"


def _artifacts_dir() -> Path:
    return artifacts_root(_DEFAULT_DIR, os.environ)


def _day_bounds(day: str) -> tuple[datetime, datetime]:
    start = datetime.fromisoformat(f"{day}T00:00:00+00:00")
    return start, start + timedelta(days=1)


def _parse_artifact(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _artifact_matches_scope(artifact: dict[str, Any], scope: str) -> bool:
    meta = artifact.get("meta") or {}
    account = meta.get("account")
    return str(account) == scope if account else False


def _read_planned_artifact(day: str, scope: str) -> dict[str, Any] | None:
    directory = _artifacts_dir()
    canonical = directory / account_segment(scope) / f"dia-d-auto-{day}.json"
    payload = _parse_artifact(canonical)
    if payload is not None:
        return payload
    legacy = directory / f"dia-d-auto-{day}.json"
    legacy_payload = _parse_artifact(legacy)
    if legacy_payload is not None and _artifact_matches_scope(legacy_payload, scope):
        return legacy_payload
    return None


def _list_artifact_days(scope: str) -> list[str]:
    directory = _artifacts_dir()
    days: set[str] = set()
    account_dir = directory / account_segment(scope)
    if account_dir.is_dir():
        for entry in account_dir.iterdir():
            match = _ARTIFACT_RE.match(entry.name)
            if match and entry.is_file():
                days.add(match.group(1))
    if directory.is_dir():
        for entry in directory.iterdir():
            match = _ARTIFACT_RE.match(entry.name)
            if not (match and entry.is_file()):
                continue
            payload = _parse_artifact(entry)
            if payload is not None and _artifact_matches_scope(payload, scope):
                days.add(match.group(1))
    return sorted(days)


def _parse_symbols(raw: str | None) -> list[str]:
    if not raw:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for part in raw.split(","):
        symbol = part.strip().upper()
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        out.append(symbol)
    return out


async def _resolve_watch(
    session: AsyncSession,
    *,
    account_id: str,
    symbols: list[str],
) -> list[str]:
    """Universo del walker: query ``symbols`` o posiciones/fills recientes de la cuenta."""
    if symbols:
        return symbols
    # Fallback: instrumentos con fill en la cuenta (últimos distinct).
    rows = (
        await session.execute(
            select(SimFillFinanceContextRow.instrument_id)
            .where(SimFillFinanceContextRow.account_id == account_id)
            .distinct()
            .limit(32)
        )
    ).all()
    ids = [str(r[0]) for r in rows if r[0]]
    if not ids:
        return []
    catalog = (
        await session.execute(
            select(InstrumentRow.id, InstrumentRow.symbol).where(InstrumentRow.id.in_(ids))
        )
    ).all()
    by_id = {str(i): str(s) for i, s in catalog}
    return [by_id.get(i, i) for i in ids]


async def _read_bars(
    session: AsyncSession,
    instruments: list[str],
    *,
    from_day: str,
    to_day: str,
) -> dict[str, list[OhlcvBar]]:
    if not instruments:
        return {}
    start, _ = _day_bounds(from_day)
    # Incluye T0: barras con timestamp >= start-ε — usamos >= start del día T0 inclusive.
    t0_start = start
    _, to_end = _day_bounds(to_day)

    catalog = (
        await session.execute(
            select(InstrumentRow.id, InstrumentRow.symbol).where(
                (InstrumentRow.id.in_(instruments)) | (InstrumentRow.symbol.in_(instruments))
            )
        )
    ).all()
    id_by_key: dict[str, str] = {}
    symbol_by_id: dict[str, str] = {}
    for instrument_id, symbol in catalog:
        iid = str(instrument_id)
        sym = str(symbol)
        id_by_key[iid] = iid
        id_by_key[sym] = iid
        id_by_key[sym.upper()] = iid
        symbol_by_id[iid] = sym

    resolved_ids = sorted({id_by_key.get(key, key) for key in instruments})
    rows = (
        await session.execute(
            select(
                OhlcvBarRow.instrument_id,
                OhlcvBarRow.timestamp,
                OhlcvBarRow.open,
                OhlcvBarRow.high,
                OhlcvBarRow.low,
                OhlcvBarRow.close,
                OhlcvBarRow.volume,
            )
            .where(
                OhlcvBarRow.instrument_id.in_(resolved_ids),
                OhlcvBarRow.timeframe == "1d",
                OhlcvBarRow.timestamp >= t0_start,
                OhlcvBarRow.timestamp < to_end,
            )
            .order_by(OhlcvBarRow.timestamp.asc())
        )
    ).all()

    by_symbol: dict[str, list[OhlcvBar]] = {}
    for instrument_id, timestamp, open_, high, low, close, volume in rows:
        key = symbol_by_id.get(str(instrument_id), str(instrument_id))
        ts = timestamp
        day = (
            ts.astimezone(UTC).date().isoformat()
            if isinstance(ts, datetime)
            else str(ts)[:10]
        )
        by_symbol.setdefault(key, []).append(
            OhlcvBar(
                timestamp=day,
                open=float(open_),
                high=float(high),
                low=float(low),
                close=float(close),
                volume=int(volume or 0),
            )
        )
    return by_symbol


async def _read_fills(
    session: AsyncSession,
    *,
    account_id: str,
    from_day: str,
    to_day: str,
) -> list[dict[str, Any]]:
    start, _ = _day_bounds(from_day)
    _, to_end = _day_bounds(to_day)
    rows = (
        await session.execute(
            select(
                SimFillFinanceContextRow.created_at,
                SimFillFinanceContextRow.instrument_id,
                SimFillFinanceContextRow.side,
                SimFillFinanceContextRow.quantity,
                SimFillFinanceContextRow.price,
                SimFillFinanceContextRow.cycle_id,
            )
            .where(
                SimFillFinanceContextRow.account_id == account_id,
                SimFillFinanceContextRow.created_at >= start,
                SimFillFinanceContextRow.created_at < to_end,
            )
            .order_by(SimFillFinanceContextRow.created_at.asc())
        )
    ).all()
    out: list[dict[str, Any]] = []
    for at, instrument_id, side, quantity, price, cycle_id in rows:
        day = (
            at.astimezone(UTC).date().isoformat()
            if isinstance(at, datetime)
            else str(at)[:10]
        )
        out.append(
            {
                "day": day,
                "instrumentId": str(instrument_id),
                "side": str(side).lower(),
                "quantity": float(quantity),
                "price": float(price),
                "cycleId": str(cycle_id) if cycle_id else None,
            }
        )
    return out


def _trading_days_from_bars(bars_by_symbol: dict[str, list[OhlcvBar]]) -> list[str]:
    days: set[str] = set()
    for bars in bars_by_symbol.values():
        for bar in bars:
            day = str(getattr(bar, "timestamp", "") or "")[:10]
            if day:
                days.add(day)
    return sorted(days)


class DiaDWalkListDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    readOnly: bool = True
    schemaVersion: str = SCHEMA_VERSION
    t0: str | None = None
    toDay: str | None = None
    days: list[str] = Field(default_factory=list)
    watch: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class DiaDWalkStepDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    available: bool
    readOnly: bool = True
    schemaVersion: str = SCHEMA_VERSION
    t0: str
    cursor: str
    toDay: str | None = None
    index: int | None = None
    label: str | None = None
    prevDay: str | None = None
    nextDay: str | None = None
    days: list[str] = Field(default_factory=list)
    watch: list[str] = Field(default_factory=list)
    planned: dict[str, Any] = Field(default_factory=dict)
    market: dict[str, Any] = Field(default_factory=dict)
    book: dict[str, Any] = Field(default_factory=dict)
    limits: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


@router.get("/auto/dia-d-walk", response_model=DiaDWalkListDto)
async def list_dia_d_walk(
    request: Request,
    t0: Annotated[str | None, Query()] = None,
    to_day: Annotated[str | None, Query(alias="to")] = None,
    symbols: Annotated[str | None, Query()] = None,
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> DiaDWalkListDto:
    """Calendario del walker desde ``t0`` (días con barra D1 del watch)."""
    scope = await resolve_account_scope_or_default(request, account_id)
    if scope is None:
        return DiaDWalkListDto(notes=["no_account_scope"])
    if not t0 or not _DAY_RE.match(t0):
        # Sin T0: ofrece días con artefacto dia-d-auto como sugerencia de ancla.
        artifact_days = _list_artifact_days(scope)
        return DiaDWalkListDto(
            days=artifact_days,
            notes=["t0_required"] if not artifact_days else ["t0_required", "artifact_days_listed"],
        )
    end = to_day if to_day and _DAY_RE.match(to_day) else datetime.now(UTC).date().isoformat()
    if end < t0:
        return DiaDWalkListDto(t0=t0, toDay=end, notes=["ventana_invalida"])

    factory = get_session_factory(request)
    async with factory() as session:
        watch = await _resolve_watch(
            session, account_id=scope, symbols=_parse_symbols(symbols)
        )
        notes: list[str] = []
        if not watch:
            notes.append("watch_vacio")
            return DiaDWalkListDto(t0=t0, toDay=end, days=[], watch=[], notes=notes)

        try:
            bars = await _read_bars(session, watch, from_day=t0, to_day=end)
        except Exception as exc:  # noqa: BLE001 — declarar fallo PG, no fingir verde
            return DiaDWalkListDto(
                t0=t0,
                toDay=end,
                watch=watch,
                notes=[f"ohlcv_read_failed:{type(exc).__name__}"],
            )

        trading = _trading_days_from_bars(bars)
        days = calendar_days(t0, end, trading_days=trading)
        if not days:
            notes.append("sin_barras_en_ventana")
        return DiaDWalkListDto(t0=t0, toDay=end, days=days, watch=watch, notes=notes)


@router.get("/auto/dia-d-walk/step", response_model=DiaDWalkStepDto)
async def get_dia_d_walk_step(
    request: Request,
    t0: Annotated[str, Query()],
    cursor: Annotated[str, Query()],
    to_day: Annotated[str | None, Query(alias="to")] = None,
    symbols: Annotated[str | None, Query()] = None,
    account_id: Annotated[str | None, Depends(get_account_id_header)] = None,
) -> DiaDWalkStepDto:
    """Paso Di del walker: planificado + mercado + libro AUTO (histórico vs contrafactual)."""
    if not _DAY_RE.match(t0) or not _DAY_RE.match(cursor):
        return DiaDWalkStepDto(
            available=False,
            t0=t0,
            cursor=cursor,
            notes=["invalid_day"],
        )
    scope = await resolve_account_scope_or_default(request, account_id)
    if scope is None:
        return DiaDWalkStepDto(
            available=False,
            t0=t0,
            cursor=cursor,
            notes=["no_account_scope"],
        )

    end = (
        to_day
        if to_day and _DAY_RE.match(to_day)
        else max(cursor, datetime.now(UTC).date().isoformat())
    )
    notes: list[str] = []
    bars: dict[str, list[OhlcvBar]] = {}
    fills: list[dict[str, Any]] = []
    watch: list[str] = []

    factory = get_session_factory(request)
    try:
        async with factory() as session:
            watch = await _resolve_watch(
                session, account_id=scope, symbols=_parse_symbols(symbols)
            )
            if not watch:
                notes.append("watch_vacio")
            if watch:
                bars = await _read_bars(session, watch, from_day=t0, to_day=end)
            fills = await _read_fills(
                session, account_id=scope, from_day=t0, to_day=end
            )
    except Exception as exc:  # noqa: BLE001
        notes.append(f"durable_read_failed:{type(exc).__name__}")

    trading = _trading_days_from_bars(bars)
    planned = _read_planned_artifact(cursor, scope)
    step = build_walk_step(
        t0=t0,
        cursor=cursor,
        to_day=end,
        trading_days=trading or None,
        watch=watch,
        bars_by_symbol=bars,
        planned_artifact=planned,
        fills=fills,
        notes=notes,
    )
    return DiaDWalkStepDto(**step)

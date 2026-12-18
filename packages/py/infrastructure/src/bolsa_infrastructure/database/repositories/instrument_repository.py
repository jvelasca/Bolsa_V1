from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bolsa_domain.entities.instrument import Instrument
from bolsa_domain.repositories.instrument_repository import (
    InstrumentTradeContext,
    InstrumentWithMeta,
    SyncLogDetail,
    SyncLogSnapshot,
)
from bolsa_domain.value_objects.timeframe import TimeFrame
from bolsa_infrastructure.database.models import DataSyncLogRow, InstrumentRow, OhlcvBarRow
from bolsa_infrastructure.instrument_search import normalize_isin
from bolsa_market.instrument_fundamentals import parse_fundamentals_from_profile_snapshot
from bolsa_market.list_freshness import resolve_list_freshness
from bolsa_market.market_calendar import (
    CalendarError,
    MarketCalendarManifest,
    canonical_calendar_venue,
)


def _finite_float(value: Any) -> float | None:
    """Float finito o ``None`` (no numérico/NaN/inf ⇒ ausente, nunca 0 inventado)."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def index_trade_contexts(
    rows: Any,
) -> dict[str, InstrumentTradeContext]:
    """Indexa ``(id, symbol, sector, profile_snapshot)`` por id y por símbolo seguro.

    El ticker **no** es único en el catálogo (``SAN`` = ``SAN.PA`` Sanofi y
    ``SAN.MC`` Banco Santander; ``BBVA`` duplicado igual). Reglas:

    * el ``id`` siempre indexa su propia fila (nunca se pisa);
    * el ``symbol`` solo se publica si resuelve a UNA sola fila y no colisiona con
      un ``id`` del mismo mapa;
    * símbolo ambiguo ⇒ se omite (el llamante lo trata como desconocido ⇒ el gate
      no mide y no autoriza, en vez de medir el sector/ADV de otro valor).
    """
    contexts: dict[str, InstrumentTradeContext] = {}
    by_symbol: dict[str, list[InstrumentTradeContext]] = {}
    for instrument_id, symbol, sector, profile_snapshot in rows:
        fundamentals = parse_fundamentals_from_profile_snapshot(profile_snapshot)
        adv_usd: float | None = None
        observed_at: str | None = None
        if isinstance(fundamentals, dict):
            adv_usd = _finite_float(fundamentals.get("advUsd"))
            fetched_at = fundamentals.get("fetchedAt")
            observed_at = fetched_at if isinstance(fetched_at, str) else None
        context = InstrumentTradeContext(
            sector=sector if isinstance(sector, str) and sector.strip() else None,
            adv_usd=adv_usd,
            observed_at=observed_at,
        )
        if isinstance(instrument_id, str) and instrument_id.strip():
            contexts[instrument_id] = context
        if isinstance(symbol, str) and symbol.strip():
            by_symbol.setdefault(symbol.strip(), []).append(context)
    for symbol, bucket in by_symbol.items():
        if symbol in contexts or len(bucket) != 1:
            continue
        contexts[symbol] = bucket[0]
    return contexts


class SqlAlchemyInstrumentRepository:
    def __init__(
        self,
        session: AsyncSession,
        *,
        calendar_manifest_resolver: Callable[[str], MarketCalendarManifest] | None = None,
        allow_legacy_calendar: bool = False,
    ) -> None:
        self._session = session
        self._calendar_manifest_resolver = calendar_manifest_resolver
        # Solo tests/compatibilidad; producción inyecta resolver de manifiestos.
        self._allow_legacy_calendar = allow_legacy_calendar

    @property
    def session(self) -> AsyncSession:
        return self._session

    async def list_with_meta(
        self,
        *,
        exchange: str | None = None,
        active_only: bool = True,
    ) -> list[InstrumentWithMeta]:
        stmt = select(InstrumentRow).order_by(InstrumentRow.symbol.asc())
        if exchange:
            stmt = stmt.where(InstrumentRow.exchange == exchange)
        if active_only:
            stmt = stmt.where(InstrumentRow.is_active.is_(True))

        result = await self._session.execute(stmt)
        instruments = list(result.scalars().all())
        return await self._rows_to_with_meta(instruments)

    async def search_catalog(self, query: str, *, limit: int = 12) -> list[InstrumentWithMeta]:
        normalized = query.strip()
        if not normalized:
            return []

        pattern = f"%{normalized}%"
        isin_query = normalize_isin(normalized)
        filters = [
            InstrumentRow.symbol.ilike(pattern),
            InstrumentRow.name.ilike(pattern),
            InstrumentRow.yahoo_symbol.ilike(pattern),
        ]
        if isin_query:
            filters.append(InstrumentRow.isin.ilike(f"%{isin_query}%"))

        stmt = (
            select(InstrumentRow)
            .where(
                InstrumentRow.is_active.is_(True),
                or_(*filters),
            )
            .order_by(InstrumentRow.symbol.asc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        instruments = list(result.scalars().all())
        return await self._rows_to_with_meta(instruments)

    async def _rows_to_with_meta(self, instruments: list[InstrumentRow]) -> list[InstrumentWithMeta]:
        """Hydrate meta with a few batched queries (not 4×N)."""
        if not instruments:
            return []

        ids = [row.id for row in instruments]
        bar_counts = await self._batch_daily_bar_counts(ids)
        last_bar_dates = await self._batch_latest_daily_bar_dates(ids)
        last_syncs = await self._batch_latest_syncs(ids)
        price_changes = await self._batch_price_changes(ids)

        items: list[InstrumentWithMeta] = []
        manifests_by_exchange: dict[str, MarketCalendarManifest | None] = {}
        for instrument in instruments:
            bar_count = bar_counts.get(instrument.id, 0)
            last_sync = last_syncs.get(instrument.id)
            last_close, change_pct = price_changes.get(instrument.id, (None, None))
            last_bar_date = last_bar_dates.get(instrument.id)
            try:
                calendar_venue: str | None = canonical_calendar_venue(
                    instrument.exchange,
                    yahoo_symbol=instrument.yahoo_symbol,
                    symbol=instrument.symbol,
                    country=instrument.country,
                )
            except CalendarError:
                calendar_venue = None
            cache_key = calendar_venue or f"unresolved::{instrument.exchange}::{instrument.symbol}"
            if cache_key not in manifests_by_exchange:
                try:
                    manifests_by_exchange[cache_key] = (
                        self._calendar_manifest_resolver(calendar_venue)
                        if self._calendar_manifest_resolver is not None
                        and calendar_venue is not None
                        else None
                    )
                except CalendarError:
                    # Lectura de visualización: sin calendario no se rompe la lista;
                    # se degrada la frescura a unknown (o a legacy si hay opt-in).
                    manifests_by_exchange[cache_key] = None
            manifest = manifests_by_exchange[cache_key]
            try:
                freshness, expected = resolve_list_freshness(
                    bar_count=bar_count,
                    last_bar_date=last_bar_date,
                    last_sync_status=last_sync.status if last_sync else None,
                    exchange=calendar_venue or instrument.exchange,
                    country=instrument.country,
                    manifest=manifest,
                    allow_legacy=self._allow_legacy_calendar,
                )
            except CalendarError:
                freshness, expected = "unknown", None
            items.append(
                InstrumentWithMeta(
                    id=instrument.id,
                    symbol=instrument.symbol,
                    yahoo_symbol=instrument.yahoo_symbol,
                    name=instrument.name,
                    exchange=instrument.exchange,
                    country=instrument.country,
                    currency=instrument.currency,
                    sector=instrument.sector,
                    isin=instrument.isin,
                    is_active=instrument.is_active,
                    bar_count=bar_count,
                    last_sync=last_sync,
                    last_close=last_close,
                    change_pct=change_pct,
                    last_bar_date=last_bar_date,
                    freshness_status=freshness,
                    expected_last_bar_date=expected,
                )
            )
        return items

    async def _row_to_with_meta(self, instrument: InstrumentRow) -> InstrumentWithMeta:
        items = await self._rows_to_with_meta([instrument])
        return items[0]

    async def get_with_meta_by_id(self, instrument_id: str) -> InstrumentWithMeta | None:
        stmt = select(InstrumentRow).where(InstrumentRow.id == instrument_id)
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return await self._row_to_with_meta(row)

    async def get_by_yahoo_symbol(self, yahoo_symbol: str) -> Instrument | None:
        stmt = select(InstrumentRow).where(
            InstrumentRow.yahoo_symbol == yahoo_symbol,
            InstrumentRow.is_active.is_(True),
        )
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return Instrument(
            id=row.id,
            symbol=row.symbol,
            yahoo_symbol=row.yahoo_symbol,
            name=row.name,
            exchange=row.exchange,
            country=row.country,
            currency=row.currency,
            sector=row.sector,
            isin=row.isin,
            is_active=row.is_active,
        )

    async def get_ids_by_symbols_or_yahoo(self, tokens: list[str]) -> dict[str, str]:
        """Mapa token (símbolo o yahoo_symbol, case-insensitive) → instrument_id.

        Solo activos. Las claves devueltas están normalizadas a MAYÚSCULAS; si un
        ticker coincide con varias filas (p. ej. ``SAN``), el orden es determinista
        por ``id`` y el llamador debe seguir validando pertenencia a ESTUDIO.
        """
        normalized: list[str] = []
        seen: set[str] = set()
        for raw in tokens:
            token = str(raw or "").strip().upper()
            if not token or token in seen:
                continue
            seen.add(token)
            normalized.append(token)
        if not normalized:
            return {}
        stmt = (
            select(
                InstrumentRow.symbol,
                InstrumentRow.yahoo_symbol,
                InstrumentRow.id,
            )
            .where(
                InstrumentRow.is_active.is_(True),
                or_(
                    func.upper(InstrumentRow.symbol).in_(normalized),
                    func.upper(InstrumentRow.yahoo_symbol).in_(normalized),
                ),
            )
            .order_by(InstrumentRow.id.asc())
        )
        result = await self._session.execute(stmt)
        mapping: dict[str, str] = {}
        for symbol, yahoo_symbol, instrument_id in result.all():
            for candidate in (symbol, yahoo_symbol):
                key = str(candidate or "").strip().upper()
                if key:
                    mapping.setdefault(key, str(instrument_id))
        return mapping

    async def get_ids_by_yahoo_symbols(self, yahoo_symbols: list[str]) -> dict[str, str]:
        """Mapa yahoo_symbol (tal cual) → instrument_id para activos encontrados."""
        ordered: list[str] = []
        seen: set[str] = set()
        for sym in yahoo_symbols:
            s = (sym or "").strip()
            if not s or s in seen:
                continue
            seen.add(s)
            ordered.append(s)
        if not ordered:
            return {}
        stmt = select(InstrumentRow.yahoo_symbol, InstrumentRow.id).where(
            InstrumentRow.yahoo_symbol.in_(ordered),
            InstrumentRow.is_active.is_(True),
        )
        result = await self._session.execute(stmt)
        return {str(yahoo): str(iid) for yahoo, iid in result.all()}

    async def update_isin(self, instrument_id: str, isin: str | None) -> None:
        stmt = select(InstrumentRow).where(InstrumentRow.id == instrument_id)
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            return
        row.isin = isin
        row.updated_at = datetime.now(UTC)
        await self._session.flush()

    async def update_profile_snapshot(self, instrument_id: str, snapshot: dict[str, Any]) -> None:
        stmt = select(InstrumentRow).where(InstrumentRow.id == instrument_id)
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            return
        row.profile_snapshot = snapshot
        row.updated_at = datetime.now(UTC)
        await self._session.flush()

    async def get_profile_snapshot(self, instrument_id: str) -> dict[str, Any] | None:
        stmt = select(InstrumentRow.profile_snapshot).where(InstrumentRow.id == instrument_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_fundamentals(self, instrument_id: str) -> dict[str, Any] | None:
        snapshot = await self.get_profile_snapshot(instrument_id)
        return parse_fundamentals_from_profile_snapshot(snapshot)

    async def list_trade_context_by_ids(
        self, instrument_ids: list[str]
    ) -> dict[str, InstrumentTradeContext]:
        """Sector + ADV + instante de observación por instrumento (UNA query).

        V2.40.1: el tick del AUTO necesita resolver los gates de cartera (sector y
        liquidez) sin hacer N lecturas ni inventar valores. Se acepta indistintamente el
        ``id`` y el ``symbol`` del instrumento (el worker del AUTO se keya por símbolo) y
        el mapa resultante responde por AMBAS claves apuntando al mismo contexto.

        Sin fila ⇒ el instrumento no aparece en el mapa (el llamante lo trata como
        desconocido). Se devuelve ``None``/``None`` cuando el catálogo no tiene el dato,
        nunca un valor por defecto: la decisión de asumir o vetar es del motor.

        V2.x (auditoría cartera simulada): el ticker NO es único en el catálogo
        (``SAN`` = ``SAN.PA`` Sanofi **y** ``SAN.MC`` Banco Santander; ``BBVA``
        duplicado igual). Antes, la clave por símbolo se sobrescribía con la última
        fila leída, así que el gate medía sector/ADV de OTRO valor y el mapa devolvía
        un contexto ajeno al ``instrument_id`` pedido. Ahora: ``id`` siempre gana y el
        símbolo solo se publica cuando resuelve a UNA sola fila; si es ambiguo se omite
        (el llamante lo trata como desconocido ⇒ fail-closed, no adivina).
        """
        wanted = [str(x).strip() for x in instrument_ids if str(x).strip()]
        if not wanted:
            return {}
        stmt = select(
            InstrumentRow.id,
            InstrumentRow.symbol,
            InstrumentRow.sector,
            InstrumentRow.profile_snapshot,
        ).where(or_(InstrumentRow.id.in_(wanted), InstrumentRow.symbol.in_(wanted)))
        result = await self._session.execute(stmt)
        return index_trade_contexts(result.all())

    async def update_sector(self, instrument_id: str, sector: str | None) -> None:
        if not sector:
            return
        stmt = select(InstrumentRow).where(InstrumentRow.id == instrument_id)
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None or row.sector:
            return
        row.sector = sector
        row.updated_at = datetime.now(UTC)
        await self._session.flush()

    async def update_last_xtb_validation(self, instrument_id: str, payload: dict[str, Any]) -> None:
        stmt = select(InstrumentRow).where(InstrumentRow.id == instrument_id)
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            return
        row.last_xtb_validation = payload
        row.updated_at = datetime.now(UTC)
        await self._session.flush()

    async def get_last_xtb_validation(self, instrument_id: str) -> dict[str, Any] | None:
        stmt = select(InstrumentRow.last_xtb_validation).where(InstrumentRow.id == instrument_id)
        result = await self._session.execute(stmt)
        value = result.scalar_one_or_none()
        return value if isinstance(value, dict) else None

    async def get_quotes_by_ids(self, instrument_ids: list[str]) -> list[InstrumentWithMeta]:
        """Preserve input order; one batched meta hydrate for the set."""
        ordered: list[str] = []
        seen: set[str] = set()
        for instrument_id in instrument_ids:
            if not instrument_id or instrument_id in seen:
                continue
            seen.add(instrument_id)
            ordered.append(instrument_id)
        if not ordered:
            return []

        stmt = select(InstrumentRow).where(InstrumentRow.id.in_(ordered))
        result = await self._session.execute(stmt)
        rows = list(result.scalars().all())
        by_id = {row.id: row for row in rows}
        # Keep caller order
        ordered_rows = [by_id[iid] for iid in ordered if iid in by_id]
        return await self._rows_to_with_meta(ordered_rows)

    async def create(self, instrument: Instrument) -> Instrument:
        now = datetime.now(UTC)
        row = InstrumentRow(
            id=instrument.id,
            symbol=instrument.symbol,
            yahoo_symbol=instrument.yahoo_symbol,
            name=instrument.name,
            exchange=instrument.exchange,
            country=instrument.country,
            currency=instrument.currency,
            sector=instrument.sector,
            isin=instrument.isin,
            type="stock",
            is_active=instrument.is_active,
            created_at=now,
            updated_at=now,
        )
        self._session.add(row)
        await self._session.flush()
        return instrument

    async def get_by_id(self, instrument_id: str) -> Instrument | None:
        stmt = select(InstrumentRow).where(InstrumentRow.id == instrument_id)
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return Instrument(
            id=row.id,
            symbol=row.symbol,
            yahoo_symbol=row.yahoo_symbol,
            name=row.name,
            exchange=row.exchange,
            country=row.country,
            currency=row.currency,
            sector=row.sector,
            isin=row.isin,
            is_active=row.is_active,
        )

    async def list_existing_ids(self, instrument_ids: list[str]) -> set[str]:
        """Devuelve el subconjunto de ids que realmente existen en el catálogo.

        Permite que servicios que hacen writes con FK (p.ej. instrument_daily_opinions)
        descarten ids huérfanos/inválidos de una sola llamada en lugar de 500 por
        violación de integridad referencial.
        """
        ids = [i for i in dict.fromkeys(instrument_ids) if i]
        if not ids:
            return set()
        stmt = select(InstrumentRow.id).where(InstrumentRow.id.in_(ids))
        rows = (await self._session.execute(stmt)).scalars().all()
        return {str(r) for r in rows}

    async def get_last_sync_detail(self, instrument_id: str) -> SyncLogDetail | None:
        stmt = (
            select(DataSyncLogRow)
            .where(DataSyncLogRow.instrument_id == instrument_id)
            .order_by(DataSyncLogRow.synced_at.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return SyncLogDetail(
            status=row.status,
            synced_at=row.synced_at.isoformat(),
            bars_added=row.bars_added,
            error=row.error,
        )

    async def _batch_daily_bar_counts(self, instrument_ids: list[str]) -> dict[str, int]:
        stmt = (
            select(OhlcvBarRow.instrument_id, func.count())
            .where(
                OhlcvBarRow.instrument_id.in_(instrument_ids),
                OhlcvBarRow.timeframe == TimeFrame.D1,
            )
            .group_by(OhlcvBarRow.instrument_id)
        )
        result = await self._session.execute(stmt)
        return {str(iid): int(count) for iid, count in result.all()}

    async def _batch_latest_daily_bar_dates(self, instrument_ids: list[str]) -> dict[str, str]:
        stmt = (
            select(OhlcvBarRow.instrument_id, func.max(OhlcvBarRow.timestamp))
            .where(
                OhlcvBarRow.instrument_id.in_(instrument_ids),
                OhlcvBarRow.timeframe == TimeFrame.D1,
            )
            .group_by(OhlcvBarRow.instrument_id)
        )
        result = await self._session.execute(stmt)
        out: dict[str, str] = {}
        for iid, value in result.all():
            if value is None:
                continue
            out[str(iid)] = value.date().isoformat() if hasattr(value, "date") else str(value)[:10]
        return out

    async def _batch_latest_syncs(self, instrument_ids: list[str]) -> dict[str, SyncLogSnapshot]:
        # DISTINCT ON (Postgres) — latest sync per instrument.
        stmt = (
            select(DataSyncLogRow)
            .where(DataSyncLogRow.instrument_id.in_(instrument_ids))
            .distinct(DataSyncLogRow.instrument_id)
            .order_by(DataSyncLogRow.instrument_id, DataSyncLogRow.synced_at.desc())
        )
        result = await self._session.execute(stmt)
        out: dict[str, SyncLogSnapshot] = {}
        for row in result.scalars().all():
            out[row.instrument_id] = SyncLogSnapshot(
                status=row.status,
                synced_at=row.synced_at.isoformat(),
                error=row.error,
            )
        return out

    async def _batch_price_changes(
        self, instrument_ids: list[str]
    ) -> dict[str, tuple[float | None, float | None]]:
        rn = (
            func.row_number()
            .over(
                partition_by=OhlcvBarRow.instrument_id,
                order_by=OhlcvBarRow.timestamp.desc(),
            )
            .label("rn")
        )
        ranked = (
            select(
                OhlcvBarRow.instrument_id.label("instrument_id"),
                OhlcvBarRow.close.label("close"),
                rn,
            )
            .where(
                OhlcvBarRow.instrument_id.in_(instrument_ids),
                OhlcvBarRow.timeframe == TimeFrame.D1,
            )
            .subquery()
        )
        stmt = (
            select(ranked.c.instrument_id, ranked.c.close, ranked.c.rn)
            .where(ranked.c.rn <= 2)
            .order_by(ranked.c.instrument_id, ranked.c.rn)
        )
        result = await self._session.execute(stmt)
        closes_by_id: dict[str, list[float]] = {}
        for iid, close, _rn in result.all():
            key = str(iid)
            value = float(close) if isinstance(close, (int, float, Decimal)) else float(close)
            closes_by_id.setdefault(key, []).append(value)

        out: dict[str, tuple[float | None, float | None]] = {}
        for iid, closes in closes_by_id.items():
            if not closes:
                out[iid] = (None, None)
                continue
            last_close = closes[0]
            if len(closes) < 2 or closes[1] == 0:
                out[iid] = (last_close, None)
            else:
                out[iid] = (last_close, ((last_close - closes[1]) / closes[1]) * 100)
        return out

    async def _count_daily_bars(self, instrument_id: str) -> int:
        counts = await self._batch_daily_bar_counts([instrument_id])
        return counts.get(instrument_id, 0)

    async def _latest_daily_bar_date(self, instrument_id: str) -> str | None:
        dates = await self._batch_latest_daily_bar_dates([instrument_id])
        return dates.get(instrument_id)

    async def _latest_sync(self, instrument_id: str) -> SyncLogSnapshot | None:
        syncs = await self._batch_latest_syncs([instrument_id])
        return syncs.get(instrument_id)

    async def _price_change(self, instrument_id: str) -> tuple[float | None, float | None]:
        changes = await self._batch_price_changes([instrument_id])
        return changes.get(instrument_id, (None, None))

    async def get_latest_close(self, instrument_id: str) -> float | None:
        close, _ = await self._price_change(instrument_id)
        return close

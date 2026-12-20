"""P14 — Refresh de fundamentales Yahoo antes de scans con gate fundamental."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from bolsa_analytics.signals.fundamental_gate import fundamentals_need_refresh
from bolsa_domain.repositories.instrument_repository import InstrumentRepository
from bolsa_infrastructure.database.repositories.instrument_repository import (
    SqlAlchemyInstrumentRepository,
)
from bolsa_infrastructure.database.repositories.instrument_sector_observation_repository import (
    InstrumentSectorObservationInsert,
    SqlAlchemyInstrumentSectorObservationRepository,
)
from bolsa_market.fundamentals_as_of import (
    merge_statement_packs,
    parse_statement_pack,
)
from bolsa_market.instrument_fundamentals import parse_fundamentals_from_profile_snapshot
from bolsa_market.instrument_profile import build_profile_snapshot
from bolsa_market.yahoo_client import get_yahoo_finance_client

logger = logging.getLogger("bolsa_application.refresh_instrument_fundamentals")

SECTOR_OBSERVATION_SOURCE = "yahoo_quote_summary"
SECTOR_OBSERVATION_SOURCE_VERSION = "yahoo_quote_summary_v10"
_SECTOR_REFERENCE_URL = (
    "https://query2.finance.yahoo.com/v10/finance/quoteSummary/{symbol}"
    "?modules=summaryProfile#summaryProfile.sector"
)


def build_sector_observation_capture(
    *,
    instrument_id: str,
    sector: str,
    yahoo_symbol: str,
    retrieved_at: datetime,
) -> InstrumentSectorObservationInsert | None:
    """Construye la observación PIT de una captura live de Yahoo.

    ``as_of`` es la fecha UTC de captura: ``quoteSummary`` no expone una fecha de
    efectividad del sector y nunca se retrofecha. Sin sector/símbolo/instrumento
    no se inventa observación (devuelve ``None``).
    """
    canonical = str(instrument_id or "").strip()
    clean_sector = str(sector or "").strip()
    symbol = str(yahoo_symbol or "").strip()
    if not canonical or not clean_sector or not symbol:
        return None
    moment = (
        retrieved_at.astimezone(UTC)
        if retrieved_at.tzinfo is not None
        else retrieved_at.replace(tzinfo=UTC)
    )
    return InstrumentSectorObservationInsert(
        instrument_id=canonical,
        as_of=moment.date().isoformat(),
        sector=clean_sector,
        source=SECTOR_OBSERVATION_SOURCE,
        source_reference=_SECTOR_REFERENCE_URL.format(symbol=symbol),
        source_version=SECTOR_OBSERVATION_SOURCE_VERSION,
        retrieved_at=moment.isoformat(),
    )


@dataclass(frozen=True, slots=True)
class FundamentalsRefreshResult:
    """Resultado de Fundamentals Refresh."""

    refreshed_count: int
    skipped_count: int
    failed_count: int
    sector_observations: dict[str, int] = field(default_factory=dict)


class RefreshInstrumentFundamentals:
    """Descarga quoteSummary Yahoo y persiste profile_snapshot.fundamentals."""

    def __init__(
        self,
        instrument_repository: InstrumentRepository,
        *,
        sector_observations: SqlAlchemyInstrumentSectorObservationRepository | None = None,
    ) -> None:
        self._instruments = instrument_repository
        self._sector_observations = sector_observations
        self._sector_counts: dict[str, int] = {
            "inserted": 0,
            "duplicate": 0,
            "conflict": 0,
            "failed": 0,
        }

    @property
    def sector_observation_counts(self) -> dict[str, int]:
        """Contadores estructurados de capturas sectoriales de este refrescador."""
        return dict(self._sector_counts)

    async def _record_sector_capture(
        self,
        *,
        instrument_id: str,
        sector: str,
        yahoo_symbol: str,
        retrieved_at: datetime,
    ) -> None:
        capture = build_sector_observation_capture(
            instrument_id=instrument_id,
            sector=sector,
            yahoo_symbol=yahoo_symbol,
            retrieved_at=retrieved_at,
        )
        if capture is None:
            return
        observations = self._sector_observations
        if observations is None:
            if not isinstance(self._instruments, SqlAlchemyInstrumentRepository):
                return
            observations = SqlAlchemyInstrumentSectorObservationRepository(
                self._instruments.session
            )
        try:
            outcome = await observations.record_observation(capture)
        except Exception:
            self._sector_counts["failed"] += 1
            logger.error(
                "sector_observation_capture_failed instrument=%s as_of=%s sector=%s",
                capture.instrument_id,
                capture.as_of,
                capture.sector,
                exc_info=True,
            )
            raise
        if outcome in self._sector_counts:
            self._sector_counts[outcome] += 1
        if outcome == "conflict":
            logger.warning(
                "sector_observation_conflict instrument=%s as_of=%s sector=%s",
                capture.instrument_id,
                capture.as_of,
                capture.sector,
            )
        else:
            logger.info(
                "sector_observation_%s instrument=%s as_of=%s sector=%s",
                outcome,
                capture.instrument_id,
                capture.as_of,
                capture.sector,
            )

    async def _persist_capture_unit(
        self,
        repository: SqlAlchemyInstrumentRepository,
        *,
        canonical_id: str,
        clean_sector: str,
        snapshot: dict[str, Any],
        yahoo_symbol: str,
        retrieved_at: datetime,
    ) -> None:
        await repository.update_sector(canonical_id, clean_sector)
        await repository.update_profile_snapshot(canonical_id, snapshot)
        await self._record_sector_capture(
            instrument_id=canonical_id,
            sector=clean_sector,
            yahoo_symbol=yahoo_symbol,
            retrieved_at=retrieved_at,
        )

    async def _persist_refresh(
        self,
        repository: SqlAlchemyInstrumentRepository,
        *,
        canonical_id: str,
        clean_sector: str,
        snapshot: dict[str, Any],
        yahoo_symbol: str,
        retrieved_at: datetime,
    ) -> None:
        """Persiste catálogo + observación como una unidad atómica.

        Con sesión SQLAlchemy real se usa un savepoint: si la observación PIT falla,
        se revierten también ``update_sector`` y ``update_profile_snapshot`` (no
        quedan fundamentales actualizados sin su observación) y la excepción se
        propaga. Sin sector no hay observación que capturar y solo se actualiza el
        snapshot.
        """
        if not clean_sector:
            await repository.update_profile_snapshot(canonical_id, snapshot)
            return
        session = getattr(repository, "session", None)
        begin_nested = getattr(session, "begin_nested", None)
        if callable(begin_nested):
            async with begin_nested():
                await self._persist_capture_unit(
                    repository,
                    canonical_id=canonical_id,
                    clean_sector=clean_sector,
                    snapshot=snapshot,
                    yahoo_symbol=yahoo_symbol,
                    retrieved_at=retrieved_at,
                )
            return
        await self._persist_capture_unit(
            repository,
            canonical_id=canonical_id,
            clean_sector=clean_sector,
            snapshot=snapshot,
            yahoo_symbol=yahoo_symbol,
            retrieved_at=retrieved_at,
        )

    async def execute(self, instrument_id: str) -> dict[str, Any] | None:
        if not isinstance(self._instruments, SqlAlchemyInstrumentRepository):
            return await self._instruments.get_fundamentals(instrument_id)

        instrument = await self._instruments.get_by_id(instrument_id)
        if instrument is None:
            return None
        canonical_id = str(getattr(instrument, "id", "") or instrument_id).strip() or instrument_id

        try:
            client = get_yahoo_finance_client()
            modules = await client.fetch_quote_summary(instrument.yahoo_symbol)
            if not modules:
                return await self._instruments.get_fundamentals(canonical_id)
            retrieved_at = datetime.now(UTC)

            profile = modules.get("summaryProfile") or {}
            sector = profile.get("sector")
            clean_sector = sector.strip() if isinstance(sector, str) else ""
            dividend_history = await client.fetch_dividend_history(instrument.yahoo_symbol)
            previous_snapshot: dict[str, Any] | None = None
            getter = getattr(self._instruments, "get_profile_snapshot", None)
            if callable(getter):
                try:
                    previous_snapshot = await getter(canonical_id)
                except Exception:  # noqa: BLE001 — sin snapshot previo aún se captura
                    logger.warning(
                        "refresh_instrument_fundamentals: snapshot previo ilegible %s",
                        canonical_id,
                        exc_info=True,
                    )
                    previous_snapshot = None
            snapshot = build_profile_snapshot(
                yahoo_modules=modules,
                dividend_history=dividend_history,
                captured_at=retrieved_at,
            )
            previous_pack = (
                parse_statement_pack(previous_snapshot)
                if isinstance(previous_snapshot, dict)
                else None
            )
            merged_pack = merge_statement_packs(
                previous_pack,
                snapshot.get("statementPack")
                if isinstance(snapshot.get("statementPack"), dict)
                else None,
            )
            if merged_pack is not None:
                snapshot["statementPack"] = merged_pack
            fundamentals = parse_fundamentals_from_profile_snapshot(snapshot)
        except Exception:  # noqa: BLE001 - fallback al snapshot previo; se registra en DEBUG
            logger.debug("refresh_instrument_fundamentals: fallo Yahoo, se usa caché", exc_info=True)
            return await self._instruments.get_fundamentals(canonical_id)

        # Fail-closed: un fallo al registrar la observación PIT no se oculta tras la
        # caché; se propaga y el savepoint revierte catálogo + observación juntos.
        await self._persist_refresh(
            self._instruments,
            canonical_id=canonical_id,
            clean_sector=clean_sector,
            snapshot=snapshot,
            yahoo_symbol=instrument.yahoo_symbol,
            retrieved_at=retrieved_at,
        )
        return fundamentals


class RefreshFundamentalsBatch:
    """Refresh concurrente (throttled) para universo de scan."""

    def __init__(
        self,
        instrument_repository: InstrumentRepository,
        *,
        concurrency: int = 4,
    ) -> None:
        self._instruments = instrument_repository
        self._concurrency = max(1, concurrency)

    async def execute(
        self,
        instrument_ids: list[str],
        *,
        max_age_days: int = 30,
        only_stale: bool = True,
    ) -> FundamentalsRefreshResult:
        unique_ids = list(dict.fromkeys(instrument_ids))
        if not unique_ids:
            return FundamentalsRefreshResult(0, 0, 0)

        if not isinstance(self._instruments, SqlAlchemyInstrumentRepository):
            return FundamentalsRefreshResult(0, len(unique_ids), 0)

        to_refresh: list[str] = []
        skipped = 0
        for instrument_id in unique_ids:
            if only_stale:
                current = await self._instruments.get_fundamentals(instrument_id)
                if not fundamentals_need_refresh(current, max_age_days):
                    skipped += 1
                    continue
            to_refresh.append(instrument_id)

        if not to_refresh:
            return FundamentalsRefreshResult(0, skipped, 0)

        semaphore = asyncio.Semaphore(self._concurrency)
        # ``SqlAlchemyInstrumentRepository`` comparte una única ``AsyncSession``: no es
        # seguro usar la misma sesión desde varias tareas concurrentes. Con sesión
        # compartida se serializa la unidad de trabajo por instrumento; cada captura va
        # en su propio savepoint (ver ``RefreshInstrumentFundamentals._persist_refresh``).
        shared_session = getattr(self._instruments, "session", None)
        session_lock = asyncio.Lock() if shared_session is not None else None
        refreshed = 0
        failed = 0
        sector_totals = {
            "inserted": 0,
            "duplicate": 0,
            "conflict": 0,
            "failed": 0,
        }

        async def refresh_body(instrument_id: str) -> None:
            nonlocal refreshed, failed
            before = await self._instruments.get_fundamentals(instrument_id)
            refresher = RefreshInstrumentFundamentals(self._instruments)
            try:
                after = await refresher.execute(instrument_id)
            except Exception:  # noqa: BLE001 — un instrumento no tumba el lote
                logger.error(
                    "fundamentals_refresh_failed instrument=%s",
                    instrument_id,
                    exc_info=True,
                )
                # El savepoint revirtió catálogo + observación de esta unidad: se
                # contabiliza el fallo y nunca se cuenta como insertada lo revertido.
                for key, value in refresher.sector_observation_counts.items():
                    sector_totals[key] += value
                failed += 1
                return
            for key, value in refresher.sector_observation_counts.items():
                sector_totals[key] += value
            if after is not None and (
                before is None
                or after.get("fetchedAt") != before.get("fetchedAt")
                or not fundamentals_need_refresh(after, max_age_days)
            ):
                refreshed += 1
            else:
                failed += 1

        async def refresh_one(instrument_id: str) -> None:
            async with semaphore:
                if session_lock is not None:
                    async with session_lock:
                        await refresh_body(instrument_id)
                else:
                    await refresh_body(instrument_id)

        await asyncio.gather(*(refresh_one(instrument_id) for instrument_id in to_refresh))
        return FundamentalsRefreshResult(refreshed, skipped, failed, sector_totals)

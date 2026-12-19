from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from bolsa_market.ingest import OhlcvBarIngest

from bolsa_application.sync_instrument import (
    BackfillInstrumentDailyBars,
    resolve_sync_date_range,
)


def test_resolve_sync_date_range_full_history_without_bars() -> None:
    to_date = date(2026, 6, 24)
    from_date, _, incremental = resolve_sync_date_range(
        to_date=to_date,
        years_back=5,
        latest_bar_date=None,
    )
    assert incremental is False
    assert from_date == date(2021, 6, 24)


def test_resolve_sync_date_range_incremental_with_overlap() -> None:
    to_date = date(2026, 6, 24)
    from_date, _, incremental = resolve_sync_date_range(
        to_date=to_date,
        years_back=5,
        latest_bar_date="2026-06-20",
        overlap_days=7,
    )
    assert incremental is True
    assert from_date == date(2026, 6, 13)


class _FakeInstrumentRepo:
    def __init__(self, instrument: Any | None) -> None:
        self._instrument = instrument

    async def get_by_id(self, _instrument_id: str) -> Any | None:
        return self._instrument


class _FakeOhlcvRepo:
    def __init__(self) -> None:
        self.upserts: list[tuple[str, list[Any]]] = []

    async def upsert_daily_bars(self, instrument_id: str, bars: list[Any]) -> int:
        self.upserts.append((instrument_id, list(bars)))
        return len(bars)


class _FakeYahoo:
    def __init__(
        self,
        bars: list[OhlcvBarIngest] | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self._bars = list(bars or [])
        self._error = error
        self.calls: list[tuple[str, date, date]] = []

    async def fetch_daily_bars(
        self, yahoo_symbol: str, from_date: date, to_date: date
    ) -> list[OhlcvBarIngest]:
        self.calls.append((yahoo_symbol, from_date, to_date))
        if self._error is not None:
            raise self._error
        return list(self._bars)


def _ingest_bar(day: date, close: str = "10") -> OhlcvBarIngest:
    value = Decimal(close)
    return OhlcvBarIngest(
        timestamp=day,
        open=value,
        high=value,
        low=value,
        close=value,
        volume=100,
    )


@pytest.mark.asyncio
async def test_backfill_fetches_exact_range_and_upserts_without_metadata() -> None:
    yahoo = _FakeYahoo([_ingest_bar(date(2026, 1, 5)), _ingest_bar(date(2026, 1, 6), "11")])
    ohlcv = _FakeOhlcvRepo()
    use_case = BackfillInstrumentDailyBars(
        _FakeInstrumentRepo(SimpleNamespace(yahoo_symbol="SAN.MC")),  # type: ignore[arg-type]
        ohlcv,  # type: ignore[arg-type]
        yahoo,  # type: ignore[arg-type]
    )
    result = await use_case.execute(
        "inst-1",
        from_date=date(2026, 1, 1),
        to_date=date(2026, 1, 31),
    )
    assert result is not None
    assert result.status == "success"
    assert result.bars_added == 2
    assert yahoo.calls == [("SAN.MC", date(2026, 1, 1), date(2026, 1, 31))]
    assert ohlcv.upserts and ohlcv.upserts[0][0] == "inst-1"
    written = ohlcv.upserts[0][1]
    assert [bar.timestamp for bar in written] == ["2026-01-05", "2026-01-06"]
    assert all(bar.source == "yahoo" for bar in written)


@pytest.mark.asyncio
async def test_backfill_captures_provider_failure_without_raising() -> None:
    yahoo = _FakeYahoo(error=RuntimeError("Yahoo respondió 429"))
    ohlcv = _FakeOhlcvRepo()
    use_case = BackfillInstrumentDailyBars(
        _FakeInstrumentRepo(SimpleNamespace(yahoo_symbol="SAN.MC")),  # type: ignore[arg-type]
        ohlcv,  # type: ignore[arg-type]
        yahoo,  # type: ignore[arg-type]
    )
    result = await use_case.execute(
        "inst-1",
        from_date=date(2026, 1, 1),
        to_date=date(2026, 1, 31),
    )
    assert result is not None
    assert result.status == "failed"
    assert result.bars_added == 0
    assert result.error
    assert ohlcv.upserts == []


@pytest.mark.asyncio
async def test_backfill_fails_closed_without_yahoo_symbol_and_empty_history() -> None:
    yahoo = _FakeYahoo()
    use_case = BackfillInstrumentDailyBars(
        _FakeInstrumentRepo(SimpleNamespace(yahoo_symbol="   ")),  # type: ignore[arg-type]
        _FakeOhlcvRepo(),  # type: ignore[arg-type]
        yahoo,  # type: ignore[arg-type]
    )
    missing_symbol = await use_case.execute(
        "inst-1",
        from_date=date(2026, 1, 1),
        to_date=date(2026, 1, 31),
    )
    assert missing_symbol is not None
    assert missing_symbol.status == "failed"
    assert missing_symbol.error == "yahoo_symbol_missing"
    assert yahoo.calls == []

    empty_yahoo = _FakeYahoo([])
    empty_case = BackfillInstrumentDailyBars(
        _FakeInstrumentRepo(SimpleNamespace(yahoo_symbol="SAN.MC")),  # type: ignore[arg-type]
        _FakeOhlcvRepo(),  # type: ignore[arg-type]
        empty_yahoo,  # type: ignore[arg-type]
    )
    empty = await empty_case.execute(
        "inst-1",
        from_date=date(2026, 1, 1),
        to_date=date(2026, 1, 31),
    )
    assert empty is not None
    assert empty.status == "partial"
    assert empty.bars_added == 0

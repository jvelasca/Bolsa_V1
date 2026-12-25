"""Captura continua de observaciones sectoriales PIT en el refresh de fundamentales."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_application import refresh_instrument_fundamentals as refresh_module
from bolsa_application.refresh_instrument_fundamentals import (
    SECTOR_OBSERVATION_SOURCE,
    SECTOR_OBSERVATION_SOURCE_VERSION,
    RefreshInstrumentFundamentals,
    build_sector_observation_capture,
)


def test_build_capture_uses_retrieval_date_and_verifiable_provenance() -> None:
    retrieved_at = datetime(2026, 12, 16, 22, 45, tzinfo=UTC)
    capture = build_sector_observation_capture(
        instrument_id="02f4563312794f9a813d60f1a",
        sector=" consumer cyclical ",
        yahoo_symbol="OR.MC",
        retrieved_at=retrieved_at,
    )
    assert capture is not None
    assert capture.instrument_id == "02f4563312794f9a813d60f1a"
    assert capture.as_of == "2026-12-16"
    assert capture.sector == "consumer cyclical"
    assert capture.source == SECTOR_OBSERVATION_SOURCE
    assert capture.source_version == SECTOR_OBSERVATION_SOURCE_VERSION
    assert "OR.MC" in capture.source_reference
    assert "summaryProfile" in capture.source_reference
    assert capture.retrieved_at == "2026-12-16T22:45:00+00:00"


def test_build_capture_normalizes_timezone_and_fails_closed_on_missing_data() -> None:
    from datetime import timedelta, timezone

    madrid_like = timezone(timedelta(hours=1))
    capture = build_sector_observation_capture(
        instrument_id="iid",
        sector="energy",
        yahoo_symbol="REP.MC",
        retrieved_at=datetime(2026, 12, 17, 0, 30, tzinfo=madrid_like),
    )
    assert capture is not None
    # 2026-12-17 00:30+01:00 = 2026-12-16 23:30 UTC ⇒ as_of = fecha UTC.
    assert capture.as_of == "2026-12-16"
    assert capture.retrieved_at.startswith("2026-12-16T23:30:00")

    assert (
        build_sector_observation_capture(
            instrument_id="iid",
            sector="   ",
            yahoo_symbol="OR.MC",
            retrieved_at=datetime(2026, 12, 16, tzinfo=UTC),
        )
        is None
    )
    assert (
        build_sector_observation_capture(
            instrument_id="",
            sector="energy",
            yahoo_symbol="OR.MC",
            retrieved_at=datetime(2026, 12, 16, tzinfo=UTC),
        )
        is None
    )
    assert (
        build_sector_observation_capture(
            instrument_id="iid",
            sector="energy",
            yahoo_symbol="",
            retrieved_at=datetime(2026, 12, 16, tzinfo=UTC),
        )
        is None
    )


class _FakeSectorObservations:
    def __init__(self, outcome: str = "inserted", *, fail: bool = False) -> None:
        self.outcome = outcome
        self.fail = fail
        self.records: list[Any] = []

    async def record_observation(self, row: Any) -> str:
        self.records.append(row)
        if self.fail:
            raise RuntimeError("sector_observation db down")
        return self.outcome


class _FakeInstrumentRepo:
    def __init__(
        self,
        *,
        canonical_id: str | None = None,
        symbol: str = "OR",
        yahoo_symbol: str = "OR.MC",
        sector: str | None = None,
    ) -> None:
        self.canonical_id = canonical_id
        self.symbol = symbol
        self.yahoo_symbol = yahoo_symbol
        self.sector = sector
        self.sectors: list[tuple[str, str]] = []
        self.snapshots: list[tuple[str, dict[str, Any]]] = []

    async def get_by_id(self, instrument_id: str) -> Any:
        return SimpleNamespace(
            id=self.canonical_id or instrument_id,
            symbol=self.symbol,
            yahoo_symbol=self.yahoo_symbol,
            yahooSymbol=self.yahoo_symbol,
            sector=self.sector,
        )

    async def update_sector(self, instrument_id: str, sector: str) -> None:
        self.sectors.append((instrument_id, sector))

    async def update_profile_snapshot(
        self, instrument_id: str, snapshot: dict[str, Any]
    ) -> None:
        self.snapshots.append((instrument_id, snapshot))

    async def get_fundamentals(self, instrument_id: str) -> dict[str, Any] | None:
        return {"fetchedAt": "previo"}


class _FakeYahooClient:
    def __init__(self, sector: str | None = "consumer cyclical") -> None:
        self.sector = sector

    async def fetch_quote_summary(self, yahoo_symbol: str) -> dict[str, Any]:
        profile: dict[str, Any] = {"longBusinessSummary": "Empresa de prueba"}
        if self.sector is not None:
            profile["sector"] = self.sector
        return {"summaryProfile": profile}

    async def fetch_dividend_history(self, yahoo_symbol: str) -> list[dict[str, Any]]:
        return []


async def _run_refresh(
    monkeypatch: pytest.MonkeyPatch,
    *,
    sector: str | None = "consumer cyclical",
    outcome: str = "inserted",
    fail: bool = False,
    canonical_id: str | None = None,
    symbol: str = "OR",
    yahoo_symbol: str = "OR.MC",
) -> tuple[
    dict[str, Any] | None,
    _FakeInstrumentRepo,
    _FakeSectorObservations,
    RefreshInstrumentFundamentals,
]:
    monkeypatch.setattr(
        refresh_module,
        "SqlAlchemyInstrumentRepository",
        _FakeInstrumentRepo,
    )
    instrument_repo = _FakeInstrumentRepo(
        canonical_id=canonical_id,
        symbol=symbol,
        yahoo_symbol=yahoo_symbol,
    )
    sector_repo = _FakeSectorObservations(outcome=outcome, fail=fail)
    client = _FakeYahooClient(sector=sector)
    monkeypatch.setattr(refresh_module, "get_yahoo_finance_client", lambda: client)
    refresher = RefreshInstrumentFundamentals(
        instrument_repo,  # type: ignore[arg-type]
        sector_observations=sector_repo,  # type: ignore[arg-type]
    )
    result = await refresher.execute("iid-1")
    return result, instrument_repo, sector_repo, refresher


@pytest.mark.asyncio
async def test_refresh_records_sector_observation_with_provenance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, instrument_repo, sector_repo, refresher = await _run_refresh(monkeypatch)
    assert result is not None
    assert instrument_repo.sectors == [("iid-1", "consumer cyclical")]
    assert len(instrument_repo.snapshots) == 1
    assert len(sector_repo.records) == 1
    record = sector_repo.records[0]
    assert record.instrument_id == "iid-1"
    assert record.sector == "consumer cyclical"
    assert record.source == SECTOR_OBSERVATION_SOURCE
    assert record.source_reference.endswith("summaryProfile.sector")
    assert record.source_version == SECTOR_OBSERVATION_SOURCE_VERSION
    assert record.as_of == record.retrieved_at[:10]
    assert refresher.sector_observation_counts == {
        "inserted": 1,
        "duplicate": 0,
        "conflict": 0,
        "failed": 0,
    }


@pytest.mark.asyncio
async def test_refresh_without_sector_does_not_invent_observation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, instrument_repo, sector_repo, refresher = await _run_refresh(
        monkeypatch, sector=None
    )
    assert result is not None
    assert instrument_repo.sectors == []
    assert sector_repo.records == []
    assert refresher.sector_observation_counts["inserted"] == 0


@pytest.mark.asyncio
async def test_refresh_conflict_is_not_written_and_does_not_break_refresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, instrument_repo, sector_repo, refresher = await _run_refresh(
        monkeypatch, outcome="conflict"
    )
    assert result is not None
    assert len(instrument_repo.snapshots) == 1
    assert len(sector_repo.records) == 1
    assert refresher.sector_observation_counts == {
        "inserted": 0,
        "duplicate": 0,
        "conflict": 1,
        "failed": 0,
    }


@pytest.mark.asyncio
async def test_refresh_duplicate_is_idempotent_and_counted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, instrument_repo, sector_repo, refresher = await _run_refresh(
        monkeypatch, outcome="duplicate"
    )
    assert result is not None
    assert len(instrument_repo.snapshots) == 1
    assert refresher.sector_observation_counts == {
        "inserted": 0,
        "duplicate": 1,
        "conflict": 0,
        "failed": 0,
    }


@pytest.mark.asyncio
async def test_refresh_capture_failure_propagates_instead_of_returning_cache(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with pytest.raises(RuntimeError, match="sector_observation db down"):
        await _run_refresh(monkeypatch, fail=True)
    # El fallo de captura queda trazado en ERROR (fail-closed).
    assert any(
        "sector_observation_capture_failed" in record.getMessage()
        for record in caplog.records
    )


@pytest.mark.asyncio
async def test_refresh_reports_failed_capture_counter_without_swallowing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refresher_cls = RefreshInstrumentFundamentals
    captured: dict[str, Any] = {}

    monkeypatch.setattr(
        refresh_module,
        "SqlAlchemyInstrumentRepository",
        _FakeInstrumentRepo,
    )
    instrument_repo = _FakeInstrumentRepo()
    sector_repo = _FakeSectorObservations(fail=True)
    client = _FakeYahooClient(sector="consumer cyclical")
    monkeypatch.setattr(refresh_module, "get_yahoo_finance_client", lambda: client)
    refresher = refresher_cls(
        instrument_repo,  # type: ignore[arg-type]
        sector_observations=sector_repo,  # type: ignore[arg-type]
    )
    with pytest.raises(RuntimeError):
        await refresher.execute("iid-1")
    captured["counts"] = refresher.sector_observation_counts
    assert captured["counts"] == {
        "inserted": 0,
        "duplicate": 0,
        "conflict": 0,
        "failed": 1,
    }


@pytest.mark.asyncio
async def test_refresh_capture_uses_canonical_instrument_id_not_ticker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, instrument_repo, sector_repo, refresher = await _run_refresh(
        monkeypatch,
        canonical_id="02f4563312794f9a813d60f1a",
        symbol="SAN",
        yahoo_symbol="SAN.MC",
    )
    assert result is not None
    record = sector_repo.records[0]
    assert record.instrument_id == "02f4563312794f9a813d60f1a"
    assert record.instrument_id != "SAN"
    assert record.instrument_id != "SAN.MC"
    assert "OR.MC" not in record.instrument_id
    assert instrument_repo.sectors == [
        ("02f4563312794f9a813d60f1a", "consumer cyclical")
    ]
    assert instrument_repo.snapshots[0][0] == "02f4563312794f9a813d60f1a"
    assert refresher.sector_observation_counts["inserted"] == 1

"""Compuerta preflight PIT Sim Walk — cobertura de sector, ADV y divisa."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from bolsa_application.dia_d_sim_pit_preflight import (
    PitPreflightInstrument,
    build_pit_preflight_report,
    gap_message,
    summarize_fa_pit,
)

_T0 = "2026-01-20"


def _bars(count: int = 20, *, end: date = date(2026, 1, 20)) -> list[dict[str, Any]]:
    start = end - timedelta(days=count - 1)
    rows: list[dict[str, Any]] = []
    for index in range(count):
        day = (start + timedelta(days=index)).isoformat()
        rows.append(
            {
                "timestamp": f"{day}T00:00:00Z",
                "open": 10.0,
                "high": 10.0,
                "low": 10.0,
                "close": 10.0,
                "volume": 100.0,
            }
        )
    return rows


def _observation(**overrides: Any) -> dict[str, Any]:
    obs: dict[str, Any] = {
        "sector": "consumer cyclical",
        "asOf": "2025-12-31",
        "source": "external_sector_history",
        "sourceReference": "export:2025:OR:row=17",
        "sourceVersion": "2025.1",
        "retrievedAt": "2026-01-02T10:00:00+00:00",
    }
    obs.update(overrides)
    return obs


def _instrument(
    *,
    key: str = "OR",
    instrument_id: str = "02f4563312794f9a813d60f1a",
    currency: str | None = "EUR",
    symbol: str = "OR",
) -> PitPreflightInstrument:
    return PitPreflightInstrument(
        key=key,
        instrument_id=instrument_id,
        symbol=symbol,
        currency=currency,
    )


def test_full_universe_passes_with_provenance_adv_and_currency() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": _bars()},
    )
    assert report["ok"] is True
    assert report["gaps"] == []
    row = report["instruments"][0]
    assert row["gaps"] == []
    assert row["instrumentId"] == "02f4563312794f9a813d60f1a"
    assert row["sector"] == "consumer cyclical"
    assert row["sectorAsOf"] == "2025-12-31"
    assert row["sectorSource"] == "external_sector_history"
    assert row["sectorReference"] == "export:2025:OR:row=17"
    assert row["barsAvailable"] == 20
    assert row["validSessions"] == 20
    assert row["liquiditySessions"] == 20
    assert row["liquidityNotional"] == 1_000.0
    assert row["liquidityCurrency"] == "EUR"
    assert row["currency"] == "EUR"


def test_missing_sector_fails() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={},
        bars_by_symbol={"OR": _bars()},
    )
    assert report["ok"] is False
    assert "sector_missing" in report["instruments"][0]["gaps"]


def test_nineteen_sessions_fails_liquidity_gate() -> None:
    bars = _bars(19, end=date(2026, 1, 19))
    bars.append(
        {
            "timestamp": "2026-01-21T00:00:00Z",
            "open": 10.0,
            "high": 10.0,
            "low": 10.0,
            "close": 10.0,
            "volume": 100.0,
        }
    )
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": bars},
    )
    assert report["ok"] is False
    row = report["instruments"][0]
    assert row["validSessions"] == 19
    assert "liquidity_missing" in row["gaps"]


def test_unknown_currency_fails() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument(currency=None)],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": _bars()},
    )
    assert report["ok"] is False
    row = report["instruments"][0]
    assert "currency_unknown" in row["gaps"]
    assert row["liquidityCurrency"] is None


def test_mixed_currency_universe_fails() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[
            _instrument(key="OR", currency="EUR"),
            _instrument(
                key="SAN.MC",
                instrument_id="03a4573312794f9a813d60f1b",
                currency="USD",
            ),
        ],
        observations={
            "02f4563312794f9a813d60f1a": _observation(),
            "03a4573312794f9a813d60f1b": _observation(),
        },
        bars_by_symbol={"OR": _bars(), "SAN.MC": _bars()},
    )
    assert report["ok"] is False
    assert report["gaps"] == ["currency_mixed:EUR,USD"]
    assert all("currency_mixed" in row["gaps"] for row in report["instruments"])


def test_observation_after_t0_and_missing_provenance_fail() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={
            "02f4563312794f9a813d60f1a": _observation(
                asOf="2026-01-21",
                sourceReference="",
            )
        },
        bars_by_symbol={"OR": _bars()},
    )
    assert report["ok"] is False
    gaps = report["instruments"][0]["gaps"]
    assert "sector_after_t0" in gaps
    assert "sector_provenance_missing" in gaps


def _fa_pack(
    *,
    schema: str = "fa_statement_pack_v2",
    available_at: str | None = "2025-09-01",
    available_at_source: str = "cnmv_ifa_publication",
    end_date: str = "2024-12-31",
) -> dict[str, Any]:
    def row(**extra: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "endDate": {"fmt": end_date, "raw": end_date},
        }
        if available_at is not None:
            base["availableAt"] = available_at
            base["availableAtSource"] = available_at_source
        base.update(extra)
        return base

    return {
        "statementPack": {
            "schemaVersion": schema,
            "capturedAt": "2026-12-20T10:00:00Z",
            "sector": "industrials",
            "balanceSheetHistory": [
                row(
                    totalAssets={"raw": 1_000.0, "fmt": "1000.0"},
                    totalStockholderEquity={"raw": 400.0, "fmt": "400.0"},
                    totalCurrentAssets={"raw": 300.0, "fmt": "300.0"},
                    totalCurrentLiabilities={"raw": 150.0, "fmt": "150.0"},
                    ordinarySharesNumber={"raw": 100.0, "fmt": "100.0"},
                    cash={"raw": 50.0, "fmt": "50.0"},
                    totalDebt={"raw": 200.0, "fmt": "200.0"},
                )
            ],
            "incomeStatementHistory": [
                row(
                    totalRevenue={"raw": 800.0, "fmt": "800.0"},
                    netIncome={"raw": 80.0, "fmt": "80.0"},
                    operatingIncome={"raw": 120.0, "fmt": "120.0"},
                )
            ],
            "cashflowStatementHistory": [
                row(
                    totalCashFromOperatingActivities={"raw": 150.0, "fmt": "150.0"},
                    capitalExpenditures={"raw": -40.0, "fmt": "-40.0"},
                )
            ],
        }
    }


def _fa_summary(*, t0: str = "2026-01-20", **pack_kwargs: Any) -> dict[str, Any]:
    return summarize_fa_pit(
        _fa_pack(**pack_kwargs),
        t0=t0,
        instrument_id="02f4563312794f9a813d60f1a",
        ticker="OR",
    )


def test_fa_pit_v2_ok_and_earliest_certifiable_date() -> None:
    fa = _fa_summary()
    assert fa["status"] == "ok"
    assert fa["pitReady"] is True
    assert fa["firstAvailableAt"] == "2025-09-01"
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": _bars(70)},
        fa_by_instrument={"02f4563312794f9a813d60f1a": fa},
    )
    assert report["ok"] is True
    row = report["instruments"][0]
    assert row["faPitStatus"] == "ok"
    assert row["faPitReady"] is True
    assert row["faFirstAvailableAt"] == "2025-09-01"
    assert row["faAvailableAtSources"] == ["cnmv_ifa_publication"]
    assert row["faOfficialAvailableAtRows"] == 0
    assert row["faCapturedAt"] == "2026-12-20T10:00:00Z"
    assert row["warmupDate"] == "2026-01-10"
    assert row["liquidityDate"] == "2025-12-01"
    assert row["earliestCertifiableDate"] == "2026-01-10"
    assert row["earliestCertifiableDateGaps"] == []
    assert row["messages"] == []


def test_fa_missing_blocks_and_reports_message() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": _bars(70)},
        fa_by_instrument={},
    )
    assert report["ok"] is False
    row = report["instruments"][0]
    assert "fa_pit_missing" in row["gaps"]
    assert row["faPitStatus"] == "no_pack"
    assert row["faPitReady"] is False
    assert row["faAvailableAtSources"] == []
    assert row["faOfficialAvailableAtRows"] == 0
    assert row["faCapturedAt"] is None
    assert any("FA PIT" in message for message in row["messages"])
    assert "fa_pit_missing" in row["earliestCertifiableDateGaps"]


def test_fa_v1_legacy_without_available_at_is_rejected() -> None:
    fa = _fa_summary(schema="fa_statement_pack_v1", available_at=None)
    assert fa["pitReady"] is False
    assert fa["status"] in {"v1_untimed", "missing"}
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": _bars(70)},
        fa_by_instrument={"02f4563312794f9a813d60f1a": fa},
    )
    assert report["ok"] is False
    assert "fa_pit_missing" in report["instruments"][0]["gaps"]


def test_fa_available_after_t0_fails_with_future_first_date() -> None:
    fa = _fa_summary(available_at="2026-02-01")
    assert fa["pitReady"] is False
    assert fa["firstAvailableAt"] == "2026-02-01"
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": _bars(70)},
        fa_by_instrument={"02f4563312794f9a813d60f1a": fa},
    )
    assert report["ok"] is False
    row = report["instruments"][0]
    assert "fa_pit_missing" in row["gaps"]
    assert row["faFirstAvailableAt"] == "2026-02-01"


def test_t0_before_earliest_certifiable_date_is_blocked() -> None:
    report = build_pit_preflight_report(
        t0="2026-01-05",
        instruments=[_instrument()],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": _bars(70)},
        fa_by_instrument={"02f4563312794f9a813d60f1a": _fa_summary()},
    )
    assert report["ok"] is False
    row = report["instruments"][0]
    assert row["earliestCertifiableDate"] == "2026-01-10"
    assert "t0_before_earliest_certifiable" in row["gaps"]
    assert any("fecha mínima" in m for m in row["messages"])


def test_sector_as_of_fallback_is_declared_warning_not_gap() -> None:
    obs = _observation(asOf="2026-01-21")
    args: dict[str, Any] = {
        "t0": _T0,
        "instruments": [_instrument()],
        "observations": {"02f4563312794f9a813d60f1a": obs},
        "bars_by_symbol": {"OR": _bars(70)},
        "fa_by_instrument": {"02f4563312794f9a813d60f1a": _fa_summary()},
    }
    strict = build_pit_preflight_report(**args)
    assert strict["ok"] is False
    assert "sector_after_t0" in strict["instruments"][0]["gaps"]

    fallback = build_pit_preflight_report(
        **args, allow_sector_as_of_fallback=True
    )
    assert fallback["ok"] is True
    row = fallback["instruments"][0]
    assert "sector_after_t0" not in row["gaps"]
    assert "pit_sector_missing_as_of_fallback" in row["warnings"]
    assert row["sectorAsOf"] == "2026-01-21"
    assert fallback["warnings"] == [
        "OR:pit_sector_missing_as_of_fallback"
    ]
    assert any("Fallback sectorial" in m for m in row["warningMessages"])


def test_non_bme_missing_sources_include_market_message() -> None:
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[
            PitPreflightInstrument(
                key="SAP",
                instrument_id="abc",
                symbol="SAP",
                currency="EUR",
                exchange="XETRA",
            )
        ],
        observations={},
        bars_by_symbol={"SAP": _bars(70)},
        fa_by_instrument={},
    )
    gaps = report["instruments"][0]["gaps"]
    assert "sector_missing" in gaps
    assert "source_not_available_for_market" in gaps
    assert "fa_source_not_available_for_market" in gaps
    assert any("mercado" in m for m in report["instruments"][0]["messages"])


def test_gap_message_is_human_readable_for_unknown_code() -> None:
    assert "PIT" in gap_message("fa_pit_missing")
    assert gap_message("otro_codigo") == "otro_codigo"


def test_fa_summary_reports_availability_sources_and_capture() -> None:
    pack = _fa_pack(available_at_source="cnmv_ifa_official_publication")
    statement_pack = pack["statementPack"]
    statement_pack["balanceSheetHistory"][0]["availableAtSource"] = (
        "afm_esef_nl_official_publication"
    )
    statement_pack["incomeStatementHistory"][0]["availableAtSource"] = (
        "provider_publication"
    )
    fa = summarize_fa_pit(
        pack,
        t0=_T0,
        instrument_id="02f4563312794f9a813d60f1a",
        ticker="OR",
    )
    assert fa["availableAtSources"] == [
        "afm_esef_nl_official_publication",
        "cnmv_ifa_official_publication",
        "provider_publication",
    ]
    assert fa["officialAvailableAtRows"] == 2
    assert fa["capturedAt"] == "2026-12-20T10:00:00Z"

    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[_instrument()],
        observations={"02f4563312794f9a813d60f1a": _observation()},
        bars_by_symbol={"OR": _bars(70)},
        fa_by_instrument={"02f4563312794f9a813d60f1a": fa},
    )
    row = report["instruments"][0]
    assert row["faAvailableAtSources"] == fa["availableAtSources"]
    assert row["faOfficialAvailableAtRows"] == 2
    assert row["faCapturedAt"] == "2026-12-20T10:00:00Z"


def test_summary_ready_symbols_lists_only_ready_rows_sorted() -> None:
    ids = {
        "AAA": "id-aaa",
        "BBB": "id-bbb",
        "CCC": "id-ccc",
    }
    report = build_pit_preflight_report(
        t0=_T0,
        instruments=[
            _instrument(key="BBB", instrument_id="id-bbb", symbol="BBB"),
            _instrument(key="AAA", instrument_id="id-aaa", symbol="AAA"),
            _instrument(key="CCC", instrument_id="id-ccc", symbol="CCC"),
        ],
        observations={
            ids["AAA"]: _observation(),
            ids["BBB"]: _observation(),
        },
        bars_by_symbol={
            "AAA": _bars(70),
            "BBB": _bars(70),
            "CCC": _bars(70),
        },
        fa_by_instrument={
            ids["AAA"]: _fa_summary(),
            ids["BBB"]: _fa_summary(),
            ids["CCC"]: _fa_summary(),
        },
    )
    assert report["summary"] == {
        "total": 3,
        "ready": 2,
        "blocked": 1,
        "readySymbols": ["AAA", "BBB"],
    }
    ccc = next(row for row in report["instruments"] if row["key"] == "CCC")
    assert "sector_missing" in ccc["gaps"]

"""A-05 — liquidez ADV20 PIT fail-closed y eliminación del fallback a catálogo."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from bolsa_application.confirm_recommendation import ConfirmRecommendationIntent
from bolsa_application.liquidity_pit import (
    LIQUIDITY_PIT_BASIS,
    OhlcvPitLiquiditySource,
    PitLiquidityError,
    compute_pit_adv20,
)
from bolsa_application.opening_permission import (
    opening_decision,
    resolve_policy_measurements,
)
from bolsa_market.market_calendar import manifest_from_dict

ROOT = Path(__file__).resolve().parents[4]
CALENDAR_FIXTURE = ROOT / "tests" / "fixtures" / "auto-wave1" / "calendar.json"
CUTOFF = "2026-02-20T23:59:59+01:00"
PRICE = 1_000_000.0
VOLUME = 1_000.0  # close * volume = 1e9 USD/session


def _manifest() -> Any:
    raw = json.loads(CALENDAR_FIXTURE.read_text(encoding="utf-8"))
    return manifest_from_dict(raw)


def _session_bars(
    count: int = 20,
    *,
    cutoff_day: str = "2026-02-20",
    currency: str | None = "EUR",
    price: float = PRICE,
    volume: float = VOLUME,
) -> list[dict[str, Any]]:
    manifest = _manifest()
    end = date.fromisoformat(cutoff_day)
    start = date(2026, 1, 1)
    trading = [
        day
        for day in manifest.trading_days(start, end)
        if day < end
    ]
    chosen = trading[-count:]
    bars: list[dict[str, Any]] = []
    for day in chosen:
        bar: dict[str, Any] = {
            "instrumentId": "inst-pit",
            "timeframe": "1d",
            "timestamp": f"{day.isoformat()}T10:00:00+01:00",
            "open": price,
            "high": price,
            "low": price,
            "close": price,
            "volume": volume,
        }
        if currency is not None:
            bar["currency"] = currency
        bars.append(bar)
    return bars


def test_twenty_valid_sessions_before_cutoff_return_pit_quote() -> None:
    manifest = _manifest()
    bars = _session_bars(20)
    quote = compute_pit_adv20(
        bars,
        instrument_id="inst-pit",
        as_of=CUTOFF,
        currency="EUR",
        calendar_manifest=manifest,
    )
    assert quote.instrument_id == "inst-pit"
    assert quote.sessions == 20
    assert quote.currency == "EUR"
    assert quote.adv_usd == pytest.approx(PRICE * VOLUME)
    assert quote.as_of == "2026-02-19"
    assert quote.as_of < "2026-02-20"
    assert quote.basis == LIQUIDITY_PIT_BASIS
    assert quote.calendar_digest == manifest.digest
    assert quote.calendar_version == manifest.version
    payload = quote.to_dict()
    assert payload["sessions"] == 20
    assert payload["advUsd"] == pytest.approx(PRICE * VOLUME)
    assert payload["calendarDigest"] == manifest.digest


def test_nineteen_sessions_fail_closed() -> None:
    bars = _session_bars(19)
    with pytest.raises(PitLiquidityError, match=r"liquidity_pit:insufficient_sessions:19<20"):
        compute_pit_adv20(
            bars,
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency="EUR",
            calendar_manifest=_manifest(),
        )


def test_decision_day_bar_is_excluded_from_adv20() -> None:
    bars = _session_bars(20)
    cutoff_day_bar = {
        "instrumentId": "inst-pit",
        "timeframe": "1d",
        "timestamp": "2026-02-20T10:00:00+01:00",
        "open": 9_999_999.0,
        "high": 9_999_999.0,
        "low": 9_999_999.0,
        "close": 9_999_999.0,
        "volume": 9_999_999.0,
        "currency": "EUR",
    }
    quote = compute_pit_adv20(
        [*bars, cutoff_day_bar],
        instrument_id="inst-pit",
        as_of=CUTOFF,
        currency="EUR",
        calendar_manifest=_manifest(),
    )
    assert quote.sessions == 20
    assert quote.as_of == "2026-02-19"
    assert quote.adv_usd == pytest.approx(PRICE * VOLUME)
    assert quote.adv_usd != pytest.approx(9_999_999.0 * 9_999_999.0)


def test_future_and_corrupt_and_duplicate_bars_fail_closed() -> None:
    manifest = _manifest()
    bars = _session_bars(20)
    future = {
        **bars[-1],
        "timestamp": "2026-02-21T10:00:00+01:00",
    }
    with pytest.raises(PitLiquidityError, match=r"liquidity_pit:ohlcv_invalid:.*future_bar"):
        compute_pit_adv20(
            [*bars, future],
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency="EUR",
            calendar_manifest=manifest,
        )

    corrupt = {**bars[-1], "close": float("nan")}
    with pytest.raises(PitLiquidityError, match="liquidity_pit:ohlcv_invalid"):
        compute_pit_adv20(
            [*bars[:-1], corrupt],
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency="EUR",
            calendar_manifest=manifest,
        )

    duplicate_session = {
        **bars[-1],
        "timestamp": f"{bars[-1]['timestamp'][:10]}T12:00:00+01:00",
    }
    with pytest.raises(PitLiquidityError, match="liquidity_pit:ohlcv_invalid:.*duplicate_session"):
        compute_pit_adv20(
            [*bars, duplicate_session],
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency="EUR",
            calendar_manifest=manifest,
        )

    negative_volume = {**bars[-1], "volume": -1.0}
    with pytest.raises(PitLiquidityError, match="liquidity_pit:ohlcv_invalid"):
        compute_pit_adv20(
            [*bars[:-1], negative_volume],
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency="EUR",
            calendar_manifest=manifest,
        )


def test_missing_calendar_session_in_middle_fails_closed() -> None:
    bars = _session_bars(20)
    # Quitar una sesión válida intermedia (no festivo) => hueco detectado.
    holed = [bar for bar in bars if not str(bar["timestamp"]).startswith("2026-02-10")]
    with pytest.raises(PitLiquidityError, match="liquidity_pit:ohlcv_invalid:.*missing_session"):
        compute_pit_adv20(
            holed,
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency="EUR",
            calendar_manifest=_manifest(),
        )


def test_calendar_required() -> None:
    with pytest.raises(PitLiquidityError, match="liquidity_pit:calendar_unavailable"):
        compute_pit_adv20(
            _session_bars(20),
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency="EUR",
            calendar_manifest=None,
        )


def test_calendar_legacy_opt_in_accepts_bars_without_manifest() -> None:
    quote = compute_pit_adv20(
        _session_bars(20),
        instrument_id="inst-pit",
        as_of=CUTOFF,
        currency="EUR",
        calendar_manifest=None,
        allow_legacy_calendar=True,
    )
    assert quote.sessions == 20
    assert quote.adv_usd == pytest.approx(PRICE * VOLUME)
    assert quote.calendar_version is None


def test_currency_unknown_or_mixed_fails_closed() -> None:
    manifest = _manifest()
    with pytest.raises(PitLiquidityError, match="liquidity_pit:currency_unknown"):
        compute_pit_adv20(
            _session_bars(20, currency=None),
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency=None,
            calendar_manifest=manifest,
        )
    with pytest.raises(PitLiquidityError, match="liquidity_pit:currency_unknown"):
        compute_pit_adv20(
            _session_bars(20, currency=None),
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency="EURO",
            calendar_manifest=manifest,
        )
    with pytest.raises(PitLiquidityError, match="liquidity_pit:currency_mixed"):
        compute_pit_adv20(
            _session_bars(20),
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency="EUR+MXN",
            calendar_manifest=manifest,
        )
    mixed_bars = _session_bars(20)
    mixed_bars[0]["currency"] = "MXN"
    with pytest.raises(PitLiquidityError, match="liquidity_pit:currency_mixed"):
        compute_pit_adv20(
            mixed_bars,
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency="EUR",
            calendar_manifest=manifest,
        )
    with pytest.raises(PitLiquidityError, match="liquidity_pit:currency_mixed"):
        compute_pit_adv20(
            mixed_bars,
            instrument_id="inst-pit",
            as_of=CUTOFF,
            currency=None,
            calendar_manifest=manifest,
        )


@pytest.mark.asyncio
async def test_ohlcv_pit_source_adapter_returns_quote() -> None:
    manifest = _manifest()

    async def _load(_instrument_id: str) -> dict[str, Any]:
        return {"bars": _session_bars(20), "currency": "EUR"}

    source = OhlcvPitLiquiditySource(_load, calendar_manifest=manifest)
    quote = await source.get_adv20_pit("inst-pit", as_of=CUTOFF)
    assert quote.sessions == 20
    assert quote.currency == "EUR"
    assert quote.calendar_digest == manifest.digest


class _Summary:
    async def execute(self, *, account_id: str) -> Any:
        return SimpleNamespace(total_equity=10_000.0, cash=10_000.0, positions=[])


class _CatalogHighAdvNoPit:
    """Catálogo con ADV atractivo y sin puerto PIT: NO debe autorizar apertura."""

    advised_adv = 1e12

    async def get_by_id(self, instrument_id: str) -> Any:
        return SimpleNamespace(id=instrument_id, sector="technology")

    async def list_trade_context_by_ids(self, ids: list[str]) -> dict[str, Any]:
        return {
            i: SimpleNamespace(sector="technology", adv_usd=self.advised_adv)
            for i in ids
        }

    async def get_fundamentals(self, instrument_id: str) -> dict[str, Any]:
        return {"marketCap": 3e12}


class _PitPort:
    def __init__(self, result: Any = None, *, exc: Exception | None = None) -> None:
        self._result = result
        self._exc = exc
        self.calls: list[tuple[str, str]] = []

    async def get_adv20_pit(self, instrument_id: str, *, as_of: str) -> Any:
        self.calls.append((instrument_id, as_of))
        if self._exc is not None:
            raise self._exc
        return self._result


def _quote(**overrides: Any) -> SimpleNamespace:
    base = dict(
        instrument_id="inst-1",
        adv_usd=1e9,
        currency="EUR",
        sessions=20,
        as_of="2026-02-19",
        basis=LIQUIDITY_PIT_BASIS,
        source="test_pit",
    )
    base.update(overrides)
    return SimpleNamespace(**base)


async def _opening(**extra: Any) -> Any:
    base: dict[str, Any] = {
        "portfolio_summary": _Summary(),
        "account_id": "acc-1",
        "instrument_id": "inst-1",
        "symbol": "SAN",
        "trade_type": "buy",
        "quantity": 1.0,
        "price": 10.0,
        "signal_kind": "recommend_long",
        "instruments": _CatalogHighAdvNoPit(),
        "decision_as_of": CUTOFF,
    }
    base.update(extra)
    return await opening_decision(**base)


@pytest.mark.asyncio
async def test_catalog_high_adv_without_pit_vetoes_explicitly() -> None:
    decision = await _opening()
    assert decision.allowed is False
    assert "liquidity_pit:unavailable" in decision.reasons


@pytest.mark.asyncio
async def test_resolve_policy_measurements_never_returns_catalog_adv() -> None:
    market_cap, adv = await resolve_policy_measurements(
        instruments=_CatalogHighAdvNoPit(), instrument_id="inst-1"
    )
    assert market_cap == pytest.approx(3e12)
    assert adv is None


@pytest.mark.asyncio
async def test_pit_valid_quote_allows_opening_and_uses_pit_port() -> None:
    port = _PitPort(_quote())
    decision = await _opening(liquidity_pit=port)
    assert decision.allowed is True, decision.reasons
    assert port.calls == [("inst-1", CUTOFF)]


@pytest.mark.asyncio
async def test_pit_insufficient_sessions_or_exception_vetoes() -> None:
    insufficient = await _opening(
        liquidity_pit=_PitPort(_quote(sessions=19))
    )
    assert insufficient.allowed is False
    assert "liquidity_pit:insufficient_sessions:19<20" in insufficient.reasons

    down = await _opening(liquidity_pit=_PitPort(exc=RuntimeError("db down")))
    assert down.allowed is False
    assert "liquidity_pit:unavailable" in down.reasons

    stable_error = await _opening(
        liquidity_pit=_PitPort(exc=PitLiquidityError("liquidity_pit:currency_mixed"))
    )
    assert stable_error.allowed is False
    assert "liquidity_pit:currency_mixed" in stable_error.reasons


@pytest.mark.asyncio
async def test_pit_currency_and_asof_and_sessions_validation() -> None:
    for bad_quote, expected in [
        (_quote(currency=None), "liquidity_pit:currency_unknown"),
        (_quote(currency="EUR+MXN"), "liquidity_pit:currency_mixed"),
        (_quote(as_of="2026-02-21"), "liquidity_pit:as_of_future"),
        (_quote(as_of="2026-02-20"), "liquidity_pit:as_of_not_before_cutoff"),
        (_quote(as_of=None), "liquidity_pit:as_of_missing"),
        (_quote(adv_usd=float("nan")), "liquidity_pit:adv_invalid"),
        (_quote(adv_usd=-5.0), "liquidity_pit:adv_invalid"),
        (_quote(sessions=True), "liquidity_pit:sessions_invalid"),
        (_quote(sessions=19.5), "liquidity_pit:sessions_invalid"),
    ]:
        decision = await _opening(liquidity_pit=_PitPort(bad_quote))
        assert decision.allowed is False, expected
        assert expected in decision.reasons, (expected, decision.reasons)


@pytest.mark.asyncio
async def test_protective_sell_does_not_require_pit_liquidity() -> None:
    # Una venta de protección (stop) no depende de liquidez de entrada; el
    # catálogo sin PIT no veta una salida.
    decision = await _opening(
        trade_type="sell",
        signal_kind="stop",
        quantity=1.0,
        price=10.0,
        portfolio_auto_policy=None,
    )
    # Puede vetar por otros gates de la cartera, pero nunca por liquidity_pit.
    assert not any("liquidity_pit" in reason for reason in decision.reasons)


@pytest.mark.asyncio
async def test_confirm_passes_explicit_pit_port_to_opening_gate() -> None:
    """Regresión: el Confirm SEMI debe usar el puerto PIT inyectado, no el catálogo."""
    class _Trade:
        async def execute(self, **kwargs: Any) -> Any:
            return SimpleNamespace(transaction_id="tx-confirm-pit")

    port = _PitPort(_quote(currency="USD"))
    uc = ConfirmRecommendationIntent(
        execute_trade=_Trade(),
        portfolio_summary=_Summary(),
        instruments=_CatalogHighAdvNoPit(),
        liquidity_pit=port,
    )
    result = await uc.execute(
        recommendation_raw={
            "decisionId": "dec-confirm-pit",
            "instrumentId": "inst-1",
            "action": "recommend_long",
            "suggestedQuantity": 10.0,
            "suggestedPrice": 10.0,
            "tradePlan": {
                "decisionId": "dec-confirm-pit",
                "instrumentId": "inst-1",
                "direction": "long",
                "status": "TRIGGERED",
                "quantity": 10.0,
                "entry": 10.0,
                "structuralStop": 9.8,
                "riskAmount": 2.0,
            },
        },
        account_id="acc-1",
        execute=True,
    )
    assert result["trade"]["status"] == "executed", result
    assert port.calls and port.calls[0][0] == "inst-1"

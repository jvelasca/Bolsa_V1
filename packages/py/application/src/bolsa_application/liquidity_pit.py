"""A-05 — puerto de liquidez PIT (ADV20) fail-closed.

Calcula ADV20 notional sólo con OHLCV válidas y **estrictamente anteriores** al
corte de decisión, usando las sesiones válidas del calendario versionado A-07.
Nunca consulta el ADV actual del catálogo ni interpola sesiones ausentes.

Estados de fallo explícitos (``PitLiquidityError.reason``) con prefijo
``liquidity_pit:``. Cualquier excepción o dato no verificable se traduce en un
veto explícito en ``opening_permission.opening_decision``.
"""

from __future__ import annotations

import inspect
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from bolsa_market.ohlcv_integrity import validate_ohlcv_bars

LIQUIDITY_PIT_WINDOW_SESSIONS = 20
LIQUIDITY_PIT_MIN_SESSIONS = 20
LIQUIDITY_PIT_BASIS = "ohlcv_adv20_pit"
LIQUIDITY_PIT_SOURCE_VERSION = "liquidity_pit_v1"


class PitLiquidityError(ValueError):
    """Lectura PIT inválida o insuficiente; ``reason`` es estable y fail-closed."""

    def __init__(self, reason: str) -> None:
        self.reason = reason if reason.startswith("liquidity_pit:") else f"liquidity_pit:{reason}"
        super().__init__(self.reason)


@dataclass(frozen=True, slots=True)
class PitLiquidityQuote:
    """ADV20 PIT con procedencia verificable y número de sesiones válidas."""

    instrument_id: str
    adv_usd: float
    currency: str
    sessions: int
    as_of: str
    window_sessions: int = LIQUIDITY_PIT_WINDOW_SESSIONS
    basis: str = LIQUIDITY_PIT_BASIS
    source: str = "ohlcv_pit"
    source_version: str = LIQUIDITY_PIT_SOURCE_VERSION
    latest_bar_date: str | None = None
    calendar_version: str | None = None
    calendar_digest: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "instrumentId": self.instrument_id,
            "advUsd": self.adv_usd,
            "currency": self.currency,
            "sessions": self.sessions,
            "windowSessions": self.window_sessions,
            "asOf": self.as_of,
            "latestBarDate": self.latest_bar_date,
            "basis": self.basis,
            "source": self.source,
            "sourceVersion": self.source_version,
            "calendarVersion": self.calendar_version,
            "calendarDigest": self.calendar_digest,
        }


class PitLiquidityLookup(Protocol):
    """Puerto PIT: devuelve un ``PitLiquidityQuote`` o lanza ``PitLiquidityError``."""

    async def get_adv20_pit(
        self,
        instrument_id: str,
        *,
        as_of: str,
    ) -> Any: ...


def normalize_pit_currency(raw: Any) -> str:
    """ISO-4217 de 3 letras; lanza motivo estable si falta o es mixta/inválida."""
    if raw is None:
        raise PitLiquidityError("liquidity_pit:currency_unknown")
    text = str(raw).strip().upper()
    if not text:
        raise PitLiquidityError("liquidity_pit:currency_unknown")
    if any(sep in text for sep in ("+", ",", "/", ";", "|")) or " " in text:
        raise PitLiquidityError("liquidity_pit:currency_mixed")
    if len(text) != 3 or not text.isalpha():
        raise PitLiquidityError("liquidity_pit:currency_unknown")
    return text


def _row_currency(raw: Any) -> Any:
    if isinstance(raw, Mapping):
        return raw.get("currency") or raw.get("divisa")
    return getattr(raw, "currency", None) or getattr(raw, "divisa", None)


def _resolve_currency(
    bars: Sequence[Any],
    explicit_currency: Any,
) -> str:
    bar_currencies: set[str] = set()
    for row in bars:
        raw = _row_currency(row)
        if raw is None or str(raw).strip() == "":
            continue
        code = normalize_pit_currency(raw)
        bar_currencies.add(code)
    if len(bar_currencies) > 1:
        raise PitLiquidityError("liquidity_pit:currency_mixed")
    if explicit_currency is not None:
        explicit = normalize_pit_currency(explicit_currency)
        if bar_currencies and explicit not in bar_currencies:
            raise PitLiquidityError("liquidity_pit:currency_mixed")
        return explicit
    if not bar_currencies:
        raise PitLiquidityError("liquidity_pit:currency_unknown")
    return next(iter(bar_currencies))


def _calendar_version(manifest: Any) -> str | None:
    value = getattr(manifest, "version", None)
    if value is None and isinstance(manifest, Mapping):
        value = manifest.get("version")
    return str(value) if value else None


def _calendar_digest(manifest: Any) -> str | None:
    value = getattr(manifest, "digest", None)
    if callable(value):
        value = value()
    if value is None and isinstance(manifest, Mapping):
        value = manifest.get("digest") or manifest.get("sha256")
    return str(value) if value else None


def compute_pit_adv20(
    bars: Sequence[Any],
    *,
    instrument_id: str,
    as_of: str,
    currency: Any = None,
    calendar_manifest: Any | None = None,
    window: int = LIQUIDITY_PIT_WINDOW_SESSIONS,
    min_sessions: int = LIQUIDITY_PIT_MIN_SESSIONS,
    source: str = "ohlcv_pit",
    source_version: str = LIQUIDITY_PIT_SOURCE_VERSION,
    allow_legacy_calendar: bool = False,
) -> PitLiquidityQuote:
    """ADV20 PIT estricto: valida OHLCV, excluye el día del corte y exige 20 sesiones.

    - ``as_of`` (YYYY-MM-DD o ISO con zona) es el corte de decisión; las barras de
      esa fecha o posteriores NO entran. Una barra de fecha futura se rechaza; la del
      mismo día del corte se valida pero se excluye del cálculo (extremo fail-closed:
      jamás contamina el ADV20).
    - Sin manifiesto de calendario A-07, sin divisa válida/mixta, con barras
      duplicadas/corruptas, con huecos de sesión o con < 20 sesiones válidas se lanza
      ``PitLiquidityError``.
    """
    inst = str(instrument_id or "").strip()
    if not inst:
        raise PitLiquidityError("liquidity_pit:instrument_missing")
    raw_cut = str(as_of or "").strip()
    if not raw_cut:
        raise PitLiquidityError("liquidity_pit:as_of_missing")
    cut_text = raw_cut[:10]
    try:
        cut_date = date.fromisoformat(cut_text)
    except ValueError as exc:
        raise PitLiquidityError("liquidity_pit:as_of_invalid") from exc
    if calendar_manifest is None:
        if not allow_legacy_calendar:
            raise PitLiquidityError("liquidity_pit:calendar_unavailable")
    elif not callable(getattr(calendar_manifest, "trading_days", None)):
        raise PitLiquidityError("liquidity_pit:calendar_invalid")

    report = validate_ohlcv_bars(
        list(bars),
        instrument_id=inst,
        timeframe="1d",
        as_of=cut_date,
        calendar_manifest=calendar_manifest,
    )
    if not report.ok:
        codes = sorted({issue.code for issue in report.issues}) or ["invalid"]
        raise PitLiquidityError(f"liquidity_pit:ohlcv_invalid:{','.join(codes)}")

    resolved_currency = _resolve_currency(bars, currency)

    # Estrictamente anteriores al día del corte de decisión.
    strictly_before = [
        row for row in report.accepted_rows() if row.session < cut_date
    ]
    by_day: dict[str, float] = {}
    for row in strictly_before:
        if row.timeframe.lower() not in ("1d", "d1", "daily"):
            continue
        by_day[row.session.isoformat()] = row.close * row.volume
    min_required = max(1, int(min_sessions))
    if len(by_day) < min_required:
        raise PitLiquidityError(
            f"liquidity_pit:insufficient_sessions:{len(by_day)}<{min_required}"
        )
    selected_days = sorted(by_day.keys())[-max(1, int(window)) :]
    if len(selected_days) < min_required:
        raise PitLiquidityError(
            f"liquidity_pit:insufficient_sessions:{len(selected_days)}<{min_required}"
        )
    mean = sum(by_day[day] for day in selected_days) / float(len(selected_days))
    if not math.isfinite(mean) or mean <= 0:
        raise PitLiquidityError("liquidity_pit:adv_invalid")
    latest = selected_days[-1]
    return PitLiquidityQuote(
        instrument_id=inst,
        adv_usd=mean,
        currency=resolved_currency,
        sessions=len(selected_days),
        as_of=latest,
        window_sessions=max(1, int(window)),
        basis=LIQUIDITY_PIT_BASIS,
        source=str(source or "ohlcv_pit"),
        source_version=str(source_version or LIQUIDITY_PIT_SOURCE_VERSION),
        latest_bar_date=latest,
        calendar_version=_calendar_version(calendar_manifest),
        calendar_digest=_calendar_digest(calendar_manifest),
    )


class OhlcvPitLiquiditySource:
    """Adaptador async de OHLCV + calendario a ``PitLiquidityLookup``.

    ``bars_loader`` puede devolver una secuencia de barras o un mapeo con
    ``{"bars": [...], "currency": "EUR"}``; admite sync o async. La divisa puede
    venir en las barras, en el resultado o configurada explícitamente.
    """

    def __init__(
        self,
        bars_loader: Callable[[str], Any],
        *,
        calendar_manifest: Any,
        currency: Any = None,
        window: int = LIQUIDITY_PIT_WINDOW_SESSIONS,
        min_sessions: int = LIQUIDITY_PIT_MIN_SESSIONS,
        source: str = "ohlcv_pit",
        source_version: str = LIQUIDITY_PIT_SOURCE_VERSION,
        allow_legacy_calendar: bool = False,
    ) -> None:
        self._bars_loader = bars_loader
        self._calendar_manifest = calendar_manifest
        self._currency = currency
        self._window = window
        self._min_sessions = min_sessions
        self._source = source
        self._source_version = source_version
        self._allow_legacy_calendar = bool(allow_legacy_calendar)

    async def get_adv20_pit(self, instrument_id: str, *, as_of: str) -> PitLiquidityQuote:
        loaded = self._bars_loader(instrument_id)
        if inspect.isawaitable(loaded):
            loaded = await loaded
        currency = self._currency
        if isinstance(loaded, Mapping) and "bars" in loaded:
            bars = loaded.get("bars") or []
            if currency is None and loaded.get("currency") is not None:
                currency = loaded.get("currency")
        else:
            bars = loaded
        if callable(currency):
            currency = currency(instrument_id)
            if inspect.isawaitable(currency):
                currency = await currency
        if not isinstance(bars, Sequence) or isinstance(bars, (str, bytes)):
            raise PitLiquidityError("liquidity_pit:ohlcv_unavailable")
        return compute_pit_adv20(
            bars,
            instrument_id=instrument_id,
            as_of=as_of,
            currency=currency,
            calendar_manifest=self._calendar_manifest,
            window=self._window,
            min_sessions=self._min_sessions,
            source=self._source,
            source_version=self._source_version,
            allow_legacy_calendar=self._allow_legacy_calendar,
        )


__all__ = [
    "LIQUIDITY_PIT_BASIS",
    "LIQUIDITY_PIT_MIN_SESSIONS",
    "LIQUIDITY_PIT_SOURCE_VERSION",
    "LIQUIDITY_PIT_WINDOW_SESSIONS",
    "OhlcvPitLiquiditySource",
    "PitLiquidityError",
    "PitLiquidityLookup",
    "PitLiquidityQuote",
    "compute_pit_adv20",
    "normalize_pit_currency",
]

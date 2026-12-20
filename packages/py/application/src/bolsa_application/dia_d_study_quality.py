"""Gate de calidad de datos para el viaje DÍA-D por valor.

Un estudio largo no se interpreta si faltan identidad, venue, barras coherentes
o ``adj_close``. Hueco ≠ cero: no se interpolan velas ni se inventa sector/FA.

@see docs/engineering/viaje-en-el-tiempo-dia-d-premisa-estudio-2026-12-19.md
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from bolsa_market.market_calendar import CalendarError, canonical_calendar_venue

__all__ = [
    "QUALITY_BLOCKING_REASONS",
    "ValueQualityReport",
    "evaluate_value_quality",
    "yahoo_suffix_venue",
]

QUALITY_BLOCKING_REASONS = frozenset(
    {
        "quality_identity_missing",
        "quality_venue_unresolved",
        "quality_bars_missing",
        "quality_weekend_bars",
        "quality_ohlc_invalid",
        "quality_adj_close_missing",
        "quality_duplicate_bars",
    }
)

_MIN_ADJ_CLOSE_RATIO = 0.95
_MIN_BARS_FOR_STUDY = 20


def yahoo_suffix_venue(yahoo_symbol: str | None) -> str | None:
    """Venue canónico si el sufijo Yahoo es inequívoco; si no, ``None``."""
    try:
        return canonical_calendar_venue(
            exchange="UNKNOWN",
            yahoo_symbol=yahoo_symbol,
            symbol=yahoo_symbol,
            country=None,
        )
    except CalendarError:
        return None


def _bar_day(bar: Mapping[str, Any]) -> date | None:
    raw = bar.get("timestamp") or bar.get("day") or bar.get("date")
    if isinstance(raw, datetime):
        return raw.date()
    text = str(raw or "").strip()[:10]
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _finite_positive(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number <= 0:  # noqa: PLR0124
        return None
    return number


@dataclass(frozen=True, slots=True)
class ValueQualityReport:
    """Resultado del gate: ``passed`` solo si no hay motivo bloqueante."""

    passed: bool
    reasons: tuple[str, ...] = ()
    gaps: tuple[str, ...] = ()
    venue: str | None = None
    bar_count: int = 0
    first_bar: str | None = None
    last_bar: str | None = None
    adj_close_ratio: float | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "reasons": list(self.reasons),
            "gaps": list(self.gaps),
            "venue": self.venue,
            "barCount": self.bar_count,
            "firstBar": self.first_bar,
            "lastBar": self.last_bar,
            "adjCloseRatio": self.adj_close_ratio,
            "details": dict(self.details),
        }


def evaluate_value_quality(
    *,
    instrument_id: str | None,
    symbol: str,
    exchange: str | None,
    yahoo_symbol: str | None,
    country: str | None,
    bars: Sequence[Mapping[str, Any]],
    requested_start: str | None = None,
) -> ValueQualityReport:
    """Evalúa si el valor puede entrar a un estudio DÍA-D.

    Bloquea identidad/venue/barras rotas. Un histórico corto no se disfraza de
    5 años: se declara ``quality_history_short`` y el run solo puede usar el
    tramo real.
    """
    reasons: list[str] = []
    gaps: list[str] = []
    iid = str(instrument_id or "").strip()
    if not iid:
        reasons.append("quality_identity_missing")

    venue: str | None = None
    try:
        venue = canonical_calendar_venue(
            exchange=exchange,
            yahoo_symbol=yahoo_symbol,
            symbol=symbol,
            country=country,
        )
    except CalendarError:
        reasons.append("quality_venue_unresolved")
    raw_exchange = str(exchange or "").strip().upper()
    if venue and raw_exchange in {"", "UNKNOWN", "UNSPECIFIED"}:
        gaps.append("quality_venue_inferred_from_suffix_or_country")

    rows = [row for row in bars if isinstance(row, Mapping)]
    if len(rows) < _MIN_BARS_FOR_STUDY:
        reasons.append("quality_bars_missing")

    days: list[date] = []
    seen: set[date] = set()
    weekend = 0
    ohlc_bad = 0
    adj_ok = 0
    duplicates = 0
    for row in rows:
        day = _bar_day(row)
        if day is None:
            ohlc_bad += 1
            continue
        if day in seen:
            duplicates += 1
        seen.add(day)
        days.append(day)
        if day.weekday() >= 5:
            weekend += 1
        open_ = _finite_positive(row.get("open"))
        high = _finite_positive(row.get("high"))
        low = _finite_positive(row.get("low"))
        close = _finite_positive(row.get("close"))
        if open_ is None or high is None or low is None or close is None:
            ohlc_bad += 1
        elif high < max(open_, close, low) or low > min(open_, close, high):
            ohlc_bad += 1
        if _finite_positive(row.get("adj_close") if "adj_close" in row else row.get("adjClose")):
            adj_ok += 1

    if weekend:
        reasons.append("quality_weekend_bars")
    if ohlc_bad:
        reasons.append("quality_ohlc_invalid")
    if duplicates:
        reasons.append("quality_duplicate_bars")

    adj_ratio = (adj_ok / len(rows)) if rows else None
    if rows and (adj_ratio is None or adj_ratio < _MIN_ADJ_CLOSE_RATIO):
        reasons.append("quality_adj_close_missing")

    first = min(days).isoformat() if days else None
    last = max(days).isoformat() if days else None
    req = str(requested_start or "").strip()[:10]
    if req and first and first > req:
        gaps.append("quality_history_short")
        gaps.append(f"quality_history_starts:{first}")

    blocking = tuple(r for r in reasons if r in QUALITY_BLOCKING_REASONS)
    return ValueQualityReport(
        passed=not blocking,
        reasons=tuple(reasons),
        gaps=tuple(gaps),
        venue=venue,
        bar_count=len(rows),
        first_bar=first,
        last_bar=last,
        adj_close_ratio=adj_ratio,
        details={
            "weekendBars": weekend,
            "ohlcInvalid": ohlc_bad,
            "duplicateDays": duplicates,
            "requestedStart": req or None,
        },
    )

"""Ventana de sesiones esperadas por timeframe. Puro, sin dependencias de infra.

El calendario de mercado (venue/festivos/cobertura) se resuelve en la capa de
aplicación y se pasa aquí como fechas de sesión del manifiesto. Este módulo no
importa ``bolsa_market`` para respetar la independencia analytics↔market.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any


@dataclass(frozen=True, slots=True)
class SessionWindow:
    """Huecos declarados entre las sesiones esperadas y las barras observadas."""

    timeframe: str
    venue: str | None
    source: str
    missing: tuple[str, ...]
    fallback_reason: str | None = None

    @property
    def has_gap(self) -> bool:
        return bool(self.missing)

    def outcome_fields(self) -> dict[str, Any]:
        return {
            "calendarVenue": self.venue,
            "calendarSource": self.source,
            "calendarGap": list(self.missing),
            "calendarFallbackReason": self.fallback_reason,
        }


def expected_session_window(
    *,
    timeframe: str,
    as_of_bar_date: date | None,
    observed_dates: Iterable[date],
    manifest_sessions: Iterable[date] | None = None,
    venue: str | None = None,
    fallback_reason: str | None = None,
) -> SessionWindow:
    """Calcula huecos esperados para ``1d`` (sesiones) o ``1wk`` (semanas ISO).

    - Diario: compara fechas de sesión del manifiesto (o días laborables como
      fallback declarado) contra las fechas observadas.
    - Semanal: una semana ISO cuenta como esperada si el manifiesto tiene al
      menos una sesión en esa semana; solo falta si no hay ninguna barra
      semanal observada para toda la semana.
    - Otros timeframes: la ventana se mide por número de barras cerradas.

    ``calendarSource`` es ``manifest`` cuando hay sesiones del manifiesto y
    ``weekday_fallback`` cuando se usa el calendario laborable/civil legado.
    El fallback nunca es silencioso: queda ``calendarFallbackReason``.
    """
    observed = sorted(set(observed_dates))
    observed_set = set(observed)
    sessions = None if manifest_sessions is None else set(manifest_sessions)
    source = "manifest" if sessions is not None else "weekday_fallback"
    reason = fallback_reason
    if sessions is None and reason is None:
        reason = "calendar_manifest_unavailable"

    if timeframe not in {"1d", "1wk"}:
        return SessionWindow(
            timeframe=timeframe,
            venue=venue,
            source="timeframe_bars",
            missing=(),
            fallback_reason=None,
        )
    if as_of_bar_date is None or not observed:
        return SessionWindow(
            timeframe=timeframe,
            venue=venue,
            source=source,
            missing=(),
            fallback_reason=reason,
        )

    last = observed[-1]
    if timeframe == "1d":
        if sessions is not None:
            expected = {day for day in sessions if as_of_bar_date < day <= last}
        else:
            expected = weekday_session_dates(as_of_bar_date, last)
        missing_dates = sorted(expected - observed_set)
        return SessionWindow(
            timeframe=timeframe,
            venue=venue,
            source=source,
            missing=tuple(day.isoformat() for day in missing_dates),
            fallback_reason=reason,
        )

    observed_weeks = {_iso_week(day) for day in observed}
    if sessions is not None:
        expected_weeks = {
            _iso_week(day) for day in sessions if as_of_bar_date < day <= last
        }
    else:
        expected_weeks = _weeks_strictly_after(_iso_week(as_of_bar_date), _iso_week(last))
    missing_weeks = sorted(expected_weeks - observed_weeks)
    return SessionWindow(
        timeframe=timeframe,
        venue=venue,
        source=source,
        missing=tuple(f"{year}-W{week:02d}" for year, week in missing_weeks),
        fallback_reason=reason,
    )


def weekday_session_dates(start_exclusive: date, end_inclusive: date) -> set[date]:
    """Fallback laborable (lunes-viernes). No conoce festivos del manifiesto."""
    days: set[date] = set()
    cursor = start_exclusive + timedelta(days=1)
    while cursor <= end_inclusive:
        if cursor.weekday() < 5:
            days.add(cursor)
        cursor += timedelta(days=1)
    return days


def _iso_week(day: date) -> tuple[int, int]:
    iso = day.isocalendar()
    return (int(iso[0]), int(iso[1]))


def _weeks_strictly_after(start: tuple[int, int], end: tuple[int, int]) -> set[tuple[int, int]]:
    if end <= start:
        return set()
    weeks: set[tuple[int, int]] = set()
    year, week = start
    while (year, week) < end:
        week += 1
        if week > _iso_weeks_in_year(year):
            year += 1
            week = 1
        weeks.add((year, week))
    return weeks


def _iso_weeks_in_year(year: int) -> int:
    return date(year, 12, 28).isocalendar()[1]

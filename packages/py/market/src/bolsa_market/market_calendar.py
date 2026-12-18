"""Calendario de mercado versionado por venue (A-07).

Mantiene las funciones históricas basadas en fin de semana/horario fijo para
compatibilidad, y añade un **manifiesto versionado** con rango de cobertura,
festivos, cierres parciales, zona horaria, procedencia y SHA-256 determinista.
Las funciones con manifiesto fallan cerradas ante fechas fuera de cobertura,
venue desconocido, manifiesto inválido o digest manipulado.

Un manifiesto de fixture debe declarar ``fixtureClass="SYNTHETIC_TECHNICAL"`` y
nunca se presenta como calendario histórico real.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

POST_CLOSE_HOUR = 17
POST_CLOSE_MINUTE = 35
SESSION_OPEN_HOUR = 9

SessionState = Literal["PRE", "OPEN", "BREAK", "CLOSED", "POST"]

CALENDAR_MANIFEST_SCHEMA_VERSION = "market-calendar-manifest-v1"

_EXCHANGE_TIMEZONES: dict[str, ZoneInfo] = {
    "BME": ZoneInfo("Europe/Madrid"),
    "BMAD": ZoneInfo("Europe/Madrid"),
    "XMAD": ZoneInfo("Europe/Madrid"),
    "MC": ZoneInfo("Europe/Madrid"),
    "MAD": ZoneInfo("Europe/Madrid"),
    "XETRA": ZoneInfo("Europe/Berlin"),
    "XETR": ZoneInfo("Europe/Berlin"),
    "EURONEXT_PARIS": ZoneInfo("Europe/Paris"),
    "XPAR": ZoneInfo("Europe/Paris"),
    "BORSA_ITALIANA": ZoneInfo("Europe/Rome"),
    "XMIL": ZoneInfo("Europe/Rome"),
    "EURONEXT_AMSTERDAM": ZoneInfo("Europe/Amsterdam"),
    "XAMS": ZoneInfo("Europe/Amsterdam"),
    "EURONEXT_BRUSSELS": ZoneInfo("Europe/Brussels"),
    "XBRU": ZoneInfo("Europe/Brussels"),
    "NASDAQ_HELSINKI": ZoneInfo("Europe/Helsinki"),
    "XHEL": ZoneInfo("Europe/Helsinki"),
    "US": ZoneInfo("America/New_York"),
    "NYQ": ZoneInfo("America/New_York"),
    "NYSE": ZoneInfo("America/New_York"),
    "XNYS": ZoneInfo("America/New_York"),
    "NASDAQ": ZoneInfo("America/New_York"),
    "XNAS": ZoneInfo("America/New_York"),
    "NMS": ZoneInfo("America/New_York"),
    "LSE": ZoneInfo("Europe/London"),
    "LON": ZoneInfo("Europe/London"),
}

# A-07 — alias de exchange y sufijos Yahoo → venue canónico del catálogo.
# Mantener sincronizado con ``config/market-calendars/*.json`` y el generador
# ``scripts/generate_market_calendar_manifests.py``.
CALENDAR_VENUE_BY_EXCHANGE: dict[str, str] = {
    "BME": "BME",
    "BMAD": "BME",
    "MC": "BME",
    "MAD": "BME",
    "MADRID": "BME",
    "XMAD": "BME",
    "XETRA": "XETRA",
    "XETR": "XETRA",
    "ETR": "XETRA",
    "XPAR": "EURONEXT_PARIS",
    "PAR": "EURONEXT_PARIS",
    "PARIS": "EURONEXT_PARIS",
    "EURONEXT_PARIS": "EURONEXT_PARIS",
    "XMIL": "BORSA_ITALIANA",
    "MIL": "BORSA_ITALIANA",
    "BIT": "BORSA_ITALIANA",
    "BORSA_ITALIANA": "BORSA_ITALIANA",
    "EURONEXT_MILAN": "BORSA_ITALIANA",
    "XAMS": "EURONEXT_AMSTERDAM",
    "AMS": "EURONEXT_AMSTERDAM",
    "EURONEXT_AMSTERDAM": "EURONEXT_AMSTERDAM",
    "XBRU": "EURONEXT_BRUSSELS",
    "BRU": "EURONEXT_BRUSSELS",
    "EURONEXT_BRUSSELS": "EURONEXT_BRUSSELS",
    "XHEL": "NASDAQ_HELSINKI",
    "HEL": "NASDAQ_HELSINKI",
    "NASDAQ_HELSINKI": "NASDAQ_HELSINKI",
    "US": "US",
    "NYQ": "US",
    "NYSE": "US",
    "XNYS": "US",
    "NAS": "US",
    "NASDAQ": "US",
    "XNAS": "US",
    "NMS": "US",
}

CALENDAR_VENUE_BY_YAHOO_SUFFIX: dict[str, str] = {
    ".MC": "BME",
    ".DE": "XETRA",
    ".PA": "EURONEXT_PARIS",
    ".MI": "BORSA_ITALIANA",
    ".AS": "EURONEXT_AMSTERDAM",
    ".BR": "EURONEXT_BRUSSELS",
    ".HE": "NASDAQ_HELSINKI",
}

_UNRESOLVED_EXCHANGE_TOKENS = frozenset({"", "UNKNOWN", "UNSPECIFIED", "N/A", "NA", "-"})
_US_COUNTRY_TOKENS = frozenset({"US", "USA", "UNITED STATES"})


def canonical_calendar_venue(
    exchange: str | None = None,
    *,
    yahoo_symbol: str | None = None,
    symbol: str | None = None,
    country: str | None = None,
) -> str:
    """Normaliza exchange/sufijo/símbolo al venue canónico del catálogo A-07.

    Resolución:
    1. ``exchange`` explícito alias conocido (p. ej. ``BMAD`` → ``BME``).
    2. Sufijo Yahoo conocido (``.PA`` → ``EURONEXT_PARIS``, etc.).
    3. ``UNKNOWN``/vacío + país EE.UU. → venue canónico ``US``.
    Si exchange y sufijo apuntan a venues distintos, o no hay forma no ambigua
    de resolver el venue, falla cerrado con ``CalendarError``.
    """
    raw_exchange = str(exchange or "").strip().upper()
    exchange_venue = (
        None
        if raw_exchange in _UNRESOLVED_EXCHANGE_TOKENS
        else CALENDAR_VENUE_BY_EXCHANGE.get(raw_exchange)
    )
    suffix_venues: set[str] = set()
    for candidate in (yahoo_symbol, symbol):
        text = str(candidate or "").strip().upper()
        if "." not in text:
            continue
        suffix = "." + text.rsplit(".", 1)[-1]
        mapped = CALENDAR_VENUE_BY_YAHOO_SUFFIX.get(suffix)
        if mapped is not None:
            suffix_venues.add(mapped)
    if len(suffix_venues) > 1:
        raise CalendarError(
            "calendar_venue_ambiguous:symbol_suffixes:" + ",".join(sorted(suffix_venues))
        )
    suffix_venue = next(iter(suffix_venues)) if suffix_venues else None
    if exchange_venue and suffix_venue and exchange_venue != suffix_venue:
        raise CalendarError(
            "calendar_venue_ambiguous:"
            f"exchange={raw_exchange}:{exchange_venue}:suffix={suffix_venue}"
        )
    venue = exchange_venue or suffix_venue
    if venue is not None:
        return venue
    if str(country or "").strip().upper() in _US_COUNTRY_TOKENS:
        return "US"
    raise CalendarError(
        "calendar_venue_unresolved:"
        f"exchange={raw_exchange or 'EMPTY'}:"
        f"symbol={str(yahoo_symbol or symbol or '').strip().upper() or 'EMPTY'}:"
        f"country={str(country or '').strip().upper() or 'EMPTY'}"
    )


class CalendarError(ValueError):
    """Manifiesto o consulta de calendario inválida (fail-closed)."""


class CalendarCoverageError(CalendarError):
    """Fecha/venue fuera de la cobertura declarada por el manifiesto."""


@dataclass(frozen=True, slots=True)
class CalendarPartialClose:
    """Cierre parcial (early close) o apertura tardía declarada para una fecha."""

    day: str
    open_time: str | None = None
    close_time: str | None = None
    post_close_time: str | None = None
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.day,
            "openTime": self.open_time,
            "closeTime": self.close_time,
            "postCloseTime": self.post_close_time,
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class MarketCalendarManifest:
    """Manifiesto de calendario inmutable y hasheable de un venue."""

    venue: str
    timezone_name: str
    coverage_start: str
    coverage_end: str
    holidays: tuple[str, ...] = ()
    partial_closes: tuple[CalendarPartialClose, ...] = ()
    regular_open_time: str = "09:00"
    regular_close_time: str = "17:30"
    regular_post_close_time: str = "17:35"
    version: str = ""
    source: str = ""
    source_version: str = ""
    provenance: Mapping[str, Any] | None = None
    fixture_class: str | None = None
    schema_version: str = CALENDAR_MANIFEST_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "venue", self.venue.strip().upper())
        if not self.venue:
            raise CalendarError("calendar_manifest_venue_missing")
        if not isinstance(self.provenance, Mapping) or not dict(self.provenance):
            raise CalendarError("calendar_manifest_provenance_missing")
        if not str(self.source or "").strip() or not str(self.source_version or "").strip():
            raise CalendarError("calendar_manifest_source_missing")
        try:
            ZoneInfo(self.timezone_name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise CalendarError(f"calendar_manifest_timezone_invalid:{self.timezone_name}") from exc
        start = _parse_day(self.coverage_start, "coverage_start")
        end = _parse_day(self.coverage_end, "coverage_end")
        if start > end:
            raise CalendarError("calendar_manifest_coverage_inverted")
        if not str(self.version or "").strip():
            raise CalendarError("calendar_manifest_version_missing")
        if self.fixture_class is not None and self.fixture_class != "SYNTHETIC_TECHNICAL":
            raise CalendarError(f"calendar_manifest_fixture_class_invalid:{self.fixture_class}")
        for raw in self.holidays:
            day = _parse_day(str(raw), "holiday")
            if day < start or day > end:
                raise CalendarError(f"calendar_manifest_holiday_out_of_coverage:{raw}")
        seen: set[date] = set()
        for item in self.partial_closes:
            day = _parse_day(item.day, "partial_close")
            if day in seen:
                raise CalendarError(f"calendar_manifest_partial_duplicate:{item.day}")
            seen.add(day)
            if day < start or day > end:
                raise CalendarError(f"calendar_manifest_partial_out_of_coverage:{item.day}")
            if day in self.holidays:
                raise CalendarError(f"calendar_manifest_partial_on_holiday:{item.day}")
            for value in (item.open_time, item.close_time, item.post_close_time):
                if value is not None:
                    _parse_time(value, "partial_close_time")
        for value, label in (
            (self.regular_open_time, "regular_open_time"),
            (self.regular_close_time, "regular_close_time"),
            (self.regular_post_close_time, "regular_post_close_time"),
        ):
            _parse_time(value, label)
        if _parse_time(self.regular_close_time, "regular_close_time") > _parse_time(
            self.regular_post_close_time, "regular_post_close_time"
        ):
            raise CalendarError("calendar_manifest_close_after_post_close")

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone_name)

    @property
    def coverage(self) -> tuple[date, date]:
        return (
            date.fromisoformat(self.coverage_start),
            date.fromisoformat(self.coverage_end),
        )

    def canonical_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schemaVersion": self.schema_version,
            "venue": self.venue,
            "timezone": self.timezone_name,
            "coverageStart": self.coverage_start,
            "coverageEnd": self.coverage_end,
            "holidays": sorted(self.holidays),
            "partialCloses": sorted(
                (item.to_dict() for item in self.partial_closes),
                key=lambda item: str(item["date"]),
            ),
            "regularOpenTime": self.regular_open_time,
            "regularCloseTime": self.regular_close_time,
            "regularPostCloseTime": self.regular_post_close_time,
            "version": self.version,
            "source": self.source,
            "sourceVersion": self.source_version,
            "provenance": _jsonable(self.provenance or {}),
            "fixtureClass": self.fixture_class,
            "provenanceComplete": bool(self.source and self.source_version and self.provenance),
        }
        return payload

    @property
    def digest(self) -> str:
        return calendar_manifest_digest(self)

    @property
    def sha256(self) -> str:
        return self.digest

    def descriptor(self) -> dict[str, Any]:
        """Descriptor estable para ``input_hash``/artefactos de replay."""
        return {
            "schemaVersion": self.schema_version,
            "venue": self.venue,
            "version": self.version,
            "digest": self.digest,
            "coverageStart": self.coverage_start,
            "coverageEnd": self.coverage_end,
            "fixtureClass": self.fixture_class,
        }

    def to_dict(self) -> dict[str, Any]:
        payload = self.canonical_payload()
        payload.pop("provenanceComplete", None)
        payload["digest"] = self.digest
        return payload

    def require_covered(self, day: date) -> None:
        start, end = self.coverage
        if day < start or day > end:
            raise CalendarCoverageError(
                f"calendar_date_out_of_coverage:{self.venue}:{day.isoformat()}:"
                f"{self.coverage_start}..{self.coverage_end}"
            )

    def partial_close_for(self, day: date) -> CalendarPartialClose | None:
        key = day.isoformat()
        for item in self.partial_closes:
            if item.day == key:
                return item
        return None

    def is_trading_day(self, day: date) -> bool:
        self.require_covered(day)
        if day.weekday() >= 5:
            return False
        return day.isoformat() not in self.holidays

    def session_bounds(self, day: date) -> tuple[time, time, time]:
        """``(open, close, post_close)`` efectivos de una sesión válida."""
        item = self.partial_close_for(day)
        open_t = _parse_time(
            item.open_time if item and item.open_time else self.regular_open_time,
            "open_time",
        )
        close_t = _parse_time(
            item.close_time if item and item.close_time else self.regular_close_time,
            "close_time",
        )
        if item and item.post_close_time:
            post_t = _parse_time(item.post_close_time, "post_close_time")
        elif item and item.close_time:
            # Un cierre parcial termina la sesión: tras ``close_time`` es POST.
            post_t = close_t
        else:
            post_t = _parse_time(self.regular_post_close_time, "post_close_time")
        if open_t >= close_t:
            raise CalendarError(f"calendar_session_bounds_invalid:{day.isoformat()}")
        return open_t, close_t, post_t

    def previous_trading_day(self, day: date) -> date:
        self.require_covered(day)
        candidate = day - timedelta(days=1)
        start, _ = self.coverage
        while candidate >= start:
            if candidate.weekday() < 5 and candidate.isoformat() not in self.holidays:
                return candidate
            candidate -= timedelta(days=1)
        raise CalendarCoverageError(
            f"calendar_previous_session_out_of_coverage:{self.venue}:{day.isoformat()}"
        )

    def trading_days(self, start: date, end: date) -> tuple[date, ...]:
        self.require_covered(start)
        self.require_covered(end)
        if start > end:
            raise CalendarError("calendar_range_invalid")
        out: list[date] = []
        current = start
        while current <= end:
            if current.weekday() < 5 and current.isoformat() not in self.holidays:
                out.append(current)
            current += timedelta(days=1)
        return tuple(out)

    def expected_last_daily_bar(self, as_of: datetime) -> date:
        now = _localize_aware(as_of, self.timezone, "as_of")
        day = now.date()
        self.require_covered(day)
        if not self.is_trading_day(day):
            return self.previous_trading_day(day)
        _open_t, _close_t, post_t = self.session_bounds(day)
        if now.time() < post_t:
            return self.previous_trading_day(day)
        return day

    def resolve_session_state(self, as_of: datetime) -> SessionState:
        now = _localize_aware(as_of, self.timezone, "as_of")
        day = now.date()
        self.require_covered(day)
        if not self.is_trading_day(day):
            return "CLOSED"
        open_t, _close_t, post_t = self.session_bounds(day)
        current = now.time().replace(tzinfo=None)
        if current < open_t:
            return "PRE"
        if current >= post_t:
            return "POST"
        return "OPEN"


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in sorted(value.items(), key=lambda p: str(p[0]))}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def _parse_day(raw: str, label: str) -> date:
    try:
        return date.fromisoformat(str(raw).strip()[:10])
    except ValueError as exc:
        raise CalendarError(f"calendar_{label}_invalid:{raw!r}") from exc


def _parse_time(raw: str, label: str) -> time:
    try:
        parsed = time.fromisoformat(str(raw).strip())
    except ValueError as exc:
        raise CalendarError(f"calendar_{label}_invalid:{raw!r}") from exc
    if parsed.tzinfo is not None:
        raise CalendarError(f"calendar_{label}_timezone_not_allowed:{raw!r}")
    return parsed


def _localize_aware(as_of: datetime, tz: ZoneInfo, label: str) -> datetime:
    if not isinstance(as_of, datetime):
        raise CalendarError(f"calendar_{label}_datetime_required")
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise CalendarError(f"calendar_{label}_timezone_required")
    return as_of.astimezone(tz)


def calendar_manifest_digest(manifest: MarketCalendarManifest) -> str:
    """SHA-256 determinista del manifiesto (excluye el propio digest)."""
    canonical = json.dumps(
        manifest.canonical_payload(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def manifest_to_dict(manifest: MarketCalendarManifest) -> dict[str, Any]:
    return manifest.to_dict()


def manifest_from_dict(raw: Mapping[str, Any]) -> MarketCalendarManifest:
    """Carga y valida un manifiesto; si trae digest debe coincidir."""
    if not isinstance(raw, Mapping):
        raise CalendarError("calendar_manifest_mapping_required")
    partials_raw = raw.get("partialCloses") or raw.get("partial_closes") or []
    partials: list[CalendarPartialClose] = []
    if not isinstance(partials_raw, Sequence) or isinstance(partials_raw, (str, bytes)):
        raise CalendarError("calendar_manifest_partial_closes_invalid")
    for item in partials_raw:
        if not isinstance(item, Mapping):
            raise CalendarError("calendar_manifest_partial_close_invalid")
        partials.append(
            CalendarPartialClose(
                day=str(item.get("date") or item.get("day") or "").strip(),
                open_time=_optional_text(item.get("openTime") or item.get("open_time")),
                close_time=_optional_text(item.get("closeTime") or item.get("close_time")),
                post_close_time=_optional_text(
                    item.get("postCloseTime") or item.get("post_close_time")
                ),
                reason=_optional_text(item.get("reason")),
            )
        )
    holidays_raw = raw.get("holidays") or []
    if not isinstance(holidays_raw, Sequence) or isinstance(holidays_raw, (str, bytes)):
        raise CalendarError("calendar_manifest_holidays_invalid")
    manifest = MarketCalendarManifest(
        venue=str(raw.get("venue") or "").strip().upper(),
        timezone_name=str(raw.get("timezone") or raw.get("timezoneName") or "").strip(),
        coverage_start=str(raw.get("coverageStart") or raw.get("coverage_start") or "").strip(),
        coverage_end=str(raw.get("coverageEnd") or raw.get("coverage_end") or "").strip(),
        holidays=tuple(str(day).strip()[:10] for day in holidays_raw),
        partial_closes=tuple(partials),
        regular_open_time=str(
            raw.get("regularOpenTime") or raw.get("regular_open_time") or "09:00"
        ),
        regular_close_time=str(
            raw.get("regularCloseTime") or raw.get("regular_close_time") or "17:30"
        ),
        regular_post_close_time=str(
            raw.get("regularPostCloseTime") or raw.get("regular_post_close_time") or "17:35"
        ),
        version=str(raw.get("version") or "").strip(),
        source=str(raw.get("source") or "").strip(),
        source_version=str(raw.get("sourceVersion") or raw.get("source_version") or "").strip(),
        provenance=dict(raw.get("provenance") or {}),
        fixture_class=(
            _optional_text(raw.get("fixtureClass") or raw.get("fixture_class"))
        ),
        schema_version=str(raw.get("schemaVersion") or CALENDAR_MANIFEST_SCHEMA_VERSION),
    )
    supplied_digest = _optional_text(raw.get("digest") or raw.get("sha256"))
    if supplied_digest is not None and supplied_digest != manifest.digest:
        raise CalendarError(
            f"calendar_manifest_digest_mismatch:expected={manifest.digest}:got={supplied_digest}"
        )
    return manifest


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def calendar_input_descriptor(
    manifests: Sequence[MarketCalendarManifest],
) -> dict[str, Any]:
    """Descriptor agregado y determinista para ``input_hash``/replay."""
    ordered = sorted(manifests, key=lambda item: (item.venue, item.version, item.digest))
    return {
        "schemaVersion": CALENDAR_MANIFEST_SCHEMA_VERSION,
        "calendars": [item.descriptor() for item in ordered],
        "digest": "sha256:"
        + hashlib.sha256(
            json.dumps(
                [item.descriptor() for item in ordered],
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest(),
    }


def resolve_exchange_timezone(exchange: str, country: str = "ES") -> ZoneInfo:
    key = exchange.upper()
    if key in _EXCHANGE_TIMEZONES:
        return _EXCHANGE_TIMEZONES[key]
    if country.upper() in ("ES", "PT", "FR", "DE", "IT", "NL", "BE"):
        return ZoneInfo("Europe/Madrid")
    if country.upper() in ("US", "CA"):
        return ZoneInfo("America/New_York")
    if country.upper() in ("GB", "UK"):
        return ZoneInfo("Europe/London")
    return ZoneInfo("UTC")


def _previous_trading_day(d: date) -> date:
    prev = d - timedelta(days=1)
    while prev.weekday() >= 5:
        prev -= timedelta(days=1)
    return prev


def expected_last_daily_bar(
    *,
    exchange: str,
    country: str = "ES",
    as_of: datetime | None = None,
    manifest: MarketCalendarManifest | None = None,
    allow_legacy: bool = False,
) -> date:
    """Última sesión diaria cuya vela debería existir en BD.

    Con ``manifest`` delega en la versión estricta (festivos, cierres parciales,
    cobertura y timezone fail-closed). Sin manifiesto falla cerrado salvo que el
    llamador declare explícitamente ``allow_legacy=True`` (solo tests/compat).
    """
    if manifest is not None:
        return expected_last_daily_bar_for_manifest(manifest, as_of=as_of)
    if not allow_legacy:
        raise CalendarError("calendar_manifest_required")
    tz = resolve_exchange_timezone(exchange, country)
    now = (as_of or datetime.now(tz)).astimezone(tz)

    if now.weekday() >= 5:
        session = now.date()
        while session.weekday() >= 5:
            session = _previous_trading_day(session)
        return session

    session = now.date()
    post_close = (
        now.hour > POST_CLOSE_HOUR
        or (now.hour == POST_CLOSE_HOUR and now.minute >= POST_CLOSE_MINUTE)
    )
    if not post_close:
        return _previous_trading_day(session)
    return session


def expected_last_daily_bar_for_manifest(
    manifest: MarketCalendarManifest,
    *,
    venue: str | None = None,
    as_of: datetime | None = None,
) -> date:
    """Versión estricta: venue debe coincidir y el instante debe tener zona."""
    if venue is not None and venue.strip().upper() != manifest.venue:
        raise CalendarCoverageError(
            f"calendar_venue_not_covered:{venue_prefix(venue)}:{manifest.venue}"
        )
    if as_of is None:
        raise CalendarError("calendar_as_of_required")
    return manifest.expected_last_daily_bar(as_of)


def venue_prefix(value: str) -> str:
    return str(value or "").strip().upper()


def resolve_session_state(
    *,
    exchange: str,
    country: str = "ES",
    as_of: datetime | None = None,
    manifest: MarketCalendarManifest | None = None,
    allow_legacy: bool = False,
) -> SessionState:
    """V1.47 — PRE / OPEN / POST / CLOSED. BREAK reservado (no implementado).

    Sin manifiesto falla cerrado salvo ``allow_legacy=True`` explícito.
    """
    if manifest is not None:
        return resolve_session_state_for_manifest(manifest, venue=exchange, as_of=as_of)
    if not allow_legacy:
        raise CalendarError("calendar_manifest_required")
    tz = resolve_exchange_timezone(exchange, country)
    now = (as_of or datetime.now(tz)).astimezone(tz)
    if now.weekday() >= 5:
        return "CLOSED"
    if now.hour < SESSION_OPEN_HOUR:
        return "PRE"
    post_close = (
        now.hour > POST_CLOSE_HOUR
        or (now.hour == POST_CLOSE_HOUR and now.minute >= POST_CLOSE_MINUTE)
    )
    if post_close:
        return "POST"
    return "OPEN"


def resolve_session_state_for_manifest(
    manifest: MarketCalendarManifest,
    *,
    venue: str | None = None,
    as_of: datetime | None = None,
) -> SessionState:
    """Resolución estricta de sesión con manifiesto versionado."""
    if venue is not None and venue.strip().upper() != manifest.venue:
        raise CalendarCoverageError(
            f"calendar_venue_not_covered:{venue_prefix(venue)}:{manifest.venue}"
        )
    if as_of is None:
        raise CalendarError("calendar_as_of_required")
    return manifest.resolve_session_state(as_of)


def session_is_open(state: SessionState) -> bool:
    return state == "OPEN"


def load_calendar_manifest_file(path: str | Path) -> MarketCalendarManifest:
    """Carga un manifiesto desde fichero exigiendo ``digest``/``sha256`` verificable."""
    manifest_path = Path(path)
    if not manifest_path.is_file():
        raise CalendarError(f"calendar_manifest_file_missing:{manifest_path}")
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CalendarError(f"calendar_manifest_file_invalid:{manifest_path}") from exc
    if not isinstance(raw, Mapping):
        raise CalendarError(f"calendar_manifest_mapping_required:{manifest_path}")
    if _optional_text(raw.get("digest") or raw.get("sha256")) is None:
        raise CalendarError(f"calendar_manifest_digest_required:{manifest_path}")
    return manifest_from_dict(raw)


def load_calendar_manifest_catalog(
    path: str | Path,
    *,
    allow_fixtures: bool = False,
) -> dict[str, MarketCalendarManifest]:
    """Carga un fichero o directorio de manifiestos por venue con validación estricta.

    En runtime (``allow_fixtures=False``) se rechazan manifiestos sintéticos y
    duplicados de venue. Un directorio vacío/ausente falla cerrado.
    """
    catalog_path = Path(path)
    if catalog_path.is_file():
        files = [catalog_path]
    elif catalog_path.is_dir():
        files = sorted(catalog_path.glob("*.json"))
    else:
        raise CalendarError(f"calendar_manifest_path_missing:{catalog_path}")
    if not files:
        raise CalendarError(f"calendar_manifest_catalog_empty:{catalog_path}")
    manifests: dict[str, MarketCalendarManifest] = {}
    for file_path in files:
        manifest = load_calendar_manifest_file(file_path)
        if not allow_fixtures and manifest.fixture_class is not None:
            raise CalendarError(
                f"calendar_manifest_fixture_not_allowed_in_runtime:{manifest.venue}"
            )
        if manifest.venue in manifests:
            raise CalendarError(f"calendar_manifest_duplicate_venue:{manifest.venue}")
        manifests[manifest.venue] = manifest
    return manifests


@dataclass(frozen=True, slots=True)
class MarketCalendarCatalog:
    """Catálogo inmutable de manifiestos por venue."""

    manifests: Mapping[str, MarketCalendarManifest]

    @classmethod
    def from_path(
        cls,
        path: str | Path,
        *,
        allow_fixtures: bool = False,
    ) -> MarketCalendarCatalog:
        return cls(
            manifests=load_calendar_manifest_catalog(
                path, allow_fixtures=allow_fixtures
            )
        )

    @property
    def venues(self) -> tuple[str, ...]:
        return tuple(sorted(self.manifests))

    def require(self, venue: str) -> MarketCalendarManifest:
        try:
            key = canonical_calendar_venue(venue)
        except CalendarError:
            key = venue_prefix(venue)
        if key not in self.manifests:
            # Compatibilidad directa con catálogos que ya usen el nombre canónico.
            raw_key = venue_prefix(venue)
            key = raw_key if raw_key in self.manifests else key
        found = self.manifests.get(key)
        if found is None:
            raise CalendarCoverageError(
                f"calendar_venue_not_covered:{key}:{','.join(self.venues)}"
            )
        return found

    def resolver(self) -> Callable[[str], MarketCalendarManifest]:
        return self.require


__all__ = [
    "CALENDAR_MANIFEST_SCHEMA_VERSION",
    "CALENDAR_VENUE_BY_EXCHANGE",
    "CALENDAR_VENUE_BY_YAHOO_SUFFIX",
    "CalendarCoverageError",
    "CalendarError",
    "CalendarPartialClose",
    "MarketCalendarCatalog",
    "MarketCalendarManifest",
    "POST_CLOSE_HOUR",
    "POST_CLOSE_MINUTE",
    "SESSION_OPEN_HOUR",
    "SessionState",
    "calendar_input_descriptor",
    "calendar_manifest_digest",
    "canonical_calendar_venue",
    "expected_last_daily_bar",
    "expected_last_daily_bar_for_manifest",
    "load_calendar_manifest_catalog",
    "load_calendar_manifest_file",
    "manifest_from_dict",
    "manifest_to_dict",
    "resolve_exchange_timezone",
    "resolve_session_state",
    "resolve_session_state_for_manifest",
    "session_is_open",
]

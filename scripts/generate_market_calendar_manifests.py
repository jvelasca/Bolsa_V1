#!/usr/bin/env python3
"""Genera y valida los manifiestos de calendario A-07 de ``config/market-calendars``.

Fuente: paquete ``exchange-calendars`` con versión pinneada (tooling de
generación, no dependencia de runtime). No se inventan festivos ni cierres
parciales: se derivan del horario oficial modelado por el paquete para cada
calendario de exchange.

Uso (en Linux/Docker para evitar bloqueos locales de DLLs):

    uv run --with exchange-calendars==4.13.4 python scripts/generate_market_calendar_manifests.py
    uv run --with exchange-calendars==4.13.4 python scripts/generate_market_calendar_manifests.py --check
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

REQUIRED_EXCHANGE_CALENDARS_VERSION = "4.13.4"
COVERAGE_START = date(2024, 1, 1)
COVERAGE_END = date(2027, 12, 31)
REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFESTS_DIR = REPO_ROOT / "config" / "market-calendars"

if str(REPO_ROOT / "packages" / "py" / "market" / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "packages" / "py" / "market" / "src"))

from bolsa_market.market_calendar import (  # noqa: E402
    CalendarPartialClose,
    MarketCalendarManifest,
    load_calendar_manifest_catalog,
    manifest_to_dict,
)

# (venue canónico, código exchange_calendars, timezone IANA, códigos equivalentes)
VENUES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("BME", "XMAD", "Europe/Madrid", ("XMAD",)),
    ("XETRA", "XETR", "Europe/Berlin", ("XETR",)),
    ("EURONEXT_PARIS", "XPAR", "Europe/Paris", ("XPAR",)),
    ("BORSA_ITALIANA", "XMIL", "Europe/Rome", ("XMIL",)),
    ("EURONEXT_AMSTERDAM", "XAMS", "Europe/Amsterdam", ("XAMS",)),
    ("EURONEXT_BRUSSELS", "XBRU", "Europe/Brussels", ("XBRU",)),
    ("NASDAQ_HELSINKI", "XHEL", "Europe/Helsinki", ("XHEL",)),
    # En BD los valores US no distinguished NYSE/NASDAQ (exchange UNKNOWN/NYQ).
    # XNYS y XNAS tienen sesiones y cierres idénticos en 2024-2027 (comprobado
    # por el validador con ``--check``); se usa XNYS como calendario canónico US.
    ("US", "XNYS", "America/New_York", ("XNYS", "XNAS")),
)


def _local_hhmm(timestamp: Any, tz_name: str) -> str:
    local = timestamp.tz_convert(ZoneInfo(tz_name))
    return local.strftime("%H:%M")


def _post_close_hhmm(regular_close: str, minutes: int = 5) -> str:
    close_t = time.fromisoformat(regular_close)
    dt = datetime.combine(date(2000, 1, 1), close_t) + timedelta(minutes=minutes)
    return dt.strftime("%H:%M")


def build_manifest(
    venue: str,
    calendar_code: str,
    tz_name: str,
    equivalent_codes: tuple[str, ...],
    *,
    xc_version: str,
) -> MarketCalendarManifest:
    import exchange_calendars as xc  # noqa: PLC0415

    if xc_version != REQUIRED_EXCHANGE_CALENDARS_VERSION:
        raise SystemExit(
            "exchange-calendars version mismatch: "
            f"required=={REQUIRED_EXCHANGE_CALENDARS_VERSION}, got=={xc_version}"
        )
    calendar = xc.get_calendar(
        calendar_code,
        start=COVERAGE_START.isoformat(),
        end=COVERAGE_END.isoformat(),
    )
    schedule = calendar.schedule
    session_dates = {idx.date() for idx in schedule.index}
    opens: list[str] = []
    closes: list[str] = []
    partials: list[CalendarPartialClose] = []
    raw_rows: list[tuple[date, str, str]] = []
    for idx, row in schedule.iterrows():
        day = idx.date()
        open_local = _local_hhmm(row["open"], tz_name)
        close_local = _local_hhmm(row["close"], tz_name)
        opens.append(open_local)
        closes.append(close_local)
        raw_rows.append((day, open_local, close_local))
    regular_open = Counter(opens).most_common(1)[0][0]
    regular_close = Counter(closes).most_common(1)[0][0]
    for day, open_local, close_local in raw_rows:
        open_changed = open_local != regular_open
        close_changed = close_local != regular_close
        if not open_changed and not close_changed:
            continue
        if open_changed and close_changed:
            reason = "exchange_calendars:special_session"
        elif open_changed:
            reason = "exchange_calendars:special_open"
        else:
            reason = "exchange_calendars:special_close"
        partials.append(
            CalendarPartialClose(
                day=day.isoformat(),
                open_time=open_local if open_changed else None,
                close_time=close_local if close_changed else None,
                reason=reason,
            )
        )

    holidays: list[str] = []
    cursor = COVERAGE_START
    while cursor <= COVERAGE_END:
        if cursor.weekday() < 5 and cursor not in session_dates:
            holidays.append(cursor.isoformat())
        cursor += timedelta(days=1)

    provenance: dict[str, Any] = {
        "generator": "scripts/generate_market_calendar_manifests.py",
        "provider": "exchange-calendars",
        "packageVersion": xc_version,
        "calendarCode": calendar_code,
        "scheduleSource": (
            f"exchange_calendars.get_calendar({calendar_code!r}, "
            f"start={COVERAGE_START.isoformat()!r}, end={COVERAGE_END.isoformat()!r})"
        ),
        "regularHoursDerivedFrom": "mode of local open/close times across coverage",
        "partialClosesDerivedFrom": "sessions whose local open/close differ from regular hours",
        "holidaysDerivedFrom": "weekdays in coverage absent from exchange schedule",
        "equivalentCalendarCodes": list(equivalent_codes),
        "timezone": tz_name,
    }
    return MarketCalendarManifest(
        venue=venue,
        timezone_name=tz_name,
        coverage_start=COVERAGE_START.isoformat(),
        coverage_end=COVERAGE_END.isoformat(),
        holidays=tuple(holidays),
        partial_closes=tuple(partials),
        regular_open_time=regular_open,
        regular_close_time=regular_close,
        regular_post_close_time=_post_close_hhmm(regular_close),
        version=f"ec-{REQUIRED_EXCHANGE_CALENDARS_VERSION}-2024-2027",
        source="exchange-calendars",
        source_version=f"exchange-calendars=={xc_version} ({calendar_code})",
        provenance=provenance,
    )


def _verify_equivalent_codes(
    calendar_code: str,
    equivalent_codes: tuple[str, ...],
    tz_name: str,
) -> None:
    import exchange_calendars as xc  # noqa: PLC0415

    base = xc.get_calendar(
        calendar_code,
        start=COVERAGE_START.isoformat(),
        end=COVERAGE_END.isoformat(),
    ).schedule
    for other_code in equivalent_codes:
        if other_code == calendar_code:
            continue
        other = xc.get_calendar(
            other_code,
            start=COVERAGE_START.isoformat(),
            end=COVERAGE_END.isoformat(),
        ).schedule
        if not base.index.equals(other.index):
            raise SystemExit(
                f"calendar equivalence mismatch sessions: {calendar_code} vs {other_code}"
            )
        for idx in base.index:
            if _local_hhmm(base.at[idx, "open"], tz_name) != _local_hhmm(
                other.at[idx, "open"], tz_name
            ) or _local_hhmm(base.at[idx, "close"], tz_name) != _local_hhmm(
                other.at[idx, "close"], tz_name
            ):
                raise SystemExit(
                    f"calendar equivalence mismatch hours: {calendar_code} vs {other_code} on {idx.date()}"
                )


def _desired_payloads() -> dict[str, tuple[Path, dict[str, Any]]]:
    import exchange_calendars as xc  # noqa: PLC0415

    out: dict[str, tuple[Path, dict[str, Any]]] = {}
    for venue, code, tz_name, equivalents in VENUES:
        _verify_equivalent_codes(code, equivalents, tz_name)
        manifest = build_manifest(
            venue,
            code,
            tz_name,
            equivalents,
            xc_version=xc.__version__,
        )
        path = MANIFESTS_DIR / f"{venue.lower()}.json"
        out[venue] = (path, manifest_to_dict(manifest))
    return out


def _serialize(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="No escribe: verifica que los manifiestos existentes coinciden con la fuente.",
    )
    args = parser.parse_args()
    desired = _desired_payloads()
    if args.check:
        failures: list[str] = []
        for venue, (path, payload) in desired.items():
            if not path.is_file():
                failures.append(f"missing:{path}")
                continue
            actual_text = path.read_text(encoding="utf-8")
            if actual_text != _serialize(payload):
                failures.append(f"mismatch:{path}")
        expected_files = {path.name for path, _ in desired.values()}
        actual_files = {p.name for p in MANIFESTS_DIR.glob("*.json")}
        extra = sorted(actual_files - expected_files)
        if extra:
            failures.append("unexpected_files:" + ",".join(extra))
        if failures:
            print("calendar manifests check FAILED:")
            for failure in failures:
                print(f"  - {failure}")
            return 1
        catalog = load_calendar_manifest_catalog(MANIFESTS_DIR)
        missing = sorted(set(desired) - set(catalog))
        if missing:
            print("calendar manifests check FAILED: catalog missing " + ",".join(missing))
            return 1
        print(
            f"calendar manifests check OK: {len(catalog)} venues "
            f"({', '.join(sorted(catalog))})"
        )
        return 0

    MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)
    for venue, (path, payload) in desired.items():
        path.write_text(_serialize(payload), encoding="utf-8")
        print(f"wrote {path.relative_to(REPO_ROOT)} ({venue}, digest={payload['digest']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Libro operativo por cuenta virtual (MANUAL / SEMI / AUTO).

SoT: ``settings_json.operatingBook``. Independiente de comisiones/fiscal.
"""

from __future__ import annotations

from typing import Any, Literal

OperatingBookMode = Literal["manual", "semi", "auto"]
CountryPrefer = Literal["home_first", "europe_first", "global_ok"]

OPERATING_BOOK_KEY = "operatingBook"
MAX_OPEN_MIN = 1
MAX_OPEN_MAX = 40
SIZE_PCT_MIN = 1
SIZE_PCT_MAX = 100


def default_operating_book() -> dict[str, Any]:
    return {
        "mode": "semi",
        "autoArmed": False,
        "autoArmedAt": None,
        "maxOpenPositions": 10,
        "defaultSizePctOfCash": 10,
        "countryPrefer": "home_first",
    }


def _clamp_int(value: Any, min_v: int, max_v: int, fallback: int) -> int:
    try:
        n = int(round(float(value)))
    except (TypeError, ValueError):
        return fallback
    return max(min_v, min(max_v, n))


def normalize_operating_book(raw: Any) -> dict[str, Any]:
    d = default_operating_book()
    if not isinstance(raw, dict):
        return d
    mode_raw = raw.get("mode")
    mode: OperatingBookMode = (
        mode_raw if mode_raw in {"manual", "semi", "auto"} else "semi"
    )
    auto_armed = bool(raw.get("autoArmed")) and mode == "auto"
    country_raw = raw.get("countryPrefer")
    country: CountryPrefer = (
        country_raw
        if country_raw in {"home_first", "europe_first", "global_ok"}
        else "home_first"
    )
    armed_at = raw.get("autoArmedAt")
    return {
        "mode": "semi" if mode == "auto" and not auto_armed else mode,
        "autoArmed": auto_armed,
        "autoArmedAt": armed_at if auto_armed and isinstance(armed_at, str) else None,
        "maxOpenPositions": _clamp_int(
            raw.get("maxOpenPositions", d["maxOpenPositions"]),
            MAX_OPEN_MIN,
            MAX_OPEN_MAX,
            10,
        ),
        "defaultSizePctOfCash": _clamp_int(
            raw.get("defaultSizePctOfCash", d["defaultSizePctOfCash"]),
            SIZE_PCT_MIN,
            SIZE_PCT_MAX,
            10,
        ),
        "countryPrefer": country,
    }


def operating_book_from_settings(settings: dict[str, Any] | None) -> dict[str, Any] | None:
    """None = aún no persistido (migración suave desde el navegador)."""
    if not settings or OPERATING_BOOK_KEY not in settings:
        return None
    return normalize_operating_book(settings.get(OPERATING_BOOK_KEY))


def operating_book_is_virtual_auto(book: dict[str, Any] | None) -> bool:
    if not book:
        return False
    return book.get("mode") == "auto" and book.get("autoArmed") is True

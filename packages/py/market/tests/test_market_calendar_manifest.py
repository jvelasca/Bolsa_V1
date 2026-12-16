from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from bolsa_market.market_calendar import (
    CalendarCoverageError,
    CalendarError,
    MarketCalendarCatalog,
    MarketCalendarManifest,
    calendar_input_descriptor,
    expected_last_daily_bar,
    load_calendar_manifest_file,
    manifest_from_dict,
    manifest_to_dict,
    resolve_session_state,
)

FIXTURES = Path(__file__).resolve().parents[4] / "tests" / "fixtures" / "auto-wave1"


def _raw_manifest() -> dict:
    return json.loads((FIXTURES / "calendar.json").read_text(encoding="utf-8-sig"))


def _manifest() -> MarketCalendarManifest:
    return manifest_from_dict(_raw_manifest())


def test_manifest_roundtrip_and_digest_determinism() -> None:
    manifest = _manifest()
    assert manifest.digest == _manifest().digest
    payload = manifest_to_dict(manifest)
    restored = manifest_from_dict(payload)
    assert restored.digest == manifest.digest
    assert restored.version == "bme-synthetic-2026.1"
    assert restored.fixture_class == "SYNTHETIC_TECHNICAL"
    assert payload["digest"] == manifest.digest


def test_manifest_tampered_digest_rejected() -> None:
    raw = _raw_manifest()
    raw["digest"] = "sha256:" + "0" * 64
    with pytest.raises(CalendarError, match="calendar_manifest_digest_mismatch"):
        manifest_from_dict(raw)


def test_manifest_requires_source_and_provenance() -> None:
    raw = _raw_manifest()
    raw["source"] = ""
    with pytest.raises(CalendarError):
        manifest_from_dict(raw)
    raw = _raw_manifest()
    raw["provenance"] = None
    with pytest.raises(CalendarError):
        manifest_from_dict(raw)


def test_unknown_timezone_fails_closed() -> None:
    raw = _raw_manifest()
    raw["timezone"] = "Mars/Olympus"
    with pytest.raises(CalendarError, match="calendar_manifest_timezone_invalid"):
        manifest_from_dict(raw)


def test_weekday_holiday_is_not_session() -> None:
    manifest = _manifest()
    holiday = date(2026, 1, 19)  # lunes festivo sintético
    assert holiday.weekday() < 5
    assert manifest.is_trading_day(holiday) is False
    assert holiday not in manifest.trading_days(date(2026, 1, 16), date(2026, 1, 20))


def test_partial_close_changes_session_bounds_and_state() -> None:
    manifest = _manifest()
    day = date(2026, 1, 30)
    assert manifest.is_trading_day(day) is True
    assert manifest.session_bounds(day) == (
        manifest.session_bounds(date(2026, 1, 29))[0],
        datetime.strptime("14:00", "%H:%M").time(),
        datetime.strptime("14:00", "%H:%M").time(),
    )
    # 14:30 en día de cierre parcial ya es POST (antes del cierre regular 17:30).
    after_partial = datetime(2026, 1, 30, 14, 30, tzinfo=ZoneInfo("Europe/Madrid"))
    assert resolve_session_state(exchange="BME", as_of=after_partial, manifest=manifest) == "POST"
    assert expected_last_daily_bar(
        exchange="BME", as_of=after_partial, manifest=manifest
    ) == date(2026, 1, 30)


def test_dst_transition_respected() -> None:
    raw = _raw_manifest()
    raw["coverageEnd"] = "2026-12-31"
    manifest = manifest_from_dict(raw)
    # 2026-03-29 cambia horario en Europa (CET->CEST). 07:30 UTC es 08:30 local
    # el viernes 27 (PRE) y 09:30 local el lunes 30 (OPEN).
    before_dst = datetime(2026, 3, 27, 7, 30, tzinfo=ZoneInfo("UTC"))
    after_dst = datetime(2026, 3, 30, 7, 30, tzinfo=ZoneInfo("UTC"))
    assert resolve_session_state(exchange="BME", as_of=before_dst, manifest=manifest) == "PRE"
    assert resolve_session_state(exchange="BME", as_of=after_dst, manifest=manifest) == "OPEN"


def test_out_of_coverage_fails_closed() -> None:
    manifest = _manifest()
    with pytest.raises(CalendarCoverageError):
        manifest.is_trading_day(date(2026, 4, 1))
    with pytest.raises(CalendarCoverageError):
        expected_last_daily_bar(
            exchange="BME",
            as_of=datetime(2026, 4, 1, 18, 0, tzinfo=ZoneInfo("Europe/Madrid")),
            manifest=manifest,
        )


def test_previous_trading_day_skips_weekend_and_holiday() -> None:
    manifest = _manifest()
    assert manifest.previous_trading_day(date(2026, 1, 20)) == date(2026, 1, 16)
    assert manifest.previous_trading_day(date(2026, 1, 19)) == date(2026, 1, 16)


def test_input_descriptor_changes_with_manifest() -> None:
    first = _manifest()
    raw = _raw_manifest()
    raw.pop("digest", None)
    raw["holidays"] = ["2026-01-19", "2026-02-16"]
    second = manifest_from_dict(raw)
    assert first.digest != second.digest
    assert calendar_input_descriptor([first]) != calendar_input_descriptor([second])
    assert calendar_input_descriptor([first])["digest"] == calendar_input_descriptor([first])["digest"]


def test_fixture_class_cannot_be_historical() -> None:
    raw = _raw_manifest()
    raw["fixtureClass"] = "HISTORICAL"
    with pytest.raises(CalendarError, match="fixture_class_invalid"):
        manifest_from_dict(raw)


def test_file_loader_verifies_digest_and_runtime_catalog_rejects_fixture(
    tmp_path: Path,
) -> None:
    payload = manifest_to_dict(_manifest())
    path = tmp_path / "bme.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    loaded = load_calendar_manifest_file(path)
    assert loaded.digest == _manifest().digest
    assert loaded.venue == "BME"
    with pytest.raises(CalendarError, match="fixture_not_allowed_in_runtime"):
        MarketCalendarCatalog.from_path(tmp_path)
    catalog = MarketCalendarCatalog.from_path(tmp_path, allow_fixtures=True)
    assert catalog.require("BME").digest == loaded.digest
    with pytest.raises(CalendarCoverageError):
        catalog.require("NOPE")


def test_file_loader_rejects_missing_or_tampered_digest(tmp_path: Path) -> None:
    payload = manifest_to_dict(_manifest())
    payload.pop("digest", None)
    missing = tmp_path / "missing-digest.json"
    missing.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CalendarError, match="calendar_manifest_digest_required"):
        load_calendar_manifest_file(missing)
    tampered = manifest_to_dict(_manifest())
    tampered["holidays"] = ["2026-01-01"]
    tampered_path = tmp_path / "tampered.json"
    tampered_path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(CalendarError, match="calendar_manifest_digest_mismatch"):
        load_calendar_manifest_file(tampered_path)

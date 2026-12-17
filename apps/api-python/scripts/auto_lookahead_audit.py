#!/usr/bin/env python3
"""A-10 — auditoría CLI de causalidad / ausencia de look-ahead AUTO.

Modos:
* Fixture hermético (por defecto): muta el futuro de barras, observaciones
  sectoriales, calendario e indicadores sobre copias en memoria y exige que la
  evaluación hasta el corte no cambie (ni en el fixture limpio haya datos
  posteriores declarados al corte).
* ``--db``: lee la BD aislada en transacción READ ONLY (sin migraciones).

Salida: envoltura JSON determinista con ``evidenceHash`` y fecha UTC externa;
exit ``0`` solo si ``overall == PASS`` y ``2`` en cualquier otro caso.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _auto_audit_common as audit_common  # noqa: E402

_SPECS: tuple[tuple[str, dict[str, Any]], ...] = (
    ("sma", {"period": 5}),
    ("ema", {"period": 5}),
    ("rsi", {"period": 14}),
    ("macd", {"fastPeriod": 12, "slowPeriod": 26}),
)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Auditoría CLI read-only de look-ahead AUTO"
    )
    audit_common.add_common_audit_arguments(parser)
    return parser.parse_args(argv)


def _hash_obj(value: Any) -> str:
    canonical = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _failure_report(
    *,
    check_id: str,
    expected: str,
    message: str,
    inputs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return audit_common.auto_report(
        audit="auto_lookahead",
        checks=[
            audit_common.make_check(
                check_id,
                "FAIL",
                expected=expected,
                observed=message,
                evidence={"error": message},
            )
        ],
        inputs=inputs or {"inputHash": None},
        issues=[message],
    )


def _parse_ts(raw: Any) -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def _bars_from_rows(rows: Sequence[Mapping[str, Any]]) -> list[Any]:
    from bolsa_analytics.indicators.compute import OhlcvBar

    out: list[OhlcvBar] = []
    for row in rows:
        close = float(row.get("close"))
        out.append(
            OhlcvBar(
                timestamp=str(row.get("timestamp") or ""),
                open=float(row.get("open", close)),
                high=float(row.get("high", close)),
                low=float(row.get("low", close)),
                close=close,
                volume=float(row.get("volume", 0.0)),
            )
        )
    return out


def _series_rows(raw_cases: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = raw_cases.get("series")
    if not isinstance(rows, list) or not rows:
        raise ValueError("indicators_series_missing")
    out: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"indicators_series_row_invalid:{index}")
        out.append(dict(row))
    return out


def _indicator_points(
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, list[tuple[str, float]]]:
    from bolsa_analytics.indicators.compute import IndicatorSpecInput, compute_spec

    bars = _bars_from_rows(rows)
    out: dict[str, list[tuple[str, float]]] = {}
    for definition_id, params in _SPECS:
        result = compute_spec(
            bars, IndicatorSpecInput(definition_id=definition_id, parameters=params)
        )
        for line in result.lines:
            out[f"{definition_id}:{line.key}"] = [
                (point.timestamp, float(point.value)) for point in line.points
            ]
    return out


def _prefix_matches(
    left: Mapping[str, list[tuple[str, float]]],
    right: Mapping[str, list[tuple[str, float]]],
    *,
    cutoff_timestamp: str,
) -> bool:
    if set(left.keys()) != set(right.keys()):
        return False
    for key in left:
        lvals = [item for item in left[key] if item[0] <= cutoff_timestamp]
        rvals = [item for item in right[key] if item[0] <= cutoff_timestamp]
        if lvals != rvals:
            return False
    return True


def _check_bars(
    fixtures_dir: Path,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    raw = audit_common.require_synthetic_fixture(
        audit_common.load_fixture_json(fixtures_dir, "ohlcv_clean.json"),
        "ohlcv_clean",
    )
    bars_map = raw.get("bars")
    if not isinstance(bars_map, dict) or not bars_map:
        raise ValueError("ohlcv_clean_bars_missing")
    as_of = _parse_ts(raw.get("asOf"))
    if as_of is None:
        raise ValueError("ohlcv_clean_as_of_invalid")
    checks: list[dict[str, Any]] = []
    issues: list[str] = []
    per_instrument: dict[str, Any] = {}
    for instrument_id in sorted(bars_map):
        rows = bars_map[instrument_id]
        if not isinstance(rows, list) or len(rows) < 12:
            issue = f"bars_insufficient:{instrument_id}"
            issues.append(issue)
            checks.append(
                audit_common.make_check(
                    f"AUTO-LA-BARS-{instrument_id}-FUTURE",
                    "FAIL",
                    expected="barras limpias sin fechas posteriores al corte",
                    observed=issue,
                    evidence={"instrumentId": instrument_id, "issues": [issue]},
                )
            )
            continue
        future_rows: list[int] = []
        invalid_rows: list[int] = []
        for index, row in enumerate(rows):
            ts = _parse_ts(row.get("timestamp") if isinstance(row, dict) else None)
            if ts is None:
                invalid_rows.append(index)
            elif ts > as_of:
                future_rows.append(index)
        base_points = _indicator_points(rows)
        truncated_points = _indicator_points(rows[: max(1, len(rows) - 5)])
        cutoff_index = max(1, len(rows) - 5)
        cutoff_ts_trunc = str(rows[cutoff_index - 1].get("timestamp"))
        truncated_ok = _prefix_matches(
            base_points, truncated_points, cutoff_timestamp=cutoff_ts_trunc
        )
        mutated = copy.deepcopy(rows)
        for index in range(cutoff_index, len(mutated)):
            row = mutated[index]
            if not isinstance(row, dict):
                continue
            orig_close = float(row.get("close", 1.0))
            for field_name in ("open", "high", "low", "close"):
                row[field_name] = round(orig_close * 97.0 + 123.45, 4)
            row["volume"] = 999_999_999
        mutated_points = _indicator_points(mutated)
        mutation_ok = _prefix_matches(
            base_points, mutated_points, cutoff_timestamp=cutoff_ts_trunc
        )
        future_ok = not future_rows and not invalid_rows
        bar_issues: list[str] = []
        if not future_ok:
            bar_issues.append(
                f"future_or_invalid_bars:future={future_rows[:12]} invalid={invalid_rows[:12]}"
            )
        if not truncated_ok:
            bar_issues.append("truncation_changed_prefix_points")
        if not mutation_ok:
            bar_issues.append("future_mutation_changed_prefix_points")
        if bar_issues:
            issues.extend(f"bars:{instrument_id}:{item}" for item in bar_issues)
        per_instrument[instrument_id] = {
            "bars": len(rows),
            "cutoffIndex": cutoff_index,
            "cutoffTimestamp": cutoff_ts_trunc,
            "asOf": str(raw.get("asOf")),
            "futureRows": future_rows,
            "invalidRows": invalid_rows,
            "truncationInvariant": truncated_ok,
            "futureMutationInvariant": mutation_ok,
            "issues": bar_issues,
        }
        checks.append(
            audit_common.make_check(
                f"AUTO-LA-BARS-{instrument_id}-FUTURE",
                "PASS" if future_ok else "FAIL",
                expected="sin barras futuras/inválidas respecto a asOf del fixture",
                observed=(
                    "sin barras futuras"
                    if future_ok
                    else f"future={future_rows} invalid={invalid_rows}"
                ),
                evidence={
                    "instrumentId": instrument_id,
                    "asOf": raw.get("asOf"),
                    "futureRows": future_rows,
                    "invalidRows": invalid_rows,
                },
            )
        )
        checks.append(
            audit_common.make_check(
                f"AUTO-LA-BARS-{instrument_id}-MUTATION",
                "PASS" if truncated_ok and mutation_ok else "FAIL",
                expected="truncar o mutar barras futuras no altera indicadores hasta el corte",
                observed=(
                    "prefijo invariante"
                    if truncated_ok and mutation_ok
                    else f"truncation={truncated_ok} mutation={mutation_ok}"
                ),
                evidence=per_instrument[instrument_id],
            )
        )
    return checks, issues, {"asOf": raw.get("asOf"), "instruments": per_instrument}


def _select_sector(rows: Sequence[Mapping[str, Any]], cutoff: str) -> dict[str, str]:
    selected: dict[str, str] = {}
    selected_date: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        instrument_id = str(row.get("instrumentId") or "").strip()
        as_of = str(row.get("asOf") or "").strip()[:10]
        sector = str(row.get("sector") or "").strip()
        if not instrument_id or not as_of or not sector:
            continue
        if as_of > cutoff:
            continue
        if as_of >= selected_date.get(instrument_id, ""):
            selected_date[instrument_id] = as_of
            selected[instrument_id] = sector
    return selected


def _check_sector(
    fixtures_dir: Path,
    cutoff_day: str,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    raw = audit_common.require_synthetic_fixture(
        audit_common.load_fixture_json(fixtures_dir, "identity_chain.json"),
        "identity_chain",
    )
    rows = raw.get("sectorObservations")
    if not isinstance(rows, list) or not rows:
        raise ValueError("sector_observations_missing")
    base = _select_sector(rows, cutoff_day)
    fixture_future = sorted(
        str(row.get("asOf"))
        for row in rows
        if isinstance(row, Mapping) and str(row.get("asOf") or "")[:10] > cutoff_day
    )
    mutated_rows = copy.deepcopy(rows)
    for instrument_id in sorted(base):
        mutated_rows.append(
            {
                "instrumentId": instrument_id,
                "sector": "SYNTHETIC_FUTURE_MUTATION",
                "asOf": (date.fromisoformat(cutoff_day) + timedelta(days=1)).isoformat(),
            }
        )
    mutated = _select_sector(mutated_rows, cutoff_day)
    mutation_ok = base == mutated
    future_ok = not fixture_future
    issues: list[str] = []
    if not future_ok:
        issues.append(f"sector_future_observations_in_fixture:{fixture_future}")
    if not mutation_ok:
        issues.append("sector_future_mutation_changed_cutoff_selection")
    checks = [
        audit_common.make_check(
            "AUTO-LA-SECTOR-CAUSALITY",
            "PASS" if future_ok and mutation_ok else "FAIL",
            expected="selección sectorial PIT <= corte invariante ante mutación futura",
            observed=(
                "selección PIT invariante"
                if future_ok and mutation_ok
                else f"fixtureFuture={fixture_future} mutation={mutation_ok}"
            ),
            evidence={
                "cutoff": cutoff_day,
                "selected": base,
                "fixtureFutureDates": fixture_future,
                "mutationInvariant": mutation_ok,
            },
        )
    ]
    return checks, issues, {
        "cutoff": cutoff_day,
        "selected": base,
        "fixtureFutureDates": fixture_future,
        "mutationInvariant": mutation_ok,
    }


def _check_calendar(
    fixtures_dir: Path,
    cutoff_day: str,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    from bolsa_market.market_calendar import (
        expected_last_daily_bar_for_manifest,
        manifest_from_dict,
    )

    raw = audit_common.require_synthetic_fixture(
        audit_common.load_fixture_json(fixtures_dir, "calendar.json"),
        "calendar",
    )
    manifest = manifest_from_dict(raw)
    cutoff_date = date.fromisoformat(cutoff_day)
    cutoff_instant = datetime.fromisoformat(f"{cutoff_day}T23:59:59+01:00")
    if not manifest.coverage_start <= cutoff_day <= manifest.coverage_end:
        issue = f"calendar_cutoff_out_of_coverage:{cutoff_day}"
        return (
            [
                audit_common.make_check(
                    "AUTO-LA-CAL-MUTATION",
                    "FAIL",
                    expected="corte dentro de cobertura del calendario",
                    observed=issue,
                    evidence={"error": issue},
                )
            ],
            [issue],
            {"error": issue},
        )
    base_days = manifest.trading_days(date.fromisoformat(manifest.coverage_start), cutoff_date)
    base_last = expected_last_daily_bar_for_manifest(manifest, as_of=cutoff_instant)
    mutated_raw = copy.deepcopy(raw)
    new_holiday = manifest.coverage_end
    holidays = mutated_raw.get("holidays")
    if not isinstance(holidays, list):
        holidays = []
    if new_holiday not in holidays:
        holidays.append(new_holiday)
    mutated_raw["holidays"] = holidays
    mutated_manifest = manifest_from_dict(mutated_raw)
    mutated_days = mutated_manifest.trading_days(
        date.fromisoformat(mutated_manifest.coverage_start), cutoff_date
    )
    mutated_last = expected_last_daily_bar_for_manifest(mutated_manifest, as_of=cutoff_instant)
    days_ok = base_days == mutated_days
    last_ok = base_last == mutated_last
    issues: list[str] = []
    if not days_ok:
        issues.append("calendar_future_mutation_changed_past_sessions")
    if not last_ok:
        issues.append("calendar_future_mutation_changed_expected_last_bar")
    checks = [
        audit_common.make_check(
            "AUTO-LA-CAL-MUTATION",
            "PASS" if days_ok and last_ok else "FAIL",
            expected="mutar el futuro del calendario (festivo posterior) no cambia sesiones hasta corte",
            observed=(
                f"sessions<=cutoff={len(base_days)} expectedLast={base_last.isoformat()}"
                if days_ok and last_ok
                else f"daysInvariant={days_ok} lastInvariant={last_ok}"
            ),
            evidence={
                "venue": manifest.venue,
                "version": manifest.version,
                "digest": manifest.digest,
                "mutatedDigest": mutated_manifest.digest,
                "cutoff": cutoff_day,
                "sessionsUntilCutoff": len(base_days),
                "expectedLastDailyBar": base_last.isoformat(),
                "futureHolidayMutated": new_holiday,
                "daysInvariant": days_ok,
                "lastInvariant": last_ok,
            },
        )
    ]
    return checks, issues, {
        "venue": manifest.venue,
        "version": manifest.version,
        "digest": manifest.digest,
        "mutatedDigest": mutated_manifest.digest,
        "daysInvariant": days_ok,
        "lastInvariant": last_ok,
    }


def _check_indicator_cases(
    fixtures_dir: Path,
    cutoff_day: str,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    raw = audit_common.require_synthetic_fixture(
        audit_common.load_fixture_json(fixtures_dir, "indicators_cases.json"),
        "indicators_cases",
    )
    rows = _series_rows(raw)
    future_rows: list[int] = []
    invalid_rows: list[int] = []
    for index, row in enumerate(rows):
        ts = _parse_ts(row.get("timestamp"))
        if ts is None:
            invalid_rows.append(index)
        elif ts.date() > date.fromisoformat(cutoff_day):
            future_rows.append(index)
    cutoff_index = max(1, len(rows) - 5)
    cutoff_ts = str(rows[cutoff_index - 1].get("timestamp"))
    base_points = _indicator_points(rows)
    truncated_points = _indicator_points(rows[:cutoff_index])
    truncation_ok = _prefix_matches(
        base_points, truncated_points, cutoff_timestamp=cutoff_ts
    )
    mutated = copy.deepcopy(rows)
    for index in range(cutoff_index, len(mutated)):
        close = float(mutated[index].get("close", 1.0))
        mutated[index]["close"] = round(close * 131.0 + 77.7, 4)
        mutated[index]["volume"] = 888_888_888
    mutated_points = _indicator_points(mutated)
    mutation_ok = _prefix_matches(
        base_points, mutated_points, cutoff_timestamp=cutoff_ts
    )
    appended = copy.deepcopy(rows)
    last_ts = _parse_ts(rows[-1].get("timestamp"))
    if last_ts is not None:
        for step in range(1, 6):
            next_ts = last_ts + timedelta(days=step)
            appended.append(
                {
                    "timestamp": next_ts.isoformat(),
                    "close": 999_999.0 + step,
                    "volume": 777_777_777,
                }
            )
    appended_points = _indicator_points(appended)
    append_ok = _prefix_matches(
        base_points, appended_points, cutoff_timestamp=str(rows[-1].get("timestamp"))
    )
    future_ok = not future_rows and not invalid_rows
    issues: list[str] = []
    if not future_ok:
        issues.append(
            f"indicator_series_future_or_invalid:future={future_rows} invalid={invalid_rows}"
        )
    if not truncation_ok:
        issues.append("indicator_truncation_changed_prefix")
    if not mutation_ok:
        issues.append("indicator_future_mutation_changed_prefix")
    if not append_ok:
        issues.append("indicator_future_append_changed_prefix")
    ok = future_ok and truncation_ok and mutation_ok and append_ok
    checks = [
        audit_common.make_check(
            "AUTO-LA-INDICATORS-MUTATION",
            "PASS" if ok else "FAIL",
            expected="indicadores causales: truncar/append/mutar futuro no cambia el prefijo",
            observed=(
                f"points={len(base_points)} invariantes"
                if ok
                else f"future={future_ok} trunc={truncation_ok} mutate={mutation_ok} append={append_ok}"
            ),
            evidence={
                "cutoffIndex": cutoff_index,
                "cutoffTimestamp": cutoff_ts,
                "seriesLength": len(rows),
                "futureRows": future_rows,
                "invalidRows": invalid_rows,
                "truncationInvariant": truncation_ok,
                "futureMutationInvariant": mutation_ok,
                "futureAppendInvariant": append_ok,
                "specs": [f"{definition_id}:{params}" for definition_id, params in _SPECS],
            },
        )
    ]
    return checks, issues, {
        "cutoffTimestamp": cutoff_ts,
        "seriesLength": len(rows),
        "futureRows": future_rows,
        "invalidRows": invalid_rows,
        "truncationInvariant": truncation_ok,
        "futureMutationInvariant": mutation_ok,
        "futureAppendInvariant": append_ok,
    }


async def _load_db_counts() -> dict[str, int]:
    from sqlalchemy import func, select

    from bolsa_infrastructure.database.models.tables import (
        InstrumentSectorObservationRow,
        OhlcvBarRow,
    )

    async def _load(session: Any) -> dict[str, int]:
        ohlcv_count = (await session.execute(select(func.count()).select_from(OhlcvBarRow))).scalar_one()
        sector_count = (
            await session.execute(
                select(func.count()).select_from(InstrumentSectorObservationRow)
            )
        ).scalar_one()
        return {"ohlcvRows": int(ohlcv_count), "sectorObservationRows": int(sector_count)}

    return await audit_common.with_readonly_session(_load)


def _run(args: argparse.Namespace) -> int:
    try:
        audit_common.reject_write_mode(args)
    except SystemExit:
        report = _failure_report(
            check_id="AUTO-LA-READONLY",
            expected="auditoría read-only sin escrituras ni migraciones",
            message="audit_read_only_violation: write/migrate no permitido",
        )
        return audit_common.emit_auto_report(report, args.out)

    try:
        if args.db:
            counts = audit_common.run_async(_load_db_counts())
            has_rows = counts["ohlcvRows"] > 0 and counts["sectorObservationRows"] > 0
            checks = [
                audit_common.make_check(
                    "AUTO-LA-DB-SOURCE",
                    "PASS" if has_rows else "FAIL",
                    expected="BD aislada con OHLCV y observaciones sectoriales legibles",
                    observed=f"ohlcvRows={counts['ohlcvRows']} sectorRows={counts['sectorObservationRows']}",
                    evidence=counts,
                )
            ]
            # La validación real PIT sigue condicionada por Gate 0: nunca se declara PASS real.
            report = audit_common.auto_report(
                audit="auto_lookahead",
                checks=checks,
                inputs={"mode": "db_readonly", "inputHash": _hash_obj(counts)},
                not_measured=(
                    ["gate0_pit_real_validation_blocked"]
                    if has_rows
                    else []
                ),
            )
            return audit_common.emit_auto_report(report, args.out)

        fixtures_dir = Path(args.fixtures)
        audit_common.fixture_manifest(fixtures_dir)
        ohlcv_raw = audit_common.require_synthetic_fixture(
            audit_common.load_fixture_json(fixtures_dir, "ohlcv_clean.json"),
            "ohlcv_clean",
        )
        as_of = _parse_ts(ohlcv_raw.get("asOf"))
        if as_of is None:
            raise ValueError("ohlcv_clean_as_of_invalid")
        cutoff_day = as_of.date().isoformat()

        checks: list[dict[str, Any]] = []
        issues: list[str] = []
        bars_checks, bars_issues, bars_summary = _check_bars(fixtures_dir)
        sector_checks, sector_issues, sector_summary = _check_sector(
            fixtures_dir, cutoff_day
        )
        calendar_checks, calendar_issues, calendar_summary = _check_calendar(
            fixtures_dir, cutoff_day
        )
        indicator_checks, indicator_issues, indicator_summary = _check_indicator_cases(
            fixtures_dir, cutoff_day
        )
        checks.extend(bars_checks)
        checks.extend(sector_checks)
        checks.extend(calendar_checks)
        checks.extend(indicator_checks)
        issues.extend(bars_issues)
        issues.extend(sector_issues)
        issues.extend(calendar_issues)
        issues.extend(indicator_issues)
        source_snapshot = {
            "bars": bars_summary,
            "sector": sector_summary,
            "calendar": calendar_summary,
            "indicators": indicator_summary,
        }
        if not checks:
            raise ValueError("lookahead_audit_no_checks")
        report = audit_common.auto_report(
            audit="auto_lookahead",
            checks=checks,
            inputs={
                "mode": "fixture",
                "fixtureClass": "SYNTHETIC_TECHNICAL",
                "fixtureVersion": ohlcv_raw.get("fixtureVersion"),
                "inputHash": _hash_obj(source_snapshot),
                "asOf": ohlcv_raw.get("asOf"),
                "cutoffDay": cutoff_day,
            },
            issues=issues,
            code=audit_common.collect_code_metadata(),
        )
        return audit_common.emit_auto_report(report, args.out)
    except Exception as exc:  # noqa: BLE001 — fixture/BD ilegible ⇒ FAIL explícito
        report = _failure_report(
            check_id="AUTO-LA-SOURCE",
            expected="fuente de causalidad legible, etiquetada y coherente",
            message=f"lookahead_source_unavailable:{type(exc).__name__}:{exc}",
            inputs={"mode": "db_readonly" if args.db else "fixture"},
        )
        return audit_common.emit_auto_report(report, args.out)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    return _run(args)


if __name__ == "__main__":
    raise SystemExit(main())

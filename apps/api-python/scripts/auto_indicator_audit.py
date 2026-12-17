#!/usr/bin/env python3
"""A-10 — auditoría CLI de indicadores AUTO (warmup, truncamiento, futuro).

Modos:
* Fixture hermético (por defecto): valida la serie sintética etiquetada y el
  golden de indicadores, comprueba warmup exacto, invariancia ante truncamiento,
  append futuro y mutación futura.
* ``--db``: lee la BD aislada en transacción READ ONLY (sin migraciones).

Salida: envoltura JSON determinista con ``evidenceHash`` y fecha UTC externa;
exit ``0`` solo si ``overall == PASS`` y ``2`` en cualquier otro caso.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _auto_audit_common as audit_common  # noqa: E402

GOLDEN_PATH = (
    audit_common.REPO_ROOT
    / "packages"
    / "py"
    / "analytics"
    / "tests"
    / "fixtures"
    / "indicator_golden.json"
)

_SPECS: tuple[tuple[str, dict[str, Any], int], ...] = (
    ("sma", {"period": 5}, 5),
    ("ema", {"period": 5}, 5),
    ("rsi", {"period": 14}, 15),
    ("macd", {"fastPeriod": 12, "slowPeriod": 26}, 26),
)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Auditoría CLI read-only de indicadores AUTO"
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
        audit="auto_indicator",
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
        close = row.get("close")
        out.append(
            OhlcvBar(
                timestamp=str(row.get("timestamp") or ""),
                open=float(row.get("open", close)),
                high=float(row.get("high", close)),
                low=float(row.get("low", close)),
                close=float(close),
                volume=float(row.get("volume", 0.0)),
            )
        )
    return out


def _points_for(
    rows: Sequence[Mapping[str, Any]],
    *,
    include_signal: bool = True,
) -> dict[str, list[tuple[str, float]]]:
    from bolsa_analytics.indicators.compute import (
        IndicatorSpecInput,
        compute_macd_signal_line,
        compute_spec,
    )

    bars = _bars_from_rows(rows)
    out: dict[str, list[tuple[str, float]]] = {}
    for definition_id, params, _min_bars in _SPECS:
        result = compute_spec(
            bars, IndicatorSpecInput(definition_id=definition_id, parameters=params)
        )
        for line in result.lines:
            out[f"{definition_id}:{line.key}"] = [
                (point.timestamp, float(point.value)) for point in line.points
            ]
    if include_signal:
        closes = [float(row.get("close")) for row in rows]
        signal = compute_macd_signal_line(closes, 12, 26, 9)
        out["macd_signal:main"] = [
            (bars[index].timestamp, float(value))
            for index, value in enumerate(signal)
            if value is not None and math.isfinite(float(value))
        ]
    return out


def _series_integrity(
    rows: Sequence[Mapping[str, Any]],
) -> list[str]:
    issues: list[str] = []
    seen: set[str] = set()
    previous: datetime | None = None
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            issues.append(f"series_row_invalid:{index}")
            continue
        ts_raw = str(row.get("timestamp") or "")
        parsed = _parse_ts(ts_raw)
        if parsed is None:
            issues.append(f"timestamp_invalid:row={index}")
        else:
            if ts_raw in seen:
                issues.append(f"timestamp_duplicate:row={index}:{ts_raw}")
            seen.add(ts_raw)
            if previous is not None and parsed <= previous:
                issues.append(f"timestamp_not_increasing:row={index}:{ts_raw}")
            previous = parsed
        for field_name in ("close", "volume"):
            raw = row.get(field_name)
            if raw is None or isinstance(raw, bool):
                issues.append(f"{field_name}_missing:row={index}")
                continue
            try:
                value = float(raw)
            except (TypeError, ValueError):
                issues.append(f"{field_name}_not_numeric:row={index}")
                continue
            if not math.isfinite(value):
                issues.append(f"{field_name}_non_finite:row={index}")
            elif value <= 0:
                issues.append(f"{field_name}_non_positive:row={index}")
    return issues


def _check_fixture_series(
    rows: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    from bolsa_analytics.indicators.compute import IndicatorSpecInput, compute_spec

    integrity_issues = _series_integrity(rows)
    checks: list[dict[str, Any]] = []
    checks.append(
        audit_common.make_check(
            "AUTO-IND-SERIES",
            "PASS" if not integrity_issues else "FAIL",
            expected="serie sintética con timestamps estrictamente crecientes y valores finitos",
            observed=(
                "serie íntegra"
                if not integrity_issues
                else "; ".join(integrity_issues[:12])
            ),
            evidence={"rows": len(rows), "issues": integrity_issues},
        )
    )
    if integrity_issues:
        # Sin serie íntegra no se evalúan indicadores: fail-closed.
        return checks, integrity_issues, {"rows": len(rows), "integrityIssues": integrity_issues}

    base_points = _points_for(rows)
    warmup_issues: list[str] = []
    warmup_evidence: dict[str, Any] = {}
    bars = _bars_from_rows(rows)
    for definition_id, params, min_bars in _SPECS:
        result = compute_spec(
            bars, IndicatorSpecInput(definition_id=definition_id, parameters=params)
        )
        line = next(item for item in result.lines if item.key == "main")
        expected_first_ts = str(rows[min_bars - 1]["timestamp"])
        if not line.points:
            warmup_issues.append(f"{definition_id}:no_points")
            warmup_evidence[definition_id] = {"first": None, "expectedFirst": expected_first_ts}
            continue
        first_ts = line.points[0].timestamp
        if first_ts != expected_first_ts:
            warmup_issues.append(
                f"{definition_id}:first={first_ts}!={expected_first_ts}"
            )
        if any(point.timestamp < expected_first_ts for point in line.points):
            warmup_issues.append(f"{definition_id}:point_before_warmup")
        short_result = compute_spec(
            bars[: max(0, min_bars - 1)],
            IndicatorSpecInput(definition_id=definition_id, parameters=params),
        )
        short_line = next(item for item in short_result.lines if item.key == "main")
        if short_line.points:
            warmup_issues.append(f"{definition_id}:points_before_warmup_complete")
        warmup_evidence[definition_id] = {
            "firstTimestamp": first_ts,
            "expectedFirstTimestamp": expected_first_ts,
            "minBars": min_bars,
            "points": len(line.points),
            "pointsBeforeWarmupComplete": len(short_line.points),
        }
    # MACD signal (slow=26, signal=9): primer punto en el bar 34.
    closes = [float(row["close"]) for row in rows]
    from bolsa_analytics.indicators.compute import compute_macd_signal_line

    signal = compute_macd_signal_line(closes, 12, 26, 9)
    signal_indices = [index for index, value in enumerate(signal) if value is not None]
    expected_signal_index = 26 + 9 - 2
    if not signal_indices:
        warmup_issues.append("macd_signal:no_points")
    else:
        if signal_indices[0] != expected_signal_index:
            warmup_issues.append(
                f"macd_signal:firstIndex={signal_indices[0]}!={expected_signal_index}"
            )
        short_signal = compute_macd_signal_line(closes[: expected_signal_index], 12, 26, 9)
        if any(value is not None for value in short_signal):
            warmup_issues.append("macd_signal:points_before_warmup_complete")
    warmup_evidence["macd_signal"] = {
        "firstIndex": signal_indices[0] if signal_indices else None,
        "expectedFirstIndex": expected_signal_index,
        "minBars": expected_signal_index + 1,
        "points": len(signal_indices),
    }
    checks.append(
        audit_common.make_check(
            "AUTO-IND-WARMUP",
            "PASS" if not warmup_issues else "FAIL",
            expected=(
                "sin valores antes del warmup exacto (sma5=5, ema5=5, rsi14=15, "
                "macd=26, macd_signal=34) y sin ventana incompleta"
            ),
            observed=(
                "warmup exacto"
                if not warmup_issues
                else "; ".join(warmup_issues[:12])
            ),
            evidence=warmup_evidence,
        )
    )

    truncation_issues: list[str] = []
    truncation_cases = 0
    for cutoff_index in range(1, len(rows)):
        truncated = rows[:cutoff_index]
        cutoff_ts = str(rows[cutoff_index - 1]["timestamp"])
        truncated_points = _points_for(truncated)
        truncation_cases += 1
        for key, base_values in base_points.items():
            expected = [item for item in base_values if item[0] <= cutoff_ts]
            got = truncated_points.get(key, [])
            if got != expected:
                truncation_issues.append(
                    f"truncation:{key}:cutoff={cutoff_ts}:len={len(got)}!={len(expected)}"
                )
                break
        if len(truncation_issues) > 12:
            break
    checks.append(
        audit_common.make_check(
            "AUTO-IND-TRUNCATION",
            "PASS" if not truncation_issues else "FAIL",
            expected="truncar la serie al corte reproduce exactamente el prefijo completo",
            observed=(
                f"cutoffs={truncation_cases} invariantes"
                if not truncation_issues
                else "; ".join(truncation_issues[:12])
            ),
            evidence={
                "cutoffsChecked": truncation_cases,
                "indicators": sorted(base_points.keys()),
                "issues": truncation_issues,
            },
        )
    )

    cutoff_index = max(1, len(rows) - 5)
    cutoff_ts = str(rows[cutoff_index - 1]["timestamp"])
    mutated = copy.deepcopy(rows)
    for index in range(cutoff_index, len(mutated)):
        close = float(mutated[index].get("close", 1.0))
        mutated[index]["close"] = round(close * 173.0 + 41.0, 4)
        mutated[index]["volume"] = 222_222_222
    mutated_points = _points_for(mutated)
    mutation_issues: list[str] = []
    for key, base_values in base_points.items():
        expected = [item for item in base_values if item[0] <= cutoff_ts]
        got = [item for item in mutated_points.get(key, []) if item[0] <= cutoff_ts]
        if got != expected:
            mutation_issues.append(f"mutation:{key}")
    checks.append(
        audit_common.make_check(
            "AUTO-IND-FUTURE-MUTATION",
            "PASS" if not mutation_issues else "FAIL",
            expected="mutar barras posteriores al corte no altera indicadores hasta el corte",
            observed=(
                "prefijo invariante"
                if not mutation_issues
                else "; ".join(mutation_issues[:12])
            ),
            evidence={
                "cutoffIndex": cutoff_index,
                "cutoffTimestamp": cutoff_ts,
                "issues": mutation_issues,
            },
        )
    )

    last_ts = _parse_ts(rows[-1]["timestamp"])
    appended_rows = copy.deepcopy(rows)
    if last_ts is not None:
        for step in range(1, 8):
            appended_rows.append(
                {
                    "timestamp": (last_ts + timedelta(days=step)).isoformat(),
                    "close": 123_456.0 + step,
                    "volume": 333_333_333,
                }
            )
    appended_points = _points_for(appended_rows)
    append_issues: list[str] = []
    last_ts_text = str(rows[-1]["timestamp"])
    for key, base_values in base_points.items():
        got = [item for item in appended_points.get(key, []) if item[0] <= last_ts_text]
        if got != base_values:
            append_issues.append(f"append:{key}")
    checks.append(
        audit_common.make_check(
            "AUTO-IND-FUTURE-APPEND",
            "PASS" if not append_issues else "FAIL",
            expected="añadir barras futuras no altera los puntos ya calculados",
            observed=(
                "prefijo invariante"
                if not append_issues
                else "; ".join(append_issues[:12])
            ),
            evidence={
                "originalRows": len(rows),
                "appendedRows": len(appended_rows),
                "issues": append_issues,
            },
        )
    )

    issues = (
        warmup_issues
        + truncation_issues
        + mutation_issues
        + append_issues
    )
    return checks, issues, {
        "rows": len(rows),
        "warmup": warmup_evidence,
        "truncationCutoffs": truncation_cases,
        "mutationCutoffIndex": cutoff_index,
        "indicators": sorted(base_points.keys()),
    }


def _check_golden() -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    from bolsa_analytics.indicators.compute import IndicatorSpecInput, compute_spec

    raw = audit_common.load_json_file(GOLDEN_PATH)
    if not isinstance(raw, Mapping):
        raise ValueError("indicator_golden_invalid")
    bars_by_ref = {
        "bars": _bars_from_rows(raw.get("bars") or []),
        "extended": _bars_from_rows(raw.get("barsExtended") or []),
    }
    cases = raw.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("indicator_golden_cases_empty")
    case_issues: list[str] = []
    checked = 0
    for case in cases:
        if not isinstance(case, Mapping):
            case_issues.append("golden_case_invalid")
            continue
        bars = bars_by_ref.get(str(case.get("barsRef") or "bars"))
        if not bars:
            case_issues.append(f"golden_bars_missing:{case.get('definitionId')}")
            continue
        try:
            result = compute_spec(
                bars,
                IndicatorSpecInput(
                    definition_id=str(case.get("definitionId")),
                    parameters=dict(case.get("parameters") or {}),
                ),
            )
            line = next(
                item for item in result.lines if item.key == case.get("lineKey")
            )
        except Exception as exc:  # noqa: BLE001
            case_issues.append(
                f"golden_compute_error:{case.get('definitionId')}:{type(exc).__name__}"
            )
            continue
        expected_points = case.get("points") or []
        if len(line.points) != len(expected_points):
            case_issues.append(
                f"golden_len:{case.get('definitionId')}:{case.get('lineKey')}:"
                f"{len(line.points)}!={len(expected_points)}"
            )
            continue
        ok = True
        for actual, expected in zip(line.points, expected_points, strict=True):
            if actual.timestamp != expected.get("timestamp"):
                ok = False
                break
            try:
                expected_value = float(expected.get("value"))
            except (TypeError, ValueError):
                ok = False
                break
            if not math.isclose(
                float(actual.value), expected_value, rel_tol=1e-9, abs_tol=1e-9
            ):
                ok = False
                break
        if not ok:
            case_issues.append(
                f"golden_mismatch:{case.get('definitionId')}:{case.get('lineKey')}"
            )
        checked += 1
    checks = [
        audit_common.make_check(
            "AUTO-IND-GOLDEN",
            "PASS" if not case_issues else "FAIL",
            expected="todas las líneas coinciden con el golden de indicadores",
            observed=(
                f"cases={checked} conformes"
                if not case_issues
                else "; ".join(case_issues[:12])
            ),
            evidence={
                "goldenPath": str(GOLDEN_PATH),
                "casesChecked": checked,
                "issues": case_issues,
            },
        )
    ]
    return checks, case_issues, {"casesChecked": checked, "issues": case_issues}


async def _load_db_bars() -> list[dict[str, Any]]:
    from sqlalchemy import select

    from bolsa_infrastructure.database.models.tables import OhlcvBarRow

    async def _load(session: Any) -> list[dict[str, Any]]:
        result = await session.execute(
            select(
                OhlcvBarRow.instrument_id,
                OhlcvBarRow.timestamp,
                OhlcvBarRow.open,
                OhlcvBarRow.high,
                OhlcvBarRow.low,
                OhlcvBarRow.close,
                OhlcvBarRow.volume,
            )
            .where(OhlcvBarRow.timeframe == "1d")
            .order_by(OhlcvBarRow.instrument_id, OhlcvBarRow.timestamp)
            .limit(50_000)
        )
        return [
            {
                "instrumentId": row[0],
                "timestamp": (
                    row[1].isoformat() if hasattr(row[1], "isoformat") else str(row[1])
                ),
                "open": float(row[2]),
                "high": float(row[3]),
                "low": float(row[4]),
                "close": float(row[5]),
                "volume": float(row[6]),
            }
            for row in result.all()
        ]

    return await audit_common.with_readonly_session(_load)


def _run(args: argparse.Namespace) -> int:
    try:
        audit_common.reject_write_mode(args)
    except SystemExit:
        report = _failure_report(
            check_id="AUTO-IND-READONLY",
            expected="auditoría read-only sin escrituras ni migraciones",
            message="audit_read_only_violation: write/migrate no permitido",
        )
        return audit_common.emit_auto_report(report, args.out)

    try:
        golden_checks, golden_issues, golden_summary = _check_golden()
        if args.db:
            rows = audit_common.run_async(_load_db_bars())
            if not rows:
                report = _failure_report(
                    check_id="AUTO-IND-DB",
                    expected="barras diarias legibles en BD aislada (read-only)",
                    message="db_no_ohlcv_rows",
                    inputs={"mode": "db_readonly"},
                )
                return audit_common.emit_auto_report(report, args.out)
            grouped: dict[str, list[dict[str, Any]]] = {}
            for row in rows:
                grouped.setdefault(str(row.get("instrumentId") or ""), []).append(row)
            checks: list[dict[str, Any]] = list(golden_checks)
            issues: list[str] = list(golden_issues)
            for instrument_id in sorted(grouped):
                series = grouped[instrument_id]
                if len(series) < 5:
                    continue
                series_checks, series_issues, series_summary = _check_fixture_series(series)
                prefix = f"AUTO-IND-DB-{instrument_id}-"
                for check in series_checks:
                    check = dict(check)
                    check["id"] = prefix + str(check.get("id") or "CHECK")
                    checks.append(check)
                issues.extend(f"{instrument_id}:{item}" for item in series_issues)
            if len(checks) == len(golden_checks):
                checks.append(
                    audit_common.make_check(
                        "AUTO-IND-DB-SERIES",
                        "FAIL",
                        expected="al menos un instrumento con serie suficiente en BD aislada",
                        observed="ningún instrumento con >=5 barras diarias",
                        evidence={"instruments": len(grouped)},
                    )
                )
            report = audit_common.auto_report(
                audit="auto_indicator",
                checks=checks,
                inputs={
                    "mode": "db_readonly",
                    "inputHash": _hash_obj(rows),
                    "rows": len(rows),
                    "instruments": len(grouped),
                },
                issues=issues,
                code=audit_common.collect_code_metadata(),
            )
            return audit_common.emit_auto_report(report, args.out)

        fixtures_dir = Path(args.fixtures)
        audit_common.fixture_manifest(fixtures_dir)
        raw = audit_common.require_synthetic_fixture(
            audit_common.load_fixture_json(fixtures_dir, "indicators_cases.json"),
            "indicators_cases",
        )
        rows_raw = raw.get("series")
        if not isinstance(rows_raw, list) or not rows_raw:
            raise ValueError("indicators_series_missing")
        rows = [dict(row) for row in rows_raw if isinstance(row, dict)]
        if len(rows) != len(rows_raw):
            raise ValueError("indicators_series_row_invalid")
        series_checks, series_issues, series_summary = _check_fixture_series(rows)
        checks = list(series_checks)
        issues = list(series_issues)
        # Si el paquete incluye el corte OHLCV, la serie de indicadores no puede
        # contener puntos posteriores al corte declarado (mutación futura inyectada).
        try:
            ohlcv_raw = audit_common.load_fixture_json(fixtures_dir, "ohlcv_clean.json")
        except FileNotFoundError:
            ohlcv_raw = None
        if isinstance(ohlcv_raw, Mapping):
            as_of = _parse_ts(ohlcv_raw.get("asOf"))
            if as_of is not None:
                future_rows = [
                    index
                    for index, row in enumerate(rows)
                    if (parsed := _parse_ts(row.get("timestamp"))) is not None
                    and parsed > as_of
                ]
                boundary_issues = [
                    f"indicator_timestamp_after_as_of:row={index}"
                    for index in future_rows
                ]
                issues.extend(boundary_issues)
                checks.append(
                    audit_common.make_check(
                        "AUTO-IND-FUTURE-BOUNDARY",
                        "PASS" if not boundary_issues else "FAIL",
                        expected="ningún punto de la serie de indicadores posterior a asOf",
                        observed=(
                            "sin puntos futuros"
                            if not boundary_issues
                            else f"futureRows={future_rows[:12]}"
                        ),
                        evidence={
                            "asOf": ohlcv_raw.get("asOf"),
                            "futureRows": future_rows,
                        },
                    )
                )
        checks.extend(golden_checks)
        issues.extend(golden_issues)
        if not checks:
            raise ValueError("indicator_audit_no_checks")
        snapshot = {
            "series": series_summary,
            "golden": golden_summary,
            "fixtureVersion": raw.get("fixtureVersion"),
        }
        report = audit_common.auto_report(
            audit="auto_indicator",
            checks=checks,
            inputs={
                "mode": "fixture",
                "fixtureClass": "SYNTHETIC_TECHNICAL",
                "fixtureVersion": raw.get("fixtureVersion"),
                "inputHash": _hash_obj(snapshot),
                "seriesRows": len(rows),
                "goldenCases": golden_summary.get("casesChecked", 0),
                "warmup": raw.get("warmup"),
            },
            issues=issues,
            code=audit_common.collect_code_metadata(),
        )
        return audit_common.emit_auto_report(report, args.out)
    except Exception as exc:  # noqa: BLE001 — fixture/BD/golden ilegible ⇒ FAIL explícito
        report = _failure_report(
            check_id="AUTO-IND-SOURCE",
            expected="fuente de indicadores/golden legible, etiquetada y coherente",
            message=f"indicator_source_unavailable:{type(exc).__name__}:{exc}",
            inputs={"mode": "db_readonly" if args.db else "fixture"},
        )
        return audit_common.emit_auto_report(report, args.out)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    return _run(args)


if __name__ == "__main__":
    raise SystemExit(main())

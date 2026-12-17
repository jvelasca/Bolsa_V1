#!/usr/bin/env python3
"""A-02 / A-03 / A-05 / A-09 / A-10 — auditoría CLI de integridad de datos AUTO.

Modos:
* Fixture hermético (por defecto): valida los fixtures sintéticos etiquetados
  (contrato de calidad, OHLCV limpio, calendario y liquidez PIT).
* ``--db``: lee la BD aislada en transacción READ ONLY (sin migraciones).

Salida: envoltura JSON determinista con ``evidenceHash`` y fecha UTC externa;
exit ``0`` solo si ``overall == PASS`` y ``2`` en cualquier otro caso. Toda
incidencia incluye motivo estable y, cuando aplica, fila/sesión señalada.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import _auto_audit_common as audit_common  # noqa: E402


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Auditoría CLI read-only de integridad de datos AUTO"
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
        audit="auto_data_integrity",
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


def _check_quality_cases(
    fixtures_dir: Path,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    from bolsa_analytics.cognitive.data_quality_contract import (
        DATA_QUALITY_CONTRACT_VERSION,
        DATA_QUALITY_POLICY_VERSION,
        DataQualityContractError,
        build_data_quality_contract,
        validate_data_quality_contract,
    )

    raw = audit_common.require_synthetic_fixture(
        audit_common.load_fixture_json(fixtures_dir, "quality_cases.json"),
        "quality_cases",
    )
    cases = raw.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("quality_cases_empty")
    checks: list[dict[str, Any]] = []
    issues: list[str] = []
    observed_matrix: dict[str, Any] = {}
    seen_ids: set[str] = set()
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            issues.append(f"quality_case_invalid:{index}")
            continue
        case_id = str(case.get("id") or "").strip()
        if not case_id or case_id in seen_ids:
            issues.append(f"quality_case_id_invalid:{index}:{case_id}")
            continue
        seen_ids.add(case_id)
        availability = str(case.get("availability") or "")
        freshness = str(case.get("freshness") or "")
        raw_value = case.get("rawValue")
        case_issues: list[str] = []
        try:
            contract = build_data_quality_contract(
                {
                    "metric": {
                        "value": raw_value,
                        "valueState": availability,
                        "freshness": freshness,
                        "source": "auto-wave1-fixture-quality-cases",
                        "version": DATA_QUALITY_CONTRACT_VERSION,
                    }
                },
                as_of=str(case.get("asOf") or "2026-02-20T23:59:59+01:00"),
                provenance={
                    "source": "auto-wave1-fixture-quality-cases",
                    "version": DATA_QUALITY_CONTRACT_VERSION,
                },
            )
            validated = validate_data_quality_contract(contract)
            field = validated["fields"]["metric"]
            if validated.get("contractVersion") != DATA_QUALITY_CONTRACT_VERSION:
                case_issues.append("contractVersion_mismatch")
            if validated.get("policyVersion") != DATA_QUALITY_POLICY_VERSION:
                case_issues.append("policyVersion_mismatch")
            if field.get("valueState") != availability:
                case_issues.append(
                    f"valueState:{field.get('valueState')}!={availability}"
                )
            if field.get("freshness") != freshness:
                case_issues.append(f"freshness:{field.get('freshness')}!={freshness}")
            if field.get("value") != raw_value:
                case_issues.append(f"value_coerced:{field.get('value')!r}!={raw_value!r}")
            if availability == "available":
                if raw_value is None or raw_value == "":
                    case_issues.append("available_with_absent_value")
            else:
                if field.get("value") in (0, 0.0, False):
                    case_issues.append("absent_coerced_to_zero")
            blocking = field.get("blocking") or {}
            if blocking.get("blocksProtectiveExit") is not False:
                case_issues.append("protective_exit_blocked")
            if field.get("allowsProtectiveExit") is not True:
                case_issues.append("protective_exit_not_allowed")
            expected_blocks_entry = not (
                availability == "available" and freshness == "fresh"
            )
            if bool(blocking.get("blocksNewEntry")) != expected_blocks_entry:
                case_issues.append(
                    f"blocksNewEntry:{blocking.get('blocksNewEntry')}!={expected_blocks_entry}"
                )
            if bool(validated["summary"].get("blocksProtectiveExit")) is not False:
                case_issues.append("summary_blocks_protective_exit")
            observed_matrix[case_id] = {
                "valueState": field.get("valueState"),
                "freshness": field.get("freshness"),
                "value": field.get("value"),
                "blocksNewEntry": blocking.get("blocksNewEntry"),
                "allowsProtectiveExit": field.get("allowsProtectiveExit"),
                "contractVersion": validated.get("contractVersion"),
                "policyVersion": validated.get("policyVersion"),
                "contractHash": validated.get("contractHash"),
                "reason": field.get("reason"),
            }
        except DataQualityContractError as exc:
            case_issues.append(f"contract_error:{exc}")
        except Exception as exc:  # noqa: BLE001 — fail-closed
            case_issues.append(f"unexpected_error:{type(exc).__name__}:{exc}")
        status = "PASS" if not case_issues else "FAIL"
        if case_issues:
            issues.extend(f"quality:{case_id}:{item}" for item in case_issues)
        checks.append(
            audit_common.make_check(
                f"AUTO-DQ-{case_id}",
                status,
                expected=(
                    f"estado={availability}, frescura={freshness}, valor={raw_value!r}, "
                    "sin coacción y salida protectora nunca bloqueada"
                ),
                observed="; ".join(case_issues) if case_issues else "contrato conforme",
                evidence={
                    "caseId": case_id,
                    "availability": availability,
                    "freshness": freshness,
                    "rawValue": raw_value,
                    "issues": case_issues,
                    "observed": observed_matrix.get(case_id),
                },
            )
        )
    return checks, issues, {"cases": observed_matrix}


def _load_calendar(fixtures_dir: Path) -> tuple[Any, dict[str, Any]]:
    from bolsa_market.market_calendar import manifest_from_dict

    raw = audit_common.require_synthetic_fixture(
        audit_common.load_fixture_json(fixtures_dir, "calendar.json"),
        "calendar",
    )
    manifest = manifest_from_dict(raw)
    if manifest.fixture_class != "SYNTHETIC_TECHNICAL":
        raise ValueError("calendar_fixture_class_not_synthetic")
    return manifest, {**raw, "digest": manifest.digest}


def _check_ohlcv(
    fixtures_dir: Path,
    manifest: Any,
    calendar_info: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    from bolsa_market.ohlcv_integrity import validate_ohlcv_bars

    raw = audit_common.require_synthetic_fixture(
        audit_common.load_fixture_json(fixtures_dir, "ohlcv_clean.json"),
        "ohlcv_clean",
    )
    bars_map = raw.get("bars")
    as_of = raw.get("asOf")
    if not isinstance(bars_map, dict) or not bars_map:
        raise ValueError("ohlcv_clean_bars_missing")
    if not as_of:
        raise ValueError("ohlcv_clean_as_of_missing")
    checks: list[dict[str, Any]] = []
    issues: list[str] = []
    summary: dict[str, Any] = {"asOf": as_of, "instruments": {}}
    coverage_start, coverage_end = manifest.coverage
    cutoff_day = date.fromisoformat(str(as_of)[:10])
    calendar_ok = coverage_start <= cutoff_day <= coverage_end
    if not calendar_ok:
        issues.append(
            f"calendar_coverage_out_of_range:{cutoff_day.isoformat()}:"
            f"{manifest.coverage_start}..{manifest.coverage_end}"
        )
    checks.append(
        audit_common.make_check(
            "AUTO-DI-CAL",
            "PASS" if calendar_ok else "FAIL",
            expected="corte dentro de cobertura del calendario versionado con digest",
            observed=(
                f"venue={manifest.venue} version={manifest.version} "
                f"digest={manifest.digest} cobertura={manifest.coverage_start}..{manifest.coverage_end}"
            ),
            evidence={
                "venue": manifest.venue,
                "timezone": manifest.timezone_name,
                "version": manifest.version,
                "digest": manifest.digest,
                "coverageStart": manifest.coverage_start,
                "coverageEnd": manifest.coverage_end,
                "holidays": list(manifest.holidays),
                "partialCloses": [item.to_dict() for item in manifest.partial_closes],
                "fixtureClass": manifest.fixture_class,
                "source": manifest.source,
                "sourceVersion": manifest.source_version,
                "fixtureVersion": calendar_info.get("fixtureVersion"),
            },
        )
    )
    for instrument_id in sorted(bars_map.keys()):
        rows = bars_map[instrument_id]
        if not isinstance(rows, list) or not rows:
            issue = f"ohlcv_rows_empty:{instrument_id}"
            issues.append(issue)
            checks.append(
                audit_common.make_check(
                    f"AUTO-DI-OHLCV-{instrument_id}",
                    "FAIL",
                    expected="barras OHLCV válidas y sin huecos",
                    observed=issue,
                    evidence={"instrumentId": instrument_id, "issues": [issue]},
                )
            )
            continue
        report = validate_ohlcv_bars(
            rows,
            instrument_id=str(instrument_id),
            timeframe="1d",
            as_of=as_of,
            calendar_manifest=manifest,
        )
        row_issues = [issue.to_dict() for issue in report.issues]
        row_issue_text = [f"{item['code']}:row={item['rowIndex']}" for item in row_issues]
        if row_issues:
            issues.extend(
                f"ohlcv:{instrument_id}:{item['code']}:row={item['rowIndex']}"
                for item in row_issues
            )
        summary["instruments"][str(instrument_id)] = {
            "rowsChecked": report.rows_checked,
            "rowsAccepted": report.rows_accepted,
            "rowsRejected": report.rows_rejected,
            "issueCount": len(report.issues),
            "issues": row_issues,
        }
        checks.append(
            audit_common.make_check(
                f"AUTO-DI-OHLCV-{instrument_id}",
                "PASS" if report.ok else "FAIL",
                expected="barras OHLCV válidas, sin duplicados, corruptas, futuras ni huecos",
                observed=(
                    f"rows={report.rows_checked} accepted={report.rows_accepted} "
                    f"rejected={report.rows_rejected} issues={len(report.issues)}"
                ),
                evidence={
                    "instrumentId": instrument_id,
                    "rowsChecked": report.rows_checked,
                    "rowsAccepted": report.rows_accepted,
                    "rowsRejected": report.rows_rejected,
                    "issues": row_issues,
                    "issueReasons": row_issue_text,
                },
            )
        )
    return checks, issues, summary


def _synthetic_bars_for_case(
    manifest: Any,
    *,
    cutoff: date,
    sessions_count: int,
    instrument_id: str,
    currency: Any,
) -> list[dict[str, Any]]:
    if sessions_count <= 0:
        return []
    start, _ = manifest.coverage
    days = list(manifest.trading_days(start, cutoff - timedelta(days=1)))
    selected = days[-sessions_count:]
    tz = ZoneInfo(manifest.timezone_name)
    stamp_time = time(17, 30)
    rows: list[dict[str, Any]] = []
    for idx, day in enumerate(selected):
        local = datetime.combine(day, stamp_time, tzinfo=tz)
        close = 10.0 + 0.05 * idx
        row: dict[str, Any] = {
            "instrumentId": instrument_id,
            "timeframe": "1d",
            "timestamp": local.isoformat(),
            "open": close,
            "high": close * 1.005,
            "low": close * 0.995,
            "close": close,
            "volume": 100_000 + idx,
        }
        if currency is not None and isinstance(currency, str) and len(currency) == 3:
            row["currency"] = currency
        rows.append(row)
    return rows


def _check_liquidity(
    fixtures_dir: Path,
    manifest: Any,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    from bolsa_application.liquidity_pit import PitLiquidityError, compute_pit_adv20

    raw = audit_common.require_synthetic_fixture(
        audit_common.load_fixture_json(fixtures_dir, "liquidity_cases.json"),
        "liquidity_cases",
    )
    cases = raw.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("liquidity_cases_empty")
    cutoff_text = str(raw.get("cutoff") or "").strip()
    if not cutoff_text:
        raise ValueError("liquidity_cutoff_missing")
    cutoff_day = date.fromisoformat(cutoff_text[:10])
    checks: list[dict[str, Any]] = []
    issues: list[str] = []
    observed: dict[str, Any] = {}
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            issues.append(f"liquidity_case_invalid:{index}")
            continue
        case_id = str(case.get("id") or "").strip()
        if not case_id:
            issues.append(f"liquidity_case_id_missing:{index}")
            continue
        expected_allowed = bool(case.get("expectedAllowed"))
        sessions = int(case.get("sessions") or 0)
        currency = case.get("currency")
        rows = _synthetic_bars_for_case(
            manifest,
            cutoff=cutoff_day,
            sessions_count=sessions,
            instrument_id=f"inst-liquidity-{case_id}",
            currency=currency,
        )
        actual_allowed = False
        quote_payload: dict[str, Any] | None = None
        reason: str | None = None
        try:
            quote = compute_pit_adv20(
                rows,
                instrument_id=f"inst-liquidity-{case_id}",
                as_of=cutoff_text,
                currency=currency,
                calendar_manifest=manifest,
            )
            actual_allowed = True
            quote_payload = quote.to_dict()
        except PitLiquidityError as exc:
            reason = exc.reason
        except Exception as exc:  # noqa: BLE001
            reason = f"liquidity_pit:unexpected:{type(exc).__name__}"
        case_issues: list[str] = []
        if actual_allowed != expected_allowed:
            case_issues.append(
                f"allowed:{actual_allowed}!={expected_allowed}"
            )
        if not expected_allowed and actual_allowed:
            case_issues.append("fallback_or_invalid_allowed")
        if not expected_allowed and not (reason or "").startswith("liquidity_pit:"):
            case_issues.append("missing_fail_closed_reason")
        if expected_allowed and not actual_allowed:
            case_issues.append(f"unexpected_veto:{reason}")
        if not expected_allowed:
            if quote_payload is not None:
                case_issues.append("quote_present_on_veto")
        if case_issues:
            issues.extend(f"liquidity:{case_id}:{item}" for item in case_issues)
        observed[case_id] = {
            "sessions": sessions,
            "currency": currency,
            "expectedAllowed": expected_allowed,
            "actualAllowed": actual_allowed,
            "reason": reason,
            "quote": quote_payload,
        }
        checks.append(
            audit_common.make_check(
                f"AUTO-DI-LIQ-{case_id}",
                "PASS" if not case_issues else "FAIL",
                expected=(
                    f"allowed={expected_allowed} con ADV20 PIT fail-closed y calendario A-07"
                ),
                observed=(
                    "; ".join(case_issues)
                    if case_issues
                    else (
                        f"quote sessions={quote_payload.get('sessions')}"
                        if quote_payload
                        else f"veto={reason}"
                    )
                ),
                evidence={"caseId": case_id, **observed[case_id]},
            )
        )
    return checks, issues, {"cutoff": cutoff_text, "cases": observed}


async def _load_db_ohlcv() -> list[dict[str, Any]]:
    from sqlalchemy import select

    from bolsa_infrastructure.database.models.tables import OhlcvBarRow

    async def _load(session: Any) -> list[dict[str, Any]]:
        result = await session.execute(
            select(
                OhlcvBarRow.instrument_id,
                OhlcvBarRow.timeframe,
                OhlcvBarRow.timestamp,
                OhlcvBarRow.open,
                OhlcvBarRow.high,
                OhlcvBarRow.low,
                OhlcvBarRow.close,
                OhlcvBarRow.volume,
            ).limit(100_000)
        )
        return [
            {
                "instrumentId": row[0],
                "timeframe": row[1],
                "timestamp": row[2].isoformat() if hasattr(row[2], "isoformat") else row[2],
                "open": row[3],
                "high": row[4],
                "low": row[5],
                "close": row[6],
                "volume": row[7],
            }
            for row in result.all()
        ]

    return await audit_common.with_readonly_session(_load)


def _run(args: argparse.Namespace) -> int:
    try:
        audit_common.reject_write_mode(args)
    except SystemExit:
        report = _failure_report(
            check_id="AUTO-DI-READONLY",
            expected="auditoría read-only sin escrituras ni migraciones",
            message="audit_read_only_violation: write/migrate no permitido",
        )
        return audit_common.emit_auto_report(report, args.out)

    try:
        if args.db:
            rows = audit_common.run_async(_load_db_ohlcv())
            if not rows:
                report = _failure_report(
                    check_id="AUTO-DI-DB",
                    expected="OHLCV legible en BD aislada (read-only)",
                    message="db_no_ohlcv_rows",
                    inputs={"mode": "db_readonly"},
                )
                return audit_common.emit_auto_report(report, args.out)
            from bolsa_market.ohlcv_integrity import validate_ohlcv_bars

            grouped: dict[str, list[dict[str, Any]]] = {}
            for row in rows:
                grouped.setdefault(str(row.get("instrumentId") or ""), []).append(row)
            checks: list[dict[str, Any]] = []
            issues: list[str] = []
            for instrument_id in sorted(grouped):
                report_ohlcv = validate_ohlcv_bars(
                    grouped[instrument_id],
                    instrument_id=instrument_id or None,
                    require_sessions=False,
                    calendar_manifest=None,
                )
                if not report_ohlcv.ok:
                    issues.extend(
                        f"ohlcv:{instrument_id}:{issue.code}:row={issue.row_index}"
                        for issue in report_ohlcv.issues
                    )
                checks.append(
                    audit_common.make_check(
                        f"AUTO-DI-OHLCV-{instrument_id or 'missing'}",
                        "PASS" if report_ohlcv.ok else "FAIL",
                        expected="OHLCV válido en BD aislada sin duplicados ni barras corruptas",
                        observed=(
                            f"rows={report_ohlcv.rows_checked} issues={len(report_ohlcv.issues)}"
                        ),
                        evidence={
                            "instrumentId": instrument_id,
                            "issues": [issue.to_dict() for issue in report_ohlcv.issues],
                        },
                    )
                )
            report = audit_common.auto_report(
                audit="auto_data_integrity",
                checks=checks,
                inputs={
                    "mode": "db_readonly",
                    "inputHash": _hash_obj(rows),
                    "rows": len(rows),
                },
                issues=issues,
            )
            return audit_common.emit_auto_report(report, args.out)

        fixtures_dir = Path(args.fixtures)
        audit_common.fixture_manifest(fixtures_dir)
        manifest, calendar_info = _load_calendar(fixtures_dir)
        checks: list[dict[str, Any]] = []
        issues: list[str] = []
        quality_checks, quality_issues, quality_summary = _check_quality_cases(fixtures_dir)
        ohlcv_checks, ohlcv_issues, ohlcv_summary = _check_ohlcv(
            fixtures_dir, manifest, calendar_info
        )
        liquidity_checks, liquidity_issues, liquidity_summary = _check_liquidity(
            fixtures_dir, manifest
        )
        checks.extend(quality_checks)
        checks.extend(ohlcv_checks)
        checks.extend(liquidity_checks)
        issues.extend(quality_issues)
        issues.extend(ohlcv_issues)
        issues.extend(liquidity_issues)
        source_snapshot = {
            "quality": quality_summary,
            "ohlcv": ohlcv_summary,
            "liquidity": liquidity_summary,
            "calendarDigest": manifest.digest,
            "calendarVersion": manifest.version,
        }
        report = audit_common.auto_report(
            audit="auto_data_integrity",
            checks=checks,
            inputs={
                "mode": "fixture",
                "fixtureClass": "SYNTHETIC_TECHNICAL",
                "fixtureVersion": calendar_info.get("fixtureVersion"),
                "inputHash": _hash_obj(source_snapshot),
                "qualityCases": len(quality_summary["cases"]),
                "ohlcvInstruments": len(ohlcv_summary["instruments"]),
                "liquidityCases": len(liquidity_summary["cases"]),
                "calendarVersion": manifest.version,
                "calendarDigest": manifest.digest,
                "asOf": ohlcv_summary.get("asOf"),
            },
            issues=issues,
            code=audit_common.collect_code_metadata(),
        )
        return audit_common.emit_auto_report(report, args.out)
    except Exception as exc:  # noqa: BLE001 — fuente/fixture ilegible ⇒ FAIL explícito
        report = _failure_report(
            check_id="AUTO-DI-SOURCE",
            expected="fuente de datos legible, etiquetada y coherente",
            message=f"data_integrity_source_unavailable:{type(exc).__name__}:{exc}",
            inputs={"mode": "db_readonly" if args.db else "fixture"},
        )
        return audit_common.emit_auto_report(report, args.out)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    return _run(args)


if __name__ == "__main__":
    raise SystemExit(main())

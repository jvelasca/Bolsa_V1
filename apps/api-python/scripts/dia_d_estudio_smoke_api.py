#!/usr/bin/env python3
"""Smoke económico DÍA-D vía API real (encola, espera worker y archiva resultado).

Uso simple::

    python apps/api-python/scripts/dia_d_estudio_smoke_api.py \\
        --ticker ITX --instrument-id cmvq... --out ...json

Matriz BBVA (Modo A/B x perfiles de estudio virtual)::

    python apps/api-python/scripts/dia_d_estudio_smoke_api.py \\
        --ticker BBVA --instrument-id cmvq... --matrix

La política se envía inline (``enabled=true`` por defecto) y queda congelada en
el run: dinero virtual; no guarda, promueve ni modifica la política activa de la
cuenta.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

API_BASE = "http://127.0.0.1:8000/api"
_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_EVIDENCE_DIR = (
    _ROOT / "docs" / "engineering" / "evidence" / "dia-d-estudio-2026-12-19"
)

# Knobs congelados de la política activa del run SAN 75da5cf7... con
# enabled=true (dinero virtual; no modifica la política activa de la cuenta).
SMOKE_POLICY: dict[str, Any] = {
    "enabled": True,
    "feedbackMode": "governed",
    "riskBudgetPct": 6.0,
    "buyNotionalMax": 5000.0,
    "buyNotionalMin": 100.0,
    "cashReserveMin": 0.0,
    "maxPositionPct": 20.0,
    "minNamesTarget": 3,
    "sellNotionalMin": 50.0,
    "autoAdoptTopRank": 1,
    "maxOpenPositions": 10,
    "maxSingleNamePct": 20.0,
    "buyNotionalDayMax": None,
    "portfolioGrossMax": None,
    "buyNotionalWeekMax": None,
    "maxRiskPerTradePct": 1.0,
    "autoRotateOnDegrade": True,
    "requireLabValidated": True,
    "maxSectorExposurePct": 40.0,
}

# Perfiles de estudio declarados (además del perfil legado "smoke" para
# mantener intacto el comportamiento del CLI previo).
STUDY_POLICY_PROFILES: dict[str, dict[str, Any]] = {
    "estudio_20": {
        "enabled": True,
        "buyNotionalMax": 20000.0,
        "maxPositionPct": 20.0,
        "maxSingleNamePct": 20.0,
        "riskBudgetPct": 10.0,
        "maxRiskPerTradePct": 2.0,
    },
    "estudio_concentrado": {
        "enabled": True,
        "buyNotionalMax": 100000.0,
        "maxPositionPct": 95.0,
        "maxSingleNamePct": 95.0,
        "riskBudgetPct": 10.0,
        "maxRiskPerTradePct": 10.0,
        "maxOpenPositions": 1,
        "targetPositions": 1,
        "minNamesTarget": 1,
        "maxSectorExposurePct": 95.0,
        "maxCorrelationClusterExposurePct": 95.0,
        "cashReserveMin": 0.0,
    },
}

POLICY_PROFILES: tuple[str, ...] = ("smoke", *STUDY_POLICY_PROFILES.keys())

MATRIX_CASES: tuple[tuple[str, str], ...] = (
    ("A", "estudio_20"),
    ("A", "estudio_concentrado"),
    ("B", "estudio_20"),
    ("B", "estudio_concentrado"),
)

_ACTIVE_RUN_STATUSES = frozenset({"queued", "running"})


def build_study_policy(
    profile: str = "smoke",
    *,
    policy_enabled: bool = True,
) -> dict[str, Any]:
    """Devuelve la política inline del run partiendo de ``SMOKE_POLICY``."""
    if profile not in POLICY_PROFILES:
        raise ValueError(f"unknown_policy_profile:{profile}")
    overrides = {} if profile == "smoke" else STUDY_POLICY_PROFILES[profile]
    policy = {**SMOKE_POLICY, **overrides}
    policy["enabled"] = bool(policy_enabled)
    return policy


def build_request_payload(
    *,
    ticker: str,
    instrument_id: str,
    t0: str,
    t1: str,
    mode: str = "B",
    policy_profile: str = "smoke",
    policy_enabled: bool = True,
    max_trading_days: int = 1600,
) -> dict[str, Any]:
    normalized_mode = str(mode).strip().upper()
    if normalized_mode not in {"A", "B"}:
        raise ValueError(f"unknown_mode:{mode}")
    payload: dict[str, Any] = {
        "t0": t0,
        "t1": t1,
        "mode": normalized_mode,
        "seed": 0,
        "initialCapital": 100000.0,
        "slippageBps": 5.0,
        "valueSymbol": ticker,
        "valueInstrumentId": instrument_id,
        "computeContrast": False,
        "maxTradingDays": int(max_trading_days),
        "allowSectorAsOfFallback": False,
        "policy": build_study_policy(
            policy_profile, policy_enabled=policy_enabled
        ),
    }
    if normalized_mode == "B":
        payload["labPoolTopK"] = 5
    return payload


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Smoke económico DÍA-D vía API")
    parser.add_argument("--ticker", required=True)
    parser.add_argument("--instrument-id", required=True)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--matrix", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--t0", default="2021-12-21")
    parser.add_argument("--t1", default="2026-12-21")
    parser.add_argument("--timeout-s", type=float, default=900.0)
    parser.add_argument("--mode", choices=("A", "B"), default="B")
    parser.add_argument(
        "--policy-profile",
        choices=POLICY_PROFILES,
        default="smoke",
    )
    parser.add_argument(
        "--policy-enabled",
        action="store_true",
        default=True,
        help="Congela policy enabled=true (por defecto; smoke económico)",
    )
    parser.add_argument(
        "--no-policy-enabled",
        dest="policy_enabled",
        action="store_false",
    )
    parser.add_argument("--api-base", default=API_BASE)
    args = parser.parse_args(argv)
    if not args.matrix and args.out is None:
        parser.error("--out es requerido salvo con --matrix")
    return args


def _iso_now() -> str:
    return (
        datetime.now(UTC)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _preflight_row(
    base: str, ticker: str, t0: str
) -> dict[str, Any]:
    preflight = requests.get(
        f"{base}/dia-d-sim/pit-preflight",
        params={"symbol": ticker, "t0": t0},
        timeout=90,
    )
    preflight.raise_for_status()
    pf = preflight.json()
    pf_row = next(
        (row for row in pf.get("instruments", []) if row.get("symbol") == ticker),
        None,
    )
    if not pf.get("ok") or pf_row is None or pf_row.get("gaps"):
        raise SystemExit(
            f"preflight_not_ready:{ticker}:{json.dumps(pf_row, ensure_ascii=False)}"
        )
    print(
        json.dumps(
            {
                "preflight": {
                    "ok": pf.get("ok"),
                    "t0": pf.get("t0"),
                    "symbol": ticker,
                    "earliestCertifiableDate": pf_row.get("earliestCertifiableDate"),
                    "sector": pf_row.get("sector"),
                    "sectorAsOf": pf_row.get("sectorAsOf"),
                    "faPitStatus": pf_row.get("faPitStatus"),
                    "faFirstAvailableAt": pf_row.get("faFirstAvailableAt"),
                }
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return pf_row


def wait_for_no_active_run(
    base: str,
    *,
    timeout_s: float = 300.0,
    poll_s: float = 3.0,
) -> None:
    """Espera a que la cuenta no tenga runs encolados/en curso."""
    deadline = time.monotonic() + max(0.0, float(timeout_s))
    last_active: list[str] = []
    last_error: str | None = None
    while time.monotonic() < deadline:
        try:
            resp = requests.get(
                f"{base}/dia-d-sim/runs", params={"limit": 20}, timeout=60
            )
            if resp.status_code == 200:
                body = resp.json() or {}
                runs = body.get("runs") if isinstance(body, dict) else []
                last_active = [
                    str(row.get("id"))
                    for row in (runs or [])
                    if isinstance(row, dict)
                    and str(row.get("status") or "") in _ACTIVE_RUN_STATUSES
                ]
                if not last_active:
                    return
        except Exception as exc:  # noqa: BLE001 — reintentar hasta timeout
            last_error = f"{type(exc).__name__}:{exc}"
        time.sleep(poll_s)
    raise SystemExit(
        f"timeout_waiting_active_runs:{','.join(last_active) or 'unknown'}"
        f":{last_error or 'sin_detalle'}"
    )


def create_run_when_free(
    base: str,
    payload: dict[str, Any],
    *,
    timeout_s: float,
    attempts: int = 3,
) -> dict[str, Any]:
    """Encola un run evitando reutilizar un run ajeno si ``created=false``."""
    for attempt in range(1, attempts + 1):
        created = requests.post(f"{base}/dia-d-sim/runs", json=payload, timeout=60)
        if created.status_code >= 400:
            raise SystemExit(
                f"create_failed:{created.status_code}:{created.text[:500]}"
            )
        run = created.json()
        if run.get("created") is not False:
            return run
        print(
            json.dumps(
                {
                    "created": False,
                    "reusedRunId": run.get("id"),
                    "attempt": attempt,
                    "detail": "Run activo ajeno: esperando y relanzando.",
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        wait_for_no_active_run(base, timeout_s=min(300.0, float(timeout_s)))
    raise SystemExit("run_reused_after_retries")


def _artifact_summary(
    run: dict[str, Any],
) -> dict[str, Any]:
    result = run.get("result") or {}
    metrics = result.get("metrics") or {}
    curve = result.get("dailyCurve") or []
    fills = [
        fill
        for row in curve
        if isinstance(row, dict)
        for fill in (row.get("fills") or [])
        if isinstance(fill, dict)
    ]
    buys = [f for f in fills if str(f.get("side") or "").upper() == "BUY"]
    sells = [f for f in fills if str(f.get("side") or "").upper() == "SELL"]
    policy_identity = result.get("policyIdentity") or {}
    knobs = (
        policy_identity.get("knobs")
        if isinstance(policy_identity, dict)
        else None
    ) or {}
    return {
        "status": run.get("status"),
        "error": run.get("error"),
        "feedbackApplied": result.get("feedbackApplied"),
        "feedbackJournalRecorded": result.get("feedbackJournalRecorded"),
        "studyExperiment": result.get("studyExperiment"),
        "verdict": result.get("verdict")
        or result.get("dictamen")
        or (
            result.get("study")
            if isinstance(result.get("study"), dict)
            else None
        ),
        "resultKeys": sorted(result.keys())[:80],
        "policyEnabled": knobs.get("enabled") if isinstance(knobs, dict) else None,
        "policyFrozen": (
            policy_identity.get("frozen")
            if isinstance(policy_identity, dict)
            else None
        ),
        "buyNotionalMax": (
            knobs.get("buyNotionalMax") if isinstance(knobs, dict) else None
        ),
        "maxPositionPct": (
            knobs.get("maxPositionPct") if isinstance(knobs, dict) else None
        ),
        "fills": len(fills),
        "buys": len(buys),
        "sells": len(sells),
        "closedRoundTrips": len(metrics.get("closedRoundTrips") or []),
        "sessions": len(curve),
        "truncated": result.get("truncated"),
        "declaredGaps": result.get("declaredGaps"),
        "effectiveWindow": result.get("effectiveWindow"),
        "netReturnPct": metrics.get("netReturnPct"),
        "buyHoldReturnPct": metrics.get("buyHoldReturnPct"),
        "excessVsBuyHoldPct": metrics.get("excessVsBuyHoldPct"),
        "maxDrawdownPct": metrics.get("maxDrawdownPct"),
        "turnover": metrics.get("turnover"),
        "avgExposure": metrics.get("avgExposure"),
        "valueVerdict": result.get("valueVerdict"),
    }


def verify_artifact(
    artifact: dict[str, Any],
    *,
    require_trades: bool = True,
    expect_enabled: bool = True,
) -> list[str]:
    """Reglas de aceptación de un artefacto de simulación DÍA-D por valor."""
    failures: list[str] = []
    run = artifact.get("run") or {}
    result = run.get("result") or {}
    payload = artifact.get("requestPayload") or {}
    if str(run.get("status") or "") != "completed":
        failures.append(f"run_status:{run.get('status')}")
    if result.get("truncated") is not False:
        failures.append("result_truncated_or_unknown")
    gaps = result.get("declaredGaps")
    if gaps:
        failures.append(
            "declared_gaps:" + ",".join(str(g) for g in (gaps or []))
        )
    requested = result.get("requestedWindow") or {}
    if requested and (
        requested.get("t0") != payload.get("t0")
        or requested.get("t1") != payload.get("t1")
    ):
        failures.append("requested_window_mismatch")
    effective = result.get("effectiveWindow") or {}
    if (
        not isinstance(effective, dict)
        or effective.get("t0") != payload.get("t0")
        or effective.get("t1") != payload.get("t1")
    ):
        failures.append("effective_window_incomplete")
    sessions = effective.get("sessions") if isinstance(effective, dict) else None
    if not isinstance(sessions, int) or sessions <= 0:
        failures.append("effective_sessions_missing")
    elif result.get("usedTradingDays") not in (None, sessions):
        failures.append("used_trading_days_mismatch")

    policy_identity = result.get("policyIdentity") or {}
    knobs = (
        policy_identity.get("knobs")
        if isinstance(policy_identity, dict)
        else None
    ) or {}
    if not isinstance(knobs, dict):
        knobs = {}
    expected_enabled_value = bool(expect_enabled)
    if knobs.get("enabled") is not expected_enabled_value:
        failures.append(
            f"policy_enabled:{knobs.get('enabled')}!={expected_enabled_value}"
        )
    if (
        not isinstance(policy_identity, dict)
        or policy_identity.get("frozen") is not True
    ):
        failures.append("policy_not_frozen")
    requested_policy = payload.get("policy") or {}
    if isinstance(requested_policy, dict):
        for key in (
            "buyNotionalMax",
            "maxPositionPct",
            "maxSingleNamePct",
            "riskBudgetPct",
            "maxRiskPerTradePct",
            "maxOpenPositions",
            "targetPositions",
            "minNamesTarget",
            "maxSectorExposurePct",
            "maxCorrelationClusterExposurePct",
            "cashReserveMin",
        ):
            if key in requested_policy and knobs.get(key) != requested_policy[key]:
                failures.append(f"policy_knob_mismatch:{key}")

    curve = result.get("dailyCurve") or []
    fills = [
        fill
        for row in curve
        if isinstance(row, dict)
        for fill in (row.get("fills") or [])
        if isinstance(fill, dict)
    ]
    buys = [f for f in fills if str(f.get("side") or "").upper() == "BUY"]
    sells = [f for f in fills if str(f.get("side") or "").upper() == "SELL"]
    closed = (result.get("metrics") or {}).get("closedRoundTrips") or []
    if require_trades:
        if not fills:
            failures.append("no_fills")
        if not buys:
            failures.append("no_buys")
        if not sells:
            failures.append("no_sells")
        if len(closed) <= 0:
            failures.append("no_closed_round_trips")
    return failures


def run_and_archive(
    base: str,
    payload: dict[str, Any],
    *,
    out_path: Path,
    pf_row: dict[str, Any],
    timeout_s: float,
    require_trades: bool,
    expect_enabled: bool,
) -> tuple[dict[str, Any], list[str]]:
    wait_for_no_active_run(base, timeout_s=min(300.0, float(timeout_s)))
    run = create_run_when_free(base, payload, timeout_s=timeout_s)
    run_id = str(run["id"])
    print(
        json.dumps(
            {"runId": run_id, "status": run.get("status"), "created": run.get("created")},
            ensure_ascii=False,
        ),
        flush=True,
    )
    deadline = time.monotonic() + float(timeout_s)
    last_status = None
    while time.monotonic() < deadline:
        resp = requests.get(f"{base}/dia-d-sim/runs/{run_id}", timeout=90)
        resp.raise_for_status()
        current = resp.json()
        status = str(current.get("status") or "")
        if status != last_status:
            last_status = status
            print(
                json.dumps(
                    {
                        "runId": run_id,
                        "status": status,
                        "progress": current.get("progress"),
                        "error": current.get("error"),
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
        if status in {"completed", "failed", "cancelled"}:
            artifact = {
                "schemaVersion": "dia-d-estudio-smoke-api-v1",
                "generatedAt": _iso_now(),
                "apiBase": base,
                "requestPayload": payload,
                "preflight": pf_row,
                "run": current,
            }
            artifact["summary"] = _artifact_summary(current)
            failures = verify_artifact(
                artifact,
                require_trades=require_trades,
                expect_enabled=expect_enabled,
            )
            artifact["verification"] = {
                "ok": not failures,
                "failures": failures,
            }
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(
                json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            print(
                json.dumps(
                    {
                        "runId": run_id,
                        "status": status,
                        "out": str(out_path),
                        "verification": artifact["verification"],
                        "summary": artifact["summary"],
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
            return artifact, failures
        time.sleep(3)
    raise SystemExit(f"timeout_waiting_run:{run_id}:last={last_status}")


def _digest(value: Any) -> str:
    raw = json.dumps(
        value, sort_keys=True, ensure_ascii=False, default=str
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _safe_get(
    url: str, *, params: dict[str, Any] | None = None
) -> dict[str, Any]:
    try:
        resp = requests.get(url, params=params, timeout=90)
        body: Any
        try:
            body = resp.json()
        except Exception:  # noqa: BLE001
            body = resp.text[:2000]
        return {
            "statusCode": resp.status_code,
            "ok": bool(resp.ok),
            "body": body if resp.ok else None,
            "error": None if resp.ok else body,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "statusCode": None,
            "ok": False,
            "body": None,
            "error": f"{type(exc).__name__}:{exc}",
        }


def _database_url() -> str | None:
    env_url = os.environ.get("DATABASE_URL")
    if env_url:
        return env_url
    env_path = Path(__file__).resolve().parents[3] / ".env"
    if not env_path.exists():
        return None
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("DATABASE_URL="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def _sanitize_db_dsn(url: str) -> str:
    """Adapta el DSN estilo Prisma/SQLAlchemy a libpq (sin `schema=`)."""
    dsn = url.replace("postgresql+psycopg://", "postgresql://", 1)
    parts = urlsplit(dsn)
    if not parts.query:
        return dsn
    query = urlencode(
        [(key, value) for key, value in parse_qsl(parts.query) if key != "schema"]
    )
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def _strategy_top_from_db(instrument_id: str) -> dict[str, Any]:
    url = _database_url()
    if not url:
        return {
            "statusCode": None,
            "ok": False,
            "body": None,
            "error": "DATABASE_URL unavailable for strategy-top fallback",
        }
    try:
        import psycopg  # type: ignore[import-not-found]

        dsn = _sanitize_db_dsn(url)
        with psycopg.connect(dsn) as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, instrument_id, symbol, timeframe, period_label,
                       status, version, evidence_level, slots,
                       coach_headline, coach_facts, created_at, updated_at
                FROM instrument_strategy_tops
                WHERE instrument_id = %s AND timeframe = %s
                """,
                (instrument_id, "1d"),
            )
            row = cur.fetchone()
        if row is None:
            return {"statusCode": 404, "ok": False, "body": None, "error": "not found"}
        data = {
            "artifactType": "ART-INSTRUMENT-TOP",
            "schemaVersion": "1.0.0",
            "id": row[0],
            "instrumentId": row[1],
            "symbol": row[2],
            "timeframe": row[3],
            "periodLabel": row[4],
            "status": row[5],
            "version": row[6],
            "evidenceLevel": row[7],
            "slots": row[8],
            "coachHeadline": row[9],
            "coachFacts": row[10],
            "createdAt": row[11].isoformat() if row[11] else None,
            "updatedAt": row[12].isoformat() if row[12] else None,
        }
        return {
            "statusCode": 200,
            "ok": True,
            "body": {"data": data},
            "error": None,
            "source": "db_fallback",
        }
    except Exception as exc:  # noqa: BLE001
        return {"statusCode": None, "ok": False, "body": None, "error": str(exc)}


def capture_snapshot(
    base: str, ticker: str, instrument_id: str
) -> dict[str, Any]:
    active = _safe_get(f"{base}/portfolio-auto-policy")
    saved = _safe_get(f"{base}/portfolio-auto-policy/saved")
    top = _safe_get(
        f"{base}/instruments/{instrument_id}/strategy-top",
        params={"timeframe": "1d"},
    )
    if not top.get("ok"):
        # El DTO de la ruta exige `stars` en cada slot y el feedback de estudio
        # guarda slots reducidos; para la trazabilidad leemos la fila vigente.
        top = _strategy_top_from_db(instrument_id)
    feedback = _safe_get(
        f"{base}/dia-d-sim/value-feedback/latest",
        params={"symbol": ticker, "instrumentId": instrument_id},
    )
    return {
        "capturedAt": _iso_now(),
        "activePolicy": active,
        "savedPolicies": saved,
        "strategyTop": top,
        "valueFeedbackLatest": feedback,
        "digests": {
            "activePolicy": _digest(active.get("body")),
            "savedPolicies": _digest(saved.get("body")),
        },
    }


def compare_policy_snapshots(
    before: dict[str, Any], after: dict[str, Any]
) -> dict[str, Any]:
    before_digests = before.get("digests") or {}
    after_digests = after.get("digests") or {}
    active_unchanged = before_digests.get("activePolicy") == after_digests.get(
        "activePolicy"
    )
    saved_unchanged = before_digests.get("savedPolicies") == after_digests.get(
        "savedPolicies"
    )
    return {
        "activePolicyUnchanged": active_unchanged,
        "savedPoliciesUnchanged": saved_unchanged,
        "ok": active_unchanged and saved_unchanged,
    }


def _run_matrix(args: argparse.Namespace, base: str) -> int:
    ticker = args.ticker.strip().upper()
    out_dir = (
        args.out_dir
        if args.out_dir is not None
        else (
            args.out.parent
            if args.out is not None
            else DEFAULT_EVIDENCE_DIR
        )
    )
    pf_row = _preflight_row(base, ticker, args.t0)
    before = capture_snapshot(base, ticker, args.instrument_id)
    results: list[dict[str, Any]] = []
    all_failures: list[str] = []
    for mode, profile in MATRIX_CASES:
        payload = build_request_payload(
            ticker=ticker,
            instrument_id=args.instrument_id,
            t0=args.t0,
            t1=args.t1,
            mode=mode,
            policy_profile=profile,
            policy_enabled=bool(args.policy_enabled),
        )
        out_path = out_dir / f"{ticker.lower()}-sim-{mode}-{profile}.json"
        try:
            artifact, failures = run_and_archive(
                base,
                payload,
                out_path=out_path,
                pf_row=pf_row,
                timeout_s=float(args.timeout_s),
                require_trades=bool(args.policy_enabled),
                expect_enabled=bool(args.policy_enabled),
            )
            results.append(
                {
                    "mode": mode,
                    "policyProfile": profile,
                    "out": str(out_path),
                    "runId": (artifact.get("run") or {}).get("id"),
                    "verification": artifact.get("verification"),
                    "summary": artifact.get("summary"),
                }
            )
            for item in failures:
                all_failures.append(f"{mode}/{profile}:{item}")
        except SystemExit as exc:
            results.append(
                {
                    "mode": mode,
                    "policyProfile": profile,
                    "out": str(out_path),
                    "error": str(exc),
                }
            )
            all_failures.append(f"{mode}/{profile}:{exc}")
    after = capture_snapshot(base, ticker, args.instrument_id)
    policy_check = compare_policy_snapshots(before, after)
    snapshot = {
        "schemaVersion": "dia-d-estudio-policy-snapshot-v1",
        "generatedAt": _iso_now(),
        "ticker": ticker,
        "instrumentId": args.instrument_id,
        "before": before,
        "after": after,
        "policyCheck": policy_check,
        "matrix": results,
        "failures": all_failures,
        "verification": {
            "ok": policy_check["ok"] and not all_failures,
            "policyCheck": policy_check,
            "failures": all_failures,
        },
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    snapshot_path = out_dir / f"{ticker.lower()}-policy-snapshot-antes-despues.json"
    snapshot_path.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "matrixDone": True,
                "snapshot": str(snapshot_path),
                "policyCheck": policy_check,
                "failures": all_failures,
                "ok": snapshot["verification"]["ok"],
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0 if snapshot["verification"]["ok"] else 2


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    ticker = args.ticker.strip().upper()
    base = str(args.api_base).rstrip("/")
    if args.matrix:
        return _run_matrix(args, base)

    payload = build_request_payload(
        ticker=ticker,
        instrument_id=args.instrument_id,
        t0=args.t0,
        t1=args.t1,
        mode=args.mode,
        policy_profile=args.policy_profile,
        policy_enabled=bool(args.policy_enabled),
    )
    pf_row = _preflight_row(base, ticker, args.t0)
    artifact, failures = run_and_archive(
        base,
        payload,
        out_path=Path(args.out),
        pf_row=pf_row,
        timeout_s=float(args.timeout_s),
        require_trades=bool(args.policy_enabled),
        expect_enabled=bool(args.policy_enabled),
    )
    status = str((artifact.get("run") or {}).get("status") or "")
    if status != "completed":
        return 2
    return 0 if not failures else 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Reproduce estudios DÍA-D Modo B (ACS/BBVA/SAN/ITX) contra la API local.

No relaja PIT: ``allowSectorAsOfFallback=false``. Dinero virtual.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "http://127.0.0.1:8000/api"
ACCOUNT = "default-account-seed"
OUT = Path(__file__).resolve().parent

RUNS = [
    {
        "label": "ACS",
        "baselineId": "d70befca33c34fd9993edd731",
        "payloadFile": "baseline-payload-ACS-d70befca33c34fd9993edd731.json",
    },
    {
        "label": "BBVA",
        "baselineId": "952f4c76be0343c086f1bb67c",
        "payloadFile": "baseline-payload-BBVA-952f4c76be0343c086f1bb67c.json",
    },
    {
        "label": "SAN",
        "baselineId": "b60745ff943343cfb0e1f5751",
        "payloadFile": "baseline-payload-SAN-b60745ff943343cfb0e1f5751.json",
    },
    {
        "label": "ITX",
        "baselineId": "063c149a12c6416eae1ea8b6b",
        "payloadFile": "baseline-payload-ITX-063c149a12c6416eae1ea8b6b.json",
    },
]


def _request(method: str, path: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "X-Account-Id": ACCOUNT,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"{method} {path} -> {exc.code}: {detail}") from exc


def _load_payload(name: str) -> dict:
    raw = (OUT / name).read_text(encoding="utf-8-sig")
    payload = json.loads(raw)
    for banned in ("preset", "executables", "barsBySymbol", "labCandidates"):
        payload.pop(banned, None)
    payload["allowSectorAsOfFallback"] = False
    payload["mode"] = "B"
    payload["computeContrast"] = False
    return payload


def _wait(run_id: str, timeout_s: int = 3600) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        listing = _request("GET", "/dia-d-sim/runs?limit=20")
        match = next((row for row in listing.get("runs") or [] if row.get("id") == run_id), None)
        run = match or _request("GET", f"/dia-d-sim/runs/{run_id}")
        status = str(run.get("status") or "")
        progress = run.get("progress") or {}
        print(
            f"  {run_id} status={status} "
            f"day={progress.get('day') or progress.get('cursorDay')} "
            f"used={progress.get('usedTradingDays')}",
            flush=True,
        )
        if status in {"completed", "failed", "cancelled"}:
            return _request("GET", f"/dia-d-sim/runs/{run_id}")
        time.sleep(8)
    raise SystemExit(f"timeout waiting for {run_id}")


def _summary(run: dict) -> dict:
    result = run.get("result") or {}
    metrics = result.get("metrics") or {}
    verdict = result.get("valueVerdict") or {}
    payload = run.get("payload") or {}
    return {
        "id": run.get("id"),
        "status": run.get("status"),
        "error": run.get("error"),
        "valueSymbol": payload.get("valueSymbol"),
        "t0": payload.get("t0"),
        "t1": payload.get("t1"),
        "mode": payload.get("mode"),
        "allowSectorAsOfFallback": payload.get("allowSectorAsOfFallback"),
        "policy": payload.get("policy"),
        "studyExperiment": result.get("studyExperiment"),
        "usedTradingDays": result.get("usedTradingDays"),
        "requestedTradingDays": result.get("requestedTradingDays"),
        "truncated": result.get("truncated"),
        "qualityPassed": (result.get("qualityGate") or {}).get("passed"),
        "declaredGaps": result.get("declaredGaps"),
        "priceBasis": result.get("priceBasis"),
        "netReturnPct": metrics.get("netReturnPct"),
        "buyHoldReturnPct": metrics.get("buyHoldReturnPct"),
        "excessVsBuyHoldPct": metrics.get("excessVsBuyHoldPct"),
        "avgExposure": metrics.get("avgExposure"),
        "avgCashWeight": metrics.get("avgCashWeight"),
        "maxDrawdownPct": metrics.get("maxDrawdownPct"),
        "closedRoundTrips": len(metrics.get("closedRoundTrips") or []),
        "verdict": verdict.get("verdict"),
        "reason": verdict.get("reason"),
        "feedbackApplied": result.get("feedbackApplied"),
        "inputHash": result.get("inputHash") or run.get("inputHash"),
    }


def main(argv: list[str]) -> int:
    labels = {item.upper() for item in argv[1:]} if len(argv) > 1 else None
    summaries = []
    for spec in RUNS:
        if labels and spec["label"] not in labels:
            continue
        payload = _load_payload(spec["payloadFile"])
        print(f"POST {spec['label']} baseline={spec['baselineId']}", flush=True)
        created = _request("POST", "/dia-d-sim/runs", payload)
        run_id = created["id"]
        print(f"  created {run_id} status={created.get('status')}", flush=True)
        finished = _wait(run_id)
        summary = _summary(finished)
        summary["baselineId"] = spec["baselineId"]
        summaries.append(summary)
        out = OUT / f"repro-{spec['label']}-{run_id}.json"
        out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        if finished.get("status") != "completed":
            return 2
    (OUT / "repro-summary.json").write_text(
        json.dumps(summaries, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

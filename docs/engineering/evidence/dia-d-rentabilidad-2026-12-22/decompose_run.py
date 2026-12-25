"""Descompone un run DÍA-D: caja, exposición, fills, salidas, sizing y B&H."""

from __future__ import annotations

import json
import sys
import urllib.request
from collections import Counter
from pathlib import Path

API = "http://127.0.0.1:8000/api"
ACCOUNT = "default-account-seed"
OUT = Path(__file__).resolve().parent


def _get(run_id: str) -> dict:
    req = urllib.request.Request(
        f"{API}/dia-d-sim/runs/{run_id}",
        headers={"X-Account-Id": ACCOUNT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8"))


def decompose(run: dict) -> dict:
    result = run.get("result") or {}
    metrics = result.get("metrics") or {}
    payload = run.get("payload") or {}
    policy = payload.get("policy") or {}
    curve = result.get("dailyCurve") or []
    days = 0
    invested = 0
    cash_days = 0
    max_exposure = 0.0
    fills: list[dict] = []
    exit_hist: Counter[str] = Counter()
    veto_hist: Counter[str] = Counter()
    buy_notionals: list[float] = []
    sell_partials = 0
    sell_fullish = 0
    for row in curve:
        if not isinstance(row, dict):
            continue
        days += 1
        equity = float(row.get("equity") or 0.0)
        cash = float(row.get("cash") or 0.0)
        exposure = 0.0 if equity <= 0 else max(0.0, 1.0 - (cash / equity))
        max_exposure = max(max_exposure, exposure)
        positions = row.get("positions") or {}
        open_qty = sum(float(v or 0.0) for v in positions.values())
        if open_qty > 1e-8:
            invested += 1
        else:
            cash_days += 1
        for code in row.get("vetoReasonCodes") or []:
            veto_hist[str(code)] += 1
        for fill in row.get("fills") or []:
            if not isinstance(fill, dict):
                continue
            fills.append(fill)
            side = str(fill.get("side") or "").upper()
            qty = float(fill.get("quantity") or 0.0)
            px = float(fill.get("fillPrice") or fill.get("open") or 0.0)
            if side == "BUY":
                buy_notionals.append(qty * px)
            if side == "SELL":
                for code in fill.get("exitReasonCodes") or row.get("exitReasonCodes") or []:
                    exit_hist[str(code)] += 1
                remaining = float((row.get("positions") or {}).get(fill.get("symbol"), 0.0) or 0.0)
                if remaining > 1e-6:
                    sell_partials += 1
                else:
                    sell_fullish += 1
    capital = float(payload.get("initialCapital") or 100000.0)
    buy_max = float(policy.get("buyNotionalMax") or 0.0)
    pos_pct = float(policy.get("maxPositionPct") or 0.0)
    risk_pct = float(policy.get("maxRiskPerTradePct") or 0.0)
    funnel = result.get("studyFunnel") or {}
    top = None
    if isinstance(funnel, dict):
        ranking = funnel.get("top3") or funnel.get("ranking") or funnel.get("selected")
        top = ranking
    return {
        "id": run.get("id"),
        "symbol": payload.get("valueSymbol"),
        "status": run.get("status"),
        "t0": payload.get("t0"),
        "t1": payload.get("t1"),
        "fallback": payload.get("allowSectorAsOfFallback"),
        "policy": {
            "buyNotionalMax": buy_max,
            "maxPositionPct": pos_pct,
            "maxRiskPerTradePct": risk_pct,
            "maxOpenPositions": policy.get("maxOpenPositions"),
        },
        "days": days,
        "investedDays": invested,
        "cashDays": cash_days,
        "investedPct": None if days == 0 else round(100.0 * invested / days, 4),
        "maxExposureCurve": round(max_exposure, 6),
        "avgExposure": metrics.get("avgExposure"),
        "avgCashWeight": metrics.get("avgCashWeight"),
        "netReturnPct": metrics.get("netReturnPct"),
        "buyHoldReturnPct": metrics.get("buyHoldReturnPct"),
        "excessVsBuyHoldPct": metrics.get("excessVsBuyHoldPct"),
        "priceBasis": result.get("priceBasis"),
        "priceBasisNote": result.get("priceBasisNote"),
        "fills": len(fills),
        "buys": sum(1 for f in fills if str(f.get("side")).upper() == "BUY"),
        "sells": sum(1 for f in fills if str(f.get("side")).upper() == "SELL"),
        "sellPartialsObserved": sell_partials,
        "sellClosedObserved": sell_fullish,
        "buyNotionalMin": None if not buy_notionals else round(min(buy_notionals), 4),
        "buyNotionalMaxObserved": None if not buy_notionals else round(max(buy_notionals), 4),
        "buyNotionalMean": None
        if not buy_notionals
        else round(sum(buy_notionals) / len(buy_notionals), 4),
        "buyVsCapPct": None
        if not buy_notionals or buy_max <= 0
        else round(100.0 * (sum(buy_notionals) / len(buy_notionals)) / buy_max, 4),
        "buyVsCapitalPct": None
        if not buy_notionals
        else round(100.0 * (sum(buy_notionals) / len(buy_notionals)) / capital, 4),
        "exitHistogram": dict(exit_hist),
        "vetoHistogram": dict(veto_hist),
        "closedRoundTrips": len(metrics.get("closedRoundTrips") or []),
        "verdict": (result.get("valueVerdict") or {}).get("verdict"),
        "reason": (result.get("valueVerdict") or {}).get("reason"),
        "studyExperiment": result.get("studyExperiment"),
        "strategyIdentity": result.get("strategyIdentity"),
        "funnelTop": top,
        "signalEvalStats": result.get("signalEvalStats"),
        "qualityAdjCloseRatio": (result.get("qualityGate") or {}).get("adjCloseRatio"),
    }


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        raise SystemExit("usage: decompose_run.py RUN_ID [RUN_ID...]")
    reports = []
    for run_id in argv[1:]:
        run = _get(run_id)
        report = decompose(run)
        reports.append(report)
        path = OUT / f"decomp-{report.get('symbol')}-{run_id}.json"
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
    (OUT / "decomp-batch.json").write_text(
        json.dumps(reports, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

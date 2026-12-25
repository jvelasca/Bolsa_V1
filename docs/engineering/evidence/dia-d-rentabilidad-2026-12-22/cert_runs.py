"""Recertifica ACS/BBVA/SAN/ITX con el modelo pre-registrado.

Fallback off. Política concentrada congelada en el run. Dinero virtual.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from repro_runs import RUNS, _load_payload, _request, _summary, _wait

OUT = Path(__file__).resolve().parent

CONCENTRATED = {
    "enabled": True,
    "feedbackMode": "governed",
    "riskBudgetPct": 10.0,
    "buyNotionalMax": 100000.0,
    "buyNotionalMin": 100.0,
    "cashReserveMin": 0.0,
    "maxPositionPct": 95.0,
    "minNamesTarget": 1,
    "sellNotionalMin": 50.0,
    "targetPositions": 1,
    "autoAdoptTopRank": 1,
    "maxOpenPositions": 1,
    "maxSingleNamePct": 95.0,
    "buyNotionalDayMax": None,
    "portfolioGrossMax": None,
    "buyNotionalWeekMax": None,
    "maxRiskPerTradePct": 10.0,
    "autoRotateOnDegrade": True,
    "requireLabValidated": True,
    "maxSectorExposurePct": 95.0,
    "maxCorrelationClusterExposurePct": 95.0,
}


def _cert_payload(name: str) -> dict:
    payload = _load_payload(name)
    payload["policy"] = dict(CONCENTRATED)
    payload["allowSectorAsOfFallback"] = False
    payload["mode"] = "B"
    payload["initialCapital"] = 100000.0
    payload["maxTradingDays"] = 1600
    payload.pop("savedPolicyId", None)
    return payload


def main(argv: list[str]) -> int:
    labels = {item.upper() for item in argv[1:]} if len(argv) > 1 else None
    prefix = "pilot" if labels == {"ACS"} else "cert"
    summaries = []
    for spec in RUNS:
        if labels and spec["label"] not in labels:
            continue
        payload = _cert_payload(spec["payloadFile"])
        print(f"POST {spec['label']} model=preregistered-concentrated", flush=True)
        created = _request("POST", "/dia-d-sim/runs", payload)
        run_id = created["id"]
        print(f"  created {run_id} status={created.get('status')}", flush=True)
        finished = _wait(run_id)
        summary = _summary(finished)
        summary["baselineId"] = spec["baselineId"]
        summary["model"] = "preregistered-concentrated-hold-selection"
        summaries.append(summary)
        out = OUT / f"{prefix}-{spec['label']}-{run_id}.json"
        out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        if finished.get("status") != "completed":
            return 2
    (OUT / f"{prefix}-summary.json").write_text(
        json.dumps(summaries, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

#!/usr/bin/env python3
"""Genera el fixture golden del pack de ficha desde la referencia independiente.

No importa el motor de indicadores. No pisa el replay original de la ficha v2.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from analysis_pack_v2_reference import (  # noqa: E402
    CONVENTIONS,
    PACK_PARAMS,
    build_pack_bars,
    closes_of,
    pack_series,
    pivot_sets,
    series_digest,
    zigzag_pivots,
)

OUT = HERE / "fixtures" / "analysis_pack_v2_golden.json"


def main() -> None:
    bars = build_pack_bars(180)
    series = pack_series(bars)
    prev = bars[-2]
    last = bars[-1]
    closes = closes_of(bars)
    payload = {
        "pack": "analysis_pack_v2",
        "engineVersion": "analysis_engine_v2",
        "reference": "independent-python",
        "note": (
            "Valores esperados calculados por analysis_pack_v2_reference.py. "
            "No son una instantánea de compute.py."
        ),
        "tolerance": {"rel": 1e-9, "abs": 1e-9},
        "params": PACK_PARAMS,
        "conventions": CONVENTIONS,
        "bars": bars,
        "series": {key: series_digest(values) for key, values in series.items()},
        "ratiosLast": {
            f"price_sma_{period}": closes[-1] / float(series[f"sma_{period}"][-1])  # type: ignore[arg-type]
            for period in (7, 20, 50, 100)
        }
        | {
            f"price_ema_{period}": closes[-1] / float(series[f"ema_{period}"][-1])  # type: ignore[arg-type]
            for period in (7, 20, 50, 100)
        },
        "pivotsPreviousBar": {
            "referenceTimestamp": prev["timestamp"],
            "availableAt": last["timestamp"],
            "high": prev["high"],
            "low": prev["low"],
            "close": prev["close"],
            "sets": pivot_sets(float(prev["high"]), float(prev["low"]), float(prev["close"])),
        },
        "zigzag": {
            "reversalPct": 10.0,
            "pivots": zigzag_pivots(bars, 10.0),
            "openTipUnpublished": True,
        },
    }
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Verificación ADR-059.1: diagnóstico BBVA/SAN con corte actual y corte anterior."""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "packages" / "py" / "analytics" / "src"))

from bolsa_analytics.analysis.learning_feed_v1 import (  # noqa: E402
    build_feed_snapshot,
    diagnose_feed,
    merge_feed_snapshot,
)

AUDIT = ROOT / "docs" / "engineering" / "evidence" / "auditoria-ficha-v2-2026-12-23"
OUT = Path(__file__).resolve().parent
BORN_CLOSED = {"neutral", "no_target", "no_invalidation"}
CURRENT_AS_OF = date(2026, 12, 23)
EARLY_CUTS = (date(2025, 4, 2), date(2025, 4, 9))


def _add_weekdays(start: date, bars: int) -> date:
    cursor = start
    added = 0
    while added < bars:
        cursor = cursor + timedelta(days=1)
        if cursor.weekday() < 5:
            added += 1
    return cursor


def _rows(path: Path, instrument: str) -> list[dict]:
    cards = json.loads(path.read_text(encoding="utf-8"))
    rows: list[dict] = []
    for card in cards:
        as_of = date.fromisoformat(card["asOf"])
        status = card["status"]
        publication_status = card["publicationStatus"]
        subsequent: list[date] = []
        observed = card.get("barsObserved")
        if status not in BORN_CLOSED and status != "in_progress" and observed:
            cursor = as_of
            for _ in range(int(observed)):
                cursor = _add_weekdays(cursor, 1)
                subsequent.append(cursor)
        snapshot = build_feed_snapshot(
            card_id=f"{instrument}-{card['publishIndex']}-{card['asOf']}",
            instrument_id=instrument,
            timeframe="1d",
            as_of_bar_date=as_of,
            engine_version="analysis_engine_v2",
            publication={
                "status": publication_status,
                "direction": card.get("direction"),
                "engineVersion": "analysis_engine_v2",
                "indicatorPack": "analysis_pack_v2",
                "barsFingerprint": card.get("barsFingerprint"),
                "thresholds": {"bullishMinPct": 60.0, "bearishMaxPct": 40.0},
                "windowBars": 20,
                "maVotes": [],
                "indicatorVotes": [],
            },
            status=status,
            outcome={
                "barsObserved": observed,
                "referenceExpectancyR": card.get("referenceExpectancyR"),
            },
            published_at=f"{card['asOf']}T00:00:00+00:00",
            subsequent_bar_dates=subsequent,
            regime=None,
            regime_gap="El expediente de auditoría no guarda barras; el régimen no se reclasifica aquí.",
            publish_index=card.get("publishIndex"),
        )
        fed, _ = merge_feed_snapshot(None, snapshot, fed_at=f"{card['asOf']}T18:00:00+00:00")
        rows.append(fed)
    return rows


def _slice_overlap(block: dict) -> dict:
    overlap = dict(block.get("overlap") or {})
    overlap.pop("episodeCardIds", None)
    return {
        "n": block["n"],
        "closedOperable": block["technical"]["closedOperable"],
        "targetHit": block["technical"]["targetHit"],
        "hitRate": block["technical"]["hitRate"],
        "overlap": overlap,
    }


def _summary(diagnosis: dict) -> dict:
    technical = dict(diagnosis["technical"])
    technical.pop("cardIds", None)
    overlap = dict(diagnosis["overlap"])
    overlap.pop("episodeCardIds", None)
    return {
        "n": diagnosis["n"],
        "coverage": diagnosis["coverage"],
        "technical": technical,
        "overlap": overlap,
        "roles": diagnosis["roles"],
        "openWindows": {
            "n": diagnosis["openWindows"]["n"],
            "cardIds": diagnosis["openWindows"]["cardIds"],
        },
        "resolutionDateGaps": {
            "n": diagnosis["resolutionDateGaps"]["n"],
            "cardIds": diagnosis["resolutionDateGaps"]["cardIds"],
        },
        "inconclusive": {
            "n": diagnosis["inconclusive"]["n"],
            "cardIds": diagnosis["inconclusive"]["cardIds"],
        },
        "byDirection": {
            key: _slice_overlap(value) for key, value in diagnosis["byDirection"].items()
        },
        "byTimeframe": {
            key: _slice_overlap(value) for key, value in diagnosis["byTimeframe"].items()
        },
        "byRegime": {
            key: _slice_overlap(value) for key, value in diagnosis["byRegime"].items()
        },
        "artifactHash": diagnosis["artifactHash"],
    }


def main() -> None:
    payload = {
        "source": "auditoria-ficha-v2-2026-12-23 cards JSON",
        "note": (
            "Huecos declarados: sin votos de familia ni régimen, porque el JSON "
            "auditado no los conserva. El recuento de estados, solape y corte "
            "temporal sí se reconstruye. El corte no usa updated_at."
        ),
        "cuts": {},
    }
    coverage_matrix = {}
    temporal = {}
    for cut in (CURRENT_AS_OF, *EARLY_CUTS):
        cut_payload = {"diagnosisAsOf": cut.isoformat(), "instruments": {}}
        coverage_matrix[cut.isoformat()] = {}
        temporal[cut.isoformat()] = {}
        for symbol, filename in (("BBVA.MC", "cards-bbva-mc.json"), ("SAN.MC", "cards-san-mc.json")):
            rows = _rows(AUDIT / filename, symbol)
            diagnosis = diagnose_feed(rows, diagnosis_as_of=cut)
            cut_payload["instruments"][symbol] = _summary(diagnosis)
            coverage_matrix[cut.isoformat()][symbol] = diagnosis["coverage"]
            temporal[cut.isoformat()][symbol] = {
                "n": diagnosis["n"],
                "inProgress": diagnosis["coverage"]["in_progress"],
                "openWindows": diagnosis["openWindows"]["n"],
                "closedOperable": diagnosis["technical"]["closedOperable"],
                "rawClosedOperable": diagnosis["overlap"]["closedOperable"],
                "nonOverlappingEpisodes": diagnosis["overlap"]["nonOverlappingEpisodes"],
                "independentObservations": diagnosis["overlap"]["independentObservations"],
            }
            if cut == CURRENT_AS_OF:
                (OUT / f"diagnosis-{symbol.split('.')[0].lower()}.json").write_text(
                    json.dumps(diagnosis, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
            else:
                (OUT / f"diagnosis-{symbol.split('.')[0].lower()}-asof-{cut.isoformat()}.json").write_text(
                    json.dumps(diagnosis, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
        payload["cuts"][cut.isoformat()] = cut_payload
    (OUT / "diagnosis-bbva-san.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (OUT / "matriz-cobertura-estados.json").write_text(
        json.dumps(coverage_matrix, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (OUT / "reconstruccion-temporal.json").write_text(
        json.dumps(temporal, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

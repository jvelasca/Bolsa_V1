"""Adaptador de solo lectura diagnóstico ADR-059.1 → evaluación de candidatos.

Convierte el bloque cerrado del diagnóstico (ledger ``analysis_outcome_feed``)
en una entrada explícita y auditable para el simulador: activos, timeframe,
régimen, familia alineada/contraria, episodios no solapados y fechas. No mide
de nuevo ni autoriza promociones.
"""

from __future__ import annotations

from typing import Any

from bolsa_analytics.analysis.learning_feed_v1 import (
    HIT_RATE_RULE,
    OVERLAP_RULE,
    TEMPORAL_RULE,
)

SIMULATION_INPUT_VERSION = "simulation_input_v1"
SIMULATION_INPUT_RULE = (
    "Entrada de solo lectura derivada del diagnóstico cerrado. No cambia "
    "umbrales, no promociona y no incorpora información posterior a diagnosisAsOf."
)


def build_candidate_simulation_input(
    diagnosis: dict[str, Any],
    *,
    ledger_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Construye la entrada explícita de candidatos a partir de un diagnóstico."""
    closed_ids = {
        str(card_id)
        for card_id in (diagnosis.get("technical") or {}).get("cardIds") or []
    }
    episode_ids = {
        str(card_id)
        for card_id in (diagnosis.get("overlap") or {}).get("episodeCardIds") or []
    }
    meta: dict[str, dict[str, Any]] = {
        card_id: {
            "cardId": card_id,
            "instrumentId": "unknown",
            "timeframe": "unknown",
            "regime": "undeclared",
            "direction": None,
            "familyAlignments": {},
            "episode": card_id in episode_ids,
        }
        for card_id in closed_ids
    }

    def _apply_dimension(dimension: str, field: str) -> None:
        for key, bucket in (diagnosis.get(dimension) or {}).items():
            for card_id in bucket.get("cardIds") or []:
                item = meta.get(str(card_id))
                if item is not None:
                    item[field] = str(key)

    _apply_dimension("byInstrument", "instrumentId")
    _apply_dimension("byTimeframe", "timeframe")
    _apply_dimension("byRegime", "regime")
    _apply_dimension("byDirection", "direction")

    families: dict[str, dict[str, dict[str, list[str]]]] = {}
    for family, alignments in (diagnosis.get("byFamily") or {}).items():
        families[str(family)] = {}
        for alignment, bucket in (alignments or {}).items():
            bucket_closed = sorted(
                {
                    str(card_id)
                    for card_id in (bucket.get("technical") or {}).get("cardIds") or []
                    if str(card_id) in closed_ids
                }
            )
            bucket_episodes = sorted(
                {
                    str(card_id)
                    for card_id in (bucket.get("overlap") or {}).get("episodeCardIds") or []
                    if str(card_id) in closed_ids
                }
            )
            families[str(family)][str(alignment)] = {
                "closedCardIds": bucket_closed,
                "episodeCardIds": bucket_episodes,
            }
            for card_id in bucket_closed:
                meta[card_id]["familyAlignments"][str(family)] = str(alignment)

    rows_by_id: dict[str, dict[str, Any]] = {}
    for row in ledger_rows or []:
        row_id = row.get("cardId")
        if row_id is not None:
            rows_by_id[str(row_id)] = dict(row)

    closed_cards: list[dict[str, Any]] = []
    for card_id in sorted(closed_ids):
        item = meta[card_id]
        row = rows_by_id.get(card_id, {})
        as_of = row.get("asOfBarDate") or row.get("dataAvailableAt")
        resolved = row.get("resolvedBarDate")
        closed_cards.append(
            {
                "cardId": card_id,
                "instrumentId": item["instrumentId"]
                if item["instrumentId"] != "unknown"
                else str(row.get("instrumentId") or "unknown"),
                "timeframe": item["timeframe"]
                if item["timeframe"] != "unknown"
                else str(row.get("timeframe") or "unknown"),
                "regime": item["regime"],
                "direction": item["direction"]
                if item["direction"] is not None
                else row.get("direction"),
                "asOfBarDate": None if as_of is None else str(as_of)[:10],
                "resolvedBarDate": None if resolved is None else str(resolved)[:10],
                "familyAlignments": dict(item["familyAlignments"]),
                "episode": bool(item["episode"]),
                "publishIndex": row.get("publishIndex"),
                "status": row.get("status"),
            }
        )

    as_of_dates = sorted(
        {
            str(card["asOfBarDate"])
            for card in closed_cards
            if card.get("asOfBarDate") is not None
        }
    )
    resolved_dates = sorted(
        {
            str(card["resolvedBarDate"])
            for card in closed_cards
            if card.get("resolvedBarDate") is not None
        }
    )
    episodes = [card for card in closed_cards if card["episode"]]
    return {
        "inputVersion": SIMULATION_INPUT_VERSION,
        "diagnosisVersion": diagnosis.get("diagnosisVersion"),
        "diagnosisAsOf": diagnosis.get("diagnosisAsOf"),
        "diagnosisArtifactHash": diagnosis.get("artifactHash"),
        "assets": sorted({card["instrumentId"] for card in closed_cards}),
        "timeframes": sorted({card["timeframe"] for card in closed_cards}),
        "regimes": sorted({card["regime"] for card in closed_cards}),
        "families": families,
        "closedCardIds": sorted(closed_ids),
        "episodeCardIds": sorted(episode_ids),
        "episodes": episodes,
        "nonOverlappingEpisodes": len(episodes),
        "closedCards": closed_cards,
        "dates": {
            "asOfBarDates": as_of_dates,
            "resolvedBarDates": resolved_dates,
            "minAsOf": as_of_dates[0] if as_of_dates else None,
            "maxAsOf": as_of_dates[-1] if as_of_dates else None,
            "minResolved": resolved_dates[0] if resolved_dates else None,
            "maxResolved": resolved_dates[-1] if resolved_dates else None,
        },
        "readOnly": True,
        "modifiesThresholds": False,
        "integratesAutomatically": False,
        "rules": {
            "hitRate": HIT_RATE_RULE,
            "overlap": OVERLAP_RULE,
            "temporal": TEMPORAL_RULE,
            "simulationInput": SIMULATION_INPUT_RULE,
        },
    }

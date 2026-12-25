"""Scorecard versionado y reconstruible de la ficha técnica.

Separa tasas por motor, perfil (motor + pack + umbrales), activo, timeframe y
periodo. Reutiliza el cálculo de solapamiento del ledger de diagnóstico para
advertir que N fichas no equivalen necesariamente a N observaciones
independientes. No modifica publicaciones ni umbrales.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from datetime import date
from typing import Any

from bolsa_analytics.analysis.learning_feed_v1 import (
    HIT_RATE_RULE,
    OVERLAP_RULE,
    _overlap_block,
)
from bolsa_analytics.analysis.outcome_v1 import (
    WINDOW_BARS,
    summarize_analysis_scorecard,
)

SCORECARD_VERSION = "scorecard_v1"
LEGACY_PROFILE_ID = "legacy_sin_perfil"
LEGACY_ENGINE_ID = "legacy_sin_perfil"
SCORECARD_RULE = (
    HIT_RATE_RULE
    + " Cada segmento separa motor y perfil; nunca suma v1 con v2 bajo una misma tasa."
)
OVERLAP_SCORECARD_NOTE = (
    "N fichas no equivalen necesariamente a observaciones independientes: las "
    "ventanas de 20 velas pueden solaparse. episodeHitRate recorta a episodios "
    "no solapados por activo/timeframe como control conservador."
)
SCORECARD_STATUSES = (
    "in_progress",
    "target_hit",
    "threshold_held",
    "threshold_pierced",
    "invalidated",
    "inconclusive",
    "neutral",
    "no_target",
    "no_invalidation",
    "unmeasured",
)


def summarize_analysis_scorecard_segmented(cards: list[dict[str, Any]]) -> dict[str, Any]:
    """Devuelve segmentos deterministas sin mezclar versiones de motor."""
    normalized = [
        _normalize_card(card, index)
        for index, card in enumerate(cards)
    ]
    dimensions: dict[str, dict[str, list[dict[str, Any]]]] = {
        "byEngineVersion": {},
        "byProfile": {},
        "byInstrument": {},
        "byTimeframe": {},
        "byMonth": {},
        "byYear": {},
    }
    for row in normalized:
        engine = row["engineVersion"]
        entries = (
            ("byEngineVersion", engine, {"engineVersion": engine}),
            (
                "byProfile",
                row["profileId"],
                {
                    "profileId": row["profileId"],
                    "profileVersion": row["profileVersion"],
                    "engineVersion": engine,
                    "indicatorPack": row["indicatorPack"],
                    "thresholds": row["thresholds"],
                },
            ),
            (
                "byInstrument",
                f"{engine}::{row['instrumentId']}",
                {"engineVersion": engine, "instrumentId": row["instrumentId"]},
            ),
            (
                "byTimeframe",
                f"{engine}::{row['timeframe']}",
                {"engineVersion": engine, "timeframe": row["timeframe"]},
            ),
            (
                "byMonth",
                f"{engine}::{row['month']}",
                {"engineVersion": engine, "month": row["month"]},
            ),
            (
                "byYear",
                f"{engine}::{row['year']}",
                {"engineVersion": engine, "year": row["year"]},
            ),
        )
        for dimension, key, metadata in entries:
            bucket = dimensions[dimension].setdefault(key, [])
            bucket.append({**row, "_metadata": metadata})

    segments: dict[str, dict[str, Any]] = {}
    for dimension, buckets in dimensions.items():
        segments[dimension] = {
            key: _bucket_entry(
                key,
                rows,
                rows[0].get("_metadata") or {},
            )
            for key, rows in sorted(buckets.items(), key=lambda item: item[0])
        }

    all_base = summarize_analysis_scorecard(
        [_scorecard_card(row) for row in normalized]
    )
    engine_buckets = list(segments["byEngineVersion"].values())
    total_closed = sum(int(bucket["closedOperable"]) for bucket in engine_buckets)
    total_overlap = sum(
        int(bucket["overlappingClosedOperable"]) for bucket in engine_buckets
    )
    total_episodes = sum(int(bucket["nonOverlappingEpisodes"]) for bucket in engine_buckets)
    closed_engines = {
        engine
        for engine, bucket in segments["byEngineVersion"].items()
        if int(bucket["closedOperable"]) > 0
    }
    mixed_engines = len(closed_engines) > 1
    top_episode_rate: float | None = None
    if not mixed_engines and engine_buckets:
        top_episode_rate = engine_buckets[0]["episodeHitRate"]
    overlap = {
        "closedOperable": total_closed,
        "overlappingClosedOperable": total_overlap,
        "nonOverlappingEpisodes": total_episodes,
        "episodeHitRate": top_episode_rate,
        "independentObservations": total_overlap == 0,
        "mixedEngineVersions": mixed_engines,
        "rule": OVERLAP_RULE,
        "note": OVERLAP_SCORECARD_NOTE,
    }
    if mixed_engines:
        overlap["episodeHitRateNote"] = (
            "No se agrega episodeHitRate entre versiones de motor; consultar cada "
            "segmento de byEngineVersion/byProfile."
        )
    return {
        "scorecardVersion": SCORECARD_VERSION,
        "n": len(normalized),
        "closedOperable": total_closed,
        "overlappingClosedOperable": total_overlap,
        "nonOverlappingEpisodes": total_episodes,
        "episodeHitRate": top_episode_rate,
        "mixedEngineVersions": mixed_engines,
        "overlap": overlap,
        "byEngineVersion": segments["byEngineVersion"],
        "byProfile": segments["byProfile"],
        "byInstrument": segments["byInstrument"],
        "byTimeframe": segments["byTimeframe"],
        "byMonth": segments["byMonth"],
        "byYear": segments["byYear"],
        "inconclusiveAdverse": all_base.get("inconclusiveAdverse"),
        "rule": SCORECARD_RULE,
        "note": (
            "OBJETIVO ALCANZADO mide veracidad técnica, no rentabilidad. "
            + OVERLAP_SCORECARD_NOTE
        ),
        "cardIds": sorted(str(row["cardId"]) for row in normalized),
    }


def _normalize_card(card: Mapping[str, Any], index: int) -> dict[str, Any]:
    publication = card.get("publication")
    publication = dict(publication) if isinstance(publication, Mapping) else {}
    outcome = card.get("outcome")
    outcome = dict(outcome) if isinstance(outcome, Mapping) else None
    raw_engine = card.get("engineVersion") or publication.get("engineVersion")
    engine = str(raw_engine).strip() if raw_engine else LEGACY_ENGINE_ID
    indicator_pack = card.get("indicatorPack") or publication.get("indicatorPack")
    pack = str(indicator_pack).strip() if indicator_pack else None
    thresholds_source = publication.get("thresholds") or card.get("thresholds")
    thresholds_source = thresholds_source if isinstance(thresholds_source, Mapping) else {}
    bull = thresholds_source.get("bullishMinPct")
    bear = thresholds_source.get("bearishMaxPct")
    deterministic_profile_id, thresholds = _profile_identity(engine, pack, bull, bear)
    published_profile_id = publication.get("profileId") or card.get("profileId")
    published_profile_id = (
        str(published_profile_id).strip() if published_profile_id else None
    )
    profile_id = published_profile_id or deterministic_profile_id
    profile_version = publication.get("profileVersion", card.get("profileVersion"))
    as_of = _card_date(card)
    month = "sin_fecha" if as_of is None else as_of.strftime("%Y-%m")
    year = "sin_fecha" if as_of is None else as_of.strftime("%Y")
    status = str(card.get("status") or publication.get("status") or "unmeasured")
    card_id = str(card.get("cardId") or card.get("id") or f"card_{index}")
    return {
        "cardId": card_id,
        "instrumentId": str(card.get("instrumentId") or "unknown"),
        "timeframe": str(card.get("timeframe") or "unknown"),
        "asOfBarDate": None if as_of is None else as_of.isoformat(),
        "engineVersion": engine,
        "indicatorPack": pack,
        "profileId": profile_id,
        "profileVersion": profile_version,
        "thresholds": thresholds,
        "month": month,
        "year": year,
        "status": status,
        "publicationStatus": publication.get("status"),
        "publication": publication,
        "outcome": outcome,
        "windowBars": int(publication.get("windowBars") or WINDOW_BARS),
        "publishIndex": card.get("publishIndex"),
    }


def _profile_identity(
    engine: str,
    pack: str | None,
    bull: Any,
    bear: Any,
) -> tuple[str, dict[str, float | None] | None]:
    bull_float = _optional_float(bull)
    bear_float = _optional_float(bear)
    if (
        engine in {"", LEGACY_ENGINE_ID}
        or not pack
        or bull_float is None
        or bear_float is None
    ):
        return LEGACY_PROFILE_ID, None
    profile_id = (
        f"{engine}|{pack}|{_num_label(bull_float)}/{_num_label(bear_float)}"
    )
    return profile_id, {
        "bullishMinPct": bull_float,
        "bearishMaxPct": bear_float,
    }


def _optional_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _num_label(value: float) -> str:
    return format(value, ".10g")


def _card_date(card: Mapping[str, Any]) -> date | None:
    for key in ("asOfBarDate", "publishedAt", "createdAt"):
        raw = card.get(key)
        if raw is None:
            continue
        if isinstance(raw, date):
            text = raw.isoformat()[:10]
        else:
            text = str(raw).strip()[:10]
        if not text:
            continue
        try:
            return date.fromisoformat(text)
        except ValueError:
            continue
    return None


def _bucket_entry(
    key: str,
    rows: list[dict[str, Any]],
    metadata: dict[str, Any],
) -> dict[str, Any]:
    base = summarize_analysis_scorecard([_scorecard_card(row) for row in rows])
    overlap_rows = [_overlap_row(row) for row in rows]
    overlap = _overlap_block(overlap_rows)
    coverage: dict[str, int] = {status: 0 for status in SCORECARD_STATUSES}
    status_counts = Counter(str(row["status"]) for row in rows)
    for status, count in status_counts.items():
        coverage[status] = count
    engines = sorted({str(row["engineVersion"]) for row in rows})
    mixed_engines = len(engines) > 1
    entry: dict[str, Any] = {
        **metadata,
        "key": key,
        "engineVersions": engines,
        "mixedEngineVersions": mixed_engines,
        "n": len(rows),
        "coverage": coverage,
        "closedOperable": base.get("closedOperable", 0),
        "inProgress": base.get("inProgress", 0),
        "targetHit": base.get("targetHit", 0),
        "thresholdHeld": base.get("thresholdHeld", 0),
        "thresholdPierced": base.get("thresholdPierced", 0),
        "invalidated": base.get("invalidated", 0),
        "inconclusive": base.get("inconclusive", 0),
        "nonConclusive": base.get("nonConclusive", {}),
        "hitRate": base.get("hitRate"),
        "referenceExpectancyR": base.get("referenceExpectancyR"),
        "inconclusiveAdverse": base.get("inconclusiveAdverse"),
        "rule": SCORECARD_RULE,
        "note": base.get("note"),
        "cardIds": sorted(str(row["cardId"]) for row in rows),
        "overlap": overlap,
        "overlappingClosedOperable": overlap["overlappingClosedOperable"],
        "nonOverlappingEpisodes": overlap["nonOverlappingEpisodes"],
        "episodeHitRate": overlap["episodeHitRate"],
    }
    if mixed_engines:
        # Solo puede ocurrir en el cubo legacy sin perfil completo; nunca se
        # agrega una tasa que mezcle versiones de motor.
        entry["hitRate"] = None
        entry["referenceExpectancyR"] = None
        entry["episodeHitRate"] = None
        entry["mixedEngineNote"] = (
            "Perfil legacy sin versión identificable; tasa no agregada. "
            "Consultar byEngineVersion."
        )
    return entry


def _scorecard_card(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "cardId": row["cardId"],
        "instrumentId": row["instrumentId"],
        "timeframe": row["timeframe"],
        "status": row["status"],
        "publication": row["publication"],
        "outcome": row["outcome"],
    }


def _overlap_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "cardId": row["cardId"],
        "instrumentId": row["instrumentId"],
        "timeframe": row["timeframe"],
        "publicationStatus": row["publicationStatus"],
        "effectiveStatus": row["status"],
        "resolutionDateGap": False,
        "publishIndex": row["publishIndex"],
        "asOfBarDate": row["asOfBarDate"],
        "windowBars": row["windowBars"],
    }

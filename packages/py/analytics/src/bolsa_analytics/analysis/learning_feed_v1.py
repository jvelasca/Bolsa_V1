"""Alimentación y diagnóstico de desenlaces ADR-059.1.

No mide de nuevo la ficha. Clasifica el snapshot ya publicado, conserva la
identidad del análisis y diagnostica sin look-ahead. No propone mejoras ni
cambia umbrales, pack ni estados de ADR-058.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import date
from typing import Any

from bolsa_analytics.analysis.outcome_v1 import (
    OPERABLE_CLOSED_STATUSES,
    TERMINAL_STATUSES,
    WINDOW_BARS,
)

FEED_VERSION = "learning_feed_v1"
DIAGNOSIS_VERSION = "diagnosis_v1"

BORN_CLOSED_STATUSES = frozenset({"neutral", "no_target", "no_invalidation"})
FEED_STATUSES = frozenset(
    {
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
    }
)
NON_CONCLUSIVE_FEED_STATUSES = frozenset(
    {
        "neutral",
        "no_target",
        "no_invalidation",
        "inconclusive",
        "threshold_pierced",
        "unmeasured",
    }
)
OPEN_FEED_STATUSES = frozenset({"in_progress", "unmeasured"})

HIT_RATE_RULE = (
    "ADR-058 §16: acierto = OBJETIVO ALCANZADO / "
    "(OBJETIVO ALCANZADO + UMBRAL CONSERVADO + INVALIDADO). "
    "INCONCLUSIVE, UMBRAL PERFORADO, NEUTRO, SIN OBJETIVO, SIN UMBRAL, "
    "EN CURSO y no medido no entran en ese porcentaje."
)
OPEN_WINDOW_RULE = "EN CURSO es ventana abierta. No es error ni acierto."
INCONCLUSIVE_RULE = (
    "INCONCLUSIVE no se convierte en acierto ni en fallo. "
    "Se informa aparte, con el supuesto adverso de expectancy si existe."
)
OVERLAP_RULE = (
    "Las ventanas de 20 velas se solapan. N fichas no equivale a N episodios "
    "independientes. El recorte a episodios no solapados (salto ≥ 20 velas) "
    "es un control conservador, no un hit rate oficial corregido."
)
TEMPORAL_RULE = (
    "El diagnóstico solo usa desenlaces cuya fecha de resolución es igual o "
    "anterior a diagnosisAsOf. Si a esa fecha la ventana seguía abierta, "
    "cuenta como EN CURSO aunque hoy ya esté cerrada. El corte no filtra "
    "por updated_at ni por fedAt."
)
FAMILY_RULE = (
    "El voto de familia sale de maVotes e indicatorVotes ya publicados. "
    "No se recalcula el pack ni se usan barras posteriores al as-of."
)
CORRECTION_RULE = (
    "Una ficha cerrada no se reescribe en silencio. Si cambia la evidencia "
    "de origen, se anexa una corrección con el estado anterior, la evidencia "
    "y la misma identidad. El diagnóstico posterior usa el estado corregido."
)
RESOLUTION_GAP_RULE = (
    "Un cierre sin fecha de resolución no se trata como desenlace conocido "
    "ni se mezcla con una ventana realmente abierta. Queda en el bloque de hueco."
)


def _as_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    return date.fromisoformat(text[:10])


def _as_iso(value: Any) -> str | None:
    parsed = _as_date(value)
    return None if parsed is None else parsed.isoformat()


def family_majority_votes(votes: list[dict[str, Any]] | None) -> dict[str, str | None]:
    """Mayoría de cada familia publicada. Una familia sin voto medido queda en None."""
    grouped: dict[str, list[str]] = {}
    seen: list[str] = []
    for vote in votes or []:
        group = str(vote.get("group") or vote.get("key") or "").strip()
        if not group:
            continue
        if group not in grouped:
            grouped[group] = []
            seen.append(group)
        side = vote.get("vote")
        if side in {"bullish", "bearish", "neutral"}:
            grouped[group].append(str(side))
    result: dict[str, str | None] = {}
    for group in seen:
        sides = grouped[group]
        if not sides:
            result[group] = None
            continue
        bullish = sum(1 for side in sides if side == "bullish")
        bearish = sum(1 for side in sides if side == "bearish")
        if bullish > bearish:
            result[group] = "bullish"
        elif bearish > bullish:
            result[group] = "bearish"
        else:
            result[group] = "neutral"
    return result


def family_votes_from_publication(publication: dict[str, Any] | None) -> dict[str, str | None]:
    publication = publication or {}
    votes = list(publication.get("maVotes") or []) + list(publication.get("indicatorVotes") or [])
    return family_majority_votes(votes)


def classify_feed_status(status: str | None, publication_status: str | None) -> str:
    """Normaliza el estado alimentado. Un estado desconocido se declara unmeasured."""
    current = str(status or publication_status or "unmeasured")
    if current in FEED_STATUSES:
        return current
    if publication_status in FEED_STATUSES:
        return str(publication_status)
    return "unmeasured"


def outcome_role(status: str) -> str:
    if status == "in_progress":
        return "open"
    if status == "target_hit":
        return "technical_hit"
    if status == "threshold_held":
        return "technical_hold"
    if status == "invalidated":
        return "technical_miss"
    if status in NON_CONCLUSIVE_FEED_STATUSES:
        return "non_conclusive"
    return "unmeasured"


def resolved_bar_date(
    *,
    status: str,
    as_of_bar_date: date | str | None,
    publication_status: str | None,
    subsequent_bar_dates: list[date] | None = None,
    bars_observed: int | None = None,
) -> date | None:
    """Fecha de resolución. EN CURSO no tiene fecha. Nacido cerrado resuelve al as-of."""
    as_of = _as_date(as_of_bar_date)
    if status == "in_progress" or status == "unmeasured":
        return None
    if status in BORN_CLOSED_STATUSES or publication_status in BORN_CLOSED_STATUSES:
        return as_of
    if status not in TERMINAL_STATUSES:
        return None
    dates = subsequent_bar_dates or []
    observed = int(bars_observed or 0)
    if observed > 0 and dates:
        index = min(observed, len(dates)) - 1
        if index >= 0:
            return dates[index]
    return None


def build_feed_snapshot(
    *,
    card_id: str,
    instrument_id: str,
    timeframe: str,
    as_of_bar_date: date | str,
    engine_version: str,
    publication: dict[str, Any] | None,
    status: str,
    outcome: dict[str, Any] | None,
    published_at: str | None,
    subsequent_bar_dates: list[date] | None = None,
    regime: str | None = None,
    regime_math_version: str | None = None,
    regime_gap: str | None = None,
    publish_index: int | None = None,
) -> dict[str, Any]:
    """Snapshot de alimentación. No incluye velas posteriores al as-of de publicación."""
    publication = dict(publication or {})
    publication_status = publication.get("status")
    feed_status = classify_feed_status(status, None if publication_status is None else str(publication_status))
    bars_observed = None if not outcome else outcome.get("barsObserved")
    as_of = _as_date(as_of_bar_date)
    resolved = resolved_bar_date(
        status=feed_status,
        as_of_bar_date=as_of,
        publication_status=None if publication_status is None else str(publication_status),
        subsequent_bar_dates=subsequent_bar_dates,
        bars_observed=None if bars_observed is None else int(bars_observed),
    )
    thresholds = publication.get("thresholds") or {}
    family_votes = family_votes_from_publication(publication)
    snapshot = {
        "feedVersion": FEED_VERSION,
        "cardId": card_id,
        "instrumentId": instrument_id,
        "timeframe": timeframe,
        "asOfBarDate": None if as_of is None else as_of.isoformat(),
        "engineVersion": engine_version or publication.get("engineVersion"),
        "indicatorPack": publication.get("indicatorPack"),
        "barsFingerprint": publication.get("barsFingerprint"),
        "thresholds": {
            "bullishMinPct": thresholds.get("bullishMinPct"),
            "bearishMaxPct": thresholds.get("bearishMaxPct"),
        },
        "direction": publication.get("direction"),
        "publicationStatus": publication_status,
        "status": feed_status,
        "role": outcome_role(feed_status),
        "windowBars": int(publication.get("windowBars") or WINDOW_BARS),
        "barsObserved": bars_observed,
        "publishedAt": published_at,
        "dataAvailableAt": None if as_of is None else as_of.isoformat(),
        "resolvedBarDate": None if resolved is None else resolved.isoformat(),
        "resolutionDateGap": bool(
            feed_status in TERMINAL_STATUSES
            and feed_status not in BORN_CLOSED_STATUSES
            and resolved is None
        ),
        "familyVotes": family_votes,
        "regime": regime or None,
        "regimeMathVersion": regime_math_version,
        "regimeGap": regime_gap,
        "publishIndex": publish_index,
        "outcomeEvidence": None if not outcome else outcome.get("evidence"),
        "referenceExpectancyR": None if not outcome else outcome.get("referenceExpectancyR"),
        "ambiguity": None if not outcome else outcome.get("ambiguity"),
        "dataGap": bool(outcome.get("dataGap")) if outcome else False,
    }
    snapshot["identityKey"] = identity_key(snapshot)
    return snapshot


def identity_key(snapshot: dict[str, Any]) -> str:
    payload = {
        "cardId": snapshot.get("cardId"),
        "instrumentId": snapshot.get("instrumentId"),
        "timeframe": snapshot.get("timeframe"),
        "asOfBarDate": snapshot.get("asOfBarDate"),
        "engineVersion": snapshot.get("engineVersion"),
        "indicatorPack": snapshot.get("indicatorPack"),
        "barsFingerprint": snapshot.get("barsFingerprint"),
        "thresholds": snapshot.get("thresholds"),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def snapshot_signature(snapshot: dict[str, Any]) -> str:
    payload = {
        "status": snapshot.get("status"),
        "resolvedBarDate": snapshot.get("resolvedBarDate"),
        "barsObserved": snapshot.get("barsObserved"),
        "regime": snapshot.get("regime"),
        "regimeGap": snapshot.get("regimeGap"),
        "familyVotes": snapshot.get("familyVotes"),
        "identityKey": snapshot.get("identityKey"),
        "outcomeEvidence": snapshot.get("outcomeEvidence"),
        "ambiguity": snapshot.get("ambiguity"),
        "referenceExpectancyR": snapshot.get("referenceExpectancyR"),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _history_entry(
    snapshot: dict[str, Any],
    *,
    fed_at: str,
    reason: str,
    previous_status: str | None = None,
) -> dict[str, Any]:
    return {
        "status": snapshot.get("status"),
        "previousStatus": previous_status,
        "fedAt": fed_at,
        "barsObserved": snapshot.get("barsObserved"),
        "resolvedBarDate": snapshot.get("resolvedBarDate"),
        "outcomeEvidence": snapshot.get("outcomeEvidence"),
        "reason": reason,
    }


def _change_reason(existing: dict[str, Any]) -> str:
    previous = classify_feed_status(existing.get("status"), existing.get("publicationStatus"))
    if previous in OPEN_FEED_STATUSES:
        return "feed"
    return "correction"


def merge_feed_snapshot(
    existing: dict[str, Any] | None,
    incoming: dict[str, Any],
    *,
    fed_at: str,
) -> tuple[dict[str, Any], bool]:
    """Idempotente: el mismo snapshot no duplica. Un cambio se anexa al historial."""
    incoming = dict(incoming)
    if existing is None:
        incoming["fedAt"] = fed_at
        incoming["firstFedAt"] = fed_at
        incoming["statusHistory"] = [_history_entry(incoming, fed_at=fed_at, reason="feed")]
        return incoming, True
    if snapshot_signature(existing) == snapshot_signature(incoming):
        return existing, False
    merged = dict(incoming)
    merged["identityKey"] = existing.get("identityKey") or incoming.get("identityKey")
    merged["cardId"] = existing.get("cardId") or incoming.get("cardId")
    history = list(existing.get("statusHistory") or [])
    history.append(
        _history_entry(
            merged,
            fed_at=fed_at,
            reason=_change_reason(existing),
            previous_status=None if existing.get("status") is None else str(existing.get("status")),
        )
    )
    merged["statusHistory"] = history
    merged["fedAt"] = fed_at
    merged["firstFedAt"] = existing.get("firstFedAt") or existing.get("fedAt") or fed_at
    if history[-1]["reason"] == "correction":
        merged["corrected"] = True
        merged["previousStatus"] = existing.get("status")
        merged["previousOutcomeEvidence"] = existing.get("outcomeEvidence")
        merged["previousResolvedBarDate"] = existing.get("resolvedBarDate")
    else:
        merged["corrected"] = bool(existing.get("corrected"))
        if existing.get("previousStatus") is not None:
            merged["previousStatus"] = existing.get("previousStatus")
            merged["previousOutcomeEvidence"] = existing.get("previousOutcomeEvidence")
            merged["previousResolvedBarDate"] = existing.get("previousResolvedBarDate")
    return merged, True


def _effective_row(row: dict[str, Any], diagnosis_as_of: date) -> dict[str, Any] | None:
    """Reconstruye el conocimiento de mercado en diagnosisAsOf. No usa updated_at ni fedAt."""
    as_of = _as_date(row.get("asOfBarDate"))
    if as_of is None or as_of > diagnosis_as_of:
        return None
    status = classify_feed_status(row.get("status"), row.get("publicationStatus"))
    resolved = _as_date(row.get("resolvedBarDate"))
    effective = dict(row)
    if status == "in_progress":
        effective["effectiveStatus"] = "in_progress"
        effective["effectiveRole"] = "open"
        effective["resolutionDateGap"] = False
        return effective
    if status == "unmeasured":
        effective["effectiveStatus"] = "unmeasured"
        effective["effectiveRole"] = "unmeasured"
        return effective
    if status in BORN_CLOSED_STATUSES:
        if as_of > diagnosis_as_of:
            return None
        effective["effectiveStatus"] = status
        effective["effectiveRole"] = outcome_role(status)
        return effective
    if resolved is None:
        # Sin fecha de resolución no se usa el cierre posterior como si ya fuera conocido.
        effective["effectiveStatus"] = "in_progress"
        effective["effectiveRole"] = "open"
        effective["resolutionDateGap"] = True
        return effective
    if resolved > diagnosis_as_of:
        effective["effectiveStatus"] = "in_progress"
        effective["effectiveRole"] = "open"
        effective["resolutionDateGap"] = False
        return effective
    effective["effectiveStatus"] = status
    effective["effectiveRole"] = outcome_role(status)
    effective["resolutionDateGap"] = False
    return effective


def _empty_coverage() -> dict[str, int]:
    return {status: 0 for status in sorted(FEED_STATUSES)}


def _rate(hits: int, closed: int) -> float | None:
    if closed <= 0:
        return None
    return round(hits / closed, 4)


def _technical_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [
        row
        for row in rows
        if row.get("publicationStatus") == "in_progress"
        and row.get("effectiveStatus") in OPERABLE_CLOSED_STATUSES
        and not row.get("resolutionDateGap")
    ]
    hits = sum(1 for row in closed if row.get("effectiveStatus") == "target_hit")
    held = sum(1 for row in closed if row.get("effectiveStatus") == "threshold_held")
    missed = sum(1 for row in closed if row.get("effectiveStatus") == "invalidated")
    return {
        "closedOperable": len(closed),
        "targetHit": hits,
        "thresholdHeld": held,
        "invalidated": missed,
        "hitRate": _rate(hits, len(closed)),
        "cardIds": sorted(str(row.get("cardId")) for row in closed),
        "rule": HIT_RATE_RULE,
    }


def _weekday_sessions_after(start: date, end: date) -> int:
    count = 0
    cursor = start
    while cursor < end:
        cursor = cursor.fromordinal(cursor.toordinal() + 1)
        if cursor.weekday() < 5:
            count += 1
    return count


def _overlap_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        if row.get("publicationStatus") != "in_progress":
            continue
        if row.get("effectiveStatus") not in OPERABLE_CLOSED_STATUSES:
            continue
        if row.get("resolutionDateGap"):
            continue
        key = (str(row.get("instrumentId") or ""), str(row.get("timeframe") or ""))
        groups.setdefault(key, []).append(row)

    overlapping = 0
    episodes: list[dict[str, Any]] = []
    closed_operable = 0
    for group_rows in groups.values():
        ordered = sorted(
            group_rows,
            key=lambda item: (
                item.get("publishIndex") is None,
                item.get("publishIndex") if item.get("publishIndex") is not None else 0,
                str(item.get("asOfBarDate") or ""),
                str(item.get("cardId") or ""),
            ),
        )
        closed_operable += len(ordered)
        use_index = all(card.get("publishIndex") is not None for card in ordered)
        for index, card in enumerate(ordered):
            window = int(card.get("windowBars") or WINDOW_BARS)
            for other in ordered[index + 1 :]:
                if use_index:
                    if int(other["publishIndex"]) < int(card["publishIndex"]) + window:
                        overlapping += 1
                        break
                else:
                    start = _as_date(card.get("asOfBarDate"))
                    other_start = _as_date(other.get("asOfBarDate"))
                    if (
                        start is not None
                        and other_start is not None
                        and _weekday_sessions_after(start, other_start) < window
                    ):
                        overlapping += 1
                        break
        next_free_index: int | None = None
        last_episode_as_of: date | None = None
        for card in ordered:
            window = int(card.get("windowBars") or WINDOW_BARS)
            as_of = _as_date(card.get("asOfBarDate"))
            take = False
            if use_index:
                publish_index = int(card["publishIndex"])
                if next_free_index is None or publish_index >= next_free_index:
                    take = True
                    next_free_index = publish_index + window
            elif as_of is not None:
                if last_episode_as_of is None or _weekday_sessions_after(last_episode_as_of, as_of) >= window:
                    take = True
                    last_episode_as_of = as_of
            if take:
                episodes.append(card)

    episode_hits = sum(1 for card in episodes if card.get("effectiveStatus") == "target_hit")
    return {
        "closedOperable": closed_operable,
        "overlappingClosedOperable": overlapping,
        "nonOverlappingEpisodes": len(episodes),
        "episodeHitRate": _rate(episode_hits, len(episodes)),
        "episodeCardIds": sorted(str(card.get("cardId")) for card in episodes),
        "independentObservations": overlapping == 0,
        "rule": OVERLAP_RULE,
    }


def _family_alignment(direction: str | None, family_vote: str | None) -> str:
    if family_vote is None:
        return "unmeasured"
    if direction not in {"bullish", "bearish"}:
        return "no_direction"
    if family_vote == "neutral":
        return "neutral"
    if family_vote == direction:
        return "alignedWithDirection"
    return "againstDirection"


def _bucket_template() -> dict[str, Any]:
    return {
        "n": 0,
        "cardIds": [],
        "coverage": _empty_coverage(),
        "technical": {
            "closedOperable": 0,
            "targetHit": 0,
            "thresholdHeld": 0,
            "invalidated": 0,
            "hitRate": None,
            "cardIds": [],
            "rule": HIT_RATE_RULE,
        },
        "overlap": _overlap_block([]),
    }


def _add_to_bucket(bucket: dict[str, Any], row: dict[str, Any]) -> None:
    bucket["n"] += 1
    bucket["cardIds"].append(str(row.get("cardId")))
    status = str(row.get("effectiveStatus") or "unmeasured")
    coverage = bucket["coverage"]
    coverage[status] = coverage.get(status, 0) + 1


def _finalize_buckets(buckets: dict[str, dict[str, Any]], rows_by_key: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    finalized: dict[str, Any] = {}
    for key, bucket in buckets.items():
        rows = rows_by_key.get(key) or []
        technical = _technical_block(rows)
        bucket["technical"] = technical
        bucket["overlap"] = _overlap_block(rows)
        bucket["cardIds"] = sorted(set(bucket["cardIds"]))
        finalized[key] = bucket
    return finalized


def diagnose_feed(
    rows: list[dict[str, Any]],
    *,
    diagnosis_as_of: date | str,
) -> dict[str, Any]:
    """Diagnóstico determinista. El mismo ledger y el mismo as-of producen el mismo artefacto."""
    as_of = _as_date(diagnosis_as_of)
    if as_of is None:
        raise ValueError("diagnosisAsOf es obligatorio.")
    effective_rows: list[dict[str, Any]] = []
    excluded_future = 0
    for row in rows:
        effective = _effective_row(row, as_of)
        if effective is None:
            excluded_future += 1
            continue
        effective_rows.append(effective)

    coverage = _empty_coverage()
    roles: Counter[str] = Counter()
    for row in effective_rows:
        status = str(row.get("effectiveStatus") or "unmeasured")
        coverage[status] = coverage.get(status, 0) + 1
        roles[str(row.get("effectiveRole") or "unmeasured")] += 1

    by_instrument: dict[str, dict[str, Any]] = {}
    by_timeframe: dict[str, dict[str, Any]] = {}
    by_direction: dict[str, dict[str, Any]] = {}
    by_regime: dict[str, dict[str, Any]] = {}
    instrument_rows: dict[str, list[dict[str, Any]]] = {}
    timeframe_rows: dict[str, list[dict[str, Any]]] = {}
    direction_rows: dict[str, list[dict[str, Any]]] = {}
    regime_rows: dict[str, list[dict[str, Any]]] = {}

    family_names: list[str] = []
    for row in effective_rows:
        for family in (row.get("familyVotes") or {}):
            if family not in family_names:
                family_names.append(str(family))

    family_buckets: dict[str, dict[str, dict[str, Any]]] = {
        family: {
            "alignedWithDirection": _bucket_template(),
            "againstDirection": _bucket_template(),
            "neutral": _bucket_template(),
            "unmeasured": _bucket_template(),
            "no_direction": _bucket_template(),
        }
        for family in family_names
    }
    family_rows: dict[str, dict[str, list[dict[str, Any]]]] = {
        family: {key: [] for key in family_buckets[family]} for family in family_names
    }

    for row in effective_rows:
        instrument = str(row.get("instrumentId") or "unknown")
        timeframe = str(row.get("timeframe") or "unknown")
        direction = str(row.get("direction") or "none")
        regime = str(row.get("regime") or "undeclared")
        for mapping, source, key in (
            (by_instrument, instrument_rows, instrument),
            (by_timeframe, timeframe_rows, timeframe),
            (by_direction, direction_rows, direction),
            (by_regime, regime_rows, regime),
        ):
            mapping.setdefault(key, _bucket_template())
            source.setdefault(key, [])
            _add_to_bucket(mapping[key], row)
            source[key].append(row)
        votes = row.get("familyVotes") or {}
        for family in family_names:
            alignment = _family_alignment(row.get("direction"), votes.get(family))
            _add_to_bucket(family_buckets[family][alignment], row)
            family_rows[family][alignment].append(row)

    by_family = {
        family: _finalize_buckets(family_buckets[family], family_rows[family])
        for family in family_names
    }
    open_ids = sorted(
        str(row.get("cardId"))
        for row in effective_rows
        if row.get("effectiveStatus") == "in_progress" and not row.get("resolutionDateGap")
    )
    gap_ids = sorted(
        str(row.get("cardId"))
        for row in effective_rows
        if row.get("resolutionDateGap")
    )
    inconclusive_ids = sorted(
        str(row.get("cardId"))
        for row in effective_rows
        if row.get("effectiveStatus") == "inconclusive"
    )
    diagnosis = {
        "diagnosisVersion": DIAGNOSIS_VERSION,
        "feedVersion": FEED_VERSION,
        "diagnosisAsOf": as_of.isoformat(),
        "n": len(effective_rows),
        "excludedFutureCards": excluded_future,
        "coverage": coverage,
        "roles": {
            "open": int(roles.get("open", 0)),
            "technical_hit": int(roles.get("technical_hit", 0)),
            "technical_hold": int(roles.get("technical_hold", 0)),
            "technical_miss": int(roles.get("technical_miss", 0)),
            "non_conclusive": int(roles.get("non_conclusive", 0)),
            "unmeasured": int(roles.get("unmeasured", 0)),
        },
        "openWindows": {
            "n": len(open_ids),
            "cardIds": open_ids,
            "rule": OPEN_WINDOW_RULE,
        },
        "resolutionDateGaps": {
            "n": len(gap_ids),
            "cardIds": gap_ids,
            "rule": RESOLUTION_GAP_RULE,
        },
        "inconclusive": {
            "n": len(inconclusive_ids),
            "cardIds": inconclusive_ids,
            "rule": INCONCLUSIVE_RULE,
        },
        "technical": _technical_block(effective_rows),
        "overlap": _overlap_block(effective_rows),
        "byInstrument": _finalize_buckets(by_instrument, instrument_rows),
        "byTimeframe": _finalize_buckets(by_timeframe, timeframe_rows),
        "byDirection": _finalize_buckets(by_direction, direction_rows),
        "byRegime": _finalize_buckets(by_regime, regime_rows),
        "byFamily": by_family,
        "trace": {
            "cardIds": sorted(str(row.get("cardId")) for row in effective_rows),
            "rules": [
                HIT_RATE_RULE,
                OPEN_WINDOW_RULE,
                INCONCLUSIVE_RULE,
                OVERLAP_RULE,
                TEMPORAL_RULE,
                FAMILY_RULE,
                CORRECTION_RULE,
                RESOLUTION_GAP_RULE,
            ],
        },
        "isolation": {
            "modifiesPublication": False,
            "modifiesThresholds": False,
            "promotesImprovement": False,
            "activationAllowed": False,
        },
        "note": "OBJETIVO ALCANZADO mide veracidad técnica, no rentabilidad.",
    }
    diagnosis["artifactHash"] = diagnosis_artifact_hash(diagnosis)
    return diagnosis


def diagnosis_artifact_hash(diagnosis: dict[str, Any]) -> str:
    payload = {key: value for key, value in diagnosis.items() if key != "artifactHash"}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

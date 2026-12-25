#!/usr/bin/env python3
"""Auditoría de solo lectura de la ficha v2. No pisa el expediente original."""

from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import psycopg

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "packages" / "py" / "analytics" / "src"))
sys.path.insert(0, str(ROOT / "scripts" / "research"))

from bolsa_analytics.analysis.card_v1 import (  # noqa: E402
    bars_fingerprint,
    build_technical_analysis_card,
)
from bolsa_analytics.analysis.improvement_v1 import evaluate_improvement_candidate  # noqa: E402
from bolsa_analytics.analysis.outcome_v1 import (  # noqa: E402
    WINDOW_BARS,
    resolve_analysis_outcome,
    summarize_analysis_scorecard,
    weekday_session_dates,
)
from replay_technical_analysis_v2 import (  # noqa: E402
    SYMBOLS,
    _database_url,
    _load_bars,
    _load_instrument,
    replay_symbol,
)

ORIGINAL_JSON = (
    ROOT / "docs" / "engineering" / "evidence" / "ficha-analisis-v2-2026-12-23" / "replay-bbva-san.json"
)
OUT_DIR = Path(__file__).resolve().parent
OPERABLE_CLOSED = {"target_hit", "threshold_held", "invalidated"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _wilson(successes: int, n: int, z: float = 1.96) -> dict[str, float] | None:
    if n <= 0:
        return None
    phat = successes / n
    denom = 1.0 + z * z / n
    centre = phat + z * z / (2.0 * n)
    margin = z * math.sqrt((phat * (1.0 - phat) + z * z / (4.0 * n)) / n)
    return {
        "low": round((centre - margin) / denom, 4),
        "high": round((centre + margin) / denom, 4),
        "note": "Asume independencia; no es válido si las ventanas se solapan.",
    }


def _lookahead_probe(daily: list[Any]) -> dict[str, Any]:
    end = min(len(daily) - 25, 200)
    window = daily[: end + 1]
    before = build_technical_analysis_card(window)
    mutated = list(daily)
    last = mutated[-1]
    mutated[-1] = type(last)(
        timestamp=last.timestamp,
        open=last.open,
        high=last.high * 1.5,
        low=last.low * 0.5,
        close=last.close * 1.4,
        volume=last.volume,
    )
    after = build_technical_analysis_card(mutated[: end + 1])
    return {
        "publishIndex": end,
        "fingerprintBefore": before.get("barsFingerprint"),
        "fingerprintAfterFutureMutation": after.get("barsFingerprint"),
        "publicationUnchanged": before.get("barsFingerprint") == after.get("barsFingerprint")
        and before.get("direction") == after.get("direction")
        and before.get("rewardRiskR") == after.get("rewardRiskR"),
    }


def _detailed_replay(daily: list[Any], hourly: list[Any]) -> dict[str, Any]:
    cards: list[dict[str, Any]] = []
    last_publish = len(daily) - 21
    for end in range(59, max(59, last_publish) + 1):
        window = daily[: end + 1]
        publication = build_technical_analysis_card(window)
        status = publication.get("status")
        outcome = None
        as_of = date.fromisoformat(window[-1].timestamp[:10])
        if status == "in_progress":
            future = daily[end + 1 :]
            session_dates = None
            if future:
                last = date.fromisoformat(future[min(len(future), 20) - 1].timestamp[:10])
                session_dates = weekday_session_dates(as_of, last)
            outcome = resolve_analysis_outcome(
                direction=publication.get("direction"),
                invalidation=(publication.get("invalidation") or {}).get("price"),
                target1=(publication.get("target1") or {}).get("price"),
                target2=(publication.get("target2") or {}).get("price"),
                subsequent_bars=future,
                entry=publication.get("referenceClose"),
                engine_version="analysis_engine_v2",
                as_of_bar_date=as_of,
                session_dates=session_dates,
                intrabar_bars=hourly or None,
            )
            status = outcome["status"]
        cards.append(
            {
                "publishIndex": end,
                "asOf": as_of.isoformat(),
                "direction": publication.get("direction"),
                "publicationStatus": publication.get("status"),
                "status": status,
                "rewardRiskR": publication.get("rewardRiskR"),
                "closeTarget": publication.get("closeTarget"),
                "barsFingerprint": publication.get("barsFingerprint"),
                "referenceExpectancyR": None if outcome is None else outcome.get("referenceExpectancyR"),
                "barsObserved": None if outcome is None else outcome.get("barsObserved"),
            }
        )
    return {"cards": cards, "scorecard": summarize_analysis_scorecard(
        [
            {
                "status": card["status"],
                "publication": {"status": card["publicationStatus"]},
                "outcome": {"referenceExpectancyR": card["referenceExpectancyR"]},
            }
            for card in cards
        ]
    )}


def _overlap_stats(cards: list[dict[str, Any]]) -> dict[str, Any]:
    operable = [
        card
        for card in cards
        if card["publicationStatus"] == "in_progress" and card["status"] in OPERABLE_CLOSED
    ]
    overlapping = 0
    for index, card in enumerate(operable):
        start = card["publishIndex"]
        for other in operable[index + 1 :]:
            if other["publishIndex"] < start + WINDOW_BARS:
                overlapping += 1
                break
    episodes: list[dict[str, Any]] = []
    next_free = -1
    for card in operable:
        if card["publishIndex"] >= next_free:
            episodes.append(card)
            next_free = card["publishIndex"] + WINDOW_BARS
    hits = sum(1 for card in operable if card["status"] == "target_hit")
    episode_hits = sum(1 for card in episodes if card["status"] == "target_hit")
    by_direction: dict[str, dict[str, Any]] = {}
    for direction in ("bullish", "bearish"):
        subset = [card for card in operable if card["direction"] == direction]
        dir_hits = sum(1 for card in subset if card["status"] == "target_hit")
        by_direction[direction] = {
            "closedOperable": len(subset),
            "targetHit": dir_hits,
            "hitRate": None if not subset else round(dir_hits / len(subset), 4),
        }
    published = Counter(card["publicationStatus"] or "unmeasured" for card in cards)
    terminal = Counter(card["status"] or "none" for card in cards)
    inconclusive_r = [
        float(card["referenceExpectancyR"])
        for card in cards
        if card["status"] == "inconclusive" and card["referenceExpectancyR"] is not None
    ]
    pierced_r = [
        float(card["referenceExpectancyR"])
        for card in cards
        if card["status"] == "threshold_pierced" and card["referenceExpectancyR"] is not None
    ]
    closed_r = [
        float(card["referenceExpectancyR"])
        for card in operable
        if card["referenceExpectancyR"] is not None
    ]
    with_inconclusive = closed_r + inconclusive_r
    return {
        "publishedCards": len(cards),
        "publicationStatus": dict(published),
        "terminalStatus": dict(terminal),
        "closedOperable": len(operable),
        "overlappingClosedOperable": overlapping,
        "nonOverlappingEpisodes": len(episodes),
        "episodeHitRate": None if not episodes else round(episode_hits / len(episodes), 4),
        "naiveWilson95": _wilson(hits, len(operable)),
        "episodeWilson95": _wilson(episode_hits, len(episodes)),
        "byDirection": by_direction,
        "expectancyClosedOperable": None if not closed_r else round(sum(closed_r) / len(closed_r), 4),
        "inconclusiveCount": len(inconclusive_r),
        "inconclusiveExpectancyEach": inconclusive_r[:8],
        "expectancyIfIncludeInconclusiveAdverse": None
        if not with_inconclusive
        else round(sum(with_inconclusive) / len(with_inconclusive), 4),
        "piercedCount": len(pierced_r),
        "piercedExpectancyMean": None if not pierced_r else round(sum(pierced_r) / len(pierced_r), 4),
        "cards": cards,
    }


def _profile_and_cards(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    profile = None
    tables = {
        row[0]
        for row in conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall()
    }
    if "analysis_engine_profile" in tables:
        row = conn.execute(
            """
            SELECT id, bullish_min_pct, bearish_max_pct, previous, updated_at
            FROM analysis_engine_profile
            WHERE id = 'active'
            """
        ).fetchone()
        if row is None:
            profile = {"present": False, "defaults": {"bullishMinPct": 60.0, "bearishMaxPct": 40.0}}
        else:
            profile = {
                "present": True,
                "id": row[0],
                "bullishMinPct": float(row[1]),
                "bearishMaxPct": float(row[2]),
                "previous": row[3],
                "updatedAt": None if row[4] is None else row[4].isoformat(),
                "hasImmutableVersionId": False,
            }
    persisted: dict[str, Any] = {"tablePresent": "instrument_technical_analyses" in tables}
    if persisted["tablePresent"]:
        rows = conn.execute(
            """
            SELECT engine_version, status, COUNT(*)
            FROM instrument_technical_analyses
            GROUP BY engine_version, status
            ORDER BY engine_version, status
            """
        ).fetchall()
        persisted["counts"] = [
            {"engineVersion": engine, "status": status, "n": int(count)}
            for engine, status, count in rows
        ]
        sample = conn.execute(
            """
            SELECT id, engine_version, status, publication->>'engineVersion',
                   publication->>'status', publication ? 'invalidation'
            FROM instrument_technical_analyses
            ORDER BY created_at DESC
            LIMIT 8
            """
        ).fetchall()
        persisted["latest"] = [
            {
                "id": row[0],
                "rowEngineVersion": row[1],
                "rowStatus": row[2],
                "publicationEngineVersion": row[3],
                "publicationStatus": row[4],
                "publicationHasInvalidation": bool(row[5]),
            }
            for row in sample
        ]
    proposals = {"tablePresent": "analysis_improvement_proposals" in tables}
    if proposals["tablePresent"]:
        rows = conn.execute(
            """
            SELECT status, COUNT(*)
            FROM analysis_improvement_proposals
            GROUP BY status
            ORDER BY status
            """
        ).fetchall()
        proposals["counts"] = [{"status": status, "n": int(count)} for status, count in rows]
    return {"profile": profile, "persistedCards": persisted, "proposals": proposals}


def _compare_symbol(original: dict[str, Any], rerun: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "bars",
        "hourlyBars",
        "publishedOperable",
        "closeTargetCards",
        "meanRewardRiskR",
    ]
    diffs = {key: {"original": original.get(key), "rerun": rerun.get(key)} for key in keys if original.get(key) != rerun.get(key)}
    score_keys = [
        "closedOperable",
        "inProgress",
        "targetHit",
        "thresholdHeld",
        "thresholdPierced",
        "invalidated",
        "inconclusive",
        "hitRate",
        "referenceExpectancyR",
    ]
    orig_score = original.get("scorecard") or {}
    new_score = rerun.get("scorecard") or {}
    score_diffs = {
        key: {"original": orig_score.get(key), "rerun": new_score.get(key)}
        for key in score_keys
        if orig_score.get(key) != new_score.get(key)
    }
    last_orig = original.get("lastCard") or {}
    last_new = rerun.get("lastCard") or {}
    last_diffs = {
        key: {"original": last_orig.get(key), "rerun": last_new.get(key)}
        for key in last_orig
        if last_orig.get(key) != last_new.get(key)
    }
    return {
        "match": not diffs and not score_diffs and not last_diffs,
        "fieldDiffs": diffs,
        "scorecardDiffs": score_diffs,
        "lastCardDiffs": last_diffs,
    }


def main() -> int:
    original_hash_before = _sha256(ORIGINAL_JSON)
    original = json.loads(ORIGINAL_JSON.read_text(encoding="utf-8"))
    report: dict[str, Any] = {
        "auditAsOf": datetime.now(UTC).isoformat(),
        "originalEvidence": {
            "path": str(ORIGINAL_JSON.relative_to(ROOT)).replace("\\", "/"),
            "sha256Before": original_hash_before,
            "generatedAt": original.get("generatedAt"),
            "hasPerCardList": False,
            "hasBarsFingerprint": False,
            "hasThresholds": False,
        },
        "symbols": {},
    }
    series: list[list[Any]] = []
    with psycopg.connect(_database_url()) as conn:
        report["database"] = _profile_and_cards(conn)
        for yahoo in SYMBOLS:
            instrument_id, symbol = _load_instrument(conn, yahoo)
            all_daily = _load_bars(conn, instrument_id, "1d")
            daily = all_daily[-500:]
            hourly = _load_bars(conn, instrument_id, "1h")
            series.append(daily)
            rerun = replay_symbol(daily, hourly)
            detailed = _detailed_replay(daily, hourly)
            live_like = build_technical_analysis_card(all_daily[-400:] if len(all_daily) >= 400 else all_daily)
            replay_last = build_technical_analysis_card(daily)
            report["symbols"][yahoo] = {
                "instrumentId": instrument_id,
                "symbol": symbol,
                "historyBars": len(all_daily),
                "replayBars": len(daily),
                "hourlyBars": len(hourly),
                "firstReplayBar": daily[0].timestamp[:10] if daily else None,
                "lastReplayBar": daily[-1].timestamp[:10] if daily else None,
                "seriesFingerprint500": bars_fingerprint(daily),
                "lookaheadProbe": _lookahead_probe(daily),
                "rerun": rerun,
                "contrast": _compare_symbol(original["symbols"][yahoo], rerun),
                "stats": _overlap_stats(detailed["cards"]),
                "lookback400vs500": {
                    "liveLimit": 400,
                    "replayWindow": 500,
                    "direction400": live_like.get("direction"),
                    "direction500": replay_last.get("direction"),
                    "status400": live_like.get("status"),
                    "status500": replay_last.get("status"),
                    "medias400": live_like.get("mediasMovilesPct"),
                    "medias500": replay_last.get("mediasMovilesPct"),
                    "indicadores400": live_like.get("indicadoresTecnicosPct"),
                    "indicadores500": replay_last.get("indicadoresTecnicosPct"),
                    "match": live_like.get("direction") == replay_last.get("direction")
                    and live_like.get("status") == replay_last.get("status")
                    and live_like.get("mediasMovilesPct") == replay_last.get("mediasMovilesPct")
                    and live_like.get("indicadoresTecnicosPct")
                    == replay_last.get("indicadoresTecnicosPct"),
                },
            }
            # El listado por ficha vive en un JSON aparte para no inflar el contraste.
            cards_path = OUT_DIR / f"cards-{yahoo.replace('.', '-').lower()}.json"
            cards_path.write_text(
                json.dumps(detailed["cards"], indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            report["symbols"][yahoo]["stats"].pop("cards")
    if len(series) >= 2:
        improvement = evaluate_improvement_candidate(series[0], peer_bars=series)
        orig_imp = original.get("improvement") or {}
        report["improvement"] = {
            "rerun": improvement,
            "originalStatus": orig_imp.get("status"),
            "statusMatch": orig_imp.get("status") == improvement.get("status"),
            "integratesAutomatically": improvement.get("integratesAutomatically"),
        }
    original_hash_after = _sha256(ORIGINAL_JSON)
    report["originalEvidence"]["sha256After"] = original_hash_after
    report["originalEvidence"]["unchanged"] = original_hash_before == original_hash_after
    out_json = OUT_DIR / "contraste-replay.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    summary = {
        "originalUnchanged": report["originalEvidence"]["unchanged"],
        "bbvaMatch": report["symbols"]["BBVA.MC"]["contrast"]["match"],
        "sanMatch": report["symbols"]["SAN.MC"]["contrast"]["match"],
        "improvementMatch": report.get("improvement", {}).get("statusMatch"),
        "bbvaEpisodes": report["symbols"]["BBVA.MC"]["stats"]["nonOverlappingEpisodes"],
        "sanEpisodes": report["symbols"]["SAN.MC"]["stats"]["nonOverlappingEpisodes"],
        "bbvaLookaheadOk": report["symbols"]["BBVA.MC"]["lookaheadProbe"]["publicationUnchanged"],
        "sanLookaheadOk": report["symbols"]["SAN.MC"]["lookaheadProbe"]["publicationUnchanged"],
        "profile": report["database"]["profile"],
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

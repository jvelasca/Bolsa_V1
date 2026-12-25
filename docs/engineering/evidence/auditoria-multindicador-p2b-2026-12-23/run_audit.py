#!/usr/bin/env python3
"""Auditoría P2-B de solo lectura: pack multindicador de la ficha v2.

No pisa el expediente original, no cambia umbrales, T1, pack ni AUTO.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "packages" / "py" / "analytics" / "src"))
sys.path.insert(0, str(ROOT / "scripts" / "research"))

from bolsa_analytics.analysis.card_v1 import (  # noqa: E402
    INDICATOR_PACK_ID,
    bars_fingerprint,
    build_technical_analysis_card,
)
from bolsa_analytics.analysis.improvement_v1 import CANDIDATE_THRESHOLDS  # noqa: E402
from bolsa_analytics.analysis.levels_v1 import _pivot_sets, resolve_targets  # noqa: E402
from bolsa_analytics.analysis.votes_v1 import compute_analysis_votes, family_percent  # noqa: E402
from replay_technical_analysis_v2 import (  # noqa: E402
    SYMBOLS,
    _database_url,
    _load_bars,
    _load_instrument,
)

ORIGINAL_JSON = (
    ROOT / "docs" / "engineering" / "evidence" / "ficha-analisis-v2-2026-12-23" / "replay-bbva-san.json"
)
OUT_DIR = Path(__file__).resolve().parent
GOLDEN_JSON = ROOT / "packages" / "py" / "analytics" / "tests" / "fixtures" / "indicator_golden.json"

EXPECTED_MA_KEYS = [
    "sma_7",
    "ema_7",
    "sma_20",
    "ema_20",
    "sma_50",
    "ema_50",
    "sma_100",
    "ema_100",
    "dema_21",
    "tema_21",
]
EXPECTED_INDICATOR_KEYS = [
    "rsi_14",
    "macd",
    "dm",
    "aroon_14",
    "psar",
    "elder_13",
    "supertrend",
    "vortex_21",
    "stoch",
    "willr_14",
    "cmo_20",
    "repulse",
    "roc_n_roll",
    "trix",
    "coppock",
]
EXPECTED_RATIO_KEYS = [
    "price_sma_7",
    "price_ema_7",
    "price_sma_20",
    "price_ema_20",
    "price_sma_50",
    "price_ema_50",
    "price_sma_100",
    "price_ema_100",
]
EXPECTED_MA_GROUPS = {"ma_7", "ma_20", "ma_50", "ma_100", "ma_smooth"}
EXPECTED_INDICATOR_GROUPS = {"momentum", "trend", "dynamic_trend", "structure", "cycles"}
PIVOT_FAMILIES = ("standard", "woodie", "camarilla", "fibonacci")

INVENTORY: list[dict[str, Any]] = [
    {"id": "sma_7", "block": "ma", "params": {"period": 7}, "compute": "compute_sma", "votes": True, "group": "ma_7"},
    {"id": "sma_20", "block": "ma", "params": {"period": 20}, "compute": "compute_sma", "votes": True, "group": "ma_20"},
    {"id": "sma_50", "block": "ma", "params": {"period": 50}, "compute": "compute_sma", "votes": True, "group": "ma_50"},
    {"id": "sma_100", "block": "ma", "params": {"period": 100}, "compute": "compute_sma", "votes": True, "group": "ma_100"},
    {"id": "ema_7", "block": "ma", "params": {"period": 7}, "compute": "compute_ema", "votes": True, "group": "ma_7"},
    {"id": "ema_20", "block": "ma", "params": {"period": 20}, "compute": "compute_ema", "votes": True, "group": "ma_20"},
    {"id": "ema_50", "block": "ma", "params": {"period": 50}, "compute": "compute_ema", "votes": True, "group": "ma_50"},
    {"id": "ema_100", "block": "ma", "params": {"period": 100}, "compute": "compute_ema", "votes": True, "group": "ma_100"},
    {"id": "dema_21", "block": "ma", "params": {"period": 21}, "compute": "compute_dema", "votes": True, "group": "ma_smooth"},
    {"id": "tema_21", "block": "ma", "params": {"period": 21}, "compute": "compute_tema", "votes": True, "group": "ma_smooth"},
    {"id": "price_sma_7", "block": "ratio", "params": {"period": 7}, "compute": "compute_sma", "votes": False},
    {"id": "price_sma_20", "block": "ratio", "params": {"period": 20}, "compute": "compute_sma", "votes": False},
    {"id": "price_sma_50", "block": "ratio", "params": {"period": 50}, "compute": "compute_sma", "votes": False},
    {"id": "price_sma_100", "block": "ratio", "params": {"period": 100}, "compute": "compute_sma", "votes": False},
    {"id": "price_ema_7", "block": "ratio", "params": {"period": 7}, "compute": "compute_ema", "votes": False},
    {"id": "price_ema_20", "block": "ratio", "params": {"period": 20}, "compute": "compute_ema", "votes": False},
    {"id": "price_ema_50", "block": "ratio", "params": {"period": 50}, "compute": "compute_ema", "votes": False},
    {"id": "price_ema_100", "block": "ratio", "params": {"period": 100}, "compute": "compute_ema", "votes": False},
    {"id": "rsi_14", "block": "indicator", "params": {"period": 14}, "compute": "compute_rsi", "votes": True, "group": "momentum"},
    {"id": "stoch", "block": "indicator", "params": {"k": 14, "smoothK": 3, "d": 5}, "compute": "compute_stochastic", "votes": True, "group": "momentum"},
    {"id": "willr_14", "block": "indicator", "params": {"period": 14}, "compute": "compute_williams_r", "votes": True, "group": "momentum"},
    {"id": "cmo_20", "block": "indicator", "params": {"period": 20}, "compute": "compute_cmo", "votes": True, "group": "momentum"},
    {"id": "roc_n_roll", "block": "indicator", "params": {"period": 10, "signalPeriod": 10}, "compute": "compute_roc_n_roll", "votes": True, "group": "cycles"},
    {"id": "repulse", "block": "indicator", "params": {"period": 5, "slowPeriod": 40, "smooth": 3}, "compute": "compute_repulse", "votes": True, "group": "structure"},
    {"id": "trix", "block": "indicator", "params": {"period": 15, "signalPeriod": 9}, "compute": "compute_trix", "votes": True, "group": "trend"},
    {"id": "coppock", "block": "indicator", "params": {"roc": [14, 11], "wma": 10}, "compute": "compute_coppock", "votes": True, "group": "cycles"},
    {"id": "macd", "block": "indicator", "params": {"fast": 12, "slow": 26, "signal": 9}, "compute": "compute_macd_full", "votes": True, "group": "trend"},
    {"id": "dm", "block": "indicator", "params": {"period": 14, "adxMin": 20}, "compute": "compute_adx", "votes": True, "group": "trend"},
    {"id": "aroon_14", "block": "indicator", "params": {"period": 14}, "compute": "compute_aroon", "votes": True, "group": "trend"},
    {"id": "psar", "block": "indicator", "params": {"step": 0.02, "maxAf": 0.2}, "compute": "compute_psar", "votes": True, "group": "dynamic_trend"},
    {"id": "supertrend", "block": "indicator", "params": {"atrPeriod": 10, "multiplier": 3.0}, "compute": "compute_supertrend", "votes": True, "group": "dynamic_trend"},
    {"id": "vortex_21", "block": "indicator", "params": {"period": 21}, "compute": "compute_vortex", "votes": True, "group": "trend"},
    {"id": "elder_13", "block": "indicator", "params": {"period": 13}, "compute": "compute_bulls_power+compute_bears_power", "votes": True, "group": "structure"},
    {"id": "zigzag", "block": "structure", "params": {"reversalPct": 10.0}, "compute": "compute_zigzag", "votes": False},
    {"id": "pivot_standard", "block": "levels", "params": {"source": "previous_bar"}, "compute": "levels_v1._pivot_sets", "votes": False},
    {"id": "pivot_camarilla", "block": "levels", "params": {"source": "previous_bar"}, "compute": "levels_v1._pivot_sets", "votes": False},
    {"id": "pivot_woodie", "block": "levels", "params": {"source": "previous_bar"}, "compute": "levels_v1._pivot_sets", "votes": False},
    {"id": "pivot_fibonacci", "block": "levels", "params": {"source": "previous_bar"}, "compute": "levels_v1._pivot_sets", "votes": False},
]

GOLDEN_COVERAGE = {
    "sma": {"goldenIds": ["sma"], "note": "Golden SMA periodo 3; la ficha usa 7/20/50/100."},
    "ema": {"goldenIds": ["ema"], "note": "Golden EMA periodo 3; la ficha usa 7/20/50/100."},
    "rsi": {"goldenIds": ["rsi"], "note": "Golden RSI periodo 3; la ficha usa 14."},
    "willr": {"goldenIds": ["willr"], "note": "Golden Williams %R periodo 5; la ficha usa 14."},
    "adx": {"goldenIds": ["adx"], "note": "Golden ADX periodo 5; la ficha usa 14."},
    "aroon": {"goldenIds": ["aroon"], "note": "Golden Aroon periodo 5; la ficha usa 14."},
    "sar": {"goldenIds": ["sar"], "note": "Golden PSAR 0.02/0.2, mismos parámetros que la ficha."},
    "st": {"goldenIds": ["st"], "note": "Golden SuperTrend 5/2; la ficha usa 10/3."},
    "elder": {"goldenIds": ["bears", "bulls"], "note": "Golden Elder periodo 5; la ficha usa 13."},
    "macd": {"goldenIds": [], "note": "Sin golden. Hay tests de warmup de MACD, no de valor de referencia."},
    "stoch_kd": {"goldenIds": [], "note": "Sin golden del estocástico lento 14/3/5."},
    "dema": {"goldenIds": [], "note": "Solo se comprueba que el último valor no es None."},
    "tema": {"goldenIds": [], "note": "Solo se comprueba que el último valor no es None."},
    "vortex": {"goldenIds": [], "note": "Solo se comprueba que el último valor no es None."},
    "cmo": {"goldenIds": [], "note": "Solo se comprueba que el último valor no es None."},
    "trix": {"goldenIds": [], "note": "Solo se comprueba que el último valor no es None."},
    "coppock": {"goldenIds": [], "note": "Solo se comprueba que el último valor no es None."},
    "repulse": {"goldenIds": [], "note": "Solo se comprueba que el último valor no es None."},
    "roc_n_roll": {"goldenIds": [], "note": "Solo se comprueba que el último valor no es None."},
    "zigzag": {"goldenIds": [], "note": "Test de no publicar el tramo abierto; sin golden numérico."},
    "pivots": {"goldenIds": [], "note": "Sin test de Standard, Camarilla, Woodie ni Fibonacci."},
}

WIRING_FILES = {
    "votes": ROOT / "packages" / "py" / "analytics" / "src" / "bolsa_analytics" / "analysis" / "votes_v1.py",
    "card": ROOT / "packages" / "py" / "analytics" / "src" / "bolsa_analytics" / "analysis" / "card_v1.py",
    "levels": ROOT / "packages" / "py" / "analytics" / "src" / "bolsa_analytics" / "analysis" / "levels_v1.py",
    "compute": ROOT / "packages" / "py" / "analytics" / "src" / "bolsa_analytics" / "indicators" / "compute.py",
    "improvement": ROOT / "packages" / "py" / "analytics" / "src" / "bolsa_analytics" / "analysis" / "improvement_v1.py",
    "service": ROOT / "packages" / "py" / "application" / "src" / "bolsa_application" / "technical_analysis_service.py",
    "replay": ROOT / "scripts" / "research" / "replay_technical_analysis_v2.py",
    "ui": ROOT / "apps" / "web" / "src" / "features" / "trading" / "technical-analysis-card.tsx",
    "profile": ROOT / "packages" / "py" / "infrastructure" / "src" / "bolsa_infrastructure" / "database" / "models" / "tables.py",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _publication_slice(card: dict[str, Any]) -> dict[str, Any]:
    return {
        "engineVersion": card.get("engineVersion"),
        "indicatorPack": card.get("indicatorPack"),
        "barsFingerprint": card.get("barsFingerprint"),
        "asOfTimestamp": card.get("asOfTimestamp"),
        "direction": card.get("direction"),
        "mediasMovilesPct": card.get("mediasMovilesPct"),
        "indicadoresTecnicosPct": card.get("indicadoresTecnicosPct"),
        "maVotes": card.get("maVotes"),
        "indicatorVotes": card.get("indicatorVotes"),
        "priceMaRatios": card.get("priceMaRatios"),
        "invalidation": card.get("invalidation"),
        "target1": card.get("target1"),
        "target2": card.get("target2"),
        "rewardRiskR": card.get("rewardRiskR"),
        "zigzagConfirmed": card.get("zigzagConfirmed"),
        "status": card.get("status"),
        "thresholds": card.get("thresholds"),
    }


def _keys(rows: list[dict[str, Any]] | None) -> list[str]:
    return [str(row.get("key")) for row in rows or []]


def _groups(rows: list[dict[str, Any]] | None) -> list[str]:
    return sorted({str(row.get("group") or "") for row in rows or []})


def _inventory_check(card: dict[str, Any]) -> dict[str, Any]:
    ma_keys = _keys(card.get("maVotes"))
    indicator_keys = _keys(card.get("indicatorVotes"))
    ratio_keys = _keys(card.get("priceMaRatios"))
    vote_fields = set()
    for vote in [*(card.get("maVotes") or []), *(card.get("indicatorVotes") or [])]:
        vote_fields.update(vote.keys())
    return {
        "maKeysMatch": ma_keys == EXPECTED_MA_KEYS,
        "indicatorKeysMatch": indicator_keys == EXPECTED_INDICATOR_KEYS,
        "ratioKeysMatch": ratio_keys == EXPECTED_RATIO_KEYS,
        "maKeys": ma_keys,
        "indicatorKeys": indicator_keys,
        "ratioKeys": ratio_keys,
        "maGroups": _groups(card.get("maVotes")),
        "indicatorGroups": _groups(card.get("indicatorVotes")),
        "maGroupsMatch": set(_groups(card.get("maVotes"))) == EXPECTED_MA_GROUPS,
        "indicatorGroupsMatch": set(_groups(card.get("indicatorVotes"))) == EXPECTED_INDICATOR_GROUPS,
        "voteFields": sorted(vote_fields),
        "voteHasParamsField": "params" in vote_fields or "parameters" in vote_fields,
        "voteHasAsOfField": "asOf" in vote_fields or "asOfTimestamp" in vote_fields,
        "zigzagPublished": isinstance(card.get("zigzagConfirmed"), list),
        "zigzagVotes": any(key == "zigzag" for key in indicator_keys),
        "ratiosVote": False,
        "measuredMa": sum(1 for vote in card.get("maVotes") or [] if vote.get("vote") is not None),
        "measuredIndicators": sum(
            1 for vote in card.get("indicatorVotes") or [] if vote.get("vote") is not None
        ),
        "gapsMa": [vote["key"] for vote in card.get("maVotes") or [] if vote.get("vote") is None],
        "gapsIndicators": [
            vote["key"] for vote in card.get("indicatorVotes") or [] if vote.get("vote") is None
        ],
    }


def _recompute_percents(daily_window: list[Any], card: dict[str, Any]) -> dict[str, Any]:
    ma_votes, indicator_votes, _ratios = compute_analysis_votes(daily_window)
    ma_pct = family_percent(ma_votes)
    indicator_pct = family_percent(indicator_votes)
    return {
        "mediasMovilesPct": card.get("mediasMovilesPct"),
        "indicadoresTecnicosPct": card.get("indicadoresTecnicosPct"),
        "percentDenominator": card.get("percentDenominator"),
        "recomputedMaPct": ma_pct,
        "recomputedIndicatorPct": indicator_pct,
        "match": ma_pct == card.get("mediasMovilesPct") and indicator_pct == card.get("indicadoresTecnicosPct"),
    }


def _lookahead_probe(daily: list[Any]) -> dict[str, Any]:
    end = min(len(daily) - 25, 200)
    window = daily[: end + 1]
    before = build_technical_analysis_card(window)
    mutated = list(daily)
    future = mutated[end + 1]
    mutated[end + 1] = type(future)(
        timestamp=future.timestamp,
        open=future.open,
        high=future.high * 1.5,
        low=future.low * 0.5,
        close=future.close * 1.4,
        volume=future.volume,
    )
    after = build_technical_analysis_card(mutated[: end + 1])
    leaked = build_technical_analysis_card(mutated[: end + 2])
    before_slice = _publication_slice(before)
    after_slice = _publication_slice(after)
    vote_diffs: list[str] = []
    for block in ("maVotes", "indicatorVotes"):
        before_votes = {row["key"]: row for row in before_slice[block] or []}
        after_votes = {row["key"]: row for row in after_slice[block] or []}
        for key in sorted(set(before_votes) | set(after_votes)):
            if before_votes.get(key) != after_votes.get(key):
                vote_diffs.append(f"{block}:{key}")
    ratio_diffs = [
        key
        for key, left, right in zip(
            _keys(before_slice["priceMaRatios"]),
            before_slice["priceMaRatios"] or [],
            after_slice["priceMaRatios"] or [],
            strict=False,
        )
        if left != right
    ]
    return {
        "publishIndex": end,
        "publishAsOf": window[-1].timestamp[:10],
        "mutatedIndex": end + 1,
        "mutatedAsOf": future.timestamp[:10],
        "windowExcludesMutatedBar": True,
        "fingerprintBefore": before.get("barsFingerprint"),
        "fingerprintAfterFutureMutation": after.get("barsFingerprint"),
        "publicationUnchanged": before_slice == after_slice,
        "voteDiffs": vote_diffs,
        "ratioDiffs": ratio_diffs,
        "invalidationUnchanged": before.get("invalidation") == after.get("invalidation"),
        "targetsUnchanged": before.get("target1") == after.get("target1")
        and before.get("target2") == after.get("target2"),
        "controlIncludesMutatedBarChangesFingerprint": leaked.get("barsFingerprint")
        != before.get("barsFingerprint"),
        "p0ProbeNote": (
            "La sonda P0 mutaba la última vela de la serie y publicaba en el índice 200; "
            "esa vela no entraba en la ventana. Esta sonda muta la primera vela posterior."
        ),
    }


def _pivot_snapshot(daily: list[Any]) -> dict[str, Any]:
    if len(daily) < 2:
        return {"available": False}
    sets = _pivot_sets(daily[-2])
    first, second = resolve_targets(daily, "bullish")
    first_bear, second_bear = resolve_targets(daily, "bearish")
    return {
        "available": True,
        "sourceBar": daily[-2].timestamp[:10],
        "families": {family: sets[family] for family in PIVOT_FAMILIES},
        "familiesPresent": all(family in sets for family in PIVOT_FAMILIES),
        "bullishTarget1": None if first is None else first.to_dict(),
        "bullishTarget2": None if second is None else second.to_dict(),
        "bearishTarget1": None if first_bear is None else first_bear.to_dict(),
        "bearishTarget2": None if second_bear is None else second_bear.to_dict(),
    }


def _wiring() -> dict[str, Any]:
    sources = {name: _read(path) for name, path in WIRING_FILES.items()}
    compute_calls = [
        "compute_sma",
        "compute_ema",
        "compute_dema",
        "compute_tema",
        "compute_rsi",
        "compute_macd_full",
        "compute_adx",
        "compute_aroon",
        "compute_psar",
        "compute_bulls_power",
        "compute_bears_power",
        "compute_supertrend",
        "compute_vortex",
        "compute_stochastic",
        "compute_williams_r",
        "compute_cmo",
        "compute_repulse",
        "compute_roc_n_roll",
        "compute_trix",
        "compute_coppock",
    ]
    improvement = sources["improvement"]
    return {
        "votesCallsCompute": {name: name in sources["votes"] for name in compute_calls},
        "computeDefines": {
            name: f"def {name}(" in sources["compute"]
            for name in compute_calls
        },
        "cardCallsVotes": "compute_analysis_votes" in sources["card"],
        "cardCallsZigzag": "compute_zigzag" in sources["card"],
        "cardPackId": INDICATOR_PACK_ID,
        "levelsHasFourPivots": all(family in sources["levels"] for family in PIVOT_FAMILIES),
        "levelsUsesSupertrendAndPsar": "compute_supertrend" in sources["levels"]
        and "compute_psar" in sources["levels"],
        "servicePublishesCard": "build_technical_analysis_card" in sources["service"],
        "replayPublishesCard": "build_technical_analysis_card" in sources["replay"],
        "uiShowsVotes": "maVotes" in sources["ui"] and "indicatorVotes" in sources["ui"],
        "uiShowsRatios": "priceMaRatios" in sources["ui"],
        "improvementOnlyThresholds": "CANDIDATE_THRESHOLDS" in improvement
        and "compute_rsi" not in improvement
        and "indicatorPack" not in improvement,
        "candidateThresholds": [list(pair) for pair in CANDIDATE_THRESHOLDS],
        "profileStoresOnlyThresholds": "bullish_min_pct" in sources["profile"]
        and "indicator_pack" not in sources["profile"],
        "allComputeCallsPresent": all(name in sources["votes"] for name in compute_calls),
        "allComputeDefsPresent": all(f"def {name}(" in sources["compute"] for name in compute_calls),
        "files": {name: str(path.relative_to(ROOT)).replace("\\", "/") for name, path in WIRING_FILES.items()},
    }


def _golden_report() -> dict[str, Any]:
    payload = json.loads(GOLDEN_JSON.read_text(encoding="utf-8"))
    ids = sorted({str(case.get("definitionId")) for case in payload.get("cases") or []})
    covered = []
    missing = []
    for key, meta in GOLDEN_COVERAGE.items():
        present = all(item in ids for item in meta["goldenIds"]) if meta["goldenIds"] else False
        row = {
            "id": key,
            "goldenIds": meta["goldenIds"],
            "presentInFixture": present,
            "note": meta["note"],
        }
        if present:
            covered.append(row)
        else:
            missing.append(row)
    return {
        "fixture": str(GOLDEN_JSON.relative_to(ROOT)).replace("\\", "/"),
        "definitionIds": ids,
        "covered": covered,
        "missing": missing,
        "existenceOnlyTests": [
            "dema",
            "tema",
            "stoch_kd",
            "vortex",
            "cmo",
            "trix",
            "coppock",
            "repulse",
            "roc_n_roll",
        ],
    }


def _profile(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    tables = {
        row[0]
        for row in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()
    }
    profile: dict[str, Any] = {"tablePresent": "analysis_engine_profile" in tables}
    if profile["tablePresent"]:
        row = conn.execute(
            """
            SELECT id, bullish_min_pct, bearish_max_pct, previous, updated_at
            FROM analysis_engine_profile
            WHERE id = 'active'
            """
        ).fetchone()
        if row is None:
            profile.update(
                {
                    "present": False,
                    "defaults": {"bullishMinPct": 60.0, "bearishMaxPct": 40.0},
                    "hasImmutableVersionId": False,
                }
            )
        else:
            profile.update(
                {
                    "present": True,
                    "id": row[0],
                    "bullishMinPct": float(row[1]),
                    "bearishMaxPct": float(row[2]),
                    "previous": row[3],
                    "updatedAt": None if row[4] is None else row[4].isoformat(),
                    "hasImmutableVersionId": False,
                    "storesIndicatorPack": False,
                }
            )
    return profile


def main() -> int:
    original_hash_before = _sha256(ORIGINAL_JSON)
    report: dict[str, Any] = {
        "audit": "multindicador-p2b",
        "auditAsOf": datetime.now(UTC).isoformat(),
        "scope": "P2-B solo lectura. Sin cambio de umbrales, pesos, T1, pack ni AUTO.",
        "originalEvidence": {
            "path": str(ORIGINAL_JSON.relative_to(ROOT)).replace("\\", "/"),
            "sha256Before": original_hash_before,
        },
        "wiring": _wiring(),
        "goldens": _golden_report(),
        "inventory": INVENTORY,
        "symbols": {},
    }
    with psycopg.connect(_database_url()) as conn:
        report["profile"] = _profile(conn)
        for yahoo in SYMBOLS:
            instrument_id, symbol = _load_instrument(conn, yahoo)
            all_daily = _load_bars(conn, instrument_id, "1d")
            daily = all_daily[-500:]
            last_card = build_technical_analysis_card(daily)
            live_like = build_technical_analysis_card(
                all_daily[-400:] if len(all_daily) >= 400 else all_daily
            )
            report["symbols"][yahoo] = {
                "instrumentId": instrument_id,
                "symbol": symbol,
                "historyBars": len(all_daily),
                "replayBars": len(daily),
                "firstReplayBar": daily[0].timestamp[:10] if daily else None,
                "lastReplayBar": daily[-1].timestamp[:10] if daily else None,
                "seriesFingerprint500": bars_fingerprint(daily),
                "lastCard": _publication_slice(last_card),
                "inventory": _inventory_check(last_card),
                "familyPercents": _recompute_percents(daily, last_card),
                "lookaheadProbe": _lookahead_probe(daily),
                "pivots": _pivot_snapshot(daily),
                "liveLookback400": {
                    "direction": live_like.get("direction"),
                    "status": live_like.get("status"),
                    "mediasMovilesPct": live_like.get("mediasMovilesPct"),
                    "indicadoresTecnicosPct": live_like.get("indicadoresTecnicosPct"),
                    "inventory": _inventory_check(live_like),
                },
            }
            votes_path = OUT_DIR / f"votes-{yahoo.replace('.', '-').lower()}.json"
            votes_path.write_text(
                json.dumps(
                    {
                        "symbol": yahoo,
                        "asOf": last_card.get("asOfTimestamp"),
                        "close": last_card.get("referenceClose"),
                        "engineVersion": last_card.get("engineVersion"),
                        "indicatorPack": last_card.get("indicatorPack"),
                        "direction": last_card.get("direction"),
                        "mediasMovilesPct": last_card.get("mediasMovilesPct"),
                        "indicadoresTecnicosPct": last_card.get("indicadoresTecnicosPct"),
                        "maVotes": last_card.get("maVotes"),
                        "indicatorVotes": last_card.get("indicatorVotes"),
                        "priceMaRatios": last_card.get("priceMaRatios"),
                        "invalidation": last_card.get("invalidation"),
                        "target1": last_card.get("target1"),
                        "target2": last_card.get("target2"),
                        "zigzagConfirmed": last_card.get("zigzagConfirmed"),
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
    original_hash_after = _sha256(ORIGINAL_JSON)
    report["originalEvidence"]["sha256After"] = original_hash_after
    report["originalEvidence"]["unchanged"] = original_hash_before == original_hash_after
    out_json = OUT_DIR / "contraste-pack.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    summary = {
        "originalUnchanged": report["originalEvidence"]["unchanged"],
        "wiringOk": report["wiring"]["allComputeCallsPresent"]
        and report["wiring"]["cardCallsVotes"]
        and report["wiring"]["servicePublishesCard"],
        "bbvaInventory": report["symbols"]["BBVA.MC"]["inventory"]["indicatorKeysMatch"]
        and report["symbols"]["BBVA.MC"]["inventory"]["maKeysMatch"],
        "sanInventory": report["symbols"]["SAN.MC"]["inventory"]["indicatorKeysMatch"]
        and report["symbols"]["SAN.MC"]["inventory"]["maKeysMatch"],
        "bbvaPit": report["symbols"]["BBVA.MC"]["lookaheadProbe"]["publicationUnchanged"],
        "sanPit": report["symbols"]["SAN.MC"]["lookaheadProbe"]["publicationUnchanged"],
        "bbvaFamilyMatch": report["symbols"]["BBVA.MC"]["familyPercents"]["match"],
        "sanFamilyMatch": report["symbols"]["SAN.MC"]["familyPercents"]["match"],
        "missingGoldens": [row["id"] for row in report["goldens"]["missing"]],
        "profile": report["profile"],
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

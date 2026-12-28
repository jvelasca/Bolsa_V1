"""Ciclo experimental ADR-059.2: corpus replay, hipótesis, walk-forward y hold-out.

No escribe bases de datos, no modifica publicaciones ni umbrales vigentes, no
promociona perfiles y no activa AUTO/PAPER/LIVE. Las funciones son
deterministas: los mismos datos, configuración y corte producen el mismo
artefacto y el mismo hash.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from collections.abc import Callable
from datetime import date
from typing import Any

from bolsa_analytics.analysis.card_v1 import MIN_BARS
from bolsa_analytics.analysis.experimental_v1 import (
    BASELINE_CONFIG,
    PARAMETER_REGISTRY,
    PARAMETER_REGISTRY_VERSION,
    build_experimental_card,
    experiment_config_hash,
    normalize_experiment_config,
)
from bolsa_analytics.analysis.learning_feed_v1 import (
    FEED_STATUSES,
    build_feed_snapshot,
    diagnose_feed,
    diagnosis_artifact_hash,
)
from bolsa_analytics.analysis.outcome_v1 import (
    OPERABLE_CLOSED_STATUSES,
    WINDOW_BARS,
    resolve_analysis_outcome,
)
from bolsa_analytics.indicators.compute import OhlcvBar

EXPERIMENT_VERSION = "adr059_2_experiment_v1"
REPLAY_CORPUS_VERSION = "replay_corpus_v1"
HYPOTHESIS_VERSION = "hypothesis_v1"
HOLDOUT_PROTOCOL_VERSION = "holdout_v1_single_access"

MIN_CLOSED_OPERABLE = 20
MIN_FOLD_CLOSED = 10
MIN_ASSET_CLOSED = 10
MIN_BUCKET_CLOSED = 10
MIN_EPISODES_FOR_HYPOTHESIS = 5
MIN_ASSETS_FOR_GLOBAL = 2
COVERAGE_TOLERANCE = 0.05
NON_CONCLUSIVE_TOLERANCE = 0.05
ALPHA = 0.05
EMBARGO_BARS = WINDOW_BARS
HOLDOUT_FRACTION = 0.2
WALK_FORWARD_FOLDS = 3
NON_CONCLUSIVE_STATUSES = frozenset(
    {"neutral", "no_target", "no_invalidation", "inconclusive", "threshold_pierced"}
)
ALL_STATUSES = tuple(sorted(FEED_STATUSES))
RegimeClassifier = Callable[[list[OhlcvBar]], str | None]
SessionProvider = Callable[[date, date], Any]


def _canonical(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def _sha256(payload: Any) -> str:
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def _bar_date(value: OhlcvBar | str) -> date:
    timestamp = value.timestamp if isinstance(value, OhlcvBar) else value
    return date.fromisoformat(str(timestamp)[:10])


def _serialize_bar(bar: OhlcvBar) -> dict[str, Any]:
    return {
        "timestamp": bar.timestamp,
        "open": float(bar.open),
        "high": float(bar.high),
        "low": float(bar.low),
        "close": float(bar.close),
        "volume": float(bar.volume),
    }


def serialize_bars(bars: list[OhlcvBar]) -> list[dict[str, Any]]:
    ordered = sorted(bars, key=lambda bar: (bar.timestamp, bar.timestamp))
    return [_serialize_bar(bar) for bar in ordered]


def deserialize_bars(payload: list[dict[str, Any]]) -> list[OhlcvBar]:
    return [
        OhlcvBar(
            timestamp=str(item["timestamp"]),
            open=float(item["open"]),
            high=float(item["high"]),
            low=float(item["low"]),
            close=float(item["close"]),
            volume=float(item["volume"]),
        )
        for item in payload
    ]


def _bars_from_corpus(
    corpus: dict[str, Any],
    asset: str,
    *,
    end_date: date | None = None,
) -> list[OhlcvBar]:
    bars = deserialize_bars(list((corpus.get("bars") or {}).get(asset) or []))
    if end_date is not None:
        bars = [bar for bar in bars if _bar_date(bar) <= end_date]
    return bars


def _asset_ids(corpus: dict[str, Any]) -> list[str]:
    return list(corpus.get("construction", {}).get("assets") or sorted(corpus.get("bars", {})))


def build_replay_corpus(
    assets: dict[str, list[OhlcvBar]],
    *,
    corpus_version: str,
    code_commit: str,
    calendar_hash: str,
    baseline_profile: dict[str, Any] | None = None,
    hourly_bars: dict[str, list[OhlcvBar]] | None = None,
    holdout_fraction: float = HOLDOUT_FRACTION,
    embargo_bars: int = EMBARGO_BARS,
    walk_forward_folds: int = WALK_FORWARD_FOLDS,
) -> dict[str, Any]:
    """Construye un corpus replay versionado, reproducible y aislado del ledger."""
    if not assets:
        raise ValueError("El corpus replay requiere al menos un activo.")
    normalized_assets: dict[str, list[OhlcvBar]] = {}
    for asset in sorted(assets):
        bars = sorted(assets[asset], key=lambda bar: bar.timestamp)
        dates = [_bar_date(bar) for bar in bars]
        if len(dates) != len(set(dates)):
            raise ValueError(f"Barras duplicadas en {asset}: el corpus exige velas cerradas únicas.")
        if len(bars) < MIN_BARS + WINDOW_BARS + 40:
            raise ValueError(f"Muestra insuficiente para corpus replay en {asset}.")
        normalized_assets[asset] = bars
    if not 0.05 <= float(holdout_fraction) <= 0.4:
        raise ValueError("holdout_fraction fuera del rango permitido [0.05, 0.4].")
    if int(embargo_bars) < WINDOW_BARS:
        raise ValueError("El embargo no puede ser menor que la ventana de 20 velas.")
    if int(walk_forward_folds) < 2:
        raise ValueError("El walk-forward requiere al menos dos pliegues.")

    all_dates = sorted({_bar_date(bar) for bars in normalized_assets.values() for bar in bars})
    holdout_index = int(len(all_dates) * (1.0 - float(holdout_fraction)))
    dev_end_index = holdout_index - int(embargo_bars) - 1
    if holdout_index <= MIN_BARS or dev_end_index <= MIN_BARS:
        raise ValueError("El corte de hold-out deja desarrollo insuficiente tras el embargo.")
    if len(all_dates) - holdout_index < WINDOW_BARS + 5:
        raise ValueError("El tramo de hold-out es demasiado corto para evaluar la ventana.")

    holdout_start = all_dates[holdout_index]
    holdout_end = all_dates[-1]
    development_start = all_dates[0]
    development_end = all_dates[dev_end_index]
    dev_dates = [day for day in all_dates if development_start <= day <= development_end]

    folds: list[dict[str, Any]] = []
    fold_count = int(walk_forward_folds)
    fold_size = max(1, len(dev_dates) // fold_count)
    for fold_number in range(fold_count):
        start_idx = fold_number * fold_size
        end_idx = (
            len(dev_dates) - 1
            if fold_number == fold_count - 1
            else min(len(dev_dates) - 1, (fold_number + 1) * fold_size - 1)
        )
        if start_idx > end_idx:
            break
        folds.append(
            {
                "fold": fold_number + 1,
                "startDate": dev_dates[start_idx].isoformat(),
                "endDate": dev_dates[end_idx].isoformat(),
                "purgedBeforeStart": True,
                "embargoBars": int(embargo_bars),
                "horizonBars": WINDOW_BARS,
                "rule": (
                    "Una etiqueta cuya ventana de 20 velas termina después del corte "
                    "del pliegue queda fuera de selección."
                ),
            }
        )

    serialized_bars = {
        asset: serialize_bars(bars) for asset, bars in normalized_assets.items()
    }
    serialized_hourly = {
        asset: serialize_bars(bars)
        for asset, bars in sorted((hourly_bars or {}).items())
        if asset in normalized_assets
    }
    holdout_bars = {
        asset: serialize_bars(
            [bar for bar in bars if holdout_start <= _bar_date(bar) <= holdout_end]
        )
        for asset, bars in normalized_assets.items()
    }
    holdout_hash = _sha256(
        {
            "corpusKind": "replay",
            "assetIds": sorted(normalized_assets),
            "startDate": holdout_start.isoformat(),
            "endDate": holdout_end.isoformat(),
            "bars": holdout_bars,
        }
    )
    holdout = {
        "protocol": HOLDOUT_PROTOCOL_VERSION,
        "sealed": True,
        "singleAccess": True,
        "startDate": holdout_start.isoformat(),
        "endDate": holdout_end.isoformat(),
        "assetIds": sorted(normalized_assets),
        "horizonBars": WINDOW_BARS,
        "embargoBars": int(embargo_bars),
        "sealHash": holdout_hash,
        "accessed": False,
    }
    baseline = normalize_experiment_config(
        baseline_profile
        or {
            "thresholds": [60.0, 40.0],
            "packVersion": "analysis_pack_v2",
        }
    )
    construction = {
        "assets": sorted(normalized_assets),
        "barCounts": {asset: len(bars) for asset, bars in normalized_assets.items()},
        "dateRange": {
            "startDate": development_start.isoformat(),
            "endDate": holdout_end.isoformat(),
        },
        "holdoutFraction": float(holdout_fraction),
        "embargoBars": int(embargo_bars),
        "walkForwardFolds": len(folds),
        "purgeRule": (
            "Purga y embargo: una etiqueta cuyo horizonte de 20 velas termina "
            "después del corte no entra en entrenamiento ni selección; entre "
            "desarrollo y hold-out quedan al menos 20 velas de embargo."
        ),
        "ledgerIsolation": {
            "writesLiveLedger": False,
            "foreignKeysToLiveTables": False,
            "corpusKind": "replay",
        },
    }
    payload: dict[str, Any] = {
        "corpusVersion": str(corpus_version or REPLAY_CORPUS_VERSION),
        "corpusKind": "replay",
        "codeCommit": str(code_commit),
        "baselineProfile": baseline,
        "parameterRegistryVersion": PARAMETER_REGISTRY_VERSION,
        "construction": construction,
        "barsHash": _sha256(serialized_bars),
        "calendarHash": str(calendar_hash),
        "bars": serialized_bars,
        "hourlyBars": serialized_hourly,
        "slices": {
            "development": {
                "startDate": development_start.isoformat(),
                "endDate": development_end.isoformat(),
                "assetIds": sorted(normalized_assets),
            },
            "walkForward": folds,
            "holdout": holdout,
        },
    }
    content_hash = _sha256(payload)
    payload["corpusId"] = f"replay:{content_hash[:16]}"
    payload["artifactHash"] = _sha256(payload)
    return payload


def seal_holdout(corpus: dict[str, Any]) -> dict[str, Any]:
    holdout = dict(corpus.get("slices", {}).get("holdout") or {})
    if not holdout.get("sealed") or not holdout.get("sealHash"):
        raise ValueError("El hold-out no está sellado.")
    return holdout


def _normal_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def _mean_ci95(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"lower": None, "upper": None}
    mean = sum(values) / len(values)
    if len(values) < 2:
        return {"lower": mean, "upper": mean}
    variance = sum((item - mean) ** 2 for item in values) / (len(values) - 1)
    stderr = math.sqrt(variance / len(values))
    margin = 1.96 * stderr
    return {"lower": round(mean - margin, 4), "upper": round(mean + margin, 4)}


def wilson_interval(hits: int, total: int) -> dict[str, float | None]:
    if total <= 0:
        return {"lower": None, "upper": None}
    z = 1.96
    phat = hits / total
    denominator = 1.0 + z * z / total
    center = (phat + z * z / (2.0 * total)) / denominator
    margin = (
        z * math.sqrt((phat * (1.0 - phat) + z * z / (4.0 * total)) / total) / denominator
    )
    return {"lower": round(max(0.0, center - margin), 4), "upper": round(min(1.0, center + margin), 4)}


def adjusted_alpha(declared_candidates: int, alpha: float = ALPHA) -> float:
    return float(alpha) / max(1, int(declared_candidates))


def two_proportion_p_value(
    candidate_hits: int,
    candidate_n: int,
    baseline_hits: int,
    baseline_n: int,
) -> float:
    """p-valor unilateral (candidato > línea base), aproximación normal."""
    if candidate_n <= 0 or baseline_n <= 0:
        return 1.0
    pooled = (candidate_hits + baseline_hits) / (candidate_n + baseline_n)
    if pooled <= 0.0 or pooled >= 1.0:
        return 0.5 if candidate_hits == baseline_hits else 0.0
    diff = candidate_hits / candidate_n - baseline_hits / baseline_n
    stderr = math.sqrt(pooled * (1.0 - pooled) * (1.0 / candidate_n + 1.0 / baseline_n))
    if stderr <= 0.0:
        return 0.5 if diff == 0 else 0.0
    return 1.0 - _normal_cdf(diff / stderr)


def welch_p_value(candidate_values: list[float], baseline_values: list[float]) -> float:
    """p-valor unilateral (media candidato > media línea base)."""
    if not candidate_values or not baseline_values:
        return 1.0
    mean_c = sum(candidate_values) / len(candidate_values)
    mean_b = sum(baseline_values) / len(baseline_values)
    if len(candidate_values) < 2 or len(baseline_values) < 2:
        return 0.5 if mean_c == mean_b else (0.0 if mean_c > mean_b else 1.0)
    var_c = sum((item - mean_c) ** 2 for item in candidate_values) / (len(candidate_values) - 1)
    var_b = sum((item - mean_b) ** 2 for item in baseline_values) / (len(baseline_values) - 1)
    stderr_sq = var_c / len(candidate_values) + var_b / len(baseline_values)
    if stderr_sq <= 0.0:
        return 0.5 if mean_c == mean_b else (0.0 if mean_c > mean_b else 1.0)
    return 1.0 - _normal_cdf((mean_c - mean_b) / math.sqrt(stderr_sq))


def _record_key(record: dict[str, Any]) -> str:
    return f"{record['asset']}:{record['asOfBarDate']}"


def _episode_records(closed_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_asset: dict[str, list[dict[str, Any]]] = {}
    for record in closed_records:
        by_asset.setdefault(str(record.get("asset") or "unknown"), []).append(record)
    episodes: list[dict[str, Any]] = []
    for asset in sorted(by_asset):
        ordered = sorted(
            by_asset[asset],
            key=lambda item: (int(item["publishIndex"]), str(item["asOfBarDate"])),
        )
        next_free: int | None = None
        for record in ordered:
            index = int(record["publishIndex"])
            if next_free is None or index >= next_free:
                episodes.append(record)
                next_free = index + WINDOW_BARS
    episodes.sort(key=lambda item: (str(item["asset"]), int(item["publishIndex"])))
    return episodes


def _summary_from_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    distribution = {status: 0 for status in ALL_STATUSES}
    operable_published = 0
    closed_records: list[dict[str, Any]] = []
    r_values: list[float] = []
    for record in records:
        publication_status = record.get("publicationStatus") or "unmeasured"
        final_status = str(record.get("finalStatus") or "unmeasured")
        if final_status not in distribution:
            distribution[final_status] = 0
        distribution[final_status] += 1
        if publication_status == "in_progress":
            operable_published += 1
        if publication_status == "in_progress" and final_status in OPERABLE_CLOSED_STATUSES:
            closed_records.append(record)
            if record.get("referenceExpectancyR") is not None:
                r_values.append(float(record["referenceExpectancyR"]))
    hits = sum(1 for record in closed_records if record["finalStatus"] == "target_hit")
    held = sum(1 for record in closed_records if record["finalStatus"] == "threshold_held")
    invalidated = sum(1 for record in closed_records if record["finalStatus"] == "invalidated")
    closed = len(closed_records)
    non_conclusive = sum(
        distribution.get(status, 0) for status in sorted(NON_CONCLUSIVE_STATUSES)
    )
    episodes = _episode_records(closed_records)
    episode_hits = sum(1 for record in episodes if record["finalStatus"] == "target_hit")
    sorted_r = sorted(r_values)
    trimmed_mean = None
    if len(sorted_r) >= 2:
        trimmed_values = sorted_r[:-1]  # quita el mejor episodio, control conservador
        trimmed_mean = round(sum(trimmed_values) / len(trimmed_values), 4)
    raw_n = len(records)
    return {
        "rawN": raw_n,
        "operablePublished": operable_published,
        "closedOperable": closed,
        "targetHit": hits,
        "thresholdHeld": held,
        "invalidated": invalidated,
        "thresholdPierced": int(distribution.get("threshold_pierced", 0)),
        "inconclusive": int(distribution.get("inconclusive", 0)),
        "neutral": int(distribution.get("neutral", 0)),
        "noTarget": int(distribution.get("no_target", 0)),
        "noInvalidation": int(distribution.get("no_invalidation", 0)),
        "inProgress": int(distribution.get("in_progress", 0)),
        "unmeasured": int(distribution.get("unmeasured", 0)),
        "hitRate": None if closed == 0 else round(hits / closed, 4),
        "hitRateCI95": wilson_interval(hits, closed),
        "referenceExpectancyR": (
            None if not r_values else round(sum(r_values) / len(r_values), 4)
        ),
        "referenceExpectancyRCI95": _mean_ci95(r_values),
        "referenceExpectancyWithoutBestTradeR": trimmed_mean,
        "nonOverlappingEpisodes": len(episodes),
        "episodeHitRate": None if not episodes else round(episode_hits / len(episodes), 4),
        "statusDistribution": distribution,
        "coverage": {
            "operableRate": None if raw_n == 0 else round(operable_published / raw_n, 4),
            "nonConclusiveRate": None if raw_n == 0 else round(non_conclusive / raw_n, 4),
            "closedOperableRate": None if raw_n == 0 else round(closed / raw_n, 4),
        },
        "cardIds": sorted(str(record["cardId"]) for record in records),
        "episodeCardIds": sorted(str(record["cardId"]) for record in episodes),
        "_rValues": sorted(r_values),
        "_closed": closed,
        "_hits": hits,
    }


def _public_summary(summary: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in summary.items() if not key.startswith("_")}


def _group_summaries(
    records: list[dict[str, Any]],
    key_name: str,
) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        key = str(record.get(key_name) or "undeclared")
        grouped.setdefault(key, []).append(record)
    return {key: _public_summary(_summary_from_records(grouped[key])) for key in sorted(grouped)}


def _common_summaries(
    baseline_records: list[dict[str, Any]],
    candidate_records: list[dict[str, Any]],
) -> dict[str, Any]:
    base_by_key = {_record_key(record): record for record in baseline_records}
    cand_by_key = {_record_key(record): record for record in candidate_records}
    keys = sorted(set(base_by_key) & set(cand_by_key))
    common_base = [
        base_by_key[key]
        for key in keys
        if base_by_key[key].get("publicationStatus") == "in_progress"
        and cand_by_key[key].get("publicationStatus") == "in_progress"
    ]
    common_cand = [
        cand_by_key[key]
        for key in keys
        if base_by_key[key].get("publicationStatus") == "in_progress"
        and cand_by_key[key].get("publicationStatus") == "in_progress"
    ]
    return {
        "n": len(common_base),
        "baseline": _public_summary(_summary_from_records(common_base)),
        "candidate": _public_summary(_summary_from_records(common_cand)),
    }


def _replay_records(
    bars: list[OhlcvBar],
    *,
    config: dict[str, Any],
    asset: str,
    start_date: date,
    end_date: date,
    timeframe: str = "1d",
    regime_classifier: RegimeClassifier | None = None,
    session_provider: SessionProvider | None = None,
    card_cache: dict[tuple[str, int, str], dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    normalized = normalize_experiment_config(config)
    config_hash = experiment_config_hash(normalized)
    series = [bar for bar in bars if _bar_date(bar) <= end_date]
    records: list[dict[str, Any]] = []
    if len(series) < MIN_BARS:
        return records
    for end in range(MIN_BARS - 1, len(series)):
        window = series[: end + 1]
        as_of = _bar_date(window[-1])
        if as_of < start_date or as_of > end_date:
            continue
        cache_key = (asset, end, config_hash)
        card = None if card_cache is None else card_cache.get(cache_key)
        if card is None:
            card = build_experimental_card(window, normalized)
            if card_cache is not None:
                card_cache[cache_key] = card
        publication_status = card.get("status") or "unmeasured"
        final_status = publication_status
        outcome: dict[str, Any] | None = None
        resolved_date: date | None = as_of if publication_status in {
            "neutral",
            "no_target",
            "no_invalidation",
        } else None
        reference_r: float | None = None
        if publication_status == "in_progress":
            future = series[end + 1 : end + 1 + WINDOW_BARS]
            session_dates: set[date] | None = None
            venue: str | None = None
            fallback: str | None = None
            if future and session_provider is not None:
                provided = session_provider(as_of, _bar_date(future[-1]))
                if isinstance(provided, tuple) and len(provided) == 3:
                    sessions, venue, fallback = provided
                    session_dates = None if sessions is None else set(sessions)
                elif provided is not None:
                    session_dates = set(provided)
            outcome = resolve_analysis_outcome(
                direction=card.get("direction"),
                invalidation=(card.get("invalidation") or {}).get("price"),
                target1=(card.get("target1") or {}).get("price"),
                target2=None
                if card.get("target2") is None
                else (card.get("target2") or {}).get("price"),
                subsequent_bars=future,
                entry=card.get("referenceClose"),
                engine_version=str(card.get("engineVersion") or "analysis_experiment_engine_v1"),
                as_of_bar_date=as_of,
                session_dates=session_dates,
                timeframe=timeframe,
                calendar_venue=venue,
                calendar_fallback_reason=fallback,
            )
            final_status = str(outcome.get("status") or "in_progress")
            reference_r = outcome.get("referenceExpectancyR")
            if reference_r is None and final_status == "invalidated":
                reference_r = -1.0
            if reference_r is None and final_status == "inconclusive":
                reference_r = None
            bars_observed = outcome.get("barsObserved")
            if (
                isinstance(bars_observed, int)
                and bars_observed > 0
                and end + bars_observed < len(series)
                and final_status not in {"in_progress"}
            ):
                resolved_date = _bar_date(series[end + bars_observed])
            elif final_status == "in_progress":
                resolved_date = None
        regime = "undeclared"
        if regime_classifier is not None:
            try:
                classified = regime_classifier(window)
            except Exception:  # noqa: BLE001 - clasificador externo best-effort
                classified = None
            if classified:
                regime = str(classified)
        records.append(
            {
                "cardId": f"{asset}:{as_of.isoformat()}",
                "asset": asset,
                "asOfBarDate": as_of.isoformat(),
                "publishIndex": end,
                "publicationStatus": publication_status,
                "finalStatus": final_status,
                "status": final_status,
                "direction": card.get("direction"),
                "regime": regime,
                "resolvedBarDate": None if resolved_date is None else resolved_date.isoformat(),
                "referenceExpectancyR": reference_r,
                "engineVersion": card.get("engineVersion"),
                "indicatorPack": card.get("indicatorPack"),
            }
        )
    return records


def _records_for_slice(
    corpus: dict[str, Any],
    config: dict[str, Any],
    *,
    start_date: date,
    end_date: date,
    assets: list[str] | None = None,
    timeframe: str = "1d",
    regime_classifier: RegimeClassifier | None = None,
    session_provider: SessionProvider | None = None,
    card_cache: dict[tuple[str, int, str], dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for asset in assets or _asset_ids(corpus):
        bars = _bars_from_corpus(corpus, asset, end_date=end_date)
        records.extend(
            _replay_records(
                bars,
                config=config,
                asset=asset,
                start_date=start_date,
                end_date=end_date,
                timeframe=timeframe,
                regime_classifier=regime_classifier,
                session_provider=session_provider,
                card_cache=card_cache,
            )
        )
    records.sort(key=lambda item: (item["asset"], item["asOfBarDate"], item["cardId"]))
    return records


def _compare_common(
    common: dict[str, Any],
    reasons: list[str],
) -> None:
    base = common["baseline"]
    cand = common["candidate"]
    if base["closedOperable"] == 0:
        return
    if cand["closedOperable"] == 0:
        reasons.append("El candidato no conserva fichas comunes medibles.")
        return
    if cand["hitRate"] is None or base["hitRate"] is None or cand["hitRate"] < base["hitRate"]:
        reasons.append("En fichas comunes la veracidad empeora.")
    if (
        cand["referenceExpectancyR"] is None
        or base["referenceExpectancyR"] is None
        or cand["referenceExpectancyR"] < base["referenceExpectancyR"]
    ):
        reasons.append("En fichas comunes la expectancy de referencia empeora.")


def _core_reasons(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    *,
    prefix: str = "",
) -> list[str]:
    reasons: list[str] = []
    if baseline["closedOperable"] < MIN_CLOSED_OPERABLE:
        reasons.append(f"{prefix}Muestra insuficiente en línea base: closedOperable < 20.")
    if candidate["closedOperable"] < MIN_CLOSED_OPERABLE:
        reasons.append(f"{prefix}Muestra insuficiente en candidato: closedOperable < 20.")
    if (
        baseline["hitRate"] is None
        or candidate["hitRate"] is None
        or candidate["hitRate"] < baseline["hitRate"]
    ):
        reasons.append(f"{prefix}La veracidad empeora o no se puede medir.")
    if (
        baseline["referenceExpectancyR"] is None
        or candidate["referenceExpectancyR"] is None
        or candidate["referenceExpectancyR"] < baseline["referenceExpectancyR"]
    ):
        reasons.append(f"{prefix}La expectancy de referencia empeora o no se puede medir.")
    if (
        candidate["hitRate"] is not None
        and baseline["hitRate"] is not None
        and candidate["referenceExpectancyR"] is not None
        and baseline["referenceExpectancyR"] is not None
        and candidate["hitRate"] == baseline["hitRate"]
        and candidate["referenceExpectancyR"] == baseline["referenceExpectancyR"]
    ):
        reasons.append(f"{prefix}El candidato no mejora veracidad ni expectancy de referencia.")
    base_cov = baseline["coverage"]
    cand_cov = candidate["coverage"]
    if (
        base_cov["operableRate"] is not None
        and cand_cov["operableRate"] is not None
        and cand_cov["operableRate"] < base_cov["operableRate"] - COVERAGE_TOLERANCE
    ):
        reasons.append(f"{prefix}La cobertura operable empeora materialmente (abstención artificial).")
    if (
        base_cov["nonConclusiveRate"] is not None
        and cand_cov["nonConclusiveRate"] is not None
        and cand_cov["nonConclusiveRate"] > base_cov["nonConclusiveRate"] + NON_CONCLUSIVE_TOLERANCE
    ):
        reasons.append(f"{prefix}La tasa de no concluyentes empeora materialmente.")
    cand_trim = candidate.get("referenceExpectancyWithoutBestTradeR")
    base_trim = baseline.get("referenceExpectancyWithoutBestTradeR")
    if (
        baseline["referenceExpectancyR"] is not None
        and candidate["referenceExpectancyR"] is not None
        and candidate["referenceExpectancyR"] > baseline["referenceExpectancyR"]
        and base_trim is not None
        and cand_trim is not None
        and cand_trim < base_trim
    ):
        reasons.append(f"{prefix}La mejora depende de un episodio extremo.")
    return reasons


def _asset_reasons(
    baseline_by_asset: dict[str, dict[str, Any]],
    candidate_by_asset: dict[str, dict[str, Any]],
    *,
    prefix: str = "",
) -> tuple[list[str], dict[str, Any]]:
    reasons: list[str] = []
    evaluated_assets: list[str] = []
    improved_assets: list[str] = []
    for asset in sorted(set(baseline_by_asset) | set(candidate_by_asset)):
        base = baseline_by_asset.get(asset)
        cand = candidate_by_asset.get(asset)
        if base is None or cand is None:
            continue
        if base["closedOperable"] < MIN_ASSET_CLOSED or cand["closedOperable"] < MIN_ASSET_CLOSED:
            continue
        evaluated_assets.append(asset)
        local = _core_reasons(base, cand, prefix=prefix)
        # En el activo no se exige el mínimo global de 20 si ya pasó el mínimo por activo.
        local = [
            reason
            for reason in local
            if "Muestra insuficiente en línea base" not in reason
            and "Muestra insuficiente en candidato" not in reason
        ]
        if local:
            reasons.append(f"{prefix}El activo {asset} no sostiene la mejora: {' '.join(local)}")
        if (
            base["hitRate"] is not None
            and cand["hitRate"] is not None
            and base["referenceExpectancyR"] is not None
            and cand["referenceExpectancyR"] is not None
            and (
                cand["hitRate"] > base["hitRate"]
                or cand["referenceExpectancyR"] > base["referenceExpectancyR"]
            )
        ):
            improved_assets.append(asset)
    if len(evaluated_assets) < MIN_ASSETS_FOR_GLOBAL:
        reasons.append(
            f"{prefix}La robustez exige al menos dos activos con muestra suficiente."
        )
    if len(evaluated_assets) >= 2 and not improved_assets:
        reasons.append(f"{prefix}Ningún activo con muestra muestra mejora verificable.")
    return reasons, {
        "evaluatedAssets": evaluated_assets,
        "improvedAssets": improved_assets,
        "requiredAssets": MIN_ASSETS_FOR_GLOBAL,
    }


def _bucket_reasons(
    baseline_buckets: dict[str, dict[str, Any]],
    candidate_buckets: dict[str, dict[str, Any]],
    *,
    key_name: str,
    prefix: str = "",
) -> list[str]:
    reasons: list[str] = []
    for key in sorted(set(baseline_buckets) | set(candidate_buckets)):
        base = baseline_buckets.get(key)
        cand = candidate_buckets.get(key)
        if base is None or cand is None:
            continue
        if base["closedOperable"] < MIN_BUCKET_CLOSED or cand["closedOperable"] < MIN_BUCKET_CLOSED:
            continue
        if (
            base["hitRate"] is not None
            and cand["hitRate"] is not None
            and cand["hitRate"] < base["hitRate"]
        ):
            reasons.append(f"{prefix}Sobreajuste por {key_name}={key}: la veracidad empeora.")
        if (
            base["referenceExpectancyR"] is not None
            and cand["referenceExpectancyR"] is not None
            and cand["referenceExpectancyR"] < base["referenceExpectancyR"]
        ):
            reasons.append(
                f"{prefix}Sobreajuste por {key_name}={key}: la expectancy empeora."
            )
    return reasons


def _multiple_testing_block(
    baseline_records: list[dict[str, Any]],
    candidate_records: list[dict[str, Any]],
    *,
    declared_candidates: int,
) -> dict[str, Any]:
    base_summary = _summary_from_records(baseline_records)
    cand_summary = _summary_from_records(candidate_records)
    alpha_adj = adjusted_alpha(declared_candidates)
    p_prop = two_proportion_p_value(
        int(cand_summary["targetHit"]),
        int(cand_summary["closedOperable"]),
        int(base_summary["targetHit"]),
        int(base_summary["closedOperable"]),
    )
    p_exp = welch_p_value(
        list(cand_summary["_rValues"]),
        list(base_summary["_rValues"]),
    )
    return {
        "method": "bonferroni",
        "alpha": ALPHA,
        "declaredCandidates": int(declared_candidates),
        "adjustedAlpha": round(alpha_adj, 6),
        "pValueHitRate": round(p_prop, 6),
        "pValueExpectancy": round(p_exp, 6),
        "significant": min(p_prop, p_exp) <= alpha_adj,
    }


def _hypothesis_payload(hypothesis: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in hypothesis.items()
        if key not in {"preregistrationHash", "hypothesisId"}
    }


def hypothesis_preregistration_hash(hypothesis: dict[str, Any]) -> str:
    return _sha256(_hypothesis_payload(hypothesis))


def _pick_candidate_configs(
    diagnosis: dict[str, Any],
    *,
    max_candidates_per_family: int,
) -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    families = diagnosis.get("byFamily") or {}
    allowed_groups = set(PARAMETER_REGISTRY["parameters"]["familyWeights"]["groups"])
    for family in sorted(families):
        if len(specs) >= max_candidates_per_family * 4:
            break
        for alignment in ("alignedWithDirection", "againstDirection"):
            bucket = (families[family] or {}).get(alignment) or {}
            technical = bucket.get("technical") or {}
            closed = int(technical.get("closedOperable") or 0)
            if closed < MIN_ASSET_CLOSED:
                continue
            hit_rate = technical.get("hitRate")
            if hit_rate is None or float(hit_rate) >= 0.5:
                continue
            config = dict(BASELINE_CONFIG)
            axis = "thresholds"
            if family in allowed_groups:
                config["familyWeights"] = {family: 1.5}
                axis = "family_weights"
            else:
                config["thresholds"] = [65.0, 35.0]
            specs.append(
                {
                    "family": axis,
                    "observedPattern": {
                        "scope": f"family:{family}/{alignment}",
                        "metric": "hitRate",
                        "observed": float(hit_rate),
                        "closedOperable": closed,
                        "episodes": int((bucket.get("overlap") or {}).get("nonOverlappingEpisodes") or 0),
                    },
                    "proposedChange": normalize_experiment_config(config),
                    "expectedEffect": (
                        "Reducir el peso del patrón débil y elevar la veracidad fuera de muestra."
                    ),
                    "falsificationCriterion": (
                        "Se refuta si no mejora veracidad y expectancy, si depende de un "
                        "activo/régimen/pliegue o si el hold-out sellado no confirma."
                    ),
                }
            )
    # Patrones de régimen/dirección y respaldo global.
    by_regime = diagnosis.get("byRegime") or {}
    weak_regime = None
    for regime in sorted(by_regime):
        technical = (by_regime[regime] or {}).get("technical") or {}
        if int(technical.get("closedOperable") or 0) >= MIN_BUCKET_CLOSED:
            hit_rate = technical.get("hitRate")
            if hit_rate is not None and float(hit_rate) < 0.5:
                weak_regime = (regime, float(hit_rate), int(technical.get("closedOperable") or 0))
                break
    threshold_family_count = sum(1 for item in specs if item["family"] == "thresholds")
    threshold_candidates = [config for config in (
        {**BASELINE_CONFIG, "thresholds": [65.0, 35.0]},
        {**BASELINE_CONFIG, "thresholds": [55.0, 45.0]},
        {**BASELINE_CONFIG, "thresholds": [70.0, 30.0]},
    )]
    for config in threshold_candidates[: max(0, max_candidates_per_family - threshold_family_count)]:
        if weak_regime is not None:
            pattern = {
                "scope": f"regime:{weak_regime[0]}",
                "metric": "hitRate",
                "observed": weak_regime[1],
                "closedOperable": weak_regime[2],
                "episodes": 0,
            }
            expected = "Reducir señales en régimen débil sin perder cobertura material."
        else:
            technical = diagnosis.get("technical") or {}
            pattern = {
                "scope": "global",
                "metric": "hitRate",
                "observed": technical.get("hitRate"),
                "closedOperable": int(technical.get("closedOperable") or 0),
                "episodes": int((diagnosis.get("overlap") or {}).get("nonOverlappingEpisodes") or 0),
            }
            expected = "Mejorar la veracidad técnica fuera de muestra sin subir no concluyentes."
        normalized = normalize_experiment_config(config)
        if any(item["proposedChange"] == normalized for item in specs):
            continue
        specs.append(
            {
                "family": "thresholds",
                "observedPattern": pattern,
                "proposedChange": normalized,
                "expectedEffect": expected,
                "falsificationCriterion": (
                    "Se refuta si no supera línea base en veracidad y expectancy con "
                    "muestra suficiente, control de comparaciones múltiples y hold-out."
                ),
            }
        )
    # Si ya hay hipótesis de familias concretas, añade un candidato de pack/periodo
    # para no sesgar el catálogo solo a umbrales.
    if any(item["family"] != "thresholds" for item in specs):
        extra = normalize_experiment_config(
            {**BASELINE_CONFIG, "packVersion": "analysis_pack_v3"}
        )
        if not any(item["proposedChange"] == extra for item in specs):
            specs.append(
                {
                    "family": "pack_v3",
                    "observedPattern": {
                        "scope": "global_contract",
                        "metric": "hitRate",
                        "observed": (diagnosis.get("technical") or {}).get("hitRate"),
                        "closedOperable": int(
                            (diagnosis.get("technical") or {}).get("closedOperable") or 0
                        ),
                        "episodes": int(
                            (diagnosis.get("overlap") or {}).get("nonOverlappingEpisodes") or 0
                        ),
                    },
                    "proposedChange": extra,
                    "expectedEffect": (
                        "Probar la convención RSI v3 en serie plana como candidato de pack."
                    ),
                    "falsificationCriterion": (
                        "Se refuta si la mejora de pack v3 no generaliza en activos, "
                        "pliegues y hold-out."
                    ),
                }
            )

    # Limitar candidatos por familia de parámetros.
    counts: Counter[str] = Counter()
    limited: list[dict[str, Any]] = []
    for spec in specs:
        family = spec["family"]
        if counts[family] >= max_candidates_per_family:
            continue
        counts[family] += 1
        limited.append(spec)
    return limited


def generate_hypotheses(
    diagnosis: dict[str, Any],
    corpus: dict[str, Any] | None = None,
    *,
    max_candidates_per_family: int = 3,
) -> dict[str, Any]:
    """Motor determinista: solo lee diagnóstico 059.1 y metadatos del corpus."""
    technical = diagnosis.get("technical") or {}
    overlap = diagnosis.get("overlap") or {}
    closed_operable = int(technical.get("closedOperable") or 0)
    episodes = int(overlap.get("nonOverlappingEpisodes") or 0)
    corpus = corpus or {}
    corpus_kind = str(corpus.get("corpusKind") or "replay")
    corpus_id = corpus.get("corpusId")
    corpus_hash = corpus.get("artifactHash")
    development = (corpus.get("slices") or {}).get("development") or {}
    holdout = (corpus.get("slices") or {}).get("holdout") or {}
    sample = {
        "rawN": int(diagnosis.get("n") or 0),
        "episodes": episodes,
        "closedOperable": closed_operable,
        "corpusKind": corpus_kind,
        "corpusId": corpus_id,
        "corpusArtifactHash": corpus_hash,
    }
    base_reasons: list[str] = []
    if closed_operable < MIN_CLOSED_OPERABLE:
        base_reasons.append(
            f"Muestra insuficiente: closedOperable={closed_operable} < {MIN_CLOSED_OPERABLE}."
        )
    if episodes < MIN_EPISODES_FOR_HYPOTHESIS:
        base_reasons.append(
            f"Episodios no solapados insuficientes: {episodes} < {MIN_EPISODES_FOR_HYPOTHESIS}."
        )
    if base_reasons:
        return {
            "hypothesisVersion": HYPOTHESIS_VERSION,
            "status": "sin_hipotesis",
            "reasons": base_reasons,
            "sample": sample,
            "hypotheses": [],
        }
    specs = _pick_candidate_configs(
        diagnosis,
        max_candidates_per_family=max_candidates_per_family,
    )
    if not specs:
        return {
            "hypothesisVersion": HYPOTHESIS_VERSION,
            "status": "sin_hipotesis",
            "reasons": ["No hay patrón de error con muestra suficiente."],
            "sample": sample,
            "hypotheses": [],
        }
    family_sizes = Counter(spec["family"] for spec in specs)
    scope = {
        "assets": list((corpus.get("construction") or {}).get("assets") or []),
        "regimes": sorted((diagnosis.get("byRegime") or {}).keys()),
        "directions": sorted((diagnosis.get("byDirection") or {}).keys()),
        "families": sorted((diagnosis.get("byFamily") or {}).keys()),
    }
    hypotheses: list[dict[str, Any]] = []
    for _index, spec in enumerate(specs, start=1):
        family_size = int(family_sizes[spec["family"]])
        hypothesis: dict[str, Any] = {
            "hypothesisVersion": HYPOTHESIS_VERSION,
            "hypothesisId": None,
            "family": spec["family"],
            "observedPattern": spec["observedPattern"],
            "scope": scope,
            "sample": sample,
            "proposedChange": spec["proposedChange"],
            "proposedChangeHash": experiment_config_hash(spec["proposedChange"]),
            "expectedEffect": spec["expectedEffect"],
            "falsificationCriterion": spec["falsificationCriterion"],
            "protocol": {
                "protocolVersion": "adr059_2_protocol_v1",
                "corpusKind": corpus_kind,
                "corpusId": corpus_id,
                "corpusArtifactHash": corpus_hash,
                "developmentSlice": development,
                "holdoutSealed": bool(holdout.get("sealed")),
                "holdoutStartDate": holdout.get("startDate"),
                "holdoutEndDate": holdout.get("endDate"),
                "holdoutSealHash": holdout.get("sealHash"),
                "horizonBars": WINDOW_BARS,
                "embargoBars": int((corpus.get("construction") or {}).get("embargoBars") or EMBARGO_BARS),
                "primaryMetrics": ["hitRate", "referenceExpectancyR"],
                "secondaryMetrics": [
                    "coverage.operableRate",
                    "coverage.nonConclusiveRate",
                    "nonOverlappingEpisodes",
                ],
                "multipleComparisons": {
                    "method": "bonferroni",
                    "family": spec["family"],
                    "declaredCandidates": family_size,
                    "alpha": ALPHA,
                    "adjustedAlpha": round(adjusted_alpha(family_size), 6),
                },
                "minClosedOperable": MIN_CLOSED_OPERABLE,
                "minAssets": MIN_ASSETS_FOR_GLOBAL,
                "preregisteredBeforeEvaluation": True,
                "usedHoldoutForDesign": False,
            },
        }
        digest = hypothesis_preregistration_hash(hypothesis)
        hypothesis["preregistrationHash"] = digest
        hypothesis["hypothesisId"] = f"hyp-{digest[:16]}"
        hypotheses.append(hypothesis)
    return {
        "hypothesisVersion": HYPOTHESIS_VERSION,
        "status": "hypotheses_generated",
        "sample": sample,
        "declaredCandidates": len(hypotheses),
        "declaredByFamily": dict(sorted(family_sizes.items())),
        "hypotheses": hypotheses,
    }


def materialize_replay_feed(
    corpus: dict[str, Any],
    *,
    config: dict[str, Any] | None = None,
    end_date: date | None = None,
    timeframe: str = "1d",
    regime_classifier: RegimeClassifier | None = None,
    session_provider: SessionProvider | None = None,
) -> list[dict[str, Any]]:
    """Genera snapshots tipo ledger para el corpus replay sin escribir el ledger vivo.

    Usa el mismo constructor de fichas y el mismo resolutor de desenlaces que
    ADR-058. El resultado se queda en memoria/tablas de investigación; nunca se
    mezcla con ``analysis_outcome_feed``.
    """
    development = (corpus.get("slices") or {}).get("development") or {}
    cutoff = end_date or date.fromisoformat(str(development.get("endDate"))[:10])
    normalized = normalize_experiment_config(
        config or corpus.get("baselineProfile") or BASELINE_CONFIG
    )
    rows: list[dict[str, Any]] = []
    for asset in _asset_ids(corpus):
        bars = _bars_from_corpus(corpus, asset, end_date=cutoff)
        if len(bars) < MIN_BARS:
            continue
        for end in range(MIN_BARS - 1, len(bars)):
            window = bars[: end + 1]
            as_of = _bar_date(window[-1])
            card = build_experimental_card(window, normalized)
            publication_status = card.get("status") or "unmeasured"
            subsequent = bars[end + 1 : end + 1 + WINDOW_BARS]
            outcome: dict[str, Any] | None = None
            final_status = publication_status
            if publication_status == "in_progress":
                session_dates: set[date] | None = None
                venue: str | None = None
                fallback: str | None = None
                if subsequent and session_provider is not None:
                    provided = session_provider(as_of, _bar_date(subsequent[-1]))
                    if isinstance(provided, tuple) and len(provided) == 3:
                        sessions, venue, fallback = provided
                        session_dates = None if sessions is None else set(sessions)
                    elif provided is not None:
                        session_dates = set(provided)
                outcome = resolve_analysis_outcome(
                    direction=card.get("direction"),
                    invalidation=(card.get("invalidation") or {}).get("price"),
                    target1=(card.get("target1") or {}).get("price"),
                    target2=None
                    if card.get("target2") is None
                    else (card.get("target2") or {}).get("price"),
                    subsequent_bars=subsequent,
                    entry=card.get("referenceClose"),
                    engine_version=str(
                        card.get("engineVersion") or "analysis_experiment_engine_v1"
                    ),
                    as_of_bar_date=as_of,
                    session_dates=session_dates,
                    timeframe=timeframe,
                    calendar_venue=venue,
                    calendar_fallback_reason=fallback,
                )
                final_status = str(outcome.get("status") or "in_progress")
            regime = None
            if regime_classifier is not None:
                try:
                    regime = regime_classifier(window)
                except Exception:  # noqa: BLE001 - clasificador externo best-effort
                    regime = None
            subsequent_dates = [_bar_date(bar) for bar in bars[end + 1 :]]
            snapshot = build_feed_snapshot(
                card_id=f"replay:{asset}:{as_of.isoformat()}",
                instrument_id=asset,
                timeframe=timeframe,
                as_of_bar_date=as_of,
                engine_version=str(card.get("engineVersion") or "analysis_experiment_engine_v1"),
                publication=card,
                status=final_status,
                outcome=outcome,
                published_at=None,
                subsequent_bar_dates=subsequent_dates,
                regime=regime,
                regime_math_version="replay_metadata_v1" if regime else None,
                regime_gap=None if regime else "Régimen no clasificado en replay.",
                publish_index=end,
            )
            snapshot["corpusKind"] = "replay"
            snapshot["corpusId"] = corpus.get("corpusId")
            rows.append(snapshot)
    rows.sort(key=lambda item: (str(item["instrumentId"]), str(item["asOfBarDate"]), str(item["cardId"])))
    return rows


def build_replay_diagnosis(
    corpus: dict[str, Any],
    *,
    diagnosis_as_of: date | str | None = None,
    config: dict[str, Any] | None = None,
    timeframe: str = "1d",
    regime_classifier: RegimeClassifier | None = None,
    session_provider: SessionProvider | None = None,
) -> dict[str, Any]:
    """Diagnóstico 059.1 del tramo de desarrollo de un corpus replay."""
    development = (corpus.get("slices") or {}).get("development") or {}
    default_as_of = date.fromisoformat(str(development.get("endDate"))[:10])
    cutoff = (
        default_as_of
        if diagnosis_as_of is None
        else date.fromisoformat(str(diagnosis_as_of)[:10])
    )
    rows = materialize_replay_feed(
        corpus,
        config=config,
        end_date=cutoff,
        timeframe=timeframe,
        regime_classifier=regime_classifier,
        session_provider=session_provider,
    )
    diagnosis = diagnose_feed(rows, diagnosis_as_of=cutoff)
    diagnosis["corpusKind"] = "replay"
    diagnosis["corpusId"] = corpus.get("corpusId")
    diagnosis["corpusArtifactHash"] = corpus.get("artifactHash")
    diagnosis["feedCoverage"] = {
        "feedRows": len(rows),
        "rawN": diagnosis["n"],
        "nonOverlappingEpisodes": diagnosis["overlap"]["nonOverlappingEpisodes"],
        "isolatedFromLiveLedger": True,
    }
    diagnosis["replayCountsSeparate"] = True
    diagnosis["artifactHash"] = diagnosis_artifact_hash(diagnosis)
    return diagnosis


def _prepare_experiment(
    corpus: dict[str, Any],
    hypothesis: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    if not hypothesis:
        raise ValueError("Hipótesis obligatoria.")
    if hypothesis_preregistration_hash(hypothesis) != hypothesis.get("preregistrationHash"):
        raise ValueError("El hash de pre-registro de la hipótesis no es íntegro.")
    protocol = hypothesis.get("protocol") or {}
    if corpus.get("corpusKind") != "replay":
        raise ValueError("El experimento ADR-059.2 exige corpus replay aislado.")
    if protocol.get("corpusArtifactHash") != corpus.get("artifactHash"):
        raise ValueError("La hipótesis no corresponde al corpus pre-registrado.")
    baseline = normalize_experiment_config(corpus.get("baselineProfile") or BASELINE_CONFIG)
    candidate = normalize_experiment_config(hypothesis.get("proposedChange") or {})
    if experiment_config_hash(candidate) != hypothesis.get("proposedChangeHash"):
        raise ValueError("La configuración candidata no coincide con su hash pre-registrado.")
    return hypothesis, protocol, baseline, candidate


def evaluate_development(
    corpus: dict[str, Any],
    hypothesis: dict[str, Any],
    *,
    timeframe: str = "1d",
    regime_classifier: RegimeClassifier | None = None,
    session_provider: SessionProvider | None = None,
) -> dict[str, Any]:
    """Evalúa desarrollo y walk-forward. No lee el hold-out."""
    hypothesis, protocol, baseline_config, candidate_config = _prepare_experiment(
        corpus, hypothesis
    )
    slices = corpus.get("slices") or {}
    development = slices.get("development") or {}
    if not development.get("startDate") or not development.get("endDate"):
        raise ValueError("El corpus no declara tramo de desarrollo.")
    start_date = date.fromisoformat(str(development["startDate"])[:10])
    end_date = date.fromisoformat(str(development["endDate"])[:10])
    cache: dict[tuple[str, int, str], dict[str, Any]] = {}
    base_records = _records_for_slice(
        corpus,
        baseline_config,
        start_date=start_date,
        end_date=end_date,
        timeframe=timeframe,
        regime_classifier=regime_classifier,
        session_provider=session_provider,
        card_cache=cache,
    )
    cand_records = _records_for_slice(
        corpus,
        candidate_config,
        start_date=start_date,
        end_date=end_date,
        timeframe=timeframe,
        regime_classifier=regime_classifier,
        session_provider=session_provider,
        card_cache=cache,
    )
    base_summary = _summary_from_records(base_records)
    cand_summary = _summary_from_records(cand_records)
    reasons: list[str] = []
    reasons.extend(_core_reasons(base_summary, cand_summary))
    common = _common_summaries(base_records, cand_records)
    _compare_common(common, reasons)

    base_by_asset = {
        key: _summary_from_records(
            [record for record in base_records if record["asset"] == key]
        )
        for key in sorted({record["asset"] for record in base_records})
    }
    cand_by_asset = {
        key: _summary_from_records(
            [record for record in cand_records if record["asset"] == key]
        )
        for key in sorted({record["asset"] for record in cand_records})
    }
    asset_reasons, asset_gate = _asset_reasons(base_by_asset, cand_by_asset)
    reasons.extend(asset_reasons)
    reasons.extend(
        _bucket_reasons(
            _group_summaries(base_records, "regime"),
            _group_summaries(cand_records, "regime"),
            key_name="régimen",
        )
    )
    reasons.extend(
        _bucket_reasons(
            _group_summaries(base_records, "direction"),
            _group_summaries(cand_records, "direction"),
            key_name="dirección",
        )
    )

    fold_results: list[dict[str, Any]] = []
    strict_folds = 0
    measured_folds = 0
    fold_reasons: list[str] = []
    for fold in slices.get("walkForward") or []:
        fold_start = date.fromisoformat(str(fold["startDate"])[:10])
        fold_end = date.fromisoformat(str(fold["endDate"])[:10])
        f_base_records = _records_for_slice(
            corpus,
            baseline_config,
            start_date=fold_start,
            end_date=fold_end,
            timeframe=timeframe,
            regime_classifier=regime_classifier,
            session_provider=session_provider,
            card_cache=cache,
        )
        f_cand_records = _records_for_slice(
            corpus,
            candidate_config,
            start_date=fold_start,
            end_date=fold_end,
            timeframe=timeframe,
            regime_classifier=regime_classifier,
            session_provider=session_provider,
            card_cache=cache,
        )
        f_base = _summary_from_records(f_base_records)
        f_cand = _summary_from_records(f_cand_records)
        measured = (
            f_base["closedOperable"] >= MIN_FOLD_CLOSED
            and f_cand["closedOperable"] >= MIN_FOLD_CLOSED
        )
        worse = False
        strict = False
        if measured:
            measured_folds += 1
            if (
                f_cand["hitRate"] is None
                or f_base["hitRate"] is None
                or f_cand["hitRate"] < f_base["hitRate"]
                or f_cand["referenceExpectancyR"] is None
                or f_base["referenceExpectancyR"] is None
                or f_cand["referenceExpectancyR"] < f_base["referenceExpectancyR"]
            ):
                worse = True
            if (
                f_base["hitRate"] is not None
                and f_cand["hitRate"] is not None
                and f_cand["referenceExpectancyR"] is not None
                and f_base["referenceExpectancyR"] is not None
                and (
                    f_cand["hitRate"] > f_base["hitRate"]
                    or f_cand["referenceExpectancyR"] > f_base["referenceExpectancyR"]
                )
            ):
                strict = True
                strict_folds += 1
        if worse:
            fold_reasons.append(
                f"El pliegue walk-forward {fold.get('fold')} empeora frente a la línea base."
            )
        fold_results.append(
            {
                "fold": fold.get("fold"),
                "startDate": fold.get("startDate"),
                "endDate": fold.get("endDate"),
                "measured": measured,
                "baseline": _public_summary(f_base),
                "candidate": _public_summary(f_cand),
                "strictImprovement": strict,
            }
        )
    if measured_folds < 2:
        fold_reasons.append(
            "El walk-forward exige al menos dos pliegues con muestra suficiente."
        )
    if measured_folds >= 2 and strict_folds < 2:
        fold_reasons.append(
            "La mejora no se sostiene con mejora estricta en al menos dos pliegues."
        )
    reasons.extend(fold_reasons)

    declared = int(
        ((protocol.get("multipleComparisons") or {}).get("declaredCandidates")) or 1
    )
    testing = _multiple_testing_block(
        base_records,
        cand_records,
        declared_candidates=declared,
    )
    if not testing["significant"]:
        reasons.append(
            "Mejora no significativa tras control de comparaciones múltiples "
            f"(alpha ajustado={testing['adjustedAlpha']})."
        )
    reasons = list(dict.fromkeys(reasons))
    passed = not reasons
    result: dict[str, Any] = {
        "experimentVersion": EXPERIMENT_VERSION,
        "stage": "development",
        "status": "ready_for_holdout" if passed else "rejected_by_development_gate",
        "corpusKind": "replay",
        "corpusId": corpus.get("corpusId"),
        "corpusArtifactHash": corpus.get("artifactHash"),
        "hypothesisId": hypothesis.get("hypothesisId"),
        "hypothesisFamily": hypothesis.get("family"),
        "preregistrationHash": hypothesis.get("preregistrationHash"),
        "protocolHash": _sha256(protocol),
        "baselineConfig": baseline_config,
        "candidateConfig": candidate_config,
        "baselineConfigHash": experiment_config_hash(baseline_config),
        "candidateConfigHash": experiment_config_hash(candidate_config),
        "baseline": _public_summary(base_summary),
        "candidate": _public_summary(cand_summary),
        "commonCards": common,
        "byAsset": {
            "baseline": {key: _public_summary(value) for key, value in base_by_asset.items()},
            "candidate": {key: _public_summary(value) for key, value in cand_by_asset.items()},
        },
        "byRegime": {
            "baseline": _group_summaries(base_records, "regime"),
            "candidate": _group_summaries(cand_records, "regime"),
        },
        "byDirection": {
            "baseline": _group_summaries(base_records, "direction"),
            "candidate": _group_summaries(cand_records, "direction"),
        },
        "walkForward": {
            "folds": fold_results,
            "measuredFolds": measured_folds,
            "strictImprovedFolds": strict_folds,
            "requiredMeasuredFolds": 2,
            "purgeAndEmbargoApplied": True,
        },
        "multipleComparisons": testing,
        "assetGate": asset_gate,
        "gates": {
            "sample": not any("Muestra insuficiente" in reason for reason in reasons),
            "technicalHitRate": not any("veracidad" in reason for reason in reasons),
            "referenceExpectancy": not any("expectancy" in reason for reason in reasons),
            "coverageNotWorse": not any("cobertura" in reason for reason in reasons),
            "nonConclusiveNotWorse": not any("no concluyentes" in reason for reason in reasons),
            "commonCards": not any("fichas comunes" in reason for reason in reasons),
            "noExtremeEpisode": not any("episodio extremo" in reason for reason in reasons),
            "assetsRobust": not any("activo" in reason.lower() for reason in reasons),
            "foldRobust": not fold_reasons,
            "regimeRobust": not any("régimen" in reason.lower() for reason in reasons),
            "directionRobust": not any("dirección" in reason.lower() for reason in reasons),
            "multipleComparisons": bool(testing["significant"]),
        },
        "reasons": reasons,
        "usedHoldout": False,
        "holdoutAccessed": False,
        "waitingForAck": False,
        "integratesAutomatically": False,
        "activationAllowed": False,
    }
    result["artifactHash"] = experiment_artifact_hash(result)
    return result


def evaluate_holdout(
    corpus: dict[str, Any],
    hypothesis: dict[str, Any],
    *,
    access_token: str,
    timeframe: str = "1d",
    regime_classifier: RegimeClassifier | None = None,
    session_provider: SessionProvider | None = None,
) -> dict[str, Any]:
    """Abre el hold-out sellado con el token de acceso autorizado y lo evalúa una vez."""
    hypothesis, protocol, baseline_config, candidate_config = _prepare_experiment(
        corpus, hypothesis
    )
    holdout = seal_holdout(corpus)
    if not str(access_token or "") or str(access_token) != str(holdout.get("sealHash")):
        raise ValueError("Acceso a hold-out denegado: token de sello inválido.")
    for asset_name in ("startDate", "endDate"):
        if hypothesis["protocol"].get(f"holdout{asset_name[0].upper()}{asset_name[1:]}") not in (
            None,
            holdout.get(asset_name),
        ):
            raise ValueError("El hold-out cambió respecto al pre-registro de la hipótesis.")
    start_date = date.fromisoformat(str(holdout["startDate"])[:10])
    end_date = date.fromisoformat(str(holdout["endDate"])[:10])
    cache: dict[tuple[str, int, str], dict[str, Any]] = {}
    base_records = _records_for_slice(
        corpus,
        baseline_config,
        start_date=start_date,
        end_date=end_date,
        timeframe=timeframe,
        regime_classifier=regime_classifier,
        session_provider=session_provider,
        card_cache=cache,
    )
    cand_records = _records_for_slice(
        corpus,
        candidate_config,
        start_date=start_date,
        end_date=end_date,
        timeframe=timeframe,
        regime_classifier=regime_classifier,
        session_provider=session_provider,
        card_cache=cache,
    )
    base_summary = _summary_from_records(base_records)
    cand_summary = _summary_from_records(cand_records)
    reasons: list[str] = []
    reasons.extend(_core_reasons(base_summary, cand_summary, prefix="Hold-out: "))
    common = _common_summaries(base_records, cand_records)
    common_reasons: list[str] = []
    _compare_common(common, common_reasons)
    reasons.extend(f"Hold-out: {reason}" for reason in common_reasons)
    base_by_asset = {
        key: _summary_from_records(
            [record for record in base_records if record["asset"] == key]
        )
        for key in sorted({record["asset"] for record in base_records})
    }
    cand_by_asset = {
        key: _summary_from_records(
            [record for record in cand_records if record["asset"] == key]
        )
        for key in sorted({record["asset"] for record in cand_records})
    }
    asset_reasons, asset_gate = _asset_reasons(
        base_by_asset,
        cand_by_asset,
        prefix="Hold-out: ",
    )
    reasons.extend(asset_reasons)
    reasons.extend(
        _bucket_reasons(
            _group_summaries(base_records, "regime"),
            _group_summaries(cand_records, "regime"),
            key_name="régimen",
            prefix="Hold-out: ",
        )
    )
    reasons.extend(
        _bucket_reasons(
            _group_summaries(base_records, "direction"),
            _group_summaries(cand_records, "direction"),
            key_name="dirección",
            prefix="Hold-out: ",
        )
    )
    declared = int(
        ((protocol.get("multipleComparisons") or {}).get("declaredCandidates")) or 1
    )
    testing = _multiple_testing_block(
        base_records,
        cand_records,
        declared_candidates=declared,
    )
    if not testing["significant"]:
        reasons.append(
            "Hold-out: mejora no significativa tras control de comparaciones múltiples "
            f"(alpha ajustado={testing['adjustedAlpha']})."
        )
    reasons = list(dict.fromkeys(reasons))
    passed = not reasons
    sample_insufficient = any("Muestra insuficiente" in reason for reason in reasons)
    result: dict[str, Any] = {
        "experimentVersion": EXPERIMENT_VERSION,
        "stage": "holdout",
        "status": "validated_awaiting_ack" if passed else "rejected_by_holdout_gate",
        "corpusKind": "replay",
        "corpusId": corpus.get("corpusId"),
        "corpusArtifactHash": corpus.get("artifactHash"),
        "hypothesisId": hypothesis.get("hypothesisId"),
        "preregistrationHash": hypothesis.get("preregistrationHash"),
        "baselineConfig": baseline_config,
        "candidateConfig": candidate_config,
        "holdout": {
            "startDate": holdout.get("startDate"),
            "endDate": holdout.get("endDate"),
            "sealHash": holdout.get("sealHash"),
            "protocol": holdout.get("protocol"),
            "singleAccess": True,
            "embargoBars": holdout.get("embargoBars"),
            "evaluatedOnce": True,
        },
        "baseline": _public_summary(base_summary),
        "candidate": _public_summary(cand_summary),
        "commonCards": common,
        "byAsset": {
            "baseline": {key: _public_summary(value) for key, value in base_by_asset.items()},
            "candidate": {key: _public_summary(value) for key, value in cand_by_asset.items()},
        },
        "byRegime": {
            "baseline": _group_summaries(base_records, "regime"),
            "candidate": _group_summaries(cand_records, "regime"),
        },
        "byDirection": {
            "baseline": _group_summaries(base_records, "direction"),
            "candidate": _group_summaries(cand_records, "direction"),
        },
        "multipleComparisons": testing,
        "assetGate": asset_gate,
        "gates": {
            "sample": not any("Muestra insuficiente" in reason for reason in reasons),
            "technicalHitRate": not any("veracidad" in reason.lower() for reason in reasons),
            "referenceExpectancy": not any("expectancy" in reason.lower() for reason in reasons),
            "coverageNotWorse": not any("cobertura" in reason.lower() for reason in reasons),
            "nonConclusiveNotWorse": not any(
                "no concluyentes" in reason.lower() for reason in reasons
            ),
            "commonCards": not any("fichas comunes" in reason.lower() for reason in reasons),
            "noExtremeEpisode": not any("episodio extremo" in reason.lower() for reason in reasons),
            "assetsRobust": not any("activo" in reason.lower() for reason in reasons),
            "regimeRobust": not any(
                "sobreajuste por régimen" in reason.lower() for reason in reasons
            ),
            "directionRobust": not any(
                "sobreajuste por dirección" in reason.lower() for reason in reasons
            ),
            "multipleComparisons": bool(testing["significant"]),
        },
        "reasons": reasons,
        "sampleInsufficient": sample_insufficient,
        "usedHoldout": True,
        "holdoutAccessed": True,
        "integratesAutomatically": False,
        "activationAllowed": False,
    }
    result["artifactHash"] = experiment_artifact_hash(result)
    return result


def finalize_experiment(
    hypothesis: dict[str, Any],
    development: dict[str, Any],
    holdout: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Combina desarrollo y hold-out en el dictamen final reproducible."""
    dev_passed = development.get("status") == "ready_for_holdout"
    if not dev_passed:
        sample_insufficient = any(
            "Muestra insuficiente" in reason or "Episodios no solapados insuficientes" in reason
            for reason in development.get("reasons") or []
        )
        status = "rejected_by_development_gate"
        decision = "INCONCLUSA" if sample_insufficient else "REFUTADA"
        gates = development.get("gates") or {}
        reasons = list(development.get("reasons") or [])
        holdout_result: dict[str, Any] | None = None
    elif holdout is None:
        raise ValueError("Desarrollo superado: falta la evaluación única de hold-out.")
    else:
        holdout_result = holdout
        passed = holdout.get("status") == "validated_awaiting_ack"
        sample_insufficient = bool(holdout.get("sampleInsufficient")) or any(
            "Muestra insuficiente" in reason
            or "Hold-out bloqueado" in reason
            or "Hold-out denegado" in reason
            for reason in holdout.get("reasons") or []
        )
        status = "validated_awaiting_ack" if passed else "rejected_by_holdout_gate"
        if passed:
            decision = "CONFIRMADA"
        elif sample_insufficient:
            decision = "INCONCLUSA"
        else:
            decision = "REFUTADA"
        gates = {**(development.get("gates") or {}), **(holdout.get("gates") or {})}
        # Si el hold-out falló, el dictamen final no puede declarar puertas verdes.
        if not passed:
            gates["holdout"] = False
        reasons = list(holdout.get("reasons") or [])
    payload: dict[str, Any] = {
        "experimentVersion": EXPERIMENT_VERSION,
        "corpusKind": "replay",
        "corpusId": development.get("corpusId"),
        "corpusArtifactHash": development.get("corpusArtifactHash"),
        "hypothesisId": hypothesis.get("hypothesisId"),
        "hypothesisFamily": hypothesis.get("family"),
        "preregistrationHash": hypothesis.get("preregistrationHash"),
        "protocolHash": _sha256(hypothesis.get("protocol") or {}),
        "baselineConfig": development.get("baselineConfig"),
        "candidateConfig": development.get("candidateConfig"),
        "baselineConfigHash": development.get("baselineConfigHash"),
        "candidateConfigHash": development.get("candidateConfigHash"),
        "development": development,
        "holdoutEvaluation": holdout_result,
        "status": status,
        "decision": decision,
        "gates": gates,
        "reasons": reasons,
        "ackEligible": status == "validated_awaiting_ack",
        "holdoutAccessed": holdout_result is not None,
        "holdoutAccessedOnce": (
            holdout_result is not None
            and bool((holdout_result.get("holdout") or {}).get("evaluatedOnce"))
        ),
        "waitingForAck": status == "validated_awaiting_ack",
        "requiresHumanAck": True,
        "integratesAutomatically": False,
        "activationAllowed": False,
    }
    payload["artifactHash"] = experiment_artifact_hash(payload)
    payload["experimentId"] = f"exp-{payload['artifactHash'][:16]}"
    return payload


def experiment_artifact_hash(experiment: dict[str, Any]) -> str:
    return _sha256(
        {
            key: value
            for key, value in experiment.items()
            if key not in {"artifactHash", "experimentId", "id"}
        }
    )


def validate_experiment_for_ack(
    experiment: dict[str, Any] | None,
    *,
    expected_experiment_id: str | None = None,
    expected_protocol_hash: str | None = None,
) -> dict[str, Any]:
    """Verifica íntegramente un experimento antes de permitir ACK humano."""
    reasons: list[str] = []
    if not isinstance(experiment, dict):
        return {
            "valid": False,
            "reasons": ["El ACK exige un experimento validado identificado por ID."],
            "config": None,
        }
    if expected_experiment_id is not None:
        actual_id = experiment.get("id") or experiment.get("experimentId")
        if actual_id is not None and str(actual_id) != str(expected_experiment_id):
            reasons.append("El ID del experimento no coincide con el solicitado.")
    if experiment.get("status") != "validated_awaiting_ack":
        reasons.append("El experimento no está en estado validated_awaiting_ack.")
    if experiment.get("decision") != "CONFIRMADA":
        reasons.append("El dictamen del experimento no es CONFIRMADA.")
    if experiment.get("ackEligible") is not True:
        reasons.append("El experimento no declara ackEligible=true.")
    if experiment.get("integratesAutomatically") is not False:
        reasons.append("El experimento no puede integrarse automáticamente.")
    if experiment.get("activationAllowed") is not False:
        reasons.append("El experimento no puede activar ejecución.")
    if experiment.get("holdoutAccessed") is not True or experiment.get("holdoutAccessedOnce") is not True:
        reasons.append("Falta la evaluación única de hold-out registrada.")
    gates = experiment.get("gates") or {}
    if gates:
        failed_gates = sorted(key for key, value in gates.items() if value is not True)
        if failed_gates:
            reasons.append("Puertas no superadas: " + ", ".join(failed_gates))
    else:
        reasons.append("El experimento no contiene resultado de puertas.")
    if experiment.get("reasons"):
        reasons.append("El experimento conserva motivos de rechazo.")
    expected_hash = experiment_artifact_hash(experiment)
    if experiment.get("artifactHash") != expected_hash:
        reasons.append("El hash del artefacto del experimento no coincide.")
    if experiment.get("experimentId") is not None and str(
        experiment.get("experimentId")
    ) != f"exp-{expected_hash[:16]}":
        reasons.append("El ID determinista del experimento no coincide con su artefacto.")
    protocol_hash = _sha256(
        {
            "hypothesisId": experiment.get("hypothesisId"),
            "preregistrationHash": experiment.get("preregistrationHash"),
            "baselineConfig": experiment.get("baselineConfig"),
            "candidateConfig": experiment.get("candidateConfig"),
        }
    )
    if experiment.get("protocolHash") is not None and not str(experiment.get("protocolHash")):
        reasons.append("Hash de protocolo vacío.")
    if expected_protocol_hash is not None and experiment.get("protocolHash") != expected_protocol_hash:
        reasons.append("El hash del protocolo no coincide con la hipótesis.")
    config = experiment.get("candidateConfig")
    try:
        normalized = normalize_experiment_config(config if isinstance(config, dict) else {})
    except ValueError as exc:
        reasons.append(f"Configuración candidata inválida: {exc}")
        normalized = None
    if (
        normalized is not None
        and experiment.get("candidateConfigHash") != experiment_config_hash(normalized)
    ):
        reasons.append("La configuración compilada no coincide con su hash.")
    if experiment.get("corpusKind") != "replay":
        reasons.append("El experimento debe declarar corpusKind=replay y no mezclar live.")
    holdout = experiment.get("holdoutEvaluation") or {}
    holdout_meta = holdout.get("holdout") or {}
    if holdout.get("status") != "validated_awaiting_ack" or holdout_meta.get("evaluatedOnce") is not True:
        reasons.append("El hold-out no consta como evaluado una sola vez y aprobado.")
    if experiment.get("preregistrationHash") is None or experiment.get("preregistrationHash") == "":
        reasons.append("Falta hash de pre-registro de hipótesis.")
    # Referencia estable del protocolo compilado para auditoría.
    payloads_equal = isinstance(experiment.get("development"), dict) and isinstance(
        experiment.get("holdoutEvaluation"), dict
    )
    if not payloads_equal:
        reasons.append("El experimento no contiene desarrollo y hold-out íntegros.")
    reasons = list(dict.fromkeys(reasons))
    return {
        "valid": not reasons,
        "reasons": reasons,
        "config": normalized,
        "protocolReferenceHash": protocol_hash,
        "experimentArtifactHash": expected_hash,
    }

"""Correlación y concentración por grupos correlacionados (ADR-057 §5.1).

Contrato puro y determinista:

- Retornos logarítmicos PIT: solo fechas ``<= as_of``; la ventana son las últimas
  ``lookback_days`` sesiones planificadas (unión de fechas de la ventana). Los
  huecos NO se rellenan: el par se calcula con los retornos coincidentes válidos.
- Mínimo ``min_observations`` retornos coincidentes; si no se alcanza o la
  varianza es cero, la correlación es ``None`` y el gate de entrada falla
  cerrado con ``correlation_unmeasured``.
- Veto por par: solo la correlación positiva por encima de ``max_pairwise``.
- Grupos: componentes conexas transitivas con pares ``>= cluster_threshold``
  (A-B y B-C correlacionados por encima del umbral incluyen A y C en el grupo),
  con tope de exposición agregada ``maxCorrelationClusterExposurePct * D_t``.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

__all__ = [
    "CorrelationGateResult",
    "pit_return_series",
    "log_returns_from_prices",
    "pearson_on_overlap",
    "pit_pair_correlation",
    "build_correlation_clusters",
    "evaluate_entry_correlation",
]


@dataclass(frozen=True, slots=True)
class CorrelationGateResult:
    allowed: bool
    reason_codes: tuple[str, ...]
    cluster_symbols: tuple[str, ...] = ()
    candidate_cluster_exposure: float = 0.0
    cluster_cap: float = 0.0
    pairwise: tuple[tuple[str, float | None], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "reasonCodes": list(self.reason_codes),
            "clusterSymbols": list(self.cluster_symbols),
            "candidateClusterExposure": self.candidate_cluster_exposure,
            "clusterCap": self.cluster_cap,
            "pairwise": [
                {"symbol": symbol, "correlation": value}
                for symbol, value in self.pairwise
            ],
        }


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _date_key(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return value


def pit_return_series(
    prices: Mapping[Any, float],
    *,
    as_of: Any | None = None,
) -> dict[Any, float]:
    """Retornos logarítmicos PIT a partir de precios ``fecha -> precio``."""
    rows: list[tuple[Any, float]] = []
    for raw_date, raw_price in prices.items():
        day = _date_key(raw_date)
        if as_of is not None and day > _date_key(as_of):
            continue
        price = _finite(raw_price)
        if price is None or price <= 0.0:
            continue
        rows.append((day, price))
    rows.sort(key=lambda item: item[0])
    out: dict[Any, float] = {}
    for (d0, p0), (d1, p1) in zip(rows, rows[1:], strict=False):
        if d1 == d0:
            continue
        out[d1] = math.log(p1 / p0)
    return out


def log_returns_from_prices(
    prices: Mapping[Any, float], *, as_of: Any | None = None
) -> dict[Any, float]:
    """Alias explícito de ``pit_return_series``."""
    return pit_return_series(prices, as_of=as_of)


def pearson_on_overlap(
    returns_a: Sequence[float], returns_b: Sequence[float]
) -> float | None:
    """Pearson sobre pares finitos coincidentes; ``None`` si no medible."""
    if len(returns_a) != len(returns_b):
        raise ValueError("series_length_mismatch")
    xs: list[float] = []
    ys: list[float] = []
    for raw_a, raw_b in zip(returns_a, returns_b, strict=True):
        a = _finite(raw_a)
        b = _finite(raw_b)
        if a is None or b is None:
            continue
        xs.append(a)
        ys.append(b)
    n = len(xs)
    if n < 2:
        return None
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    sxx = sum((x - mean_x) ** 2 for x in xs)
    syy = sum((y - mean_y) ** 2 for y in ys)
    if sxx <= 1e-18 or syy <= 1e-18:
        return None
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True))
    corr = sxy / math.sqrt(sxx * syy)
    if not math.isfinite(corr):
        return None
    return max(-1.0, min(1.0, corr))


def pit_pair_correlation(
    series_a: Mapping[Any, float],
    series_b: Mapping[Any, float],
    *,
    as_of: Any | None = None,
    lookback_days: int = 60,
    min_observations: int = 40,
) -> float | None:
    """Correlación PIT con ventana de sesiones planificadas y sin rellenar huecos."""
    if lookback_days < 2 or min_observations < 2:
        return None
    norm_a = {_date_key(k): _finite(v) for k, v in series_a.items()}
    norm_b = {_date_key(k): _finite(v) for k, v in series_b.items()}
    all_dates = set(norm_a) | set(norm_b)
    if as_of is not None:
        cutoff = _date_key(as_of)
        all_dates = {d for d in all_dates if d <= cutoff}
    if not all_dates:
        return None
    window = sorted(all_dates)[-int(lookback_days) :]
    xs: list[float] = []
    ys: list[float] = []
    for day in window:
        a = norm_a.get(day)
        b = norm_b.get(day)
        if a is None or b is None:
            continue
        xs.append(a)
        ys.append(b)
    if len(xs) < int(min_observations):
        return None
    return pearson_on_overlap(xs, ys)


def build_correlation_clusters(
    symbols: Sequence[str],
    pair_correlation: Callable[[str, str], float | None],
    *,
    cluster_threshold: float = 0.60,
) -> tuple[tuple[str, ...], ...]:
    """Componentes conexas transitivas con aristas ``corr >= umbral`` (solo positivas)."""
    unique = sorted({str(s) for s in symbols})
    adjacency: dict[str, set[str]] = {s: set() for s in unique}
    for i, left in enumerate(unique):
        for right in unique[i + 1 :]:
            corr = _finite(pair_correlation(left, right))
            if corr is not None and corr >= float(cluster_threshold) - 1e-12:
                adjacency[left].add(right)
                adjacency[right].add(left)
    seen: set[str] = set()
    clusters: list[tuple[str, ...]] = []
    for start in unique:
        if start in seen:
            continue
        queue: deque[str] = deque([start])
        seen.add(start)
        members: list[str] = []
        while queue:
            node = queue.popleft()
            members.append(node)
            for neighbor in sorted(adjacency[node]):
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append(neighbor)
        clusters.append(tuple(sorted(members)))
    return tuple(sorted(clusters))


def evaluate_entry_correlation(
    *,
    candidate_symbol: str,
    candidate_notional: float,
    exposures: Mapping[str, float],
    series_by_symbol: Mapping[str, Mapping[Any, float]],
    max_pairwise: float = 0.80,
    lookback_days: int = 60,
    min_observations: int = 40,
    cluster_threshold: float = 0.60,
    cluster_cap_notional: float,
    as_of: Any | None = None,
) -> CorrelationGateResult:
    """Gate de correlación/concentración para una entrada candidata."""
    symbol = str(candidate_symbol)
    open_exposures = {
        str(sym): float(amount)
        for sym, amount in exposures.items()
        if str(sym) != symbol and _finite(amount) is not None and float(amount) > 0.0
    }
    required = sorted({symbol, *open_exposures})
    missing = [sym for sym in required if sym not in series_by_symbol]
    if missing:
        return CorrelationGateResult(
            allowed=False,
            reason_codes=("correlation_unmeasured",),
            cluster_cap=float(cluster_cap_notional),
        )
    cache: dict[tuple[str, str], float | None] = {}

    def pair_corr(left: str, right: str) -> float | None:
        key = (left, right) if left <= right else (right, left)
        if key not in cache:
            cache[key] = pit_pair_correlation(
                series_by_symbol[key[0]],
                series_by_symbol[key[1]],
                as_of=as_of,
                lookback_days=lookback_days,
                min_observations=min_observations,
            )
        return cache[key]

    pairwise: list[tuple[str, float | None]] = []
    reasons: list[str] = []
    for other in sorted(open_exposures):
        corr = pair_corr(symbol, other)
        pairwise.append((other, corr))
        if corr is None:
            if "correlation_unmeasured" not in reasons:
                reasons.append("correlation_unmeasured")
        elif corr > float(max_pairwise) + 1e-12:
            if "correlation_pair_exceeded" not in reasons:
                reasons.append("correlation_pair_exceeded")

    # Todos los pares necesarios para los grupos deben ser medibles (fail-closed).
    for i, left in enumerate(required):
        for right in required[i + 1 :]:
            if pair_corr(left, right) is None and "correlation_unmeasured" not in reasons:
                reasons.append("correlation_unmeasured")

    clusters = build_correlation_clusters(
        required, pair_corr, cluster_threshold=cluster_threshold
    )
    candidate_cluster = next(
        (cluster for cluster in clusters if symbol in cluster), (symbol,)
    )
    cluster_exposure = float(candidate_notional) + sum(
        open_exposures.get(member, 0.0) for member in candidate_cluster
    )
    if cluster_exposure > float(cluster_cap_notional) + 1e-9:
        if "correlation_cluster_exceeded" not in reasons:
            reasons.append("correlation_cluster_exceeded")

    return CorrelationGateResult(
        allowed=not reasons,
        reason_codes=tuple(reasons),
        cluster_symbols=candidate_cluster,
        candidate_cluster_exposure=cluster_exposure,
        cluster_cap=float(cluster_cap_notional),
        pairwise=tuple(pairwise),
    )

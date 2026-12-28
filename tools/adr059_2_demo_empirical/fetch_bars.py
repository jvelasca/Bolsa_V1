"""Congela barras diarias reales para los tres ciclos de la campaña empírica.

Descarga OHLCV diario público de Yahoo Finance, selecciona las últimas 500
sesiones cerradas comunes con fecha menor o igual al corte de cada ciclo,
escribe CSV con SHA-256 por activo y un manifiesto fechado. El ciclo de
evaluación no necesita red: solo lee los CSV congelados y verifica sus hashes.
"""

from __future__ import annotations

import csv
import json
import sys
import urllib.request
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.adr059_2_demo_empirical import config as campaign_config  # noqa: E402
from tools.adr059_2_demo_empirical import sealing  # noqa: E402

FIELDNAMES = ["timestamp", "open", "high", "low", "close", "volume"]


def fetch_symbol(symbol: str, *, timeout: int = 30) -> list[dict[str, Any]]:
    url = campaign_config.SOURCE_URL_TEMPLATE.format(symbol=symbol)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Bolsa_V1 empirical demo campaign)"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    result = payload["chart"]["result"][0]
    timestamps = result.get("timestamp") or []
    quote = result["indicators"]["quote"][0]
    rows: list[dict[str, Any]] = []
    for index, timestamp in enumerate(timestamps):
        open_ = quote["open"][index]
        high = quote["high"][index]
        low = quote["low"][index]
        close = quote["close"][index]
        volume = quote["volume"][index]
        if None in (open_, high, low, close, volume):
            continue
        session = datetime.fromtimestamp(timestamp, UTC).date()
        rows.append(
            {
                "date": session.isoformat(),
                "timestamp": f"{session.isoformat()}T00:00:00Z",
                "open": float(open_),
                "high": float(high),
                "low": float(low),
                "close": float(close),
                "volume": float(volume),
            }
        )
    by_date = {row["date"]: row for row in rows}
    return [by_date[key] for key in sorted(by_date)]


def select_common_rows(
    rows_by_symbol: dict[str, list[dict[str, Any]]],
    *,
    cutoff: str,
    bars_per_asset: int,
) -> tuple[list[str], dict[str, list[dict[str, Any]]]]:
    """Intersección de calendarios con fecha <= corte y últimas N sesiones comunes."""
    by_symbol: dict[str, dict[str, dict[str, Any]]] = {}
    for symbol, rows in sorted(rows_by_symbol.items()):
        by_symbol[symbol] = {
            str(row["date"]): row for row in rows if str(row["date"]) <= cutoff
        }
    common_dates = set.intersection(*(set(rows) for rows in by_symbol.values()))
    ordered = sorted(common_dates)
    if len(ordered) < bars_per_asset:
        raise RuntimeError(
            f"Insuficientes sesiones comunes hasta {cutoff}: "
            f"{len(ordered)} < {bars_per_asset}"
        )
    selected_dates = ordered[-bars_per_asset:]
    selected = {
        symbol: [by_symbol[symbol][day] for day in selected_dates]
        for symbol in sorted(by_symbol)
    }
    return selected_dates, selected


def _calendar_hash(sessions: list[str]) -> str:
    return sealing.canonical_sha256(
        {"sessions": sessions, "rule": "closed_bars_union_v1"}
    )


def write_cycle_corpus(
    evidence_dir: Path,
    cycle_spec: dict[str, Any],
    rows_by_symbol: dict[str, list[dict[str, Any]]],
    *,
    fetched_at: str,
    closed_before_date: str,
) -> dict[str, Any]:
    corpus_dir = campaign_config.corpus_dir(
        int(cycle_spec["cycle"]), evidence_dir=evidence_dir
    )
    corpus_dir.mkdir(parents=True, exist_ok=True)
    sessions, selected = select_common_rows(
        rows_by_symbol,
        cutoff=str(cycle_spec["cutoff"]),
        bars_per_asset=campaign_config.BARS_PER_ASSET,
    )
    assets: list[dict[str, Any]] = []
    for symbol in sorted(selected):
        rows = selected[symbol]
        csv_path = corpus_dir / f"{symbol}.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
            writer.writeheader()
            for row in rows:
                writer.writerow(
                    {
                        "timestamp": row["timestamp"],
                        "open": row["open"],
                        "high": row["high"],
                        "low": row["low"],
                        "close": row["close"],
                        "volume": row["volume"],
                    }
                )
        digest = sealing.sha256_file(csv_path)
        assets.append(
            {
                "symbol": symbol,
                "file": f"{symbol}.csv",
                "bars": len(rows),
                "firstDate": rows[0]["date"],
                "lastDate": rows[-1]["date"],
                "sha256": digest,
            }
        )
    manifest: dict[str, Any] = {
        "campaignVersion": campaign_config.CAMPAIGN_VERSION,
        "cycle": int(cycle_spec["cycle"]),
        "cutoff": str(cycle_spec["cutoff"]),
        "barsPerAsset": campaign_config.BARS_PER_ASSET,
        "datasetVersion": campaign_config.DATASET_VERSION,
        "source": campaign_config.SOURCE,
        "sourceUrlTemplate": campaign_config.SOURCE_URL_TEMPLATE,
        "fetchedAt": fetched_at,
        "closedBeforeDate": closed_before_date,
        "commonStartDate": sessions[0],
        "commonEndDate": sessions[-1],
        "sessions": len(sessions),
        "calendarHash": _calendar_hash(sessions),
        "assets": assets,
    }
    sealing.write_json(corpus_dir / "manifest.json", manifest)
    return manifest


def main() -> None:
    today = date.today()
    fetched_at = datetime.now(UTC).isoformat()
    symbols: list[str] = sorted(
        {symbol for cycle in campaign_config.CYCLES for symbol in cycle["assets"]}
    )
    rows_by_symbol: dict[str, list[dict[str, Any]]] = {}
    for symbol in symbols:
        rows_by_symbol[symbol] = fetch_symbol(symbol)
        print(f"{symbol}: {len(rows_by_symbol[symbol])} barras diarias descargadas")
    summaries: list[dict[str, Any]] = []
    for cycle_spec in campaign_config.CYCLES:
        cycle_rows = {
            symbol: rows_by_symbol[symbol] for symbol in cycle_spec["assets"]
        }
        manifest = write_cycle_corpus(
            campaign_config.EVIDENCE_DIR,
            cycle_spec,
            cycle_rows,
            fetched_at=fetched_at,
            closed_before_date=today.isoformat(),
        )
        summaries.append(
            {
                "cycle": manifest["cycle"],
                "cutoff": manifest["cutoff"],
                "commonStartDate": manifest["commonStartDate"],
                "commonEndDate": manifest["commonEndDate"],
                "assets": [item["symbol"] for item in manifest["assets"]],
            }
        )
    # Comprueba que las ventanas de ciclos consecutivos no se solapan.
    for previous, current in zip(summaries, summaries[1:], strict=False):
        if str(previous["commonEndDate"]) >= str(current["commonStartDate"]):
            raise RuntimeError(
                "Ventanas de ciclos solapadas: "
                f"{previous['cycle']} termina {previous['commonEndDate']} y "
                f"{current['cycle']} empieza {current['commonStartDate']}."
            )
    print(json.dumps({"fetchedAt": fetched_at, "cycles": summaries}, indent=2))


if __name__ == "__main__":
    main()

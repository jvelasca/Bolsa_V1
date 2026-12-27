"""Congela barras diarias reales para el corpus replay ADR-059.2.

Descarga OHLCV diario público (Yahoo Finance chart API), recorta a las últimas
300 sesiones cerradas con fin común y escribe CSV con hash SHA-256 y manifiesto.
El archivo generado es la fuente reproducible del ciclo; el script de ciclo no
necesita red ni base de datos para volver a ejecutarse.

Uso:
    .\\.venv\\Scripts\\python.exe docs\\engineering\\evidence\\adr059-2-cierre-funcional-2026-12-26\\fetch_replay_bars.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import urllib.request
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

OUT_DIR = Path(__file__).resolve().parent
BARS_DIR = OUT_DIR / "replay_bars"
MANIFEST_PATH = OUT_DIR / "replay_bars_manifest.json"
SYMBOLS = ("AAPL", "MSFT", "SPY")
MAX_BARS = 300


def _fetch_symbol(symbol: str) -> list[dict[str, Any]]:
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        "?range=3y&interval=1d"
    )
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Bolsa_V1 replay research corpus)"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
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
    ordered = [by_date[key] for key in sorted(by_date)]
    return ordered


def main() -> None:
    today = date.today()
    fetched_at = datetime.now(UTC).isoformat()
    raw_by_symbol: dict[str, list[dict[str, Any]]] = {}
    for symbol in SYMBOLS:
        raw = _fetch_symbol(symbol)
        closed = [row for row in raw if row["date"] < today.isoformat()]
        if len(closed) < MAX_BARS:
            raise RuntimeError(f"{symbol}: insuficientes barras cerradas ({len(closed)})")
        raw_by_symbol[symbol] = closed
    common_end = min(max(row["date"] for row in rows) for rows in raw_by_symbol.values())
    BARS_DIR.mkdir(parents=True, exist_ok=True)
    assets: list[dict[str, Any]] = []
    for symbol, rows in raw_by_symbol.items():
        filtered = [row for row in rows if row["date"] <= common_end]
        selected = filtered[-MAX_BARS:]
        csv_path = BARS_DIR / f"{symbol}.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=["timestamp", "open", "high", "low", "close", "volume"],
            )
            writer.writeheader()
            for row in selected:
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
        digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        assets.append(
            {
                "symbol": symbol,
                "file": str(csv_path.relative_to(OUT_DIR)).replace("\\", "/"),
                "bars": len(selected),
                "firstDate": selected[0]["date"],
                "lastDate": selected[-1]["date"],
                "sha256": digest,
            }
        )
    manifest = {
        "datasetVersion": "replay_bars_v1",
        "source": "yahoo_finance_chart_api_public_ohlcv",
        "sourceUrlTemplate": "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=3y&interval=1d",
        "fetchedAt": fetched_at,
        "closedBeforeDate": today.isoformat(),
        "commonEndDate": common_end,
        "maxBarsPerAsset": MAX_BARS,
        "assets": assets,
    }
    MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

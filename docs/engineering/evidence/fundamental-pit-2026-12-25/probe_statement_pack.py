"""Sonda de solo lectura de packs PIT de fundamentales en la base viva.

Ejecuta únicamente SELECT en transacción READ ONLY, no imprime credenciales y
no modifica la base. Resume si existen ``profile_snapshot.statementPack`` y sus
fechas de disponibilidad/publicación para la validación histórica del contrato
``fundamental_pit_v1``.

Uso:
    .\\.venv\\Scripts\\python.exe docs\\engineering\\evidence\\fundamental-pit-2026-12-25\\probe_statement_pack.py
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from bolsa_infrastructure.config import Settings

OUT_DIR = Path(__file__).resolve().parent
OUT_PATH = OUT_DIR / "muestra-pit-2026-12-25.json"
_HISTORIES = (
    "balanceSheetHistory",
    "incomeStatementHistory",
    "cashflowStatementHistory",
)


def _engine_url(raw: str) -> str:
    if raw.startswith("postgresql://"):
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


def _json_default(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def _row_availability(row: Any) -> dict[str, Any] | None:
    if not isinstance(row, dict):
        return None
    end = row.get("endDate")
    if isinstance(end, dict):
        end = end.get("fmt") or end.get("raw")
    available = (
        row.get("availableAt")
        or row.get("available_at")
        or row.get("publicationDate")
        or row.get("publishedAt")
        or row.get("filingDate")
        or row.get("filedDate")
        or row.get("acceptedDate")
    )
    return {
        "endDate": str(end)[:10] if end is not None else None,
        "availableAt": str(available) if available is not None else None,
        "availableAtSource": row.get("availableAtSource"),
    }


def main() -> None:
    settings = Settings()
    if not settings.database_url:
        raise RuntimeError("database_url not configured")
    engine = create_engine(_engine_url(settings.database_url))
    captured_at = datetime.now(UTC)

    with engine.connect() as conn:
        trans = conn.begin()
        conn.execute(text("SET TRANSACTION READ ONLY"))
        try:
            instruments = conn.execute(
                text(
                    "SELECT id, symbol, name, profile_snapshot "
                    "FROM instruments "
                    "WHERE profile_snapshot->'statementPack' IS NOT NULL "
                    "ORDER BY symbol ASC"
                )
            ).mappings().all()
            fundamentals_count = conn.execute(
                text(
                    "SELECT COUNT(*) FROM instruments "
                    "WHERE profile_snapshot->'fundamentals' IS NOT NULL"
                )
            ).scalar()
        finally:
            trans.rollback()

    items: list[dict[str, Any]] = []
    availability_dates: list[str] = []
    for row in instruments:
        snapshot = row.get("profile_snapshot") or {}
        pack = snapshot.get("statementPack") if isinstance(snapshot, dict) else None
        if not isinstance(pack, dict):
            items.append(
                {
                    "ticker": row.get("symbol"),
                    "instrumentId": row.get("id"),
                    "packValidObject": False,
                }
            )
            continue
        histories: dict[str, Any] = {}
        for history in _HISTORIES:
            raw_rows = pack.get(history)
            rows = raw_rows if isinstance(raw_rows, list) else []
            published = [_row_availability(item) for item in rows]
            published = [item for item in published if item is not None]
            for entry in published:
                if entry.get("availableAt"):
                    availability_dates.append(str(entry["availableAt"]))
            histories[history] = {
                "rowCount": len(rows),
                "publications": published,
            }
        items.append(
            {
                "ticker": row.get("symbol"),
                "instrumentId": row.get("id"),
                "packValidObject": True,
                "schemaVersion": pack.get("schemaVersion"),
                "capturedAt": pack.get("capturedAt"),
                "sector": pack.get("sector"),
                "histories": histories,
            }
        )

    payload = {
        "capturedAt": captured_at.isoformat(),
        "readOnly": True,
        "sourceTable": "instruments.profile_snapshot",
        "counts": {
            "instrumentsWithStatementPack": len(instruments),
            "instrumentsWithFundamentalsPack": fundamentals_count,
            "instrumentsWithValidObject": sum(
                1 for item in items if item.get("packValidObject")
            ),
        },
        "distinctAvailabilityDates": sorted(set(availability_dates)),
        "items": items,
    }
    OUT_PATH.write_text(
        json.dumps(
            payload,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
            default=_json_default,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "capturedAt": payload["capturedAt"],
                "counts": payload["counts"],
                "distinctAvailabilityDates": payload["distinctAvailabilityDates"],
                "tickers": [item.get("ticker") for item in items],
            },
            ensure_ascii=True,
            indent=2,
        )
    )
    engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except SQLAlchemyError as exc:  # noqa: BLE001 — evita volcar DSN
        print(f"DB_ERROR: {type(exc).__name__}")
        raise SystemExit(2) from None

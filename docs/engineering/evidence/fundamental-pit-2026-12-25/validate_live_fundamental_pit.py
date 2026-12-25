"""Valida ``fundamental_pit_v1`` contra packs PIT reales en solo lectura.

Selecciona BBVA y ACS en ``bolsa_v1`` (packs ``fa_statement_pack_v2`` con
fechas oficiales CNMV), reconstruye el contrato en cortes antes/después de
publicaciones anuales y guarda un artefacto reproducible. No escribe en BD, no
imprime credenciales y no ejecuta el motor técnico ni el canal de noticias.

Uso:
    .\\.venv\\Scripts\\python.exe docs\\engineering\\evidence\\fundamental-pit-2026-12-25\\validate_live_fundamental_pit.py
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from bolsa_application.fundamental_pit_contract_v1 import (
    build_fundamental_pit_contract,
)
from bolsa_infrastructure.config import Settings

OUT_DIR = Path(__file__).resolve().parent
OUT_PATH = OUT_DIR / "validacion-pit-viva-2026-12-25.json"

_CASES: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("BBVA", "cmvqgdwcw0001xn4gctx3pvn0", "BBVA", ("2021-02-11", "2022-03-01", "2026-02-12", "2026-02-15")),
    ("ACS", "cmvqgdwd80007xn4gqshq1me7", "ACS", ("2021-04-04", "2022-04-01", "2026-03-30", "2026-03-31")),
)


def _engine_url(raw: str) -> str:
    if raw.startswith("postgresql://"):
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


def _json_default(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def _close_price(conn: Any, instrument_id: str, as_of: str) -> float | None:
    row = conn.execute(
        text(
            "SELECT close FROM ohlcv_bars "
            "WHERE instrument_id = :id AND timeframe = '1d' "
            "AND timestamp < (CAST(:day AS date) + INTERVAL '1 day') "
            "ORDER BY timestamp DESC LIMIT 1"
        ),
        {"id": instrument_id, "day": as_of},
    ).mappings().first()
    if row is None or row.get("close") is None:
        return None
    return float(row["close"])


def _summarize(contract: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": contract["status"],
        "usableForScoring": contract["usableForScoring"],
        "gaps": contract["gaps"],
        "provenance": contract["provenance"],
        "financials": contract["financials"],
        "scoring": contract["scoring"],
        "interpretation": {
            "bias": contract["interpretation"]["bias"],
            "regime": contract["interpretation"]["regime"],
            "regimeApplied": contract["interpretation"]["regimeApplied"],
            "warnings": contract["interpretation"]["warnings"],
        },
        "separation": contract["separation"],
        "contractHash": contract["contractHash"],
    }


def main() -> None:
    settings = Settings()
    if not settings.database_url:
        raise RuntimeError("database_url not configured")
    engine = create_engine(_engine_url(settings.database_url))
    captured_at = datetime.now(UTC)
    asset_results: dict[str, Any] = {}

    with engine.connect() as conn:
        trans = conn.begin()
        conn.execute(text("SET TRANSACTION READ ONLY"))
        try:
            for ticker, instrument_id, symbol, cuts in _CASES:
                row = conn.execute(
                    text(
                        "SELECT id, symbol, exchange, profile_snapshot "
                        "FROM instruments WHERE id = :id"
                    ),
                    {"id": instrument_id},
                ).mappings().first()
                if row is None:
                    raise RuntimeError(f"instrument not found: {ticker}")
                snapshot = row.get("profile_snapshot")
                cuts_payload: list[dict[str, Any]] = []
                for as_of in cuts:
                    close_price = _close_price(conn, instrument_id, as_of)
                    contract = build_fundamental_pit_contract(
                        instrument_id=instrument_id,
                        ticker=symbol,
                        as_of=as_of,
                        profile_snapshot=snapshot,
                        close_price=close_price,
                        regime="unspecified",
                    )
                    cuts_payload.append(
                        {
                            "asOf": as_of,
                            "closePrice": close_price,
                            "contract": _summarize(contract),
                        }
                    )
                asset_results[ticker] = {
                    "instrumentId": instrument_id,
                    "symbol": symbol,
                    "exchange": row.get("exchange"),
                    "cuts": cuts_payload,
                }
        finally:
            trans.rollback()

    checks: list[dict[str, Any]] = []
    for ticker, entry in asset_results.items():
        cuts = {item["asOf"]: item["contract"] for item in entry["cuts"]}
        first_cut = entry["cuts"][0]["asOf"]
        checks.append(
            {
                "name": f"{ticker}: before first official publication -> gap",
                "asOf": first_cut,
                "passed": cuts[first_cut]["status"] == "gap"
                and cuts[first_cut]["gaps"][0]["code"] == "fa_pit_missing",
            }
        )
        for cut_item in entry["cuts"]:
            as_of = cut_item["asOf"]
            contract = cut_item["contract"]
            publications = contract["provenance"]["publications"]
            checks.append(
                {
                    "name": f"{ticker}: all included publications available <= {as_of}",
                    "asOf": as_of,
                    "passed": all(
                        str(pub["availableAt"])[:10] <= as_of
                        for pub in publications
                        if pub.get("availableAt") is not None
                    ),
                }
            )
    bbva_cuts = {item["asOf"]: item["contract"] for item in asset_results["BBVA"]["cuts"]}
    checks.extend(
        [
            {
                "name": "BBVA: 2026-02-12 uses FY2024 before FY2025 publication",
                "asOf": "2026-02-12",
                "passed": bbva_cuts["2026-02-12"]["provenance"]["statementAvailableAt"]
                == "2025-02-14"
                and bbva_cuts["2026-02-12"]["financials"]["income"]["totalRevenue"]
                is not None
                and bbva_cuts["2026-02-12"]["provenance"]["publications"]
                and max(
                    str(item["endDate"])
                    for item in bbva_cuts["2026-02-12"]["provenance"]["publications"]
                )
                == "2024-12-31",
            },
            {
                "name": "BBVA: 2026-02-15 uses FY2025 after publication",
                "asOf": "2026-02-15",
                "passed": bbva_cuts["2026-02-15"]["provenance"]["statementAvailableAt"]
                == "2026-02-13"
                and max(
                    str(item["endDate"])
                    for item in bbva_cuts["2026-02-15"]["provenance"]["publications"]
                )
                == "2025-12-31",
            },
        ]
    )
    acs_cuts = {item["asOf"]: item["contract"] for item in asset_results["ACS"]["cuts"]}
    checks.extend(
        [
            {
                "name": "ACS: 2026-03-30 uses FY2024 before FY2025 publication",
                "asOf": "2026-03-30",
                "passed": acs_cuts["2026-03-30"]["provenance"]["statementAvailableAt"]
                == "2025-04-02"
                and max(
                    str(item["endDate"])
                    for item in acs_cuts["2026-03-30"]["provenance"]["publications"]
                )
                == "2024-12-31",
            },
            {
                "name": "ACS: 2026-03-31 uses FY2025 after publication",
                "asOf": "2026-03-31",
                "passed": acs_cuts["2026-03-31"]["provenance"]["statementAvailableAt"]
                == "2026-03-31"
                and max(
                    str(item["endDate"])
                    for item in acs_cuts["2026-03-31"]["provenance"]["publications"]
                )
                == "2025-12-31",
            },
        ]
    )

    payload = {
        "capturedAt": captured_at.isoformat(),
        "readOnly": True,
        "contract": "fundamental_pit_v1",
        "source": "bolsa_v1.instruments.profile_snapshot (fa_statement_pack_v2)",
        "assets": asset_results,
        "checks": checks,
        "allChecksPassed": all(check["passed"] for check in checks),
        "invariants": {
            "readOnly": True,
            "activationAllowed": False,
            "autoPaperLive": "OFF",
            "technicalEngineModified": False,
            "newsChannelModified": False,
        },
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
                "allChecksPassed": payload["allChecksPassed"],
                "checks": checks,
                "statuses": {
                    ticker: {
                        cut["asOf"]: {
                            "status": cut["contract"]["status"],
                            "statementAvailableAt": cut["contract"]["provenance"][
                                "statementAvailableAt"
                            ],
                            "latestEndDate": max(
                                (
                                    str(pub["endDate"])
                                    for pub in cut["contract"]["provenance"][
                                        "publications"
                                    ]
                                    if pub.get("endDate") is not None
                                ),
                                default=None,
                            ),
                            "gapCount": len(cut["contract"]["gaps"]),
                        }
                        for cut in entry["cuts"]
                    }
                    for ticker, entry in asset_results.items()
                },
            },
            ensure_ascii=True,
            indent=2,
            default=_json_default,
        )
    )
    engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except SQLAlchemyError as exc:  # noqa: BLE001 — evita volcar DSN
        print(f"DB_ERROR: {type(exc).__name__}")
        raise SystemExit(2) from None

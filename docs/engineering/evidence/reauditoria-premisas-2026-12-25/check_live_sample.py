"""Sonda de solo lectura de la muestra viva del ledger ADR-059.1 — 2026-12-25.

Ejecuta únicamente SELECT sobre la base configurada (transacción READ ONLY) y
reconstruye el diagnóstico con ``diagnose_feed`` usando un ``diagnosisAsOf``
explícito. No escribe en la base, no arranca servicios y no imprime credenciales.

Uso:
    .\\.venv\\Scripts\\python.exe docs\\engineering\\evidence\\reauditoria-premisas-2026-12-25\\check_live_sample.py
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from bolsa_analytics.analysis.learning_feed_v1 import diagnose_feed
from bolsa_infrastructure.config import Settings

OUT_DIR = Path(__file__).resolve().parent
DIAGNOSIS_AS_OF = date(2026, 12, 25)


def _engine_url(raw: str) -> str:
    if raw.startswith("postgresql://"):
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


def _table_exists(conn: Any, name: str) -> bool:
    row = conn.execute(
        text(
            "SELECT EXISTS (SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name = :name)"
        ),
        {"name": name},
    ).scalar()
    return bool(row)


def _scalar(conn: Any, sql: str) -> Any:
    return conn.execute(text(sql)).scalar()


def _rows(conn: Any, sql: str) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute(text(sql)).mappings().all()]


def _json_default(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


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
            tables = {
                name: _table_exists(conn, name)
                for name in (
                    "instruments",
                    "instrument_technical_analyses",
                    "analysis_outcome_feed",
                    "analysis_improvement_proposals",
                    "analysis_engine_profile_versions",
                    "analysis_engine_profile",
                )
            }
            alembic = _scalar(conn, "SELECT version_num FROM alembic_version")

            instruments = _scalar(conn, "SELECT COUNT(*) FROM instruments")
            cards = _rows(
                conn,
                "SELECT id, instrument_id, timeframe, as_of_bar_date, engine_version, "
                "status, created_at, updated_at FROM instrument_technical_analyses "
                "ORDER BY as_of_bar_date ASC, id ASC",
            )
            feed_meta = _rows(
                conn,
                "SELECT id, card_id, instrument_id, timeframe, as_of_bar_date, "
                "engine_version, status, resolved_bar_date, fed_at, updated_at "
                "FROM analysis_outcome_feed ORDER BY as_of_bar_date ASC, card_id ASC",
            )
            feed_snapshots = [
                dict(row["snapshot"])
                for row in _rows(
                    conn,
                    "SELECT snapshot FROM analysis_outcome_feed "
                    "ORDER BY as_of_bar_date ASC, card_id ASC",
                )
            ]
            proposals = _rows(
                conn,
                "SELECT id, instrument_id, status, created_at, decided_at "
                "FROM analysis_improvement_proposals ORDER BY created_at ASC, id ASC",
            )
            profile_versions = (
                _rows(
                    conn,
                    "SELECT id, version, parent_version_id, engine_version, indicator_pack, "
                    "bullish_min_pct, bearish_max_pct, parameter_hash, source_proposal_id, "
                    "activation_reason, created_at FROM analysis_engine_profile_versions "
                    "ORDER BY version ASC",
                )
                if tables["analysis_engine_profile_versions"]
                else []
            )
            profile_active = (
                _rows(
                    conn,
                    "SELECT id, bullish_min_pct, bearish_max_pct, previous, "
                    "active_version_id, updated_at FROM analysis_engine_profile "
                    "ORDER BY id ASC",
                )
                if tables["analysis_engine_profile"]
                else []
            )

            diagnosis = diagnose_feed(feed_snapshots, diagnosis_as_of=DIAGNOSIS_AS_OF)
        finally:
            trans.rollback()

    payload: dict[str, Any] = {
        "capturedAt": captured_at.isoformat(),
        "diagnosisAsOf": DIAGNOSIS_AS_OF.isoformat(),
        "readOnly": True,
        "alembicVersion": alembic,
        "tables": tables,
        "counts": {
            "instruments": instruments,
            "cards": len(cards),
            "cardsByStatus": {
                status: sum(1 for row in cards if row["status"] == status)
                for status in sorted({str(row["status"]) for row in cards})
            },
            "feedRows": len(feed_meta),
            "feedByStatus": {
                status: sum(1 for row in feed_meta if row["status"] == status)
                for status in sorted({str(row["status"]) for row in feed_meta})
            },
            "proposals": len(proposals),
            "profileVersions": len(profile_versions),
            "profileActiveRows": len(profile_active),
        },
        "cards": cards,
        "feedRows": feed_meta,
        "proposals": proposals,
        "profileVersions": profile_versions,
        "profileActive": profile_active,
        "diagnosisSummary": {
            "diagnosisVersion": diagnosis.get("diagnosisVersion"),
            "feedVersion": diagnosis.get("feedVersion"),
            "diagnosisAsOf": diagnosis.get("diagnosisAsOf"),
            "n": diagnosis.get("n"),
            "excludedFutureCards": diagnosis.get("excludedFutureCards"),
            "coverage": diagnosis.get("coverage"),
            "roles": diagnosis.get("roles"),
            "technical": diagnosis.get("technical"),
            "overlap": diagnosis.get("overlap"),
            "byInstrument": {
                key: {
                    "n": value.get("n"),
                    "technical": value.get("technical"),
                    "overlap": value.get("overlap"),
                }
                for key, value in (diagnosis.get("byInstrument") or {}).items()
            },
            "isolation": diagnosis.get("isolation"),
            "artifactHash": diagnosis.get("artifactHash"),
        },
        "gate": {
            "closedOperable": (diagnosis.get("technical") or {}).get("closedOperable"),
            "closedOperableThreshold": 20,
            "instrumentsWithClosedOperable": sorted(
                key
                for key, value in (diagnosis.get("byInstrument") or {}).items()
                if (value.get("technical") or {}).get("closedOperable", 0) > 0
            ),
            "conditionMet": (
                ((diagnosis.get("technical") or {}).get("closedOperable") or 0) >= 20
                and len(
                    [
                        key
                        for key, value in (diagnosis.get("byInstrument") or {}).items()
                        if (value.get("technical") or {}).get("closedOperable", 0) > 0
                    ]
                )
                >= 2
            ),
        },
    }

    (OUT_DIR / "muestra-viva-2026-12-25.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=_json_default),
        encoding="utf-8",
    )
    (OUT_DIR / "diagnostico-vivo-2026-12-25.json").write_text(
        json.dumps(diagnosis, ensure_ascii=False, indent=2, sort_keys=True, default=_json_default),
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "capturedAt": payload["capturedAt"],
                "alembicVersion": alembic,
                "counts": payload["counts"],
                "technical": payload["diagnosisSummary"]["technical"],
                "overlap": payload["diagnosisSummary"]["overlap"],
                "gate": payload["gate"],
                "artifactHash": payload["diagnosisSummary"]["artifactHash"],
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

"""Fixtures PIT de fundamentales para tests que ejercitan el gate FA del worker AUTO.

El gate ``_compose_fa_gate_source`` exige un ``statementPack`` con vintage real
(``availableAt`` ≤ día de decisión). Estos estados sanos, con cierre y publicación
en el pasado, permiten certificar el resto de la cadena sin relajar el fail-closed:
un pack legacy o sin vintage sigue vetando con ``fa_pit_missing``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def healthy_statement_pack(*, captured_at: datetime | None = None) -> dict[str, Any]:
    """Pack de estados financieros sanos y ya publicados antes de cualquier test."""
    moment = captured_at or datetime.now(UTC)
    captured = moment.astimezone(UTC).isoformat()
    end_date = "2024-12-31"
    available_at = "2025-01-31"
    return {
        "schemaVersion": "fa_statement_pack_v1",
        "capturedAt": captured,
        "sector": "Technology",
        "balanceSheetHistory": [
            {
                "endDate": end_date,
                "availableAt": available_at,
                "availableAtSource": "provider_publication",
                "commonStock": 1_000_000_000,
                "ordinarySharesNumber": 1_000_000_000,
                "totalAssets": 5_000_000_000,
                "totalCurrentAssets": 2_000_000_000,
                "totalCurrentLiabilities": 500_000_000,
                "cash": 1_000_000_000,
                "totalDebt": 500_000_000,
                "totalStockholderEquity": 3_000_000_000,
            }
        ],
        "incomeStatementHistory": [
            {
                "endDate": end_date,
                "availableAt": available_at,
                "availableAtSource": "provider_publication",
                "totalRevenue": 4_000_000_000,
                "operatingIncome": 800_000_000,
                "netIncome": 600_000_000,
            }
        ],
        "cashflowStatementHistory": [
            {
                "endDate": end_date,
                "availableAt": available_at,
                "availableAtSource": "provider_publication",
                "totalCashFromOperatingActivities": 900_000_000,
                "capitalExpenditures": -200_000_000,
            }
        ],
    }


def healthy_profile_snapshot(
    *,
    fundamentals: dict[str, Any] | None = None,
    captured_at: datetime | None = None,
) -> dict[str, Any]:
    """``profile_snapshot`` combinable con fundamentales de mercado del test."""
    snapshot: dict[str, Any] = {"statementPack": healthy_statement_pack(captured_at=captured_at)}
    if fundamentals is not None:
        snapshot["fundamentals"] = dict(fundamentals)
    return snapshot
